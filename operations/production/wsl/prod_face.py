"""prod-ai face: sharper, cleaner faces in each picture.

  prod-ai face <input> <out>

YuNet (OpenCV) finds every face and five points on it (eyes, nose, mouth
corners). Each face is turned upright into a 512x512 crop, GFPGAN v1.4
(TencentARC, Apache-2.0) redraws it sharp and clean, and it goes back in its
place with a soft edge, mixed with the original by STRENGTH. With SCALE=2 or 4
the whole picture is first made bigger with Real-ESRGAN, as prod ai upscale.

Output per picture: <name>_face.png, <name>_face_compare.jpg (each face
before | after) and a line in face.txt (faces found, their size, which were
left alone). A picture with no face found is skipped.

Settings (prod ai face <project> KEY=VALUE):
  STRENGTH=0.8   share of the redrawn face (0.1 - 1); lower keeps more of the
                 original skin and likeness, 1 is GFPGAN alone
  SCALE=1        1: same size; 2 or 4: the picture also made bigger (Real-ESRGAN)
  MINFACE=24     faces narrower than this (pixels, before SCALE) are left alone:
                 too small to redraw without guessing
"""

import os
import pathlib
import sys
import time

from prod_ai import (
    IMAGE,
    MODELS,
    env_int,
    esrgan_model,
    esrgan_run,
    fetch_model,
    inputs,
)
from prod_gen import env_float
from prod_reframe import YUNET_SHA256, YUNET_URL

GFPGAN_URL = (
    "https://github.com/TencentARC/GFPGAN/releases/download/v1.3.4/GFPGANv1.4.pth"
)
GFPGAN_SHA256 = "e2cd4703ab14f4d01fd1383a8a8b266f9a5833dacee8e6a79d3bf21a1b6be5ad"
SIZE = 512  # the crop GFPGAN works on
# where the five points sit in a 512x512 FFHQ face (as GFPGAN was trained)
TEMPLATE = [
    [192.98138, 239.94708],
    [318.90277, 240.1936],
    [256.63416, 314.01935],
    [201.26117, 371.41043],
    [313.08905, 371.15118],
]
LOOK = 1600  # longest side of the copy the faces are looked for in


