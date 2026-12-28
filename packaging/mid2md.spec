# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onefile do MID2MD (Windows/Mac/Linux).

Uso (na raiz do projeto):
    pip install pyinstaller
    pyinstaller packaging/mid2md.spec

Gera dist/MID2MD (dist/MID2MD.exe no Windows), executável único sem
precisar de Python instalado. O nome pode ser trocado pela variável
de ambiente MID2MD_NAME (o CI usa MID2MD-win/macos/linux).
"""
import os

nome = os.environ.get('MID2MD_NAME', 'MID2MD')
raiz = os.path.dirname(SPECPATH)

a = Analysis(
    [os.path.join(raiz, 'mid2md.py')],
    pathex=[raiz],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=nome,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
