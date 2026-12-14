#!/usr/bin/env bash
# Bound the individual preparation phases; a hung runner must fail early
# enough for the existing single-owner recovery path to retry a missing desk.
set -euo pipefail
run_phase() {
  local label=$1 seconds=$2 attempts=$3 n rc=1
  shift 3
  for ((n=1; n<=attempts; n++)); do
    printf 'SWC SETUP %s attempt %s/%s\n' "$label" "$n" "$attempts"
    if timeout --kill-after=5s "${seconds}s" "$@"; then
      printf 'SWC SETUP %s complete\n' "$label"
      return 0
    else
      rc=$?
      printf 'SWC SETUP %s failed (exit %s)\n' "$label" "$rc" >&2
    fi
    if (( n < attempts )); then sleep 2; fi
  done
  return "$rc"
}
if [[ ${1:-} == --self-test ]]; then
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  run_phase retry-test 3 2 bash -c 'if [[ -f "$1" ]]; then exit 0; fi; touch "$1"; exit 7' _ "$tmp/counter"
  if run_phase timeout-test 1 1 sleep 10; then
    echo "Unexpected timeout success" >&2; exit 1
  else
    [[ $? == 124 ]]
  fi
  if run_phase failure-test 3 1 bash -c 'exit 9'; then
    echo "Unexpected failed command success" >&2; exit 1
  else
    [[ $? == 9 ]]
  fi
  echo "Bounded phase retries and fail-closed timeout tests passed."
  exit 0
fi
p="$RUNNER_TEMP/crew"
mkdir -p "$p/models"
apt_opts=(-o Acquire::Retries=0 -o Acquire::http::Timeout=15 -o Acquire::https::Timeout=15)
run_phase apt-index 50 2 sudo apt-get "${apt_opts[@]}" update -qq
run_phase apt-packages 90 2 sudo apt-get "${apt_opts[@]}" install -y -qq --no-install-recommends ffmpeg espeak-ng python3-venv libegl1 libegl-mesa0 libgles2 libgl1-mesa-dri libgl1 libglib2.0-0t64 libportaudio2 libgomp1 libcairo2 fonts-dejavu-core
run_phase venv 40 1 python3 -m venv "$p/env"
export PIP_DEFAULT_TIMEOUT=20 PIP_RETRIES=1
run_phase torch 100 2 "$p/env/bin/pip" install --disable-pip-version-check --index-url https://download.pytorch.org/whl/cpu 'torch==2.8.0+cpu'
run_phase animation-voice 150 2 "$p/env/bin/pip" install --disable-pip-version-check 'ampixa-talkinghead @ git+https://github.com/Ampixa/talkinghead.git@887c7fc0581cd58ec68ab5f3951722befa861109' kokoro-onnx==0.6.1 soundfile==0.13.1 pillow cairosvg==2.8.2
base=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1
run_phase kokoro-model 100 1 curl -fL --connect-timeout 15 --retry 1 --max-time 90 "$base/kokoro-v1.0.onnx" -o "$p/models/kokoro-v1.0.onnx"
run_phase voices-model 65 1 curl -fL --connect-timeout 15 --retry 1 --max-time 55 "$base/voices-v1.0.bin" -o "$p/models/voices-v1.0.bin"
(cd "$p/models"; printf '%s\n' 'beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a  kokoro-v1.0.onnx' 'bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d  voices-v1.0.bin' | sha256sum -c -)
