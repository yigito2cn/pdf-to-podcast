import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline.config import (
    PRESERVE_API_KEYS_ENV,
    load_project_environment,
    update_dotenv_value,
)


class ConfigTests(unittest.TestCase):
    def test_update_dotenv_value_preserves_unrelated_lines(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            dotenv_path = Path(temporary_directory) / ".env"
            dotenv_path.write_text(
                "GEMINI_API_KEY=secret\n"
                "# model setting\n"
                "GEMINI_TTS_MODEL=old-model\n"
                "OTHER=value\n",
                encoding="utf-8",
            )

            update_dotenv_value(
                dotenv_path, "GEMINI_TTS_MODEL", "working-model"
            )

            self.assertEqual(
                dotenv_path.read_text(encoding="utf-8"),
                "GEMINI_API_KEY=secret\n"
                "# model setting\n"
                "GEMINI_TTS_MODEL=working-model\n"
                "OTHER=value\n",
            )

    def test_update_dotenv_value_appends_missing_key(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            dotenv_path = Path(temporary_directory) / ".env"
            dotenv_path.write_text("EXISTING=value\n", encoding="utf-8")

            update_dotenv_value(dotenv_path, "NEW_KEY", "new-value")

            self.assertEqual(
                dotenv_path.read_text(encoding="utf-8"),
                "EXISTING=value\nNEW_KEY=new-value\n",
            )

    def test_cli_keys_are_not_overridden_by_dotenv(self) -> None:
        with patch.dict(
            os.environ,
            {PRESERVE_API_KEYS_ENV: "1", "GEMINI_API_KEY": "cli-key"},
            clear=True,
        ), patch("pipeline.config.load_dotenv", return_value=True) as loader:
            load_project_environment()

        loader.assert_called_once_with(dotenv_path=None, override=False)

    def test_direct_scripts_keep_legacy_dotenv_override(self) -> None:
        with patch.dict(os.environ, {}, clear=True), patch(
            "pipeline.config.load_dotenv", return_value=True
        ) as loader:
            load_project_environment()

        loader.assert_called_once_with(dotenv_path=None, override=True)


if __name__ == "__main__":
    unittest.main()