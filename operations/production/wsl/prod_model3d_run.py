"""Runs inside the TripoSR venv (~/.local/share/prod/triposr-venv); called by
prod_model3d.py, not by hand.

  python prod_model3d_run.py <request.json>

The request: {"out": dir, "model": dir, "dino": dir, "resolution": 256,
"ratio": 0.85, "items": [{"name", "cutout"}, ...]} where each cutout is an RGBA
PNG (background already removed). Writes <out>/<name>_raw.npz per item (verts,
faces, and the colours TripoSR guessed for each corner; glTF up +Y, the
picture's side -Z): prod_model3d_surface.py makes the surface from it.
"""

import json
import pathlib
import sys
import time
import types

import numpy as np
import torch
from PIL import Image

DENSITY = 25.0  # the density TripoSR calls the surface (extract_mesh takes it off)


def stand_in_marching_cubes():
    """TripoSR imports torchmcubes, which needs cmake and a CUDA compiler to
    build. scikit-image does the same job on the CPU (a 256^3 grid: a second
    or two); torchmcubes returns vertices as (x, y, z) = (k, j, i)."""
    from skimage import measure

    def marching_cubes(volume, threshold):
        # TripoSR's density grows exponentially through the surface: a straight line
        # between two grid points puts the surface in the wrong place, in steps that
        # show as ripples. In logarithms it is nearly straight
        density = volume.detach().cpu().numpy() + DENSITY
        verts, faces, _, _ = measure.marching_cubes(
            np.log(np.maximum(density, 1e-3) / DENSITY), threshold
        )
        verts = verts[:, [2, 1, 0]].copy()
        faces = faces[:, [2, 1, 0]].copy()  # torchmcubes' winding: normals out
        return torch.from_numpy(verts).float(), torch.from_numpy(faces).long()

    sys.modules["torchmcubes"] = types.SimpleNamespace(marching_cubes=marching_cubes)


def main():
    req = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = pathlib.Path(req["out"])
    stand_in_marching_cubes()

    import tsr.models.tokenizers.image as tokenizer

    # only the ViT's config.json is read from facebook/dino-vitb16 (the weights
    # are in TripoSR's own checkpoint): read it from the pinned local copy
    tokenizer.hf_hub_download = lambda repo_id, filename: str(
        pathlib.Path(req["dino"], filename)
    )
    from tsr.system import TSR
    from tsr.utils import resize_foreground, to_gradio_3d_orientation

    t0 = time.time()
    model = TSR.from_pretrained(
        req["model"], config_name="config.yaml", weight_name="model.ckpt"
    )
    model.renderer.set_chunk_size(4096)  # half the default: room on a 6 GB card
    model.to("cuda")
    print(f"MODEL TripoSR loaded in {time.time() - t0:.0f}s", flush=True)

    done = []
    for item in req["items"]:
        t0 = time.time()
        rgba = Image.open(item["cutout"]).convert("RGBA")
        rgba = resize_foreground(rgba, req["ratio"])
        a = np.asarray(rgba).astype(np.float32) / 255.0
        rgb = a[:, :, :3] * a[:, :, 3:4] + (1 - a[:, :, 3:4]) * 0.5
        image = Image.fromarray((rgb * 255.0).astype(np.uint8))
        with torch.no_grad():
            codes = model([image], device="cuda")
        mesh = model.extract_mesh(
            codes, True, resolution=req["resolution"], threshold=DENSITY
        )[0]
        to_gradio_3d_orientation(mesh)  # TripoSR's own turn: glTF up (+Y), front -Z
        dest = out / f"{item['name']}_raw.npz"
        np.savez(
            dest,
            verts=np.asarray(mesh.vertices),
            faces=np.asarray(mesh.faces),
            colours=np.asarray(mesh.visual.vertex_colors)[:, :3],
        )
        done.append(
            {
                "name": item["name"],
                "file": dest.name,
                "vertices": len(mesh.vertices),
                "faces": len(mesh.faces),
                "took": round(time.time() - t0, 1),
            }
        )
        print(
            f"{item['name']}: {done[-1]['faces']} faces in {done[-1]['took']:.0f}s",
            flush=True,
        )
        torch.cuda.empty_cache()
    (out / "result.json").write_text(json.dumps(done, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
