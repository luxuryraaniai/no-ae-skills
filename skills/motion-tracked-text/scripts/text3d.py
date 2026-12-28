"""Solid 3D text for real footage. Every style only answers one question: where is each letter at second t?
Text._paint() then does extrusion, shadow, glow, motion blur and the person cutout for all of them."""
import _lib  # noqa: F401  (packages unpacked by install.py)
import math
import re

import cv2
import numpy as np
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont

from camera import FPS, Follow

SHIFT, ONE = 4, 16


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def spring(t, decay=5.2, hz=2.7):
    """1 -> 0, swinging past the target and back"""
    return 1.0 if t <= 0 else math.exp(-decay * t) * math.cos(2 * math.pi * hz * t)


def rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (4, 2, 0)], np.float32)      # stored as BGR


class _Pen(BasePen):
    def __init__(self, gs):
        super().__init__(gs)
        self.subs, self.cur = [], []

    def _moveTo(self, p):
        self.cur = [p]

    def _lineTo(self, p):
        self.cur.append(p)

    def _curveToOne(self, a, b, c):
        s = self._getCurrentPoint()
        for i in range(1, 9):
            u = i / 8
            self.cur.append(tuple((1 - u) ** 3 * s[k] + 3 * (1 - u) ** 2 * u * a[k] + 3 * (1 - u) * u * u * b[k] + u ** 3 * c[k] for k in (0, 1)))

    def _qCurveToOne(self, a, c):
        s = self._getCurrentPoint()
        for i in range(1, 7):
            u = i / 6
            self.cur.append(tuple((1 - u) ** 2 * s[k] + 2 * (1 - u) * u * a[k] + u * u * c[k] for k in (0, 1)))

    def _closePath(self):
        if len(self.cur) > 2:
            self.subs.append(np.array(self.cur, float))
        self.cur = []

    _endPath = _closePath


def merge(subs):
    """many fonts build a letter from overlapping shapes; join them so there are no holes where they cross"""
    try:
        import pathops
    except ImportError:
        return subs
    path = pathops.Path()
    for s in subs:
        path.moveTo(*s[0])
        for p in s[1:]:
            path.lineTo(*p)
        path.close()
    path.simplify(fix_winding=True)
    out, cur = [], []
    for verb, pts in path.segments:
        if verb == "moveTo":
            cur = [pts[0]]
        elif verb == "lineTo":
            cur.append(pts[0])
        elif len(cur) > 2:
            out.append(np.array(cur, float))
            cur = []
    return out or subs


class Font:
    """letter outlines, measured so that a capital letter is exactly 1 high"""

    def __init__(self, path):
        f = TTFont(path)
        self.gs, self.map, self.adv, self.cache = f.getGlyphSet(), f.getBestCmap(), f["hmtx"], {}
        pen = _Pen(self.gs)
        self.gs[self.map[ord("H")]].draw(pen)
        self.cap = max(s[:, 1].max() for s in pen.subs)

    def __call__(self, ch):
        if ch not in self.cache:
            name = self.map.get(ord(ch))
            if name is None:
                print(f"! this font has no '{ch}', it is skipped")
                self.cache[ch] = ([], 0.3)
            else:
                pen = _Pen(self.gs)
                self.gs[name].draw(pen)
                self.cache[ch] = ([s / self.cap for s in merge(pen.subs)], self.adv[name][0] / self.cap)
        return self.cache[ch]


def parse(line):
    """'This@.7 *sentence@1.05' -> [(text, second, accent)].  * = accent colour, _ = space inside one word"""
    out = []
    for w in line.split():
        m = re.fullmatch(r"(\*?)(.+)@(\d*\.?\d+)", w)
        if not m:
            raise SystemExit(f"write every word as word@second, for example hello@1.25  (found: {w})")
        out.append((m[2].replace("_", " "), float(m[3]), bool(m[1])))
    return out


