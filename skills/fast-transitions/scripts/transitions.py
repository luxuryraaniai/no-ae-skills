"""Fast scene changes. Each one gets the outgoing picture A, the incoming picture B and k = frame from the cut (-4 .. 3).
Add your own: write a function (A, B, k, u) -> picture and put it in ALL. u runs 0 -> 1."""
import _lib  # noqa: F401  (packages unpacked by install.py)
import cv2
import numpy as np

HALF = 4


def _move(x):
    """slow - very fast - slow, most of it inside 3 or 4 frames"""
    x = min(1.0, max(0.0, x))
    return 16 * x ** 5 if x < 0.5 else 1 - 16 * (1 - x) ** 5


def _split(im, d):
    if d < 1:
        return im
    x = np.arange(im.shape[1])
    pick = lambda s: np.clip(x + s, 0, im.shape[1] - 1)
    return np.dstack([im[:, pick(-d), 0], im[:, :, 1], im[:, pick(d), 2]])


def whip(A, B, k, u, vertical=False):
    """the camera snaps sideways into the next place"""
    if vertical:
        return whip(A.transpose(1, 0, 2), B.transpose(1, 0, 2), k, u).transpose(1, 0, 2)
    W = A.shape[1]
    a, b = _move(u - 0.055), _move(u + 0.055)
    L, o = int((b - a) * W), int(round((a + b) / 2 * W))
    if o == 0 and L < 3:
        return A
    S = np.concatenate([A, B], 1)
    if L >= 3:                                               # two soft passes look like film blur, not like bars
        S = cv2.blur(cv2.blur(S, ((L * 2 // 3) | 1, 1), borderType=cv2.BORDER_REPLICATE), ((L // 3) | 1, 1), borderType=cv2.BORDER_REPLICATE)
    return _split(S[:, o:o + W], int(min(26, L * 0.03)))


def whip_up(A, B, k, u):
    return whip(A, B, k, u, True)


def zoom(A, B, k, u):
    """punch through: A rushes at the viewer, B lands"""
    H, W = A.shape[:2]
    im = A if k < 0 else B
    s = 1 + 1.6 * _move(u) if k < 0 else 1 + 0.55 * (1 - _move(u)) * 2
    v = abs(_move(u + 0.06) - _move(u - 0.06))
    out = np.zeros((H, W, 3), np.float32)
    n = 8 if v > 0.03 else 1
    for i in range(n):
        z = s * (1 + 0.45 * v * (i / max(1, n - 1) - 0.5))
        out += cv2.warpAffine(im, np.float32([[z, 0, W / 2 * (1 - z)], [0, z, H / 2 * (1 - z)]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return out / n


def glitch(A, B, k, u):
    """digital tear: strips jump sideways and the colours split"""
    im = (A if k < 0 else B).copy()
    H, W = im.shape[:2]
    p = 1 - abs(k + 0.5) / HALF
    r = np.random.default_rng(100 + k)
    y = 0
    while y < H:
        h = int(r.integers(H // 60, H // 9))
        if r.random() < 0.35 + 0.5 * p:
            src = (B if k < 0 else A) if r.random() < 0.35 * p else im
            im[y:y + h] = np.roll(src[y:y + h], int(r.normal(0, 0.09 * W * p)), 1)
        y += h
    im = _split(im, int(0.014 * W * p) + 1)
    if k in (-1, 0):
        im = im * 1.18
    return im


def flash(A, B, k, u):
    """white camera flash"""
    w = max(0.0, 1 - abs(k + 0.5) / 3.2) ** 1.3
    return (A if k < 0 else B) * (1 - w) + 255 * w


def cut(A, B, k, u):
    return A if k < 0 else B


ALL = {"whip": whip, "whip_up": whip_up, "zoom": zoom, "glitch": glitch, "flash": flash, "cut": cut}
SOUND = {"whip": "whoosh", "whip_up": "whoosh", "zoom": "whoosh", "glitch": "swish", "flash": "pop"}


def apply(name, A, B, k):
    return ALL[name](A, B, k, (k + 0.5) / (2 * HALF) + 0.5)
