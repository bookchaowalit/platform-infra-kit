"""The surface of prod model3d, one part at a time: shape, colour, normals, roughness,
metal, shade. Called by prod_model3d.py, not by hand.

  python prod_model3d_surface.py <request.json>       (in the TripoSR venv: xatlas)

The engines (prod_model3d_run.py, prod_model3d_hy.py) leave a raw mesh (.npz: verts,
faces, and TripoSR's guess at the colours; Hunyuan3D has none and borrows them). Here it is smoothed, brought to its
face budget, unwrapped, and coloured: the camera of each picture is fitted to the
shape's outline, and what a picture shows takes the picture's own pixels; the rest
takes the model's guess, its colours brought in line with the picture's at the
border. Every part is written as a file (<name>_parts/), and the .glb is made from
those files alone (build), so an edited part gives a new .glb without the AI.

Models here are glTF-upright (+Y) with the picture's side at -Z, as prod model3d has
always written them. Angles: 180 is the picture's side, 0 the back, 90 the side on the
left hand of someone looking at the picture, 270 the right.

numpy and Pillow only at import; scipy and xatlas where they are used, so build() and
the tests run anywhere.
"""

import io
import itertools
import json
import pathlib
import struct
import subprocess
import sys
import time

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
VIEWS = {
    "back": (0.0, 0.0),
    "left": (90.0, 0.0),
    "right": (270.0, 0.0),
    "top": (180.0, 90.0),
}
MAPS = ("color", "normal", "roughness", "metallic", "ao", "coat")
# prod rig (which way is the front) and prod_blend_light (vertex colours are sRGB) look
# for trimesh's name in the file: these files follow the same two rules
GENERATOR = "prod model3d, laid out as https://github.com/mikedh/trimesh"


# ---------------------------------------------------------------- mesh basics


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def add_at(index, values, n):
    """Sums of `values` (m, 3) per index, like np.add.at but quick."""
    return np.stack(
        [np.bincount(index, values[:, c], minlength=n) for c in range(3)], 1
    )


def face_cross(verts, faces):
    a, b, c = (verts[faces[:, i]] for i in range(3))
    return np.cross(b - a, c - a)


def vertex_normals(verts, faces):
    cross = face_cross(verts, faces)
    total = sum(add_at(faces[:, i], cross, len(verts)) for i in range(3))
    return unit(total)


def volume(verts, faces):
    a, b, c = (verts[faces[:, i]] for i in range(3))
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


def edges_of(faces):
    e = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]))
    return np.unique(e, axis=0)


def face_pairs(faces):
    """Pairs of faces that share an edge."""
    e = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]))
    who = np.tile(np.arange(len(faces)), 3)
    key = e[:, 0].astype(np.int64) * (int(faces.max()) + 1) + e[:, 1]
    order = np.argsort(key, kind="stable")
    key, who = key[order], who[order]
    same = np.nonzero(key[1:] == key[:-1])[0]
    return who[same], who[same + 1]


# ---------------------------------------------------------------- shape: SMOOTH


def taubin(verts, faces, rounds, lam=0.5, mu=-0.53):
    """Low-pass smoothing that gives back what it shrinks (Taubin 1995)."""
    e = edges_of(faces)
    n = len(verts)
    i, j = np.concatenate([e[:, 0], e[:, 1]]), np.concatenate([e[:, 1], e[:, 0]])
    count = np.maximum(np.bincount(i, minlength=n), 1)[:, None]
    v = verts.copy()
    for _ in range(rounds):
        for step in (lam, mu):
            v = v + step * (add_at(i, v[j], n) / count - v)
    return v


def flatten(verts, faces, rounds, sigma):
    """Bilateral smoothing of the face directions, then corners moved to fit them
    (Zheng 2011, Sun 2007): neighbours that nearly agree are evened out, a real edge
    (more than about `sigma` apart, in units of direction) stays an edge."""
    a, b = face_pairs(faces)
    i, j = np.concatenate([a, b]), np.concatenate([b, a])
    cross = face_cross(verts, faces)
    area = np.linalg.norm(cross, axis=1)
    normal = unit(cross)
    m = len(faces)
    for _ in range(rounds):
        apart = ((normal[i] - normal[j]) ** 2).sum(1)
        w = area[j] * np.exp(-apart / (2 * sigma**2))
        normal = unit(normal * area[:, None] + add_at(i, normal[j] * w[:, None], m))
    n = len(verts)
    who = faces.T.ravel()
    fid = np.tile(np.arange(m), 3)
    count = np.maximum(np.bincount(who, minlength=n), 1)[:, None]
    v = verts.copy()
    for _ in range(12):
        middle = v[faces].mean(1)
        gap = np.einsum("ij,ij->i", normal[fid], middle[fid] - v[who])
        v = v + add_at(who, normal[fid] * gap[:, None], n) / count
    return v


def smooth(verts, faces, amount):
    """SMOOTH (0-1): the ripples of the marching-cubes grid out, the volume and the
    real edges kept. No corner moves further than a few grid steps, so thin parts
    (an antenna) do not melt."""
    if amount <= 0:
        return verts
    e = edges_of(faces)
    step = np.median(np.linalg.norm(verts[e[:, 0]] - verts[e[:, 1]], axis=1))
    before = volume(verts, faces)
    v = taubin(verts, faces, max(1, round(10 * amount)))
    v = flatten(v, faces, round(30 * amount), 0.2 + 0.25 * amount)
    move = v - verts
    far = np.linalg.norm(move, axis=1, keepdims=True)
    v = verts + move * np.minimum(1, 4 * amount * step / np.maximum(far, 1e-12))
    after = volume(v, faces)
    if before > 0 and after > 0:  # the little that is still lost: grown back evenly
        middle = v.mean(0)
        v = middle + (v - middle) * float(
            np.clip((before / after) ** (1 / 3), 0.98, 1.02)
        )
    return v


def largest_parts(verts, faces, least=0.002):
    """Without crumbs: loose bits of under 0.2% of the faces."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    e = edges_of(faces)
    n = len(verts)
    graph = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n))
    _, label = connected_components(graph, directed=False)
    of = label[faces[:, 0]]
    size = np.bincount(of, minlength=label.max() + 1)
    keep = size[of] >= least * len(faces)
    faces = faces[keep]
    used, inverse = np.unique(faces, return_inverse=True)
    return used, inverse.reshape(-1, 3)


def tip(angle):
    """Turn about the picture's left-right axis: the top goes `angle` degrees away from
    the side the picture was taken from."""
    a = np.radians(angle)
    c, s = np.cos(a), np.sin(a)
    return np.array([[1.0, 0, 0], [0, c, -s], [0, s, c]])


def lean(verts, faces):
    """How many degrees the model leans towards the picture. TripoSR takes every picture
    as seen from level, so a thing seen from above comes out tipped forward. Found for
    round and boxy things: stood up straight, they look the same turned half round.
    0 when no angle does that clearly (a figure, a shoe)."""
    from scipy.spatial import cKDTree

    area = np.linalg.norm(face_cross(verts, faces), axis=1)
    pick = np.random.default_rng(0).choice(len(faces), 5000, p=area / area.sum())
    points = verts[faces[pick]].mean(1)
    size = np.ptp(points, axis=0).max()

    def odd(angle):
        p = points @ tip(angle).T
        tree = cKDTree(p)
        axis = np.median(p, axis=0)
        for _ in range(8):
            q = p * [-1, 1, -1] + 2 * axis * [1, 0, 1]
            dist, idx = tree.query(q)
            near = dist <= np.quantile(dist, 0.75)
            axis = axis + (p[idx] - q)[near].mean(0) / 2
        return float(dist[near].mean() / size)

    angles = np.arange(-10, 61, 5.0)
    score = np.array([odd(a) for a in angles])
    best = angles[score.argmin()]
    fine = np.arange(best - 4, best + 4.1, 1.0)
    values = np.array([odd(a) for a in fine])
    angle, value = float(fine[values.argmin()]), float(values.min())
    level = float(score[angles == 0][0])
    return angle if value < 0.022 and level > 1.25 * value else 0.0


# ---------------------------------------------------------------- drawing triangles


def raster(tri, w, h, depth=None, lens=None, chunk=6_000_000):
    """Which triangle covers each pixel and where: (face or -1, barycentric b, c), each
    (h, w). `tri` (n, 3, 2) in pixels, a pixel's middle at +0.5. With `depth` (n, 3) the
    largest (nearest) wins; without, triangles must not overlap (a UV layout). `lens`
    (n, 3) is each corner's distance through a lens, which bends how depth runs."""
    face = np.full(h * w, -1, np.int32)
    bb, cc = np.zeros(h * w, np.float32), np.zeros(h * w, np.float32)
    zbuf = np.full(h * w, -np.inf, np.float32) if depth is not None else None
    lo = np.ceil(tri.min(1) - 0.5).astype(np.int64)
    hi = np.floor(tri.max(1) - 0.5).astype(np.int64)
    lo = np.maximum(lo, 0)
    hi = np.minimum(hi, [w - 1, h - 1])
    size = np.maximum(hi - lo + 1, 0)
    count = size[:, 0] * size[:, 1]
    p, q, r = tri[:, 0], tri[:, 1], tri[:, 2]
    area = (q[:, 0] - p[:, 0]) * (r[:, 1] - p[:, 1]) - (q[:, 1] - p[:, 1]) * (
        r[:, 0] - p[:, 0]
    )
    ids = np.nonzero((count > 0) & (np.abs(area) > 1e-12))[0]
    if not len(ids):
        return face.reshape(h, w), bb.reshape(h, w), cc.reshape(h, w)
    part = np.cumsum(count[ids]) // chunk
    for g in np.unique(part):
        f = ids[part == g]
        n = count[f]
        who = np.repeat(f, n)
        k = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        x = lo[who, 0] + k % size[who, 0]
        y = lo[who, 1] + k // size[who, 0]
        px, py = x + 0.5 - p[who, 0], y + 0.5 - p[who, 1]
        e1, e2 = q[who] - p[who], r[who] - p[who]
        b = (px * e2[:, 1] - py * e2[:, 0]) / area[who]
        c = (e1[:, 0] * py - e1[:, 1] * px) / area[who]
        ok = (b >= -1e-6) & (c >= -1e-6) & (b + c <= 1 + 1e-6)
        who, b, c = who[ok], b[ok], c[ok]
        at = y[ok] * w + x[ok]
        if depth is not None:
            share = np.stack([1 - b - c, b, c], 1)
            if lens is not None:
                share = share / lens[who]
                share /= share.sum(1, keepdims=True)
            z = (depth[who] * share).sum(1).astype(np.float32)
            np.maximum.at(zbuf, at, z)
            won = z >= zbuf[at]
            at, who, b, c = at[won], who[won], b[won], c[won]
        face[at], bb[at], cc[at] = who, b, c
    return face.reshape(h, w), bb.reshape(h, w), cc.reshape(h, w)


