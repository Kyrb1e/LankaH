#!/bin/bash
# Membuat "LankaH - Chess Trainer.app". Jalankan di Mac:  bash build_app.command
set -e
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "Pasang Python 3 dulu (python.org)."; exit 1; }
python3 -m venv .venv
source .venv/bin/activate
pip install pyinstaller PySide6 chess zstandard
EXTRA=()
for d in coach voice; do [ -d "$d" ] && EXTRA+=(--add-data "$d:$d"); done
[ -d coach ] || echo "PERINGATAN: folder coach/ tidak ada."
chmod +x engine/stockfish
pyinstaller --noconfirm --clean --windowed --onedir \
  --name "LankaH - Chess Trainer" \
  --icon icon.icns \
  --osx-bundle-identifier com.lankeshwara.repstrainer \
  --add-data "openings.json:." \
  --add-data "puzzles.db:." \
  --add-data "engine/Copying.txt:engine" \
  --add-binary "engine/stockfish:engine" \
  ${EXTRA[@]+"${EXTRA[@]}"} \
  lankeshwara_reps.py
echo "Selesai: dist/LankaH - Chess Trainer.app"
