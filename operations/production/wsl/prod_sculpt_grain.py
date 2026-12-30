"""The grain of a surface for prod_sculpt.py: how far out each point goes, -1 to 1. Plain numbers, no Blender."""

import numpy as np


def _hash(i, seed):
    """Three numbers from 0 to 1 for each whole place [n, 3]."""
    i = i.astype(np.int64)
    n = (
        i[:, 0] * 374761393
        + i[:, 1] * 668265263
        + i[:, 2] * 2147483647
        + seed * 1274126177
    ) & 0xFFFFFFFF
    out = []
    for k in (0x5BD1E995, 0x27D4EB2D, 0x165667B1):
        m = (n ^ (n >> 15)) * k & 0xFFFFFFFF
        m = (m ^ (m >> 13)) * 0x85EBCA6B & 0xFFFFFFFF
        out.append((m ^ (m >> 16)) / 0xFFFFFFFF)
    return np.column_stack(out)


def noise(p, seed=0):
    """Soft noise, about -1 to 1."""
    base = np.floor(p)
    f = p - base
    w = f * f * f * (f * (f * 6 - 15) + 10)
    out = np.zeros(len(p))
    for c in np.ndindex(2, 2, 2):
        c = np.array(c)
        g = _hash(base + c, seed) * 2 - 1
        part = np.prod(np.where(c, w, 1 - w), axis=1)
        out += part * np.einsum("ij,ij->i", g, f - c)
    return np.clip(out * 1.6, -1, 1)


def many(p, layers=4, seed=0):
    out, k, total = np.zeros(len(p)), 1.0, 0.0
    for i in range(layers):
        out += k * noise(p * 2**i, seed + i)
        total += k
        k *= 0.5
    return out / total


def cells(p, seed=0):
    """(how far to the nearest seed, to the next one) of seeds strewn in space."""
    base = np.floor(p)
    near, next_ = np.full(len(p), 9.0), np.full(len(p), 9.0)
    for c in np.ndindex(3, 3, 3):
        at = base + np.array(c) - 1
        d = np.linalg.norm(at + _hash(at, seed) - p, axis=1)
        next_ = np.where(d < near, near, np.minimum(next_, d))
        near = np.minimum(near, d)
    return near, next_


def grain(kind, p, normal):
    """p: the points, the model 1 across; what comes out is -1 to 1, 0 where nothing is."""
    if kind == "skin":  # pores, and folds finer than one sees
        a, b = cells(p * 95, 1)
        return 0.35 * many(p * 30, 3, 5) + 0.65 * (np.clip((b - a) / 0.35, 0, 1) - 0.75)
    if kind == "scales":
        q = p * np.array([26, 26, 20])
        a, b = cells(q, 2)
        return np.clip((b - a) / 0.45, 0, 1) ** 0.6 * (1 - 0.5 * a) * 1.6 - 0.8
    if kind == "bark":
        q = p * np.array([14, 14, 3.2])
        q = q + 0.6 * np.column_stack([noise(p * 6, s) for s in (3, 4, 5)])
        return 1.2 * (1 - 2.4 * np.abs(many(q, 3, 6))) * 0.8 + 0.2 * many(p * 60, 2, 9)
    if kind == "stone":
        a, _b = cells(p * 9, 7)
        return 0.45 * (0.5 - a) * 2 + 0.55 * many(p * 14, 5, 8)
    if kind == "cloth":  # threads over and under each other, on the side it looks to
        side = np.abs(normal).argmax(1)
        u = np.where(side == 0, p[:, 1], p[:, 0]) * 85 * np.pi
        v = np.where(side == 2, p[:, 1], p[:, 2]) * 85 * np.pi
        over = np.sign(np.sin(u) * np.sin(v))
        return (
            np.where(over > 0, np.abs(np.sin(u)), np.abs(np.sin(v))) ** 0.7 * 1.6 - 0.8
        )
    if kind == "wrinkles":
        q = p * np.array([5, 5, 22]) + 0.9 * np.column_stack([noise(p * 5, s) for s in (1, 2, 3)])  # fmt: skip
        return 1 - 2.2 * np.exp(-((many(q, 2, 11) / 0.1) ** 2))
    if kind == "clay":  # the marks of thumbs
        return 0.8 * many(p * 9, 2, 12) + 0.2 * many(p * 40, 2, 13)
    if kind == "fur":
        q = p * np.array([70, 70, 9]) + 1.5 * np.column_stack([noise(p * 5, s) for s in (21, 22, 23)])  # fmt: skip
        return many(q, 2, 24) * 1.4
    raise ValueError(kind)


DEEP = {"skin": 0.0022, "scales": 0.009, "bark": 0.018, "stone": 0.022, "cloth": 0.0035, "wrinkles": 0.007, "clay": 0.01, "fur": 0.009}  # fmt: skip
"""How deep each is at amount 1, of the model's size."""
