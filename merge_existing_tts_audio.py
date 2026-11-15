import argparse
import json
import re
import subprocess
import tempfile
import wave
from pathlib import Path

from pipeline.subtitles import SubtitleSegment, write_srt


PROJECT_DIR = Path(__file__).resolve().parent

DEFAULT_TEXT_DIR = PROJECT_DIR / "tts_partial_chunks"
DEFAULT_AUDIO_DIR = PROJECT_DIR / "tts_partial_audio"

DEFAULT_OUTPUT_AUDIO = (
    PROJECT_DIR / "podcast_partial_available.wav"
)

DEFAULT_OUTPUT_TEXT = (
    PROJECT_DIR / "podcast_partial_available.txt"
)

DEFAULT_REPORT_FILE = (
    PROJECT_DIR / "podcast_partial_available_report.json"
)

CHANNELS = 1
SAMPLE_WIDTH = 2
SAMPLE_RATE = 24000


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Başarıyla oluşturulmuş TTS WAV dosyalarını "
            "sıralı şekilde birleştirir."
        )
    )

    parser.add_argument(
        "--text-dir",
        type=Path,
        default=DEFAULT_TEXT_DIR,
        help="TTS metin chunk klasörü.",
    )

    parser.add_argument(
        "--audio-dir",
        type=Path,
        default=DEFAULT_AUDIO_DIR,
        help="Gemini tarafından oluşturulmuş WAV chunk klasörü.",
    )

    parser.add_argument(
        "--edge-audio-dir",
        type=Path,
        default=None,
        help="Edge TTS tarafından oluşturulmuş MP3 chunk klasörü.",
    )

    parser.add_argument(
        "--edge-start-chunk",
        type=int,
        default=None,
        help="Bu chunk'tan itibaren Edge MP3 dosyalarını kullan.",
    )

    parser.add_argument(
        "--output-audio",
        type=Path,
        default=DEFAULT_OUTPUT_AUDIO,
        help="Birleştirilmiş WAV dosyasının yolu.",
    )

    parser.add_argument(
        "--output-text",
        type=Path,
        default=DEFAULT_OUTPUT_TEXT,
        help="Seslendirilen metnin birleştirilmiş çıktısı.",
    )

    parser.add_argument(
        "--report",
        type=Path,
        default=DEFAULT_REPORT_FILE,
        help="JSON rapor dosyasının yolu.",
    )

    parser.add_argument(
        "--silence-ms",
        type=int,
        default=700,
        help=(
            "Sağlayıcı değişimindeki sessizlik. "
            "Varsayılan: 700 ms"
        ),
    )

    return parser.parse_args()


def get_chunk_number(file_path: Path) -> int:
    """Dosya adındaki dört basamaklı chunk numarasını döndürür."""

    match = re.search(
        r"tts_chunk_(\d+)",
        file_path.stem,
    )

    if not match:
        raise ValueError(
            f"Chunk numarası okunamadı: {file_path.name}"
        )

    return int(match.group(1))


def inspect_wav(file_path: Path) -> dict:
    """WAV dosyasını doğrular ve teknik bilgilerini döndürür."""

    if not file_path.exists():
        raise FileNotFoundError(
            f"WAV dosyası bulunamadı: {file_path}"
        )

    if file_path.stat().st_size <= 44:
        raise ValueError(
            f"WAV dosyası boş veya geçersiz: {file_path}"
        )

    with wave.open(str(file_path), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_width = wav_file.getsampwidth()
        sample_rate = wav_file.getframerate()
        frame_count = wav_file.getnframes()

    duration_seconds = frame_count / sample_rate

    if channels != CHANNELS:
        raise ValueError(
            f"{file_path.name}: Beklenmeyen kanal sayısı "
            f"({channels})."
        )

    if sample_width != SAMPLE_WIDTH:
        raise ValueError(
            f"{file_path.name}: Beklenmeyen sample width "
            f"({sample_width})."
        )

    if sample_rate != SAMPLE_RATE:
        raise ValueError(
            f"{file_path.name}: Beklenmeyen örnekleme hızı "
            f"({sample_rate})."
        )

    if frame_count <= 0:
        raise ValueError(
            f"{file_path.name}: Ses karesi bulunamadı."
        )

    return {
        "channels": channels,
        "sample_width": sample_width,
        "sample_rate": sample_rate,
        "frame_count": frame_count,
        "duration_seconds": round(duration_seconds, 3),
        "file_size_bytes": file_path.stat().st_size,
    }


def decode_mp3_to_wav(mp3_file: Path, wav_file: Path) -> None:
    """MP3 chunk'ını birleştiricide kullanılan WAV biçimine dönüştürür."""

    completed = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(mp3_file),
            "-ac",
            str(CHANNELS),
            "-ar",
            str(SAMPLE_RATE),
            "-c:a",
            "pcm_s16le",
            str(wav_file),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"MP3 WAV dönüşümü başarısız ({mp3_file.name}): "
            f"{completed.stderr.strip()}"
        )


