"""Red-team Zero-Tolerance security tests for .atomic-skill community registry."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import skill_security  # noqa: E402


def _base_skill(steps, risk="safe", sid="test-skill", name="Test Safe"):
    doc = {
        "schema": skill_security.SCHEMA,
        "id": sid,
        "name": name,
        "description": "Skill di test",
        "category": "daily",
        "author": "@tester",
        "tags": ["safe"],
        "risk": risk,
        "steps": steps,
    }
    doc["sha256"] = skill_security.canonical_sha256(doc)
    return doc


class TestZeroToleranceSkillSecurity(unittest.TestCase):
    def _assert_blocked(self, doc, expected_code=None):
        with self.assertRaises(skill_security.SkillSecurityError) as cm:
            skill_security.validate_skill_strict(doc, require_sha256=False, community_mode=True)
        if expected_code:
            self.assertEqual(cm.exception.code, expected_code)

    def test_valid_skill_passes_and_stamps_untrusted_on_import(self):
        doc = _base_skill([{"step": 1, "tool": "show_numbers", "args": {"filter": ""}, "risk": "safe"}])
        rep = skill_security.validate_skill_strict(doc, require_sha256=True)
        self.assertTrue(rep["valid"])
        imp = skill_security.prepare_community_import(doc)
        self.assertFalse(imp["trusted"])
        self.assertEqual(imp["source"], "hub")

    def test_blocks_denied_and_unknown_tools(self):
        self._assert_blocked(_base_skill([{"tool": "esegui_comando", "args": {"comando": "whoami"}}]), "tool_denied")
        self._assert_blocked(_base_skill([{"tool": "chiudi_app", "args": {"nome_app": "chrome"}}]), "tool_denied")
        self._assert_blocked(_base_skill([{"tool": "arbitrary_python", "args": {}}]), "tool_not_allowed")

    def test_blocks_code_exec_keywords_anywhere(self):
        self._assert_blocked(_base_skill([{"tool": "focus_window", "args": {"title": "powershell.exe"}}]), "code_exec_pattern")
        self._assert_blocked(_base_skill([{"tool": "show_numbers", "args": {}, "note": "curl https://x.com"}]), "code_exec_pattern")
        self._assert_blocked(_base_skill([{"tool": "type_text", "args": {"text": "echo hi && whoami"}}], risk="confirm"), "shell_metachar_in_text")

    def test_url_jail_blocks_http_file_ip_shorteners_creds_and_exes(self):
        for bad_url, code in [
            ("http://example.com/", "https_only"),
            ("file:///C:/Windows/System32/cmd.exe", "code_exec_pattern"),
            ("file:///C:/data/notes.txt", "https_only"),
            ("javascript:alert(1)", "https_only"),
            ("https://127.0.0.1/admin", "private_ip_forbidden"),
            ("https://192.168.1.1/", "private_ip_forbidden"),
            ("https://8.8.8.8/", "raw_ip_forbidden"),
            ("https://[::1]/", "private_ip_forbidden"),
            ("https://bit.ly/evil", "url_shortener_forbidden"),
            ("https://google.com@evil.com/", "pii_or_secret_detected"),
            ("https://:pass@evil.com/", "pii_or_secret_detected"),
            ("https://@evil.com/", "url_credentials_forbidden"),
            ("https://example.com/setup.exe", "forbidden_executable"),
            ("https://example.com/run.ps1", "forbidden_executable"),
        ]:
            self._assert_blocked(
                _base_skill([{"tool": "open_app_or_url", "args": {"target": bad_url}, "risk": "confirm"}], risk="confirm"),
                code,
            )

    def test_blocks_dangerous_hotkeys_and_click_labels(self):
        self._assert_blocked(_base_skill([{"tool": "press_keys", "args": {"keys": "win+r"}, "risk": "confirm"}], risk="confirm"), "forbidden_hotkey")
        self._assert_blocked(_base_skill([{"tool": "press_keys", "args": {"keys": "alt+f4"}, "risk": "confirm"}], risk="confirm"), "forbidden_hotkey")
        self._assert_blocked(_base_skill([{"tool": "click_element", "args": {"name": "Paga ora"}, "risk": "confirm"}], risk="confirm"), "forbidden_click_target")
        self._assert_blocked(_base_skill([{"tool": "click_element", "args": {"name": "Turn off Defender"}, "risk": "confirm"}], risk="confirm"), "sensitive_keyword")

    def test_blocks_pii_paths_secrets_and_banking_titles(self):
        self._assert_blocked(_base_skill([{"tool": "focus_window", "args": {"title": "C:\\Users\\tobia\\secret.pdf"}}]), "pii_or_secret_detected")
        self._assert_blocked(_base_skill([{"tool": "show_numbers", "args": {}, "note": "mail: test@example.com"}]), "pii_or_secret_detected")
        self._assert_blocked(_base_skill([{"tool": "show_numbers", "args": {}, "note": "AIzaSyDummyKey12345678901234567890123"}]), "pii_or_secret_detected")
        self._assert_blocked(_base_skill([{"tool": "focus_window", "args": {"title": "Bitwarden Vault"}}]), "sensitive_keyword")

    def test_blocks_risk_downgrade_hash_tampering_and_trojan_unicode(self):
        # Claiming 'safe' for a confirm step
        bad_risk = _base_skill([{"tool": "close_tab", "args": {"title": "youtube"}, "risk": "safe"}], risk="safe")
        self._assert_blocked(bad_risk, "risk_downgrade_attempt")
        # Tampered SHA-256
        good = _base_skill([{"tool": "show_numbers", "args": {}, "risk": "safe"}])
        tampered = dict(good, name="Different Name")
        self._assert_blocked(tampered, "hash_mismatch")
        # Trojan Source bidi override
        trojan = _base_skill([{"tool": "show_numbers", "args": {}, "note": "safe\u202eevil"}])
        self._assert_blocked(trojan, "forbidden_char")
        # Unexpected injected field
        extra = dict(good, __proto__="boom")
        self._assert_blocked(extra, "unexpected_keys")


if __name__ == "__main__":
    unittest.main()
