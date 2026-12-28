"""3D camera tracking for short talking clips: point tracks on the room (the person is hidden) + bundle adjustment.
Made for small, smooth camera moves, where normal structure-from-motion often fails."""
import _lib  # noqa: F401  (packages unpacked by install.py)
import glob

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix


def _tracks(fs, d):
    cl = cv2.createCLAHE(3, (12, 8))
    G = [cl.apply(cv2.imread(f, 0)) for f in fs]
    H, W = G[0].shape
    ker, M = np.ones((31, 31), np.uint8), []
    for k in range(len(fs)):
        a = cv2.imread(f"{d}/matte/{k:04d}.png", 0)
        m = (cv2.dilate(a, ker) < 20).astype(np.uint8) * 255
        m[:6] = m[-6:] = 0
        m[:, :6] = m[:, -6:] = 0
        M.append(m)
    N, out = len(fs), []
    nx, ny = (6, 4) if W > H else (4, 6)
    lk = dict(winSize=(27, 27), maxLevel=4, criteria=(3, 40, 0.005))
    for k0 in sorted({0, N - 1} | set(range(0, N, 20))):
        q = []
        for gx in range(nx):
            for gy in range(ny):                             # spread the points over the whole picture, also on plain walls
                m = np.zeros_like(M[k0])
                y0, y1, x0, x1 = gy * H // ny, (gy + 1) * H // ny, gx * W // nx, (gx + 1) * W // nx
                m[y0:y1, x0:x1] = M[k0][y0:y1, x0:x1]
                c = cv2.goodFeaturesToTrack(G[k0], 14, 0.02, 16, mask=m)
                if c is not None:
                    q.append(c)
        if not q:
            continue
        q = np.concatenate(q).astype(np.float32)
        T = np.full((len(q), N, 2), np.nan)
        T[:, k0] = q[:, 0]
        for dr in (1, -1):
            p, ok, k = q.copy(), np.ones(len(q), bool), k0
            while 0 <= k + dr < N and ok.any():
                n, s, _ = cv2.calcOpticalFlowPyrLK(G[k], G[k + dr], p, None, **lk)
                b, s2, _ = cv2.calcOpticalFlowPyrLK(G[k + dr], G[k], n, None, **lk)
                k += dr
                xi = np.clip(np.nan_to_num(n[:, 0]).round().astype(int), 0, [W - 1, H - 1])
                ok &= (s.ravel() == 1) & (s2.ravel() == 1) & (np.linalg.norm(b[:, 0] - p[:, 0], axis=1) < 0.6) & (M[k][xi[:, 1], xi[:, 0]] > 0)
                T[ok, k] = n[ok, 0]
                p = n
        out.append(T)
    return (np.concatenate(out) if out else np.zeros((0, N, 2))), W, H


def _rot(r, X):
    t = np.linalg.norm(r, axis=1, keepdims=True) + 1e-12
    k = r / t
    return X * np.cos(t) + np.cross(k, X) * np.sin(t) + k * (k * X).sum(1, keepdims=True) * (1 - np.cos(t))


