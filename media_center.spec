# -*- mode: python ; coding: utf-8 -*-
# media_center.spec — Fichier de build PyInstaller pour Media Center
#
# Usage :
#   pip install pyinstaller
#   pyinstaller media_center.spec
#
# L'EXE final se trouve dans : dist/MediaCenter.exe

import sys
from pathlib import Path

block_cipher = None

a = Analysis(
    ['main.py'],
    pathex=[str(Path('.').resolve())],
    binaries=[],
    datas=[
        # Embarquer le dossier styles dans l'EXE
        ('styles', 'styles'),
    ],
    hiddenimports=[
        # PyQt6
        'PyQt6',
        'PyQt6.QtCore',
        'PyQt6.QtWidgets',
        'PyQt6.QtGui',
        'PyQt6.sip',
        # python-vlc
        'vlc',
        # natsort
        'natsort',
        'natsort.natsort',
        # Modules internes
        'database',
        'scanner',
        'player',
        'ui',
        'ui.main_window',
        'ui.series_view',
        'ui.series_detail',
        'ui.movies_view',
        'ui.movie_collection',
        'ui.continue_view',
        'ui.settings_view',
        'ui.widgets',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Exclure ce qu'on n'utilise pas pour réduire la taille
        'tkinter',
        'matplotlib',
        'numpy',
        'scipy',
        'PIL',
        'test',
        'unittest',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='MediaCenter',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,          # Compression UPX (réduit la taille, optionnel)
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,     # Pas de fenêtre console (mode GUI pur)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # Icône (décommentez et placez une icône .ico si vous en avez une)
    # icon='icon.ico',
)
