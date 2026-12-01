#!/bin/bash
# Ručná aktualizácia údajov z www.kocovce.sk a zverejnenie stránky.
set -euo pipefail
cd "$(dirname "$0")"
git pull -q
python3 build.py
git add index.html data.json
if git diff --cached --quiet; then
  echo "Bez zmien – stránka je aktuálna."
else
  git commit -qm "Aktualizácia údajov $(date +%F)"
  git push -q
  echo "Hotovo – nové údaje budú online o 1–2 minúty: https://nekris1.github.io/kocovce-kontakty/"
fi
