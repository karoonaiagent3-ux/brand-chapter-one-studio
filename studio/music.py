"""In-house score and sound design (rights-clean: generated here, owned by the channel).

Style: slow cinematic "space documentary" score, written for this channel. Pipe-organ
chords, a clock that ticks on every beat, a repeating piano/celesta figure that grows
denser as the story builds, deep sub drones and long crescendo swells. It is an original
composition: own chord loop (D minor, i-VI-III-VII), own 3+3+2 figure; it does not quote
any film theme.

The music follows the story:
  hook (cold open)   sub drone + clock tick + a single high organ note: suspense
  chapter 1          soft organ chords join, slow figure in quarter notes
  chapter 2          figure in eighths, organ pedal, strings swell, choir, big drums in 3+3+2,
                     low brass blast every 4 bars
  chapter 3 onward   figure in sixteenths, full organ, driving eighth-note drums with fills,
                     choir every bar, brass, big swell each 2 bars
  every chapter      timpani roll into a brass + drum landing on the downbeat
  takeaway           breakdown: everything drops to organ + tick so the payoff line lands
  outro              full organ swell that resolves and rings out
Sound effects are softer and wider than before: an airy whoosh on scene changes, a deep
boom on years, numbers and chapter cards, a reverse swell before each chapter.

make_bed() keeps the old call signature (no cues).
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 48000
# D minor loop, i - VI - III - VII  (Dm  Bb  F  C), voiced around middle C
PROG = [[62, 65, 69], [58, 62, 65], [60, 65, 69], [60, 64, 67]]
BASS = [38, 34, 41, 36]   # D2 Bb1 F2 C2
FIG = [0, 1, 2, 0, 1, 2, 3, 1]   # 3+3+2 grouping over chord tones (+ octave)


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


def _env(n, a, r):
    e = np.ones(n); a = min(n // 2, int(a * SR)); r = min(n // 2, int(r * SR))
    if a: e[:a] = np.linspace(0, 1, a) ** 1.5
    if r: e[-r:] = np.linspace(1, 0, r) ** 1.5
    return e


_rng = np.random.default_rng(7)


# ---------- instruments (mono numpy arrays) ----------
def organ(notes, dur, stops=(1.0, 0.6, 0.35, 0.25, 0.12), att=0.9, rel=1.4):
    """Additive pipe organ: 8', 4', 2 2/3', 2', 1 3/5'-ish ranks, slight chorus and wind."""
    t = np.arange(int(dur * SR)) / SR
    x = np.zeros_like(t)
    mult = (1, 2, 3, 4, 5)
    for m in notes:
        f = hz(m)
        for k, g in zip(mult, stops):
            if f * k > 9000 or not g:
                continue
            for det in (-0.0012, 0.0012):
                x += g * np.sin(2 * np.pi * f * k * (1 + det) * t + k)
    x *= 1 + 0.03 * np.sin(2 * np.pi * 5.1 * t)          # wind tremor
    return x * _env(len(t), att, rel) * 0.022


def pedal(m, dur):
    t = np.arange(int(dur * SR)) / SR
    f = hz(m)
    x = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(4 * np.pi * f * t) + 0.18 * np.sin(6 * np.pi * f * t)
    return x * _env(len(t), 0.6, 1.0) * 0.16


def sub(dur):
    t = np.arange(int(dur * SR)) / SR
    x = np.sin(2 * np.pi * hz(26) * t) * 0.7 + np.sin(2 * np.pi * hz(38) * 1.002 * t) * 0.35
    x *= 0.85 + 0.15 * np.sin(2 * np.pi * 0.12 * t)
    return x * _env(len(t), 2.0, 2.0) * 0.2


def keys(m, dur=1.6, bright=0.6):
    """Felt piano / celesta-like note for the repeating figure."""
    t = np.arange(int(dur * SR)) / SR
    f = hz(m)
    x = (np.sin(2 * np.pi * f * t) + 0.35 * bright * np.sin(4 * np.pi * f * t) * np.exp(-t * 3)
         + 0.12 * bright * np.sin(6 * np.pi * f * t) * np.exp(-t * 6))
    env = np.minimum(1, t / 0.004) * np.exp(-t * 2.4)
    return x * env * 0.055


