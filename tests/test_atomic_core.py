"""Unit tests for AtoMic core modules (standalone, zero network, zero API keys)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import atomic_mcp  # noqa: E402
import doc_rag  # noqa: E402
import local_router  # noqa: E402
import viva_client  # noqa: E402
import win_tools  # noqa: E402


class TestDocRagFTS5(unittest.TestCase):
    def test_index_and_search_temp_folder(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            docs = base / "docs"
            docs.mkdir()
            (docs / "industrial_org.md").write_text(
                "Cournot oligopoly equilibrium satisfies p(q) = a - b*q and MC1 = MC2.",
                encoding="utf-8",
            )
            (docs / "macro.txt").write_text(
                "Taylor rule relates nominal interest rates to inflation gap.",
                encoding="utf-8",
            )
            db = base / "doc_index.db"
            stats = doc_rag.index_folder(str(docs), db_path=db, ignore_sentinella=True)
            self.assertEqual(stats["indexed"], 2)
            # Re-indexing unchanged files skips them
            stats2 = doc_rag.index_folder(str(docs), db_path=db, ignore_sentinella=True)
            self.assertEqual(stats2["skipped"], 2)
            # Standard FTS5 query
            hit = doc_rag.search_documents("Cournot equilibrium", auto_index=False, db_path=db)
            self.assertIn("industrial_org.md", hit)
            # Formula / space-insensitive OCR match
            hit_formula = doc_rag.search_documents("MC1=MC2", auto_index=False, db_path=db)
            self.assertIn("industrial_org.md", hit_formula)


class TestSentinellaAwareness(unittest.TestCase):
    def test_defers_when_sentinella_is_fresh_and_red(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sdir = root / ".tools" / "sentinella"
            sdir.mkdir(parents=True)
            import datetime as dt
            now_iso = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
            (sdir / "stato.json").write_text(
                json.dumps({"ts": now_iso, "livello": "rosso", "motivi": ["RAM al 92%"]}),
                encoding="utf-8",
            )
            allowed, reason = viva_client.is_heavy_work_allowed(root)
            self.assertFalse(allowed)
            self.assertIn("rosso", reason)

    def test_allows_when_sentinella_is_stale_or_absent(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            allowed, reason = viva_client.is_heavy_work_allowed(root)
            self.assertTrue(allowed)
            self.assertEqual(reason, "unknown")
            sdir = root / ".tools" / "sentinella"
            sdir.mkdir(parents=True)
            (sdir / "stato.json").write_text(
                json.dumps({"ts": "2020-01-01T00:00:00Z", "livello": "rosso"}),
                encoding="utf-8",
            )
            allowed2, reason2 = viva_client.is_heavy_work_allowed(root)
            self.assertTrue(allowed2)
            self.assertEqual(reason2, "stale")


class TestLocalRouter(unittest.TestCase):
    def test_fast_path_viva_status(self):
        with mock.patch.object(viva_client, "format_status_summary", return_value="VIVA non collegato"):
            ok, msg = local_router.try_local_command("stato viva")
            self.assertTrue(ok)
            self.assertIn("VIVA", msg)

    def test_fast_path_show_numbers_and_complex_passthrough(self):
        with mock.patch.object(win_tools, "mostra_numeri", return_value="NUM_OK"):
            ok, msg = local_router.try_local_command("mostra numeri")
            self.assertTrue(ok)
            self.assertEqual(msg, "NUM_OK")
        ok2, _ = local_router.try_local_command("spiegami perché l'equilibrio di Cournot e Bertrand differiscono")
        self.assertFalse(ok2)

    def test_fast_path_open_known_app_is_silent(self):
        with mock.patch.object(win_tools, "quick_open_windows_summary", return_value=""), \
             mock.patch.object(win_tools, "apri_app_o_url", return_value="Aperto: spotify.") as m_open:
            ok, msg = local_router.try_local_command("apri spotify")
            self.assertTrue(ok)
            self.assertEqual(msg, "__SILENT__")
            m_open.assert_called_once_with("spotify")

    def test_fast_path_open_web_app_is_silent(self):
        with mock.patch.object(win_tools, "quick_open_windows_summary", return_value=""), \
             mock.patch.object(win_tools, "apri_app_o_url", return_value="Aperto: https://www.youtube.com.") as m_open:
            ok, msg = local_router.try_local_command("avvia youtube")
            self.assertTrue(ok)
            self.assertEqual(msg, "__SILENT__")
            m_open.assert_called_once_with("https://www.youtube.com")

    def test_fast_path_open_unknown_target_passthrough(self):
        with mock.patch.object(win_tools, "quick_open_windows_summary", return_value=""):
            ok, _ = local_router.try_local_command("apri lapescedinonnaesiste")
            self.assertFalse(ok)

    def test_fast_path_open_failure_is_spoken(self):
        with mock.patch.object(win_tools, "quick_open_windows_summary", return_value=""), \
             mock.patch.object(win_tools, "apri_app_o_url", return_value="Impossibile aprire 'spotify': absent"):
            ok, msg = local_router.try_local_command("apri spotify")
            self.assertTrue(ok)
            self.assertTrue(msg.startswith("Impossibile"))

    def test_fast_path_open_fuzzy_recovers_transcription_errors(self):
        cases = {
            "apri youtub": "https://www.youtube.com",
            "apri statase": "stata",
            "apri whatsap": "whatsapp",
        }
        for say, target in cases.items():
            with mock.patch.object(win_tools, "quick_open_windows_summary", return_value=""), \
                 mock.patch.object(win_tools, "apri_app_o_url", return_value="Aperto: x.") as m_open:
                ok, msg = local_router.try_local_command(say)
                self.assertTrue(ok, say)
                self.assertEqual(msg, "__SILENT__", say)
                m_open.assert_called_once_with(target)

    def test_fast_path_open_fuzzy_is_conservative(self):
        with mock.patch.object(win_tools, "quick_open_windows_summary", return_value=""):
            ok, _ = local_router.try_local_command("apri dario")
            self.assertFalse(ok)

    def test_fast_path_recognizes_many_sites(self):
        cases = {
            "netflix": "https://www.netflix.com",
            "disney": "https://www.disneyplus.com",
            "wikipedia": "https://it.wikipedia.org",
            "google maps": "https://maps.google.com",
            "calendario": "https://calendar.google.com",
            "ebay": "https://www.ebay.it",
            "booking": "https://www.booking.com",
            "traduttore": "https://translate.google.com",
            "claude": "https://claude.ai",
            "tiktok": "https://www.tiktok.com",
            "il sole": "https://www.ilsole24ore.com",
            "stack overflow": "https://stackoverflow.com",
        }
        for say, url in cases.items():
            with mock.patch.object(win_tools, "quick_open_windows_summary", return_value=""), \
                 mock.patch.object(win_tools, "apri_app_o_url", return_value="Aperto: x.") as m_open:
                ok, msg = local_router.try_local_command("apri " + say)
                self.assertTrue(ok, say)
                self.assertEqual(msg, "__SILENT__", say)
                m_open.assert_called_once_with(url)


class TestExecutorPersona(unittest.TestCase):
    def test_system_prompt_forces_executor_silence(self):
        fake_requests = mock.MagicMock()
        try:
            with mock.patch.dict(sys.modules, {"requests": fake_requests}):
                import engine_nvidia
                prompts = (
                    engine_nvidia.build_system_prompt("it", "generale"),
                    engine_nvidia.build_system_prompt("en", "focus"),
                    engine_nvidia.build_system_prompt("auto", "studio"),
                )
        finally:
            sys.modules.pop("engine_nvidia", None)
        for p in prompts:
            low = p.lower()
            self.assertIn("esecutore", low)
            self.assertIn("non spiegare mai", low)
            self.assertIn("silenzio", low)
            self.assertIn("fatto", low)


class TestMcpServerFailClosed(unittest.TestCase):
    def test_no_shell_or_kill_tools_exposed(self):
        names = {t["name"] for t in atomic_mcp.MCP_TOOLS}
        self.assertNotIn("esegui_comando", names)
        self.assertNotIn("chiudi_app", names)
        self.assertIn("close_tab", names)
        self.assertIn("search_documents", names)
        with self.assertRaises(ValueError):
            atomic_mcp._handle_tool("esegui_comando", {"comando": "whoami"})
        with self.assertRaises(ValueError):
            atomic_mcp._handle_tool("chiudi_app", {"nome_app": "chrome"})

    def test_stdio_jsonrpc_handshake(self):
        payload = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}),
        ]) + "\n"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "atomic_mcp.py")],
            input=payload.encode("utf-8"),
            capture_output=True,
            timeout=10,
            cwd=str(ROOT),
        )
        self.assertEqual(proc.returncode, 0)
        lines = [json.loads(x) for x in proc.stdout.decode("utf-8").splitlines() if x.strip()]
        self.assertEqual(lines[0]["id"], 1)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "atomic")
        self.assertEqual(lines[1]["id"], 2)
        self.assertEqual(len(lines[1]["result"]["tools"]), len(atomic_mcp.MCP_TOOLS))

    def test_privacy_shield_blocks_sensitive_screenshots(self):
        self.assertIsNotNone(atomic_mcp.is_sensitive_window("Bitwarden - Chrome"))
        self.assertIsNotNone(atomic_mcp.is_sensitive_window("Intesa Sanpaolo Home Banking"))
        self.assertIsNone(atomic_mcp.is_sensitive_window("pset_2_2026.pdf - Adobe Acrobat"))
        with mock.patch.object(win_tools, "quick_open_windows_summary", return_value="Bitwarden Vault | Chrome"), \
             mock.patch.object(win_tools, "leggi_ui_app", return_value="ui"), \
             mock.patch.object(win_tools, "capture_screen_jpeg") as cap:
            out = atomic_mcp._handle_tool("observe_screen", {"include_image": True})
            cap.assert_not_called()
            self.assertEqual(len(out), 1)
            self.assertIn("PRIVACY_SHIELD_ACTIVE", out[0]["text"])

    def test_verified_state_change_marker(self):
        seq = iter(["Chrome - Home", "Chrome - New"])
        with mock.patch.object(win_tools, "quick_open_windows_summary", side_effect=lambda: next(seq)), \
             mock.patch.object(win_tools, "chiudi_scheda", return_value="Tab chiusa"):
            out = atomic_mcp._handle_tool("close_tab", {"title": "New"})
            self.assertIn("[VERIFIED_STATE_CHANGE: YES]", out[0]["text"])


class TestSelfHealingSkills(unittest.TestCase):
    def test_compile_replay_and_self_heal_patch(self):
        import atomic_skills
        with tempfile.TemporaryDirectory() as td:
            sdir = Path(td)
            # Denied tools are rejected at compile time
            with self.assertRaises(ValueError):
                atomic_skills.compile_skill("Bad", [{"tool": "esegui_comando", "args": {"comando": "dir"}}], skills_dir=sdir)

            skill = atomic_skills.compile_skill(
                "Apri Esportazione",
                [
                    {
                        "tool": "click_element",
                        "args": {"name": "Esporta PDF"},
                        "target": {"name": "Esporta PDF", "type": "Button", "window_hint": "Report"},
                        "expect_window_contains": "Salvato",
                    }
                ],
                skills_dir=sdir,
            )
            # UI changed slightly ("Esporta PDF" -> "Esporta come PDF")
            win_seq = iter(["Report", "Report - Salvato"])
            live_ui = ("Report", [{"name": "Esporta come PDF", "type": "Button", "xn": 120, "yn": 200}])
            res = atomic_skills.replay_skill(
                skill["id"],
                skills_dir=sdir,
                executor=lambda tool, args: f"clicked:{args.get('name')}",
                ui_provider=lambda: live_ui,
                window_provider=lambda: next(win_seq),
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["tokens_used"], 0)
            self.assertEqual(res["healed_steps"], [1])
            reloaded = atomic_skills.load_skill(skill["id"], skills_dir=sdir)
            self.assertEqual(reloaded["heal_count"], 1)
            self.assertEqual(reloaded["run_count"], 1)
            self.assertEqual(reloaded["steps"][0]["target"]["name"], "Esporta come PDF")

    def test_skill_halts_on_privacy_shield_and_confirm_gate(self):
        import atomic_skills
        with tempfile.TemporaryDirectory() as td:
            sdir = Path(td)
            sk = atomic_skills.compile_skill(
                "Chiudi scheda",
                [{"tool": "close_tab", "args": {"title": "yt"}}],
                skills_dir=sdir,
            )
            blocked = atomic_skills.replay_skill(sk["id"], skills_dir=sdir, allow_confirm=False, executor=lambda t, a: "NO")
            self.assertFalse(blocked["ok"])
            self.assertEqual(blocked["halted_reason"], "approval_required")

            safe = atomic_skills.compile_skill("Numeri", [{"tool": "show_numbers", "args": {}}], skills_dir=sdir)
            shielded = atomic_skills.replay_skill(
                safe["id"],
                skills_dir=sdir,
                executor=lambda t, a: "NO",
                window_provider=lambda: "Bitwarden Vault | Chrome",
            )
            self.assertFalse(shielded["ok"])
            self.assertIn("privacy_shield_active", shielded["halted_reason"])


class TestEpisodicMemory(unittest.TestCase):
    def test_record_dedup_privacy_and_recall(self):
        import episodic_memory
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "episodic.db"
            # Privacy shield skips sensitive events completely
            s = episodic_memory.record_event("window", "Home", window_title="Intesa Sanpaolo Banking", db_path=db)
            self.assertFalse(s["recorded"])
            self.assertEqual(s["reason"], "privacy_shield_active")

            r1 = episodic_memory.record_event("rag_search", "Cournot welfare theorem", app="atomic", window_title="pset_2.pdf", db_path=db, now_ts=1000.0)
            self.assertTrue(r1["recorded"])
            # Duplicate inside cooldown is skipped
            dup = episodic_memory.record_event("rag_search", "Cournot welfare theorem", app="atomic", window_title="pset_2.pdf", db_path=db, now_ts=1005.0)
            self.assertFalse(dup["recorded"])
            self.assertEqual(dup["reason"], "deduplicated")

            r2 = episodic_memory.record_event("skill_run", "Skill focus-pdf executed", app="atomic", window_title="pset_2.pdf", db_path=db, now_ts=1100.0)
            self.assertTrue(r2["recorded"])

            found = episodic_memory.recall("Cournot", db_path=db)
            self.assertEqual(len(found["events"]), 1)
            self.assertEqual(found["events"][0]["links"], 1)

            st = episodic_memory.stats(db_path=db)
            self.assertEqual(st["events"], 2)
            self.assertEqual(st["edges"], 1)

            pruned = episodic_memory.prune(max_days=1, db_path=db)
            self.assertEqual(pruned, 2)


class TestContinuity(unittest.TestCase):
    def test_handoff_privacy_and_spatial_drop(self):
        import continuity
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            state_p = base / "continuity.json"
            inbox_p = base / "inbox"
            ep_db = base / "ep.db"

            # Sensitive window redacts payload automatically
            sh = continuity.push_handoff(
                origin="pc",
                active_window="1Password Vault",
                doc_name="secrets.pdf",
                highlight="sensitive",
                state_path=state_p,
                episodic_db=ep_db,
            )
            self.assertTrue(sh["privacy_shielded"])
            self.assertEqual(sh["active_window"], "")
            self.assertEqual(sh["highlight"], "")

            # Normal handoff roundtrip
            continuity.push_handoff(
                origin="pc",
                active_window="tesi.pdf - Reader",
                doc_name="tesi.pdf",
                doc_page=47,
                note="Continuare da tabella 3",
                state_path=state_p,
                episodic_db=ep_db,
            )
            pulled = continuity.pull_handoff(state_path=state_p)
            self.assertTrue(pulled["available"])
            self.assertEqual(pulled["doc_page"], 47)

            # Spatial drop rejects unsupported extensions and saves valid files safely
            with self.assertRaises(ValueError):
                continuity.spatial_drop("evil.exe", b"MZ", inbox_dir=inbox_p, state_path=state_p, episodic_db=ep_db)
            dropped = continuity.spatial_drop("../../lavagna.png", b"\x89PNGfake", note="Appunti IO", inbox_dir=inbox_p, state_path=state_p, episodic_db=ep_db, notify=False)
            self.assertTrue(dropped["ok"])
            self.assertEqual(Path(dropped["path"]).parent, inbox_p.resolve())
            self.assertTrue(Path(dropped["path"]).is_file())


class TestLiveRecorderAndWatcher(unittest.TestCase):
    def test_skill_recorder_captures_and_skips_sensitive(self):
        import atomic_skills
        with tempfile.TemporaryDirectory() as td:
            sdir = Path(td)
            states = iter([
                ("Bitwarden Vault", (True, 10, 10)),
                ("Report Studio", (False, 10, 10)),
                ("Report Studio", (True, 120, 220)),
                ("Report Studio", (False, 120, 220)),
            ])
            cur = {"val": ("Report Studio", (False, 0, 0))}

            def next_win():
                cur["val"] = next(states)
                return cur["val"][0]

            rec = atomic_skills.SkillRecorder(
                window_provider=next_win,
                click_provider=lambda: cur["val"][1],
                element_at_provider=lambda x, y, w: {"name": "Esporta", "type": "Button", "xn": 120, "yn": 220},
            )
            rec.recording = True
            for _ in range(4):
                rec._tick()
            self.assertEqual(rec.shield_skipped, 1)
            res = rec.stop(name="Live Export", skills_dir=sdir)
            self.assertTrue(res["ok"])
            self.assertEqual(len(res["skill"]["steps"]), 2)
            self.assertEqual(res["skill"]["steps"][1]["tool"], "click_element")

    def test_episodic_watcher_logs_transitions_and_respects_shield(self):
        import episodic_memory
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "ep.db"
            titles = iter(["Chrome - Docs", "Chrome - Docs", "Revolut Home Banking", "VS Code - main.py"])
            w = episodic_memory.EpisodicWatcher(title_provider=lambda: next(titles), db_path=db)
            r1 = w.poll_once()
            r2 = w.poll_once()
            r3 = w.poll_once()
            r4 = w.poll_once()
            self.assertTrue(r1["recorded"])
            self.assertFalse(r2["recorded"])
            self.assertEqual(r3["reason"], "privacy_shield_active")
            self.assertTrue(r4["recorded"])
            self.assertEqual(w.recorded_count, 2)
            self.assertEqual(w.shield_skipped, 1)


class TestV22SuperToolsAndRouter(unittest.TestCase):
    def test_tool_router_reduces_schema_and_picks_relevant_box(self):
        import tool_router
        plan_pdf = tool_router.select_tool_names("cerca la formula di Cournot nel PDF della tesi")
        self.assertIn("docs_rag", plan_pdf["toolboxes"])
        self.assertIn("cerca_nei_documenti", plan_pdf["tools"])
        self.assertGreater(plan_pdf["saved_schema_pct"], 50.0)

        plan_ui = tool_router.select_tool_names("clicca il bottone salva e chiudi la scheda")
        self.assertIn("ui_browser", plan_ui["toolboxes"])
        self.assertIn("chiudi_scheda", plan_ui["tools"])

        plan_viva = tool_router.select_tool_names("riprendi handoff dal telefono e ricorda la memoria")
        self.assertIn("continuity_viva", plan_viva["toolboxes"])

    def test_super_tools_draft_csv_undo_and_clipboard_shield(self):
        import super_tools
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            drafts = base / "drafts"
            journal = base / "undo.json"
            # Clipboard withheld on sensitive window
            sh = super_tools.read_clipboard(window_title="Bitwarden Vault")
            self.assertFalse(sh["ok"])
            self.assertEqual(sh["reason"], "privacy_shield_active")
            # Non-destructive markdown draft + unique naming
            d1 = super_tools.save_draft_md("Appunti IO", "Equilibrio di Cournot.", out_dir=drafts, journal_path=journal)
            d2 = super_tools.save_draft_md("Appunti IO", "Seconda versione.", out_dir=drafts, journal_path=journal)
            self.assertTrue(d1["ok"] and d2["ok"])
            self.assertNotEqual(d1["path"], d2["path"])
            # CSV safe writer
            c1 = super_tools.save_csv_safe("Risultati", [["modello", "ms"], ["fts5", 4.2]], out_dir=drafts, journal_path=journal)
            self.assertTrue(c1["ok"])
            self.assertTrue(Path(c1["path"]).is_file())
            # 1-tap Undo moves last file into .undo_trash/
            u = super_tools.undo_last_write(journal_path=journal)
            self.assertTrue(u["ok"])
            self.assertFalse(Path(c1["path"]).exists())
            self.assertTrue(Path(u["moved_to"]).is_file())

    def test_spatial_drop_runs_ocr_and_indexes_into_rag(self):
        import continuity, doc_rag, win_ocr
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            inbox = base / "inbox"
            rag_db = base / "rag.db"
            st_p = base / "c.json"
            ep_db = base / "ep.db"
            with mock.patch.object(win_ocr, "extract_text", return_value={"ok": True, "text": "Teorema di Bertrand p = MC equilibrio unico."}):
                res = continuity.spatial_drop(
                    "lavagna.png",
                    b"\x89PNGfakebytes",
                    inbox_dir=inbox,
                    state_path=st_p,
                    episodic_db=ep_db,
                    notify=False,
                    auto_ocr=True,
                    rag_db=rag_db,
                )
            self.assertTrue(res["ocr"]["ok"])
            found = doc_rag.search_documents("Bertrand equilibrio", auto_index=False, db_path=rag_db)
            self.assertIn("lavagna.png.ocr.txt", found)

    def test_viva_router_chat_mock_and_offline_fallback(self):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class _MockRouter(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass
            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                _ = self.rfile.read(n)
                body = json.dumps({
                    "model": "freeinference:qwen3.6-35b",
                    "choices": [{"message": {"content": "Risposta unificata"}}],
                }).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockRouter)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with mock.patch.object(viva_client, "router_url", return_value=f"http://127.0.0.1:{srv.server_port}"), \
                 mock.patch.object(viva_client, "read_router_token", return_value="tok"):
                ok, txt, model = viva_client.router_chat([{"role": "user", "content": "ciao"}])
                self.assertTrue(ok)
                self.assertEqual(txt, "Risposta unificata")
                self.assertEqual(model, "freeinference:qwen3.6-35b")
        finally:
            srv.shutdown()
            srv.server_close()

        # Graceful offline fallback
        with mock.patch.object(viva_client, "router_url", return_value="http://127.0.0.1:1"):
            ok2, err2, _ = viva_client.router_chat([{"role": "user", "content": "ciao"}], timeout=0.5)
            self.assertFalse(ok2)
            self.assertEqual(err2, "offline")


if __name__ == "__main__":
    unittest.main()
