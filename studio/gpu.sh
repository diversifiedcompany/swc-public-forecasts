#!/bin/bash
set -euo pipefail
export MODELS=$PWD/models OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
mkdir -p models
pip install -q kokoro-onnx==0.6.1 soundfile==0.13.1 'numpy<2' 'opencv-python<4.12' || exit 1
base=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1
for f in kokoro-v1.0.onnx voices-v1.0.bin; do curl -fsSL --retry 2 "$base/$f" -o "models/$f";done
(cd models; printf '%s\n' 'beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a  kokoro-v1.0.onnx' 'bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d  voices-v1.0.bin'|sha256sum -c -)
sed -i '/from ampixa_talkinghead/d; /if result.returncode:/a\  raise RuntimeError("No GPU animation")' produce.py
sed -i -e '/^python3 -m venv/d' -e '/^source /d' -e '/^pip install.*setuptools/d' -e '/^pip install.*index-url/d' -e 's/--cpu //g;s/batch_size 3/batch_size 12/g;s!"$tmp"/env/lib/python\*/site-packages/!/usr/local/lib/python*/dist-packages/!g' sad.sh
python -u produce.py
cat receipt.json
