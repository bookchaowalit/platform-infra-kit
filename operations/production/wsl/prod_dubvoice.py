"""Voice lines for prod-ai dub, in the voice of a short reference recording.

  python prod_dubvoice.py <job.json>

Run by prod_dub.py in the venv of the engine it names:
  chatterbox  ~/.local/share/prod/dub-venv   Chatterbox Multilingual (MIT): 23
              languages, the voice copied from any-language speech
  f5          ~/.local/share/prod/tts-venv   F5-TTS-THAI, as prod tts: Thai

job.json: {"engine", "lang", "ref_wav", "ref_text", "seed",
           "lines": [{"text", "out", "seconds" (f5: length to read it in)}, ...]}
Each line becomes a 24 kHz mono .wav at its "out" path.
"""

import json
import os
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
CHATTERBOX = "ResembleAI/chatterbox"
CHATTERBOX_REV = "5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18"
CHATTERBOX_FILES = [
    "ve.pt",
    "t3_mtl23ls_v2.safetensors",
    "s3gen.pt",
    "grapheme_mtl_merged_expanded_v1.json",
    "conds.pt",
    "Cangjie5_TC.json",
]


def chatterbox(job):
    import soundfile as sf
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    from huggingface_hub import snapshot_download

    t0 = time.time()
    path = snapshot_download(
        CHATTERBOX, revision=CHATTERBOX_REV, allow_patterns=CHATTERBOX_FILES
    )
    model = ChatterboxMultilingualTTS.from_local(path, "cuda")
    model.prepare_conditionals(
        job["ref_wav"], exaggeration=job.get("exaggeration", 0.5)
    )
    print(
        f"MODEL Chatterbox Multilingual loaded in {time.time() - t0:.0f}s", flush=True
    )
    for n, line in enumerate(job["lines"]):
        torch.manual_seed(job["seed"] + n)
        with torch.inference_mode():
            wav = model.generate(
                line["text"],
                language_id=job["lang"],
                exaggeration=job.get("exaggeration", 0.5),
                cfg_weight=job.get("cfg", 0.5),
                temperature=0.8,
            )
        sf.write(line["out"], wav.squeeze(0).cpu().numpy(), model.sr)
        print(f"  voice {n + 1}/{len(job['lines'])}", flush=True)


def f5(job):
    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio

    sys.path.insert(0, str(HERE))
    from prod_tts import ARCH, SR, models, speakable

    from f5_tts.infer.utils_infer import (
        infer_process,
        load_model,
        load_vocoder,
        preprocess_ref_audio_text,
    )
    from f5_tts.model import DiT

    def read_wav(path, *_args, **_kwargs):  # torchaudio.load needs torchcodec now
        data, rate = sf.read(str(path), dtype="float32", always_2d=True)
        return torch.from_numpy(data.T.copy()), rate

    torchaudio.load = read_wav
    t0 = time.time()
    files = models()
    vocoder = load_vocoder(
        "vocos",
        is_local=True,
        local_path=str(files["pytorch_model.bin"].parent),
        device="cuda",
    )
    model = load_model(
        DiT,
        ARCH,
        str(files["model_1000000.pt"]),
        mel_spec_type="vocos",
        vocab_file=str(files["vocab.txt"]),
        device="cuda",
    )
    ref_audio, ref_text = preprocess_ref_audio_text(
        job["ref_wav"], job["ref_text"], show_info=lambda *_: None
    )
    ref_seconds = sf.info(ref_audio).duration
    print(f"MODEL F5-TTS-THAI loaded in {time.time() - t0:.0f}s", flush=True)
    for n, line in enumerate(job["lines"]):
        torch.manual_seed(job["seed"] + n)
        wav, sr, _ = infer_process(
            ref_audio,
            ref_text,
            speakable(line["text"]),
            model,
            vocoder,
            mel_spec_type="vocos",
            show_info=lambda *_: None,
            nfe_step=32,
            cfg_strength=2.0,
            speed=job.get("speed", 1.0),
            # F5 guesses the length from bytes against the reference words, which
            # makes Thai (3 bytes a letter) far too slow after an English sample:
            # prod_dub.py gives the length instead.
            fix_duration=ref_seconds + line["seconds"] if line.get("seconds") else None,
            device="cuda",
        )
        assert sr == SR
        sf.write(line["out"], np.asarray(wav, dtype=np.float32), SR)
        print(f"  voice {n + 1}/{len(job['lines'])}", flush=True)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    job = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    os.environ.setdefault("TQDM_DISABLE", "1")
    {"chatterbox": chatterbox, "f5": f5}[job["engine"]](job)


if __name__ == "__main__":
    main()