def cover_edges(tri, face, b, c):
    """raster()'s answer for a UV layout, with the pixels that a face only touches filled
    in too: a piece narrower than a pixel covers no pixel's middle, and would otherwise
    show the colour of whatever piece lies beside it as a thin line."""
    h, w = face.shape
    face, b, c = face.ravel().copy(), b.ravel().copy(), c.ravel().copy()
    corner = np.eye(3)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        p, q = tri[:, i], tri[:, j]
        n = np.ceil(np.abs(q - p).max(1) * 2).astype(np.int64) + 1  # every half pixel
        who = np.repeat(np.arange(len(tri)), n)
        k = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        t = (k / np.maximum(n[who] - 1, 1))[:, None]
        xy = np.floor(p[who] * (1 - t) + q[who] * t).astype(np.int64)
        at = np.clip(xy[:, 1], 0, h - 1) * w + np.clip(xy[:, 0], 0, w - 1)
        free = face[at] < 0
        at, who, t = at[free], who[free], t[free]
        share = corner[i] * (1 - t) + corner[j] * t
        face[at], b[at], c[at] = who, share[:, 1], share[:, 2]
    return face.reshape(h, w), b.reshape(h, w), c.reshape(h, w)


def mix(values, faces, face, b, c):
    """Corner `values` at the points (face, b, c) that raster found."""
    f = faces[face]
    b, c = b[:, None], c[:, None]
    return values[f[:, 0]] * (1 - b - c) + values[f[:, 1]] * b + values[f[:, 2]] * c


# ---------------------------------------------------------------- the camera


def axes(az, el):
    """(right, up, toward the camera) of a camera at this angle and height."""
    a, e = np.radians(az), np.radians(el)
    toward = np.array([np.sin(a) * np.cos(e), np.sin(e), np.cos(a) * np.cos(e)])
    right = np.array([np.cos(a), 0.0, -np.sin(a)])
    return right, np.cross(toward, right), toward


def project(points, cam):
    """Pixel column, row and depth (nearer is larger) of each point. The camera: az, el,
    near (1/distance; 0 is a very long lens), scale (pixels a unit at the middle) and
    the pixel (x, y) where the model's middle falls."""
    right, up, toward = axes(cam["az"], cam["el"])
    d = points @ toward
    grow = cam["scale"] / np.maximum(1 - cam["near"] * d, 0.2)
    return cam["x"] + (points @ right) * grow, cam["y"] - (points @ up) * grow, d


def to_camera(points, cam):
    """Unit direction from each point to the camera."""
    toward = axes(cam["az"], cam["el"])[2]
    if cam["near"] < 1e-6:
        return np.broadcast_to(toward, points.shape)
    return unit(toward / cam["near"] - points)


def draw(verts, faces, cam, w, h):
    """(face, b, c, depth) as this camera sees the model. Through a lens the far half of a
    slanted face takes less room than the near half: what runs evenly over the picture is
    1/distance, so the shares b and c, and the depth compared, are weighed by that."""
    col, row, d = project(verts, cam)
    lens = np.maximum(1 - cam["near"] * d, 0.2)  # as in project()
    xy = np.stack([col, row], 1)[faces]
    face, b, c = raster(xy, w, h, d[faces], lens[faces])
    depth = np.full((h, w), -np.inf)
    hit = face >= 0
    corners = faces[face[hit]]
    share = np.stack([1 - b[hit] - c[hit], b[hit], c[hit]], 1) / lens[corners]
    share /= share.sum(1, keepdims=True)
    b[hit], c[hit] = share[:, 1], share[:, 2]
    depth[hit] = (d[corners] * share).sum(1)
    return face, b, c, depth


def overlap(a, b):
    return float((a & b).sum() / max((a | b).sum(), 1))


def fit_camera(
    verts,
    faces,
    rgba,
    starts,
    colours=None,
    sure=None,
    spread=25.0,
    tall=(-15, 60),
    hold=0.0,
):
    """The camera a picture was taken with, found by laying the shape's outline over
    the cut-out's (and, when the model guessed colours, its colours over the picture's:
    that settles what an outline alone cannot, as the turn of a round jar).
    `sure` (0-1 a corner) says where those colours may be trusted. starts: [(az, el,
    near)] to try; `hold` keeps it near their angle. A light mesh is enough here."""
    from scipy import ndimage
    from scipy.optimize import minimize

    size = 160
    alpha = rgba[..., 3] > 127
    ys, xs = np.nonzero(alpha)
    box = max(np.ptp(xs), np.ptp(ys)) + 1
    k = size * 0.86 / box  # picture pixels to the small picture's
    ox = size / 2 - (xs.min() + xs.max() + 1) / 2 * k
    oy = size / 2 - (ys.min() + ys.max() + 1) / 2 * k
    gx, gy = np.meshgrid(np.arange(size) + 0.5, np.arange(size) + 0.5)
    blur = max(0.5, 0.35 / k)
    where = [(gy - oy) / k - 0.5, (gx - ox) / k - 0.5]
    small = ndimage.map_coordinates(
        ndimage.gaussian_filter(alpha.astype(np.float32), blur), where, order=1
    )
    mask = small > 0.5
    soft = ndimage.gaussian_filter(mask.astype(np.float32), 1.5)
    tone = None
    if colours is not None:
        full = rgba[..., :3].astype(np.float32) * alpha[..., None]
        tone = np.stack(
            [
                ndimage.map_coordinates(
                    ndimage.gaussian_filter(full[..., i], blur), where, order=1
                )
                for i in range(3)
            ],
            -1,
        ) / np.maximum(small[..., None], 0.05)
        tone = tone / 255.0
        guess = np.column_stack(
            [colours / 255.0, np.ones(len(colours)) if sure is None else sure]
        ).astype(np.float32)
    middle = (verts.min(0) + verts.max(0)) / 2
    v = verts - middle

    def place(az, el, near):
        """Scale and position that lay the shape's box on the cut-out's."""
        cam = {"az": az, "el": el, "near": near, "scale": 1.0, "x": 0.0, "y": 0.0}
        col, row, _ = project(v, cam)
        a, b = np.ptp(col), np.ptp(row)
        my, mx = np.nonzero(mask)
        ta, tb = np.ptp(mx) + 1, np.ptp(my) + 1
        cam["scale"] = float((a * ta + b * tb) / (a * a + b * b))
        cam["x"] = float(
            (mx.min() + mx.max() + 1) / 2 - (col.min() + col.max()) / 2 * cam["scale"]
        )
        cam["y"] = float(
            (my.min() + my.max() + 1) / 2 - (row.min() + row.max()) / 2 * cam["scale"]
        )
        return cam

    def loss(cam, start):
        if tone is None:
            col, row, _ = project(v, cam)
            face, b, c = raster(np.stack([col, row], 1)[faces], size, size)
        else:
            face, b, c, _ = draw(v, faces, cam, size, size)
        seen = face >= 0
        mine = ndimage.gaussian_filter(seen.astype(np.float32), 1.5)
        out = float(np.abs(mine - soft).sum() / soft.sum())
        if tone is not None:
            both = (face >= 0) & mask
            if both.any():
                got = mix(guess, faces, face[both], b[both], c[both])
                w = got[:, 3]
                off = np.abs(got[:, :3] - tone[both]).mean(1)
                out += 0.7 * float((off * w).sum() / len(w) / 0.25)
        # a lens and a height nobody uses only when the outline asks for them
        out += 0.02 * abs(cam["near"] - 0.35) + 0.0004 * abs(cam["el"])
        return out + hold * abs(cam["az"] - start)

    tried = []
    for az, el, near in starts:
        cam = place(az, el, near)
        tried.append((loss(cam, az), az, cam))
    tried.sort(key=lambda t: t[0])
    best = None
    picked = []
    for value, az, cam in tried:
        if all(
            abs((az - p + 180) % 360 - 180) > 20 or abs(cam["el"] - e) > 12
            for p, e in picked
        ):
            picked.append((az, cam["el"]))
        else:
            continue
        s0 = cam["scale"]

        def unpack(p, cam=cam, s0=s0):
            return {
                "az": cam["az"] + float(np.clip(p[0], -2.5, 2.5)) * spread / 2.5,
                "el": float(np.clip(cam["el"] + p[1] * 10, *tall)),
                "near": float(np.clip(cam["near"] + p[2] * 0.2, 0, 0.8)),
                "scale": s0 * float(np.exp(np.clip(p[3], -3, 3) * 0.05)),
                "x": cam["x"] + p[4] * 3,
                "y": cam["y"] + p[5] * 3,
            }

        start = np.zeros(6)
        steps = np.vstack([start, np.diag([0.6, 0.6, 0.6, 0.6, 0.6, 0.6])])
        r = minimize(
            lambda p, u=unpack, az=az: loss(u(p), az),
            start,
            method="Nelder-Mead",
            options={
                "initial_simplex": steps,
                "maxfev": 260,
                "xatol": 0.01,
                "fatol": 1e-4,
            },
        )
        if best is None or r.fun < best[0]:
            best = (r.fun, unpack(r.x))
        if len(picked) == 3:
            break
    cam = best[1]
    # back to the picture's own pixels
    cam["scale"] /= k
    cam["x"], cam["y"] = (cam["x"] - ox) / k, (cam["y"] - oy) / k
    cam["middle"] = [float(x) for x in middle]  # points are seen from here
    return cam


