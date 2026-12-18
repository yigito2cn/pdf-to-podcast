from __future__ import annotations

import json
import math
import os
import queue
import signal
import shutil
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from dotenv import dotenv_values

from copy_output_to_cloud import DEFAULT_DESTINATION
from pipeline.app_paths import (
    get_data_directory,
    get_project_directory,
    pipeline_script_command,
)
from pipeline.credentials import API_KEYS as CREDENTIAL_API_KEYS
from pipeline.credentials import store_api_keys
from pipeline.output_names import book_name, output_prefix


PROJECT_DIR = get_project_directory()
DATA_DIRECTORY = get_data_directory()
WORK_ROOT = DATA_DIRECTORY / "work"
OUTPUT_ROOT = DATA_DIRECTORY / "output"
API_KEYS = ("GEMINI_API_KEY", "GROQ_API_KEY")
PRESERVE_API_KEYS_ENV = "PDF_TO_PODCAST_PRESERVE_API_KEYS"
DEFAULT_EDGE_VOICE = "tr-TR-EmelNeural"
GEMINI_API_KEY_URL = "https://aistudio.google.com/apikey"
GROQ_API_KEY_URL = "https://console.groq.com/keys"
GITHUB_REPOSITORY_URL = "https://github.com/yigito2cn/pdf-to-podcast"
SUPPORT_EMAIL = "yigit.ozcan1992@outlook.com"
COPYRIGHT_NOTICE = "Copyright (C) 2026 Yigit Ozcan"
STATUS_LABELS = {
    "created": "Oluşturuldu",
    "precleaned": "Metin çıkarıldı",
    "text_cleaning": "Metin temizleniyor",
    "text_completed": "Metin tamamlandı",
    "tts_chunked": "Ses parçaları hazır",
    "running": "Çalışıyor",
    "paused_quota": "Kota nedeniyle duraklatıldı",
    "completed": "Tamamlandı",
    "completed_text_only": "Metin tamamlandı",
    "edge_tts_failed": "Edge TTS başarısız",
}


@dataclass(frozen=True)
class JobRecord:
    work_directory: Path
    state: dict[str, Any]

    @property
    def job_id(self) -> str:
        return str(self.state["job_id"])

    @property
    def output_directory(self) -> Path:
        return OUTPUT_ROOT / book_name(str(self.state["pdf_file"]))


def load_job_records(
    work_root: Path = WORK_ROOT,
) -> tuple[list[JobRecord], list[str]]:
    records = []
    errors = []
    for status_file in work_root.glob("*/job_status.json"):
        try:
            state = json.loads(status_file.read_text(encoding="utf-8"))
            required_fields = {
                "job_id",
                "pdf_file",
                "start_page",
                "end_page",
                "status",
                "stage",
            }
            if not isinstance(state, dict) or not required_fields.issubset(state):
                raise ValueError("Gerekli job alanları bulunamadı.")
            records.append(
                JobRecord(
                    work_directory=status_file.parent,
                    state=state,
                )
            )
        except (OSError, UnicodeError, ValueError) as error:
            errors.append(f"{status_file}: {error}")

    records.sort(
        key=lambda record: str(record.state.get("updated_at", "")),
        reverse=True,
    )
    return records, errors


def job_progress(state: dict[str, Any]) -> str:
    stage = str(state.get("stage", ""))
    if "tts" in stage and state.get("tts_chunks_total"):
        return (
            f"{state.get('tts_chunks_completed', 0)}/"
            f"{state['tts_chunks_total']} ses parçası"
        )
    if state.get("text_chunks_total"):
        return (
            f"{state.get('text_chunks_completed', 0)}/"
            f"{state['text_chunks_total']} metin parçası"
        )
    return "—"


def parse_target_minutes(value: str) -> float | None:
    if not value.strip():
        return None
    target_minutes = float(value)
    if not math.isfinite(target_minutes) or target_minutes <= 0:
        raise ValueError("Hedef süre sıfırdan büyük ve sonlu olmalıdır.")
    return target_minutes


