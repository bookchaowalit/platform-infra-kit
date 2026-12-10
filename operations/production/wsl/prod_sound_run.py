"""Runs inside the MOSS-SoundEffect venv (~/.local/share/prod/moss-sfx/.venv);
called by prod_sound.py, not by hand.

  python prod_sound_run.py <request.json>

The request: {"out": dir, "model": dir, "steps": n, "loop": bool,
"sounds": [{"name", "caption", "seconds", "seed"}, ...]}. Writes <out>/<name>.wav
(48 kHz, mono) per sound and <out>/result.json with the time each took.
"""

import json
import math
import pathlib
import sys
import time

FADE = 1.0  # seconds cross-faded from the end into the start of a loop
# The model always denoises 30 s and the sound is cut from the start: it was
# trained on 30 s, and a shorter window (3x faster) came out silent in a test.
FULL = 30


def seamless(audio, rate):
    """The last FADE seconds faded into the first: plays round without a seam.
    Takes seconds + FADE of sound, gives seconds."""
    import torch

    n = int(FADE * rate)
    head, body, tail = audio[..., :n], audio[..., n:-n], audio[..., -n:]
    t = torch.linspace(0, math.pi / 2, n, device=audio.device)
    return torch.cat([body, tail * torch.cos(t) + head * torch.sin(t)], dim=-1)


def main():
    req = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = pathlib.Path(req["out"])

    import soundfile
    import torch
    from moss_soundeffect_v2 import MossSoundEffectPipeline

    t0 = time.time()

    if not torch.cuda.is_available():
        sys.exit("no GPU: the sound model needs CUDA")
    # The 6 GB RTX 3050 cannot hold the Qwen3 text encoder (about 4 GB), the
    # 1.3B DiT and the DAC VAE at once: load all on the CPU, then let the
    # pipeline move one part at a time to the GPU (DiffSynth's whole-model swap).
    pipe = MossSoundEffectPipeline.from_pretrained(
        req["model"], torch_dtype=torch.bfloat16, device="cpu"
    )
    engine = pipe.engine
    # stored in fp32: 5.7 GB, 2.8 GB in bf16. Only real-valued weights: the
    # rotary table `freqs` is complex and loses its imaginary part in bf16.
    for t in [*engine.dit.parameters(), *engine.dit.buffers()]:
        if t.is_floating_point():
            t.data = t.data.to(torch.bfloat16)
    engine.device = "cuda"
    engine.vram_management_enabled = True

    print(f"model loaded: {time.time() - t0:.0f}s", flush=True)
    done = []
    for s in req["sounds"]:
        t0 = time.time()
        extra = FADE if req["loop"] else 0
        audio = pipe(
            prompt=s["caption"],
            seconds=s["seconds"] + extra,
            num_inference_steps=req["steps"],
            cfg_scale=4.0,
            seed=s["seed"],
            max_inference_seconds=FULL,
            progress_bar_cmd=lambda x: x,
        )
        if req["loop"]:
            audio = seamless(audio, pipe.sample_rate)
        dest = out / f"{s['name']}.wav"
        # pipe.save_audio goes through torchaudio, which needs torchcodec and a
        # shared FFmpeg it cannot find here: soundfile writes the WAV instead
        wav = audio[0].float().cpu().numpy().T  # (samples, channels)
        soundfile.write(str(dest), wav, pipe.sample_rate, subtype="FLOAT")
        done.append({"name": s["name"], "took": round(time.time() - t0, 1)})
        print(f"{dest.name}: {done[-1]['took']:.0f}s", flush=True)
    (out / "result.json").write_text(json.dumps(done, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