# ---------------------------------------------------------------- light and colour


def luminance(rgb):
    return rgb @ np.array([0.299, 0.587, 0.114])


def light_terms(n):
    """The nine smooth patterns that soft light draws on a surface (second-order
    spherical harmonics) at these directions."""
    x, y, z = n[:, 0], n[:, 1], n[:, 2]
    return np.stack(
        [np.ones_like(x), x, y, z, x * y, y * z, x * z, x * x - y * y, 3 * z * z - 1], 1
    )


def fit_light(rgb, normals, groups=8, rounds=6):
    """The light on these points, as weights of the smooth patterns (in logarithms), told
    apart from the paint: brightness explained by which way the surface faces, after
    each group of points of one hue has had its own level taken off."""
    from scipy.cluster.vq import kmeans2

    n = len(rgb)
    pick = np.random.default_rng(0).choice(n, min(n, 40000), replace=False)
    rgb = rgb[pick]
    lum = np.log(np.maximum(luminance(rgb), 4.0) / 255.0)
    hue = chroma(rgb) * 6
    _, group = kmeans2(hue, groups, minit="++", rng=np.random.default_rng(0))
    own = np.eye(groups)[group]
    terms = light_terms(normals[pick])[:, 1:]
    a = np.hstack([own, terms])
    keep = 1e-2 * len(pick) * np.diag([1e-6] * groups + [0.3] * terms.shape[1])
    w = np.ones(len(pick))
    for _ in range(rounds):  # edges of print and highlights count less each round
        aw = a * w[:, None]
        x = np.linalg.solve(a.T @ aw + keep + 1e-9 * np.eye(a.shape[1]), aw.T @ lum)
        off = lum - a @ x
        w = 1 / (1 + (off / max(1.5 * np.median(np.abs(off)), 0.02)) ** 2)
    return x[groups:]


def shading(light, normals):
    """How bright this light makes surfaces facing these ways (1 = the middle)."""
    level = light_terms(normals)[:, 1:] @ light
    level -= np.median(level)
    return np.exp(np.clip(level, np.log(0.4), np.log(1.8)))


def light_slope(light, n):
    """How the brightness (in logarithms) changes as the surface turns, along it."""
    x, y, z = n[:, 0], n[:, 1], n[:, 2]
    a, b, c, xy, yz, xz, x2, z2 = light
    g = np.stack(
        [
            a + xy * y + xz * z + 2 * x2 * x,
            b + xy * x + yz * z - 2 * x2 * y,
            c + yz * y + xz * x + 6 * z2 * z,
        ],
        1,
    )
    return g - n * np.einsum("ij,ij->i", g, n)[:, None]


def chroma(rgb):
    hue = rgb / np.maximum(rgb.sum(-1, keepdims=True), 1.0)
    return np.stack([hue[..., 0] - hue[..., 1], hue[..., 1] - hue[..., 2]], -1)


