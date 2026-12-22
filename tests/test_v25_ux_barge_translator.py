"""Tests for v2.5.0: live_translator, unified barge-in across engines, Carbon/Ember/Cobalt UI."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import live_translator  # noqa: E402
import local_router  # noqa: E402
import pearl_orb  # noqa: E402


class TestLiveTranslator(unittest.TestCase):
    def test_detect_and_resolve_it_en(self):
        self.assertEqual(live_translator.detect_lang("Ciao, come posso aiutarti oggi?"), "it")
        self.assertEqual(live_translator.detect_lang("Where is the nearest train station please?"), "en")
        self.assertEqual(live_translator.resolve_langs("Ciao ragazzi, come state?", "auto"), ("it", "en"))
        self.assertEqual(live_translator.resolve_langs("I need a quick summary of this document", "auto"), ("en", "it"))
        self.assertEqual(live_translator.resolve_langs("Ciao", "it->es"), ("it", "es"))

    def test_cycle_pair_and_labels(self):
        p = live_translator.cycle_pair("auto")
        self.assertEqual(p, "it->en")
        self.assertEqual(live_translator.pair_label(p), "IT → EN")

    def test_translate_uses_llm_mock_and_offline_fallback(self):
        res = live_translator.translate(
            "Buongiorno a tutti",
            llm_fn=lambda _t, _s, _g: "Good morning everyone",
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["engine"], "llm")
        self.assertEqual(res["translated"], "Good morning everyone")
        self.assertEqual(res["label"], "IT → EN")

        fb = live_translator.translate(
            "Hello world",
            llm_fn=lambda _t, _s, _g: "",
            allow_public_fallback=False,
        )
        self.assertFalse(fb["ok"])
        self.assertEqual(fb["engine"], "url_fallback")
        self.assertIn("translate.google.com", fb["fallback_url"])


class TestRouterAndBargeInAndUI(unittest.TestCase):
    def test_local_router_interrupt_and_translator_sentinels(self):
        self.assertEqual(local_router.try_local_command("ferma audio"), (True, "__INTERRUPT_AUDIO__"))
        self.assertEqual(local_router.try_local_command("zitto"), (True, "__INTERRUPT_AUDIO__"))
        self.assertEqual(local_router.try_local_command("attiva traduttore"), (True, "__TRANSLATOR_ON__"))
        self.assertEqual(local_router.try_local_command("disattiva traduttore"), (True, "__TRANSLATOR_OFF__"))

    def test_all_three_engines_have_adaptive_barge_in_and_preroll(self):
        for fname in ("engine_gemini_live.py", "engine_gemini_omni.py", "engine_nvidia_omni.py"):
            txt = (ROOT / fname).read_text(encoding="utf-8")
            self.assertIn("def interrupt_speech(", txt, f"{fname} missing interrupt_speech")
            self.assertIn("pre_roll", txt, f"{fname} missing pre_roll")
            self.assertIn("barge_thr", txt, f"{fname} missing adaptive barge_thr")
            self.assertNotIn("rms > 0.20", txt, f"{fname} still has hardcoded shout threshold 0.20")
            self.assertNotIn("rms > 0.22", txt, f"{fname} still has hardcoded shout threshold 0.22")

    def test_ui_island_palette_italian_and_clean_onboarding(self):
        html = (ROOT / "ui_island.html").read_text(encoding="utf-8")
        self.assertIn("#FF4F1F", html)
        self.assertIn("#3B82F6", html)
        self.assertIn("#F6F4EF", html)
        self.assertIn("btnStop", html)
        self.assertIn("toggle_translator", html)
        self.assertIn("moreTray", html)
        self.assertIn("opt-keys", html)
        self.assertIn("Consenti", html)
        self.assertIn("Rifiuta", html)
        self.assertIn("Occhi ON", html)
        self.assertIn("Invisibile", html)
        self.assertIn("Chiavi", html)

    def test_pearl_orb_matches_ember_and_translate_states(self):
        self.assertEqual(pearl_orb.STATE_COLORS["listen"][1], (255, 79, 31))
        self.assertIn("translate", pearl_orb.STATE_COLORS)

    def test_save_csv_safe_neutralizes_excel_formula_injection(self):
        import tempfile, super_tools
        with tempfile.TemporaryDirectory() as td:
            res = super_tools.save_csv_safe(
                "sec",
                [["Voce", "Valore", "Formula"], ["Saldo", -12.5, "=CMD|calc!A0"]],
                out_dir=Path(td),
                journal_path=Path(td) / "j.json",
            )
            txt = Path(res["path"]).read_text(encoding="utf-8")
            self.assertIn("-12.5", txt)
            self.assertIn("'=CMD|calc!A0", txt)


if __name__ == "__main__":
    unittest.main()
