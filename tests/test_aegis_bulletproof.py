"""Integration tests: agent adapters + pipeline + handlers (deterministic patches)."""

from __future__ import annotations

import os
import warnings

os.environ.setdefault("AEGIS_ADAPTER_QUIET", "1")

import asyncio
import re
import unittest
from contextlib import contextmanager
from unittest.mock import patch

# Baseline inventories (must match src/core/defense_systems.py)
_INITIAL_INVENTORY = {
    "iron_dome": 50,
    "patriot_pac3": 20,
    "thaad": 10,
    "laser_dew": 999,
    "phalanx": 9999,
    "davids_sling": 30,
}


def _reset_defense_inventory() -> None:
    from src.core.defense_systems import DEFENSE_SYSTEMS

    for name, n in _INITIAL_INVENTORY.items():
        if name in DEFENSE_SYSTEMS:
            DEFENSE_SYSTEMS[name]["inventory"] = n


def _patch_rng():
    """Stable weather + intercept roll so tests don't flake."""
    return patch.multiple(
        "random",
        choice=lambda seq: seq[0] if seq else None,
        random=lambda: 0.01,
        uniform=lambda a, b: (float(a) + float(b)) / 2,
    )


@contextmanager
def _suppress_upstream_warnings():
    """LangGraph serde, asyncio/Gradio pools, websockets — noisy until deps bump."""
    with warnings.catch_warnings():
        try:
            from langchain_core._api.deprecation import (
                LangChainPendingDeprecationWarning,
            )

            warnings.simplefilter(
                "ignore", category=LangChainPendingDeprecationWarning
            )
        except ImportError:
            pass
        warnings.simplefilter("ignore", category=DeprecationWarning)
        warnings.simplefilter("ignore", category=ResourceWarning)
        yield


class BulletproofPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _reset_defense_inventory()
        with _suppress_upstream_warnings():
            import app  # noqa: F401 — installs adapters

            cls._app = app

    def setUp(self):
        _reset_defense_inventory()

    def test_stream_defense_pipeline_cruise_faisal(self):
        from src.core.locations import find_location
        from src.core.threat_generator import THREAT_CLASSES, generate_threat
        from src.core.pipeline import stream_defense_pipeline

        loc = find_location("Faisal Mosque")
        self.assertIsNotNone(loc)
        t = generate_threat()
        t["threat_class"] = "cruise_missile"
        specs = THREAT_CLASSES["cruise_missile"]
        t["speed_kmh"] = (specs["speed_kmh"][0] + specs["speed_kmh"][1]) / 2
        t["altitude_m"] = (specs["alt_m"][0] + specs["alt_m"][1]) / 2
        t["target_lat"] = loc["lat"]
        t["target_lng"] = loc["lng"]
        t["target_name"] = loc["name"]
        t["distance_km"] = 450.0

        tactical_partial = None
        intercept_count = 0
        any_success = False
        assess_partial = None

        async def collect():
            nonlocal tactical_partial, intercept_count, any_success, assess_partial
            with _patch_rng():
                async for node, partial in stream_defense_pipeline([t]):
                    if node == "tactical_commander":
                        tactical_partial = partial
                    if node == "intercept_executor":
                        intercept_count += len(partial.get("intercept_results") or [])
                        for r in partial.get("intercept_results") or []:
                            if r.get("success"):
                                any_success = True
                    if node == "battle_assessor":
                        assess_partial = partial

        with _suppress_upstream_warnings():
            asyncio.run(collect())

        self.assertIsNotNone(tactical_partial)
        plan = tactical_partial.get("engagement_plan") or {}
        assigns = plan.get("assignments") or []
        self.assertGreaterEqual(len(assigns), 1, "tactical_commander should plan >=1 assignment")

        self.assertGreaterEqual(intercept_count, 1, "intercept_executor should run")
        self.assertTrue(any_success, "at least one intercept should succeed (patched rng)")

        self.assertIsNotNone(assess_partial)
        rep = (assess_partial.get("final_report") or {}) if assess_partial else {}
        summary = (rep.get("summary") or "").lower()
        self.assertNotIn("no viable assignment", summary)
        self.assertNotIn("stub", summary)
        self.assertGreaterEqual(int(rep.get("neutralized") or 0), 1)

    def test_handle_attack_defers_neutralized_until_commit(self):
        app = self._app
        with _patch_rng(), patch("app.time.sleep", lambda *a, **k: None):
            gen = app.handle_attack(
                "Cruise Missile",
                "India",
                "Amritsar Air Base",
                "Faisal Mosque (Islamabad)",
                1.0,
                [],
                "",
                {},
            )
            last = None
            with _suppress_upstream_warnings():
                for y in gen:
                    last = y
        self.assertIsNotNone(last)
        feed_html = last[0]
        status_bar = last[4]
        self.assertNotIn("no viable assignment", feed_html.lower())
        m = re.search(
            r'class="label">NEUTRALIZED</div>\s*<div class="value">(\d+)</div>',
            status_bar,
        )
        self.assertIsNotNone(m, f"status bar missing NEUTRALIZED cell: {status_bar[:400]}")
        self.assertEqual(int(m.group(1)), 0)

    def test_handle_commit_neutralized_after_attack(self):
        """Intercept tallies apply only after explicit LAUNCH INTERCEPTOR."""
        app = self._app
        with _patch_rng(), patch("app.time.sleep", lambda *a, **k: None):
            gen = app.handle_attack(
                "Cruise Missile",
                "India",
                "Amritsar Air Base",
                "Faisal Mosque (Islamabad)",
                1.0,
                [],
                "",
                {},
            )
            last = None
            with _suppress_upstream_warnings():
                for y in gen:
                    last = y
        self.assertIsNotNone(last)
        pending = last[12]
        self.assertIsInstance(pending, dict)
        self.assertTrue(pending.get("threats"))
        feed_accum = last[10]
        session_stats = last[11]
        last2 = None
        with _patch_rng():
            for y in app.handle_commit_intercept(pending, session_stats, feed_accum):
                last2 = y
        self.assertIsNotNone(last2)
        status_bar = last2[4]
        m = re.search(
            r'class="label">NEUTRALIZED</div>\s*<div class="value">(\d+)</div>',
            status_bar,
        )
        self.assertIsNotNone(m)
        self.assertGreaterEqual(int(m.group(1)), 1)

    def test_handle_defense_recommendation(self):
        app = self._app
        with _patch_rng(), patch.object(app, "time") as mt:
            mt.sleep = lambda s: None
            threat = app._build_attack_threat(
                "Cruise Missile",
                "India",
                "Amritsar Air Base",
                "Faisal Mosque (Islamabad)",
                1.0,
            )
        self.assertIsNotNone(threat)
        with patch("app.time.sleep", lambda *a, **k: None):
            final = None
            for duo in app.handle_defense(threat, None):
                final = duo
        self.assertIsNotNone(final)
        html = final[0]
        self.assertIn("DEFENSE RECOMMENDATION", html)
        self.assertNotIn("no viable assignment", html.lower())

    def test_handle_defense_no_threat_error(self):
        app = self._app
        out = None
        for duo in app.handle_defense(None, None):
            out = duo
            break
        self.assertIsNotNone(out)
        html = out[0]
        self.assertIn("NO THREAT DETECTED", html)
        self.assertNotIn("DEFENSE RECOMMENDATION", html)

    def test_gradio_http_smoke(self):
        import time
        import urllib.error
        import urllib.request

        import gradio as gr

        with _suppress_upstream_warnings():
            os.environ["AEGIS_SHARE"] = "0"
            app_mod = self._app
            demo = app_mod.build_app()
            try:
                demo.launch(
                    server_name="127.0.0.1",
                    server_port=18769,
                    share=False,
                    inbrowser=False,
                    prevent_thread_lock=True,
                    show_error=False,
                    allowed_paths=[str(app_mod.TEMPLATES_DIR)],
                    quiet=True,
                    css=app_mod.CSS,
                    theme=gr.themes.Base(),
                )
                body = ""
                for _ in range(60):
                    try:
                        with urllib.request.urlopen("http://127.0.0.1:18769/", timeout=2) as resp:
                            body = resp.read().decode("utf-8", errors="replace")
                        if body and len(body) > 1000:
                            break
                    except (urllib.error.URLError, TimeoutError, OSError):
                        time.sleep(0.25)
                self.assertIn("ATTACK MODE", body)
                self.assertIn("DEFENSE MODE", body)
                self.assertIn("LAUNCH INTERCEPTOR", body)
                self.assertIn("STAND DOWN", body)
            finally:
                demo.close()


if __name__ == "__main__":
    unittest.main()