def lab(rgb):
    """CIE Lab of sRGB 0-255."""
    c = np.asarray(rgb, np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = [[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]
    xyz = c @ np.array(m).T / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack(
        [
            116 * f[..., 1] - 16,
            500 * (f[..., 0] - f[..., 1]),
            200 * (f[..., 1] - f[..., 2]),
        ],
        -1,
    )


def parse_materials(text):
    """[{'color': (r, g, b), 'metal'.., 'rough'.., 'coat'.., 'within'..}] from lines like
    `#c0a060: metal 1, rough 0.25`. ValueError names the line that is wrong."""
    out = []
    for no, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        head, sep, rest = line.partition(":")
        code = head.strip().lstrip("#")
        try:
            if not sep or len(code) != 6:
                raise ValueError
            region = {"color": tuple(int(code[i : i + 2], 16) for i in (0, 2, 4))}
            for part in rest.replace("=", " ").split(","):
                if not part.strip():
                    continue
                key, value = part.split()
                low, high = {
                    "metal": (0, 1),
                    "rough": (0, 1),
                    "coat": (0, 1),
                    "within": (2, 100),
                }[key.lower()]
                value = float(value)
                if not low <= value <= high:
                    raise ValueError
                region[key.lower()] = value
        except (ValueError, KeyError):
            raise ValueError(
                f"line {no}: {line!r} (write it as `#c0a060: metal 1, rough 0.25`;"
                " also coat 0-1, within 2-100: how far a colour may be, 20)"
            ) from None
        out.append(region)
    return out


def region_maps(rgb, regions, rough, metal, coat):
    """(roughness, metallic, coat) 0-1 for each colour in `rgb` (n, 3): a point belongs
    to the region whose colour is nearest, softly at the limit. Lightness counts half: a
    shadow does not change what a thing is made of."""
    n = len(rgb)
    out = [np.full(n, v, np.float32) for v in (rough, metal, coat)]
    if not regions:
        return out
    scale = np.array([0.5, 1.0, 1.0])
    here = lab(rgb) * scale
    far = np.stack(
        [np.linalg.norm(here - lab(r["color"]) * scale, axis=1) for r in regions]
    )
    best = far.argmin(0)
    for i, r in enumerate(regions):
        within = r.get("within", 20.0)
        share = np.clip((within * 1.15 - far[i]) / (within * 0.3), 0, 1) * (best == i)
        for m, key in zip(out, ("rough", "metal", "coat"), strict=True):
            if key in r:
                m += (share * (r[key] - m)).astype(np.float32)
    return out


# ---------------------------------------------------------------- what a picture shows


def steps(x, low, high):
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


class View:
    """One picture laid on the model: its fitted camera, what it shows, its colours."""

    def __init__(self, name, rgba, verts, faces, normals, cam):
        from scipy import ndimage

        self.name, self.cam = name, cam
        self.verts_middle = np.array(cam["middle"])
        self.h, self.w = rgba.shape[:2]
        alpha = rgba[..., 3] > 127
        self.alpha = alpha
        ys, xs = np.nonzero(alpha)
        self.span = max(np.ptp(xs), np.ptp(ys)) + 1
        # half-background pixels on the cut-out's edge: the nearest colour inside
        inner = ndimage.binary_erosion(
            alpha, iterations=max(1, round(0.003 * self.span))
        )
        if inner.sum() < 0.3 * alpha.sum():
            inner = alpha
        _, (iy, ix) = ndimage.distance_transform_edt(~inner, return_indices=True)
        self.rgb = rgba[..., :3][iy, ix].astype(np.float32)
        self.plain = self.rgb
        face, b, c, depth = draw(verts - self.verts_middle, faces, cam, self.w, self.h)
        self.face, self.b, self.c, self.depth = face, b, c, depth
        self.normal = np.zeros((self.h, self.w, 3), np.float32)
        hit = face >= 0
        self.match = overlap(hit, alpha)
        self.normal[hit] = unit(mix(normals, faces, face[hit], b[hit], c[hit]))
        # trust falls off towards outlines and where one part passes behind another: a
        # small error of the fit would put one part's colour on the other
        solid = np.where(hit, depth, depth[hit].min() - 1 if hit.any() else 0)
        jump = ndimage.maximum_filter(solid, 3) - ndimage.minimum_filter(solid, 3)
        size = float(np.ptp(verts, axis=0).max())
        rim = (jump > 0.05 * size) | ~hit | ~alpha
        away = ndimage.distance_transform_edt(~rim)
        self.trust = steps(away, 0.002 * self.span, 0.012 * self.span).astype(
            np.float32
        )
        self.size = size

    def sample(self, image, col, row, order=1):
        from scipy import ndimage

        at = [row - 0.5, col - 0.5]
        if image.ndim == 2:
            return ndimage.map_coordinates(image, at, order=order, mode="nearest")
        return np.stack(
            [
                ndimage.map_coordinates(image[..., i], at, order=order, mode="nearest")
                for i in range(image.shape[2])
            ],
            1,
        )

    def look(self, points, normals):
        """(column, row, weight 0-1) of points on the model: 0 when the picture does
        not show them, or only at a slant."""
        points = points - self.verts_middle
        col, row, d = project(points, self.cam)
        ci = np.clip(col.astype(int), 0, self.w - 1)
        ri = np.clip(row.astype(int), 0, self.h - 1)
        inside = (col >= 0) & (col < self.w) & (row >= 0) & (row < self.h)
        front = d >= self.depth[ri, ci] - 0.012 * self.size
        facing = np.einsum("ij,ij->i", normals, to_camera(points, self.cam))
        weight = steps(facing, 0.12, 0.45) * self.sample(self.trust, col, row)
        return col, row, np.where(inside & front, weight, 0.0)

    def take_light_out(self, amount):
        """DELIGHT: the light the picture was taken in, out of its colours."""
        from scipy import ndimage

        on = (self.face >= 0) & self.alpha
        if amount <= 0 or on.sum() < 500:
            return
        light = np.ones((self.h, self.w), np.float32)
        n = self.normal[on]
        light[on] = shading(fit_light(self.rgb[on], n), n)
        _, (iy, ix) = ndimage.distance_transform_edt(~on, return_indices=True)
        light = light[iy, ix]
        gain = np.power(np.maximum(light, 0.05), -amount)[..., None]
        self.rgb = np.clip(self.rgb * gain, 0, 255)

    def relief(self):
        """Fine height from the picture's own shading, in picture pixels. The light is
        known from the large form (fit_light), so a spot that is brighter than the model
        explains must turn towards it, a darker one away; those slopes added up are a
        height. Where the hue changes or the brightness jumps it is print, not form."""
        from scipy import ndimage

        on = (self.face >= 0) & self.alpha
        out = np.zeros((self.h, self.w), np.float32)
        if on.sum() < 500:
            return out
        n = self.normal[on].astype(np.float64)
        light = fit_light(self.plain[on], n)
        lum = np.log(np.maximum(luminance(self.plain), 6.0) / 255.0)
        rest = np.zeros_like(lum)
        rest[on] = lum[on] - light_terms(n)[:, 1:] @ light
        fine, wide = max(0.6, 0.0008 * self.span), 0.012 * self.span
        full = np.maximum(ndimage.gaussian_filter(on.astype(np.float32), wide), 1e-3)
        band = (
            ndimage.gaussian_filter(rest, fine)
            - ndimage.gaussian_filter(rest, wide) / full
        )
        jump = ndimage.gaussian_gradient_magnitude(lum, fine) * wide / 0.35
        hue = chroma(ndimage.gaussian_filter(self.plain, (fine, fine, 0)))
        paint = (
            sum(
                ndimage.gaussian_gradient_magnitude(hue[..., i], fine) for i in range(2)
            )
            * wide
            / 0.04
        )
        print_ = ndimage.maximum_filter(
            np.maximum(jump, paint), size=max(3, round(1.5 * wide))
        )
        band = band / (1 + print_**4)
        g = light_slope(light, n)
        turn = g * (band[on] / ((g**2).sum(1) + 0.2**2))[:, None]
        turn *= np.minimum(1, 0.5 / np.maximum(np.linalg.norm(turn, axis=1), 1e-9))[
            :, None
        ]
        right, up, toward = axes(self.cam["az"], self.cam["el"])
        flat = np.maximum(n @ toward, 0.35)
        trust = self.trust[on]
        slope = np.zeros((2, self.h, self.w))
        slope[0][on] = -(turn @ right) / flat * trust  # along the columns
        slope[1][on] = (turn @ up) / flat * trust  # along the rows (down)
        # the height whose slopes come closest to these (Frankot and Chellappa 1988)
        wx = np.fft.fftfreq(self.w)[None, :] * 2 * np.pi
        wy = np.fft.fftfreq(self.h)[:, None] * 2 * np.pi
        square = wx**2 + wy**2
        square[0, 0] = 1
        fx, fy = np.fft.fft2(slope[0]), np.fft.fft2(slope[1])
        height = np.real(np.fft.ifft2((-1j * wx * fx - 1j * wy * fy) / square))
        height -= ndimage.gaussian_filter(height, 2 * wide)
        return (height * self.trust).astype(np.float32)


# ---------------------------------------------------------------- the maps


def fill_colours(verts, guess, real, weight):
    """Colours for corners no picture shows: the model's guess, moved to the pictures'
    colours near the border with what they show (and evenly, a little, far from it)."""
    from scipy.spatial import cKDTree

    known = weight > 0.6
    if known.sum() < 50 or known.all():
        return guess
    off = real[known] - guess[known]
    even = np.clip(np.median(off, axis=0), -40, 40)
    tree = cKDTree(verts[known])
    rest = ~known
    dist, idx = tree.query(verts[rest], k=min(32, int(known.sum())), workers=-1)
    size = np.ptp(verts, axis=0).max()
    w = 1 / (dist + 0.01 * size) ** 2
    local = (off[idx] * w[..., None]).sum(1) / w.sum(1, keepdims=True)
    fade = np.exp(-((dist[:, :1] / (0.10 * size)) ** 2))
    out = guess.copy()
    out[known] = real[known]
    out[rest] = np.clip(guess[rest] + even * (1 - fade) + local * fade, 0, 255)
    return out


def in_box(verts, normals, like):
    """Where each corner is in its model's box, and which way it faces: to lay two
    upright guesses at one object over each other. `like`: the corners of the one whose
    proportions are used."""
    size = np.maximum(np.ptp(verts, axis=0), 1e-9)
    span = np.ptp(like, axis=0)
    laid = (verts - verts.min(0)) / size * span / span.max()
    return np.hstack([laid, 0.12 * normals])


def in_picture(verts, normals, cam):
    """The same as the picture shows it: column and row, then front to back."""
    col, row, depth = project(verts - np.array(cam["middle"]), cam)
    size = max(np.ptp(col), np.ptp(row), 1e-9)
    depth = (depth - depth.min()) / max(np.ptp(depth), 1e-9)
    facing = normals @ np.stack(axes(cam["az"], cam["el"]), 1)
    # 0.6: about as deep as things are, against their width
    return np.column_stack([col / size, row / size, 0.6 * depth, 0.15 * facing])


def borrow(here, there, colours):
    """Colours for a shape without any (Hunyuan3D) from TripoSR's guess at the same
    object: each corner takes those of the nearest corners that face the same way."""
    from scipy.spatial import cKDTree

    dist, idx = cKDTree(there).query(here, k=12, workers=-1)
    w = 1 / (dist + 0.01)
    return (colours[idx] * w[..., None]).sum(1) / w.sum(1, keepdims=True)


def ambient(verts, faces, normals, rays=48, grid=320):
    """How open each corner is (0 deep in a corner, 1 free): the share of directions
    from which it can be seen."""
    middle = (verts.min(0) + verts.max(0)) / 2
    v = verts - middle
    size = np.linalg.norm(v, axis=1).max()
    got, total = np.zeros(len(v)), np.zeros(len(v))
    for i in range(rays):  # evenly over the sphere
        y = 1 - 2 * (i + 0.5) / rays
        az = np.degrees(i * np.pi * (3 - 5**0.5)) % 360
        cam = {"az": az, "el": float(np.degrees(np.arcsin(y))), "near": 0.0}
        cam.update(scale=grid * 0.48 / size, x=grid / 2, y=grid / 2)
        toward = axes(cam["az"], cam["el"])[2]
        cos = np.maximum(normals @ toward, 0)
        _, _, _, depth = draw(v, faces, cam, grid, grid)
        col, row, d = project(v, cam)
        near = depth[row.astype(int), col.astype(int)]
        got += cos * (d >= near - 0.03 * size)
        total += cos
    return np.clip(got / np.maximum(total, 1e-6), 0, 1)


def tangents(verts, normals, uvs, faces):
    """Per-corner tangent (x, y, z, sign) for a normal map, as glTF wants it."""
    p, t = verts[faces], uvs[faces]
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    d1, d2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    r = np.where(np.abs(det) > 1e-14, 1 / np.where(det == 0, 1, det), 0)[:, None]
    tan = unit((e1 * d2[:, 1:] - e2 * d1[:, 1:]) * r)
    bit = unit((e2 * d1[:, :1] - e1 * d2[:, :1]) * r)
    n = len(verts)
    ts = sum(add_at(faces[:, i], tan, n) for i in range(3))
    bs = sum(add_at(faces[:, i], bit, n) for i in range(3))
    ts = ts - normals * np.einsum("ij,ij->i", ts, normals)[:, None]
    lost = np.linalg.norm(ts, axis=1) < 1e-8
    ts[lost] = np.cross(normals[lost], [0.31, 0.55, 0.77])
    ts = unit(ts)
    sign = np.where(np.einsum("ij,ij->i", np.cross(normals, ts), bs) < 0, -1.0, 1.0)
    return np.column_stack([ts, sign])


def pad(image, mask, by=16):
    """Colours carried a little past the edge of each UV island, so no seam shows."""
    from scipy import ndimage

    dist, (iy, ix) = ndimage.distance_transform_edt(~mask, return_indices=True)
    out = image[iy, ix]
    far = dist > by
    if image.ndim == 3 and far.any():
        out[far] = image[mask].reshape(-1, image.shape[2])[::97].mean(0)
    return out


# ---------------------------------------------------------------- parts as files


def write_obj(path, verts, normals, uvs, faces, uv_faces):
    lines = ["# prod model3d: the shape, one of the parts (Y up)", "o model"]
    lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in verts.tolist()]
    lines += [f"vt {u:.6f} {v:.6f}" for u, v in uvs.tolist()]
    lines += [f"vn {x:.4f} {y:.4f} {z:.4f}" for x, y, z in normals.tolist()]
    lines += [
        f"f {a}/{d}/{a} {b}/{e}/{b} {c}/{f}/{c}"
        for (a, b, c), (d, e, f) in zip(
            (faces + 1).tolist(), (uv_faces + 1).tolist(), strict=True
        )
    ]
    pathlib.Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_obj(path):
    """(verts, normals, uvs, faces) with one corner per position/uv pair, from this
    module's .obj or one saved again by another program (more-sided faces are cut into
    triangles; missing normals are made)."""
    v, vt, vn, corners = [], [], [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            p = line.split()
            if not p:
                continue
            if p[0] == "v":
                v.append([float(x) for x in p[1:4]])
            elif p[0] == "vt":
                vt.append([float(x) for x in p[1:3]])
            elif p[0] == "vn":
                vn.append([float(x) for x in p[1:4]])
            elif p[0] == "f":
                face = []
                for c in p[1:]:
                    ids = [int(x) if x else 0 for x in c.split("/")] + [0, 0]
                    count = (len(v), len(vt), len(vn))
                    face.append(
                        [i - 1 if i > 0 else (n + i if i < 0 else -1)
                         for i, n in zip(ids[:3], count, strict=True)]
                    )  # fmt: skip
                corners += [
                    c
                    for k in range(1, len(face) - 1)
                    for c in (face[0], face[k], face[k + 1])
                ]
    if not corners:
        raise ValueError(f"{pathlib.Path(path).name}: no faces in it")
    corners = np.array(corners)
    if (corners[:, 1] < 0).any():
        raise ValueError(
            f"{pathlib.Path(path).name}: no UVs in it (save the .obj with UVs, or the"
            " pictures cannot be laid on it)"
        )
    v, vt = np.array(v), np.array(vt)
    if len(vn) and (corners[:, 2] >= 0).all():
        normal = np.array(vn)
    else:
        normal = vertex_normals(v, corners[:, 0].reshape(-1, 3))
        corners[:, 2] = corners[:, 0]
    uniq, inverse = np.unique(corners, axis=0, return_inverse=True)
    return (
        v[uniq[:, 0]],
        unit(normal[uniq[:, 2]]),
        vt[uniq[:, 1]],
        inverse.reshape(-1, 3),
    )


def grey(path, size=None):
    im = Image.open(path).convert("L")
    if size and im.size != size:
        im = im.resize(size, Image.Resampling.BILINEAR)
    return np.asarray(im)


def varnish(factor, **more):
    """glTF's clear coat, for a material's "extensions"."""
    coat = {"clearcoatFactor": factor, "clearcoatRoughnessFactor": 0.05, **more}
    return {"KHR_materials_clearcoat": coat}


def plain_material(settings):
    """The material of a model without maps (TEXTURE=0): the same factors all over."""
    pbr = {"metallicFactor": settings["metal"], "roughnessFactor": settings["rough"]}
    out = {"name": "model", "pbrMetallicRoughness": pbr, "doubleSided": True}
    if settings["coat"] > 0:
        out["extensions"] = varnish(settings["coat"])
    return out


def pack_glb(path, verts, normals, faces, material, images=(), uvs=None, colours=None):
    """A .glb written by hand: one mesh, one material, the pictures inside. `images` are
    (bytes, mime); `material` refers to them by number."""
    blobs, views, acc = [], [], []

    def put(data, target=None):
        at = sum(len(b) for b in blobs)
        blobs.append(data + b"\0" * (-len(data) % 4))
        view = {"buffer": 0, "byteOffset": at, "byteLength": len(data)}
        if target:
            view["target"] = target
        views.append(view)
        return len(views) - 1

    def accessor(array, kind, ctype, target=34962, **more):
        acc.append(
            {
                "bufferView": put(array.tobytes(), target),
                "componentType": ctype,
                "count": len(array) if kind != "SCALAR" else array.size,
                "type": kind,
                **more,
            }
        )
        return len(acc) - 1

    v = verts.astype("<f4")
    span = {"min": v.min(0).tolist(), "max": v.max(0).tolist()}
    attributes = {
        "POSITION": accessor(v, "VEC3", 5126, **span),
        "NORMAL": accessor(unit(normals).astype("<f4"), "VEC3", 5126),
    }
    if uvs is not None:
        tan = tangents(verts, normals, np.column_stack([uvs[:, 0], uvs[:, 1]]), faces)
        attributes["TANGENT"] = accessor(tan.astype("<f4"), "VEC4", 5126)
        flip = np.column_stack([uvs[:, 0], 1 - uvs[:, 1]])  # glTF counts from the top
        attributes["TEXCOORD_0"] = accessor(flip.astype("<f4"), "VEC2", 5126)
    if colours is not None:
        rgba = np.column_stack([colours, np.full(len(colours), 255)]).astype(np.uint8)
        attributes["COLOR_0"] = accessor(rgba, "VEC4", 5121, normalized=True)
    index = accessor(faces.astype("<u4").ravel(), "SCALAR", 5125, 34963)
    gltf = {
        "asset": {"version": "2.0", "generator": GENERATOR},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "model"}],
        "meshes": [
            {
                "name": "model",
                "primitives": [
                    {"attributes": attributes, "indices": index, "material": 0}
                ],
            }
        ],
        "materials": [material],
    }
    if images:
        gltf["images"] = [{"bufferView": put(b), "mimeType": m} for b, m in images]
        gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987}]
        gltf["textures"] = [{"source": i, "sampler": 0} for i in range(len(images))]
    if "extensions" in material:
        gltf["extensionsUsed"] = sorted(material["extensions"])
    gltf["accessors"], gltf["bufferViews"] = acc, views
    data = b"".join(blobs)
    gltf["buffers"] = [{"byteLength": len(data)}]
    head = json.dumps(gltf, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(data)))
        f.write(struct.pack("<I4s", len(head), b"JSON") + head)
        f.write(struct.pack("<I4s", len(data), b"BIN\0") + data)


