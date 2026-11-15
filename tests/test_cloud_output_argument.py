import unittest
from pathlib import Path
from unittest.mock import patch

from copy_output_to_cloud import DEFAULT_DESTINATION
from podcast_from_pdf import parse_arguments


class CloudOutputArgumentTests(unittest.TestCase):
    def test_default_destination_is_the_podcasts_folder(self) -> None:
        with patch("sys.argv", ["podcast_from_pdf.py"]):
            arguments = parse_arguments()

        self.assertEqual(arguments.cloud_output_dir, DEFAULT_DESTINATION)

    def test_destination_can_be_overridden(self) -> None:
        destination = Path(r"D:\Podcast Backups")
        with patch(
            "sys.argv",
            [
                "podcast_from_pdf.py",
                "--cloud-output-dir",
                str(destination),
            ],
        ):
            arguments = parse_arguments()

        self.assertEqual(arguments.cloud_output_dir, destination)


if __name__ == "__main__":
    unittest.main()
