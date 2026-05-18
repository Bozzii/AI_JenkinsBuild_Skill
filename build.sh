#!/bin/bash
# Jenkins Build Script（快速入口，实际逻辑见 app/build.py）
# 用法: ./build.sh <项目名> <分支> [channel] [tag] [spm] [--yes]
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# 参数透传给 Python 脚本
exec python3 "$SCRIPT_DIR/app/build.py" "$@"