def create_silence(duration_ms: int) -> bytes:
    """24 kHz mono 16-bit PCM sessizlik üretir."""

    frame_count = int(
        SAMPLE_RATE * duration_ms / 1000
    )

    bytes_per_frame = CHANNELS * SAMPLE_WIDTH

    return b"\x00" * (frame_count * bytes_per_frame)


def format_timestamp(frame_count: int) -> str:
    """Ses karesi konumunu SS:DD:SS.mmm biçimine dönüştürür."""

    total_milliseconds = round(
        frame_count * 1000 / SAMPLE_RATE
    )
    hours, remaining_milliseconds = divmod(
        total_milliseconds,
        3_600_000,
    )
    minutes, remaining_milliseconds = divmod(
        remaining_milliseconds,
        60_000,
    )
    seconds, milliseconds = divmod(
        remaining_milliseconds,
        1000,
    )

    return (
        f"{hours:02d}:{minutes:02d}:{seconds:02d}."
        f"{milliseconds:03d}"
    )


def build_timed_text(
    completed_pairs: list[dict],
    silence_ms: int,
) -> str:
    """Metinleri birleşik sesteki bitiş zamanlarıyla birleştirir."""

    silence_frames = int(SAMPLE_RATE * silence_ms / 1000)
    elapsed_frames = 0
    sections = []

    for index, pair in enumerate(completed_pairs):
        elapsed_frames += pair["audio"]["frame_count"]

        end_seconds = elapsed_frames / SAMPLE_RATE
        end_timestamp = format_timestamp(elapsed_frames)

        pair["end_seconds"] = round(end_seconds, 3)
        pair["end_timestamp"] = end_timestamp

        sections.append(
            f"{pair['text']}\n\n"
            f"[Ses bitişi: {end_timestamp}]"
        )

        if (
            index < len(completed_pairs) - 1
            and pair["provider"]
            != completed_pairs[index + 1]["provider"]
        ):
            elapsed_frames += silence_frames

    return "\n\n".join(sections).strip()