def existing_output_files(
    output_directory: Path,
    outputs: dict[str, Any],
    prefix: str | None = None,
) -> list[Path]:
    if prefix is not None:
        candidates = sorted(output_directory.glob(f"{prefix}_*"))
        candidates.extend(Path(str(value)) for value in outputs.values() if value)
        return list(dict.fromkeys(path for path in candidates if path.is_file()))
    candidates = [
        output_directory / "clean_text.txt",
        output_directory / "readaloud.pdf",
        output_directory / "podcast.wav",
        output_directory / "podcast.mp4",
        output_directory / "podcast.srt",
        output_directory / "podcast_partial.wav",
        output_directory / "podcast_partial.mp4",
        output_directory / "podcast_partial.srt",
        output_directory / "podcast_edge.mp3",
        output_directory / "podcast_edge.mp4",
        output_directory / "podcast_edge.srt",
        output_directory / "podcast_edge_partial.mp3",
        output_directory / "podcast_edge_partial.mp4",
        output_directory / "podcast_edge_partial.srt",
    ]
    candidates.extend(
        path
        for path in sorted(output_directory.rglob("*"))
        if path.is_file() and path.suffix.casefold() == ".mp3"
    )
    candidates.extend(Path(str(value)) for value in outputs.values() if value)
    return list(dict.fromkeys(path for path in candidates if path.is_file()))


