"""In-house music bed (rights-clean: generated here, owned by the channel).

A light, warm, forward-moving bed: soft pad chords + muted plucked arpeggio +
gentle pulse. Deliberately quiet and mid-free so the narration sits on top.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 48000
# A minor -> F -> C -> G, a hopeful "rise" progression
CHORDS = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _env(n, a, r):
    e = np.ones(n)
    ai, ri = min(int(a * SR), n // 2), min(int(r * SR), n // 2)
    e[:ai] = np.linspace(0, 1, ai)
    if ri:
        e[-ri:] = np.linspace(1, 0, ri)
    return e


def make_bed(seconds: float, out: Path, bpm: float = 96, seed: int = 7) -> Path:
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    mix = np.zeros((n, 2))
    beat = 60 / bpm
    bar = beat * 4
    t_bar = np.arange(int(bar * 2 * SR)) / SR  # each chord lasts 2 bars
    i = 0
    pos = 0
    while pos < n:
        ch = CHORDS[i % len(CHORDS)]
        seg = min(len(t_bar), n - pos)
        tt = t_bar[:seg]
        pad = np.zeros(seg)
        for m in ch:
            f = hz(m)
            # detuned saw-ish pad, softened (3 partials)
            for det in (-0.12, 0.12):
                ff = f * 2 ** (det / 12)
                pad += (np.sin(2 * np.pi * ff * tt) + 0.3 * np.sin(4 * np.pi * ff * tt)
                        + 0.12 * np.sin(6 * np.pi * ff * tt))
        pad *= _env(seg, 0.8, 0.8)[:seg] * 0.05
        mix[pos:pos + seg, 0] += pad
        mix[pos:pos + seg, 1] += pad
        # plucked arpeggio, 8th notes, alternating pan
        step = beat / 2
        notes = ch + [ch[0] + 12, ch[1] + 12]
        k = 0
        while k * step < seg / SR:
            st = pos + int(k * step * SR)
            ln = int(0.45 * SR)
            if st + ln > n:
                break
            tt2 = np.arange(ln) / SR
            m = notes[[0, 2, 1, 3, 4, 2, 3, 1][k % 8]] + 12
            tone = np.sin(2 * np.pi * hz(m) * tt2) * np.exp(-tt2 * 9) * 0.045
            pan = 0.35 if k % 2 else 0.65
            mix[st:st + ln, 0] += tone * (1 - pan)
            mix[st:st + ln, 1] += tone * pan
            k += 1
        # soft pulse on beats (felt kick) from bar 2 of the whole piece
        if i > 0:
            for b in range(8):
                st = pos + int(b * beat * SR)
                ln = int(0.18 * SR)
                if st + ln > n:
                    break
                tt3 = np.arange(ln) / SR
                kick = np.sin(2 * np.pi * (55 + 40 * np.exp(-tt3 * 30)) * tt3) * np.exp(-tt3 * 18) * 0.10
                mix[st:st + ln] += kick[:, None]
        pos += seg
        i += 1
    # fades + tiny noise floor for air
    mix += rng.normal(0, 0.0015, mix.shape)
    mix *= _env(n, 1.5, 3.0)[:, None]
    mix /= max(1e-9, np.abs(mix).max()) / 0.7
    pcm = (mix * 32767).astype(np.int16)
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return out
