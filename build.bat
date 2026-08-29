@echo off
REM ==========================================================================
REM Compila DeepControl con PyInstaller (Windows).
REM Resultado: dist\DeepControl.exe
REM
REM Nota: el build debe ejecutarse en el mismo sistema donde se usara
REM (PyInstaller no compila de forma cruzada).
REM ==========================================================================
setlocal
cd /d "%~dp0"

if not exist .venv-build (
  echo [build] Creando entorno virtual...
  python -m venv .venv-build
)
call .venv-build\Scripts\activate.bat

echo [build] Instalando dependencias...
python -m pip install --upgrade pip >nul
pip install -r requirements.txt pyinstaller

echo [build] Ejecutando PyInstaller...
pyinstaller --clean --noconfirm deepcontrol.spec

echo.
echo Listo: dist\DeepControl.exe
echo.
echo Acceso directo en el escritorio (opcional):
echo   powershell -Command "$WS = New-Object -ComObject WScript.Shell; $S = $WS.CreateShortcut('%USERPROFILE%\Desktop\DeepControl.lnk'); $S.TargetPath='%CD%\dist\DeepControl.exe'; $S.Save()"

endlocal
