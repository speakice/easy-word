#!/usr/bin/env bash
# 准备 MeloTTS ONNX 生成环境（一次性）。
# 依赖：Python 3.10、ffmpeg、curl；有 uv 时用 uv，没有就用 python3.10 -m venv。
set -euo pipefail

VENV=${VENV:-/tmp/melo-tts-venv}
MODEL_DIR=${MODEL_DIR:-/tmp/vits-melo-tts-zh_en}
MODEL_TAR=${MODEL_TAR:-/tmp/vits-melo-tts-zh_en.tar.bz2}
MODEL_URL="https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-melo-tts-zh_en.tar.bz2"
MODEL_SHA256="e58351ed7149f290a54534538badd4077cdbe6fddc964b24d0bee870415d1514"

command -v ffmpeg >/dev/null || { echo "缺少 ffmpeg，请先安装" >&2; exit 1; }

if command -v uv >/dev/null 2>&1; then
  uv venv --python 3.10 "$VENV"
  uv pip install --python "$VENV/bin/python" \
    sherpa-onnx==2.0.3 numpy==1.26.4 soundfile==0.14.0 pypinyin==0.50.0
else
  python3.10 -m venv "$VENV"
  "$VENV/bin/pip" install -U pip
  "$VENV/bin/pip" install \
    sherpa-onnx==2.0.3 numpy==1.26.4 soundfile==0.14.0 pypinyin==0.50.0
fi

if [ ! -d "$MODEL_DIR" ]; then
  echo "下载 MeloTTS 中文 ONNX 模型（约 160 MB）..."
  curl -L --retry 2 -o "$MODEL_TAR" "$MODEL_URL"
  python3 - "$MODEL_TAR" "$MODEL_DIR" <<'PY'
import sys, tarfile
archive, target = sys.argv[1], sys.argv[2]
with tarfile.open(archive, "r:bz2") as tar:
    tar.extractall(target.rsplit("/", 1)[0] or ".")
print("已解压到", target)
PY
fi

ACTUAL=$(sha256sum "$MODEL_TAR" | awk '{print $1}')
if [ "$ACTUAL" != "$MODEL_SHA256" ]; then
  echo "模型校验和不一致：$ACTUAL（期望 $MODEL_SHA256）" >&2
  exit 1
fi

echo
echo "环境就绪："
echo "  VENV=$VENV"
echo "  MODEL_DIR=$MODEL_DIR"
echo
echo "生成样音："
echo "  $VENV/bin/python tools/generate_char_audio.py --only \"一二人好大女绿去单善\" --out /tmp/audio-sample"
echo "生成 3500 字："
echo "  $VENV/bin/python tools/generate_char_audio.py --resume"