def strings(chord, dur):
    """Slow bowed swell: detuned saw-ish ensemble, soft filter by harmonic roll-off."""
    t = np.arange(int(dur * SR)) / SR
    x = np.zeros_like(t)
    for m in chord:
        for det in (-0.08, 0.0, 0.08):
            f = hz(m) * 2 ** (det / 12)
            for k in range(1, 7):
                x += np.sin(2 * np.pi * f * k * t + det * 40 + k) / k ** 1.3
    swell = (t / dur) ** 1.8                                 # crescendo across the swell
    return x * swell * _env(len(t), 0.2, 0.5) * 0.012


def clock_tick(accent=False):
    t = np.arange(int(0.05 * SR)) / SR
    n = _rng.normal(0, 1, len(t))
    n = np.convolve(np.diff(np.concatenate([[0], n])), np.ones(3) / 3, mode="same")   # woody, not hissy
    body = np.sin(2 * np.pi * (1900 if accent else 1500) * t) * 0.7
    return (n * 0.3 + body) * np.exp(-t * 140) * (0.09 if accent else 0.06)


def taiko(level=1.0, pitch=1.0):
    """Big low drum (taiko / orchestral tom): pitch drop, skin noise, long body."""
    t = np.arange(int(1.4 * SR)) / SR
    f = (55 + 70 * np.exp(-t * 18)) * pitch
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4.5)
    skin = np.convolve(_rng.normal(0, 1, len(t)), np.ones(12) / 12, mode="same") * np.exp(-t * 35) * 2.2
    return (body * 0.85 + skin * 0.3) * 0.42 * level


def braam(m, dur):
    """Low brass blast: rich harmonics that open up over the first second (filter sweep)."""
    t = np.arange(int(dur * SR)) / SR
    x = np.zeros_like(t)
    open_ = np.minimum(1, t / 0.9)
    for note in (m, m + 7, m + 12):
        for det in (-0.06, 0.06):
            f = hz(note) * 2 ** (det / 12)
            for k in range(1, 14):
                if f * k > 6000:
                    break
                g = (1 / k) * np.clip(open_ * 14 - k + 1, 0, 1)   # higher harmonics arrive later
                x += g * np.sin(2 * np.pi * f * k * t + k * 0.7)
    return x * _env(len(t), 0.05, 1.2) * 0.03


def choir(chord, dur):
    """Wordless 'ah' choir: harmonics shaped by vowel formants, slow vibrato, swelling."""
    t = np.arange(int(dur * SR)) / SR
    x = np.zeros_like(t)
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.2 * t)
    for m in chord:
        for det in (-0.12, 0.0, 0.12):
            f = hz(m) * 2 ** (det / 12)
            for k in range(1, 16):
                fk = f * k
                if fk > 5000:
                    break
                g = (np.exp(-((fk - 750) / 260) ** 2) + 0.6 * np.exp(-((fk - 1150) / 300) ** 2)
                     + 0.25 * np.exp(-((fk - 2700) / 500) ** 2) + 0.15 / k)
                x += g * np.sin(2 * np.pi * fk * vib * t + det * 30 + k)
    return x * _env(len(t), dur * 0.45, 1.0) * 0.02


def roll(dur=1.6):
    """Timpani-style roll that crescendos into a downbeat."""
    out = np.zeros(int((dur + 1.4) * SR))
    n_hits = int(dur * 14)
    for k in range(n_hits):
        p = k / n_hits
        sig = taiko(0.15 + 0.6 * p ** 2, 0.9)
        st = int(k / 14 * SR)
        out[st:st + len(sig)] += sig[:len(out) - st]
    return out


# ---------- sound effects ----------
def whoosh(dur=0.9):
    t = np.arange(int(dur * SR)) / SR
    n = _rng.normal(0, 1, len(t))
    lo = np.convolve(n, np.ones(24) / 24, mode="same")
    k = t / dur
    x = lo * (1 - k) * 1.6 + n * k * 0.25
    return x * np.sin(np.pi * k) ** 2 * 0.12


def impact():
    """Deep cinematic boom with a long tail."""
    t = np.arange(int(2.6 * SR)) / SR
    f = 30 + 45 * np.exp(-t * 6)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.4)
    n = np.convolve(_rng.normal(0, 1, len(t)), np.ones(60) / 60, mode="same") * np.exp(-t * 4) * 3
    return (boom * 0.8 + n * 0.2) * 0.55


