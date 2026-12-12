#!/bin/bash
set -euo pipefail
cp gpu.py produce.py
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 HF_HUB_ENABLE_HF_TRANSFER=0
pip install -q kokoro soundfile 'transformers<5' 'numpy<2' 'opencv-python<4.12'
sed -i '/from ampixa_talkinghead/d; /if result.returncode:/a\  raise RuntimeError("No GPU animation")' produce.py
sed -i -e '/^python3 -m venv/d' -e '/^source /d' -e '/^pip install.*setuptools/d' -e '/^pip install.*index-url/d' -e 's/--cpu //g;s/batch_size 3/batch_size 12/g;s!"$tmp"/env/lib/python\*/site-packages/!/usr/local/lib/python*/dist-packages/!g' sad.sh
python -u produce.py
cat receipt.json
