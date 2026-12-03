# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, copy_metadata


project_root = Path(SPECPATH).resolve().parents[1]
distribution_directory = project_root / "packaging" / "macos" / "dist"
work_directory = project_root / "packaging" / "macos" / "build"

hiddenimports = [
    "batch_gemini_tts",
    "keyring.backends.macOS",
    "merge_existing_tts_audio",
    "podcast_from_pdf",
    "podcast_gui",
    "pipeline.app_paths",
    "pipeline.credentials",
    "pipeline.mp4",
    "pipeline.subtitles",
]
datas = collect_data_files("reportlab")
datas.extend(copy_metadata("keyring"))
datas.append((str(project_root / ".env.example"), "."))

analysis = Analysis(
    [str(project_root / "desktop_entry.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="PDFToPodcast",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
worker_executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="PDFToPodcastWorker",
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
collection = COLLECT(
    executable,
    worker_executable,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name="PDFToPodcast",
)
BUNDLE(
    collection,
    name="PDF to Podcast.app",
    icon=None,
    bundle_identifier="com.yigito2cn.pdftopodcast",
    info_plist={
        "CFBundleDisplayName": "PDF to Podcast",
        "NSHumanReadableCopyright": "Copyright (C) 2026 Yigit Ozcan",
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": "True",
    },
)
