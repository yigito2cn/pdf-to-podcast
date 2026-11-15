from __future__ import annotations

import os
import re
from pathlib import Path

from dotenv import load_dotenv


PRESERVE_API_KEYS_ENV = "PDF_TO_PODCAST_PRESERVE_API_KEYS"


def load_project_environment(dotenv_path: Path | None = None) -> bool:
    preserve_api_keys = os.getenv(PRESERVE_API_KEYS_ENV) == "1"
    return load_dotenv(
        dotenv_path=dotenv_path,
        override=not preserve_api_keys,
    )


def update_dotenv_value(dotenv_path: Path, key: str, value: str) -> None:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
        raise ValueError(f"Geçersiz ortam değişkeni adı: {key}")
    if "\n" in value or "\r" in value:
        raise ValueError("Ortam değişkeni değeri yeni satır içeremez.")

    content = (
        dotenv_path.read_text(encoding="utf-8")
        if dotenv_path.exists()
        else ""
    )
    newline = "\r\n" if "\r\n" in content else "\n"
    lines = content.splitlines()
    assignment = f"{key}={value}"
    pattern = re.compile(rf"^\s*{re.escape(key)}\s*=")
    replaced = False

    for index, line in enumerate(lines):
        if pattern.match(line):
            lines[index] = assignment
            replaced = True
            break

    if not replaced:
        lines.append(assignment)

    updated = newline.join(lines) + newline
    dotenv_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = dotenv_path.with_suffix(dotenv_path.suffix + ".tmp")
    temporary_file.write_text(updated, encoding="utf-8", newline="")
    temporary_file.replace(dotenv_path)