def blur(m, s):
    if s < 0.5:
        return m
    q = max(1, int(s / 3))
    if q == 1:
        return cv2.GaussianBlur(m, (0, 0), s)
    h, w = m.shape[:2]
    small = cv2.GaussianBlur(cv2.resize(m, (max(2, w // q), max(2, h // q)), interpolation=cv2.INTER_AREA), (0, 0), s / q)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


class Look:
    """colours and sizes shared by all text of a video"""

    def __init__(self, c, scale):
        self.text = [rgb(x) for x in c.get("text", ["#ffffff", "#ffecf3"])]
        self.accent = [rgb(x) for x in c.get("accent", ["#ffd6e6", "#ff5c9e", "#ee1e70"])]
        self.side = rgb(c.get("side", "#78103e"))
        self.glow = float(c.get("glow", 0.6))
        self.depth = float(c.get("depth", 0.11))
        self.K = scale

    def ramp(self, cols, v):
        v = np.clip(v, 0, 1) * (len(cols) - 1)
        i = np.minimum(v.astype(int), max(0, len(cols) - 2))
        c = np.array(cols + cols[-1:])
        return c[i] + (c[i + 1] - c[i]) * (v - i)[:, None]


class Element:
    """something flat standing in the room. x, y, size are pixels of the source picture at second `at`"""
    layer = "behind"

    def place(self, cam, q, at, z):
        f = round(at * FPS)
        C, d = cam.ray(f, q["x"], q["y"])
        R = cam.at(f)[0]
        a, b = math.radians(q.get("yaw", 0)), math.radians(q.get("roll", 0))
        up, right = -R[1], R[0] * math.cos(a) + R[2] * math.sin(a)
        self.cam, self.pos, self.px = cam, C + d * z, z / cam.F
        self.N = np.cross(right, up)
        self.U = right * math.cos(b) + up * math.sin(b)
        self.V = up * math.cos(b) - right * math.sin(b)
        self.swing = q.get("swing", [-6, 6])

    def world(self, P, t, back=0.0):
        """flat points (px, y up) -> room, with a slow turn so the text always feels alive"""
        u = smooth((t - self.t0) / max(0.5, min(self.t1, self.t0 + 3.5) - self.t0))
        a = math.radians(self.swing[0] + (self.swing[1] - self.swing[0]) * u)
        U = self.U * math.cos(a) + self.N * math.sin(a)
        N = self.N * math.cos(a) - self.U * math.sin(a)
        return self.pos + (P[:, :1] * U + P[:, 1:] * self.V) * self.px - N * back * self.px


class Text(Element):
    exit = 0.22

    def groups(self, t):
        """-> [(blur px, [(contours, alpha, accent)])]"""
        raise NotImplementedError

    def moving(self, t):
        return any(0 < t - w < 0.6 for w in self.times) or t > self.t1

    def draw(self, frame, person, t):
        if not self.t0 < t < self.t1 + self.exit:
            return
        n = 6 if self.moving(t) else 1
        passes = [self.groups(max(self.t0 + 0.002, t - i * 0.022 / n)) for i in range(n)]
        for g in range(len(passes[0])):
            self._paint(frame, person, t, [p[g][1] for p in passes if g < len(p)], passes[0][g][0])

    def bounds(self, t):
        pts = [p for _, L in self.groups(t) for cs, a, _ in L if a > 0.05 for p in cs]
        if not pts:
            return None
        q = self.cam.project(t * FPS, self.world(np.concatenate(pts), t))[0]
        return q.min(0), q.max(0)

    def _paint(self, frame, person, t, passes, soft):
        K, look, f = self.look.K, self.look, t * FPS
        H, W = frame.shape[:2]
        layers = []                                          # per pass: (front, back) contours in output pixels
        th = look.depth * self.size
        for L in passes:
            L = [(c, a, k) for c, a, k in L if a > 0.01 and c]
            if not L:
                continue
            flat = np.concatenate([p for c, _, _ in L for p in c])
            p, z = self.cam.project(f, self.world(flat, t))
            if (z < 0.02).any():
                return
            b, _ = self.cam.project(f, self.world(flat, t, th))
            layers.append((L, p * K, b * K))
        if not layers:
            return
        allp = np.concatenate([x for _, p, b in layers for x in (p, b)])
        hp = self.size * K
        m = int(hp * 0.5 + soft * 3 + 20)
        x0, y0 = np.maximum(0, np.floor(allp.min(0)).astype(int) - m)
        x1, y1 = np.minimum([W, H], np.ceil(allp.max(0)).astype(int) + m)
        w, h = x1 - x0, y1 - y0
        if w < 4 or h < 4:
            return
        steps = 4 if len(layers) > 1 else int(np.clip(hp * look.depth / 2.2, 4, 10))
        acc = np.zeros((h, w, 3), np.float32)                # accent face, text face, side: coverage
        for L, p, b in layers:
            im = np.zeros((h, w, 3), np.uint8)
            fade = max(a for _, a, _ in L)
            pf, pb = ((q - [x0, y0]) * ONE for q in (p, b))
            for s in range(steps, -1, -1):
                q = np.round(pf + (pb - pf) * (s / steps)).astype(np.int32)
                i = 0
                for c, a, accent in L:
                    polys = []
                    for sub in c:
                        polys.append(q[i:i + len(sub)])
                        i += len(sub)
                    v = 255 * a if len(L) > 1 else 255
                    col = (0, 0, v) if s else ((v, 0, 0) if accent else (0, v, 0))
                    if a < 0.99:                             # fading letters are drawn on their own so they never look dirty
                        if s:
                            continue
                    cv2.fillPoly(im, polys, col, cv2.LINE_AA, SHIFT)
            acc += im.astype(np.float32) * (fade if len(L) == 1 else 1)
        acc *= 1 / (255 * len(layers))
        if soft > 0.4:
            acc = np.minimum(1, blur(acc, soft * K) * (1 + 0.06 * soft))
        cover = np.minimum(1, acc.sum(2))
        reg = frame[y0:y1, x0:x1]
        mask = person[y0:y1, x0:x1, None]
        orig = reg.copy() if self.layer == "behind" else None
        sh = np.roll(np.roll(blur(cover, hp * 0.09), int(hp * 0.10), 0), int(hp * 0.05), 1)[..., None]
        sh[:int(hp * 0.10)] = 0
        reg *= 1 - 0.5 * sh
        ys = np.where(cover.max(1) > 0.3)[0]
        lo, hi = (ys[0], ys[-1]) if len(ys) else (0, h)
        v = (np.arange(h) - lo) / max(1, hi - lo)
        bev = blur(cover, max(1, hp * 0.022))
        light = 1 - 0.5 * np.clip((bev - np.roll(bev, -max(1, int(hp * 0.025)), 0)) * 1.4, -0.3, 0.35)[..., None]
        A, T, S = acc[..., :1], acc[..., 1:2], acc[..., 2:]
        if look.glow and A.max() > 0.05:
            reg += blur(A[..., 0], hp * 0.17)[..., None] * look.accent[len(look.accent) // 2] * look.glow
        col = (look.ramp(look.accent, v)[:, None] * A + look.ramp(look.text, v)[:, None] * T) * light + look.side * S
        reg[:] = reg * (1 - cover[..., None]) + col
        if self.layer == "behind":
            reg[:] = orig * mask + reg * (1 - mask)

    def _word(self, tx):
        L, X = [], 0.0
        for ch in tx:
            g, adv = self.font(ch)
            L.append((g, X, adv))
            X += adv + 0.02
        return L, X - 0.02


class Block(Text):
    """OPUS / MOTION: words land on their own second as one solid block. '/' starts a new line.
    enter: drop | rise | slide | punch | focus.  ring: radius in px puts the words on a circle.  strike: second when a line crosses the words"""

    def __init__(self, cam, q, look, font, depth):
        self.font, self.look, self.q = font, look, q
        self.size, self.kind = q["size"], q.get("enter", "drop")
        lines = [parse(x) for x in q["words"].split("/")]
        self.times = [w[1] for L in lines for w in L]
        self.t0, self.t1 = min(self.times), q.get("end", 1e3)
        self.layer, self.R = q.get("layer", "behind"), q.get("ring", 0) / self.size
        self.strike = q.get("strike")
        if self.strike:
            self.times.append(self.strike)
        self.words, gap = [], q.get("space", 0.34)
        rows = []
        for L in lines:
            X, row = 0.0, []
            for tx, t0, k in L:
                s = q.get("accent_size", 1.0) if k else 1.0
                g, wd = self._word(tx)
                row.append([g, X, wd, s, t0, k])
                X += wd * s + gap
            rows.append((row, X - gap, max(r[3] for r in row)))
        y = sum(s for *_, s in rows) / 2 + 0.28 * (len(rows) - 1)
        self.wd = max(r[1] for r in rows)
        for row, wd, s in rows:
            left = {"left": -self.wd / 2, "right": self.wd / 2 - wd}.get(q.get("align", "center"), -wd / 2)
            for r in row:
                self.words.append((r[0], left + r[1], y - s / 2, r[2], r[3], r[4], r[5]))
            y -= s + 0.42
        at = q.get("at", self.t0 + 0.3)
        self.place(Follow(cam, at, q.get("follow", 0.5)), q, at, depth * (0.93 if self.layer == "front" else 1.12))

    def groups(self, t):
        o = clamp((t - self.t1) / self.exit)
        out = []
        for j, (L, X, Y, wd, s, t0, accent) in enumerate(self.words):
            T = t - t0
            if T <= 0:
                continue
            d = spring(T)
            cap = min(1.0, 95 / self.size)
            dx = dy = ang = 0.0
            z, soft = 1.0, 0.0
            bend = 0.42 * spring(T - 0.03, 4.6, 2.3) * cap
            if self.R:
                ang, bend = -58 * d + 6 * (t - self.t0) + 70 * o * o, 0
            elif self.kind == "rise":
                dy, bend = -1.75 * cap * d, -bend
            elif self.kind == "slide":
                dx = -2.6 * cap * d
            elif self.kind == "punch":
                z = 1 + 0.9 * d
            elif self.kind == "focus":
                z, soft = 1 + 0.14 * d, 10 * clamp(1 - T / 0.2)
            else:
                dy = 1.75 * cap * d
            dy += 0.03 * math.sin((t - self.t0) * 3.1 + j * 1.3) - (0 if self.R else 1.5 * o * o)
            soft += 7 * o
            al = clamp(T / 0.07) * (1 - o) ** 0.9
            res, hw = [], max(0.9, wd / 2)
            for g, x0, adv in L:
                c = []
                for p in g:
                    if self.R:
                        r = self.R + 0.42
                        th = (X + (x0 + adv / 2) * s) / r + math.radians(ang + self.q.get("turn", 0))
                        lx, ly = (p[:, 0] - adv / 2) * s, p[:, 1] * s
                        P = np.stack([(self.R + ly) * math.sin(th) + lx * math.cos(th), (self.R + ly) * math.cos(th) - lx * math.sin(th)], 1)
                    else:
                        u = (p[:, 0] + x0 - wd / 2) / hw
                        lx = (p[:, 0] + x0 - wd / 2) * s - (p[:, 1] - 0.5) * 2 * bend * u / hw * s
                        P = np.stack([X + wd * s / 2 + dx + lx * z, Y + dy + ((p[:, 1] - 0.5) * s + bend * (u * u - 0.33)) * z], 1)
                    c.append(P * self.size)
                res.append((c, al, accent))
            out.append((soft, res))
        if self.strike and t > self.strike:
            u = 1 - (1 - clamp((t - self.strike) / 0.16)) ** 3
            a, b = -self.wd / 2 - 0.15, -self.wd / 2 - 0.15 + (self.wd + 0.3) * u
            bar = np.array([[a, -0.10], [b, -0.02], [b, 0.12], [a, 0.02]]) * self.size
            out.append((7 * o, [([bar], (1 - o), True)]))
        return out


CURVES = {                                                   # points of the picture, 0..1
    "arch": [(.07, .64), (.18, .38), (.33, .22), (.5, .17), (.67, .22), (.82, .38), (.93, .64)],
    "wave": [(.02, .30), (.17, .17), (.34, .20), (.5, .33), (.66, .46), (.83, .49), (.98, .36)],
    "rise": [(.02, .80), (.18, .75), (.36, .62), (.5, .48), (.64, .34), (.82, .22), (.98, .19)],
    "smile": [(.03, .50), (.16, .71), (.34, .82), (.5, .85), (.66, .82), (.84, .71), (.97, .50)],
}


class Curve(Text):
    """CURVE: one sentence that rides on a curved line. Words slide in along the line on their own second.
    points: list of [x, y] or arch | wave | rise | smile.  grow: [first, last] size factor.  layer weave = every second word behind the person"""

    def __init__(self, cam, q, look, font, depth):
        self.font, self.look = font, look
        pts = q.get("points", "arch")
        if isinstance(pts, str):
            pts = [(x * cam.w, y * cam.h) for x, y in CURVES[pts]]
        c = self._spline(np.array(pts, float))
        self.cs = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))])
        self.c0 = c.mean(0)
        self.cv = (c - self.c0) * [1, -1]
        W = parse(q["words"])
        self.times = [w[1] for w in W]
        self.t0, self.t1, self.size = W[0][1], q.get("end", 1e3), q["size"]
        self.layer, self.creep = q.get("layer", "front"), q.get("creep", 14.0)
        g0, g1 = q.get("grow", [0.75, 1.25])
        self.words, X = [], 0.0
        for j, (tx, t0, k) in enumerate(W):
            h = self.size * (g0 + (g1 - g0) * j / max(1, len(W) - 1)) * (q.get("accent_size", 1.15) if k else 1)
            L, wd = self._word(tx)
            self.words.append([L, X, h, t0, k])
            X += wd * h + 0.32 * h
        X -= 0.32 * self.words[-1][2]
        room = self.cs[-1] * 0.88
        s = min(1.0, room / X)
        if s < 0.85:
            print(f"  curve text is {X / room:.2f}x longer than its line, made smaller: {q['words'][:40]}")
        start = q.get("start", (self.cs[-1] - X * s) / 2)
        for w in self.words:
            w[1], w[2] = start + w[1] * s, w[2] * s
        self.front = [q.get("layer") != "weave" or j % 2 == 0 for j in range(len(W))]
        at = q.get("at", self.t0 + 0.5)
        z = depth * (1.05 if self.layer == "behind" else 0.93)
        self.place(Follow(cam, at, q.get("follow", 0.6)), dict(q, x=self.c0[0], y=self.c0[1]), at, z)
        self.swing = q.get("swing", [-3, 3])

    @staticmethod
    def _spline(p, n=40):
        q = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
        u = np.linspace(0, 1, n, endpoint=False)[:, None]
        out = [0.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u ** 2 + (3 * b - a - 3 * c + d) * u ** 3) for a, b, c, d in zip(q, q[1:], q[2:], q[3:])]
        return np.concatenate(out + [p[-1:]])

    def _on(self, v):
        def f(x):
            L = self.cs[-1]
            if x < 0:
                return self.cv[0] + (self.cv[1] - self.cv[0]) / self.cs[1] * x
            if x > L:
                return self.cv[-1] + (self.cv[-1] - self.cv[-2]) / (L - self.cs[-2]) * (x - L)
            return np.array([np.interp(x, self.cs, self.cv[:, k]) for k in (0, 1)])
        T = f(v + 6) - f(v - 6)
        return f(v), T / np.linalg.norm(T)

    def groups(self, t, only=None):
        o = clamp((t - self.t1) / self.exit)
        out = []
        for j, (L, X, h, t0, k) in enumerate(self.words):
            T = t - t0
            if T <= 0 or (only is not None and self.front[j] != only):
                continue
            off = -2.2 * h * spring(T, 4.8, 2.3) + self.creep * (t - self.t0) + 420 * o * o
            res = []
            for g, x0, adv in L:
                P, tn = self._on(X + (x0 + adv / 2) * h + off)
                nm = np.array([-tn[1], tn[0]])
                wob = 0.05 * h * math.sin(t * 4 + j)
                res.append(([P + (p[:, :1] - adv / 2) * h * tn + (p[:, 1:] * h + wob) * nm for p in g], clamp(T / 0.07) * (1 - o), k))
            out.append((7 * o, res))
        return out

    def draw(self, frame, person, t):
        if self.layer != "weave":
            return super().draw(frame, person, t)
        base = self.groups
        for on, lay in ((False, "behind"), (True, "front")):
            self.groups, self.layer = (lambda u, on=on: base(u, on)), lay
            super().draw(frame, person, t)
        self.groups, self.layer = base, "weave"


