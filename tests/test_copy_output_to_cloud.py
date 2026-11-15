import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from copy_output_to_cloud import (
    copy_output_to_cloud,
    default_destination,
)


class CopyOutputToCloudTests(unittest.TestCase):
    def test_macos_default_uses_google_drive_file_provider_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            home_directory = Path(temporary_directory)
            my_drive_directory = (
                home_directory
                / "Library"
                / "CloudStorage"
                / "GoogleDrive-user@example.com"
                / "My Drive"
            )
            my_drive_directory.mkdir(parents=True)

            with (
                patch("copy_output_to_cloud.sys.platform", "darwin"),
                patch.object(Path, "home", return_value=home_directory),
            ):
                destination = default_destination()

            self.assertEqual(destination, my_drive_directory / "Podcasts")

    def test_copies_all_outputs_into_a_new_job_folder(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source_directory = root / "output" / "8-334"
            nested_directory = source_directory / "reports"
            destination_directory = root / "drive" / "Podcasts"
            nested_directory.mkdir(parents=True)

            (source_directory / "clean_text.txt").write_text(
                "processed text", encoding="utf-8"
            )
            (source_directory / "podcast.wav").write_bytes(b"wav")
            (source_directory / "podcast.srt").write_text(
                "subtitle", encoding="utf-8"
            )
            (nested_directory / "report.json").write_text(
                "{}", encoding="utf-8"
            )
            (source_directory / ".env").write_text(
                "API_KEY=secret", encoding="utf-8"
            )

            copied_directory = copy_output_to_cloud(
                source_directory,
                destination_directory,
            )

            self.assertEqual(
                copied_directory,
                destination_directory / "8-334",
            )
            self.assertEqual(
                (copied_directory / "clean_text.txt").read_text(
                    encoding="utf-8"
                ),
                "processed text",
            )
            self.assertTrue((copied_directory / "podcast.wav").is_file())
            self.assertTrue((copied_directory / "podcast.srt").is_file())
            self.assertTrue(
                (copied_directory / "reports" / "report.json").is_file()
            )
            self.assertFalse((copied_directory / ".env").exists())

            repeated_copy = copy_output_to_cloud(
                source_directory,
                destination_directory,
            )
            self.assertEqual(
                repeated_copy,
                destination_directory / "8-334_1",
            )

    def test_rejects_destination_inside_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            source_directory = Path(temporary_directory) / "output"
            source_directory.mkdir()
            (source_directory / "podcast.wav").write_bytes(b"wav")

            with self.assertRaises(ValueError):
                copy_output_to_cloud(
                    source_directory,
                    source_directory / "drive",
                )


if __name__ == "__main__":
    unittest.main()
