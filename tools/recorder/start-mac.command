#!/bin/bash
# easy-word 真人单字录音工具 · macOS 启动脚本
# 双击本文件即可。只会在终端打印本机地址，不会自动打开浏览器。
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
  echo "没有找到 python3。请先安装 Xcode 命令行工具：xcode-select --install"
  echo "然后重新双击本文件。"
  read -r -p "按回车退出..."
  exit 1
fi

PORT=8765
while lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; do
  PORT=$((PORT + 1))
done

echo ""
echo "=============================================="
echo "  录音工具已启动，请在浏览器打开："
echo ""
echo "      http://localhost:${PORT}/"
echo ""
echo "  录完请回到这个终端窗口按 Control + C 停止。"
echo "=============================================="
echo ""
exec python3 -m http.server "$PORT" --bind 127.0.0.1
