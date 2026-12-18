from pathlib import Path
import shutil
import sys
import tkinter as tk
from tkinter import filedialog


def default_destination() -> Path:
    if sys.platform == "win32":
        return Path(r"G:\Drive'ım\Podcasts")
    if sys.platform == "darwin":
        cloud_storage = Path.home() / "Library" / "CloudStorage"
        for drive_root in sorted(cloud_storage.glob("GoogleDrive-*")):
            my_drive = drive_root / "My Drive"
            if my_drive.is_dir():
                return my_drive / "Podcasts"
    return Path.home() / "Google Drive" / "Podcasts"


DEFAULT_DESTINATION = default_destination()
SENSITIVE_FILE_NAMES = {
    "credentials.json",
    "token.json",
}
SENSITIVE_FILE_EXTENSIONS = {
    ".key",
    ".pem",
    ".p12",
    ".pfx",
}


def _is_sensitive_file(file: Path) -> bool:
    name = file.name.lower()
    return (
        name == ".env"
        or name.startswith(".env.")
        or name in SENSITIVE_FILE_NAMES
        or file.suffix.lower() in SENSITIVE_FILE_EXTENSIONS
    )


def copy_output_to_cloud(
    source_dir: Path,
    destination_dir: Path,
    *,
    target_relative_path: Path | None = None,
    file_prefix: str | None = None,
) -> Path | None:
    if not source_dir.exists():
        raise FileNotFoundError(
            f"Kaynak klasör bulunamadı: {source_dir}"
        )

    if not source_dir.is_dir():
        raise NotADirectoryError(
            f"Kaynak yol bir klasör değil: {source_dir}"
        )

    source_root = source_dir.resolve()
    destination_root = destination_dir.resolve()
    try:
        destination_root.relative_to(source_root)
    except ValueError:
        pass
    else:
        raise ValueError(
            "Hedef klasör kaynak klasörün içinde olamaz."
        )

    files = sorted(
        file
        for file in source_dir.rglob("*")
        if (
            file.is_file()
            and not _is_sensitive_file(file)
            and (
                file_prefix is None
                or file.name.startswith(f"{file_prefix}_")
            )
        )
    )
    if not files:
        print("Kopyalanacak dosya bulunamadı.")
        return None

    destination_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    if target_relative_path is None:
        folder_name = source_dir.name or "podcast_output"
        target_directory = destination_dir / folder_name
        counter = 1
        while target_directory.exists():
            target_directory = destination_dir / f"{folder_name}_{counter}"
            counter += 1
    else:
        if target_relative_path.is_absolute() or any(
            part in {".", ".."} for part in target_relative_path.parts
        ):
            raise ValueError("Bulut hedef yolu göreli ve güvenli olmalıdır.")
        target_directory = destination_dir / target_relative_path

    target_directory.mkdir(parents=True, exist_ok=True)
    for file in files:
        target = target_directory / file.relative_to(source_dir)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, target)
        print(f"Kopyalandı: {file} -> {target}")

    print()
    print(f"İşlem tamamlandı. Toplam {len(files)} dosya kopyalandı.")
    resolved_target_directory = target_directory.resolve()
    print(f"Hedef klasör: {resolved_target_directory}")
    return resolved_target_directory


def select_directories() -> tuple[Path, Path]:
    root = tk.Tk()
    root.withdraw()

    source_directory = filedialog.askdirectory(
        parent=root,
        initialdir=str(Path.cwd()),
        title="Kopyalanacak dosyaların bulunduğu klasörü seçin",
        mustexist=True,
    )

    if not source_directory:
        root.destroy()
        raise SystemExit(
            "Kaynak klasör seçilmedi. İşlem iptal edildi."
        )

    default_dest = DEFAULT_DESTINATION
    while (
        not default_dest.is_dir()
        and default_dest.parent != default_dest
    ):
        default_dest = default_dest.parent
    if not default_dest.is_dir():
        default_dest = Path.cwd()

    destination_directory = filedialog.askdirectory(
        parent=root,
        initialdir=str(default_dest),
        title="Dosyaların kopyalanacağı hedef klasörü seçin",
        mustexist=False,
    )

    root.destroy()

    if not destination_directory:
        raise SystemExit(
            "Hedef klasör seçilmedi. İşlem iptal edildi."
        )

    return (
        Path(source_directory),
        Path(destination_directory),
    )


def main() -> None:
    if len(sys.argv) == 1:
        source_dir, destination_dir = select_directories()

    elif len(sys.argv) == 3:
        source_dir = Path(sys.argv[1])
        destination_dir = Path(sys.argv[2])

    else:
        print(
            "Kullanım:\n"
            "  python copy_output_to_cloud.py\n\n"
            "veya:\n"
            "  python copy_output_to_cloud.py "
            '"<kaynak_klasör>" "<hedef_klasör>"'
        )
        raise SystemExit(1)

    print()
    print(f"Kaynak klasör: {source_dir.resolve()}")
    print(f"Hedef klasör: {destination_dir.resolve()}")
    print()

    copy_output_to_cloud(
        source_dir=source_dir,
        destination_dir=destination_dir,
    )


if __name__ == "__main__":
    try:
        main()

    except KeyboardInterrupt:
        print()
        print("İşlem kullanıcı tarafından iptal edildi.")
        raise SystemExit(1)

    except Exception as error:
        print()
        print("Kopyalama sırasında hata oluştu:")
        print(type(error).__name__)
        print(error)
        raise SystemExit(1)