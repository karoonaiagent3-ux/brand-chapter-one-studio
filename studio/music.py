"""In-house score and sound design (rights-clean: generated here, owned by the channel).

Instead of one quiet loop, the music follows the story, the way brand-documentary channels
build energy:
  hook (cold open)   tense drone, ticking hats, a riser into the first chapter
  chapter 1          kick + bass + plucked arpeggio
  chapter 2          + clap on 2 and 4, eighth-note hats, moving bass
  chapter 3 onward   + sixteenth hats, brighter arpeggio, driving bass
  takeaway           breakdown: pads only, so the payoff line lands
  outro              the groove returns and ends on a hit
Sound effects mark the edit: a whoosh on every scene change, an impact on years, numbers
and chapter cards, and a riser before each chapter.

make_bed() keeps the old call signature (no cues: plain groove at level 1).
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 48000
PROG = {  # A minor
    "calm":  [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]],   # Am F C G
    "tense": [[57, 60, 64], [53, 57, 60], [50, 53, 57], [52, 56, 59]],   # Am F Dm E
}


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _write(x: np.ndarray, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return out


def _add(buf, start_s, sig, pan=0.5, gain=1.0):
    st = int(start_s * SR)
    if st >= len(buf) or st + len(sig) <= 0:
        return
    if st < 0:
        sig, st = sig[-st:], 0
    sig = sig[:len(buf) - st] * gain
    buf[st:st + len(sig), 0] += sig * (1 - pan) * 2 * 0.5 ** 0.5
    buf[st:st + len(sig), 1] += sig * pan * 2 * 0.5 ** 0.5


# ---------- instruments (mono numpy arrays) ----------
_rng = np.random.default_rng(7)


def kick(level=1.0):
    t = np.arange(int(0.32 * SR)) / SR
    f = 48 + 90 * np.exp(-t * 28)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t * 9) * 0.9 * level


def clap():
    t = np.arange(int(0.22 * SR)) / SR
    n = _rng.normal(0, 1, len(t))
    n = n - np.concatenate([[0], n[:-1]]) * 0.6           # brighten
    env = np.exp(-t * 22) + 0.5 * np.exp(-((t - 0.012) ** 2) / 1e-5) + 0.4 * np.exp(-((t - 0.024) ** 2) / 1e-5)
    return n * env * 0.22


def hat(open_=False):
    t = np.arange(int((0.18 if open_ else 0.05) * SR)) / SR
    n = _rng.normal(0, 1, len(t))
    n = np.diff(np.concatenate([[0], n]))                 # high-pass
    return n * np.exp(-t * (18 if open_ else 70)) * 0.07


def bass(m, dur):
    t = np.arange(int(dur * SR)) / SR
    f = hz(m)
    x = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.12 * np.sin(6 * np.pi * f * t)
    env = np.minimum(1, t / 0.01) * np.exp(-t * 2.2)
    return x * env * 0.28


def pluck(m, dur=0.4, bright=1.0):
    t = np.arange(int(dur * SR)) / SR
    f = hz(m)
    x = np.sin(2 * np.pi * f * t) + 0.4 * bright * np.sin(4 * np.pi * f * t) + 0.15 * bright * np.sin(6 * np.pi * f * t)
    return x * np.exp(-t * 10) * 0.07


def pad(chord, dur, bright=0.3):
    t = np.arange(int(dur * SR)) / SR
    x = np.zeros_like(t)
    for m in chord:
        for det in (-0.1, 0.1):
            f = hz(m) * 2 ** (det / 12)
            x += np.sin(2 * np.pi * f * t) + bright * np.sin(4 * np.pi * f * t)
    a = min(len(t) // 2, int(0.6 * SR))
    env = np.ones_like(t); env[:a] = np.linspace(0, 1, a); env[-a:] = np.linspace(1, 0, a)
    return x * env * 0.035


def drone(dur):
    t = np.arange(int(dur * SR)) / SR
    x = np.sin(2 * np.pi * hz(33) * t) * 0.6 + np.sin(2 * np.pi * hz(45) * t * 1.0015) * 0.4
    x *= 0.8 + 0.2 * np.sin(2 * np.pi * 0.25 * t)
    a = min(len(t) // 2, SR)
    env = np.ones_like(t); env[:a] = np.linspace(0, 1, a); env[-a:] = np.linspace(1, 0, a)
    return x * env * 0.12


# ---------- sound effects ----------
def whoosh(dur=0.55):
    t = np.arange(int(dur * SR)) / SR
    n = _rng.normal(0, 1, len(t))
    # sweep a resonant band from low to high by mixing progressively brighter noise
    bright = np.diff(np.concatenate([[0], n]))
    k = t / dur
    x = n * (1 - k) * 0.5 + bright * k * 0.9
    env = np.sin(np.pi * np.clip(k, 0, 1)) ** 2
    return x * env * 0.16


def impact():
    t = np.arange(int(1.1 * SR)) / SR
    f = 38 + 70 * np.exp(-t * 12)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3.2)
    n = _rng.normal(0, 1, len(t)) * np.exp(-t * 30)
    return (boom * 0.75 + n * 0.25) * 0.55


def riser(dur=1.8):
    t = np.arange(int(dur * SR)) / SR
    f = 200 * 2 ** (3 * t / dur)
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.25
    n = np.diff(np.concatenate([[0], _rng.normal(0, 1, len(t))])) * 0.5
    env = (t / dur) ** 2.2
    return (tone + n) * env * 0.22


def tick():
    t = np.arange(int(0.03 * SR)) / SR
    return np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 160) * 0.12


# ---------- arrangement ----------
def plan_levels(cues: list[dict], seconds: float) -> list[tuple[float, str]]:
    """[(start_time, section)] with section in hook, l1, l2, l3, break, outro."""
    out, chapters = [(0.0, "hook")], 0
    last_open = max((i for i, c in enumerate(cues) if c["type"] == "cold_open"), default=0)
    for i, c in enumerate(cues):
        if c["type"] == "chapter":
            chapters += 1
            out.append((c["t"], {1: "l1", 2: "l2"}.get(chapters, "l3")))
        elif c["type"] == "cold_open" and i == last_open and i > 0:
            out.append((c["t"], "break"))
        elif c["type"] == "outro":
            out.append((c["t"], "outro"))
    if len(out) == 1:                       # a script without chapters: groove after the hook
        out.append((min(8.0, seconds / 6), "l1"))
    return out


def make_score(seconds: float, cues: list[dict], music_out: Path, sfx_out: Path, bpm: float = 112) -> tuple[Path, Path]:
    n = int(seconds * SR)
    mus = np.zeros((n, 2)); sfx = np.zeros((n, 2))
    beat = 60 / bpm; bar = beat * 4
    levels = plan_levels(cues, seconds)

    def section(t):
        s = "hook"
        for t0, name in levels:
            if t >= t0 - 1e-6:
                s = name
        return s

    nbars = int(seconds / bar) + 1
    for b in range(nbars):
        t0 = b * bar
        sec = section(t0 + 0.01)
        prog = PROG["tense" if sec in ("hook", "l3") else "calm"]
        ch = prog[(b // 1) % 4]
        root = ch[0] - 24
        if sec == "hook":
            _add(mus, t0, drone(bar + 0.3), gain=1.0)
            for s16 in range(16):
                _add(mus, t0 + s16 * beat / 4, hat(), pan=0.6, gain=0.3 if s16 % 4 else 0.55)
            continue
        if sec == "break":
            _add(mus, t0, pad(ch, bar + 0.4, 0.5), gain=1.4)
            for k in range(8):
                _add(mus, t0 + k * beat / 2, pluck(ch[k % 3] + 12, 0.5, 0.6), pan=0.3 + 0.4 * (k % 2), gain=0.7)
            continue
        lvl = {"l1": 1, "l2": 2, "l3": 3, "outro": 2}[sec]
        _add(mus, t0, pad(ch, bar + 0.4, 0.3 + 0.15 * lvl), gain=1.0)
        for q in range(4):                                   # kick
            if q in (0, 2) or lvl >= 3:
                _add(mus, t0 + q * beat, kick())
        if lvl >= 2:                                         # clap on 2 and 4
            for q in (1, 3):
                _add(mus, t0 + q * beat, clap(), pan=0.5)
        hats = {1: 0, 2: 8, 3: 16}[lvl]
        for k in range(hats):
            _add(mus, t0 + k * bar / hats, hat(open_=(k % (hats // 2) == hats // 2 - 1) if hats else False),
                 pan=0.65, gain=0.8 if k % 2 else 1.0)
        step = beat if lvl == 1 else beat / 2                # bass
        for k in range(int(bar / step)):
            m = root + (12 if (lvl == 3 and k % 2) else 0)
            _add(mus, t0 + k * step, bass(m, step * 0.95))
        arp = ch + [ch[0] + 12, ch[1] + 12]
        steps = 8 if lvl < 3 else 16                         # plucked arpeggio
        for k in range(steps):
            m = arp[[0, 2, 1, 3, 4, 2, 3, 1][k % 8]] + (24 if lvl == 3 else 12)
            _add(mus, t0 + k * bar / steps, pluck(m, 0.35, 0.6 + 0.3 * lvl), pan=0.3 + 0.4 * (k % 2), gain=0.9)

    # transitions: riser into each new section, crash-like impact on its downbeat
    for t0, name in levels[1:]:
        _add(sfx, t0 - 1.8, riser(1.8), gain=0.9)
    # sound design on the edit
    for i, c in enumerate(cues):
        if i > 0:
            _add(sfx, c["t"] - 0.3, whoosh(), pan=0.35 + 0.3 * (i % 2))
        if c["type"] in ("year", "stat", "chapter"):
            _add(sfx, c["t"] + 0.05, impact(), gain=1.0)
        if c["type"] == "timeline":
            for k in range(c.get("items", 3)):
                _add(sfx, c["t"] + 0.9 + k * 0.55, tick(), pan=0.5)
    # ending: last bar resolves on a hit
    _add(sfx, max(0.0, seconds - 2.6), impact(), gain=0.9)

    fade = np.ones(n); a = int(1.2 * SR); r = int(2.5 * SR)
    fade[:a] = np.linspace(0, 1, a); fade[-r:] = np.linspace(1, 0, r)
    mus *= fade[:, None]
    mus /= max(1e-9, np.abs(mus).max()) / 0.7
    sfx /= max(1e-9, np.abs(sfx).max()) / 0.6
    return _write(mus, music_out), _write(sfx, sfx_out)


def make_bed(seconds: float, out: Path, bpm: float = 96, seed: int = 7) -> Path:
    """Old single-file call: groove without story cues (kept for previews and tests)."""
    m, _ = make_score(seconds, [], out, out.with_name(out.stem + "-sfx.wav"), bpm=bpm)
    return m
