#!/usr/bin/env bash
# Train Bodhan's reader on Grantha lines, then score it on the kept-out pages. GPU=n picks the card.
set -euo pipefail
cd "$(dirname "$0")"; export CUDA_VISIBLE_DEVICES="${GPU:-0}"
python -c "import torch,sys; sys.exit(0 if torch.cuda.is_available() else 'No GPU visible: check the torch install')"
python bodhan.py train --repo indic-ocr --out bodhan-run "$@"
python bodhan.py score --repo indic-ocr --model bodhan-run/best