class Morph(Text):
    """MORPH: one centred sentence. Letters rise in a wave, the line glides so it is always centred,
    then it squeezes, goes soft and becomes the next sentence. lines: [["words", second it changes], ..., ["last words", null]]; "" = disappears"""
    CHANGE = 0.46

    def __init__(self, cam, q, look, font, depth):
        self.font, self.look, self.size = font, look, q["size"]
        self.fly = q.get("letters", False)
        q = dict(q, x=q.get("x", cam.w / 2))
        self.states, last = [], None
        for line, tm in q["lines"]:
            W, X = [], 0.0
            for tx, t0, k in parse(line):
                L, wd = self._word(tx)
                W.append(dict(L=L, X=X, wd=wd, t0=t0, k=k, wave=k or self.fly, mel=last is not None and t0 <= last + 0.24))
                X += wd + 0.34
            full = (X - 0.34) * self.size
            h = self.size * min(1, q.get("width", cam.w * 0.81) / full) if W else self.size
            if W and h < 0.6 * self.size:
                print(f"  line is long, letters are {h:.0f} px. Split it in two: {line[:50]}")
            for w in W:
                w["x"], w["r"], w["h"] = w["X"] * h, (w["X"] + w["wd"]) * h, h
            self.states.append((W, 1e3 if tm is None else tm))
            last = tm
        self.times = [w["t0"] for W, _ in self.states for w in W]
        self.t0, self.t1 = min(self.times), q.get("end", 1e3)
        self.layer = q.get("layer", "front")
        at = q.get("at", (self.t0 + max(self.times)) / 2)
        z = depth * 0.7
        C, d = cam.ray(round(at * FPS), q["x"], q["y"])
        self.place(Follow(cam, at, q.get("follow", 0.86), pin=C + d * z), q, at, z)

    def moving(self, t):
        return any(0 < t - w < 0.45 for w in self.times)

    def _line(self, W, t, sq, alpha):
        if not W:
            return []
        left, right = W[0]["x"], W[0]["r"]
        for w in W[1:]:
            e = 1.0 if w["mel"] else 1 - (1 - clamp((t - w["t0"] + 0.24) / 0.5)) ** 3
            right += (w["r"] - right) * e
        mid, out = (left + right) / 2, []
        for w in W:
            n, h = len(w["L"]), w["h"]
            for i, (g, x0, adv) in enumerate(w["L"]):
                T = 9.0 if w["mel"] else t - w["t0"] - (i * min(0.045, 0.30 / n) if w["wave"] else 0)
                if T <= 0:
                    continue
                a = dx = 0.0
                z = al = 1.0
                if w["wave"]:
                    d = math.exp(-5.4 * T) * math.cos(2 * math.pi * 1.7 * T)
                    z, a = clamp(1 - math.exp(-10.5 * T), 0.02), math.pi * 0.95 * math.exp(-26 * T)
                    dy, dx = -1.45 * d, 0.34 * math.exp(-9 * T)
                else:
                    dy = -0.62 * math.exp(-6.2 * T) * math.cos(2 * math.pi * 1.35 * T)
                    al = clamp(T / 0.2) ** 1.2
                dy += 0.02 * math.sin(t * 2.6 + x0 + i * 0.4)
                cx = (w["x"] - mid) * sq + ((x0 + adv / 2) * min(sq, 1) + dx) * h
                ca, sa = math.cos(a), math.sin(a)
                c = [np.stack([cx + ((p[:, 0] - adv / 2) * ca - (p[:, 1] - 0.5) * sa) * h * z, dy * h + ((p[:, 0] - adv / 2) * sa + (p[:, 1] - 0.5) * ca) * h * z], 1) for p in g]
                out.append((c, al * alpha, w["k"]))
        return out

    def groups(self, t):
        k = next(i for i, (_, tm) in enumerate(self.states) if t < tm)
        o = clamp((t - self.t1) / self.exit)
        if k and t < self.states[k - 1][1] + self.CHANGE:
            u = (t - self.states[k - 1][1]) / self.CHANGE
            out = []
            for W, sq, bl, al in ((self.states[k - 1][0], 1 - 0.2 * smooth(u / 0.5), 8 * clamp(u / 0.5) ** 1.5, 1 - smooth((u - 0.36) / 0.2)),
                                  (self.states[k][0], 1 + 0.1 * (1 - smooth((u - 0.34) / 0.6)), 8 * (1 - smooth((u - 0.3) / 0.55)), smooth((u - 0.32) / 0.2))):
                out.append((bl, self._line(W, t, sq, al)))
            return out
        return [(7 * o, self._line(self.states[k][0], t, 1.0, 1 - o))]


