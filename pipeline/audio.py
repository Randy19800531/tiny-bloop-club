"""Narration (text-to-speech) and original synthesized music + sound effects."""
import os
import shutil
import subprocess
import sys
import tempfile
import wave

import numpy as np

from .common import log

SR = 24000


# ------------------------------------------------------------------ narration
def _decode(path):
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
        capture_output=True, timeout=120)
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError("could not decode speech audio")
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def _edge(text, cfg, tmp):
    mp3 = os.path.join(tmp, "v.mp3")
    cmd = [sys.executable, "-m", "edge_tts", "--voice", cfg["audio"]["voice"],
           f"--rate={cfg['audio']['rate']}", "--text", text, "--write-media", mp3]
    subprocess.run(cmd, check=True, capture_output=True, timeout=90)
    return _decode(mp3)


def _espeak(text, cfg, tmp):
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    if not exe:
        raise RuntimeError("espeak not installed")
    wav = os.path.join(tmp, "v.wav")
    subprocess.run([exe, "-v", "en-us+f3", "-s", "135", "-p", "75", "-w", wav, text],
                   check=True, capture_output=True, timeout=60)
    return _decode(wav)


def speak(text, cfg):
    """Return float32 mono samples at SR, or None if no voice engine works."""
    mode = cfg["audio"]["tts"]
    order = {"auto": [_edge, _espeak], "edge": [_edge], "espeak": [_espeak], "none": []}[mode]
    with tempfile.TemporaryDirectory() as tmp:
        for fn in order:
            try:
                return fn(text, cfg, tmp)
            except Exception as e:  # noqa: BLE001
                log.warning("TTS backend %s failed: %s", fn.__name__, e)
    return None


# ------------------------------------------------------------------ music (original, generated)
def _note(freq, dur, vol=1.0, bright=1.0):
    n = int(SR * dur)
    t = np.arange(n) / SR
    tone = (np.sin(2 * np.pi * freq * t) + 0.28 * bright * np.sin(4 * np.pi * freq * t)
            + 0.08 * bright * np.sin(6 * np.pi * freq * t))
    env = np.exp(-t / 0.32)
    env *= np.minimum(1.0, t / 0.006)
    env *= np.minimum(1.0, (dur - t) / 0.05)
    return (tone * env * vol).astype(np.float32)


def _add(buf, start_s, arr):
    i = int(start_s * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(arr))
    buf[i:j] += arr[: j - i]


def make_music(duration, seed):
    rng = np.random.default_rng(seed)
    buf = np.zeros(int(duration * SR) + SR, dtype=np.float32)
    bpm = int(rng.choice([92, 100, 108]))
    beat = 60.0 / bpm
    eighth = beat / 2
    pent = [0, 2, 4, 7, 9]
    root_midi = 60 + int(rng.choice([0, 2, 5, 7]))       # key varies per video
    progression = [0, 9, 5, 7]                            # I vi IV V (semitone offsets of the root)

    def hz(m):
        return 440.0 * 2 ** ((m - 69) / 12)

    idx = 2
    t = 0.0
    step = 0
    while t < duration:
        if rng.random() < 0.14:
            t += eighth
            step += 1
            continue
        idx = int(np.clip(idx + rng.choice([-2, -1, 0, 1, 1, 2]), 0, 9))
        octave, deg = divmod(idx, 5)
        midi = root_midi + 12 * octave + pent[deg]
        length = eighth * (2 if rng.random() < 0.35 else 1)
        _add(buf, t, _note(hz(midi), length * 1.5, 0.55))
        t += length
        step += 1
    bar = beat * 4
    k = 0
    while k * beat * 2 < duration:
        bar_idx = int((k * beat * 2) // bar) % 4
        root = root_midi - 12 + progression[bar_idx]
        _add(buf, k * beat * 2, _note(hz(root), beat * 1.8, 0.5, bright=0.2))
        if k % 2 == 1:
            _add(buf, k * beat * 2, _note(hz(root + 7), beat * 1.2, 0.25, bright=0.2))
        k += 1
    return buf[: int(duration * SR)]


def _pop(freq, vol=0.5):
    n = int(SR * 0.14)
    t = np.arange(n) / SR
    f = freq * (1 + 0.6 * np.exp(-t / 0.02))
    ph = 2 * np.pi * np.cumsum(f) / SR
    return (np.sin(ph) * np.exp(-t / 0.05) * vol).astype(np.float32)


def _ding(freq, vol=0.35):
    n = int(SR * 0.5)
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * freq * t) + 0.4 * np.sin(2 * np.pi * freq * 2.01 * t)
    return (s * np.exp(-t / 0.18) * vol).astype(np.float32)


def mix_track(total_s, voices, events, cfg, seed):
    """voices: list of (start_seconds, samples); events: list of (time_s, kind, index)."""
    n = int(total_s * SR)
    music = make_music(total_s, seed) * cfg["audio"]["music_volume"]
    voice = np.zeros(n + SR, dtype=np.float32)
    for start, arr in voices:
        _add(voice, start, arr)
    voice = voice[:n]

    active = (np.abs(voice) > 0.02).astype(np.float32)
    win = int(0.3 * SR)
    smooth = np.convolve(active, np.ones(win, dtype=np.float32) / win, mode="same")
    duck = 1.0 - 0.55 * np.clip(smooth * 2.0, 0, 1)
    out = music * duck + voice

    sfx = np.zeros(n + SR, dtype=np.float32)
    for t, kind, i in events:
        if kind == "pop":
            _add(sfx, t, _pop(480 * 2 ** (i / 12 * 1.5)))
        elif kind == "ding":
            _add(sfx, t, _ding(784))
    out = out + sfx[:n] * 0.55
    peak = float(np.max(np.abs(out))) or 1.0
    if peak > 0.92:
        out = out * (0.92 / peak)
    return out


def write_wav(path, samples):
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
