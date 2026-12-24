"""Hair that moves, for prod_scene.py: strands on a surface, in plain numpy (metres, z up).

Every strand is a chain of points. On each step the points fall, are blown, are drawn back to
the way the strand grows, pushed out of the body, and put back at their distance from the one
before. Nothing here knows Blender: prod_sim_blend.py gives the roots on every frame and a way
to push points out of the body.
"""

import numpy as np

STEPS = 4  # a frame
GRAVITY = 9.81


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def scatter(points, faces, normals, count, seed, wanted):
    """`count` places on the triangles that are wanted, even over their area:
    (triangle, its three weights)."""
    a, b, c = (points[faces[:, i]] for i in range(3))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
    area = np.where(wanted((a + b + c) / 3, normals), area, 0)
    if area.sum() <= 0:
        return None
    rng = np.random.default_rng(seed)
    tri = rng.choice(len(faces), count, p=area / area.sum())
    u, v = np.sqrt(rng.random(count)), rng.random(count)
    return tri, np.stack([1 - u, u * (1 - v), u * v], 1)


def grow(normals, lift, curl, segments, length, seed):
    """The strands' shape at rest, from the root: [strand, point, xyz]. lift 1 stands straight
    up from the skin, 0 lies down along it."""
    rng = np.random.default_rng(seed)
    n = len(normals)
    down = np.array([0.0, 0.0, -1.0]) - normals * -normals[:, 2:]
    down = unit(down + rng.normal(0, 0.12, (n, 3)))
    first = unit(normals * (0.35 + lift) + down * (1 - lift))
    last = unit(normals * max(lift, 0.05) + down * (1.2 - lift))
    t = np.linspace(0, 1, segments)[None, :, None]
    way = unit(first[:, None] * (1 - t) + last[:, None] * t)
    if curl:
        side = unit(np.cross(normals, down + 1e-6))
        turn = rng.random((n, 1, 1)) * 2 * np.pi + t * 4 * np.pi
        way = unit(
            way
            + curl * (np.cos(turn) * side[:, None] + np.sin(turn) * normals[:, None])
        )
    long = length * rng.uniform(0.82, 1.0, (n, 1, 1)) / segments
    steps = way * long
    return np.concatenate([np.zeros((n, 1, 3)), np.cumsum(steps, 1)], 1)


def frames_at(points, faces, tri, weights):
    """Where the roots are and how the skin there is turned: (positions, [strand, 3, 3])."""
    a, b, c = (points[faces[tri, i]] for i in range(3))
    at = a * weights[:, :1] + b * weights[:, 1:2] + c * weights[:, 2:]
    x = unit(b - a)
    z = unit(np.cross(b - a, c - a))
    return at, np.stack([x, np.cross(z, x), z], 1)


def gusts(points, t, wind):
    """The wind at each point: it comes and goes, and runs through the hair as a wave."""
    speed = np.linalg.norm(wind)
    if not speed:
        return np.zeros_like(points)
    along = points @ (wind / speed)
    blow = (
        0.65
        + 0.35 * np.sin(2.1 * t - 3 * along)
        + 0.2 * np.sin(5.3 * t - 9 * along + 1)
    )
    return wind * blow[..., None]


def simulate(rest, roots, turns, fps, stiff, wind, push, settle=0):
    """The strands on every frame: [frame, strand, point, xyz]. rest is grow()'s shape as it is
    with the skin of the first frame; roots and turns come from frames_at() for each frame;
    push(points, frame) gives the points outside the body. settle: frames to hang before the first."""
    wind = np.asarray(wind, float)
    long = np.linalg.norm(np.diff(rest, axis=1), axis=-1, keepdims=True)
    local = np.einsum("nij,nkj->nki", turns[0], rest)  # turned with the skin
    p = roots[0][:, None] + rest
    old = p.copy()
    dt = 1 / (fps * STEPS)
    # how much of the way back to its shape a point goes in a step: less towards the tip
    hold = 1 - (1 - np.clip(stiff, 0, 1) * 0.5) ** (0.35 * 24 / fps)
    hold = hold * np.linspace(1, 0.35, rest.shape[1])[None, :, None]
    out = []
    for f in range(-settle, len(roots)):
        now, before = max(f, 0), max(f - 1, 0)
        for s in range(1, STEPS + 1):
            k = s / STEPS
            root = roots[before] * (1 - k) + roots[now] * k
            shape = np.einsum("nji,nkj->nki", turns[now], local) + root[:, None]
            t = (f + k) / fps
            force = (
                gusts(p, t, wind) * 4.0
            )  # light: it soon goes at the wind's own speed
            force[..., 2] -= GRAVITY
            new = p + (p - old) * 0.94 + force * dt * dt
            old, p = p, new + (shape - new) * hold
            p[:, 0], p[:, 1] = root, shape[:, 1]
            if s == STEPS:
                p[:, 2:] = push(p[:, 2:].reshape(-1, 3), now).reshape(p[:, 2:].shape)
            for i in range(2, p.shape[1]):
                p[:, i] = p[:, i - 1] + unit(p[:, i] - p[:, i - 1]) * long[:, i - 1]
        if f >= 0:
            out.append(p.copy())
    return np.stack(out)