def track(d):
    fs = sorted(glob.glob(f"{d}/frames/*.jpg"))
    T, W, H = _tracks(fs, d)
    N = len(fs)
    F = (1500.0 / 1920 * W) if W > H else (1700.0 / 1920 * H)
    T = T[np.isfinite(T[:, :, 0]).sum(1) >= min(16, N // 2)]
    ks = np.unique(np.append(np.arange(0, N, 3), N - 1))
    O = T[:, ks]
    v = np.isfinite(O[:, :, 0])
    good = v.sum(1) >= 6
    O, v = O[good], v[good]
    J, m = len(O), len(ks)
    if J < 25:
        print("  WEAK camera track: too few points in the room. The text will stay still in the picture (fine for a locked camera).")
        return False
    U, mid = (O - [W / 2, H / 2]) / F, m // 2
    cam = np.zeros((m, 6))                                   # start: only panning, every point on one depth
    for a in list(range(mid + 1, m)) + list(range(mid - 1, -1, -1)):
        b = a - 1 if a > mid else a + 1
        w = v[:, a] & v[:, b]
        s = np.median(U[w, a] - U[w, b], 0) if w.sum() > 5 else [0, 0]
        cam[a, :3] = cam[b, :3] + [-s[1], s[0], 0]
    P = np.zeros((J, 3))
    for j in range(J):
        a = np.where(v[j])[0]
        a = a[np.argmin(abs(a - mid))]
        r = cv2.Rodrigues(cam[a, :3])[0].T @ np.append(U[j, a], 1)
        P[j] = [r[0] / r[2], r[1] / r[2], 1]
    pj, ck = np.where(v)
    ob, hold = U[pj, ck], [8.0, 400.0]

    def reproject(c, P):
        w = np.exp(P[:, 2:3] - 1)
        X = np.concatenate([P[:, :2], np.ones((J, 1))], 1)
        Y = _rot(c[ck, :3], X[pj]) + c[ck, 3:] * w[pj]
        return (Y[:, :2] / Y[:, 2:] - ob) * F

    def res(x):
        c, P = x[:6 * m].reshape(m, 6), x[6 * m:].reshape(J, 3)
        e = reproject(c, P)
        e = e / np.sqrt(np.sqrt(1 + (e ** 2).sum(1, keepdims=True) / 4))
        s = (c[2:] - 2 * c[1:-1] + c[:-2]) * F * 0.25        # the camera moves smoothly
        return np.concatenate([e.ravel(), s.ravel(), c[mid] * 1e4, (P[:, 2] - 1) * hold[0], (c[:, 3:] * hold[1]).ravel()])

    n, r = len(pj) * 2, np.arange(len(pj))
    S = lil_matrix((n + (m - 2) * 6 + 6 + J + 3 * m, 6 * m + 3 * J), dtype=int)
    for q in range(6):
        S[2 * r, 6 * ck + q] = 1
        S[2 * r + 1, 6 * ck + q] = 1
        S[n + (m - 2) * 6 + q, 6 * mid + q] = 1
        for a in range(m - 2):
            S[n + a * 6 + q, [6 * a + q, 6 * a + 6 + q, 6 * a + 12 + q]] = 1
    for q in range(3):
        S[2 * r, 6 * m + 3 * pj + q] = 1
        S[2 * r + 1, 6 * m + 3 * pj + q] = 1
    b = n + (m - 2) * 6 + 6
    S[b + np.arange(J), 6 * m + 3 * np.arange(J) + 2] = 1
    for a in range(m):
        for q in range(3):
            S[b + J + 3 * a + q, 6 * a + 3 + q] = 1
    opt = dict(jac_sparsity=S, x_scale="jac", method="trf")
    x = least_squares(res, np.concatenate([cam.ravel(), P.ravel()]), max_nfev=15, **opt).x
    hold[:] = [0.8, 1.5]
    x = least_squares(res, x, max_nfev=25, **opt).x
    c, P = x[:6 * m].reshape(m, 6), x[6 * m:].reshape(J, 3)
    e = np.linalg.norm(reproject(c, P), axis=1)
    R = np.array([cv2.Rodrigues(q)[0] for q in c[:, :3]])
    C = np.array([-a.T @ t for a, t in zip(R, c[:, 3:])])
    np.savez(f"{d}/camera.npz", frames=ks, R=R, C=C, P=np.concatenate([P[:, :2], np.ones((J, 1))], 1) / np.exp(P[:, 2:3] - 1), F=F)
    ok = np.median(e) < 2 and np.percentile(e, 90) < 14
    print(f"  camera {'GOOD' if ok else 'WEAK (look at a preview; a sharper room and one steady camera move help)'}: {J} points, error {np.median(e):.2f} px", flush=True)
    return True
