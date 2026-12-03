import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline.job_state import JobState, JobStateStore
from podcast_from_pdf import create_audio_mp4_outputs


class PipelineMp4OutputTests(unittest.TestCase):
    def test_all_audio_outputs_are_converted_and_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            output_directory = root / "output" / "8-334"
            output_directory.mkdir(parents=True)
            audio_files = (
                output_directory / "podcast.wav",
                output_directory / "podcast_edge.mp3",
                output_directory / "podcast_partial.wav",
            )
            for audio_file in audio_files:
                audio_file.write_bytes(b"audio")

            state_store = JobStateStore(root / "work")
            state_store.save(
                JobState(
                    job_id="job",
                    pdf_file="book.pdf",
                    pdf_sha256="hash",
                    start_page=8,
                    end_page=334,
                )
            )

            def fake_converter(audio_file: Path) -> Path:
                mp4_file = audio_file.with_suffix(".mp4")
                mp4_file.write_bytes(b"mp4")
                return mp4_file

            def fake_mp3_extractor(video_file: Path) -> Path:
                mp3_file = video_file.with_suffix(".mp3")
                mp3_file.write_bytes(b"mp3")
                return mp3_file

            with patch(
                "podcast_from_pdf.create_audio_mp4",
                side_effect=fake_converter,
            ) as converter, patch(
                "podcast_from_pdf.create_audio_mp3_from_mp4",
                side_effect=fake_mp3_extractor,
            ) as mp3_converter:
                mp4_files = create_audio_mp4_outputs(
                    output_directory=output_directory,
                    state_store=state_store,
                )

            self.assertEqual(converter.call_count, len(audio_files))
            mp3_converter.assert_called_once_with(output_directory / "podcast.mp4")
            self.assertTrue(all(audio_file.is_file() for audio_file in audio_files))
            self.assertTrue((output_directory / "podcast.mp3").is_file())
            self.assertEqual(
                {file.name for file in mp4_files},
                {
                    "podcast.mp4",
                    "podcast_edge.mp4",
                    "podcast_partial.mp4",
                },
            )
            state = state_store.load()
            self.assertEqual(
                state.outputs["podcast_mp3"],
                str((output_directory / "podcast.mp3").resolve()),
            )
            self.assertEqual(
                {
                    key
                    for key in state.outputs
                    if key.endswith("_mp4")
                },
                {
                    "podcast_mp4",
                    "podcast_edge_mp4",
                    "podcast_partial_mp4",
                },
            )


if __name__ == "__main__":
    unittest.main()
