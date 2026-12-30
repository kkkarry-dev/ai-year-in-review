#!/bin/zsh
# Finder's PATH can omit Homebrew and Python.org installations.
SCRIPT_DIR="${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if command -v python3 >/dev/null; then
    python3 -X utf8 "$SCRIPT_DIR/scripts/start.py"
    result=$?
else
    echo "需要 Python 3.9 或更新版本，请从 https://www.python.org/downloads/macos/ 安装。"
    result=2
fi
read -r "?按回车键结束。"
exit "$result"