def find_faces(cv2, img):
    """[(box x, y, w, h, 5x2 points, score)] in img's pixels."""
    import numpy as np

    model = fetch_model(
        MODELS / "yunet" / "face_detection_yunet_2023mar.onnx", YUNET_URL, YUNET_SHA256
    )
    h, w = img.shape[:2]
    k = min(1.0, LOOK / max(h, w))
    small = cv2.resize(img, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
    det = cv2.FaceDetectorYN.create(
        str(model), "", (small.shape[1], small.shape[0]), 0.6, 0.3, 200
    )
    _, found = det.detect(small)
    faces = []
    for row in [] if found is None else found:
        box = row[:4] / k
        pts = np.array(row[4:14], dtype=np.float32).reshape(5, 2) / k
        faces.append((box, pts, float(row[14])))
    return faces


def gfpgan():
    import torch
    from spandrel import ModelLoader

    path = fetch_model(MODELS / "gfpgan" / "GFPGANv1.4.pth", GFPGAN_URL, GFPGAN_SHA256)
    model = ModelLoader().load_from_file(str(path)).cuda().eval()
    torch.manual_seed(0)  # GFPGAN adds random noise; the same picture, the same result
    return model


def redraw(model, crop):
    """A 512x512 BGR uint8 face redrawn by GFPGAN."""
    import numpy as np
    import torch

    rgb = crop[:, :, ::-1].astype(np.float32) / 255.0
    x = torch.from_numpy(rgb.copy()).permute(2, 0, 1)[None].cuda()
    with torch.inference_mode():
        y = model(x)  # spandrel takes and gives 0-1 and scales for GFPGAN itself
    y = y[0].float().clamp(0, 1).permute(1, 2, 0).cpu().numpy()
    return (y[:, :, ::-1] * 255).round().astype(np.uint8)


def edge_mask(cv2, np):
    """512x512 float mask: 1 in the face, falling to 0 before the crop's edge
    (so no edge of the crop shows in the picture)."""
    m = np.zeros((SIZE, SIZE), np.float32)
    cv2.ellipse(m, (256, 270), (180, 205), 0, 0, 360, 1.0, -1)
    m = cv2.GaussianBlur(m, (0, 0), 11)
    m[:6], m[-6:], m[:, :6], m[:, -6:] = 0, 0, 0, 0
    return m


def face(src, out):
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    import cv2
    import numpy as np
    from PIL import Image

    strength = env_float("STRENGTH", 0.8, 0.1, 1.0)
    scale = env_int("SCALE", 1, {1, 2, 4})
    minface = env_int("MINFACE", 24)
    files = inputs(src, IMAGE)
    model, upscaler = None, None
    template = np.array(TEMPLATE, dtype=np.float32)
    mask = edge_mask(cv2, np)
    report = []
    for f in files:
        t0 = time.time()
        img = cv2.imread(str(f), cv2.IMREAD_COLOR)
        if img is None:
            print(f"{f.name}: cannot read, skipped")
            continue
        faces = find_faces(cv2, img)
        small = [x for x in faces if x[0][2] < minface]
        faces = [x for x in faces if x[0][2] >= minface]
        if not faces:
            why = f" ({len(small)} smaller than MINFACE={minface})" if small else ""
            print(f"{f.name}: no face found{why}, skipped")
            report.append(f"{f.name}: no face found{why}")
            continue
        if scale > 1:
            if upscaler is None:
                upscaler = esrgan_model()
            big = esrgan_run(*upscaler, Image.fromarray(img[:, :, ::-1]))
            if scale == 2:
                h, w = img.shape[:2]
                big = np.asarray(
                    Image.fromarray(big).resize((w * 2, h * 2), Image.LANCZOS)
                )
            base = np.ascontiguousarray(big[:, :, ::-1])
        else:
            base = img.copy()
        if model is None:
            model = gfpgan()
            print("MODEL GFPGAN v1.4 on cuda", flush=True)
        h, w = base.shape[:2]
        result = base.astype(np.float32)
        pairs = []
        for box, pts, _ in sorted(faces, key=lambda x: x[0][0]):
            m, _ = cv2.estimateAffinePartial2D(pts * scale, template, method=cv2.LMEDS)
            if m is None:
                continue
            crop = cv2.warpAffine(
                base, m, (SIZE, SIZE), flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REFLECT_101,
            )  # fmt: skip
            new = redraw(model, crop)
            mixed = cv2.addWeighted(new, strength, crop, 1 - strength, 0)
            inv = cv2.invertAffineTransform(m)
            back = cv2.warpAffine(mixed, inv, (w, h), flags=cv2.INTER_LANCZOS4)
            alpha = cv2.warpAffine(mask, inv, (w, h), flags=cv2.INTER_LINEAR)[
                :, :, None
            ]
            result = result * (1 - alpha) + back.astype(np.float32) * alpha
            pairs.append((crop, mixed))
        result = result.round().clip(0, 255).astype(np.uint8)
        dest = pathlib.Path(out, f"{f.stem}_face.png")
        cv2.imwrite(str(dest), result)
        tiles = [np.hstack([a, b]) for a, b in pairs[:6]]
        sheet = np.vstack(tiles)
        sheet = cv2.resize(sheet, (512, round(512 * sheet.shape[0] / sheet.shape[1])))
        cv2.imwrite(
            str(pathlib.Path(out, f"{f.stem}_face_compare.jpg")),
            sheet, [cv2.IMWRITE_JPEG_QUALITY, 90],
        )  # fmt: skip
        sizes = ", ".join(f"{int(b[2])}px" for b, _, _ in faces)
        line = f"{f.name}: {len(pairs)} face(s) redrawn ({sizes})"
        if small:
            line += f", {len(small)} smaller than {minface}px left alone"
        report.append(line)
        print(f"{line} in {time.time() - t0:.0f}s -> {dest.name} ({w}x{h})", flush=True)
    if report:
        head = f"prod ai face: GFPGAN v1.4, STRENGTH={strength}, SCALE={scale}\n"
        pathlib.Path(out, "face.txt").write_text(
            head + "\n".join(report) + "\n", encoding="utf-8"
        )
    if not any("redrawn" in r for r in report):
        sys.exit("no faces found in any picture")
