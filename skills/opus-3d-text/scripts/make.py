"""Turns project.json into a finished video.
  python make.py project.json check            layout report: words cut at the edge, words over the face, clips and timing
  python make.py project.json preview 1.5 4 8   stills at these seconds of the finished video -> preview.jpg
  python make.py project.json strip 4.0 8       8 frames in a row from second 4.0 -> strip.jpg (to see an animation)
  python make.py project.json render [minutes]  final.mp4. Stops after that many minutes and continues when you run it again"""
import _lib  # noqa: F401  (packages unpacked by install.py)
import hashlib
import json
import os
import subprocess as sp
import sys
import time

import cv2
import numpy as np

import transitions as TR
from camera import FPS, Camera
from prepare import prepare
from sfx import SR, Sounds, read
from text3d import Block, Curve, Font, Look, Morph, Pictures, build

HERE = os.path.dirname(os.path.abspath(__file__))
PART = 24


class Project:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.raw = open(path, encoding="utf-8").read()
        p = self.p = json.loads(self.raw)
        os.chdir(os.path.dirname(self.path))
        self.w, self.h = p.get("size", [1920, 1080])
        self.K = p.get("scale", 1.0)
        self.W, self.H = int(round(self.w * self.K / 2)) * 2, int(round(self.h * self.K / 2)) * 2
        self.look = Look(p.get("colors", {}), self.K)
        self.font = Font(p.get("font", os.path.join(HERE, "fonts", "Jost-Black.ttf")))
        clips = {k: ({"file": c} if isinstance(c, str) else c) for k, c in p["clips"].items()}
        self.dir = {k: prepare(k, c, (self.w, self.h)) for k, c in clips.items()}
        self.cam = {k: Camera(d, (self.w, self.h)) for k, d in self.dir.items()}
        self.n = {k: len(c.C) for k, c in self.cam.items()}
        self.shots, self.TL = p["shots"], []
        for i, s in enumerate(self.shots):
            c = self.cam[s["clip"]]
            s["items"] = [build(c, dict(q), self.look, self.font, c.depth) for q in s.get("text", [])]
            j = 0
            for f in range(round(s.get("from", 0) * FPS), min(self.n[s["clip"]], round(s.get("to", 1e3) * FPS))):
                fast = next((r for r in s.get("faster", []) if r[0] <= f / FPS < r[1] - 1e-6), None)
                if fast:                                     # silent pauses only: keep every n-th frame
                    j += 1
                    if j % int(fast[2]):
                        continue
                self.TL.append((i, f))
        self.cuts = [n for n in range(1, len(self.TL)) if self.TL[n][0] != self.TL[n - 1][0]]
        self.lead = 0
        if p.get("loop"):                                    # the end runs into the frames just before the first picture
            self.lead = min(self.TL[0][1], 14)
            if self.lead < 6:
                print("! for a loop, let the first shot start at 0.3 s or later")
                self.lead = 0
        self.total = len(self.TL) + self.lead
        self.sounds = Sounds(p.get("sfx") if isinstance(p.get("sfx"), str) else None)

    # ---------- picture ----------
    def shot(self, i, f, items=True):
        s, f = self.shots[i], max(0, f)
        c, g = s["clip"], min(f, self.n[s["clip"]] - 1)
        im = cv2.imread(f"{self.dir[c]}/frames/{g:04d}.jpg")
        a = cv2.imread(f"{self.dir[c]}/matte/{g:04d}.png", 0)
        if self.K != 1:
            im = cv2.resize(im, (self.W, self.H), interpolation=cv2.INTER_CUBIC)
            a = cv2.resize(a, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        fr, person = im.astype(np.float32), a.astype(np.float32) / 255
        d = s.get("darken", 1.0)
        if d < 1:                                            # a slightly darker room makes the text and the person stand out
            fr *= 1 - (1 - d) * (1 - cv2.GaussianBlur(person, (0, 0), 1.5))[..., None]
        if items:
            for q in s["items"]:
                q.draw(fr, person, f / FPS)
        return fr

    def _near(self, m):
        n = len(self.TL)
        return self.TL[m] if m < n else (0, self.TL[0][1] - self.lead + m - n)

    def frame(self, n):
        N = len(self.TL)
        for cu in self.cuts + ([N] if self.lead else []):
            k = n - cu
            if -TR.HALF <= k < TR.HALF:
                (ia, fa), (ib, fb) = self.TL[cu - 1], self._near(cu)
                name = self.shots[ib].get("transition", self.p.get("transition", "whip"))
                keep = name != "cut" and self.shots[ia].get("keep_pictures")    # picture cards stay still while the room changes behind them
                if name == "cut":
                    break
                A, B = self.shot(ia, fa + 1 + k, not keep), self.shot(ib, fb + k, not keep)
                o = np.ascontiguousarray(TR.apply(name, A, B, k), np.float32)
                if keep:
                    i, f = (ia, fa + 1 + k) if k < 0 else (ib, fb + k)
                    for q in self.shots[i]["items"]:
                        q.draw(o, np.zeros((self.H, self.W), np.float32), max(0, f) / FPS)
                return np.clip(o, 0, 255).astype(np.uint8)
        return np.clip(self.shot(*self._near(n)), 0, 255).astype(np.uint8)

    # ---------- sound ----------
    def out(self, i, t):
        q = [(n, f) for n, (s, f) in enumerate(self.TL) if s == i]
        n, f = min(q, key=lambda z: abs(z[1] - t * FPS))
        return n / FPS + max(0, min(0.04, t - f / FPS))

    def mix(self, path="mix.wav"):
        p, spf = self.p, SR // FPS
        bus = np.zeros((self.total * spf, 2), np.float32)
        db = lambda x: 20 * np.log10(np.sqrt(np.mean(x[np.abs(x).max(1) > 0.01] ** 2)) + 1e-9) if (np.abs(x) > 0.01).any() else -99
        voice = {}
        for c, d in self.dir.items():
            v = read(f"{d}/voice.wav") if os.path.exists(f"{d}/voice.wav") else np.zeros((SR, 2), np.float32)
            voice[c] = v * 10 ** ((-17 - db(v)) / 20) if db(v) > -90 else v
        k = 0
        while k < len(self.TL):
            j = k
            while j + 1 < len(self.TL) and self.TL[j + 1] == (self.TL[j][0], self.TL[j][1] + 1):
                j += 1
            i, f = self.TL[k]
            x = voice[self.shots[i]["clip"]][f * spf:(self.TL[j][1] + 1) * spf].copy()
            e = min(288, len(x) // 2)
            if e:
                x[:e] *= np.linspace(0, 1, e)[:, None]
                x[-e:] *= np.linspace(1, 0, e)[:, None]
            bus[k * spf:k * spf + len(x)] += x
            k = j + 1

        def put(name, t, gain, rate=1.0, peak=False):
            x = self.sounds.get(name, rate) * gain * level
            i = int((t - (self.sounds.peak(name, rate) if peak else 0)) * SR)
            x, i = x[max(0, -i):], max(0, i)
            m = min(len(x), len(bus) - i)
            if m > 0:
                bus[i:i + m] += x[:m]

        level = 0.0 if p.get("sfx") is False else float(p.get("sfx_level", 1.0))
        scale = [1, 1.122, 1.26, 1.498, 1.682, 2, 2.245, 2.52]
        if level:
            for i, s in enumerate(self.shots):
                for q in s["items"]:
                    if isinstance(q, Pictures):
                        for n in range(len(q.cards)):
                            if q.pop:
                                put("pop", self.out(i, q.t0 + 0.09 * n), 0.30, 1 + 0.1 * n)
                        if q.t1 < 900:
                            put("suck", self.out(i, q.t1 + 0.1), 0.22, 1, True)
                        continue
                    words = q.words if not isinstance(q, Morph) else [(None, None, None, w["t0"], w["k"]) for W, _ in q.states for w in W]
                    for n, w in enumerate(words):
                        t0, accent = w[-2], w[-1]
                        u = self.out(i, t0)
                        put("tick", u, 0.14 if accent else 0.08, scale[n % 8] * 0.8)
                        put("swish", u, 0.08 if accent else 0.045, 1 + 0.05 * (n % 4), True)
                        if accent:
                            put("pop", u, 0.16)
                    if isinstance(q, Morph):
                        for _, tm in q.states[:-1]:
                            u = self.out(i, tm)
                            put("suck", u + 0.16, 0.22, 1, True)
                            put("bloop", u + 0.16, 0.16)
                    if getattr(q, "strike", None):
                        put("swish", self.out(i, q.strike) + 0.06, 0.2, 0.8, True)
                for h in s.get("hits", []):                  # big moments you choose
                    u = self.out(i, h)
                    put("impact", u, 0.42)
                    put("shine", u + 0.05, 0.07)
                    put("riser", u - 1.3, 0.10)
            for cu in self.cuts + ([len(self.TL)] if self.lead else []):
                name = self.shots[self._near(cu)[0]].get("transition", p.get("transition", "whip"))
                if name in TR.SOUND:
                    put(TR.SOUND[name], cu / FPS, 0.34, 1.0, True)
        m = p.get("music")
        if m:
            m = {"file": m} if isinstance(m, str) else m
            x = read(m["file"], m.get("start", 0))[:len(bus)]
            x = x * 10 ** ((m.get("db", -24) - db(x)) / 20)  # one fixed volume from start to end
            e = min(len(x), int(SR * 0.35))
            x[-e:] *= np.linspace(1, 0, e)[:, None]
            bus[:len(x)] += x
        bus.tofile(path + ".raw")
        raw = ["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-i", path + ".raw"]

        def loud(f):
            e = sp.run(["ffmpeg", "-i", f, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
            return float([x for x in e.splitlines() if x.strip().startswith("I:")][-1].split()[1])
        sp.check_call(raw + [path])
        g = -14 - loud(path)
        if g < 60:
            for _ in range(2):
                sp.check_call(raw + ["-af", f"volume={g:.2f}dB,alimiter=limit=0.89:level=disabled", path])
                g += -14 - loud(path)
        os.remove(path + ".raw")

    # ---------- commands ----------
    def check(self):
        print(f"\n{self.total / FPS:.2f} seconds, {self.W}x{self.H}, {len(self.shots)} shots")
        bad = 0
        for i, s in enumerate(self.shots):
            fs = [f for j, f in self.TL if j == i]
            print(f"shot {i + 1} (clip {s['clip']}): video second {self.out(i, fs[0] / FPS):.2f} to {self.out(i, fs[-1] / FPS):.2f}")
            cam = self.cam[s["clip"]]
            for q in s["items"]:
                times = getattr(q, "times", [])
                late = [t for t in times if t > fs[-1] / FPS - 0.1 or t < fs[0] / FPS]
                if late:
                    bad += 1
                    print(f"   ! these words start outside the shot: {late}")
                edge, face = [], []
                for f in fs[::4]:
                    b = q.bounds(f / FPS) if q.t0 < f / FPS < q.t1 else None
                    if b is None or any(0 < f / FPS - t < 0.35 for t in times):
                        continue
                    lo, hi = b
                    g = 0.0 if isinstance(q, Curve) else 0.02
                    if lo[0] < g * self.w or lo[1] < g * self.h or hi[0] > (1 - g) * self.w or hi[1] > (1 - g) * self.h:
                        edge.append(f / FPS)
                    x, y, r = cam.head(f / FPS)
                    if q.layer == "front" and r and lo[0] < x + 0.7 * r and hi[0] > x - 0.7 * r and lo[1] < y + r and hi[1] > y - 0.8 * r and not isinstance(q, Curve):
                        face.append(f / FPS)
                name = type(q).__name__.lower()
                if edge:
                    bad += 1
                    print(f"   ! {name}: touches the edge of the picture around second {edge[0]:.2f} of the clip")
                if face:
                    bad += 1
                    print(f"   ! {name}: covers the face around second {face[0]:.2f} of the clip")
        print("all good" if not bad else f"{bad} things to fix")

    def stills(self, times, path="preview.jpg"):
        o = []
        for t in times:
            n = min(self.total - 1, max(0, int(round(t * FPS))))
            s = 640 / max(self.W, self.H)
            im = cv2.resize(self.frame(n), None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            cv2.putText(im, f"{n / FPS:.2f}", (8, im.shape[0] - 10), 0, 0.5, (0, 255, 0), 1, cv2.LINE_AA)
            o.append(im)
        c = 3 if self.W > self.H else 5
        while len(o) % c:
            o.append(o[0] * 0)
        cv2.imwrite(path, np.vstack([np.hstack(o[i:i + c]) for i in range(0, len(o), c)]), [1, 85])
        print("saved", path)

    def part(self, a, path):
        cv2.setNumThreads(1)
        p = sp.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{self.W}x{self.H}", "-r", str(FPS), "-i", "-",
                      "-c:v", "libx264", "-crf", "17", "-preset", "veryfast", "-threads", "1", "-pix_fmt", "yuv420p", "-color_primaries", "bt709",
                      "-color_trc", "bt709", "-colorspace", "bt709", path + ".tmp.mp4"], stdin=sp.PIPE)
        for n in range(a, min(a + PART, self.total)):
            p.stdin.write(self.frame(n).tobytes())
        p.stdin.close()
        if p.wait() == 0:
            os.replace(path + ".tmp.mp4", path)

    def render(self, minutes=1e3, out="final.mp4"):
        end = time.time() + minutes * 60
        d = "work/parts-" + hashlib.md5((self.raw + open(os.path.join(HERE, "text3d.py")).read()).encode()).hexdigest()[:8]
        os.makedirs(d, exist_ok=True)
        want = [(a, f"{d}/{a:05d}.mp4") for a in range(0, self.total, PART)]
        todo, run = [x for x in want if not os.path.exists(x[1])], []
        while (todo and time.time() < end) or run:
            run = [r for r in run if r.poll() is None]
            while todo and len(run) < (os.cpu_count() or 2) and time.time() < end:
                a, f = todo.pop(0)
                run.append(sp.Popen([sys.executable, os.path.join(HERE, "make.py"), self.path, "_part", str(a), f], env=dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")))
            time.sleep(0.3)
        left = [f for _, f in want if not os.path.exists(f)]
        print(f"{len(want) - len(left)} of {len(want)} parts ready", flush=True)
        if left:
            print("run the same command again to continue")
            return
        self.mix()
        open(f"{d}/list.txt", "w").writelines(f"file '{os.path.basename(f)}'\n" for _, f in want)
        sp.check_call(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", f"{d}/list.txt", "-i", "mix.wav", "-map", "0:v", "-map", "1:a",
                       "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "-shortest", out])
        print(f"{out} is ready: {self.total / FPS:.2f} seconds, {self.W}x{self.H}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    if sys.argv[2] == "_part":
        sys.stdout = open(os.devnull, "w")
    P, cmd, a = Project(sys.argv[1]), sys.argv[2], sys.argv[3:]
    if cmd == "check":
        P.check()
    elif cmd == "preview":
        P.stills([float(x) for x in a])
    elif cmd == "strip":
        P.stills([float(a[0]) + i * 2 / FPS for i in range(int(a[1]) if len(a) > 1 else 9)], "strip.jpg")
    elif cmd == "render":
        P.render(float(a[0]) if a else 1e3)
    elif cmd == "_part":
        P.part(int(a[0]), a[1])
    else:
        raise SystemExit(__doc__)