class Pictures(Element):
    """a fan of 1 to 5 rounded picture cards that pop out one after another and shrink back into the text"""

    def __init__(self, cam, q, look, depth):
        self.look, self.layer = look, q.get("layer", "front")
        self.t0, self.t1, self.pop = q["in"], q.get("out", 1e3), q.get("pop", True)
        size, n = q["size"], len(q["images"])
        self.cards = []
        border, rounded = q.get("border", 0.028), q.get("round", 0.13)
        for i, p in enumerate(q["images"]):
            im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
            if im is None:
                raise SystemExit(f"picture not found: {p}")
            u = i - (n - 1) / 2
            self.cards.append((self._card(im, border, rounded), u * size * 0.62, (0.12 if i % 2 else 0) * size - abs(u) * 0.03 * size, -9.5 * u, i))
        at = q.get("at", self.t0 + 0.4 if self.pop else max(0.1, self.t1 - 0.5))
        z = depth * 0.7
        C, d = cam.ray(round(at * FPS), q["x"], q["y"])
        self.place(Follow(cam, at, q.get("follow", 0.86), pin=C + d * z), q, at, z)
        self.size, self.from_y = size, -(q.get("from_y", q["y"] + size) - q["y"])
        self.times = [self.t0 + 0.09 * i for i in range(n)] if self.pop else []

    @staticmethod
    def _card(im, border, rounded, n=640):
        if im.dtype == np.uint16:
            im = (im / 257).astype(np.uint8)
        a = im[..., 3].astype(np.float32) / 255 if im.ndim == 3 and im.shape[2] == 4 else None
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR) if im.ndim == 2 else im[..., :3]
        s = n / im.shape[0]
        w = int(im.shape[1] * s)
        im = cv2.resize(im, (w, n), interpolation=cv2.INTER_AREA).astype(np.float32)
        if a is not None and rounded == 0:
            return np.dstack([im, cv2.resize(a, (w, n)) * 255])

        def rr(w, h, r):
            y, x = np.mgrid[0:h, 0:w] + 0.5
            return np.clip(0.5 - (np.hypot(np.maximum(np.abs(x - w / 2) - w / 2 + r, 0), np.maximum(np.abs(y - h / 2) - h / 2 + r, 0)) - r), 0, 1)
        b = int(n * border)
        m, inner = rr(w, n, n * rounded), np.zeros((n, w))
        inner[b:n - b, b:w - b] = rr(w - 2 * b, n - 2 * b, max(1, n * rounded - b))
        return np.dstack([im * inner[..., None] + 250 * (1 - inner[..., None]), m * 255]).astype(np.float32)

    def draw(self, frame, person, t):
        H, W = frame.shape[:2]
        for tex, cx, cy, roll, i in self.cards:
            T, To = t - self.t0 - 0.09 * i, t - self.t1 - 0.05 * i
            if (self.pop and T <= 0) or To > 0.26:
                continue
            g = max(0.03, 1 - math.exp(-7 * T) * math.cos(2 * math.pi * 1.9 * T)) if self.pop else 1.0
            o = smooth(To / 0.24)
            back = o if To > 0 else 1 - min(1, g)
            g *= max(0.04, 1 - o)
            x, y = cx * (1 - back), cy + (self.from_y - cy) * back + 0.015 * self.size * math.sin(t * 2.6 + i)
            a = math.radians(roll + 1.5 * math.sin(t * 2.2 + i))
            asp = tex.shape[1] / tex.shape[0]
            e = np.array([[-asp, 1], [asp, 1], [asp, -1], [-asp, -1]]) * self.size * g / 2
            Q = np.stack([x + e[:, 0] * math.cos(a) - e[:, 1] * math.sin(a), y + e[:, 0] * math.sin(a) + e[:, 1] * math.cos(a)], 1)
            q = self.cam.project(t * FPS, self.world(Q, t))[0] * self.look.K
            m = 50
            x0, y0 = np.maximum(0, np.floor(q.min(0)).astype(int) - m)
            x1, y1 = np.minimum([W, H], np.ceil(q.max(0)).astype(int) + m)
            if x1 - x0 < 4 or y1 - y0 < 4:
                continue
            px = max(8.0, np.linalg.norm(q[3] - q[0]))
            r = max(1, int(tex.shape[0] / px))
            im = cv2.resize(tex, (tex.shape[1] // r, tex.shape[0] // r), interpolation=cv2.INTER_AREA) if r > 1 else tex
            h, w = im.shape[:2]
            pm = im.copy()
            pm[..., :3] *= pm[..., 3:] / 255
            M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), (q - [x0, y0]).astype(np.float32))
            L = blur(cv2.warpPerspective(pm, M, (int(x1 - x0), int(y1 - y0)), flags=cv2.INTER_LINEAR), 12 * o * self.look.K)
            reg = frame[y0:y1, x0:x1]
            orig = reg.copy() if self.layer == "behind" else None
            reg *= 1 - 0.45 * np.roll(blur(L[..., 3], 14), 12, 0)[..., None] / 255
            k = L[..., 3:] / 255
            reg[:] = reg * (1 - k) + L[..., :3]
            if orig is not None:
                p = person[y0:y1, x0:x1, None]
                reg[:] = orig * p + reg * (1 - p)

    def bounds(self, t):
        return None


def build(cam, q, look, font, depth):
    kind = q["style"]
    if kind == "pictures":
        return Pictures(cam, q, look, depth)
    try:
        return {"block": Block, "curve": Curve, "morph": Morph}[kind](cam, q, look, font, depth)
    except KeyError as e:
        raise SystemExit(f"problem in a '{kind}' text: missing or unknown {e}")
