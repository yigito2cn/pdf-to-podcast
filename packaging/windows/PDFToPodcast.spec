# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files


project_root = Path(SPECPATH).resolve().parents[1]
distribution_directory = project_root / "packaging" / "windows" / "dist"
work_directory = project_root / "packaging" / "windows" / "build"

datas = []
binaries = []
hiddenimports = [
    "batch_gemini_tts",
    "merge_existing_tts_audio",
    "podcast_from_pdf",
    "podcast_gui",
    "pipeline.app_paths",
    "pipeline.credentials",
    "pipeline.mp4",
    "pipeline.subtitles",
]
datas.extend(collect_data_files("reportlab"))
datas.append((str(project_root / ".env.example"), "."))

analysis = Analysis(
    [str(project_root / "desktop_entry.py")],
    pathex=[str(project_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=sorted(set(hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(analysis.pure)

gui_executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="PDFToPodcast",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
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
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

COLLECT(
    gui_executable,
    worker_executable,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="PDFToPodcast",
)
