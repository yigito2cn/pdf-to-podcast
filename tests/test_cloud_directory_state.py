import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline.job_state import JobState, JobStateStore
from podcast_from_pdf import copy_job_outputs_to_cloud


class CloudDirectoryStateTests(unittest.TestCase):
    def test_copied_cloud_directory_is_saved_for_gui_history(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work_directory = root / "work"
            target_directory = (
                root / "drive" / "Podcasts" / "book" / "8-334"
            )
            target_directory.mkdir(parents=True)
            state_store = JobStateStore(work_directory)
            state_store.save(
                JobState(
                    job_id="job",
                    pdf_file="book.pdf",
                    pdf_sha256="hash",
                    start_page=8,
                    end_page=334,
                )
            )

            with patch(
                "podcast_from_pdf.copy_output_to_cloud",
                return_value=target_directory,
            ) as copy_mock:
                copied_directory = copy_job_outputs_to_cloud(
                    output_directory=root / "output" / "8-334",
                    cloud_output_directory=root / "drive" / "Podcasts",
                    state_store=state_store,
                )

            self.assertEqual(
                copy_mock.call_args.kwargs["target_relative_path"],
                Path("book") / "8-334",
            )
            self.assertEqual(
                copy_mock.call_args.kwargs["file_prefix"], "book_8-334"
            )
            self.assertEqual(copied_directory, target_directory)
            self.assertEqual(
                state_store.load().outputs["cloud_output_directory"],
                str(target_directory),
            )


if __name__ == "__main__":
    unittest.main()