def riser(dur=2.4):
    """Reverse-swell: noise and a fifth that bloom into the downbeat."""
    t = np.arange(int(dur * SR)) / SR
    tone = (np.sin(2 * np.pi * hz(74) * t) + 0.6 * np.sin(2 * np.pi * hz(81) * t)) * 0.2
    n = np.convolve(_rng.normal(0, 1, len(t)), np.ones(8) / 8, mode="same") * 0.6
    return (tone + n) * (t / dur) ** 3 * 0.22


def tick():
    return clock_tick(True)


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
    if len(out) == 1:                       # a script without chapters: build after the hook
        out.append((min(8.0, seconds / 6), "l1"))
    return out


def make_score(seconds: float, cues: list[dict], music_out: Path, sfx_out: Path, bpm: float = 80) -> tuple[Path, Path]:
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
        i = b % 4
        ch, root = PROG[i], BASS[i]
        # the clock: every beat, accented on the downbeat (also under the hook)
        for q in range(4):
            _add(mus, t0 + q * beat, clock_tick(q == 0), pan=0.55, gain=0.7 if sec == "break" else 1.0)
        if sec == "hook":
            if b % 2 == 0:
                _add(mus, t0, sub(2 * bar + 1.5), gain=1.0)
            _add(mus, t0, organ([81 if i % 2 == 0 else 79], bar + 1.2, (0.7, 0.3, 0, 0.15, 0)), pan=0.6, gain=0.8)
            continue
        if sec == "break":
            _add(mus, t0, organ(ch, bar + 1.4, (0.8, 0.35, 0.1, 0.1, 0)), pan=0.5, gain=0.8)
            _add(mus, t0, keys(ch[2] + 12, 2.5, 0.3), pan=0.65, gain=0.7)
            continue
        lvl = {"l1": 1, "l2": 2, "l3": 3, "outro": 3}[sec]
        stops = {1: (0.8, 0.4, 0.1, 0.1, 0), 2: (1.0, 0.6, 0.25, 0.2, 0.05), 3: (1.0, 0.7, 0.4, 0.3, 0.15)}[lvl]
        voicing = ch if lvl < 3 else ch + [ch[0] + 12]
        _add(mus, t0, organ(voicing, bar + 1.4, stops), pan=0.5, gain=0.9 + 0.15 * lvl)
        if lvl >= 2:
            _add(mus, t0, pedal(root, bar + 0.8), gain=1.0)
            _add(mus, t0, pedal(root - 12, bar + 0.8), gain=0.5 if lvl == 3 else 0.0)
        if lvl >= 2 and b % 2 == 1:                          # two-bar string swell
            _add(mus, t0 - bar, strings([c + 12 for c in ch], 2 * bar), pan=0.5, gain=0.7 if lvl == 2 else 1.0)
        if b % 4 == 0:
            _add(mus, t0, sub(4 * bar + 1.5), gain=0.6 + 0.15 * lvl)
        # the repeating figure: quarters -> eighths -> sixteenths
        steps = {1: 4, 2: 8, 3: 16}[lvl]
        tones = ch + [ch[0] + 12]
        for k in range(steps):
            m = tones[FIG[k % 8]] + (12 if lvl == 3 else 0)
            pan = 0.35 + 0.3 * (k % 2)
            _add(mus, t0 + k * bar / steps, keys(m, 1.4 if lvl < 3 else 0.7, 0.4 + 0.2 * lvl),
                 pan=pan, gain=1.0 if k % (steps // 4 or 1) == 0 else 0.75)

    # epic layer: drums, low brass, choir; they grow with the chapters
    for b in range(nbars):
        t0 = b * bar
        sec = section(t0 + 0.01)
        if sec in ("hook", "break"):
            if sec == "hook" and b % 2 == 1:                 # a distant drum in the cold open
                _add(mus, t0, taiko(0.45, 0.8), pan=0.5)
            continue
        lvl = {"l1": 1, "l2": 2, "l3": 3, "outro": 3}[sec]
        i = b % 4
        e8 = beat / 2
        if lvl == 1:
            hits = [(0, 0.8)] + ([(6 * e8, 0.5)] if b % 2 else [])
        elif lvl == 2:
            hits = [(0, 1.0), (3 * e8, 0.6), (6 * e8, 0.8)]   # 3+3+2 like the figure
        else:
            hits = [(k * e8, 1.0 if k in (0, 3, 6) else 0.45) for k in range(8)]
        for dt, g in hits:
            _add(mus, t0 + dt, taiko(g, 1.0 if dt else 0.85), pan=0.5 + (0.12 if dt % beat else -0.12))
        if lvl == 3 and b % 2 == 1:                          # 16th-note fill at the end of every 2 bars
            for k in range(4):
                _add(mus, t0 + 3 * beat + k * beat / 4, taiko(0.35 + 0.15 * k, 1.25), pan=0.3 + 0.13 * k)
        if lvl >= 2 and b % 4 == 0:
            _add(mus, t0, braam(BASS[i], 2 * bar), pan=0.5, gain=0.8 if lvl == 2 else 1.1)
        if lvl == 3:
            _add(mus, t0, choir([c + 12 for c in PROG[i]] if b % 2 else PROG[i], bar + 1.2), pan=0.5, gain=1.0)
        elif lvl == 2 and b % 2 == 0:
            _add(mus, t0, choir(PROG[i], 2 * bar + 1.0), pan=0.5, gain=0.7)
    # big landing on every chapter downbeat
    for t0, name in levels[1:]:
        if name in ("l1", "l2", "l3", "outro"):
            _add(mus, t0, braam(BASS[int(t0 / bar) % 4], bar * 1.5), gain=1.0)
            _add(mus, t0, taiko(1.2, 0.75))

    # a long crescendo inside each section, then breathe at the change
    shape = np.ones(n)
    bounds = [t for t, _ in levels] + [seconds]
    for (t0, name), t1 in zip(levels, bounds[1:]):
        a, z = int(t0 * SR), min(n, int(t1 * SR))
        if z > a:
            lo = {"hook": 0.6, "l1": 0.65, "l2": 0.7, "l3": 0.75, "break": 0.85, "outro": 0.85}[name]
            shape[a:z] = np.linspace(lo, 1.0, z - a)
    mus *= shape[:, None]

    for t0, name in levels[1:]:
        _add(sfx, t0 - 2.4, riser(2.4), gain=0.8)
        _add(mus, t0 - 1.6, roll(1.6), gain=0.8)
    for j, c in enumerate(cues):
        if j > 0:
            _add(sfx, c["t"] - 0.45, whoosh(), pan=0.35 + 0.3 * (j % 2))
        if c["type"] in ("year", "stat", "chapter"):
            _add(sfx, c["t"] + 0.05, impact(), gain=1.0)
        if c["type"] == "timeline":
            for k in range(c.get("items", 3)):
                _add(sfx, c["t"] + 0.9 + k * 0.55, tick(), pan=0.5)
    _add(sfx, max(0.0, seconds - 3.5), impact(), gain=0.9)

    # a little room: two short stereo echoes stand in for a hall
    for d, g in ((0.083, 0.22), (0.131, 0.16)):
        k = int(d * SR)
        mus[k:, 0] += mus[:-k, 1] * g
        mus[k:, 1] += mus[:-k, 0] * g

    fade = np.ones(n); a = int(2.0 * SR); r = int(3.5 * SR)
    fade[:a] = np.linspace(0, 1, a); fade[-r:] = np.linspace(1, 0, r)
    mus *= fade[:, None]
    # level by loudness, not peak: sustained organ is denser than a beat, so match the RMS
    # the voice-over-music QC was tuned on (about -21 LUFS), and never peak above 0.7
    rms = float(np.sqrt((mus ** 2).mean())) or 1e-9
    mus *= min(0.078 / rms, 0.7 / max(1e-9, np.abs(mus).max()))
    sfx /= max(1e-9, np.abs(sfx).max()) / 0.6
    return _write(mus, music_out), _write(sfx, sfx_out)


def make_bed(seconds: float, out: Path, bpm: float = 80, seed: int = 7) -> Path:
    """Old single-file call: score without story cues (kept for previews and tests)."""
    m, _ = make_score(seconds, [], out, out.with_name(out.stem + "-sfx.wav"), bpm=bpm)
    return m
