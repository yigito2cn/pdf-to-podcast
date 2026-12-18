from pathlib import Path
import re


def book_name(pdf_file: str | Path) -> str:
    name = re.sub(r"[^\w-]+", "_", Path(pdf_file).stem, flags=re.UNICODE)
    name = name.strip("_")
    if not name:
        name = "document"
    if name.upper() in {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }:
        name = f"_{name}"
    return name


def output_prefix(pdf_file: str | Path, start_page: int, end_page: int) -> str:
    return f"{book_name(pdf_file)}_{start_page}-{end_page}"