def open_with_default_application(path: Path) -> None:
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
        return

    opener = "open" if sys.platform == "darwin" else "xdg-open"
    subprocess.Popen(
        [opener, str(path)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


class PodcastApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("PDF to Podcast")
        self.root.geometry("1020x760")
        self.root.minsize(820, 620)

        self.process: subprocess.Popen[str] | None = None
        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.requested_stop: str | None = None
        self.active_command: list[str] | None = None
        self.active_environment: dict[str, str] | None = None
        self.active_work_directory: Path | None = None
        self.paused_command: list[str] | None = None
        self.paused_environment: dict[str, str] | None = None
        self.paused_work_directory: Path | None = None
        self.records_by_item: dict[str, JobRecord] = {}
        self.selected_record: JobRecord | None = None
        self.output_files: list[Path] = []
        self.cloud_directory_to_open: Path | None = None
        self.active_process_cloud_directory: Path | None = None
        self.secret_values: list[str] = []

        self._create_widgets()
        self.refresh_history()
        self.root.after(150, self._process_events)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _create_widgets(self) -> None:
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=12)

        self.new_tab = ttk.Frame(self.notebook, padding=12)
        self.history_tab = ttk.Frame(self.notebook, padding=12)
        self.outputs_tab = ttk.Frame(self.notebook, padding=12)
        self.about_tab = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(self.new_tab, text="Yeni İş")
        self.notebook.add(self.history_tab, text="Geçmiş ve Devam")
        self.notebook.add(self.outputs_tab, text="Çıktılar")
        self.notebook.add(self.about_tab, text="Hakkında & Destek")

        self._create_new_job_tab()
        self._create_history_tab()
        self._create_outputs_tab()
        self._create_about_tab()

    def _create_new_job_tab(self) -> None:
        tab = self.new_tab
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(12, weight=1)

        ttk.Label(tab, text="PDF dosyası").grid(
            row=0, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.pdf_path = tk.StringVar()
        ttk.Entry(tab, textvariable=self.pdf_path).grid(
            row=0, column=1, sticky="ew", pady=5
        )
        ttk.Button(tab, text="Gözat...", command=self._browse_pdf).grid(
            row=0, column=2, padx=(8, 0), pady=5
        )

        ttk.Label(tab, text="Başlangıç sayfası").grid(
            row=1, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.start_page = tk.StringVar(value="1")
        ttk.Spinbox(
            tab, from_=1, to=1000000, textvariable=self.start_page, width=12
        ).grid(row=1, column=1, sticky="w", pady=5)

        ttk.Label(tab, text="Bitiş sayfası").grid(
            row=2, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.end_page = tk.StringVar(value="1")
        ttk.Spinbox(
            tab, from_=1, to=1000000, textvariable=self.end_page, width=12
        ).grid(row=2, column=1, sticky="w", pady=5)

        ttk.Label(tab, text="Gemini API anahtarı").grid(
            row=3, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.gemini_key = tk.StringVar(
            value=os.environ.get("GEMINI_API_KEY", "")
        )
        ttk.Entry(tab, textvariable=self.gemini_key, show="*").grid(
            row=3, column=1, sticky="ew", pady=5
        )
        ttk.Button(
            tab,
            text="Oluştur",
            command=self._open_gemini_api_key_page,
        ).grid(row=3, column=2, padx=(8, 0), pady=5)

        ttk.Label(tab, text="Groq API anahtarı (isteğe bağlı)").grid(
            row=4, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.groq_key = tk.StringVar(value=os.environ.get("GROQ_API_KEY", ""))
        ttk.Entry(tab, textvariable=self.groq_key, show="*").grid(
            row=4, column=1, sticky="ew", pady=5
        )
        ttk.Button(
            tab,
            text="Oluştur",
            command=self._open_groq_api_key_page,
        ).grid(row=4, column=2, padx=(8, 0), pady=5)
        ttk.Label(
            tab,
            text="Groq anahtarı isteğe bağlıdır; oluşturma bağlantısı yanındadır.",
        ).grid(row=5, column=1, sticky="w", pady=(0, 5))

        ttk.Label(tab, text="Hedef ses süresi (dakika)").grid(
            row=6, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.target_minutes = tk.StringVar()
        ttk.Entry(tab, textvariable=self.target_minutes, width=12).grid(
            row=6, column=1, sticky="w", pady=5
        )

        ttk.Label(tab, text="Türkçe ses").grid(
            row=7, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.voice = tk.StringVar(value=DEFAULT_EDGE_VOICE)
        ttk.Combobox(
            tab,
            textvariable=self.voice,
            values=("tr-TR-EmelNeural", "tr-TR-AhmetNeural"),
            state="readonly",
            width=26,
        ).grid(row=7, column=1, sticky="w", pady=5)

        ttk.Label(tab, text="Bulut çıktı klasörü").grid(
            row=8, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.cloud_output_directory = tk.StringVar(
            value=str(DEFAULT_DESTINATION)
        )
        ttk.Entry(tab, textvariable=self.cloud_output_directory).grid(
            row=8, column=1, sticky="ew", pady=5
        )
        ttk.Button(
            tab,
            text="Gözat...",
            command=self._browse_cloud_output_directory,
        ).grid(row=8, column=2, padx=(8, 0), pady=5)

        controls = ttk.Frame(tab)
        controls.grid(row=9, column=0, columnspan=3, sticky="ew", pady=(10, 5))
        controls.columnconfigure(4, weight=1)
        self.start_button = ttk.Button(
            controls, text="İşi Başlat", command=self.start_new_job
        )
        self.start_button.grid(row=0, column=0, padx=(0, 6))
        self.pause_button = ttk.Button(
            controls,
            text="Duraklat",
            command=self.pause_job,
            state="disabled",
        )
        self.pause_button.grid(row=0, column=1, padx=6)
        self.resume_button = ttk.Button(
            controls,
            text="Devam Et",
            command=self.resume_paused_job,
            state="disabled",
        )
        self.resume_button.grid(row=0, column=2, padx=6)
        self.cancel_button = ttk.Button(
            controls,
            text="İptal",
            command=self.cancel_job,
            state="disabled",
        )
        self.cancel_button.grid(row=0, column=3, padx=6)
        self.progress = ttk.Progressbar(
            controls, mode="indeterminate", length=180
        )
        self.progress.grid(row=0, column=4, sticky="e", padx=(12, 0))

        self.status_text = tk.StringVar(value="Hazır")
        ttk.Label(tab, textvariable=self.status_text).grid(
            row=10, column=0, columnspan=3, sticky="w", pady=(0, 5)
        )
        ttk.Label(tab, text="İşlem günlüğü").grid(
            row=11, column=0, columnspan=3, sticky="w", pady=(5, 3)
        )
        self.log = tk.Text(tab, height=13, wrap="word", state="disabled")
        self.log.grid(row=12, column=0, columnspan=3, sticky="nsew")

    def _create_history_tab(self) -> None:
        tab = self.history_tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)
        columns = (
            "id",
            "pdf",
            "pages",
            "status",
            "stage",
            "progress",
            "updated",
        )
        self.history = ttk.Treeview(
            tab, columns=columns, show="headings", selectmode="browse"
        )
        headings = {
            "id": ("İş Kimliği", 105),
            "pdf": ("PDF", 210),
            "pages": ("Sayfalar", 85),
            "status": ("Durum", 160),
            "stage": ("Aşama", 120),
            "progress": ("İlerleme", 130),
            "updated": ("Güncellendi", 145),
        }
        for column, (title, width) in headings.items():
            self.history.heading(column, text=title)
            self.history.column(column, width=width, minwidth=70)
        scrollbar = ttk.Scrollbar(
            tab, orient="vertical", command=self.history.yview
        )
        self.history.configure(yscrollcommand=scrollbar.set)
        self.history.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.history.bind("<<TreeviewSelect>>", self._history_selection_changed)
        self.history.bind("<Double-1>", lambda _event: self.resume_selected_job())

        actions = ttk.Frame(tab)
        actions.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(
            actions, text="Yenile", command=self.refresh_history
        ).pack(side="left")
        ttk.Button(
            actions,
            text="Seçili İşi Devam Ettir",
            command=self.resume_selected_job,
        ).pack(side="left", padx=8)
        ttk.Label(
            actions,
            text="Yeni İş sekmesindeki API anahtarları devam işinde de kullanılır.",
        ).pack(side="left", padx=8)

    def _create_outputs_tab(self) -> None:
        tab = self.outputs_tab
        tab.columnconfigure(0, weight=1)
        ttk.Label(
            tab,
            text="Geçmiş sekmesinden bir iş seçerek dosyalarını görüntüleyin.",
        ).grid(row=0, column=0, sticky="w", pady=(0, 10))
        self.output_directory_text = tk.StringVar(value="İş seçilmedi")
        ttk.Label(
            tab, textvariable=self.output_directory_text, wraplength=900
        ).grid(row=1, column=0, sticky="w", pady=(0, 12))
        self.output_list = ttk.Frame(tab)
        self.output_list.grid(row=2, column=0, sticky="ew")
        actions = ttk.Frame(tab)
        actions.grid(row=3, column=0, sticky="w", pady=(16, 0))
        ttk.Button(
            actions,
            text="Çıktı klasörünü aç",
            command=self._open_output_directory,
        ).pack(side="left")
        self.open_cloud_button = ttk.Button(
            actions,
            text="Cloud klasörünü aç",
            command=self._open_cloud_directory,
            state="disabled",
        )
        self.open_cloud_button.pack(side="left", padx=(8, 0))

    def _create_about_tab(self) -> None:
        tab = self.about_tab
        ttk.Label(
            tab,
            text="PDF to Podcast",
            font=("TkDefaultFont", 16, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(8, 16))
        ttk.Label(tab, text=COPYRIGHT_NOTICE).grid(
            row=1, column=0, sticky="w", pady=4
        )
        ttk.Label(
            tab,
            text=(
                "Bir sorunla karşılaşırsanız veya destek gerekiyorsa "
                "e-posta gönderebilirsiniz:"
            ),
            wraplength=800,
        ).grid(row=2, column=0, sticky="w", pady=(18, 4))
        ttk.Label(tab, text=SUPPORT_EMAIL).grid(
            row=3, column=0, sticky="w", pady=4
        )
        actions = ttk.Frame(tab)
        actions.grid(row=4, column=0, sticky="w", pady=(8, 0))
        ttk.Button(
            actions,
            text="E-posta gönder",
            command=self._open_support_email,
        ).pack(side="left")
        ttk.Button(
            actions,
            text="GitHub deposunu aç",
            command=lambda: self._open_external_link(GITHUB_REPOSITORY_URL),
        ).pack(side="left", padx=(8, 0))

    def _open_external_link(self, url: str) -> None:
        if not webbrowser.open(url):
            messagebox.showerror(
                "Bağlantı açılamadı",
                "Sistemde bağlantıyı açacak bir uygulama bulunamadı.",
                parent=self.root,
            )

    def _open_support_email(self) -> None:
        self._open_external_link(f"mailto:{SUPPORT_EMAIL}")

    def _open_gemini_api_key_page(self) -> None:
        self._open_external_link(GEMINI_API_KEY_URL)

    def _open_groq_api_key_page(self) -> None:
        self._open_external_link(GROQ_API_KEY_URL)

    def _browse_pdf(self) -> None:
        path = filedialog.askopenfilename(
            title="Podcast'e dönüştürülecek PDF'yi seçin",
            filetypes=(("PDF dosyaları", "*.pdf"), ("Tüm dosyalar", "*.*")),
        )
        if path:
            self.pdf_path.set(path)

    def _browse_cloud_output_directory(self) -> None:
        current_directory = Path(
            self.cloud_output_directory.get().strip()
        ).expanduser()
        if not current_directory.is_dir():
            current_directory = (
                current_directory.parent
                if current_directory.parent.is_dir()
                else PROJECT_DIR
            )
        path = filedialog.askdirectory(
            title="Bulut çıktılarının kopyalanacağı klasörü seçin",
            initialdir=str(current_directory),
            mustexist=False,
        )
        if path:
            self.cloud_output_directory.set(path)

    def _append_log(self, text: str) -> None:
        for secret in self.secret_values:
            if secret:
                text = text.replace(secret, "[gizlendi]")
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")

    def _build_environment(self) -> dict[str, str]:
        if getattr(sys, "frozen", False) and sys.platform == "darwin":
            missing_media_tools = [
                tool
                for tool in ("ffmpeg", "ffprobe")
                if shutil.which(tool) is None
            ]
            if missing_media_tools:
                raise RuntimeError(
                    "FFmpeg bulunamadı. Terminal'de "
                    "`brew install ffmpeg` komutunu çalıştırıp uygulamayı "
                    "yeniden açın."
                )
        environment = os.environ.copy()
        environment["PYTHONUNBUFFERED"] = "1"
        environment["PYTHONIOENCODING"] = "utf-8"
        project_values = dotenv_values(PROJECT_DIR / ".env")
        user_values = {
            "GEMINI_API_KEY": self.gemini_key.get().strip(),
            "GROQ_API_KEY": self.groq_key.get().strip(),
        }
        self.secret_values = [
            value for value in user_values.values() if value
        ]

        if any(user_values.values()):
            for key in API_KEYS:
                if key not in environment and project_values.get(key):
                    environment[key] = str(project_values[key])
            for key, value in user_values.items():
                if value:
                    environment[key] = value
            environment[PRESERVE_API_KEYS_ENV] = "1"
        else:
            environment.pop(PRESERVE_API_KEYS_ENV, None)

        for key in API_KEYS:
            value = environment.get(key) or project_values.get(key)
            if value:
                self.secret_values.append(str(value))
        if getattr(sys, "frozen", False):
            credential_values = {
                key: environment.get(key)
                or str(project_values.get(key) or "")
                for key in CREDENTIAL_API_KEYS
            }
            if credential_values["GEMINI_API_KEY"]:
                store_api_keys(credential_values)
        return environment

    def _build_new_job_command(self) -> list[str]:
        pdf_file = Path(self.pdf_path.get().strip()).expanduser()
        if not pdf_file.is_file():
            raise ValueError("Geçerli bir PDF dosyası seçin.")
        start_page = int(self.start_page.get())
        end_page = int(self.end_page.get())
        if start_page < 1 or end_page < start_page:
            raise ValueError("Sayfa aralığını kontrol edin.")

        command = pipeline_script_command(
            "podcast_from_pdf",
            (
                "--pdf",
                str(pdf_file.resolve()),
                "--start-page",
                str(start_page),
                "--end-page",
                str(end_page),
                "--edge-voice",
                self.voice.get().strip() or DEFAULT_EDGE_VOICE,
            ),
        )
        command.extend(
            self._cloud_output_arguments(
                self.cloud_output_directory.get()
            )
        )
        target_minutes = parse_target_minutes(self.target_minutes.get())
        if target_minutes is not None:
            command.extend(("--target-minutes", str(target_minutes)))
        return command

    @staticmethod
    def _cloud_output_arguments(value: str) -> tuple[str, str]:
        value = value.strip()
        if not value:
            raise ValueError("Bulut çıktı klasörünü belirtin.")
        return (
            "--cloud-output-dir",
            str(Path(value).expanduser().resolve()),
        )

    def start_new_job(self) -> None:
        if self.process is not None:
            return
        try:
            command = self._build_new_job_command()
            self._launch(command, self._build_environment())
        except (ValueError, OSError) as error:
            messagebox.showerror("İş başlatılamadı", str(error), parent=self.root)

    def _launch(
        self,
        command: list[str],
        environment: dict[str, str],
        work_directory: Path | None = None,
    ) -> None:
        if self.process is not None:
            messagebox.showinfo(
                "İşlem sürüyor",
                "Yeni bir iş başlatmadan önce çalışan işi duraklatın veya iptal edin.",
                parent=self.root,
            )
            return
        creationflags = (
            subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        )
        try:
            process = subprocess.Popen(
                command,
                cwd=DATA_DIRECTORY,
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creationflags,
                start_new_session=os.name != "nt",
            )
        except OSError as error:
            messagebox.showerror("İş başlatılamadı", str(error), parent=self.root)
            return

        self.process = process
        self.active_process_cloud_directory = None
        self._set_cloud_directory(None)
        self.requested_stop = None
        self.active_command = command
        self.active_environment = environment
        self.active_work_directory = work_directory
        self.start_button.configure(state="disabled")
        self.pause_button.configure(state="normal")
        self.cancel_button.configure(state="normal")
        self.resume_button.configure(state="disabled")
        self.progress.start(12)
        self.status_text.set("İşlem çalışıyor...")
        threading.Thread(
            target=self._read_process_output,
            args=(process,),
            daemon=True,
        ).start()

    def _read_process_output(self, process: subprocess.Popen[str]) -> None:
        if process.stdout is not None:
            for line in process.stdout:
                self.events.put(("output", line))
        self.events.put(("exit", process.wait()))

    def pause_job(self) -> None:
        self._request_stop("pause")

    def cancel_job(self) -> None:
        if messagebox.askyesno(
            "İşlemi iptal et",
            "Çalışan işlem durdurulsun mu? Tamamlanan ara dosyalar korunur.",
            parent=self.root,
        ):
            self._request_stop("cancel")

    def _request_stop(self, reason: str) -> None:
        if self.process is None:
            return
        self.requested_stop = reason
        try:
            if os.name == "nt":
                self.process.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                os.killpg(self.process.pid, signal.SIGINT)
        except OSError as error:
            self.requested_stop = None
            self._append_log(f"\nDurdurma isteği gönderilemedi: {error}\n")
            return
        self.pause_button.configure(state="disabled")
        self.cancel_button.configure(state="disabled")
        action = "Duraklatma" if reason == "pause" else "İptal"
        self.status_text.set(f"{action} isteği gönderildi...")

    def resume_paused_job(self) -> None:
        if self.paused_command is None or self.paused_environment is None:
            return
        self._launch(
            self.paused_command,
            self.paused_environment,
            self.paused_work_directory,
        )
        if self.process is not None:
            self.paused_command = None
            self.paused_environment = None
            self.paused_work_directory = None

    def resume_selected_job(self) -> None:
        selection = self.history.selection()
        if not selection:
            messagebox.showinfo(
                "İş seçilmedi",
                "Devam ettirmek için geçmişten bir iş seçin.",
                parent=self.root,
            )
            return
        record = self.records_by_item[selection[0]]
        state = record.state
        pdf_file = Path(str(state["pdf_file"]))
        command = pipeline_script_command("podcast_from_pdf")
        prefix = output_prefix(
            str(state["pdf_file"]), int(state["start_page"]), int(state["end_page"])
        )
        clean_text_file = record.output_directory / f"{prefix}_clean_text.txt"
        outputs = state.get("outputs", {})
        recorded_clean_text = (
            outputs.get("clean_text") if isinstance(outputs, dict) else None
        )
        if not clean_text_file.is_file() and recorded_clean_text:
            clean_text_file = Path(str(recorded_clean_text))
        stage = str(state.get("stage", ""))
        status = str(state.get("status", ""))
        text_ready_for_tts = clean_text_file.is_file() and (
            status
            in {
                "text_completed",
                "completed_text_only",
                "tts_chunked",
                "completed",
            }
            or "tts" in stage
        )
        if pdf_file.is_file():
            command.extend(
                (
                    "--pdf",
                    str(pdf_file),
                    "--start-page",
                    str(state["start_page"]),
                    "--end-page",
                    str(state["end_page"]),
                )
            )
        elif text_ready_for_tts:
            command.extend(
                (
                    "--stage",
                    "tts",
                    "--job-dir",
                    str(record.work_directory),
                )
            )
        elif (record.work_directory / "precleaned_text.txt").is_file():
            command.extend(
                (
                    "--stage",
                    "text",
                    "--job-dir",
                    str(record.work_directory),
                )
            )
        else:
            messagebox.showerror(
                "Kaynak PDF bulunamadı",
                "PDF dosyası taşınmış ve devam etmek için gerekli ara metin "
                "bulunamadı.",
                parent=self.root,
            )
            return

        try:
            command.extend(
                self._cloud_output_arguments(
                    self.cloud_output_directory.get()
                )
            )
        except ValueError as error:
            messagebox.showerror(
                "Geçersiz bulut klasörü",
                str(error),
                parent=self.root,
            )
            return

        command.extend(
            (
                "--edge-voice",
                self.voice.get().strip() or DEFAULT_EDGE_VOICE,
            )
        )
        try:
            target_minutes = parse_target_minutes(self.target_minutes.get())
            if target_minutes is not None:
                command.extend(("--target-minutes", str(target_minutes)))
        except ValueError as error:
            messagebox.showerror("Geçersiz hedef süre", str(error), parent=self.root)
            return

        self.selected_record = record
        self._launch(
            command,
            self._build_environment(),
            work_directory=record.work_directory,
        )

    def _process_events(self) -> None:
        while True:
            try:
                event, value = self.events.get_nowait()
            except queue.Empty:
                break
            if event == "output":
                line = str(value)
                self._append_log(line)
                prefix = "Çalışma klasörü:"
                if prefix in line:
                    self.active_work_directory = Path(
                        line.split(prefix, 1)[1].strip()
                    )
                cloud_prefix = "Dosyalar kopyalandı:"
                if cloud_prefix in line:
                    self.active_process_cloud_directory = Path(
                        line.split(cloud_prefix, 1)[1].strip()
                    )
                    self._set_cloud_directory(
                        self.active_process_cloud_directory
                    )
            elif event == "exit":
                self._handle_process_exit(int(value))

        if self.process is not None and self.active_work_directory is not None:
            status_file = self.active_work_directory / "job_status.json"
            if status_file.is_file():
                try:
                    state = json.loads(status_file.read_text(encoding="utf-8"))
                    status = STATUS_LABELS.get(
                        str(state.get("status")),
                        str(state.get("status", "Bilinmeyen durum")),
                    )
                    progress = job_progress(state)
                    self.status_text.set(
                        f"{status} — {state.get('stage', '—')} — {progress}"
                    )
                    self._refresh_selected_output_state()
                except (OSError, UnicodeError, json.JSONDecodeError) as error:
                    self._append_log(f"\nJob durumu okunamadı: {error}\n")

        self.root.after(1000, self._process_events)

    def _handle_process_exit(self, return_code: int) -> None:
        was_paused = self.requested_stop == "pause"
        self.process = None
        self.progress.stop()
        self.pause_button.configure(state="disabled")
        self.cancel_button.configure(state="disabled")
        self.start_button.configure(state="normal")
        self.requested_stop = None

        if was_paused and self.active_command and self.active_environment:
            self.paused_command = self.active_command
            self.paused_environment = self.active_environment
            self.paused_work_directory = self.active_work_directory
            self.resume_button.configure(state="normal")
            self.status_text.set(
                "Duraklatıldı. Devam Et düğmesiyle aynı iş sürdürülebilir."
            )
        elif return_code == 0:
            self.status_text.set("İşlem tamamlandı.")
        else:
            self.status_text.set(
                f"İşlem sonlandı (çıkış kodu: {return_code}). Geçmişten "
                "devam ettirebilirsiniz."
            )

        self._set_cloud_directory(self.active_process_cloud_directory)
        self.active_process_cloud_directory = None

        self.active_command = None
        self.active_environment = None
        self.refresh_history()

    def refresh_history(self) -> None:
        records, errors = load_job_records()
        for item in self.history.get_children():
            self.history.delete(item)
        self.records_by_item.clear()
        for index, record in enumerate(records):
            state = record.state
            item = f"{record.job_id}-{index}"
            updated = str(state.get("updated_at", "")).replace("T", " ")
            if updated.endswith("+00:00"):
                updated = updated[:-6]
            self.history.insert(
                "",
                "end",
                iid=item,
                values=(
                    record.job_id,
                    Path(str(state["pdf_file"])).name,
                    f"{state['start_page']}-{state['end_page']}",
                    STATUS_LABELS.get(
                        str(state["status"]), str(state["status"])
                    ),
                    state["stage"],
                    job_progress(state),
                    updated[:19],
                ),
            )
            self.records_by_item[item] = record
        for error in errors:
            self._append_log(f"Geçmiş kaydı okunamadı: {error}\n")

    def _history_selection_changed(self, _event: tk.Event) -> None:
        selection = self.history.selection()
        if not selection:
            return
        self.selected_record = self.records_by_item[selection[0]]
        self._refresh_outputs()

    def _refresh_selected_output_state(self) -> None:
        if self.selected_record is None or self.active_work_directory is None:
            return
        if self.selected_record.work_directory == self.active_work_directory:
            records, _errors = load_job_records()
            updated = next(
                (
                    record
                    for record in records
                    if record.work_directory == self.active_work_directory
                ),
                None,
            )
            if (
                updated is not None
                and updated.state.get("updated_at")
                != self.selected_record.state.get("updated_at")
            ):
                self.selected_record = updated
                self._refresh_outputs()

    def _refresh_outputs(self) -> None:
        for widget in self.output_list.winfo_children():
            widget.destroy()
        record = self.selected_record
        if record is None:
            self.output_directory_text.set("İş seçilmedi")
            self.output_files = []
            self._set_cloud_directory(None)
            return

        output_directory = record.output_directory
        self.output_directory_text.set(str(output_directory))
        outputs = record.state.get("outputs", {})
        cloud_directory = (
            Path(str(outputs["cloud_output_directory"]))
            if isinstance(outputs, dict)
            and outputs.get("cloud_output_directory")
            else None
        )
        self._set_cloud_directory(cloud_directory)
        self.output_files = existing_output_files(
            output_directory,
            outputs if isinstance(outputs, dict) else {},
            output_prefix(
                str(record.state["pdf_file"]),
                int(record.state["start_page"]),
                int(record.state["end_page"]),
            ),
        )

        if not self.output_files:
            ttk.Label(
                self.output_list,
                text="Bu iş için henüz açılabilir çıktı dosyası yok.",
            ).pack(anchor="w", pady=4)
            return

        for path in self.output_files:
            row = ttk.Frame(self.output_list)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=path.name, width=32).pack(side="left")
            ttk.Label(row, text=str(path), wraplength=630).pack(
                side="left", fill="x", expand=True, padx=8
            )
            ttk.Button(
                row,
                text="Dışa Aktar...",
                command=lambda selected_path=path: self._export_path(selected_path),
            ).pack(side="right")
            ttk.Button(
                row,
                text="Aç",
                command=lambda selected_path=path: self._open_path(selected_path),
            ).pack(side="right", padx=(0, 6))

    def _export_path(self, path: Path) -> None:
        if not path.is_file():
            messagebox.showerror(
                "Dosya bulunamadı", str(path), parent=self.root
            )
            return
        destination = filedialog.asksaveasfilename(
            title="Çıktıyı dışa aktar",
            initialfile=path.name,
            defaultextension=path.suffix,
            filetypes=(("Tüm dosyalar", "*.*"),),
        )
        if not destination:
            return
        try:
            shutil.copy2(path, destination)
        except OSError as error:
            messagebox.showerror(
                "Çıktı aktarılamadı", str(error), parent=self.root
            )

    def _open_path(self, path: Path) -> None:
        if not path.is_file():
            messagebox.showerror(
                "Dosya bulunamadı", str(path), parent=self.root
            )
            return
        try:
            open_with_default_application(path)
        except (AttributeError, OSError) as error:
            messagebox.showerror("Dosya açılamadı", str(error), parent=self.root)

    def _open_output_directory(self) -> None:
        if self.selected_record is None:
            return
        directory = self.selected_record.output_directory
        if not directory.is_dir():
            messagebox.showerror(
                "Klasör bulunamadı", str(directory), parent=self.root
            )
            return
        try:
            open_with_default_application(directory)
        except (AttributeError, OSError) as error:
            messagebox.showerror("Klasör açılamadı", str(error), parent=self.root)

    def _set_cloud_directory(self, directory: Path | None) -> None:
        self.cloud_directory_to_open = directory
        can_open = (
            self.process is None
            and directory is not None
            and directory.is_dir()
        )
        self.open_cloud_button.configure(
            state="normal" if can_open else "disabled"
        )

    def _open_cloud_directory(self) -> None:
        directory = self.cloud_directory_to_open
        if directory is None or not directory.is_dir():
            messagebox.showerror(
                "Cloud klasörü bulunamadı",
                str(directory or ""),
                parent=self.root,
            )
            return
        try:
            open_with_default_application(directory)
        except (AttributeError, OSError) as error:
            messagebox.showerror(
                "Cloud klasörü açılamadı",
                str(error),
                parent=self.root,
            )

    def _close(self) -> None:
        if self.process is not None:
            if not messagebox.askyesno(
                "Uygulamayı kapat",
                "Bir işlem çalışıyor. Uygulama kapatılırsa işlem devam eder. "
                "Yine de kapatılsın mı?",
                parent=self.root,
            ):
                return
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    PodcastApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
