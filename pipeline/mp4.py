from __future__ import annotations

import subprocess
from pathlib import Path

from pipeline.subtitles import audio_duration_seconds


def create_audio_mp4(
    audio_file: Path,
    output_file: Path | None = None,
) -> Path:
    if not audio_file.is_file():
        raise FileNotFoundError(f"Ses dosyası bulunamadı: {audio_file}")
    if audio_file.suffix.lower() not in {".mp3", ".wav"}:
        raise ValueError(f"MP4'e aktarılamayan ses biçimi: {audio_file}")

    duration = audio_duration_seconds(audio_file)
    subtitle_file = audio_file.with_suffix(".srt")
    output_file = output_file or audio_file.with_suffix(".mp4")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = output_file.with_name(
        f".{output_file.stem}.tmp{output_file.suffix}"
    )

    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=1280x720:r=24",
        "-i",
        str(audio_file),
    ]
    if subtitle_file.is_file():
        command.extend(("-i", str(subtitle_file)))

    command.extend(
        (
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
        )
    )
    if subtitle_file.is_file():
        command.extend(("-map", "2:s:0"))

    command.extend(
        (
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-tune",
            "stillimage",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        )
    )
    if subtitle_file.is_file():
        command.extend(
            (
                "-c:s",
                "mov_text",
                "-disposition:s:0",
                "default",
                "-metadata:s:s:0",
                "language=tur",
            )
        )
    command.extend(
        (
            "-t",
            f"{duration:.3f}",
            "-movflags",
            "+faststart",
            str(temporary_file),
        )
    )

    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"MP4 oluşturulamadı ({audio_file.name}): "
                f"{completed.stderr.strip()}"
            )
        temporary_file.replace(output_file)
    finally:
        temporary_file.unlink(missing_ok=True)

    return output_file


def create_audio_mp3_from_mp4(
    video_file: Path,
    output_file: Path | None = None,
) -> Path:
    if not video_file.is_file():
        raise FileNotFoundError(f"MP4 bulunamadı: {video_file}")
    if video_file.suffix.lower() != ".mp4":
        raise ValueError(f"MP3'e aktarılamayan biçim: {video_file}")

    output_file = output_file or video_file.with_suffix(".mp3")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = output_file.with_name(
        f".{output_file.stem}.tmp{output_file.suffix}"
    )
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(video_file),
        "-map",
        "0:a:0",
        "-vn",
        "-codec:a",
        "libmp3lame",
        "-q:a",
        "2",
        str(temporary_file),
    ]

    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"MP3 oluşturulamadı ({video_file.name}): "
                f"{completed.stderr.strip()}"
            )
        temporary_file.replace(output_file)
    finally:
        temporary_file.unlink(missing_ok=True)

    return output_file