def collect_completed_pairs(
    text_directory: Path,
    audio_directory: Path,
    *,
    edge_audio_directory: Path | None = None,
    edge_start_chunk: int | None = None,
    decoded_audio_directory: Path | None = None,
) -> list[dict]:
    """
    Geçerli WAV dosyalarını karşılık gelen metinlerle eşleştirir.

    İlk eksik chunk görüldüğünde durur. Böylece podcast metni
    sıralı ve kesintisiz kalır.
    """

    audio_files = sorted(
        audio_directory.glob("tts_chunk_*.wav"),
        key=get_chunk_number,
    )

    audio_by_number = {
        get_chunk_number(file_path): file_path
        for file_path in audio_files
    }
    edge_audio_by_number = {}
    if edge_audio_directory is not None:
        edge_audio_by_number = {
            get_chunk_number(file_path): file_path
            for file_path in edge_audio_directory.glob(
                "tts_chunk_*.mp3"
            )
        }
    if not audio_by_number and not edge_audio_by_number:
        raise FileNotFoundError(
            "Birleştirilecek WAV veya MP3 chunk bulunamadı."
        )

    completed_pairs = []
    expected_chunk = 1

    while True:
        use_edge = (
            edge_start_chunk is not None
            and expected_chunk >= edge_start_chunk
        )
        if use_edge:
            audio_file = edge_audio_by_number.get(expected_chunk)
            if audio_file is None:
                break
            provider = "edge_tts"
        else:
            audio_file = audio_by_number.get(expected_chunk)
            if audio_file is None:
                break
            provider = "gemini_tts"

        text_file = (
            text_directory
            / f"tts_chunk_{expected_chunk:04d}.txt"
        )

        if not text_file.exists():
            raise FileNotFoundError(
                f"Sesin karşılık geldiği metin bulunamadı: "
                f"{text_file}"
            )

        text = text_file.read_text(
            encoding="utf-8-sig",
        ).strip()

        if not text:
            raise ValueError(
                f"Metin dosyası boş: {text_file}"
            )

        merge_audio_file = audio_file
        if audio_file.suffix.lower() == ".mp3":
            if decoded_audio_directory is None:
                raise ValueError(
                    "MP3 birleştirmek için geçici WAV klasörü gereklidir."
                )
            merge_audio_file = (
                decoded_audio_directory
                / f"tts_chunk_{expected_chunk:04d}.wav"
            )
            decode_mp3_to_wav(audio_file, merge_audio_file)

        audio_information = inspect_wav(merge_audio_file)

        completed_pairs.append(
            {
                "chunk": expected_chunk,
                "text_file": text_file,
                "audio_file": audio_file,
                "merge_audio_file": merge_audio_file,
                "provider": provider,
                "text": text,
                "audio": audio_information,
            }
        )

        expected_chunk += 1

    if edge_start_chunk is None:
        relevant_audio_numbers = set(audio_by_number)
    else:
        relevant_audio_numbers = {
            number for number in audio_by_number if number < edge_start_chunk
        } | {
            number
            for number in edge_audio_by_number
            if number >= edge_start_chunk
        }
    later_audio_files = sorted(
        number
        for number in relevant_audio_numbers
        if number >= expected_chunk
    )

    if later_audio_files:
        print(
            "Uyarı: Kesintisiz sıranın sonrasında ses chunk'ları "
            "bulundu."
        )
        print(
            "Bu dosyalar sıralı podcast'e eklenmedi:",
            later_audio_files,
        )

    return completed_pairs


def combine_audio(
    completed_pairs: list[dict],
    output_audio: Path,
    silence_ms: int,
) -> dict:
    """Geçerli WAV parçalarını tek WAV dosyasında birleştirir."""

    output_audio.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_file = output_audio.with_suffix(".wav.tmp")

    silence_data = create_silence(silence_ms)

    total_frames = 0

    with wave.open(
        str(temporary_file),
        "wb",
    ) as output_wav:
        output_wav.setnchannels(CHANNELS)
        output_wav.setsampwidth(SAMPLE_WIDTH)
        output_wav.setframerate(SAMPLE_RATE)

        for index, pair in enumerate(completed_pairs):
            audio_file = pair["merge_audio_file"]

            with wave.open(
                str(audio_file),
                "rb",
            ) as input_wav:
                frames = input_wav.readframes(
                    input_wav.getnframes()
                )

            output_wav.writeframes(frames)

            total_frames += len(frames) // (
                CHANNELS * SAMPLE_WIDTH
            )

            if (
                index < len(completed_pairs) - 1
                and pair["provider"]
                != completed_pairs[index + 1]["provider"]
            ):
                output_wav.writeframes(silence_data)

                total_frames += len(silence_data) // (
                    CHANNELS * SAMPLE_WIDTH
                )

    temporary_file.replace(output_audio)

    final_information = inspect_wav(output_audio)

    final_information["calculated_frames"] = total_frames

    return final_information


