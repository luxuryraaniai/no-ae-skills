"""Free sound effects made with maths, so there is nothing to license. Your own files win: put pop.wav, tick.wav, swish.wav,
whoosh.wav, suck.wav, bloop.wav, impact.wav, shine.wav or riser.wav in a folder and set "sfx": "that/folder"."""
import _lib  # noqa: F401  (packages unpacked by install.py)
import glob
import os
import subprocess as sp

import numpy as np

SR = 48000


def _noise(n, seed=1):
    return np.random.default_rng(seed).standard_normal(n)


def _band(x, lo, hi):
    """noise through a band that may move during the sound"""
    n, N = 1024, len(x)
    out, win = np.zeros(N + n), np.hanning(n)
    f = np.fft.rfftfreq(n, 1 / SR)
    pad = np.concatenate([x, np.zeros(n)])
    for i in range(0, N, n // 2):
        u = i / N
        a, b = (lo(u), hi(u)) if callable(lo) else (lo, hi)
        g = np.exp(-0.5 * (np.log((f + 1) / np.sqrt(a * b)) / (0.5 * np.log(b / a))) ** 2)
        out[i:i + n] += np.fft.irfft(np.fft.rfft(pad[i:i + n] * win) * g, n)
    return out[:N]


def _tone(f, n):
    return np.sin(2 * np.pi * np.cumsum(f) / SR)[:n]


def make(name):
    T = lambda s: np.arange(int(s * SR)) / SR
    if name == "pop":
        t = T(0.12)
        x = _tone(320 + 700 * np.exp(-t * 45), len(t)) * np.exp(-t * 38)
    elif name == "tick":
        t = T(0.09)
        x = _tone(np.full(len(t), 880.0), len(t)) * np.exp(-t * 55) + 0.3 * _tone(np.full(len(t), 1760.0), len(t)) * np.exp(-t * 80)
    elif name == "bloop":
        t = T(0.2)
        x = _tone(240 + 420 * t / 0.2, len(t)) * np.sin(np.pi * t / 0.2) ** 0.7 * np.exp(-t * 7)
    elif name == "swish":
        t = T(0.26)
        x = _band(_noise(len(t)), lambda u: 1500 + 2500 * u, lambda u: 5000 + 6000 * u) * np.sin(np.pi * t / 0.26) ** 2
    elif name == "whoosh":
        t = T(0.5)
        u = t / 0.5
        x = _band(_noise(len(t), 2), lambda u: 180 + 900 * np.sin(np.pi * u), lambda u: 900 + 5000 * np.sin(np.pi * u)) * np.exp(-0.5 * ((u - 0.45) / 0.16) ** 2)
    elif name == "suck":
        t = T(0.34)
        x = _band(_noise(len(t), 3), lambda u: 250 + 900 * u, lambda u: 900 + 3500 * u) * (t / 0.34) ** 2.5 * np.minimum(1, (0.34 - t) * 60)
    elif name == "impact":
        t = T(1.1)
        x = _tone(46 + 90 * np.exp(-t * 18), len(t)) * np.exp(-t * 4.5) + 0.35 * _band(_noise(len(t), 4), 60, 900) * np.exp(-t * 14)
    elif name == "shine":
        t = T(0.9)
        x = sum(_tone(np.full(len(t), f), len(t)) * np.exp(-np.maximum(0, t - d) * 6) * (t > d) for f, d in ((1568, 0), (2093, 0.05), (2637, 0.1), (3136, 0.16)))
    elif name == "riser":
        t = T(1.3)
        u = t / 1.3
        x = _band(_noise(len(t), 5), lambda u: 200 + 2200 * u ** 2, lambda u: 900 + 7000 * u ** 2) * u ** 2.2 * np.minimum(1, (1.3 - t) * 40)
    else:
        raise SystemExit(f"unknown sound: {name}")
    x = x / np.abs(x).max()
    return np.stack([x, x], 1).astype(np.float32)


def read(path, start=0.0):
    raw = sp.run(["ffmpeg", "-v", "error", "-ss", str(start), "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


class Sounds:
    def __init__(self, folder=None):
        self.folder, self.cache = folder, {}

    def get(self, name, rate=1.0):
        if name not in self.cache:
            own = glob.glob(os.path.join(self.folder, name + ".*")) if self.folder else []
            x = read(own[0]) if own else make(name)
            self.cache[name] = x / max(1e-6, np.abs(x).max())
        x = self.cache[name]
        if rate != 1.0:
            i = np.arange(0, len(x) - 1, rate)
            x = np.stack([np.interp(i, np.arange(len(x)), x[:, c]) for c in (0, 1)], 1).astype(np.float32)
        return x

    def peak(self, name, rate=1.0):
        e = np.convolve(np.abs(self.get(name, rate)).mean(1), np.ones(480) / 480, "same")
        return int(e.argmax()) / SR
