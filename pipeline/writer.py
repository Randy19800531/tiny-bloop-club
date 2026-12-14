"""Turns a trend theme into a complete ORIGINAL script (narration + scene list)."""
import json
import random
import re

from . import vocab
from .common import claude, extract_json, load_history, now, recent_formats, recent_themes

SCHEMA_DOC = """Scene objects (use ONLY these types and fields):
- {"type":"title","icon":ICON,"text":"max 4 words","say":"..."}
- {"type":"show","icon":ICON,"color":COLOR?,"text":"one word","say":"..."}
- {"type":"count","icon":ICON,"color":COLOR?,"n":1-10,"text":"5 stars","say":"One, two, three, four, five stars!"}
    (narration MUST count aloud from one up to n, using number words)
- {"type":"color","color":COLOR,"icon":ICON,"text":"Red","say":"..."}   (the icon is drawn in that colour)
- {"type":"compare","icon":ICON,"color":COLOR?,"a_label":"Big","b_label":"Small","say":"..."}  (shows one big, one small)
- {"type":"pattern","items":[{"icon":ICON,"color":COLOR}, 4 to 6 of them],"text":"What comes next?","say":"..."}
    (items must repeat with period 1, 2 or 3; the LAST item is the answer, shown after a '?')
- {"type":"sing","icon":ICON,"color":COLOR?,"lines":["up to 4 short original lyric lines"],"say":"the same lines, chanted"}
- {"type":"outro","icon":ICON,"text":"See you soon!","say":"..."}"""


def system_prompt(cfg):
    mascot = cfg["channel"].get("mascot", "Bloop")
    return f"""You write ORIGINAL 30-50 second educational short videos for children aged 4 to 6. The channel is \
faceless and animated with simple shapes; the channel mascot is a round friendly blob called {mascot} (you may have \
{mascot} greet viewers in the title scene and say goodbye in the outro, nothing more about it).

ALLOWED ICONS: {', '.join(vocab.ICONS)}
ALLOWED COLOURS: {', '.join(vocab.COLORS)}
{SCHEMA_DOC}

RULES
- First scene is "title", last is "outro", 5 to 8 scenes in total, with 2 to 4 body scenes using at least two \
different body types (count/color/compare/pattern/show/sing).
- Narration: at most 90 words in total, at most 25 words per scene, sentences of 10 words or fewer, very simple \
words, warm, calm and a little silly. Speak TO the child ("Can you count with me?").
- Everything must be factually correct: the counts match n, colour words match the colour, shape and animal facts \
are right, patterns are consistent.
- Everything must be original: no brand, character, channel, person or song names; do not reuse any existing song or \
nursery rhyme; invent new lyrics.
- Nothing scary, sad, mean, or unsafe. No calls to action (never ask anyone to subscribe, like, click, buy, tell or \
ask parents). No hashtags, emoji, links or @handles.
- Use only the allowed icons/colours exactly as spelled. Do not invent new fields.

Reply with ONE JSON object and nothing else:
{{"title": "friendly curious title, max 60 characters", "theme": "short theme", "learning_goal": "one line",
 "description": "1-2 calm sentences for parents", "tags": ["up to 8 simple tags"], "scenes": [ ... ]}}"""


def _tokens(s):
    return set(re.findall(r"[a-z]+", s.lower())) - {"the", "a", "and", "with", "for", "of", "to", "in"}


def pick_theme(themes, cfg):
    """Prefer popular themes that we have not made recently."""
    avoid = recent_themes(cfg["publish"]["dedupe_days"])
    avoid_tokens = [_tokens(a) for a in avoid]

    def fresh(th):
        tk = _tokens(th["theme"])
        return all(len(tk & a) / max(1, len(tk | a)) < 0.5 for a in avoid_tokens)

    pool = [t for t in themes if fresh(t)] or themes
    if not pool:
        raise RuntimeError("no themes available")
    return random.choice(pool[:5])


def write_script(cfg, theme, feedback=None):
    user = {
        "theme": theme,
        "do_not_repeat_these_recent_themes": recent_themes(cfg["publish"]["dedupe_days"]),
        "recent_body_formats_used": recent_formats(),
        "fix_these_problems_from_the_previous_attempt": feedback or [],
        "today": now().strftime("%Y-%m-%d"),
    }
    reply = claude(system_prompt(cfg), json.dumps(user, ensure_ascii=False), cfg["ai"]["model"],
                   max_tokens=2500, temperature=1.0)
    return extract_json(reply)


def formats_of(script):
    return [s["type"] for s in script["scenes"] if s["type"] not in ("title", "outro")]