def main() -> None:
    args = parse_arguments()

    text_directory = args.text_dir.resolve()
    audio_directory = args.audio_dir.resolve()
    output_audio = args.output_audio.resolve()
    output_text = args.output_text.resolve()
    report_file = args.report.resolve()
    edge_audio_directory = (
        args.edge_audio_dir.resolve()
        if args.edge_audio_dir is not None
        else None
    )

    if args.silence_ms < 0:
        raise ValueError(
            "--silence-ms negatif olamaz."
        )
    if args.edge_start_chunk is not None and args.edge_start_chunk < 1:
        raise ValueError("--edge-start-chunk en az 1 olmalıdır.")
    if (edge_audio_directory is None) != (args.edge_start_chunk is None):
        raise ValueError(
            "--edge-audio-dir ve --edge-start-chunk birlikte verilmelidir."
        )

    if not text_directory.exists():
        raise FileNotFoundError(
            f"Metin klasörü bulunamadı: {text_directory}"
        )

    if not audio_directory.exists() and edge_audio_directory is None:
        raise FileNotFoundError(
            f"Ses klasörü bulunamadı: {audio_directory}"
        )

    if edge_audio_directory is not None and not edge_audio_directory.exists():
        raise FileNotFoundError(
            f"Edge ses klasörü bulunamadı: {edge_audio_directory}"
        )

    output_audio.parent.mkdir(parents=True, exist_ok=True)
    output_text.parent.mkdir(parents=True, exist_ok=True)
    report_file.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(
        prefix="tts_merge_",
        dir=output_audio.parent,
    ) as temporary_directory:
        completed_pairs = collect_completed_pairs(
            text_directory=text_directory,
            audio_directory=audio_directory,
            edge_audio_directory=edge_audio_directory,
            edge_start_chunk=args.edge_start_chunk,
            decoded_audio_directory=Path(temporary_directory),
        )

        if not completed_pairs:
            raise RuntimeError(
                "Birleştirilebilecek kesintisiz ses bulunamadı."
            )

        print(
            "Kesintisiz tamamlanan chunk sayısı:",
            len(completed_pairs),
        )

        for pair in completed_pairs:
            print(
                f"Chunk {pair['chunk']:04d} ({pair['provider']}): "
                f"{pair['audio']['duration_seconds']:.1f} saniye"
            )

        combined_text = build_timed_text(
            completed_pairs=completed_pairs,
            silence_ms=args.silence_ms,
        )

        final_audio_information = combine_audio(
            completed_pairs=completed_pairs,
            output_audio=output_audio,
            silence_ms=args.silence_ms,
        )

    output_text.write_text(
        combined_text,
        encoding="utf-8",
    )

    subtitle_file = output_audio.with_suffix(".srt")
    subtitle_segments = []
    for index, pair in enumerate(completed_pairs):
        next_provider = (
            completed_pairs[index + 1]["provider"]
            if index < len(completed_pairs) - 1
            else None
        )
        subtitle_segments.append(
            SubtitleSegment(
                text=pair["text"],
                duration_seconds=pair["audio"]["duration_seconds"],
                silence_after_seconds=(
                    args.silence_ms / 1000
                    if next_provider is not None
                    and pair["provider"] != next_provider
                    else 0
                ),
            )
        )
    write_srt(
        subtitle_segments,
        subtitle_file,
        reference_audio_file=output_audio,
    )

    chunk_report = []

    for pair in completed_pairs:
        chunk_report.append(
            {
                "chunk": pair["chunk"],
                "text_file": str(pair["text_file"]),
                "audio_file": str(pair["audio_file"]),
                "provider": pair["provider"],
                "text_characters": len(pair["text"]),
                "end_seconds": pair["end_seconds"],
                "end_timestamp": pair["end_timestamp"],
                "audio": pair["audio"],
            }
        )

    report = {
        "status": "partial_completed",
        "completed_chunks": len(completed_pairs),
        "first_chunk": completed_pairs[0]["chunk"],
        "last_chunk": completed_pairs[-1]["chunk"],
        "silence_ms_between_chunks": args.silence_ms,
        "silence_ms_at_provider_transition": args.silence_ms,
        "combined_text_characters": len(combined_text),
        "output_text": str(output_text),
        "output_audio": str(output_audio),
        "subtitle_file": str(subtitle_file),
        "final_audio": final_audio_information,
        "chunks": chunk_report,
    }

    report_file.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print()
    print("Kısmi podcast oluşturuldu.")
    print(f"İlk chunk: {completed_pairs[0]['chunk']:04d}")
    print(f"Son chunk: {completed_pairs[-1]['chunk']:04d}")
    print(
        "Toplam süre: "
        f"{final_audio_information['duration_seconds'] / 60:.2f} dakika"
    )
    print(f"Ses: {output_audio}")
    print(f"Metin: {output_text}")
    print(f"Rapor: {report_file}")


if __name__ == "__main__":
    main()