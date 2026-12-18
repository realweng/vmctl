#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
bash "$here/test-screenshot.sh"
python3 "$here/test-helpers.py"
