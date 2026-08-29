#!/usr/bin/env bash
# ==========================================================================
# Compila DeepControl con PyInstaller (Linux).
# Resultado: dist/DeepControl
#
# Nota: el build debe ejecutarse en el mismo sistema donde se usará
# (PyInstaller no compila de forma cruzada).
# ==========================================================================
set -euo pipefail
cd "$(dirname "$0")"

VENV=".venv-build"

if [ ! -d "$VENV" ]; then
  echo "[build] Creando entorno virtual…"
  python3 -m venv "$VENV"
fi
# shellcheck source=/dev/null
source "$VENV/bin/activate"

echo "[build] Instalando dependencias…"
python -m pip install --upgrade pip >/dev/null
pip install -r requirements.txt pyinstaller

echo "[build] Ejecutando PyInstaller…"
pyinstaller --clean --noconfirm deepcontrol.spec

echo
echo "Listo: dist/DeepControl"
echo
echo "Acceso directo en el escritorio (opcional):"
echo "  ln -s \"$PWD/dist/DeepControl\" ~/Escritorio/DeepControl"
