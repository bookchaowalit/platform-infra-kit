"""Runs inside the Hunyuan3D venv (~/.local/share/prod/hunyuan3d/.venv); called by
prod_model3d.py for ENGINE=hunyuan, not by hand.

  python prod_model3d_hy.py <request.json>

The request: {"out": dir, "faces": 100000, "seed": 12345, "items": [{"name",
"cutout"}, ...]} where cutout is an RGBA PNG (background already removed).
Hunyuan3D-2mini makes the shape; its texture model needs more than a 6 GB card,
so the picture's own colours are laid on it straight through, front to back
(the far side gets the near side's colours). The side the picture was taken
from is the one whose outline matches the cut-out. Writes <out>/<name>.glb per
item (glTF up +Y, the picture's side -Z, as prod model3d's TripoSR files) and
<out>/result.json.
"""

import json
import pathlib
import sys
import time

import numpy as np
import torch
import trimesh
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

MODEL = "tencent/Hunyuan3D-2mini"
UP = np.array([0.0, 1.0, 0.0])
# sides to try: every 15 degrees around the up axis (a picture is often three-quarter)
SIDES = {
    d: [np.sin(np.radians(d)), 0.0, np.cos(np.radians(d))] for d in range(0, 360, 15)
}


def project(verts, toward, box, shape):
    """Pixel (column, row) of each corner seen from `toward` (orthographic):
    the outline's height fitted to the cut-out's box (x0, y0, x1, y1), its
    middle on the box's middle, its proportions kept."""
    right = np.cross(UP, toward)
    u, v = verts @ right, verts @ UP
    x0, y0, x1, y1 = box
    scale = (y1 - 1 - y0) / max(np.ptp(v), 1e-9)
    col = (x0 + x1 - 1) / 2 + (u - (u.min() + u.max()) / 2) * scale
    row = y1 - 1 - (v - v.min()) * scale
    return np.clip(col, 0, shape[1] - 1), np.clip(row, 0, shape[0] - 1)


def outline_match(verts, toward, mask, box):
    """How well the shape's outline from this side covers the cut-out: corners
    inside it x the part of it the corners reach."""
    col, row = project(verts, toward, box, mask.shape)
    ci, ri = col.round().astype(int), row.round().astype(int)
    inside = mask[
        ri, ci
    ].mean()  # (off the picture counts as outside: clipped to its edge)
    hit = np.zeros_like(mask)
    hit[ri, ci] = True
    hit = ndimage.binary_dilation(hit, iterations=3)
    reach = (hit & mask).sum() / max(mask.sum(), 1)
    return float(inside * reach)


def paint(verts, toward, rgba, box):
    """Each corner takes the picture's colour where it falls (bilinear); off
    the cut-out, the nearest colour on it."""
    alpha = rgba[..., 3] > 127
    rgb = rgba[..., :3].astype(np.float64)
    # drawn outlines are thin dark lines: on the model they would smear into
    # dark patches. A dark area thinner than about 2% of the picture is a line
    # (eyes and a nose are thicker and stay); lines, and the half-background
    # pixels on the cut-out's edge, take the nearest other colour of the object
    big = max(alpha.shape)
    lum = rgb @ [0.299, 0.587, 0.114]
    dark = alpha & (lum < 70)
    r = max(2, round(0.01 * big))
    disk = np.hypot(*np.mgrid[-r : r + 1, -r : r + 1]) <= r
    line = dark & ~ndimage.binary_opening(dark, structure=disk)
    keep = ndimage.binary_erosion(alpha, iterations=max(2, round(0.004 * big)))
    keep &= ~line
    if keep.sum() < 0.3 * alpha.sum():
        keep = alpha
    _, (iy, ix) = ndimage.distance_transform_edt(~keep, return_indices=True)
    rgb = rgb[iy, ix]
    col, row = project(verts, toward, box, alpha.shape)
    out = np.stack(
        [ndimage.map_coordinates(rgb[..., c], [row, col], order=1) for c in range(3)],
        axis=1,
    )
    return np.clip(out, 0, 255).astype(np.uint8)


