"""Reference pictures of the 3D-print parts, rendered straight from the exported STL files
(so they show exactly what will be printed): a small z-buffer renderer in numpy, flat
shading + crease/silhouette outlines, laid out with matplotlib.

    python mech/render_parts.py   ->  mech/export/reference/*.png
"""
import math
import os
import struct

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.join(HERE, "export")
OUT = os.path.join(EXP, "reference")

PARTS = [  # file, label, material, colour (rgb 0-1), qty
    ("ivflow_chassis_pearl_white.stl", "1. Chassis", "Matte pearl white PLA", (0.93, 0.91, 0.87), 1),
    ("ivflow_back_shell_pearl_white.stl", "2. Back shell", "Matte pearl white PLA", (0.93, 0.91, 0.87), 1),
    ("ivflow_door_pearl_white_PETG.stl", "3. Door (snap latch)", "White PETG", (0.95, 0.95, 0.95), 1),
    ("ivflow_sensor_insert_black.stl", "4. Sensor insert", "Matte black PLA", (0.20, 0.20, 0.22), 1),
]
FRONT, BACK = (20, -60), (24, 120)       # (elevation, azimuth) in degrees; the front faces -Y
RES, SS = 900, 2                         # output pixels (long side), supersampling


def load_stl(path):
    d = open(path, "rb").read()
    n = struct.unpack("<I", d[80:84])[0]
    a = np.frombuffer(d[84:84 + n * 50], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    return a["v"].astype(float)


def render(meshes, elev, azim, res=RES):
    """meshes: list of (triangles (n,3,3), rgb). Returns an RGB image (h, w, 3) on white."""
    e, a = math.radians(elev), math.radians(azim)
    cam = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])
    right = np.cross(-cam, [0, 0, 1.0]); right /= np.linalg.norm(right)
    up = np.cross(right, -cam)
    light = cam + 0.7 * up - 0.4 * right; light /= np.linalg.norm(light)
    allv = np.vstack([m.reshape(-1, 3) for m, _ in meshes])
    sx, sy = allv @ right, allv @ up
    span = max(np.ptp(sx), np.ptp(sy)) * 1.08
    W = H = res * SS
    scale = W / span
    cx, cy = (sx.max() + sx.min()) / 2, (sy.max() + sy.min()) / 2
    zbuf = np.full((H, W), -np.inf)
    col = np.ones((H, W, 3))
    nbuf = np.zeros((H, W, 3))
    for tris, rgb in meshes:
        nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12
        nrm *= np.sign(nrm @ cam + 1e-12)[:, None]          # face the camera (two-sided)
        dark = max(rgb) < 0.3
        k = (0.55 if dark else 0.42) + (0.9 if dark else 0.58) * np.clip(nrm @ light, 0, 1)
        shade = np.clip(np.outer(k, rgb), 0, 1)
        P = np.stack([(tris @ right - cx) * scale + W / 2, H / 2 - (tris @ up - cy) * scale, tris @ cam], -1)
        for t in range(len(P)):
            (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = P[t]
            xa, xb = int(max(min(x0, x1, x2), 0)), int(min(max(x0, x1, x2), W - 1)) + 1
            ya, yb = int(max(min(y0, y1, y2), 0)), int(min(max(y0, y1, y2), H - 1)) + 1
            if xa >= xb or ya >= yb:
                continue
            den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(den) < 1e-9:
                continue
            gx, gy = np.meshgrid(np.arange(xa, xb) + 0.5, np.arange(ya, yb) + 0.5)
            w0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / den
            w1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / den
            w2 = 1 - w0 - w1
            inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            z = w0 * z0 + w1 * z1 + w2 * z2
            zs = zbuf[ya:yb, xa:xb]
            m = inside & (z > zs)
            zs[m] = z[m]
            col[ya:yb, xa:xb][m] = shade[t]
            nbuf[ya:yb, xa:xb][m] = nrm[t]
    # outlines: silhouette, depth steps and creases (normal change)
    hit = np.isfinite(zbuf)
    zf = np.where(hit, zbuf, zbuf[hit].min() - 100 if hit.any() else 0)
    edge = np.zeros((H, W), bool)
    for dy, dx in ((0, 1), (1, 0)):
        a_ = (slice(0, H - dy), slice(0, W - dx))
        b_ = (slice(dy, H), slice(dx, W))
        step = np.abs(zf[a_] - zf[b_]) > 1.5
        crease = (np.sum(nbuf[a_] * nbuf[b_], -1) < 0.94) & hit[a_] & hit[b_]
        e_ = step | crease | (hit[a_] != hit[b_])
        edge[a_] |= e_
    col[edge] = col[edge] * 0.25
    img = col.reshape(H // SS, SS, W // SS, SS, 3).mean((1, 3))   # anti-alias
    return img


def crop(img, pad=10):
    m = np.where(img.min(-1) < 0.985)
    if not len(m[0]):
        return img
    y0, y1, x0, x1 = m[0].min(), m[0].max(), m[1].min(), m[1].max()
    return img[max(y0 - pad, 0):y1 + pad, max(x0 - pad, 0):x1 + pad]


def size_of(tris):
    v = tris.reshape(-1, 3)
    return v.max(0) - v.min(0)


def part_sheet(fn, label, mat, rgb, qty):
    tris = load_stl(os.path.join(EXP, fn))
    s = size_of(tris)
    fig, axs = plt.subplots(1, 2, figsize=(11, 7), facecolor="white")
    for ax, (name, (el, az)) in zip(axs, (("front view", FRONT), ("back view", BACK))):
        ax.imshow(crop(render([(tris, rgb)], el, az)))
        ax.set_title(name, fontsize=11, color="#555")
        ax.axis("off")
    fig.suptitle(f"IVFlow v1  |  {label}", fontsize=16, fontweight="bold")
    fig.text(0.5, 0.03, f"File: {fn}     Material: {mat}     Qty: {qty}\n"
             f"Size: {s[0]:.1f} x {s[1]:.1f} x {s[2]:.1f} mm (width x depth x height)",
             ha="center", fontsize=11)
    out = os.path.join(OUT, fn.replace(".stl", ".png"))
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return out


def overview():
    meshes = [(load_stl(os.path.join(EXP, p[0])), p[3]) for p in PARTS]
    fig, axs = plt.subplots(1, 6, figsize=(20, 7), facecolor="white",
                            gridspec_kw={"width_ratios": [1, 1, 1, 1, 1.25, 1.25]})
    for ax, (tris, rgb), p in zip(axs[:4], meshes, PARTS):
        s = size_of(tris)
        ax.imshow(crop(render([(tris, rgb)], *(BACK if "insert" in p[0] else FRONT), res=600)))
        ax.set_title(f"{p[1]}\n{p[2]}\n{s[0]:.0f} x {s[1]:.0f} x {s[2]:.0f} mm", fontsize=10)
        ax.axis("off")
    axs[4].imshow(crop(render(meshes, *FRONT, res=700)))
    axs[4].set_title("Assembled, front\n(front face: 2 mm black acrylic,\nlaser cut, not printed)", fontsize=10)
    axs[5].imshow(crop(render(meshes, *BACK, res=700)))
    axs[5].set_title("Assembled, back\n(door closed, black insert\ninside the head)", fontsize=10)
    for ax in axs[4:]:
        ax.axis("off")
    fig.suptitle("IVFlow v1 enclosure: 4 parts to 3D print", fontsize=18, fontweight="bold")
    out = os.path.join(OUT, "ivflow_all_parts_overview.png")
    fig.savefig(out, dpi=110, bbox_inches="tight")
    plt.close(fig)
    return out


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for p in PARTS:
        print(part_sheet(*p))
    print(overview())
