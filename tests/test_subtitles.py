import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from pipeline.subtitles import (
    SubtitleSegment,
    audio_duration_seconds,
    write_chunk_subtitles,
    write_srt,
)


class SubtitleTests(unittest.TestCase):
    def test_mp3_duration_is_read_from_ffprobe(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            audio_file = Path(temporary_directory) / "podcast.mp3"
            audio_file.write_bytes(b"mp3")
            with patch("pipeline.subtitles.subprocess.run") as run_mock:
                run_mock.return_value.returncode = 0
                run_mock.return_value.stdout = "1.25\n"
                run_mock.return_value.stderr = ""

                duration = audio_duration_seconds(audio_file)

            self.assertEqual(duration, 1.25)
            self.assertEqual(run_mock.call_args.args[0][0], "ffprobe")

    def test_srt_timing_uses_chunk_duration_and_provider_silence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            subtitle_file = root / "podcast.srt"
            write_srt(
                [
                    SubtitleSegment(
                        text="Bir cümle. İkinci cümle.",
                        duration_seconds=2.0,
                        silence_after_seconds=0.5,
                    ),
                    SubtitleSegment(
                        text="Üçüncü cümle.",
                        duration_seconds=1.0,
                    ),
                ],
                subtitle_file,
                max_words=2,
            )

            contents = subtitle_file.read_text(encoding="utf-8")

            self.assertIn(
                "00:00:00,000 --> 00:00:00,810\nBir cümle.",
                contents,
            )
            self.assertIn(
                "00:00:00,810 --> 00:00:02,000\nİkinci cümle.",
                contents,
            )
            self.assertIn(
                "00:00:02,500 --> 00:00:03,500\nÜçüncü cümle.",
                contents,
            )

    def test_chunk_subtitles_measure_wav_and_add_merge_silence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            audio_directory = root / "audio"
            text_directory = root / "text"
            audio_directory.mkdir()
            text_directory.mkdir()

            for index, seconds in ((1, 1), (2, 2)):
                audio_file = audio_directory / f"tts_chunk_{index:04d}.wav"
                with wave.open(str(audio_file), "wb") as wav_file:
                    wav_file.setnchannels(1)
                    wav_file.setsampwidth(2)
                    wav_file.setframerate(24000)
                    wav_file.writeframes(b"\x00\x00" * 24000 * seconds)
                (text_directory / f"tts_chunk_{index:04d}.txt").write_text(
                    f"Parça {index}.", encoding="utf-8"
                )

            subtitle_file = root / "podcast.srt"
            write_chunk_subtitles(
                audio_files=sorted(audio_directory.glob("*.wav")),
                text_directory=text_directory,
                subtitle_file=subtitle_file,
                silence_after_ms=500,
            )

            contents = subtitle_file.read_text(encoding="utf-8")

            self.assertIn("00:00:00,000 --> 00:00:01,000", contents)
            self.assertIn("00:00:01,500 --> 00:00:03,500", contents)

    def test_caption_boundary_snaps_to_detected_speech_pause(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            audio_file = root / "podcast.wav"
            audio_file.write_bytes(b"audio")
            subtitle_file = root / "podcast.srt"
            with patch("pipeline.subtitles.subprocess.run") as run_mock:
                run_mock.return_value.returncode = 0
                run_mock.return_value.stderr = (
                    "[silencedetect] silence_start: 4.7\n"
                    "[silencedetect] silence_end: 5.0 | "
                    "silence_duration: 0.3\n"
                )

                write_srt(
                    [SubtitleSegment("Bir cümle. Başka söz.", 10.0)],
                    subtitle_file,
                    reference_audio_file=audio_file,
                )

            contents = subtitle_file.read_text(encoding="utf-8")
            self.assertIn(
                "00:00:00,000 --> 00:00:04,850\nBir cümle.",
                contents,
            )
            self.assertIn(
                "00:00:04,850 --> 00:00:10,000\nBaşka söz.",
                contents,
            )
            self.assertIn(
                "silencedetect=noise=-35dB:d=0.12",
                run_mock.call_args.args[0],
            )


if __name__ == "__main__":
    unittest.main()
