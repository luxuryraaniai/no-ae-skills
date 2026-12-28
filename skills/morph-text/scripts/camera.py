"""Camera path of a clip: a solved 3D camera (track.py) or a fixed one, plus where the person's head is."""
import _lib  # noqa: F401  (packages unpacked by install.py)
import glob
import os

import cv2
import numpy as np

FPS = 24


class Camera:
    def __init__(self, folder, size):
        self.dir, (self.w, self.h) = folder, size
        n = len(glob.glob(f"{folder}/frames/*.jpg"))
        path = f"{folder}/camera.npz"
        self.tracked = os.path.exists(path)
        if self.tracked:
            z = np.load(path)
            self.F = float(z["F"])
            self.R, self.C = self._smooth(z["frames"].astype(float), z["R"], z["C"], n)
            depth = self.project(min(24, n - 1), z["P"])[1]
            self.depth = float(np.median(depth[depth > 0]))
        else:
            self.F = 1500.0 * max(size) / 1920
            self.R, self.C, self.depth = np.repeat(np.eye(3)[None], n, 0), np.zeros((n, 3)), 1.0
        self._head = None

    @staticmethod
    def _smooth(t, R, C, n):
        """local quadratic fit: removes jitter without lagging behind the move"""
        rv, base = [], R[len(R) // 2]
        for m in R:
            rv.append(cv2.Rodrigues(m @ base.T)[0].ravel())
        Y = np.concatenate([np.array(rv), C], 1)
        out = np.zeros((n, 6))
        for f in range(n):
            d = (t - f) / 7.0
            w = np.exp(-0.5 * d * d)[:, None]
            A = np.stack([np.ones_like(d), d, d * d], 1)
            out[f] = np.linalg.lstsq(A * w, Y * w, rcond=None)[0][0]
        return np.array([cv2.Rodrigues(q)[0] @ base for q in out[:, :3]]), out[:, 3:]

    def at(self, f):
        k = float(np.clip(f, 0, len(self.C) - 1))
        i = min(int(k), max(0, len(self.C) - 2))
        j = min(i + 1, len(self.C) - 1)
        u = k - i
        return self.R[i] * (1 - u) + self.R[j] * u, self.C[i] * (1 - u) + self.C[j] * u

    def ray(self, f, x, y):
        R, C = self.at(f)
        return C, R.T @ np.array([(x - self.w / 2) / self.F, (y - self.h / 2) / self.F, 1.0])

    def project(self, f, X):
        R, C = self.at(f)
        c = (np.atleast_2d(X) - C) @ R.T
        z = np.maximum(c[:, 2], 1e-3)
        return np.stack([self.w / 2 + self.F * c[:, 0] / z, self.h / 2 + self.F * c[:, 1] / z], 1), c[:, 2]

    def head(self, t):
        """(x, y, half width) of the head in the picture at second t, from the cutout"""
        if self._head is None:
            q, n = [], len(self.C)
            for f in range(0, n, 3):
                a = cv2.imread(f"{self.dir}/matte/{f:04d}.png", 0)
                if a is None:
                    continue
                a = a > 128
                rows = np.where(a.sum(1) > self.w * 0.015)[0]
                if not len(rows):
                    continue
                y = min(rows[0] + int(self.h * 0.10), self.h - 5)
                xs = np.where(a[max(0, y - 15):y + 15].any(0))[0]
                if not len(xs):
                    continue
                run = max(np.split(xs, np.where(np.diff(xs) > 1)[0] + 1), key=len)
                q.append((f, (run[0] + run[-1]) / 2, y, len(run) / 2))
            if len(q) < 3:
                q = [(0, self.w / 2, self.h * 0.3, 0), (n, self.w / 2, self.h * 0.3, 0)]
            q = np.array(q, float)
            self._head = np.array([np.average(q[:, 1:], axis=0, weights=np.exp(-0.5 * ((q[:, 0] - f) / 7) ** 2) + 1e-9) for f in range(n)])
        return self._head[int(np.clip(round(t * FPS), 0, len(self._head) - 1))]


class Follow:
    """k=0: the text is fixed in the room. k=1: it travels with the person (or stays in the middle of the picture when pin=True)."""

    def __init__(self, cam, t, k, pin=None):
        self.cam, self.f, self.k, self.F, self.w, self.h = cam, round(t * FPS), k, cam.F, cam.w, cam.h
        self.pin = None if pin is None else np.array([pin])
        self.h0 = np.array(cam.head(t)[:2])

    def at(self, f):
        return self.cam.at(f)

    def ray(self, f, x, y):
        return self.cam.ray(f, x, y)

    def project(self, f, X):
        a, za = self.cam.project(f, X)
        if self.k == 0 and self.pin is None:
            return a, za
        b, zb = self.cam.project(self.f, X)
        z = za * (1 - self.k) + zb * self.k
        if self.pin is None:
            shift = (np.array(self.cam.head(f / FPS)[:2]) - self.h0) * [1, 0.6]
            return a * (1 - self.k) + (b + shift) * self.k, z
        p, p0 = self.cam.project(f, self.pin)[0], self.cam.project(self.f, self.pin)[0]
        lim = np.array([0.018 * self.w, 0.015 * self.h])
        d = lim * np.tanh((p - p0) * (1 - self.k) / lim)
        return (a - p) * (1 - self.k) + (b - p0) * self.k + p0 + d, z