def parts_files(folder):
    """(what parts.json says, {what: file}) of a parts folder, checked: it may come from
    somebody else, so every file must be a real one inside the folder itself, never a link
    or a path to another place. A map that was taken away is left out."""
    folder = pathlib.Path(folder)
    if folder.is_symlink():
        raise ValueError("the folder is a link, not a folder")
    root = folder.resolve()

    def own(name):
        if not isinstance(name, str) or name in ("", ".", "..") or "/" in name:
            raise ValueError(f"parts.json: not the name of a file here: {name!r}")
        f = folder / name
        if f.is_symlink() or f.resolve().parent != root:
            raise ValueError(f"{name} is a link to another place")
        if f.exists() and not f.is_file():
            raise ValueError(f"{name} is not a file")
        return f

    note = json.loads(own("parts.json").read_text(encoding="utf-8"))
    named = note.get("files") if isinstance(note, dict) else None
    if not isinstance(named, dict) or "shape" not in named:
        raise ValueError("parts.json does not say which file is the shape")
    files = {k: own(named[k]) for k in ("shape", "picture", *MAPS) if k in named}
    if not files["shape"].is_file():
        raise ValueError(f"{files['shape'].name} is missing")
    return note, {k: f for k, f in files.items() if f.is_file()}


def build(parts, glb):
    """The .glb from a parts folder: whatever is in the files now, nothing else. Returns
    what went in."""
    _, files = parts_files(parts)
    verts, normals, uvs, faces = read_obj(files["shape"])
    have = {m: files[m] for m in MAPS if m in files}
    images = []

    def png(array, mode, **kw):
        buf = io.BytesIO()
        Image.fromarray(array, mode).save(buf, "PNG", compress_level=6, **kw)
        images.append((buf.getvalue(), "image/png"))
        return {"index": len(images) - 1}

    pbr = {"metallicFactor": 0.0, "roughnessFactor": 0.8}
    material = {"name": "model", "pbrMetallicRoughness": pbr, "doubleSided": True}
    if "color" in have:
        buf = io.BytesIO()
        Image.open(have["color"]).convert("RGB").save(
            buf, "JPEG", quality=95, subsampling=0
        )
        images.append((buf.getvalue(), "image/jpeg"))
        pbr["baseColorTexture"] = {"index": 0}
    if "normal" in have:
        material["normalTexture"] = png(
            np.asarray(Image.open(have["normal"]).convert("RGB")), "RGB"
        )
    three = [m for m in ("ao", "roughness", "metallic") if m in have]
    if three:  # glTF keeps the three in one picture: red shade, green rough, blue metal
        size = max(grey(have[m]).shape[::-1] for m in three)
        layers = [
            grey(have[m], size) if m in have else np.full(size[::-1], d, np.uint8)
            for m, d in (("ao", 255), ("roughness", 204), ("metallic", 0))
        ]
        tex = png(np.dstack(layers), "RGB")
        pbr.update(
            metallicFactor=1.0, roughnessFactor=1.0, metallicRoughnessTexture=tex
        )
        if "ao" in have:
            material["occlusionTexture"] = dict(tex)
    if "coat" in have:
        tex = png(grey(have["coat"]), "L")
        material["extensions"] = varnish(1.0, clearcoatTexture=tex)
    pack_glb(glb, verts, normals, faces, material, images, uvs)
    return {
        "faces": len(faces),
        "vertices": len(np.unique(verts, axis=0)),
        "maps": list(have),
    }


