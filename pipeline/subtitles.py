from __future__ import annotations

import math
import os
import re
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


@dataclass(frozen=True)
class SubtitleSegment:
    text: str
    duration_seconds: float
    silence_after_seconds: float = 0.0


def audio_duration_seconds(audio_file: Path) -> float:
    if audio_file.suffix.lower() == ".wav":
        with wave.open(str(audio_file), "rb") as wav_file:
            sample_rate = wav_file.getframerate()
            if sample_rate <= 0:
                raise ValueError(f"WAV örnekleme hızı geçersiz: {audio_file}")
            duration = wav_file.getnframes() / sample_rate
    else:
        completed = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_file),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"Ses süresi okunamadı ({audio_file.name}): "
                f"{completed.stderr.strip()}"
            )
        try:
            duration = float(completed.stdout.strip())
        except ValueError as error:
            raise RuntimeError(
                f"ffprobe geçerli ses süresi döndürmedi: {audio_file}"
            ) from error

    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Ses süresi geçersiz: {audio_file}")
    return duration


def write_chunk_subtitles(
    *,
    audio_files: Sequence[Path],
    text_directory: Path,
    subtitle_file: Path,
    silence_after_ms: int = 0,
    reference_audio_file: Path | None = None,
) -> None:
    if not audio_files:
        raise ValueError("Altyazı için ses parçası bulunamadı.")
    if silence_after_ms < 0:
        raise ValueError("Altyazı sessizlik süresi negatif olamaz.")

    segments = []
    for index, audio_file in enumerate(audio_files):
        text_file = text_directory / f"{audio_file.stem}.txt"
        if not text_file.is_file():
            raise FileNotFoundError(
                f"Ses parçasının kaynak metni bulunamadı: {text_file}"
            )
        segments.append(
            SubtitleSegment(
                text=text_file.read_text(encoding="utf-8-sig").strip(),
                duration_seconds=audio_duration_seconds(audio_file),
                silence_after_seconds=(
                    silence_after_ms / 1000
                    if index < len(audio_files) - 1
                    else 0
                ),
            )
        )
    write_srt(
        segments,
        subtitle_file,
        reference_audio_file=reference_audio_file,
    )


def _caption_parts(text: str, *, max_words: int, max_characters: int) -> list[str]:
    captions = []
    words = []
    current_length = 0

    for word in text.split():
        proposed_length = current_length + len(word) + (1 if words else 0)
        if words and (
            len(words) >= max_words or proposed_length > max_characters
        ):
            captions.append(" ".join(words))
            words = []
            current_length = 0

        words.append(word)
        current_length += len(word) + (1 if len(words) > 1 else 0)
        if re.search(r"[.!?…][\"”’')\]]*$", word):
            captions.append(" ".join(words))
            words = []
            current_length = 0

    if words:
        captions.append(" ".join(words))
    return captions


def _wrap_caption(text: str, *, line_width: int = 42) -> str:
    lines = []
    current_line = ""
    for word in text.split():
        candidate = f"{current_line} {word}".strip()
        if current_line and len(candidate) > line_width:
            lines.append(current_line)
            current_line = word
        else:
            current_line = candidate
    if current_line:
        lines.append(current_line)
    return "\n".join(lines)


def _format_timestamp(seconds: float) -> str:
    milliseconds_total = round(seconds * 1000)
    hours, remainder = divmod(milliseconds_total, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return (
        f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},"
        f"{milliseconds:03d}"
    )


def _detect_silence_centers(audio_file: Path) -> list[float]:
    if not audio_file.is_file():
        raise FileNotFoundError(f"Altyazı referans sesi bulunamadı: {audio_file}")

    completed = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(audio_file),
            "-af",
            "silencedetect=noise=-35dB:d=0.12",
            "-f",
            "null",
            os.devnull,
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"Ses durakları analiz edilemedi ({audio_file.name}): "
            f"{completed.stderr.strip()}"
        )

    starts = re.finditer(
        r"silence_start:\s*(-?\d+(?:\.\d+)?)",
        completed.stderr,
    )
    ends = re.finditer(
        r"silence_end:\s*(-?\d+(?:\.\d+)?)",
        completed.stderr,
    )
    start_values = [float(match.group(1)) for match in starts]
    end_values = [float(match.group(1)) for match in ends]
    return [
        (start + end) / 2
        for start, end in zip(start_values, end_values)
        if end > start
    ]


