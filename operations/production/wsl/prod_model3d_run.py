"""Runs inside the TripoSR venv (~/.local/share/prod/triposr-venv); called by
prod_model3d.py, not by hand.

  python prod_model3d_run.py <request.json>

The request: {"out": dir, "model": dir, "dino": dir, "resolution": 256,
"texture": 1024 or 0, "ratio": 0.85, "items": [{"name", "cutout"}, ...]}
where each cutout is an RGBA PNG (background already removed). Writes
<out>/<name>.glb per item and <out>/result.json.
"""

import json
import pathlib
import sys
import time
import types

import numpy as np
import torch
from PIL import Image


def stand_in_marching_cubes():
    """TripoSR imports torchmcubes, which needs cmake and a CUDA compiler to
    build. scikit-image does the same job on the CPU (a 256^3 grid: a second
    or two); torchmcubes returns vertices as (x, y, z) = (k, j, i)."""
    from skimage import measure

    def marching_cubes(volume, threshold):
        verts, faces, _, _ = measure.marching_cubes(
            volume.detach().cpu().numpy(), threshold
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
        texture = int(req["texture"])
        mesh = model.extract_mesh(codes, not texture, resolution=req["resolution"])[0]
        if texture:
            mesh = textured(mesh, model, codes[0], texture)
        to_gradio_3d_orientation(mesh)  # TripoSR's own turn: glTF up (+Y), front +Z
        dest = out / f"{item['name']}.glb"
        mesh.export(dest)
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
            f"{dest.name}: {done[-1]['faces']} faces in {done[-1]['took']:.0f}s",
            flush=True,
        )
        torch.cuda.empty_cache()
    (out / "result.json").write_text(json.dumps(done, indent=1), encoding="utf-8")


def textured(mesh, model, code, size):
    """The colours baked into a UV texture (TripoSR's own baker, xatlas UVs)."""
    import moderngl
    import trimesh
    import tsr.bake_texture as baker

    def positions_to_colors(model, code, positions_texture, size):
        # upstream keeps the points on the CPU while the model is on the GPU
        texels = positions_texture.reshape(-1, 4)
        colors = []
        with torch.no_grad():
            for part in torch.from_numpy(texels[:, :3].copy()).split(262144):
                grid = model.renderer.query_triplane(
                    model.decoder, part.to(code.device), code
                )
                colors.append(grid["color"].float().cpu())
        rgba = np.insert(
            torch.cat(colors).numpy().reshape(-1, 3), 3, texels[:, 3], axis=1
        )
        rgba[rgba[:, -1] == 0.0] = [0, 0, 0, 0]
        return rgba.reshape(size, size, 4)

    baker.positions_to_colors = positions_to_colors

    # TripoSR asks moderngl for a window context; WSL has no display: use EGL
    make = moderngl.create_context
    moderngl.create_context = lambda **kw: make(**{"backend": "egl", **kw})

    baked = baker.bake_texture(mesh, model, code, size)
    picture = Image.fromarray((baked["colors"] * 255.0).astype(np.uint8)).transpose(
        Image.FLIP_TOP_BOTTOM
    )
    material = trimesh.visual.material.PBRMaterial(
        baseColorTexture=picture, metallicFactor=0.0, roughnessFactor=0.8
    )
    return trimesh.Trimesh(
        vertices=mesh.vertices[baked["vmapping"]],
        faces=baked["indices"],
        visual=trimesh.visual.TextureVisuals(uv=baked["uvs"], material=material),
        process=False,
    )


if __name__ == "__main__":
    main()