# ---------------------------------------------------------------- how close it came


def picture_match(view, verts, faces, uvs, uv_faces, texture):
    """The model drawn from the picture's camera, flat (its colours only), against the
    picture: mean colour difference (0-255), how well the fine detail agrees (0-1), and
    the drawing. None for a number that cannot be had: they do not overlap, or one of
    them has no detail at all (a plain ball)."""
    from scipy import ndimage

    hit = view.face >= 0
    h = texture.shape[0]
    uv = mix(uvs, uv_faces, view.face[hit], view.b[hit], view.c[hit])
    got = np.zeros((view.h, view.w, 3), np.float32)
    at = [(1 - uv[:, 1]) * h - 0.5, uv[:, 0] * texture.shape[1] - 0.5]
    for i in range(3):
        got[hit, i] = ndimage.map_coordinates(
            texture[..., i].astype(np.float32), at, order=1, mode="nearest"
        )
    both = hit & view.alpha
    diff = float(np.abs(got[both] - view.plain[both]).mean()) if both.any() else None
    inner = ndimage.binary_erosion(both, iterations=max(2, round(0.01 * view.span)))
    fine = []
    for im in (got, view.plain):
        lum = luminance(np.where(both[..., None], im, 0.0))
        fine.append((lum - ndimage.gaussian_filter(lum, 0.006 * view.span))[inner])
    detail = None
    if len(fine[0]) > 10 and min(x.std() for x in fine) > 1e-3:  # of 255
        detail = float(np.corrcoef(*fine)[0, 1])
    return diff, detail, got


# ---------------------------------------------------------------- one model


def lighter(verts, faces, budgets, tmp, blender, script):
    """The mesh again with at most so many faces, for each budget: Blender's edge
    collapse (small and flat faces go first, the form stays)."""
    a, out = tmp / "heavy.npz", [tmp / f"light{i}.npz" for i in range(len(budgets))]
    np.savez(a, verts=verts, faces=faces)
    r = subprocess.run(
        [blender, "-b", "--factory-startup", "-P", script, "--", "lighter", str(a)]
        + [str(x) for pair in zip(out, budgets, strict=True) for x in pair],
        check=False, capture_output=True, text=True,
    )  # fmt: skip
    if r.returncode or not all(b.exists() for b in out):
        print(r.stdout[-1500:], r.stderr[-1500:], sep="\n")
        sys.exit("Blender could not bring the mesh to its face budget")
    made = []
    for b in out:
        d = np.load(b)
        made.append((d["verts"].astype(np.float64), d["faces"].astype(np.int64)))
        b.unlink()
    return made


def islands(verts, faces):
    """Pieces of the surface that lie flat without folding: (piece of each face, axis of
    each face 0-5). Faces go to the box side they face most, neighbours pulling each
    other along so that the borders are short; crumbs join the piece around them."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    cross = face_cross(verts, faces)
    normal = unit(cross)
    a, b = face_pairs(faces)
    m = len(faces)
    link = coo_matrix(
        (np.ones(2 * len(a), np.float32), (np.r_[a, b], np.r_[b, a])), (m, m)
    ).tocsr()
    fit = np.hstack([normal, -normal])  # +x +y +z -x -y -z
    side = fit.argmax(1)
    for _ in range(12):
        near = link @ np.eye(6, dtype=np.float32)[side]
        side = np.where(fit < 0.25, -9, fit + 0.35 * near).argmax(1)

    def pieces():
        same = side[a] == side[b]
        joined = coo_matrix((np.ones(same.sum()), (a[same], b[same])), (m, m))
        return connected_components(joined, directed=False)[1]

    for _ in range(4):
        piece = pieces()
        small = np.bincount(piece)[piece] < max(12, m // 1500)
        if not small.any():
            break
        near = link @ (np.eye(6, dtype=np.float32)[side] * ~small[:, None])
        can = small & (np.where(fit < 0.1, 0, near).max(1) > 0)
        if not can.any():
            break
        side[can] = np.where(fit < 0.1, 0, near)[can].argmax(1)
    return pieces(), side


def flat(verts, faces, side):
    """Each face's corners (m, 3, 2) laid on its box side, not mirrored."""
    k = side % 3
    sign = np.where(side < 3, 1.0, -1.0)[:, None]
    tri = verts[faces]
    row = np.arange(len(faces))
    u = tri[row, :, (k + 1) % 3] * sign
    return np.stack([u, tri[row, :, (k + 2) % 3]], -1)


def unfold(verts, faces):
    """islands(), and a piece that would lie over itself (a spiral, a curled leaf) cut in
    two until none does."""
    piece, side = islands(verts, faces)
    uv = flat(verts, faces, side)
    size = np.ptp(verts, axis=0).max()
    middle = verts[faces].mean(1)
    todo = list(range(piece.max() + 1))
    order = np.argsort(piece, kind="stable")
    ends = np.r_[0, np.cumsum(np.bincount(piece))]
    members = [order[i:j] for i, j in itertools.pairwise(ends)]
    while todo:
        i = todo.pop()
        who = members[i]
        if len(who) < 8:
            continue
        t = uv[who] - uv[who].min((0, 1))
        px = max(1e-9, max(t.max(), 0.02 * size) / 400)
        t = t / px + 1
        e, f = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        area = np.abs(e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]).sum() / 2
        w, h = (np.ceil(t.max((0, 1))) + 2).astype(int)
        covered = (raster(t, w, h)[0] >= 0).sum()
        rim = 4 * (w + h)
        if area - covered <= 0.03 * area + 0.25 * rim:
            continue
        spread = np.ptp(middle[who], axis=0)
        k = spread.argmax()
        # by depth when it is deep: that is where sheets lie over each other
        deep = side[who[0]] % 3
        k = deep if spread[deep] > 0.35 * spread[k] else k
        high = middle[who, k] > np.median(middle[who, k])
        if high.all() or not high.any():
            continue
        members[i] = who[~high]
        members.append(who[high])
        todo += [i, len(members) - 1]
    for i, who in enumerate(members):
        piece[who] = i
    return piece, uv


def mend(uvs, faces, own, before, size):
    """xatlas leaves a corner of some very small faces at the atlas's origin: such a face
    becomes a needle across the whole texture, a thin line of a wrong colour. It is drawn
    together at a corner that was placed. `before`: the UVs that went in."""

    def longest(at):
        t = at[faces]
        return np.linalg.norm(t - np.roll(t, 1, 1), axis=2).max(1)

    was, now = longest(before), longest(uvs)
    scale = np.median(now / np.maximum(was, 1e-12))
    lost = now > 3 * scale * was + 2 / size
    if not lost.any():
        return uvs, faces, own
    placed = np.zeros(len(uvs), bool)
    placed[faces[~lost]] = True
    bad = faces[lost]
    keep = bad[np.arange(len(bad)), placed[bad].argmax(1)]
    faces = faces.copy()
    faces[lost] = len(uvs) + np.arange(bad.size).reshape(-1, 3)
    uvs = np.vstack([uvs, np.repeat(uvs[keep], 3, axis=0)])
    return uvs, faces, np.r_[own, own[bad.ravel()]]


