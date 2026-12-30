# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller da GUI Qt do MID2MD (Windows/Linux/macOS, sem console).
Uso: pip install pyinstaller -r requirements-gui.txt  # PySide6<6.10: base de CPU antiga, sem AVX && pyinstaller packaging/mid2md-gui.spec
Gera dist/MID2MD-GUI (.exe no Windows). O mesmo executável roda a CLI
com --cli, que é como a GUI converte em processo separado.
"""
import os
raiz = os.path.dirname(SPECPATH)
a = Analysis([os.path.join(raiz, 'mid2md_gui.py')], pathex=[raiz],
             binaries=[], datas=[], hiddenimports=['mid2md'],
             hookspath=[], runtime_hooks=[], excludes=[], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
          name=os.environ.get('MID2MD_GUI_NAME', 'MID2MD-GUI'),
          debug=False, bootloader_ignore_signals=False, strip=False,
          upx=False, console=False, disable_windowed_traceback=False,
          argv_emulation=False, target_arch=None,
          codesign_identity=None, entitlements_file=None)
