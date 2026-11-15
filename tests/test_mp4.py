import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pipeline.mp4 import create_audio_mp4


class AudioMp4Tests(unittest.TestCase):
    def test_mp4_contains_audio_video_and_embedded_subtitle_streams(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            audio_file = root / "podcast.wav"
            with wave.open(str(audio_file), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(24000)
                wav_file.writeframes(b"\x00\x00" * 24000)
            audio_file.with_suffix(".srt").write_text(
                "1\n00:00:00,000 --> 00:00:01,000\nTest.\n",
                encoding="utf-8",
            )

            def fake_ffmpeg(
                command,
                *,
                check,
                capture_output,
                text,
            ):
                self.assertFalse(check)
                self.assertTrue(capture_output)
                self.assertTrue(text)
                Path(command[-1]).write_bytes(b"mp4")
                return SimpleNamespace(returncode=0, stderr="")

            with patch(
                "pipeline.mp4.subprocess.run",
                side_effect=fake_ffmpeg,
            ) as run_mock:
                output_file = create_audio_mp4(audio_file)

            command = run_mock.call_args.args[0]
            self.assertTrue(output_file.is_file())
            self.assertIn("color=c=black:s=1280x720:r=24", command)
            self.assertIn("mov_text", command)
            self.assertIn("2:s:0", command)
            self.assertFalse(
                output_file.with_name(
                    f".{output_file.stem}.tmp{output_file.suffix}"
                ).exists()
            )


if __name__ == "__main__":
    unittest.main()