def _caption_timing_weight(caption: str) -> float:
    vowels = set("aeıioöuü")
    syllables = sum(
        max(1, sum(character.lower()[:1] in vowels for character in word))
        for word in re.findall(r"\w+", caption, flags=re.UNICODE)
    )
    punctuation_weight = (
        1.25 if re.search(r"[.!?…][\"”’')\]]*$", caption) else 0
    ) + 0.5 * len(re.findall(r"[,;:]", caption))
    return max(1.0, syllables + punctuation_weight)


def _align_caption_boundaries(
    *,
    estimated_boundaries: list[float],
    silence_centers: Sequence[float],
    segment_start: float,
    segment_end: float,
    caption_count: int,
) -> list[float]:
    if not estimated_boundaries or not silence_centers:
        return estimated_boundaries

    segment_duration = segment_end - segment_start
    min_cue_duration = min(0.35, segment_duration / (caption_count * 2))
    available_centers = [
        center
        for center in silence_centers
        if segment_start < center < segment_end
    ]
    aligned = []
    previous = segment_start

    for index, estimated in enumerate(estimated_boundaries):
        remaining_cues = caption_count - index - 1
        lower_bound = previous + min_cue_duration
        upper_bound = segment_end - min_cue_duration * remaining_cues
        candidates = [
            center
            for center in available_centers
            if lower_bound <= center <= upper_bound
            and abs(center - estimated) <= 1.75
        ]
        if candidates:
            selected = min(candidates, key=lambda center: abs(center - estimated))
            available_centers.remove(selected)
            boundary = selected
        else:
            boundary = min(max(estimated, lower_bound), upper_bound)
        aligned.append(boundary)
        previous = boundary

    return aligned


def write_srt(
    segments: Sequence[SubtitleSegment],
    subtitle_file: Path,
    *,
    max_words: int = 10,
    max_characters: int = 84,
    reference_audio_file: Path | None = None,
) -> None:
    if not segments:
        raise ValueError("Altyazı oluşturmak için metin-ses parçası yok.")
    if max_words < 1 or max_characters < 1:
        raise ValueError("Altyazı parça sınırları pozitif olmalıdır.")

    silence_centers = (
        _detect_silence_centers(reference_audio_file)
        if reference_audio_file is not None
        else []
    )
    blocks = []
    cue_number = 1
    cursor = 0.0
    for segment in segments:
        if not segment.text.strip():
            raise ValueError("Altyazı metin parçası boş olamaz.")
        if (
            not math.isfinite(segment.duration_seconds)
            or segment.duration_seconds <= 0
        ):
            raise ValueError("Altyazı ses süresi pozitif ve sonlu olmalıdır.")
        if (
            not math.isfinite(segment.silence_after_seconds)
            or segment.silence_after_seconds < 0
        ):
            raise ValueError("Altyazı sessizlik süresi geçersiz.")

        captions = _caption_parts(
            segment.text,
            max_words=max_words,
            max_characters=max_characters,
        )
        weights = [_caption_timing_weight(caption) for caption in captions]
        total_weight = sum(weights)
        segment_end = cursor + segment.duration_seconds
        estimated_boundaries = []
        elapsed_weight = 0.0
        for weight in weights[:-1]:
            elapsed_weight += weight
            estimated_boundaries.append(
                cursor + segment.duration_seconds * elapsed_weight / total_weight
            )
        boundaries = _align_caption_boundaries(
            estimated_boundaries=estimated_boundaries,
            silence_centers=silence_centers,
            segment_start=cursor,
            segment_end=segment_end,
            caption_count=len(captions),
        )
        cue_starts = [cursor, *boundaries]
        cue_ends = [*boundaries, segment_end]
        for caption, start, end in zip(captions, cue_starts, cue_ends):
            blocks.append(
                f"{cue_number}\n"
                f"{_format_timestamp(start)} --> "
                f"{_format_timestamp(end)}\n"
                f"{_wrap_caption(caption)}"
            )
            cue_number += 1

        cursor += segment.duration_seconds + segment.silence_after_seconds

    subtitle_file.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = subtitle_file.with_suffix(
        subtitle_file.suffix + ".tmp"
    )
    temporary_file.write_text(
        "\n\n".join(blocks) + "\n",
        encoding="utf-8",
    )
    temporary_file.replace(subtitle_file)
