"""Tests for postproc: vocabolario locale + pipeline per-app (stile hex, 0 cloud, fail-open)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import postproc  # noqa: E402


class TestPostproc(unittest.TestCase):
    def _env(self, td: str):
        return mock.patch.dict(os.environ, {"LOCALAPPDATA": td})

    def test_whisper_prompt_base_and_user_vocab(self):
        with tempfile.TemporaryDirectory() as td:
            with self._env(td):
                base = postproc.whisper_prompt()
                self.assertIn("Chrome", base)
                postproc.app_dir().mkdir(parents=True, exist_ok=True)
                postproc.vocab_path().write_text("Tobia\n# commento\nMimmo\nTobia\n", encoding="utf-8")
                p = postproc.whisper_prompt()
                self.assertIn("Tobia", p)
                self.assertIn("Mimmo", p)
                self.assertEqual(p.count("Tobia"), 1)  # deduplicato
                self.assertNotIn("commento", p)
                self.assertLessEqual(len(p), 400)

    def test_missing_files_fail_open(self):
        with tempfile.TemporaryDirectory() as td:
            with self._env(td):
                self.assertEqual(postproc.load_vocab(), [])
                self.assertEqual(postproc.load_rules(), {})
                self.assertEqual(postproc.app_rules_for("WhatsApp"), {})
                self.assertEqual(postproc.dictation_extras("Qualsiasi app"), "")
                self.assertEqual(postproc.apply_text_rules("ciao", "WhatsApp"), "ciao")

    def test_app_rules_and_dictation_extras(self):
        rules = {
            "global": {"notes": "tono formale", "replacements": {"xke": "che"}},
            "apps": {
                "whatsapp": {"notes": "testo breve, niente markdown"},
                "excel": {"replacements": {"foglio": "foglio"}},
            },
        }
        with tempfile.TemporaryDirectory() as td:
            with self._env(td):
                postproc.app_dir().mkdir(parents=True, exist_ok=True)
                postproc.rules_path().write_text(json.dumps(rules), encoding="utf-8")
                # Match per sottostringa normalizzata ("WhatsApp — Mario" → whatsapp)
                ex = postproc.dictation_extras("WhatsApp — Mario")
                self.assertIn("App attiva", ex)
                self.assertIn("testo breve", ex)
                self.assertIn("tono formale", ex)  # regole globali sempre incluse
                # App senza regole → solo globali
                self.assertIn("tono formale", postproc.dictation_extras("Qualsiasi finestra"))
                # Rimpiazzi deterministici: globali prima, poi app
                self.assertEqual(postproc.apply_text_rules("xke facciamo?", "Word"), "che facciamo?")
                self.assertEqual(postproc.apply_text_rules("foglio 1", "Excel"), "foglio 1")
                self.assertEqual(postproc.apply_text_rules("niente", "Photoshop"), "niente")

    def test_malformed_rules_fail_open(self):
        with tempfile.TemporaryDirectory() as td:
            with self._env(td):
                postproc.app_dir().mkdir(parents=True, exist_ok=True)
                postproc.rules_path().write_text("{not json", encoding="utf-8")
                self.assertEqual(postproc.load_rules(), {})
                self.assertEqual(postproc.dictation_extras("WhatsApp"), "")

    def test_atomic_window_gets_no_rules(self):
        rules = {"global": {"notes": "tono formale"}}
        with tempfile.TemporaryDirectory() as td:
            with self._env(td):
                postproc.app_dir().mkdir(parents=True, exist_ok=True)
                postproc.rules_path().write_text(json.dumps(rules), encoding="utf-8")
                self.assertEqual(postproc.dictation_extras("AtoMic"), "")


if __name__ == "__main__":
    unittest.main()