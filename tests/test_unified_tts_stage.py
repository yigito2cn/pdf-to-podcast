import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline.job_state import JobState, JobStateStore
from podcast_from_pdf import (
    find_sentence_safe_tts_start,
    merge_tts_provider_audio,
    run_tts_stage,
)


class UnifiedTtsStageTests(unittest.TestCase):
    def test_hybrid_merge_names_outputs_with_book_range_and_providers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            audio = root / "audio"
            edge = root / "edge"
            audio.mkdir()
            edge.mkdir()
            (audio / "tts_chunk_0001.wav").touch()
            (edge / "tts_chunk_0002.mp3").touch()
            store = JobStateStore(root / "work")
            state = JobState(
                job_id="job", pdf_file="insan_olmak.pdf", pdf_sha256="hash",
                start_page=9, end_page=15,
            )
            store.save(state)
            with patch("podcast_from_pdf.subprocess.run") as run:
                run.return_value.returncode = 0
                merged = merge_tts_provider_audio(
                    chunk_directory=root / "chunks",
                    audio_directory=audio,
                    edge_audio_directory=edge,
                    edge_start_chunk=2,
                    output_directory=root / "output",
                    state=state,
                    state_store=store,
                )
            self.assertTrue(merged)
            command = run.call_args.args[0]
            self.assertEqual(
                Path(command[command.index("--output-audio") + 1]).name,
                "insan_olmak_9-15_gemini_edge.wav",
            )
            self.assertEqual(
                Path(store.load().outputs["podcast_merged_report"]).name,
                "insan_olmak_9-15_gemini_edge_merged_report.json",
            )

    def test_resume_moves_back_when_previous_chunk_ends_mid_sentence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            chunk_directory = root / "chunks"
            audio_directory = root / "audio"
            chunk_directory.mkdir()
            audio_directory.mkdir()
            (chunk_directory / "tts_chunk_0001.txt").write_text(
                "Cümlenin ilk bölümü,", encoding="utf-8"
            )
            (chunk_directory / "tts_chunk_0002.txt").write_text(
                "devamı burada biter.", encoding="utf-8"
            )
            (audio_directory / "tts_chunk_0001.wav").touch()

            start_chunk = find_sentence_safe_tts_start(
                chunk_directory=chunk_directory,
                audio_directory=audio_directory,
            )

            self.assertEqual(start_chunk, 1)

    def test_resume_keeps_boundary_after_complete_sentence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            chunk_directory = root / "chunks"
            audio_directory = root / "audio"
            chunk_directory.mkdir()
            audio_directory.mkdir()
            (chunk_directory / "tts_chunk_0001.txt").write_text(
                "İlk cümle tamamlandı.", encoding="utf-8"
            )
            (chunk_directory / "tts_chunk_0002.txt").write_text(
                "Yeni cümle burada.", encoding="utf-8"
            )
            (audio_directory / "tts_chunk_0001.wav").touch()

            start_chunk = find_sentence_safe_tts_start(
                chunk_directory=chunk_directory,
                audio_directory=audio_directory,
            )

            self.assertEqual(start_chunk, 2)

    def test_changed_clean_text_uses_hashed_chunk_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work_directory = root / "work"
            output_directory = root / "output"
            old_chunk_directory = work_directory / "tts_chunks"
            old_chunk_directory.mkdir(parents=True)
            output_directory.mkdir()
            old_chunk = old_chunk_directory / "tts_chunk_0001.txt"
            old_chunk.write_text("Korunacak eski metin", encoding="utf-8")
            clean_text = output_directory / "clean_text.txt"
            clean_text.write_text("Yeni Türkçe metin. " * 50, encoding="utf-8")
            store = JobStateStore(work_directory)
            state = JobState(
                job_id="job-1",
                pdf_file="book.pdf",
                pdf_sha256="abc123",
                start_page=1,
                end_page=1,
                status="text_completed",
            )
            store.save(state)
            process_result = type("Result", (), {"returncode": 0})()

            def fake_edge(**kwargs):
                kwargs["final_file"].write_bytes(b"ID3" + b"\x00" * 200)
                return {
                    "total_chunks": 1,
                    "source_total_chunks": 1,
                    "completed_chunks": 1,
                    "all_chunks_completed": True,
                    "final_file": str(kwargs["final_file"]),
                }

            with patch(
                "podcast_from_pdf.subprocess.run",
                return_value=process_result,
            ) as run_mock, patch(
                "podcast_from_pdf.generate_edge_tts",
                side_effect=fake_edge,
            ) as edge_mock:
                run_tts_stage(
                    clean_text_file=clean_text,
                    work_directory=work_directory,
                    output_directory=output_directory,
                    state_store=store,
                    state=state,
                )

            self.assertEqual(
                old_chunk.read_text(encoding="utf-8"),
                "Korunacak eski metin",
            )
            command = run_mock.call_args.args[0]
            input_directory = Path(command[command.index("--input-dir") + 1])
            self.assertRegex(input_directory.name, r"^tts_chunks_[0-9a-f]{12}$")
            self.assertTrue((input_directory / "tts_chunk_0001.txt").is_file())
            self.assertEqual(edge_mock.call_args.kwargs["start_chunk"], 1)

    def test_tts_failure_keeps_text_and_marks_text_only(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work_directory = root / "work"
            output_directory = root / "output"
            work_directory.mkdir()
            output_directory.mkdir()
            clean_text = output_directory / "clean_text.txt"
            clean_text.write_text(
                "Bu metin ses üretilemese de korunur. " * 30,
                encoding="utf-8",
            )
            store = JobStateStore(work_directory)
            state = JobState(
                job_id="job-1",
                pdf_file="book.pdf",
                pdf_sha256="abc123",
                start_page=1,
                end_page=1,
                status="text_completed",
                outputs={"clean_text": str(clean_text)},
            )
            store.save(state)

            process_result = type("Result", (), {"returncode": 1})()
            with patch(
                "podcast_from_pdf.subprocess.run",
                return_value=process_result,
            ) as run_mock, patch(
                "podcast_from_pdf.generate_edge_tts",
                side_effect=RuntimeError("Edge unavailable"),
            ):
                return_code = run_tts_stage(
                    clean_text_file=clean_text,
                    work_directory=work_directory,
                    output_directory=output_directory,
                    state_store=store,
                    state=state,
                )

            self.assertEqual(return_code, 1)
            self.assertEqual(store.load().status, "completed_text_only")
            self.assertTrue(clean_text.exists())
            command = run_mock.call_args.args[0]
            self.assertIn("--job-dir", command)
            self.assertNotIn("GEMINI_API_KEY", " ".join(command))

    def test_edge_output_completes_job_after_gemini_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work_directory = root / "work"
            output_directory = root / "output"
            work_directory.mkdir()
            output_directory.mkdir()
            clean_text = output_directory / "clean_text.txt"
            clean_text.write_text("Türkçe metin. " * 50, encoding="utf-8")
            store = JobStateStore(work_directory)
            state = JobState(
                job_id="job-1",
                pdf_file="book.pdf",
                pdf_sha256="abc123",
                start_page=1,
                end_page=1,
                status="text_completed",
            )
            store.save(state)
            process_result = type("Result", (), {"returncode": 1})()

            def fake_edge(**kwargs):
                kwargs["output_directory"].mkdir(parents=True, exist_ok=True)
                (
                    kwargs["output_directory"] / "tts_chunk_0001.mp3"
                ).write_bytes(b"ID3" + b"\x00" * 200)
                kwargs["final_file"].write_bytes(b"ID3" + b"\x00" * 200)
                return {
                    "total_chunks": 1,
                    "source_total_chunks": 1,
                    "completed_chunks": 1,
                    "all_chunks_completed": True,
                    "final_file": str(kwargs["final_file"]),
                }

            def fake_subprocess_run(command, **_kwargs):
                if Path(command[1]).name == "merge_existing_tts_audio.py":
                    output_audio = Path(
                        command[command.index("--output-audio") + 1]
                    )
                    output_audio.parent.mkdir(parents=True, exist_ok=True)
                    output_audio.write_bytes(b"RIFF" + b"\x00" * 100)
                    return type("Result", (), {"returncode": 0})()
                return process_result

            with patch(
                "podcast_from_pdf.subprocess.run",
                side_effect=fake_subprocess_run,
            ), patch(
                "podcast_from_pdf.generate_edge_tts",
                side_effect=fake_edge,
            ):
                run_tts_stage(
                    clean_text_file=clean_text,
                    work_directory=work_directory,
                    output_directory=output_directory,
                    state_store=store,
                    state=state,
                )

            reloaded = store.load()
            self.assertEqual(reloaded.status, "completed")
            self.assertTrue(Path(reloaded.outputs["podcast"]).is_file())
            self.assertEqual(
                Path(reloaded.outputs["podcast"]).name,
                "book_1-1_edge_merged.wav",
            )
            self.assertTrue(
                Path(reloaded.outputs["podcast_edge"]).is_file()
            )
            self.assertEqual(
                Path(reloaded.outputs["podcast_edge"]).name,
                "book_1-1_edge.mp3",
            )

    def test_edge_output_is_generated_after_gemini_success(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work_directory = root / "work"
            output_directory = root / "output"
            work_directory.mkdir()
            output_directory.mkdir()
            clean_text = output_directory / "clean_text.txt"
            clean_text.write_text("Türkçe metin. " * 50, encoding="utf-8")
            store = JobStateStore(work_directory)
            state = JobState(
                job_id="job-1",
                pdf_file="book.pdf",
                pdf_sha256="abc123",
                start_page=1,
                end_page=1,
                status="text_completed",
            )
            store.save(state)
            process_result = type("Result", (), {"returncode": 0})()

            def fake_edge(**kwargs):
                kwargs["output_directory"].mkdir(parents=True, exist_ok=True)
                (
                    kwargs["output_directory"] / "tts_chunk_0001.mp3"
                ).write_bytes(b"ID3" + b"\x00" * 200)
                kwargs["final_file"].write_bytes(b"ID3" + b"\x00" * 200)
                return {
                    "total_chunks": 1,
                    "source_total_chunks": 1,
                    "completed_chunks": 1,
                    "all_chunks_completed": True,
                    "final_file": str(kwargs["final_file"]),
                }

            with patch(
                "podcast_from_pdf.subprocess.run",
                return_value=process_result,
            ), patch(
                "podcast_from_pdf.generate_edge_tts",
                side_effect=fake_edge,
            ) as edge_mock:
                return_code = run_tts_stage(
                    clean_text_file=clean_text,
                    work_directory=work_directory,
                    output_directory=output_directory,
                    state_store=store,
                    state=state,
                )

            self.assertEqual(edge_mock.call_args.kwargs["start_chunk"], 1)
            reloaded = store.load()
            self.assertEqual(reloaded.status, "completed")
            self.assertTrue(
                Path(reloaded.outputs["podcast_edge"]).is_file()
            )

    def test_edge_output_is_generated_after_gemini_quota(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work_directory = root / "work"
            output_directory = root / "output"
            work_directory.mkdir()
            output_directory.mkdir()
            clean_text = output_directory / "clean_text.txt"
            clean_text.write_text("Türkçe metin. " * 50, encoding="utf-8")
            store = JobStateStore(work_directory)
            state = JobState(
                job_id="job-1",
                pdf_file="book.pdf",
                pdf_sha256="abc123",
                start_page=1,
                end_page=1,
                status="text_completed",
            )
            store.save(state)
            process_result = type("Result", (), {"returncode": 1})()

            def pause_for_quota(command, **_kwargs):
                if Path(command[1]).name == "batch_gemini_tts.py":
                    store.checkpoint(
                        state,
                        status="paused_quota",
                        stage="tts_generating",
                        paused_provider="gemini_tts",
                    )
                    return process_result
                return type("Result", (), {"returncode": 0})()

            def fake_edge(**kwargs):
                kwargs["output_directory"].mkdir(parents=True, exist_ok=True)
                (
                    kwargs["output_directory"] / "tts_chunk_0001.mp3"
                ).write_bytes(b"ID3" + b"\x00" * 200)
                kwargs["final_file"].write_bytes(b"ID3" + b"\x00" * 200)
                return {
                    "total_chunks": 1,
                    "source_total_chunks": 1,
                    "completed_chunks": 1,
                    "all_chunks_completed": True,
                    "final_file": str(kwargs["final_file"]),
                }

            with patch(
                "podcast_from_pdf.subprocess.run",
                side_effect=pause_for_quota,
            ), patch(
                "podcast_from_pdf.generate_edge_tts",
                side_effect=fake_edge,
            ) as edge_mock:
                return_code = run_tts_stage(
                    clean_text_file=clean_text,
                    work_directory=work_directory,
                    output_directory=output_directory,
                    state_store=store,
                    state=state,
                )

            self.assertEqual(edge_mock.call_args.kwargs["start_chunk"], 1)
            self.assertEqual(return_code, 0)
            reloaded = store.load()
            self.assertEqual(reloaded.status, "completed")
            self.assertTrue(
                Path(reloaded.outputs["podcast_edge"]).is_file()
            )

    def test_edge_failure_is_recorded_after_gemini_completion(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work_directory = root / "work"
            output_directory = root / "output"
            work_directory.mkdir()
            output_directory.mkdir()
            clean_text = output_directory / "clean_text.txt"
            clean_text.write_text("Türkçe metin. " * 50, encoding="utf-8")
            store = JobStateStore(work_directory)
            state = JobState(
                job_id="job-1",
                pdf_file="book.pdf",
                pdf_sha256="abc123",
                start_page=1,
                end_page=1,
                status="text_completed",
            )
            store.save(state)
            process_result = type("Result", (), {"returncode": 0})()

            def complete_gemini(_command, **_kwargs):
                store.checkpoint(state, status="completed", stage="completed")
                return process_result

            with patch(
                "podcast_from_pdf.subprocess.run",
                side_effect=complete_gemini,
            ), patch(
                "podcast_from_pdf.generate_edge_tts",
                side_effect=RuntimeError("Edge unavailable"),
            ):
                return_code = run_tts_stage(
                    clean_text_file=clean_text,
                    work_directory=work_directory,
                    output_directory=output_directory,
                    state_store=store,
                    state=state,
                )

            reloaded = store.load()
            self.assertEqual(return_code, 1)
            self.assertEqual(reloaded.status, "edge_tts_failed")
            self.assertEqual(reloaded.last_error_type, "edge_tts_unavailable")

    def test_target_minutes_is_forwarded_to_edge_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work_directory = root / "work"
            output_directory = root / "output"
            work_directory.mkdir()
            output_directory.mkdir()
            clean_text = output_directory / "clean_text.txt"
            clean_text.write_text("Türkçe metin. " * 50, encoding="utf-8")
            store = JobStateStore(work_directory)
            state = JobState(
                job_id="job-1",
                pdf_file="book.pdf",
                pdf_sha256="abc123",
                start_page=1,
                end_page=1,
                status="text_completed",
            )
            store.save(state)
            process_result = type("Result", (), {"returncode": 1})()

            with patch(
                "podcast_from_pdf.subprocess.run",
                return_value=process_result,
            ), patch(
                "podcast_from_pdf.generate_edge_tts",
                side_effect=RuntimeError("Edge unavailable"),
            ) as edge_mock:
                run_tts_stage(
                    clean_text_file=clean_text,
                    work_directory=work_directory,
                    output_directory=output_directory,
                    state_store=store,
                    state=state,
                    target_minutes=15,
                    words_per_minute=140,
                )

            self.assertEqual(edge_mock.call_args.kwargs["target_minutes"], 15)
            self.assertEqual(edge_mock.call_args.kwargs["words_per_minute"], 140)
            self.assertEqual(store.load().status, "completed_text_only")


if __name__ == "__main__":
    unittest.main()