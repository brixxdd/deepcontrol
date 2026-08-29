# -*- mode: python ; coding: utf-8 -*-
"""Spec de PyInstaller para DeepControl (onefile).

Empaqueta main.py + la carpeta web/ + los datos de eel (eel.js se carga
con importlib.resources). No se incluye data.json del usuario, por lo que
la API Key de quien compile NUNCA viaja en el ejecutable: en cada máquina
se pide en la primera ejecución.
"""

from PyInstaller.utils.hooks import collect_data_files

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    # Frontend (web/) + datos del paquete eel (incluye eel.js).
    datas=[('web', 'web')] + collect_data_files('eel'),
    hiddenimports=[
        'bottle',
        'bottle_websocket',
        'gevent',
        'geventwebsocket',
        'gevent.pywsgi',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # La app no usa tkinter (el módulo ui.py de la versión Tkinter quedó
    # sin usar) ni otros GUI; se excluyen para reducir el binario.
    excludes=['tkinter', 'matplotlib', 'PyQt5', 'PyQt6', 'PySide6'],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='DeepControl',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,              # sin ventana de terminal (GUI)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
