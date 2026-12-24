"""Tests for transcribe.py: correzione STT conservativa (precisione stile Claude/Codex)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import transcribe  # noqa: E402


class TestTranscribeRefine(unittest.TestCase):
    def test_applies_clean_correction(self):
        def llm(_p):
            return "apri Stata"
        self.assertEqual(transcribe.correct_transcript("apri statase", llm), "apri Stata")

    def test_keeps_original_when_correction_is_empty(self):
        self.assertEqual(transcribe.correct_transcript("apri spotify", lambda _p: ""), "apri spotify")
        self.assertEqual(transcribe.correct_transcript("apri spotify", lambda _p: "   "), "apri spotify")

    def test_keeps_original_when_correction_is_suspicious_long(self):
        self.assertEqual(transcribe.correct_transcript("apri spotify", lambda _p: "x" * 500), "apri spotify")

    def test_keeps_original_on_llm_exception(self):
        def boom(_p):
            raise RuntimeError("429 rate limit")
        self.assertEqual(transcribe.correct_transcript("apri spotify", boom), "apri spotify")

    def test_keeps_original_when_no_llm(self):
        self.assertEqual(transcribe.correct_transcript("apri spotify", None), "apri spotify")

    def test_short_text_untouched(self):
        self.assertEqual(transcribe.correct_transcript("ok", lambda _p: "no"), "ok")

    def test_prompt_contains_names_and_vocab(self):
        p = transcribe.correction_prompt("apri statase", vocab=["Tobia"], extra_names=["Stata"])
        self.assertIn("apri statase", p)
        self.assertIn("Stata", p)
        self.assertIn("Tobia", p)
        self.assertIn("WhatsApp", p)  # nomi difficili di default

    def test_system_prompt_is_conservative(self):
        self.assertIn("SOLO errori chiari", transcribe.SYSTEM)
        self.assertIn("NON riscrivere il senso", transcribe.SYSTEM)


if __name__ == "__main__":
    unittest.main()