from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Sequence


WORKER_EXECUTABLE = "PDFToPodcastWorker.exe"
MAC_WORKER_EXECUTABLE = "PDFToPodcastWorker"
PIPELINE_SCRIPTS = {
    "batch_gemini_tts",
    "merge_existing_tts_audio",
    "podcast_from_pdf",
}


def is_packaged() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_project_directory() -> Path:
    if is_packaged():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[1]


def get_application_directory() -> Path:
    if is_packaged():
        return Path(sys.executable).resolve().parent
    return get_project_directory()


def get_data_directory() -> Path:
    if not is_packaged():
        return get_project_directory()
    if sys.platform == "darwin":
        return (
            Path.home()
            / "Library"
            / "Application Support"
            / "PDF to Podcast"
        )
    local_app_data = os.getenv("LOCALAPPDATA")
    if not local_app_data:
        raise RuntimeError("Windows kullanıcı verisi klasörü bulunamadı.")
    return Path(local_app_data) / "PDF to Podcast"


def pipeline_script_command(
    script_name: str,
    arguments: Sequence[str] = (),
) -> list[str]:
    if script_name not in PIPELINE_SCRIPTS:
        raise ValueError(f"Desteklenmeyen pipeline betiği: {script_name}")

    if is_packaged():
        if sys.platform == "darwin":
            worker = get_application_directory() / MAC_WORKER_EXECUTABLE
            if not worker.is_file():
                raise FileNotFoundError(
                    f"Pipeline uygulaması bulunamadı: {worker}"
                )
            return [
                str(worker),
                "--pipeline-script",
                script_name,
                *arguments,
            ]
        worker = get_application_directory() / WORKER_EXECUTABLE
        if not worker.is_file():
            raise FileNotFoundError(f"Pipeline uygulaması bulunamadı: {worker}")
        return [
            str(worker),
            "--pipeline-script",
            script_name,
            *arguments,
        ]

    script = get_project_directory() / f"{script_name}.py"
    return [
        sys.executable,
        str(script),
        *arguments,
    ]
