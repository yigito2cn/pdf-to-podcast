import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline.app_paths import (
    get_data_directory,
    get_project_directory,
    pipeline_script_command,
)


class AppPathsTests(unittest.TestCase):
    def test_source_data_stays_in_project_directory(self) -> None:
        with patch("pipeline.app_paths.is_packaged", return_value=False):
            self.assertEqual(get_data_directory(), get_project_directory())

    def test_packaged_data_uses_current_users_local_appdata(self) -> None:
        with patch("pipeline.app_paths.is_packaged", return_value=True), patch.dict(
            "os.environ",
            {"LOCALAPPDATA": "C:\\Users\\Tester\\AppData\\Local"},
        ):
            self.assertEqual(
                get_data_directory(),
                Path("C:\\Users\\Tester\\AppData\\Local\\PDF to Podcast"),
            )

    def test_packaged_macos_data_uses_application_support(self) -> None:
        with patch(
            "pipeline.app_paths.is_packaged",
            return_value=True,
        ), patch(
            "pipeline.app_paths.sys.platform",
            "darwin",
        ), patch(
            "pipeline.app_paths.Path.home",
            return_value=Path("/Users/Tester"),
        ):
            self.assertEqual(
                get_data_directory(),
                Path(
                    "/Users/Tester/Library/Application Support/"
                    "PDF to Podcast"
                ),
            )

    def test_packaged_macos_pipeline_reuses_app_executable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            worker = Path(temporary_directory) / "PDFToPodcastWorker"
            worker.touch()
            with patch(
                "pipeline.app_paths.is_packaged",
                return_value=True,
            ), patch(
                "pipeline.app_paths.sys.platform",
                "darwin",
            ), patch(
                "pipeline.app_paths.get_application_directory",
                return_value=Path(temporary_directory),
            ):
                command = pipeline_script_command(
                    "podcast_from_pdf",
                    ("--stage", "tts"),
                )

        self.assertEqual(
            command,
            [
                str(worker),
                "--pipeline-script",
                "podcast_from_pdf",
                "--stage",
                "tts",
            ],
        )

    def test_packaged_macos_pipeline_requires_the_worker_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch(
                "pipeline.app_paths.is_packaged",
                return_value=True,
            ), patch(
                "pipeline.app_paths.sys.platform",
                "darwin",
            ), patch(
                "pipeline.app_paths.get_application_directory",
                return_value=Path(temporary_directory),
            ):
                with self.assertRaises(FileNotFoundError):
                    pipeline_script_command("batch_gemini_tts")

    def test_packaged_pipeline_starts_the_worker_executable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            worker = Path(temporary_directory) / "PDFToPodcastWorker.exe"
            worker.touch()
            with patch(
                "pipeline.app_paths.is_packaged",
                return_value=True,
            ), patch(
                "pipeline.app_paths.get_application_directory",
                return_value=Path(temporary_directory),
            ):
                command = pipeline_script_command(
                    "podcast_from_pdf",
                    ("--stage", "tts"),
                )

        self.assertEqual(
            command,
            [
                str(worker),
                "--pipeline-script",
                "podcast_from_pdf",
                "--stage",
                "tts",
            ],
        )

    def test_packaged_pipeline_requires_the_worker_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch(
                "pipeline.app_paths.is_packaged",
                return_value=True,
            ), patch(
                "pipeline.app_paths.get_application_directory",
                return_value=Path(temporary_directory),
            ):
                with self.assertRaises(FileNotFoundError):
                    pipeline_script_command("batch_gemini_tts")

    def test_only_supported_pipeline_modules_can_be_started(self) -> None:
        with self.assertRaises(ValueError):
            pipeline_script_command("untrusted_module")


if __name__ == "__main__":
    unittest.main()
