import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from podcast_gui import (
    PodcastApp,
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