def seen(verts, normals, toward, grid=160):
    """Corners the picture shows well: facing the camera (or straight away from
    it: the back takes the front's colours) and not hidden behind another part
    of the model from that side. Edges seen at a slant and hidden insides
    (between the legs) would only pick up outlines and wrong colours."""
    right = np.cross(UP, toward)
    u, v, d = verts @ right, verts @ UP, verts @ toward
    span = max(np.ptp(u), np.ptp(v), 1e-9)
    iu = ((u - u.min()) / span * (grid - 1)).astype(int)
    iv = ((v - v.min()) / span * (grid - 1)).astype(int)
    near = np.full((grid, grid), -np.inf)
    far = np.full((grid, grid), np.inf)
    np.maximum.at(near, (iv, iu), d)
    np.minimum.at(far, (iv, iu), d)
    # a cell's neighbours too: corners sit between cells
    near = ndimage.maximum_filter(near, size=3)
    far = ndimage.minimum_filter(far, size=3)
    eps = 0.03 * max(np.ptp(d), 1e-9)
    facing = normals @ toward
    front = (d >= near[iv, iu] - eps) & (facing > 0.35)
    back = (d <= far[iv, iu] + eps) & (facing < -0.35)
    return front | back


def fill_unseen(verts, colours, good, k=8):
    """Corners the picture does not show well take the colours of the nearest
    ones it does (weighted by distance)."""
    if good.all() or good.sum() < k:
        return colours
    tree = cKDTree(verts[good])
    dist, idx = tree.query(verts[~good], k=k)
    w = 1.0 / np.maximum(dist, 1e-6)
    src = colours[good].astype(np.float64)
    out = colours.copy()
    out[~good] = np.clip(
        (src[idx] * w[..., None]).sum(1) / w.sum(1, keepdims=True), 0, 255
    ).astype(np.uint8)
    return out


def turn_to_front(toward):
    """Rotation about the up axis taking `toward` to -Z: where prod model3d's
    TripoSR files have the picture's side (Blender +Y, as prod rig expects)."""
    x, _, z = toward
    a = np.pi - np.arctan2(x, z)  # toward's angle from +Z is atan2(x, z)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def main():
    req = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = pathlib.Path(req["out"])
    from hy3dgen.shapegen import (
        DegenerateFaceRemover,
        FaceReducer,
        FloaterRemover,
        Hunyuan3DDiTFlowMatchingPipeline,
    )

    t0 = time.time()
    pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
        MODEL,
        subfolder="hunyuan3d-dit-v2-mini-turbo",
        use_safetensors=True,
        device="cuda",
    )
    pipe.enable_flashvdm(topk_mode="merge")
    print(f"MODEL Hunyuan3D-2mini turbo loaded in {time.time() - t0:.0f}s", flush=True)

    done = []
    for item in req["items"]:
        t0 = time.time()
        image = Image.open(item["cutout"]).convert("RGBA")
        with torch.no_grad():
            mesh = pipe(
                image=image,
                num_inference_steps=5,
                octree_resolution=380,
                num_chunks=20000,
                generator=torch.manual_seed(int(req["seed"])),
                output_type="trimesh",
            )[0]
        mesh = FloaterRemover()(mesh)
        mesh = DegenerateFaceRemover()(mesh)
        mesh = FaceReducer()(mesh, max_facenum=int(req["faces"]))
        verts = np.asarray(mesh.vertices, dtype=np.float64)

        rgba = np.asarray(image)
        mask = rgba[..., 3] > 127
        ys, xs = np.nonzero(mask)
        box = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
        scores = {
            k: outline_match(verts, np.array(v, float), mask, box)
            for k, v in SIDES.items()
        }
        side = max(scores, key=scores.get)
        toward = np.array(SIDES[side], float)
        colours = paint(verts, toward, rgba, box)
        good = seen(verts, np.asarray(mesh.vertex_normals, dtype=np.float64), toward)
        colours = fill_unseen(verts, colours, good)

        verts = verts @ turn_to_front(toward).T
        shaped = trimesh.Trimesh(
            vertices=verts,
            faces=mesh.faces,
            vertex_colors=np.column_stack(
                [colours, np.full(len(colours), 255, np.uint8)]
            ),
            process=False,
        )
        dest = out / f"{item['name']}.glb"
        shaped.export(dest)
        done.append(
            {
                "name": item["name"],
                "file": dest.name,
                "vertices": len(shaped.vertices),
                "faces": len(shaped.faces),
                "side": side,
                "match": round(scores[side], 3),
                "took": round(time.time() - t0, 1),
            }
        )
        print(
            f"{dest.name}: {len(shaped.faces)} faces in {done[-1]['took']:.0f}s; picture"
            f" taken from {side} degrees (outline match {scores[side]:.2f};"
            f" opposite {scores[(side + 180) % 360]:.2f}); {good.mean():.0%} of the"
            " corners coloured from the picture, the rest from their neighbours",
            flush=True,
        )
        torch.cuda.empty_cache()
    (out / "result.json").write_text(json.dumps(done, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
