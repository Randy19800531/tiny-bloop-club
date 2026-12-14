"""Safety gate. Nothing is rendered or uploaded unless it passes BOTH layers:
 1. deterministic rules (closed vocabulary, brand/character/unsafe-word deny lists, length limits)
 2. an independent Claude review pass that sees only the finished script.
The gate fails CLOSED: any error means the video is not published."""
import re

from . import vocab
from .common import claude, extract_json, log

NUMW = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
MAX_SCENE_WORDS = 30
MAX_SENTENCE_WORDS = 12


def _terms():
    return [t.strip() for t in vocab.DENY_NAMES + vocab.DENY_UNSAFE if t.strip()]


_PATTERNS = [(t, re.compile(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", re.I)) for t in _terms()]


def all_strings(script):
    out = [script.get("title", ""), script.get("theme", ""), script.get("description", ""),
           script.get("learning_goal", "")]
    out += [str(t) for t in script.get("tags", [])]
    for sc in script.get("scenes", []):
        for k in ("say", "text", "a_label", "b_label"):
            if k in sc:
                out.append(str(sc[k]))
        for line in sc.get("lines", []) or []:
            out.append(str(line))
    return [s for s in out if s]


def denied_terms(strings):
    hits = []
    for s in strings:
        for term, pat in _PATTERNS:
            if pat.search(s):
                hits.append(term)
    return sorted(set(hits))


def validate_script(script, cfg):
    """Return a list of problems (empty list == passes the rule layer)."""
    errs = []
    v = cfg["video"]
    if not isinstance(script, dict):
        return ["script is not an object"]
    for k in ("title", "theme", "description", "tags", "scenes"):
        if k not in script:
            errs.append(f"missing field: {k}")
    if errs:
        return errs
    if not (3 <= len(script["title"]) <= 70):
        errs.append("title must be 3-70 characters")
    if len(script["description"]) > 450:
        errs.append("description too long")
    if not isinstance(script["tags"], list) or len(script["tags"]) > 10:
        errs.append("tags must be a list of at most 10")
    scenes = script["scenes"]
    if not (5 <= len(scenes) <= 9):
        errs.append("need 5-9 scenes")
        return errs
    if scenes[0].get("type") != "title":
        errs.append("first scene must be type title")
    if scenes[-1].get("type") != "outro":
        errs.append("last scene must be type outro")

    words_total = 0
    for i, sc in enumerate(scenes):
        t = sc.get("type")
        if t not in vocab.SCENE_TYPES:
            errs.append(f"scene {i}: unknown type {t!r}")
            continue
        say = str(sc.get("say", "")).strip()
        if not say:
            errs.append(f"scene {i}: empty narration")
        n_words = len(say.split())
        words_total += n_words
        if n_words > MAX_SCENE_WORDS:
            errs.append(f"scene {i}: narration over {MAX_SCENE_WORDS} words")
        for sentence in re.split(r"[.!?]+", say):
            if len(sentence.split()) > MAX_SENTENCE_WORDS:
                errs.append(f"scene {i}: a sentence is over {MAX_SENTENCE_WORDS} words")
        if len(str(sc.get("text", ""))) > 28:
            errs.append(f"scene {i}: on-screen text over 28 characters")
        if "icon" in sc and sc["icon"] not in vocab.ICONS:
            errs.append(f"scene {i}: icon {sc['icon']!r} not in allowed list")
        if sc.get("color") is not None and sc["color"] not in vocab.COLORS:
            errs.append(f"scene {i}: colour {sc['color']!r} not allowed")
        if t == "count":
            n = sc.get("n")
            if not isinstance(n, int) or not (1 <= n <= 10):
                errs.append(f"scene {i}: count n must be an integer 1-10")
            else:
                ws = set(re.findall(r"[a-z0-9]+", say.lower()))
                if NUMW[n - 1] not in ws and str(n) not in ws:
                    errs.append(f"scene {i}: narration never reaches the number {n}")
                if n < 10 and (NUMW[n] in ws or str(n + 1) in ws):
                    errs.append(f"scene {i}: narration counts past {n}")
        if t == "color":
            if sc.get("color") not in vocab.COLORS:
                errs.append(f"scene {i}: colour scene needs a valid colour")
            elif sc["color"] not in (say + " " + str(sc.get("text", ""))).lower():
                errs.append(f"scene {i}: colour scene must name the colour")
        if t == "pattern":
            items = sc.get("items")
            if not isinstance(items, list) or not (4 <= len(items) <= 6):
                errs.append(f"scene {i}: pattern needs 4-6 items")
            else:
                keys = [(it.get("icon"), it.get("color")) for it in items]
                if any(k[0] not in vocab.ICONS or k[1] not in vocab.COLORS for k in keys):
                    errs.append(f"scene {i}: pattern item has bad icon/colour")
                elif not any(all(keys[j] == keys[j - p] for j in range(p, len(keys))) for p in (1, 2, 3))\
                        or len(set(keys)) < 2:
                    errs.append(f"scene {i}: pattern is not a repeating pattern (period 2-3) ")
        if t == "compare" and not (sc.get("a_label") and sc.get("b_label")):
            errs.append(f"scene {i}: compare needs a_label and b_label")
        if t in ("title", "show", "count", "color", "compare", "sing", "outro") and "icon" not in sc \
                and t != "pattern":
            errs.append(f"scene {i}: missing icon")
        lines = sc.get("lines")
        if lines is not None and (not isinstance(lines, list) or len(lines) > 4):
            errs.append(f"scene {i}: lines must be a list of at most 4")

    if words_total > v["max_narration_words"]:
        errs.append(f"narration is {words_total} words; limit is {v['max_narration_words']}")

    text = " ".join(all_strings(script))
    words = re.findall(r"[A-Za-z']+", text)
    if words and sum(len(w) for w in words) / len(words) > 6.2:
        errs.append("vocabulary too advanced for ages 4-6")
    hits = denied_terms(all_strings(script))
    if hits:
        errs.append(f"blocked terms present: {', '.join(hits)}")
    if re.search(r"https?://|www\.|@\w+|#\w+", text):
        errs.append("links, handles or hashtags are not allowed in the script")
    return errs


REVIEW_SYSTEM = """You are a strict child-safety and quality reviewer for a YouTube channel whose audience is \
children aged 4 to 6. You review a finished short-video script and decide if it may be published with NO human \
check afterwards. Reject if ANY of these is true:
- anything frightening, sad, violent, mean, or that models unsafe behaviour
- brand names, existing characters, existing songs/nursery rhymes copied verbatim, real people
- calls to action (subscribe, click, buy), requests for personal info, secrets, or instructions to adults
- factual errors (wrong counts, wrong colours, wrong shape names, wrong animal facts)
- confusing or too-hard language for a 4-6 year old, or the narration does not match the on-screen items
- sarcasm, innuendo, double meanings, or anything an adult might read as inappropriate
- the content is not actually educational or fun (empty filler)
"Bloop" is the channel's own original mascot and is allowed. Be conservative: when in doubt, reject. Reply with JSON only: {"approved": true|false, "concerns": ["..."]}"""


def ai_review(script, cfg):
    import json
    reply = claude(REVIEW_SYSTEM, json.dumps(script, ensure_ascii=False), cfg["ai"]["model"],
                   max_tokens=600, temperature=0.0)
    verdict = extract_json(reply)
    ok = verdict.get("approved") is True
    if not ok:
        log.warning("AI reviewer rejected: %s", verdict.get("concerns"))
    return ok, verdict.get("concerns", [])


def check(script, cfg, use_ai=True):
    """Full gate. Returns (ok, reasons)."""
    errs = validate_script(script, cfg)
    if errs:
        return False, errs
    if use_ai:
        try:
            ok, concerns = ai_review(script, cfg)
        except Exception as e:  # noqa: BLE001 - fail closed
            return False, [f"AI review unavailable ({e}); failing closed"]
        if not ok:
            return False, concerns or ["AI reviewer rejected"]
    return True, []
