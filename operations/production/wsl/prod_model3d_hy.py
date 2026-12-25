"""Runs inside the Hunyuan3D venv (~/.local/share/prod/hunyuan3d/.venv); called by
prod_model3d.py for ENGINE=hunyuan, not by hand.

  python prod_model3d_hy.py <request.json>

The request: {"out": dir, "faces": 400000, "seed": 12345, "items": [{"name",
"cutout"}, ...]} where cutout is an RGBA PNG (background already removed).
Hunyuan3D-2mini makes the shape; its texture model needs more than a 6 GB card,
so the colours come from the picture (prod_model3d_surface.py finds the side it
was taken from and lays it on). Writes <out>/<name>_raw.npz per item (verts,
faces; glTF up +Y) and <out>/result.json.
"""

import json
import pathlib
import sys
import time

import numpy as np
import torch
from PIL import Image

MODEL = "tencent/Hunyuan3D-2mini"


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
        dest = out / f"{item['name']}_raw.npz"
        np.savez(dest, verts=np.asarray(mesh.vertices), faces=np.asarray(mesh.faces))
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
            f"{item['name']}: {len(mesh.faces)} faces in {done[-1]['took']:.0f}s",
            flush=True,
        )
        torch.cuda.empty_cache()
    (out / "result.json").write_text(json.dumps(done, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
