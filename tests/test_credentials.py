import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from pipeline.credentials import (
    import_api_keys_file,
    load_api_keys,
    store_api_keys,
)


@unittest.skipUnless(os.name == "nt", "Windows DPAPI is required")
class WindowsCredentialTests(unittest.TestCase):
    def test_dpapi_protects_and_restores_api_keys(self) -> None:
        test_values = {
            "GEMINI_API_KEY": "test-gemini-key-not-a-real-credential",
            "GROQ_API_KEY": "test-groq-key-not-a-real-credential",
        }
        with tempfile.TemporaryDirectory() as temporary_directory:
            credential_file = Path(temporary_directory) / "credentials.dat"
            store_api_keys(test_values, credential_file)

            encrypted = credential_file.read_bytes()

            self.assertNotIn(
                test_values["GEMINI_API_KEY"].encode(),
                encrypted,
            )
            self.assertNotIn(
                test_values["GROQ_API_KEY"].encode(),
                encrypted,
            )
            self.assertEqual(load_api_keys(credential_file), test_values)

    def test_import_removes_installer_temporary_key_file(self) -> None:
        test_gemini_key = "test-gemini-key-not-a-real-credential"
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_file = root / "installer-keys.txt"
            credential_file = root / "credentials.dat"
            input_file.write_text(
                f"{test_gemini_key}\ntest-groq-key-not-a-real-credential\n",
                encoding="utf-8",
            )

            with patch(
                "pipeline.credentials.credentials_file_path",
                return_value=credential_file,
            ):
                import_api_keys_file(input_file)
            stored = load_api_keys(credential_file)

            self.assertFalse(input_file.exists())
            self.assertEqual(stored["GEMINI_API_KEY"], test_gemini_key)
            self.assertEqual(
                stored["GROQ_API_KEY"],
                "test-groq-key-not-a-real-credential",
            )


class MacOSCredentialTests(unittest.TestCase):
    def test_api_keys_are_stored_in_and_loaded_from_keychain(self) -> None:
        keyring = MagicMock()
        stored_values: dict[tuple[str, str], str] = {}

        def set_password(service: str, username: str, password: str) -> None:
            stored_values[(service, username)] = password

        def get_password(service: str, username: str) -> str | None:
            return stored_values.get((service, username))

        keyring.set_password.side_effect = set_password
        keyring.get_password.side_effect = get_password
        test_values = {
            "GEMINI_API_KEY": "test-gemini-key-not-a-real-credential",
            "GROQ_API_KEY": "test-groq-key-not-a-real-credential",
        }

        with patch("pipeline.credentials.sys.platform", "darwin"), patch.dict(
            "sys.modules",
            {"keyring": keyring},
        ):
            self.assertIsNone(store_api_keys(test_values))
            self.assertEqual(load_api_keys(), test_values)

        self.assertEqual(keyring.set_password.call_count, 2)


if __name__ == "__main__":
    unittest.main()
