#!/usr/bin/env bash
# run clipscore.py with the CUDA libraries of the prod ai-venv (as prod-ai does)
VENV="$HOME/.local/share/prod/ai-venv"
site="$("$VENV/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
export LD_LIBRARY_PATH="$(find "$site/nvidia" -maxdepth 2 -type d -name lib | paste -sd:)${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export HF_HOME="$HOME/.cache/prod/models/huggingface" TQDM_DISABLE=1
exec "$VENV/bin/python" "$@"   # first argument: the .py to run 2> >(grep -v -i warning >&2)