def unwrap(verts, faces, size):
    """UVs: pieces from unfold(), packed by xatlas (its own way of finding pieces took
    minutes on these meshes)."""
    import xatlas

    piece, uv = unfold(verts, faces)
    key = piece[:, None].astype(np.int64) * len(verts) + faces
    uniq, first, inverse = np.unique(
        key.ravel(), return_index=True, return_inverse=True
    )
    corners = uv.reshape(-1, 2)[first]
    corners = (corners - corners.min(0)) / np.ptp(verts, axis=0).max()
    atlas = xatlas.Atlas()
    # each piece named as a material of its own: pieces that begin at the same place (the
    # six sides of a box) would otherwise be packed as one, on top of each other
    atlas.add_uv_mesh(
        corners.astype(np.float32),
        inverse.reshape(-1, 3).astype(np.uint32),
        piece.astype(np.uint32)[:, None],
    )
    options = xatlas.PackOptions()
    options.resolution = size
    options.padding = max(2, size // 512)
    options.bilinear = True
    atlas.generate(pack_options=options)
    vmap, index, uvs = atlas[0]
    vmap = vmap.astype(np.int64)
    own = (uniq % len(verts))[vmap]
    uvs, index, own = mend(
        uvs.astype(np.float64), index.astype(np.int64), own, corners[vmap], size
    )
    return own, index, uvs


def starts_for(engine, view, tilt=0.0):
    """Where to begin looking for a picture's camera."""
    if view:
        az, el = VIEWS[view]
        if el:
            return [(az, 80.0, 0.35), (az, 88.0, 0.35)]
        return [(az, e, n) for e in (0.0, 15.0, 30.0) for n in (0.1, 0.4)]
    if engine == "triposr":  # its own camera looks from the picture's side
        return [(180.0 + a, tilt + e, n) for a in (-12.0, 0.0, 12.0)
                for e in (-8.0, 0.0, 8.0) for n in (0.2, 0.55)]  # fmt: skip
    return [
        (float(a), e, 0.3) for a in range(0, 360, 15) for e in (0.0, 15.0, 30.0, 45.0)
    ]


def surface(item, req, tmp):
    """One model, from the engine's raw mesh to its parts folder and .glb."""
    from scipy.spatial import cKDTree

    s = req["settings"]
    engine = req["engine"]
    raw = np.load(item["raw"])
    verts, faces = raw["verts"].astype(np.float64), raw["faces"].astype(np.int64)
    guess = raw["colours"].astype(np.float64) if "colours" in raw.files else None
    used, faces = largest_parts(verts, faces)
    verts = verts[used]
    guess = guess[used] if guess is not None else None
    small_guess = None
    tilt = 0.0
    if engine == "triposr":  # Hunyuan3D stands its shapes up by itself
        tilt = lean(verts, faces) if s["tilt"] == "auto" else float(s["tilt"])
        verts = verts @ tip(tilt).T
    dense = smooth(verts, faces, s["smooth"])
    dense_faces = faces
    dense_normals = vertex_normals(dense, dense_faces)
    # (and a very light one: enough to find the cameras with)
    (v, f), (small, small_faces) = lighter(
        dense, dense_faces, (s["faces"], 9000), tmp, req["blender"], req["script"]
    )
    tree = cKDTree(dense)
    dist, idx = tree.query(v, k=3, workers=-1)
    near = 1 / (dist + 1e-6)
    near /= near.sum(1, keepdims=True)
    if guess is not None:
        small_guess = guess[tree.query(small, workers=-1)[1]]
        guess = (guess[idx] * near[..., None]).sum(1)
    normals = unit((dense_normals[idx] * near[..., None]).sum(1))
    own = vertex_normals(v, f)
    odd = (
        np.einsum("ij,ij->i", normals, own) < 0.3
    )  # nearest corner is on another sheet
    normals[odd] = own[odd]

    pictures = [("front", item["cutout"])] + list(item.get("views", {}).items())
    views = []
    for name, path in pictures:
        rgba = np.asarray(Image.open(path).convert("RGBA"))
        big = max(rgba.shape[:2])
        if big > 3000:
            im = Image.fromarray(rgba)
            im.thumbnail((3000, 3000), Image.Resampling.LANCZOS)
            rgba = np.asarray(im)
        side = "" if name == "front" else name
        colours, sure = small_guess, None
        if side:  # what the front picture shows of this side helps to lay it right
            n = vertex_normals(small, small_faces)
            col, row, sure = views[0].look(small, n)
            shown = views[0].sample(views[0].rgb, col, row)
            # (and the model's guess, believed less: a handle, a lid)
            colours = shown * sure[:, None] + small_guess * (1 - sure[:, None])
            sure = 0.4 + 0.6 * sure
        cam = fit_camera(
            small, small_faces, rgba, starts_for(engine, side, tilt), colours, sure,
            spread=12.0, tall=(60, 90) if side == "top" else (-15, 60),
            hold=0.004 if side else 0.0,
        )  # fmt: skip
        if not side and engine != "triposr":  # turn the model: the picture's side to -Z
            a = np.radians(180.0 - cam["az"])
            turn = np.array(
                [[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]
            )
            v, dense, small, normals, dense_normals = (
                x @ turn.T for x in (v, dense, small, normals, dense_normals)
            )
            second = np.load(item["guess"])  # TripoSR's: for its colours
            gv, gf = (
                second["verts"].astype(np.float64),
                second["faces"].astype(np.int64),
            )
            used, gf = largest_parts(gv, gf)
            gv, gc = gv[used], second["colours"].astype(np.float64)[used]
            # the outline alone cannot tell the height it was seen from; colours can
            tipped = lean(gv, gf)
            stand = tip(tipped).T
            gn = vertex_normals(gv, gf)
            small_normals = vertex_normals(small, small_faces)
            there = in_box(gv @ stand, gn @ stand, small)
            small_guess = borrow(in_box(small, small_normals, small), there, gc)
            starts = [
                (180.0, cam["el"] + e, max(cam["near"], 0.2)) for e in (-8, 0, 8, 16)
            ]
            cam = fit_camera(small, small_faces, rgba, starts, small_guess, spread=8.0)
            if tipped <= 25:
                # laid over each other as the one picture shows both, which puts thin
                # parts right. TripoSR takes it as seen from level, 1.9 away; the size is
                # fitted. Seen from steeply above, front to back is mostly up and down,
                # where the two differ most: there box on box stays better
                level = [(180.0, 0.0, 1 / 1.9)]
                some = gf[:: len(gf) // 20000 + 1]
                its = fit_camera(gv, some, rgba, level, gc, spread=4.0)
                there = in_picture(gv, gn, its)
                small_guess = borrow(in_picture(small, small_normals, cam), there, gc)
                guess = borrow(in_picture(v, normals, cam), there, gc)
            else:
                guess = borrow(in_box(v, normals, small), there, gc)
        views.append(View(name, rgba, v, f, normals, cam))
        print(
            f"  {name}: camera at {cam['az']:.0f} degrees, {cam['el']:.0f} up; outline"
            f" overlap {views[-1].match:.0%}",
            flush=True,
        )
    good = [w for w in views if w.name == "front" or w.match >= 0.6]
    for w in views:
        if w not in good:
            print(
                f"  {w.name}: its outline does not fit this shape, left out", flush=True
            )
    front = good[0]

    if (
        s["displace"] > 0
    ):  # real relief: corners the picture shows move along their normal
        col, row, weight = front.look(v, normals)
        lift = front.sample(front.relief(), col, row) / front.cam["scale"]
        v = v + normals * (lift * weight * s["displace"])[:, None]
        normals = vertex_normals(v, f)

    guess_raw = guess
    for w in good:
        w.take_light_out(s["delight"])
    if s["delight"] > 0:
        light = shading(fit_light(guess, normals), normals)
        guess = np.clip(guess * (light ** -s["delight"])[:, None], 0, 255)

    def seen(points, n, plain=False):
        """Colours of the pictures at these points, and how much they are to be believed."""
        total = np.zeros(len(points), np.float32)
        out = np.zeros((len(points), 3), np.float32)
        weights = []
        for w in good:
            col, row, weight = w.look(points, n)
            # the front picture first; the others take what it leaves
            weight = (weight * (1 - total)).astype(np.float32)
            some = weight > 0
            image = w.plain if plain else w.rgb
            out[some] += w.sample(image, col[some], row[some]) * weight[some, None]
            total += weight
            weights.append(weight)
        return out / np.maximum(total, 1e-6)[:, None], total, weights

    for w in good[1:]:  # a picture taken in other light: brought to the front's level
        col, row, weight = w.look(v, normals)
        c0, r0, w0 = front.look(v, normals)
        both = (weight > 0.3) & (w0 > 0.3)
        if both.sum() > 100:
            for attr in ("plain", "rgb"):
                mine = w.sample(getattr(w, attr), col[both], row[both])
                theirs = front.sample(getattr(front, attr), c0[both], r0[both])
                gain = np.clip(
                    np.median(theirs, 0) / np.maximum(np.median(mine, 0), 1), 0.75, 1.33
                )
                setattr(
                    w, attr, np.clip(getattr(w, attr) * gain, 0, 255).astype(np.float32)
                )

    real, known, _ = seen(v, normals)
    fill = fill_colours(v, guess, real, known)
    result = {
        "tilt": tilt,
        "cameras": {w.name: {**w.cam, "match": round(w.match, 3)} for w in views},
    }
    regions = item.get("materials") or []

    if not s["texture"]:  # colours on the corners: quick, no maps
        colours = real * known[:, None] + fill * (1 - known[:, None])
        colours = np.clip(colours, 0, 255)
        pack_glb(item["glb"], v, normals, f, plain_material(s), colours=colours)
        share = face_share(v, f, known)
        return {**result, "real": share, "faces": len(f), "vertices": len(v)}

    size = s["texture"]
    vmap, uv_faces, uvs = unwrap(v, f, size)
    mesh_faces = vmap[uv_faces]  # each face by the mesh's own corners (seams joined)
    xy = np.column_stack([uvs[:, 0], 1 - uvs[:, 1]]) * size
    face, b, c = cover_edges(xy[uv_faces], *raster(xy[uv_faces], size, size))
    mask = face >= 0
    at = np.nonzero(mask.ravel())[0]
    split_normals = normals[vmap]
    tan = tangents(v[vmap], split_normals, uvs, uv_faces)
    # a much lighter mesh keeps the look of the fine one through its normal map
    carry = cKDTree(dense) if len(dense_faces) > 1.3 * len(f) else None
    heights = front.relief() if s["relief"] > 0 else None
    if heights is not None:
        slope_y, slope_x = np.gradient(heights)
    right, up, _ = axes(front.cam["az"], front.cam["el"])

    color = np.zeros((size * size, 3), np.uint8)
    flat = np.zeros((size * size, 3), np.uint8) if s["delight"] > 0 else None
    normal_map = np.zeros((size * size, 3), np.uint8)
    normal_map[:] = (128, 128, 255)
    believed = 0.0
    by_view = np.zeros(len(good))
    for part in np.array_split(at, max(1, len(at) // 2_000_000)):
        ff, bb, cc = face.ravel()[part], b.ravel()[part], c.ravel()[part]
        pos = mix(v, mesh_faces, ff, bb, cc)
        nrm = unit(mix(normals, mesh_faces, ff, bb, cc))
        got, w, each = seen(pos, nrm)
        believed += float(w.sum())
        by_view += [float(x.sum()) for x in each]
        rest = mix(fill, mesh_faces, ff, bb, cc)
        color[part] = np.clip(got * w[:, None] + rest * (1 - w[:, None]) + 0.5, 0, 255)
        if flat is not None:
            got, w, _ = seen(pos, nrm, plain=True)
            back = mix(guess_raw, mesh_faces, ff, bb, cc)
            flat[part] = np.clip(
                got * w[:, None] + back * (1 - w[:, None]) + 0.5, 0, 255
            )
        fine = nrm
        if carry is not None:
            dist, idx = carry.query(pos, k=3, workers=-1)
            near = 1 / (dist + 1e-6)
            heavy = unit((dense_normals[idx] * near[..., None]).sum(1))
            fits = np.einsum("ij,ij->i", heavy, nrm) > 0.5
            fine = np.where(fits[:, None], heavy, nrm)
        if heights is not None:
            col, row, w = front.look(pos, nrm)
            gx = front.sample(slope_x, col, row) * w * s["relief"]
            gy = front.sample(slope_y, col, row) * w * s["relief"]
            fine = unit(fine - gx[:, None] * right + gy[:, None] * up)
        if fine is not nrm:
            t4 = mix(tan, uv_faces, ff, bb, cc)
            t = unit(t4[:, :3] - nrm * np.einsum("ij,ij->i", t4[:, :3], nrm)[:, None])
            bt = np.cross(nrm, t) * np.sign(t4[:, 3:])
            local = np.stack([np.einsum("ij,ij->i", fine, x) for x in (t, bt, nrm)], 1)
            local[:, 2] = np.maximum(local[:, 2], 0.05)
            normal_map[part] = np.clip(np.round(unit(local) * 127.5 + 127.5), 0, 255)

    shade = ambient(v, f, normals)
    ao = np.full(size * size, 255, np.uint8)
    ao[at] = np.clip(
        mix(shade[:, None], mesh_faces, face.ravel()[at], b.ravel()[at], c.ravel()[at])[:, 0] * 255,
        0, 255,
    )  # fmt: skip
    # regions are looked up in the picture's own colours: those are what one picks
    seen_as = (flat if flat is not None else color)[at].astype(np.float32)
    layers = {}
    whole = region_maps(seen_as, regions, s["rough"], s["metal"], s["coat"])
    for key, values in zip(("roughness", "metallic", "coat"), whole, strict=True):
        m = np.zeros(size * size, np.uint8)
        m[at] = np.round(values * 255)
        layers[key] = m.reshape(size, size)
    square = (size, size)
    color = pad(color.reshape(*square, 3), mask)
    flat = pad(flat.reshape(*square, 3), mask) if flat is not None else color

    parts = pathlib.Path(item["parts"])
    parts.mkdir(parents=True, exist_ok=True)
    files = {"shape": "shape.obj", "picture": "picture.png"}
    Image.open(item["cutout"]).convert("RGBA").save(parts / "picture.png")
    write_obj(parts / "shape.obj", v, normals, uvs, mesh_faces, uv_faces)
    out = {
        "color": color,
        "normal": pad(normal_map.reshape(*square, 3), mask),
        "roughness": pad(layers["roughness"], mask),
        "metallic": pad(layers["metallic"], mask),
        "ao": pad(ao.reshape(square), mask),
    }
    if s["coat"] > 0 or any("coat" in r for r in regions):
        out["coat"] = pad(layers["coat"], mask)
    for key, image in out.items():
        files[key] = f"{key}.png"
        Image.fromarray(image).save(parts / files[key], compress_level=4)
    diff, detail, _ = picture_match(
        front, v, f, uvs, face_order(f, mesh_faces, uv_faces), flat
    )
    result.update(
        real=round(believed / max(len(at), 1), 4),
        by_view={w.name: round(x / max(len(at), 1), 4) for w, x in zip(good, by_view, strict=True)},
        colour_difference=None if diff is None else round(diff, 1),
        detail=None if detail is None else round(detail, 3),
        faces=len(f),
        vertices=len(v),
        regions=[round(float((np.abs(whole[0] - r["rough"]) < 0.02).mean()), 4) if "rough" in r
                 else round(float((np.abs(whole[1] - r.get("metal", s["metal"])) < 0.02).mean()), 4)
                 for r in regions],
    )  # fmt: skip
    note = {
        "made_by": "prod model3d",
        "name": item["name"],
        "engine": engine,
        "files": files,
        "about": {
            "shape": "the shape with its UVs, no colours (Y up, the picture's side at -Z)",
            "picture": "the front picture, cut out (only for the preview)",
            "color": "base colour, sRGB",
            "normal": "fine relief, tangent space, +Y up (OpenGL)",
            "roughness": "0 mirror, 255 matt",
            "metallic": "0 not metal, 255 metal",
            "ao": "shade in corners, 255 open",
            "coat": "clear varnish, 255 full",
        },
        "again": "change a file, push this folder into the project and run prod model3d"
        " again: the .glb, .usdz, .stl and preview are made from these files, no AI",
        "settings": s,
        "materials": regions,
        "result": result,
    }
    note["about"] = {k: t for k, t in note["about"].items() if k in files}
    (parts / "parts.json").write_text(
        json.dumps(note, indent=1, allow_nan=False) + "\n", encoding="utf-8"
    )
    return result


def face_order(faces, mesh_faces, uv_faces):
    """uv_faces in the order and corner order of `faces` (xatlas keeps both)."""
    if not np.array_equal(faces, mesh_faces):
        raise ValueError("xatlas changed the order of the faces")
    return uv_faces


def face_share(verts, faces, known):
    area = np.linalg.norm(face_cross(verts, faces), axis=1)
    return round(float((known[faces].mean(1) * area).sum() / area.sum()), 4)


def main():
    req = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    done = {}
    for item in req["items"]:
        t0 = time.time()
        print(f"{item['name']}: surface", flush=True)
        done[item["name"]] = surface(item, req, pathlib.Path(req["tmp"]))
        done[item["name"]]["took"] = round(time.time() - t0, 1)
        if req["settings"]["texture"]:
            done[item["name"]].update(build(item["parts"], item["glb"]))
    pathlib.Path(req["result"]).write_text(
        json.dumps(done, indent=1, allow_nan=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
