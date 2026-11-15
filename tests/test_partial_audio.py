import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from batch_gemini_tts import combine_wav_files, validate_wav
from merge_existing_tts_audio import (
    collect_completed_pairs,
    combine_audio,
)


def create_wav(path: Path, frames: int) -> None:
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(24000)
        wav_file.writeframes(b"\x00\x00" * frames)


class PartialAudioTests(unittest.TestCase):
    def test_completed_wavs_can_form_atomic_partial_podcast(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            first = root / "chunk_1.wav"
            second = root / "chunk_2.wav"
            output = root / "podcast_partial.wav"
            create_wav(first, 2400)
            create_wav(second, 2400)

            details = combine_wav_files(
                wav_files=[first, second],
                output_file=output,
                silence_ms=100,
            )

            self.assertTrue(output.is_file())
            self.assertFalse(output.with_suffix(".wav.tmp").exists())
            self.assertGreater(details["duration_seconds"], 0.2)
            self.assertEqual(validate_wav(output)["sample_rate"], 24000)

    def test_hybrid_merge_keeps_only_safe_gemini_prefix_without_edge_audio(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            text_directory = root / "text"
            gemini_directory = root / "gemini"
            edge_directory = root / "edge"
            decoded_directory = root / "decoded"
            for directory in (
                text_directory,
                gemini_directory,
                edge_directory,
                decoded_directory,
            ):
                directory.mkdir()
            for index in range(1, 3):
                (text_directory / f"tts_chunk_{index:04d}.txt").write_text(
                    f"Cümle {index}.", encoding="utf-8"
                )
                create_wav(
                    gemini_directory / f"tts_chunk_{index:04d}.wav",
                    100,
                )

            pairs = collect_completed_pairs(
                text_directory,
                gemini_directory,
                edge_audio_directory=edge_directory,
                edge_start_chunk=2,
                decoded_audio_directory=decoded_directory,
            )

            self.assertEqual([pair["chunk"] for pair in pairs], [1])

    def test_hybrid_merge_supports_edge_only_audio(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            text_directory = root / "text"
            gemini_directory = root / "gemini"
            edge_directory = root / "edge"
            decoded_directory = root / "decoded"
            for directory in (
                text_directory,
                gemini_directory,
                edge_directory,
                decoded_directory,
            ):
                directory.mkdir()
            (text_directory / "tts_chunk_0001.txt").write_text(
                "İlk cümle.", encoding="utf-8"
            )
            (edge_directory / "tts_chunk_0001.mp3").write_bytes(
                b"ID3" + b"\x00" * 200
            )

            def fake_decode(command, **_kwargs):
                create_wav(Path(command[-1]), 200)
                return SimpleNamespace(returncode=0, stderr="")

            with patch(
                "merge_existing_tts_audio.subprocess.run",
                side_effect=fake_decode,
            ):
                pairs = collect_completed_pairs(
                    text_directory,
                    gemini_directory,
                    edge_audio_directory=edge_directory,
                    edge_start_chunk=1,
                    decoded_audio_directory=decoded_directory,
                )

            self.assertEqual(
                [(pair["chunk"], pair["provider"]) for pair in pairs],
                [(1, "edge_tts")],
            )

    def test_hybrid_merge_pauses_only_at_provider_transition(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            text_directory = root / "text"
            gemini_directory = root / "gemini"
            edge_directory = root / "edge"
            decoded_directory = root / "decoded"
            text_directory.mkdir()
            gemini_directory.mkdir()
            edge_directory.mkdir()
            decoded_directory.mkdir()

            for index in range(1, 4):
                (text_directory / f"tts_chunk_{index:04d}.txt").write_text(
                    f"Cümle {index}.", encoding="utf-8"
                )
            create_wav(gemini_directory / "tts_chunk_0001.wav", 100)
            create_wav(gemini_directory / "tts_chunk_0002.wav", 100)
            for index in range(2, 4):
                (edge_directory / f"tts_chunk_{index:04d}.mp3").write_bytes(
                    b"ID3" + b"\x00" * 200
                )

            def fake_decode(command, **_kwargs):
                create_wav(Path(command[-1]), 200)
                return SimpleNamespace(returncode=0, stderr="")

            with patch(
                "merge_existing_tts_audio.subprocess.run",
                side_effect=fake_decode,
            ):
                pairs = collect_completed_pairs(
                    text_directory,
                    gemini_directory,
                    edge_audio_directory=edge_directory,
                    edge_start_chunk=2,
                    decoded_audio_directory=decoded_directory,
                )

            details = combine_audio(
                completed_pairs=pairs,
                output_audio=root / "hybrid.wav",
                silence_ms=700,
            )

            self.assertEqual(
                [pair["provider"] for pair in pairs],
                ["gemini_tts", "edge_tts", "edge_tts"],
            )
            self.assertEqual(
                details["calculated_frames"],
                100 + 16_800 + 200 + 200,
            )


if __name__ == "__main__":
    unittest.main()