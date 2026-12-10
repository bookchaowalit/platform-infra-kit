"""Runs inside the ACE-Step venv (~/.local/share/prod/acestep/.venv); called
by prod_compose.py, not by hand.

  python prod_compose_run.py <request.json>

The request: {"out": dir, "checkpoints": dir, "tracks": [{"caption", "lyrics",
"instrumental", "language", "seconds", "bpm", "key", "seed", "name"}, ...]}.
Writes <out>/<name>.wav per track and <out>/result.json with what the model
used (seed, BPM, key, length).
"""

import json
import os
import pathlib
import shutil
import sys
import tempfile
import time

# The 6 GB RTX 3050: the 2B turbo model with INT8 weights, every part moved to
# the CPU when it is not in use (ACE-Step's own setting for 4-6 GB cards); DiT
# about 4.5 GB on the GPU while it runs. Sung takes also load the 0.6B planning
# LM (PyTorch backend, offloaded too; peak about 5.5 GB): without it Thai
# lyrics come out as mumbling. 30 s to 2 min per 30 s sung take, against 15 s.
MODEL = "acestep-v15-turbo"
LM = "acestep-5Hz-lm-0.6B"


def main():
    req = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = pathlib.Path(req["out"])
    os.environ["ACESTEP_CHECKPOINTS_DIR"] = req["checkpoints"]
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    from loguru import logger

    logger.remove()  # ACE-Step logs every step at DEBUG; keep warnings and errors
    logger.add(sys.stderr, level="WARNING")

    import acestep.model_downloader as downloader
    from acestep.handler import AceStepHandler

    # ai-setup installs the turbo DiT, VAE, text encoder and 0.6B LM; without this
    # ACE-Step counts its default 1.7B planning LM as missing and tries to fetch it.
    downloader.MAIN_MODEL_COMPONENTS[:] = [
        c
        for c in downloader.MAIN_MODEL_COMPONENTS
        if not c.startswith("acestep-5Hz-lm")
    ]
    from acestep.inference import GenerationConfig, GenerationParams, generate_music

    dit = AceStepHandler()
    status, ok = dit.initialize_service(
        project_root=str(pathlib.Path(req["checkpoints"]).parent),
        config_path=MODEL,
        device="cuda",
        offload_to_cpu=True,
        offload_dit_to_cpu=True,
        quantization="int8_weight_only",
        compile_model=False,
        prefer_source="huggingface",
    )
    if not ok:
        sys.exit(f"ACE-Step did not load: {status}")
    lm = None
    if any(t["lyrics"] for t in req["tracks"]):
        from acestep.llm_inference import LLMHandler

        lm = LLMHandler()
        status, ok = lm.initialize(
            checkpoint_dir=req["checkpoints"],
            lm_model_path=LM,
            backend="pt",
            device="cuda",
            offload_to_cpu=True,
        )
        if not ok:
            sys.exit(f"ACE-Step planning model did not load: {status}")
    done = []
    for t in req["tracks"]:
        t0 = time.time()
        params = GenerationParams(
            task_type="text2music",
            caption=t["caption"],
            lyrics=t["lyrics"] or "[Instrumental]",
            instrumental=t["instrumental"],
            vocal_language=t["language"] or "unknown",
            bpm=t["bpm"],
            keyscale=t["key"] or "",
            duration=float(t["seconds"]),
            inference_steps=8,
            shift=3.0,  # what ACE-Step recommends for the turbo model
            seed=t["seed"],
            thinking=bool(t["lyrics"]),  # the LM plans sung takes
        )
        config = GenerationConfig(
            batch_size=1, use_random_seed=False, seeds=[t["seed"]], audio_format="wav"
        )
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            result = generate_music(dit, lm, params, config, save_dir=tmp)
            if not result.success or not result.audios:
                sys.exit(f"{t['name']}: ACE-Step failed: {result.error}")
            audio = result.audios[0]
            dest = out / f"{t['name']}.wav"
            shutil.move(audio["path"], dest)
        used = audio.get("params") or {}
        done.append(
            {
                "name": t["name"],
                "file": dest.name,
                "seed": used.get("seed", t["seed"]),
                "bpm": used.get("bpm") or t["bpm"],
                "key": used.get("keyscale") or t["key"],
                "seconds": t["seconds"],
                "took": round(time.time() - t0, 1),
            }
        )
        print(f"{dest.name}: {done[-1]['took']:.0f}s", flush=True)
    (out / "result.json").write_text(json.dumps(done, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
