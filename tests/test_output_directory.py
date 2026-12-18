import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from pipeline.job_state import JobState, JobStateStore
from pipeline.output_names import book_name, output_prefix
from podcast_from_pdf import main, resolve_output_directory


class OutputDirectoryTests(unittest.TestCase):
    def test_book_name_preserves_turkish_characters_and_handles_reserved_names(self) -> None:
        self.assertEqual(output_prefix("İnsan olmak.pdf", 9, 15), "İnsan_olmak_9-15")
        self.assertEqual(book_name("CON.pdf"), "_CON")

    def test_book_names_output_and_preserves_legacy_clean_text(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work_directory = root / "work" / "job-hash"
            legacy_output = root / "output" / "job-hash"
            work_directory.mkdir(parents=True)
            legacy_output.mkdir(parents=True)
            legacy_file = legacy_output / "clean_text.txt"
            legacy_file.write_text("Korunacak metin", encoding="utf-8")
            state = JobState(
                job_id="job-hash",
                pdf_file="book.pdf",
                pdf_sha256="abc123",
                start_page=53,
                end_page=75,
            )

            with patch("podcast_from_pdf.OUTPUT_ROOT", root / "output"):
                output_directory = resolve_output_directory(
                    state=state,
                    work_directory=work_directory,
                )

            self.assertEqual(output_directory.name, "book")
            self.assertEqual(
                (output_directory / "book_53-75_clean_text.txt").read_text(
                    encoding="utf-8"
                ),
                "Korunacak metin",
            )
            self.assertEqual(
                legacy_file.read_text(encoding="utf-8"),
                "Korunacak metin",
            )

    def test_existing_named_file_is_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work_directory = root / "work" / "job-hash"
            legacy_output = root / "output" / "job-hash"
            page_output = root / "output" / "book"
            work_directory.mkdir(parents=True)
            legacy_output.mkdir(parents=True)
            page_output.mkdir(parents=True)
            (legacy_output / "clean_text.txt").write_text(
                "Eski metin", encoding="utf-8"
            )
            target_file = page_output / "book_8-10_clean_text.txt"
            target_file.write_text("Yeni metin", encoding="utf-8")
            state = JobState(
                job_id="job-hash",
                pdf_file="book.pdf",
                pdf_sha256="abc123",
                start_page=8,
                end_page=10,
            )

            with patch("podcast_from_pdf.OUTPUT_ROOT", root / "output"):
                resolve_output_directory(
                    state=state,
                    work_directory=work_directory,
                )

            self.assertEqual(
                target_file.read_text(encoding="utf-8"),
                "Yeni metin",
            )

    def test_recorded_legacy_clean_text_is_copied_for_resume(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            old_file = root / "output" / "9-15" / "clean_text.txt"
            old_file.parent.mkdir(parents=True)
            old_file.write_text("Eski metin", encoding="utf-8")
            state = JobState(
                job_id="job",
                pdf_file="insan olmak.pdf",
                pdf_sha256="hash",
                start_page=9,
                end_page=15,
                outputs={"clean_text": str(old_file)},
            )
            with patch("podcast_from_pdf.OUTPUT_ROOT", root / "output"):
                directory = resolve_output_directory(
                    state=state, work_directory=root / "work" / "job"
                )
            self.assertEqual(directory.name, "insan_olmak")
            self.assertEqual(
                (directory / "insan_olmak_9-15_clean_text.txt").read_text(
                    encoding="utf-8"
                ),
                "Eski metin",
            )
            self.assertTrue(old_file.exists())

    def test_unrelated_page_range_is_not_imported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            old_file = root / "output" / "9-15" / "clean_text.txt"
            old_file.parent.mkdir(parents=True)
            old_file.write_text("Başka kitap", encoding="utf-8")
            state = JobState(
                job_id="job", pdf_file="kitap.pdf", pdf_sha256="hash",
                start_page=9, end_page=15,
            )
            with patch("podcast_from_pdf.OUTPUT_ROOT", root / "output"):
                directory = resolve_output_directory(
                    state=state, work_directory=root / "work" / "job"
                )
            self.assertFalse((directory / "kitap_9-15_clean_text.txt").exists())

    def test_same_name_and_pages_from_different_jobs_are_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            first = JobState(
                job_id="first", pdf_file="kitap.pdf", pdf_sha256="hash1",
                start_page=9, end_page=15,
            )
            second = JobState(
                job_id="second", pdf_file="kitap.pdf", pdf_sha256="hash2",
                start_page=9, end_page=15,
            )
            with patch("podcast_from_pdf.OUTPUT_ROOT", root / "output"):
                resolve_output_directory(state=first, work_directory=root / "one")
                with self.assertRaisesRegex(ValueError, "başka bir işe ait"):
                    resolve_output_directory(state=second, work_directory=root / "two")

    def test_tts_resume_uses_legacy_text_without_original_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work = root / "work" / "job"
            legacy = root / "output" / "9-15" / "clean_text.txt"
            legacy.parent.mkdir(parents=True)
            legacy.write_text("Kaydedilmiş metin", encoding="utf-8")
            store = JobStateStore(work)
            store.save(JobState(
                job_id="job", pdf_file="missing.pdf", pdf_sha256="hash",
                start_page=9, end_page=15,
                outputs={"clean_text": str(legacy)},
            ))
            args = Namespace(
                stage="tts", job_dir=work, gemini_api_key=None, groq_api_key=None,
                tts_limit=None, edge_voice="voice", target_minutes=None,
                words_per_minute=150, cloud_output_dir=root / "cloud",
            )
            with (
                patch("podcast_from_pdf.WORK_ROOT", root / "work"),
                patch("podcast_from_pdf.OUTPUT_ROOT", root / "output"),
                patch("podcast_from_pdf.parse_arguments", return_value=args),
                patch("podcast_from_pdf.load_project_environment"),
                patch("podcast_from_pdf.run_tts_stage", return_value=0) as run_tts,
                patch("podcast_from_pdf.create_audio_mp4_outputs"),
                patch("podcast_from_pdf.copy_job_outputs_to_cloud"),
            ):
                main()
            clean_text = run_tts.call_args.kwargs["clean_text_file"]
            self.assertEqual(clean_text.name, "missing_9-15_clean_text.txt")
            self.assertEqual(clean_text.read_text(encoding="utf-8"), "Kaydedilmiş metin")
            self.assertTrue(legacy.is_file())


if __name__ == "__main__":
    unittest.main()