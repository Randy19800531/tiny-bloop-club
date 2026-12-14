#!/usr/bin/env python3
"""Autonomous channel runner.
  python run.py post                 full cycle: trends -> script -> safety -> render -> upload
  python run.py post --dry-run       everything except the upload
  python run.py post --stub --no-voice --dry-run   offline self-test (no API keys, no network)
  python run.py scout                refresh the trend list only
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline import audio, render, safety, scout, upload, writer
from pipeline.common import (DATA, OUT, ROOT, add_history, load_config, log, now, recent_uploads,
                             setup_logging)


def paused():
    return (ROOT / "PAUSE").exists() or os.environ.get("KIDSTUBE_PAUSED") == "1"


def probe(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height",
                        "-show_entries", "format=duration,size", "-of", "json", str(path)],
                       capture_output=True, text=True, timeout=60)
    j = json.loads(p.stdout)
    v = [s for s in j["streams"] if s["codec_type"] == "video"]
    a = [s for s in j["streams"] if s["codec_type"] == "audio"]
    return {"duration": float(j["format"]["duration"]), "size": int(j["format"]["size"]),
            "w": v[0]["width"], "h": v[0]["height"], "has_audio": bool(a)}


def verify(path, cfg):
    info = probe(path)
    problems = []
    if info["duration"] > 59.5:
        problems.append(f"too long: {info['duration']:.1f}s")
    if info["duration"] < cfg["video"]["min_seconds"] - 1:
        problems.append(f"too short: {info['duration']:.1f}s")
    if (info["w"], info["h"]) != (cfg["video"]["out_width"], cfg["video"]["out_height"]):
        problems.append(f"wrong size {info['w']}x{info['h']}")
    if not info["has_audio"]:
        problems.append("no audio track")
    if info["size"] > 120 * 1024 * 1024:
        problems.append("file too large")
    return info, problems


def build_video(cfg, script, args):
    scenes_in = script["scenes"]
    voices = None
    if not args.no_voice:
        voices = [audio.speak(sc["say"], cfg) for sc in scenes_in]
        if any(v is None for v in voices):
            log.error("no working voice engine (edge-tts / espeak-ng)")
            voices = None
    scenes, total, events = render.plan(script, voices, cfg)
    seed = int(hashlib.sha256(script["title"].encode()).hexdigest()[:8], 16)
    track = audio.mix_track(total, [(s["start"] + 0.3, v) for s, v in zip(scenes, voices)] if voices else [],
                            events, cfg, seed)
    OUT.mkdir(exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", script["title"].lower()).strip("-")[:40]
    mp4 = OUT / f"{now():%Y%m%d-%H%M}-{slug}.mp4"
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "mix.wav"
        audio.write_wav(wav, track)
        render.render_video(scenes, total, wav, mp4, cfg, seed)
    return mp4, voices is not None, scenes, seed


def cmd_post(args):
    cfg = load_config()
    if paused():
        log.warning("PAUSE switch is on - not posting")
        return 0
    live = not args.dry_run
    if live and (args.stub or args.no_ai_review or args.no_voice):
        log.error("--stub/--no-ai-review/--no-voice are test options and need --dry-run")
        return 2
    if live and len(recent_uploads(7)) >= cfg["schedule"]["weekly_cap"]:
        log.warning("weekly upload cap reached - skipping")
        return 0

    script, theme = None, None
    if args.stub:
        script = json.load(open(DATA / "sample_script.json", encoding="utf-8"))
        ok, reasons = safety.check(script, cfg, use_ai=False)
        if not ok:
            log.error("stub script rejected: %s", reasons)
            return 1
    else:
        themes = scout.get_trends(cfg, force=args.refresh_trends)
        theme = writer.pick_theme(themes, cfg)
        log.info("theme: %s", theme["theme"])
        feedback = None
        for attempt in range(1, cfg["ai"]["max_attempts"] + 1):
            try:
                cand = writer.write_script(cfg, theme, feedback)
            except Exception as e:  # noqa: BLE001
                log.warning("script attempt %d failed: %s", attempt, e)
                feedback = [str(e)[:200]]
                continue
            ok, reasons = safety.check(cand, cfg, use_ai=not args.no_ai_review)
            if ok:
                script = cand
                break
            log.warning("attempt %d rejected: %s", attempt, reasons)
            feedback = reasons
        if script is None:
            log.error("no script passed the safety gate; skipping this slot (nothing published)")
            return 1

    mp4, has_voice, scenes, seed = build_video(cfg, script, args)
    info, problems = verify(mp4, cfg)
    log.info("video %s: %.1fs %dx%d %.1f MB", mp4.name, info["duration"], info["w"], info["h"],
             info["size"] / 1e6)
    if live and cfg["audio"]["require_voice_for_upload"] and not has_voice:
        problems.append("no narration voice (set up edge-tts)")
    if problems:
        log.error("video failed checks: %s", problems)
        return 1
    if args.previews:
        render.preview_frames(scenes, cfg, seed, args.previews)

    entry = {"created": now().isoformat(), "theme": script["theme"], "title": script["title"],
             "formats": writer.formats_of(script), "uploaded": False, "file": mp4.name}
    if live:
        res = upload.upload(mp4, upload.build_metadata(script, cfg))
        entry.update(uploaded=True, video_id=res.get("id"), privacy=cfg["publish"]["privacy"])
        for old in sorted(OUT.glob("*.mp4"))[:-6]:
            old.unlink(missing_ok=True)
    add_history(entry)
    log.info("done: %s", "uploaded " + str(entry.get("video_id")) if live else "dry run (not uploaded)")
    return 0


def main():
    setup_logging()
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["post", "scout"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stub", action="store_true")
    ap.add_argument("--no-voice", action="store_true")
    ap.add_argument("--no-ai-review", action="store_true")
    ap.add_argument("--refresh-trends", action="store_true")
    ap.add_argument("--previews", metavar="DIR")
    args = ap.parse_args()
    if args.command == "scout":
        cfg = load_config()
        for t in scout.get_trends(cfg, force=True):
            print("-", t["theme"], f"[{t.get('format')}]")
        return 0
    return cmd_post(args)


if __name__ == "__main__":
    sys.exit(main())
