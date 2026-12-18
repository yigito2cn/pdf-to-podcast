import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from podcast_gui import (
    GROQ_API_KEY_URL,
    JobRecord,
    PodcastApp,
    existing_output_files,
    load_job_records,
    open_with_default_application,
    parse_target_minutes,
)


class PodcastGuiTests(unittest.TestCase):
    def test_history_is_newest_first_and_reports_invalid_records(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            work_root = Path(temporary_directory)
            for name, updated_at in (
                ("older", "2026-01-01T10:00:00+00:00"),
                ("newer", "2026-01-02T10:00:00+00:00"),
            ):
                status_file = work_root / name / "job_status.json"
                status_file.parent.mkdir()
                status_file.write_text(
                    json.dumps(
                        {
                            "job_id": name,
                            "pdf_file": f"{name}.pdf",
                            "start_page": 1,
                            "end_page": 2,
                            "status": "created",
                            "stage": "created",
                            "updated_at": updated_at,
                        }
                    ),
                    encoding="utf-8",
                )
            invalid_file = work_root / "invalid" / "job_status.json"
            invalid_file.parent.mkdir()
            invalid_file.write_text("{", encoding="utf-8")

            records, errors = load_job_records(work_root)

            self.assertEqual(
                [record.job_id for record in records],
                ["newer", "older"],
            )
            self.assertEqual(len(errors), 1)
            self.assertIn("invalid", errors[0])

    def test_target_minutes_must_be_positive_and_finite(self) -> None:
        self.assertIsNone(parse_target_minutes(""))
        self.assertEqual(parse_target_minutes("12.5"), 12.5)
        for invalid_value in ("0", "-1", "inf", "nan"):
            with self.subTest(value=invalid_value):
                with self.assertRaises(ValueError):
                    parse_target_minutes(invalid_value)

    def test_outputs_include_all_mp3_files_including_nested_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_directory = Path(temporary_directory)
            mp3_files = (
                output_directory / "podcast_edge.mp3",
                output_directory / "chunks" / "chapter-1.mp3",
            )
            for mp3_file in mp3_files:
                mp3_file.parent.mkdir(parents=True, exist_ok=True)
                mp3_file.write_bytes(b"mp3")

            output_files = existing_output_files(output_directory, {})

        self.assertTrue(set(mp3_files).issubset(output_files))

    def test_outputs_are_filtered_to_selected_page_range(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            selected = directory / "insan_olmak_9-15_edge.mp3"
            other = directory / "insan_olmak_16-20_edge.mp3"
            selected.touch()
            other.touch()
            files = existing_output_files(directory, {}, "insan_olmak_9-15")
            self.assertEqual(files, [selected])

    def test_job_record_uses_book_output_directory(self) -> None:
        record = JobRecord(
            work_directory=Path("work"),
            state={"pdf_file": "insan olmak.pdf", "start_page": 9, "end_page": 15},
        )
        self.assertEqual(record.output_directory.name, "insan_olmak")

    def test_cloud_output_directory_is_passed_to_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            arguments = PodcastApp._cloud_output_arguments(
                temporary_directory
            )

            self.assertEqual(arguments[0], "--cloud-output-dir")
            self.assertEqual(
                Path(arguments[1]),
                Path(temporary_directory).resolve(),
            )

    def test_cloud_output_directory_cannot_be_empty(self) -> None:
        with self.assertRaises(ValueError):
            PodcastApp._cloud_output_arguments(" ")

    def test_support_email_opens_the_public_contact_address(self) -> None:
        app = PodcastApp.__new__(PodcastApp)
        with patch("podcast_gui.webbrowser.open", return_value=True) as open_mock:
            app._open_support_email()

        open_mock.assert_called_once_with(
            "mailto:yigit.ozcan1992@outlook.com"
        )

    def test_groq_api_key_setup_opens_the_key_management_page(self) -> None:
        app = PodcastApp.__new__(PodcastApp)
        with patch("podcast_gui.webbrowser.open", return_value=True) as open_mock:
            app._open_groq_api_key_page()

        open_mock.assert_called_once_with(GROQ_API_KEY_URL)

    def test_external_link_failure_is_reported(self) -> None:
        app = PodcastApp.__new__(PodcastApp)
        app.root = object()
        with patch("podcast_gui.webbrowser.open", return_value=False), patch(
            "podcast_gui.messagebox.showerror"
        ) as showerror_mock:
            app._open_external_link(GROQ_API_KEY_URL)

        showerror_mock.assert_called_once()

    def test_packaged_macos_reports_missing_ffmpeg_before_starting_a_job(self) -> None:
        app = PodcastApp.__new__(PodcastApp)
        with patch("podcast_gui.sys.frozen", True, create=True), patch(
            "podcast_gui.sys.platform",
            "darwin",
        ), patch("podcast_gui.shutil.which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "brew install ffmpeg"):
                app._build_environment()

    def test_opens_files_with_macos_default_application(self) -> None:
        path = Path("/tmp/podcast.mp4")
        with (
            patch("podcast_gui.os.name", "posix"),
            patch("podcast_gui.sys.platform", "darwin"),
            patch("podcast_gui.subprocess.Popen") as popen_mock,
        ):
            open_with_default_application(path)

        popen_mock.assert_called_once_with(
            ["open", str(path)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


if __name__ == "__main__":
    unittest.main()
