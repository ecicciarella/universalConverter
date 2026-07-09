#!/usr/bin/env bash
# Build UniversalPDFConverter.app on macOS.
# Usage: ./build_macos.sh   (run on a Mac, from the project root)
set -euo pipefail

if [[ "$(uname)" != "Darwin" ]]; then
    echo "Errore: questo script va eseguito su macOS." >&2
    exit 1
fi

python3 -m venv .venv-build
source .venv-build/bin/activate
pip install --upgrade pip
pip install -r requirements.txt pyinstaller

pyinstaller universalConverter.spec --noconfirm

echo
echo "Build completata: dist/UniversalPDFConverter.app"
echo "Per distribuirla: comprimi la .app in uno zip oppure crea un dmg."
