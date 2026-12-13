#!/usr/bin/env bash
set -euo pipefail
export OMP_NUM_THREADS=3 MKL_NUM_THREADS=3 OPENBLAS_NUM_THREADS=1
here=$PWD
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 -m venv "$tmp/env"
source "$tmp/env/bin/activate"
pip install -q 'setuptools<81' wheel packaging
pip install -q --index-url https://download.pytorch.org/whl/cpu torch==2.8.0+cpu torchvision==0.23.0+cpu
pip install -q --no-build-isolation 'numpy<2' 'opencv-python<4.12' 'opencv-python-headless<4.12' face_alignment==1.3.5 imageio imageio-ffmpeg librosa numba resampy pydub scipy kornia==0.6.8 yacs joblib scikit-image basicsr==1.4.2 facexlib gfpgan av safetensors
sed -i s/functional_tensor/functional/g "$tmp"/env/lib/python*/site-packages/basicsr/data/degradations.py
cd "$tmp"
curl -fsSL --retry 2 https://codeload.github.com/OpenTalker/SadTalker/tar.gz/cd4c0465ae0b54a6f85af57f5c65fec9fe23e7f8 | tar xz --strip-components=1
sed -i '1i import numpy as np; np.float=float; np.int=int; np.complex=complex' inference.py
sed -i 's/t\[0\], t\[1\]\])/t[0].item(), t[1].item()])/' src/face3d/util/preprocess.py
mkdir -p checkpoints gfpgan/weights
for f in mapping_00109-model.pth.tar mapping_00229-model.pth.tar SadTalker_V0.0.2_256.safetensors; do
 curl -fsSL --retry 2 "https://github.com/OpenTalker/SadTalker/releases/download/v0.0.2-rc/$f" -o "checkpoints/$f"
done
for f in alignment_WFLW_4HG.pth detection_Resnet50_Final.pth; do
 curl -fsSL --retry 2 "https://github.com/xinntao/facexlib/releases/download/v0.1.0/$f" -o "gfpgan/weights/$f"
done
export TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1
for i in "$@"; do
 name=ava-hart; if [[ $i == 1 ]];then name=elena-frost;fi
 python inference.py --cpu --driven_audio "$here/host$i.wav" --source_image "$here/$name-selected.png" --result_dir "out$i" --preprocess full --still --batch_size 3 --size 256 --expression_scale 1.12 >log 2>&1 || { tail -c 2400 log; exit 1; }
 cp out"$i"/*.mp4 "$here/raw$i.mp4"
done
