from __future__ import annotations

import os
import sys
from pathlib import Path

from pipeline.app_paths import (
    PIPELINE_SCRIPTS,
    get_application_directory,
    get_project_directory,
    is_packaged,
)


def _prepare_packaged_environment() -> None:
    if not is_packaged():
        return
    application_directory = get_application_directory()
    media_directories = [application_directory]
    if sys.platform == "darwin":
        media_directories.extend(
            path
            for path in (Path("/opt/homebrew/bin"), Path("/usr/local/bin"))
            if path.is_dir()
        )
    else:
        local_app_data = os.getenv("LOCALAPPDATA")
        if local_app_data:
            winget_packages = (
                Path(local_app_data)
                / "Microsoft"
                / "WinGet"
                / "Packages"
            )
            for package_directory in winget_packages.glob(
                "Gyan.FFmpeg.Shared_*"
            ):
                media_directories.extend(
                    binary.parent
                    for binary in package_directory.rglob("ffmpeg.exe")
                    if (binary.parent / "ffprobe.exe").is_file()
                )
    os.environ["PATH"] = (
        os.pathsep.join(str(path) for path in media_directories)
        + os.pathsep
        + os.environ.get("PATH", "")
    )
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")


def _load_default_settings() -> None:
    if not is_packaged():
        return
    from dotenv import dotenv_values

    defaults_file = get_project_directory() / ".env.example"
    if not defaults_file.is_file():
        return
    for key, value in dotenv_values(defaults_file).items():
        if value and key not in os.environ:
            os.environ[key] = value


def _load_saved_api_keys() -> None:
    if not is_packaged():
        return
    from pipeline.credentials import credentials_file_path, load_api_keys

    if os.name == "nt" and not credentials_file_path().is_file():
        return
    for key, value in load_api_keys().items():
        if value:
            os.environ[key] = value


def _enable_trace_dump() -> None:
    seconds = os.getenv("PDF_TO_PODCAST_TRACE_SECONDS")
    if seconds and seconds.isdigit() and sys.stderr is not None:
        import faulthandler

        faulthandler.dump_traceback_later(int(seconds), repeat=True)


def main() -> int:
    _enable_trace_dump()
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(line_buffering=True)
    _prepare_packaged_environment()
    arguments = sys.argv[1:]

    if len(arguments) == 2 and arguments[0] == "--store-credentials":
        from pipeline.credentials import import_api_keys_file

        import_api_keys_file(Path(arguments[1]))
        print("API anahtarları bu Windows kullanıcısı için güvenli kaydedildi.")
        return 0

    if len(arguments) >= 2 and arguments[0] == "--pipeline-script":
        script_name = arguments[1]
        if script_name not in PIPELINE_SCRIPTS:
            raise ValueError(f"Desteklenmeyen pipeline betiği: {script_name}")
        _load_default_settings()
        _load_saved_api_keys()
        sys.argv = [sys.argv[0], *arguments[2:]]
        from importlib import import_module

        pipeline_module = import_module(script_name)
        pipeline_module.main()
        return 0

    if arguments:
        raise ValueError("Uygulama komut satırı bağımsız değişkenlerini tanımadı.")

    _load_saved_api_keys()
    from podcast_gui import main as gui_main

    gui_main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
