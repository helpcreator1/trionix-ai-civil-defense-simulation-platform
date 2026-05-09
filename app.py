"""AI AEGIS — Pakistan Civil Defense Command Center (Gradio Blocks UI).

Pro UI overhaul: top nav with live clock + status pills, floating Command Console
(4 tabs), 3-tab main viewport (Live Map / 3D Engagement / Radar Scope), live agent
transmission sidebar, 6-cell status bar. Iframes communicate with the Python side
via a JSON 'bus' element polled by a tiny client-side dispatcher.
"""

from __future__ import annotations

import asyncio
import html as html_lib
import json
import os
import random
import time
from datetime import datetime
from pathlib import Path

import gradio as gr

from src.config import CITY_COORDINATES
from src.core import agent_adapters
from src.core.attack_origins import (
    get_coordinates as origin_get_coordinates,
    get_country_flag,
    get_country_list,
    get_locations_for_country,
)
from src.core.defense_systems import DEFENSE_SYSTEMS, get_inventory
from src.core.locations import (
    DEFENSE_BATTERIES,
    PAKISTAN_LOCATIONS,
    battery_for_weapon,
    compute_origin,
    find_location,
)
from src.core.pipeline import stream_defense_pipeline, stream_intercept_and_assess
from src.core.threat_generator import THREAT_CLASSES, generate_swarm, generate_threat
from src.core.weather import get_weather
from src.ui.map_builder import build_client_trajectory_map_html, build_pakistan_map

# ---------------------------------------------------------------------------
# Bootstrap: install agent schema adapters
# ---------------------------------------------------------------------------

agent_adapters.install()

ROOT = Path(__file__).resolve().parent
TEMPLATES_DIR = ROOT / "src" / "ui" / "templates"


def _read_template(name: str) -> str:
    path = TEMPLATES_DIR / name
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return f"<html><body style='background:#0a0e14;color:#ff0033;font-family:monospace;padding:20px'>[{name} not found]</body></html>"


RADAR_HTML = _read_template("radar.html")
MISSILE_HTML = _read_template("missile_3d.html")

# ---------------------------------------------------------------------------
# Threat type menu
# ---------------------------------------------------------------------------

THREAT_TYPE_MENU = [
    ("Consumer Drone",          "drone"),
    ("Military UAV",            "military_uav"),
    ("Drone Swarm (20 units)",  "drone_swarm"),
    ("Cruise Missile",          "cruise_missile"),
    ("Anti-Ship Missile",       "anti_ship"),
    ("Tactical Ballistic",      "ballistic"),
    ("ICBM",                    "icbm"),
    ("Hypersonic Glide",        "hypersonic"),
    ("Fighter Jet",             "fighter"),
    ("Mortar Salvo",            "mortar"),
]
THREAT_LABELS = [m[0] for m in THREAT_TYPE_MENU]
THREAT_LABEL_TO_CLASS = {m[0]: m[1] for m in THREAT_TYPE_MENU}

LOCATION_LABELS = [f"{loc['name']} ({loc['city']})" for loc in PAKISTAN_LOCATIONS]
LOCATION_LABEL_TO_NAME = {f"{loc['name']} ({loc['city']})": loc["name"] for loc in PAKISTAN_LOCATIONS}

AGENT_BADGES = {
    "radar_analyst":      {"icon": "[RDR]", "name": "RADAR ANALYST",   "color": "#00d4ff"},
    "weather_intel":      {"icon": "[WTH]", "name": "WEATHER INTEL",   "color": "#7dd3fc"},
    "tactical_commander": {"icon": "[TAC]", "name": "TACTICAL CMD",    "color": "#ffb800"},
    "intercept_executor": {"icon": "[INT]", "name": "INTERCEPT EXEC",  "color": "#ff0033"},
    "battle_assessor":    {"icon": "[BAR]", "name": "BATTLE ASSESS",   "color": "#00ff41"},
    "battle_assessor_passthrough": {"icon": "[--]", "name": "SYSTEM",  "color": "#6b7280"},
    "system":             {"icon": "[SYS]", "name": "AEGIS SYSTEM",    "color": "#6b7280"},
}

# ---------------------------------------------------------------------------
# CSS / Design system
# ---------------------------------------------------------------------------

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700;900&family=JetBrains+Mono:wght@400;500;700&display=swap');

:root {
  --aegis-bg: #0a0e14;
  --aegis-bg2: #131820;
  --aegis-border: #1f2937;
  --aegis-green: #00ff41;
  --aegis-amber: #ffb800;
  --aegis-red: #ff0033;
  --aegis-cyan: #00d4ff;
  --aegis-text: #e4e9f0;
  --aegis-dim: #6b7280;
}

body, .gradio-container, .gradio-container * { font-family: 'JetBrains Mono', monospace; }
.gradio-container { background: var(--aegis-bg) !important; color: var(--aegis-text) !important; max-width: 100% !important; padding: 0 !important; }

.aegis-nav {
  position: sticky; top: 0; z-index: 100;
  background: linear-gradient(180deg, rgba(10,14,20,0.95), rgba(19,24,32,0.85));
  border-bottom: 1px solid var(--aegis-border);
  padding: 10px 18px; height: 60px;
  display: flex; align-items: center; justify-content: space-between;
  backdrop-filter: blur(12px);
  font-family: 'Orbitron', sans-serif;
}
.aegis-nav .brand { display: flex; align-items: center; gap: 10px; }
.aegis-nav .brand .logo { font-size: 22px; }
.aegis-nav .brand .title { font-size: 16px; letter-spacing: 3px; color: var(--aegis-green); font-weight: 700; }
.aegis-nav .brand .subtitle { font-size: 10px; letter-spacing: 2px; color: var(--aegis-dim); }
.aegis-nav .pills { display: flex; gap: 10px; }
.aegis-nav .clock { font-family: 'JetBrains Mono', monospace; color: var(--aegis-cyan); font-size: 14px; letter-spacing: 1px; }

.aegis-pill {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 4px 12px; border-radius: 16px;
  font-size: 11px; letter-spacing: 1px; font-family: 'JetBrains Mono', monospace;
  background: rgba(19,24,32,0.7); border: 1px solid var(--aegis-border);
}
.aegis-pill .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.aegis-pill.green { color: var(--aegis-green); border-color: rgba(0,255,65,0.35); }
.aegis-pill.green .dot { background: var(--aegis-green); box-shadow: 0 0 6px var(--aegis-green); animation: aegis-pulse 1.5s infinite; }
.aegis-pill.amber { color: var(--aegis-amber); border-color: rgba(255,184,0,0.35); }
.aegis-pill.amber .dot { background: var(--aegis-amber); box-shadow: 0 0 6px var(--aegis-amber); }
.aegis-pill.red { color: var(--aegis-red); border-color: rgba(255,0,51,0.45); animation: aegis-alert 1s infinite; }
.aegis-pill.red .dot { background: var(--aegis-red); box-shadow: 0 0 8px var(--aegis-red); animation: aegis-pulse 0.6s infinite; }
.aegis-pill.cyan { color: var(--aegis-cyan); border-color: rgba(0,212,255,0.35); }
.aegis-pill.cyan .dot { background: var(--aegis-cyan); box-shadow: 0 0 6px var(--aegis-cyan); }

@keyframes aegis-pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.4; } }
@keyframes aegis-alert {
  0%,100% { box-shadow: 0 0 0 0 rgba(255,0,51,0.6); }
  50%     { box-shadow: 0 0 12px 3px rgba(255,0,51,0.5); }
}
@keyframes aegis-fade-in {
  from { opacity: 0; transform: translateY(-6px); }
  to   { opacity: 1; transform: translateY(0); }
}

#aegis-console-toggle {
  position: fixed !important;
  top: 78px !important; left: 14px !important;
  width: 48px !important; height: 48px !important;
  border-radius: 50% !important;
  background: var(--aegis-bg2) !important;
  border: 2px solid var(--aegis-green) !important;
  color: var(--aegis-green) !important;
  font-family: 'Orbitron', sans-serif !important; font-weight: 900 !important;
  font-size: 18px !important; letter-spacing: 0 !important;
  z-index: 200 !important; cursor: pointer !important;
  box-shadow: 0 0 16px rgba(0,255,65,0.5) !important;
  animation: aegis-pulse 2s infinite !important;
  padding: 0 !important; min-width: 0 !important;
}
#aegis-console-toggle:hover { box-shadow: 0 0 24px rgba(0,255,65,0.85) !important; }

.aegis-console {
  background: rgba(10,14,20,0.92) !important;
  border-right: 1px solid var(--aegis-border);
  backdrop-filter: blur(12px);
  padding: 18px 14px !important;
  min-width: 320px !important;
  box-shadow: 4px 0 18px rgba(0,255,65,0.08);
}
.aegis-console h3 {
  font-family: 'Orbitron', sans-serif; letter-spacing: 2px;
  color: var(--aegis-green); font-size: 13px; margin: 4px 0 12px 0;
}

.aegis-stream {
  background: rgba(10,14,20,0.85) !important;
  border-left: 1px solid var(--aegis-border);
  padding: 10px 12px !important;
  min-width: 320px !important;
  min-height: 420px;
  height: calc(100vh - 200px);
  overflow-y: auto;
}
#aegis-agent-feed { min-height: 360px; }
.aegis-stream-title {
  font-family: 'Orbitron', sans-serif; letter-spacing: 2px;
  color: var(--aegis-red); font-size: 12px; font-weight: 700;
  display: flex; align-items: center; gap: 8px; margin-bottom: 10px;
}
.aegis-stream-title .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--aegis-red); box-shadow: 0 0 8px var(--aegis-red); animation: aegis-pulse 0.8s infinite; }
.agent-card {
  background: rgba(19,24,32,0.85);
  border-left: 3px solid var(--aegis-cyan);
  padding: 8px 10px; margin: 6px 0; border-radius: 4px;
  font-size: 11px; line-height: 1.4;
  animation: aegis-fade-in 0.3s ease-out;
}
.agent-card .head { display: flex; gap: 8px; align-items: center; margin-bottom: 4px; }
.agent-card .badge {
  font-family: 'Orbitron', sans-serif; font-size: 10px; letter-spacing: 1px; font-weight: 700;
  padding: 2px 6px; border-radius: 3px; background: rgba(0,0,0,0.4);
}
.agent-card .ts { color: var(--aegis-dim); font-size: 10px; margin-left: auto; }
.agent-card .body { color: var(--aegis-text); font-size: 11px; }
.agent-card .body .k { color: var(--aegis-dim); }
.agent-card .body .v { color: var(--aegis-text); }

.aegis-status-bar {
  background: rgba(10,14,20,0.95) !important;
  border-top: 1px solid var(--aegis-border);
  padding: 10px !important;
  height: 80px;
}
.aegis-cell {
  background: rgba(19,24,32,0.8); border: 1px solid var(--aegis-border);
  border-radius: 4px; padding: 8px 12px; min-height: 60px;
  display: flex; flex-direction: column; gap: 2px;
}
.aegis-cell .label { font-size: 10px; letter-spacing: 1.5px; color: var(--aegis-dim); }
.aegis-cell .value { font-family: 'Orbitron', sans-serif; font-weight: 700; font-size: 22px; }
.aegis-cell .sub { font-size: 9px; color: var(--aegis-dim); }
.aegis-cell.cyan .value { color: var(--aegis-cyan); }
.aegis-cell.green .value { color: var(--aegis-green); }
.aegis-cell.red .value { color: var(--aegis-red); }
.aegis-cell.amber .value { color: var(--aegis-amber); }

.aegis-launch-btn {
  background: linear-gradient(135deg, #ff0033, #b8002a) !important;
  color: white !important; font-family: 'Orbitron', sans-serif !important;
  letter-spacing: 2px !important; font-weight: 900 !important;
  border: 1px solid rgba(255,0,51,0.6) !important;
  box-shadow: 0 0 14px rgba(255,0,51,0.4) !important;
  padding: 14px !important; border-radius: 4px !important;
}
.aegis-launch-btn:hover { box-shadow: 0 0 24px rgba(255,0,51,0.7) !important; }

.aegis-swarm-btn {
  background: linear-gradient(135deg, #ffb800, #b88200) !important;
  color: #0a0e14 !important; font-family: 'Orbitron', sans-serif !important;
  letter-spacing: 2px !important; font-weight: 900 !important;
}

.aegis-tab-content { padding: 6px 4px; }
.weapon-card {
  background: rgba(19,24,32,0.85); border: 1px solid var(--aegis-border);
  border-radius: 4px; padding: 8px 10px; margin: 6px 0; font-size: 11px;
}
.weapon-card .name { color: var(--aegis-cyan); font-family: 'Orbitron', sans-serif; letter-spacing: 1px; font-weight: 700; }
.weapon-card .bar { background: var(--aegis-bg); height: 6px; border-radius: 3px; margin: 4px 0; overflow: hidden; }
.weapon-card .bar > div { height: 100%; background: linear-gradient(90deg, var(--aegis-green), var(--aegis-cyan)); }
.weapon-card .meta { display: flex; gap: 10px; color: var(--aegis-dim); font-size: 10px; }
.weapon-card.depleted .name { color: var(--aegis-red); }
.weapon-card.low .name { color: var(--aegis-amber); }

#aegis-bus textarea, #aegis-bus { display: none !important; }

.aegis-vp { background: var(--aegis-bg2); border: 1px solid var(--aegis-border); border-radius: 4px; }

.gradio-container .tabs > .tab-nav button { font-family: 'Orbitron', sans-serif !important; letter-spacing: 1.5px !important; font-size: 12px !important; }

/* Phase 2 — tab wrap inside the Command Console so all 4 tabs stay visible */
.aegis-console .tabs > .tab-nav,
.aegis-console .tab-nav {
  flex-wrap: wrap !important;
  overflow-x: auto !important;
  gap: 4px !important;
}
.aegis-console .tabs > .tab-nav button,
.aegis-console .tab-nav button {
  font-size: 11px !important; padding: 6px 8px !important; min-width: 0 !important;
}

/* Phase 2 — Defense Mode result panel */
.aegis-defense-status {
  font-family: 'JetBrains Mono', monospace; color: var(--aegis-cyan);
  font-size: 12px; line-height: 1.6; white-space: pre-wrap;
}
.aegis-defense-status .step { color: var(--aegis-cyan); animation: aegis-blink 0.8s infinite; }
.aegis-defense-status .done { color: var(--aegis-green); }
.defense-result {
  background: rgba(0,255,65,0.05); border: 1px solid var(--aegis-green);
  box-shadow: 0 0 20px rgba(0,255,65,0.25);
  padding: 16px; border-radius: 8px;
  font-family: 'JetBrains Mono', monospace; color: var(--aegis-text); font-size: 12px;
}
.defense-result h3 { color: var(--aegis-green); font-family: 'Orbitron', sans-serif;
  letter-spacing: 2px; margin: 0 0 10px 0; font-size: 14px; }
.defense-result table { width: 100%; border-collapse: collapse; }
.defense-result td { padding: 6px 8px; border-bottom: 1px solid #1f2937; vertical-align: top; }
.defense-result td:first-child { color: var(--aegis-dim); width: 45%; }
.defense-result td:last-child  { color: var(--aegis-text); }
.defense-result .ok  { color: var(--aegis-green); font-weight: 700; }
.defense-result .alt { color: var(--aegis-amber); }
.defense-result .action-buttons { margin-top: 12px; display: flex; gap: 10px; }
.aegis-missile-intercepted {
  font-family: 'Orbitron', sans-serif; letter-spacing: 2px; font-size: 14px; font-weight: 800;
  color: var(--aegis-green); text-shadow: 0 0 14px rgba(0,255,65,0.7);
  border: 1px solid var(--aegis-green); border-radius: 4px; padding: 10px 12px; margin-bottom: 12px;
  background: rgba(0,40,20,0.45); animation: aegis-fade-in 0.5s ease-out;
}
.defense-result .btn-primary {
  background: linear-gradient(135deg, #00ff41, #00b82a); color: #0a0e14;
  padding: 10px 16px; border: none; font-family: 'Orbitron', sans-serif;
  font-weight: 900; letter-spacing: 1.5px; cursor: pointer;
  box-shadow: 0 0 12px rgba(0,255,65,0.5);
}
.defense-result .btn-secondary {
  background: transparent; color: var(--aegis-red);
  padding: 10px 16px; border: 1px solid var(--aegis-red);
  font-family: 'Orbitron', sans-serif; font-weight: 900; letter-spacing: 1.5px; cursor: pointer;
}

@keyframes aegis-blink { 50% { opacity: 0.5; } }

/* Active threat banner shown on Defense Mode tab */
.aegis-threat-banner {
  background: rgba(255,0,51,0.08); border: 1px solid rgba(255,0,51,0.5);
  padding: 10px 12px; border-radius: 6px;
  color: var(--aegis-text); font-size: 11px; font-family: 'JetBrains Mono', monospace;
  margin-bottom: 10px;
}
.aegis-threat-banner .label { color: var(--aegis-red); font-weight: 700; letter-spacing: 1px; }
.aegis-threat-banner.idle  { background: rgba(107,114,128,0.08); border-color: var(--aegis-border); }
.aegis-threat-banner.idle .label { color: var(--aegis-dim); }
"""

# Gradio 6+ renders gr.HTML in an isolated subtree: global ``css=`` does not apply.
# Scoped templates below keep agent cards / defense text readable (fixes "blank" feed).
FEED_SCOPED_CSS = """
@keyframes aegis-feed-fade-in {
  from { opacity: 0; transform: translateY(-6px); }
  to { opacity: 1; transform: translateY(0); }
}
.aegis-feed-root {
  font-family: 'JetBrains Mono', ui-monospace, monospace;
  color: #e4e9f0;
  font-size: 11px;
  line-height: 1.4;
  min-height: 300px;
}
.agent-card {
  background: rgba(19,24,32,0.85);
  border-left: 3px solid #00d4ff;
  padding: 8px 10px;
  margin: 6px 0;
  border-radius: 4px;
  animation: aegis-feed-fade-in 0.3s ease-out;
}
.agent-card .head { display: flex; gap: 8px; align-items: center; margin-bottom: 4px; }
.agent-card .badge {
  font-family: 'Orbitron', ui-sans-serif, sans-serif;
  font-size: 10px;
  letter-spacing: 1px;
  font-weight: 700;
  padding: 2px 6px;
  border-radius: 3px;
  background: rgba(0,0,0,0.4);
}
.agent-card .ts { color: #6b7280; font-size: 10px; margin-left: auto; }
.agent-card .body { color: #e4e9f0; font-size: 11px; }
.agent-card .body .k { color: #6b7280; }
.agent-card .body .v { color: #e4e9f0; }
"""

DEFENSE_STATUS_SCOPED_CSS = """
@keyframes aegis-ds-blink { 50% { opacity: 0.45; } }
@keyframes aegis-ds-fade-in {
  from { opacity: 0; transform: translateY(-6px); }
  to { opacity: 1; transform: translateY(0); }
}
.aegis-ds-root {
  font-family: 'JetBrains Mono', ui-monospace, monospace;
  font-size: 12px;
  line-height: 1.6;
}
.aegis-defense-status {
  color: #00d4ff;
  white-space: pre-wrap;
}
.aegis-defense-status .step { color: #00d4ff; animation: aegis-ds-blink 0.8s infinite; }
.aegis-defense-status .done { color: #00ff41; }
.defense-result {
  background: rgba(0,255,65,0.05);
  border: 1px solid #00ff41;
  box-shadow: 0 0 20px rgba(0,255,65,0.25);
  padding: 16px;
  border-radius: 8px;
  color: #e4e9f0;
  font-size: 12px;
}
.defense-result h3 {
  color: #00ff41;
  font-family: 'Orbitron', ui-sans-serif, sans-serif;
  letter-spacing: 2px;
  margin: 0 0 10px 0;
  font-size: 14px;
}
.defense-result table { width: 100%; border-collapse: collapse; }
.defense-result td { padding: 6px 8px; border-bottom: 1px solid #1f2937; vertical-align: top; }
.defense-result td:first-child { color: #6b7280; width: 45%; }
.defense-result td:last-child { color: #e4e9f0; }
.defense-result .ok { color: #00ff41; font-weight: 700; }
.defense-result .alt { color: #ffb800; }
.aegis-missile-intercepted {
  font-family: 'Orbitron', ui-sans-serif, sans-serif;
  letter-spacing: 2px;
  font-size: 14px;
  font-weight: 800;
  color: #00ff41;
  text-shadow: 0 0 14px rgba(0,255,65,0.7);
  border: 1px solid #00ff41;
  border-radius: 4px;
  padding: 10px 12px;
  margin-bottom: 12px;
  background: rgba(0,40,20,0.45);
  animation: aegis-ds-fade-in 0.5s ease-out;
}
.aegis-threat-banner {
  background: rgba(255,0,51,0.08);
  border: 1px solid rgba(255,0,51,0.5);
  padding: 10px 12px;
  border-radius: 6px;
  color: #e4e9f0;
  font-size: 11px;
  margin-bottom: 10px;
}
.aegis-threat-banner .label { color: #ff0033; font-weight: 700; letter-spacing: 1px; }
.aegis-threat-banner.idle {
  background: rgba(107,114,128,0.08);
  border-color: #1f2937;
}
.aegis-threat-banner.idle .label { color: #6b7280; }
.aegis-defense-error {
  border: 1px solid #ff0033;
  background: rgba(255,0,51,0.08);
  border-radius: 8px;
  padding: 14px 16px;
  margin-top: 4px;
}
.aegis-defense-error-title {
  font-family: 'Orbitron', ui-sans-serif, sans-serif;
  color: #ff0033;
  font-size: 14px;
  letter-spacing: 2px;
  font-weight: 800;
  margin-bottom: 8px;
}
.aegis-defense-error-body {
  color: #e4e9f0;
  font-size: 11px;
  line-height: 1.55;
}
"""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# region agent log
DEBUG_LOG_PATH = ROOT / "debug-ea416e.log"
DEBUG_SESSION_ID = "ea416e"


def _debug_log(run_id: str, hypothesis_id: str, location: str, message: str, data: dict) -> None:
    try:
        payload = {
            "sessionId": DEBUG_SESSION_ID,
            "runId": run_id,
            "hypothesisId": hypothesis_id,
            "location": location,
            "message": message,
            "data": data,
            "timestamp": int(time.time() * 1000),
        }
        with DEBUG_LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, default=str) + "\n")
    except Exception:
        pass
# endregion


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _iframe(srcdoc: str, height: int = 540, elem_id: str | None = None) -> str:
    escaped = html_lib.escape(srcdoc, quote=True)
    eid = f' id="{elem_id}"' if elem_id else ""
    return (
        f'<iframe{eid} srcdoc="{escaped}" '
        f'class="aegis-vp" '
        f'style="width:100%;height:{height}px;border:1px solid #1f2937;background:#0a0e14;border-radius:6px" '
        f'sandbox="allow-scripts allow-same-origin"></iframe>'
    )


def _bearing_to_radar_angle(bearing_deg: float) -> float:
    """Map a bearing FROM origin TO target (compass) onto radar bearing where
    inbound threats appear at their bearing-of-origin (i.e. threats coming from
    the east show up east of center)."""
    return (bearing_deg + 180.0) % 360.0


def _enrich_threat(
    threat: dict,
    target_loc: dict,
    speed_mult: float = 1.0,
    rng: random.Random | None = None,
) -> dict:
    """Augment a threat dict with origin/target/bearing fields the UI needs."""
    rng = rng or random
    lat0, lng0, dist_km, bearing = compute_origin(
        target_loc["lat"], target_loc["lng"], threat["threat_class"], rng=rng
    )
    threat = dict(threat)
    threat["target_name"] = target_loc["name"]
    threat["target_city"] = target_loc.get("city")
    threat["target_lat"]  = target_loc["lat"]
    threat["target_lng"]  = target_loc["lng"]
    threat["origin_lat"]  = lat0
    threat["origin_lng"]  = lng0
    threat["distance_km"] = dist_km
    threat["bearing_to_target_deg"] = bearing
    threat["speed_kmh"]   = float(threat.get("speed_kmh", 0)) * speed_mult
    return threat


def _agent_card_html(node: str, partial: dict, threats_by_id: dict) -> str:
    badge = AGENT_BADGES.get(node, AGENT_BADGES["system"])
    color = badge["color"]
    body_html = _format_agent_body(node, partial, threats_by_id)
    return (
        f'<div class="agent-card" style="border-left-color:{color};">'
        f'  <div class="head">'
        f'    <span class="badge" style="color:{color};border:1px solid {color}40;">{badge["icon"]} {badge["name"]}</span>'
        f'    <span class="ts">{_ts()}</span>'
        f'  </div>'
        f'  <div class="body">{body_html}</div>'
        f'</div>'
    )


def _kv(k: str, v) -> str:
    return f'<span class="k">{k}:</span> <span class="v">{v}</span>'


def _format_agent_body(node: str, partial: dict, threats_by_id: dict) -> str:
    if not partial:
        return '<span class="k">(no update)</span>'

    if node == "weather_intel":
        w = partial.get("weather", {}) or {}
        return " &nbsp;".join([
            _kv("condition", w.get("condition", "?")),
            _kv("wind", f"{w.get('wind_kmh',0):.0f} km/h"),
            _kv("visibility", f"{w.get('visibility_km',0):.1f} km"),
        ])

    if node == "radar_analyst":
        analyses = partial.get("radar_analyses", []) or []
        a = analyses[0] if analyses else {}
        tid_short = str(a.get("threat_id", ""))[:8]
        return "<br>".join([
            " &nbsp;".join([
                _kv("id", tid_short),
                _kv("class", a.get("classification") or a.get("threat_class") or "?"),
                _kv("severity", a.get("severity", "?")),
                _kv("priority", a.get("priority", "?")),
                _kv("confidence", a.get("confidence", "?")),
            ]),
            f'<div style="color:#9ca3af;margin-top:4px;font-style:italic">"{html_lib.escape(str(a.get("reasoning",""))[:160])}"</div>'
            if a.get("reasoning") else "",
        ])

    if node == "tactical_commander":
        plan = partial.get("engagement_plan", {}) or {}
        assignments = plan.get("assignments", []) or []
        summary = plan.get("summary") or plan.get("tactical_notes") or ""
        lines = [_kv("assignments", len(assignments))]
        for a in assignments[:5]:
            lines.append(
                f'&nbsp;&nbsp;-> {str(a.get("threat_id",""))[:8]} '
                f'<span style="color:#ffb800">{a.get("weapon","?")}</span>'
            )
        if len(assignments) > 5:
            lines.append(f'&nbsp;&nbsp;-> (+{len(assignments)-5} more)')
        if summary:
            lines.append(f'<div style="color:#9ca3af;margin-top:4px;font-style:italic">{html_lib.escape(str(summary)[:180])}</div>')
        return "<br>".join(lines)

    if node == "intercept_executor":
        results = partial.get("intercept_results", []) or []
        r = results[0] if results else {}
        success = bool(r.get("success"))
        flag_color = "#00ff41" if success else "#ff0033"
        flag_text = "HIT" if success else "MISS"
        return " &nbsp;".join([
            _kv("id", str(r.get("threat_id",""))[:8]),
            _kv("weapon", r.get("weapon", "?")),
            f'<span style="color:{flag_color};font-weight:700">{flag_text}</span>',
            _kv("kp", f"{float(r.get('kill_probability',0) or 0):.2f}"),
            _kv("cost", f"${int(r.get('cost',0) or 0):,}"),
        ])

    if node == "battle_assessor":
        rep = partial.get("final_report", {}) or {}
        lines = [
            " &nbsp;".join([
                _kv("neutralized", rep.get("neutralized", "?")),
                _kv("leakers", rep.get("leakers", "?")),
                _kv("total cost", f"${int(rep.get('total_cost',0) or 0):,}"),
            ])
        ]
        if rep.get("tactical_assessment"):
            lines.append(f'<div style="color:#9ca3af;margin-top:4px;font-style:italic">{html_lib.escape(str(rep["tactical_assessment"])[:240])}</div>')
        elif rep.get("summary"):
            lines.append(f'<div style="color:#9ca3af;margin-top:4px;font-style:italic">{html_lib.escape(str(rep["summary"])[:240])}</div>')
        return "<br>".join(lines)

    if node == "battle_assessor_passthrough":
        return '<span class="k">no assignments — skipping intercepts</span>'

    return f'<pre style="font-size:10px;color:#9ca3af;margin:0;">{html_lib.escape(json.dumps(partial, default=str)[:200])}</pre>'

# ---------------------------------------------------------------------------
# UI fragment renderers
# ---------------------------------------------------------------------------


def render_top_nav(threat_level: str = "DEFCON-3", threat_color: str = "amber") -> str:
    return f"""
<div class="aegis-nav">
  <div class="brand">
    <span class="logo" style="color:#00ff41;">AEGIS</span>
    <div>
      <div class="title">AI AEGIS</div>
      <div class="subtitle">PAKISTAN CIVIL DEFENSE COMMAND</div>
    </div>
  </div>
  <div class="pills">
    <span class="aegis-pill green"><span class="dot"></span>SYSTEM ONLINE</span>
    <span class="aegis-pill {threat_color}"><span class="dot"></span>THREAT LEVEL: {threat_level}</span>
    <span class="aegis-pill cyan"><span class="dot"></span>COVERAGE: NATIONAL</span>
  </div>
  <div class="clock" id="aegis-clock">--:--:--</div>
</div>
<script>
(function(){{
  function tick(){{
    const el = document.getElementById('aegis-clock');
    if (!el) return;
    const d = new Date();
    const p = n => String(n).padStart(2,'0');
    el.textContent = `${{p(d.getHours())}}:${{p(d.getMinutes())}}:${{p(d.getSeconds())}} PKT`;
  }}
  tick(); if (window.__aegisClockInt) clearInterval(window.__aegisClockInt);
  window.__aegisClockInt = setInterval(tick, 1000);
}})();
</script>
"""


def _norm_session_stats(raw) -> dict:
    """Cumulative engagement counters for the current browser session (until reload)."""
    if not raw or not isinstance(raw, dict):
        return {"detected": 0, "neutralized": 0, "leaked": 0, "cost": 0}
    return {
        "detected": max(0, int(raw.get("detected", 0))),
        "neutralized": max(0, int(raw.get("neutralized", 0))),
        "leaked": max(0, int(raw.get("leaked", 0))),
        "cost": max(0, int(raw.get("cost", 0))),
    }


def _session_status_payload(base: dict, wave_n: int, wave_l: int, wave_c: int, inventory: dict) -> dict:
    """Merge committed session totals with the in-progress engagement wave."""
    return {
        "detected": base["detected"],
        "neutralized": base["neutralized"] + wave_n,
        "leaked": base["leaked"] + wave_l,
        "cost": base["cost"] + wave_c,
        "inventory": inventory,
    }


def render_status_bar(stats: dict) -> str:
    detected = stats.get("detected", 0)
    neutralized = stats.get("neutralized", 0)
    leaked = stats.get("leaked", 0)
    cost = stats.get("cost", 0)
    inv = stats.get("inventory", get_inventory())
    engaged = neutralized + leaked
    success_rate = (neutralized / engaged * 100) if engaged > 0 else 0.0
    cells = []
    cells.append(_status_cell("THREATS DETECTED", str(detected), "cyan"))
    cells.append(_status_cell("NEUTRALIZED", str(neutralized), "green"))
    cells.append(_status_cell("LEAKED", str(leaked), "red"))
    sr_color = "green" if success_rate >= 90 else ("amber" if success_rate >= 70 else "red")
    cells.append(_status_cell("SUCCESS RATE", f"{success_rate:.0f}%", sr_color))
    cost_m = cost / 1_000_000.0
    cpk = (cost / neutralized) if neutralized else 0
    cells.append(_status_cell("TOTAL COST", f"${cost_m:.2f}M", "amber", sub=f"${cpk:,.0f}/kill" if neutralized else ""))
    # Readiness: average inventory percent across the 6 weapons.
    rd = []
    for w, specs in DEFENSE_SYSTEMS.items():
        cur = inv.get(w, specs.get("inventory", 0))
        cap = specs.get("inventory", 1) or 1
        rd.append(min(1.0, cur / cap))
    rd_pct = (sum(rd) / len(rd)) * 100 if rd else 100
    rd_color = "green" if rd_pct >= 70 else ("amber" if rd_pct >= 40 else "red")
    cells.append(_status_cell("READINESS", f"{rd_pct:.0f}%", rd_color))
    return f'<div style="display:grid;grid-template-columns:repeat(6,1fr);gap:10px;">{"".join(cells)}</div>'


def _status_cell(label: str, value: str, color: str = "cyan", sub: str = "") -> str:
    return (
        f'<div class="aegis-cell {color}">'
        f'  <div class="label">{label}</div>'
        f'  <div class="value">{value}</div>'
        f'  {f"<div class=\"sub\">{sub}</div>" if sub else ""}'
        f'</div>'
    )


def render_arsenal(inventory: dict) -> str:
    cards = []
    icons = {
        "iron_dome":   "[ID]",
        "patriot_pac3":"[PAT]",
        "thaad":       "[TH]",
        "laser_dew":   "[LSR]",
        "phalanx":     "[PHX]",
        "davids_sling":"[DS]",
    }
    for w, specs in DEFENSE_SYSTEMS.items():
        cur = inventory.get(w, specs.get("inventory", 0))
        cap = specs.get("inventory", 1) or 1
        pct = max(0, min(100, int(cur / cap * 100)))
        cls = "depleted" if cur == 0 else ("low" if pct < 30 else "")
        status = "DEPLETED" if cur == 0 else ("LOW STOCK" if pct < 30 else "READY")
        status_color = "#ff0033" if cur == 0 else ("#ffb800" if pct < 30 else "#00ff41")
        cards.append(
            f'<div class="weapon-card {cls}">'
            f'  <div style="display:flex;justify-content:space-between;">'
            f'    <span class="name">{icons.get(w,"")} {w.upper().replace("_"," ")}</span>'
            f'    <span style="color:{status_color};font-size:10px;letter-spacing:1px;">{status}</span>'
            f'  </div>'
            f'  <div class="bar"><div style="width:{pct}%"></div></div>'
            f'  <div class="meta">'
            f'    <span>{cur}/{cap}</span>'
            f'    <span>${specs.get("cost",0):,}/shot</span>'
            f'    <span>kill {specs.get("kill_rate",0):.0%}</span>'
            f'  </div>'
            f'</div>'
        )
    return "".join(cards)


def render_battery_status() -> str:
    rows = []
    for bat in DEFENSE_BATTERIES:
        rows.append(
            f'<div style="display:flex;align-items:center;gap:8px;padding:6px 8px;border-bottom:1px solid #1f2937;font-size:11px;">'
            f'  <span style="width:8px;height:8px;border-radius:50%;background:#00ff41;box-shadow:0 0 6px #00ff41;"></span>'
            f'  <span style="color:#00d4ff;">{bat["id"]}</span>'
            f'  <span style="color:#e4e9f0;flex:1;">{bat["name"]}</span>'
            f'  <span style="color:#6b7280;">{bat["weapon"]}</span>'
            f'</div>'
        )
    return "".join(rows)


def render_threat_history(history: list) -> str:
    if not history:
        return '<div style="color:#6b7280;font-size:11px;padding:8px;">No launches yet.</div>'
    cards = []
    for h in history[-3:][::-1]:
        cards.append(
            f'<div style="background:rgba(19,24,32,0.85);border-left:2px solid #ff0033;padding:6px 8px;margin:4px 0;font-size:10px;border-radius:3px;">'
            f'  <div style="color:#ff0033;font-weight:700;">{h.get("threat_class","?")}</div>'
            f'  <div style="color:#e4e9f0;">→ {h.get("target_name","?")}</div>'
            f'  <div style="color:#6b7280;">{h.get("ts","")}</div>'
            f'</div>'
        )
    return "".join(cards)


# ---------------------------------------------------------------------------
# Async-to-sync streaming bridge
# ---------------------------------------------------------------------------


def _run_pipeline_sync(threats: list[dict], *, defer_intercept: bool = False):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    agen = stream_defense_pipeline(threats, defer_intercept=defer_intercept).__aiter__()
    try:
        while True:
            try:
                node, partial = loop.run_until_complete(agen.__anext__())
            except StopAsyncIteration:
                break
            yield node, partial
    finally:
        try:
            loop.run_until_complete(agen.aclose())
        except (RuntimeError, GeneratorExit, StopAsyncIteration):
            pass
        try:
            pending = asyncio.all_tasks(loop)
            if pending:
                for t in pending:
                    t.cancel()
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        except (RuntimeError, asyncio.CancelledError):
            pass
        loop.close()
        asyncio.set_event_loop(None)


def _run_intercept_sync(threats: list[dict], engagement_plan: dict, weather: dict):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    agen = stream_intercept_and_assess(threats, engagement_plan, weather).__aiter__()
    try:
        while True:
            try:
                node, partial = loop.run_until_complete(agen.__anext__())
            except StopAsyncIteration:
                break
            yield node, partial
    finally:
        try:
            loop.run_until_complete(agen.aclose())
        except (RuntimeError, GeneratorExit, StopAsyncIteration):
            pass
        try:
            pending = asyncio.all_tasks(loop)
            if pending:
                for t in pending:
                    t.cancel()
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        except (RuntimeError, asyncio.CancelledError):
            pass
        loop.close()
        asyncio.set_event_loop(None)


# ---------------------------------------------------------------------------
# Bus: JSON command sequence the JS dispatcher polls and sends to iframes
# ---------------------------------------------------------------------------


def _bus_payload(commands: list[dict]) -> str:
    return json.dumps({"seq": time.time_ns(), "commands": commands})


# ---------------------------------------------------------------------------
# Main launch handler (single threat OR swarm)
# ---------------------------------------------------------------------------


def _build_threats_for_launch(
    threat_label: str,
    target_label: str,
    speed_mult: float,
    swarm: bool,
    *,
    origin_country: str | None = None,
    origin_loc: str | None = None,
) -> list[dict]:
    threat_class = THREAT_LABEL_TO_CLASS.get(threat_label, "drone")
    target_name = LOCATION_LABEL_TO_NAME.get(target_label) if target_label else None
    if not target_name:
        target_loc = random.choice(PAKISTAN_LOCATIONS)
    else:
        target_loc = find_location(target_name) or random.choice(PAKISTAN_LOCATIONS)

    fixed_origin: tuple[float, float] | None = None
    origin_meta: tuple[str, str] | None = None
    if origin_country and origin_loc:
        o = origin_get_coordinates(origin_country, origin_loc)
        if o:
            fixed_origin = (float(o[0]), float(o[1]))
            origin_meta = (origin_country, origin_loc)

    if swarm:
        targets = random.sample(PAKISTAN_LOCATIONS, k=min(20, len(PAKISTAN_LOCATIONS)))
        rng_master = random.Random(42)
        if fixed_origin is None:
            ref = targets[0]
            lat0, lng0, _, _ = compute_origin(
                ref["lat"], ref["lng"], threat_class, rng=rng_master,
            )
            fixed_origin = (lat0, lng0)
            origin_meta = ("corridor", "auto-axis")
        rng = random.Random()
        out: list[dict] = []
        from src.ui.map_builder import calculate_bearing, haversine

        for i, tgt in enumerate(targets):
            t = generate_threat()
            if i % 2 == 0:
                t["threat_class"] = threat_class
                specs = THREAT_CLASSES.get(threat_class, {})
                if specs:
                    t["speed_kmh"] = random.uniform(*specs["speed_kmh"])
                    t["altitude_m"] = random.uniform(*specs["alt_m"])
            rng_i = random.Random(401 + i * 17)
            lat0, lng0 = fixed_origin
            t = dict(t)
            t["origin_lat"] = lat0 + rng_i.uniform(-0.06, 0.06)
            t["origin_lng"] = lng0 + rng_i.uniform(-0.06, 0.06)
            t["target_name"] = tgt["name"]
            t["target_city"] = tgt.get("city")
            t["target_lat"] = tgt["lat"]
            t["target_lng"] = tgt["lng"]
            if origin_meta:
                t["origin_country"] = origin_meta[0]
                t["origin_name"] = origin_meta[1]
            t["speed_kmh"] = float(t.get("speed_kmh", 0)) * float(speed_mult or 1.0)
            t["distance_km"] = haversine(
                t["origin_lat"], t["origin_lng"], tgt["lat"], tgt["lng"],
            )
            t["bearing_to_target_deg"] = calculate_bearing(
                t["origin_lat"], t["origin_lng"], tgt["lat"], tgt["lng"],
            )
            out.append(t)
        return out

    # Single threat
    t = generate_threat()
    t["threat_class"] = threat_class
    specs = THREAT_CLASSES.get(threat_class, {})
    if specs:
        t["speed_kmh"] = random.uniform(*specs["speed_kmh"])
        t["altitude_m"] = random.uniform(*specs["alt_m"])
    return [_enrich_threat(t, target_loc, speed_mult=speed_mult)]


def _initial_bus_commands(threats: list[dict]) -> list[dict]:
    """Return the immediate post-launch dispatch: 3D launches + radar contacts."""
    cmds = []
    for t in threats:
        cmds.append({
            "action": "launch_threat",
            "payload": {
                "id": t["id"],
                "origin_lat": t["origin_lat"], "origin_lng": t["origin_lng"],
                "target_lat": t["target_lat"], "target_lng": t["target_lng"],
                "threat_class": t["threat_class"],
            },
        })
        radar_angle = _bearing_to_radar_angle(t["bearing_to_target_deg"])
        # Distance % of radar range (clamp to scope)
        max_range_km = 2000
        dist_pct = min(100, max(5, t.get("distance_km", 100) / max_range_km * 100))
        cmds.append({
            "action": "add_contact",
            "payload": {
                "id": t["id"], "angle": radar_angle,
                "distance_pct": dist_pct,
                "type": "hostile",
                "label": t.get("threat_class", "?"),
            },
        })
    return cmds


# ---------------------------------------------------------------------------
# Phase 2 — ATTACK MODE / DEFENSE MODE helpers
# ---------------------------------------------------------------------------


def render_active_threat_banner(active: dict | None) -> str:
    """Banner shown at the top of the Defense Mode tab summarising the
    currently active inbound threat (set by the most recent ATTACK launch)."""
    if not active:
        return (
            '<div class="aegis-threat-banner idle">'
            '<span class="label">[STANDBY]</span> '
            'No active threat. Launch an attack from ATTACK MODE first.'
            '</div>'
        )
    flag = get_country_flag(active.get("origin_country", "")) or "??"
    eta = active.get("eta_sec")
    eta_str = "—" if eta is None else f"{int(eta // 60):d}:{int(eta % 60):02d}"
    return (
        '<div class="aegis-threat-banner">'
        f'<span class="label">[!] ACTIVE THREAT</span> '
        f'{html_lib.escape(active.get("threat_class", "?"))} from '
        f'{flag} {html_lib.escape(active.get("origin_name", "?"))} '
        f'-> {html_lib.escape(active.get("target_name", "?"))}'
        f'<br><span style="color:#6b7280;">Time to impact:</span> '
        f'<b>{eta_str}</b>'
        '</div>'
    )


def _defense_steps_html(done: list[str], current: str | None) -> str:
    """Render the running calculation steps as accumulated lines."""
    rows = []
    for line in done:
        rows.append(f'<div class="done">[OK] {html_lib.escape(line)}</div>')
    if current:
        rows.append(f'<div class="step">[..] {html_lib.escape(current)}</div>')
    return f'<div class="aegis-defense-status">{"".join(rows)}</div>'


def _defense_no_threat_error_html() -> str:
    """Shown when DEFENSE is run with no prior ATTACK / SWARM track."""
    return (
        '<div class="aegis-defense-error">'
        '<div class="aegis-defense-error-title">NO THREAT DETECTED</div>'
        '<div class="aegis-defense-error-body">'
        "There is no inbound missile on scope. Launch a scenario from "
        "<b>ATTACK MODE</b> (or <b>SWARM ATTACK</b>) first, then use "
        "<b>ANALYZE & DEFEND</b> after a track appears."
        "</div>"
        "</div>"
    )


def _backup_weapon(primary_weapon: str) -> dict:
    """Pick a reasonable second-best weapon for the backup row."""
    pri = DEFENSE_SYSTEMS.get(primary_weapon, {})
    pri_cost = pri.get("cost", 0)
    candidates = [
        (name, specs) for name, specs in DEFENSE_SYSTEMS.items()
        if name != primary_weapon and specs.get("inventory", 0) > 0
    ]
    if not candidates:
        return {"name": "—", "kill_rate": 0.0}
    candidates.sort(key=lambda kv: (
        abs((kv[1].get("cost", 0) or 0) - (pri_cost or 0)),
        -(kv[1].get("kill_rate", 0) or 0),
    ))
    name, specs = candidates[0]
    return {"name": name, "kill_rate": specs.get("kill_rate", 0.0)}


def _render_defense_recommendation(plan: dict, active: dict | None) -> str:
    """Render the final defense recommendation HTML table."""
    assignments = (plan or {}).get("assignments") or []
    if not assignments:
        return (
            '<div class="defense-result"><h3>DEFENSE RECOMMENDATION</h3>'
            '<div style="color:#ff0033;">Tactical commander returned no viable assignment. '
            'Likely a temporary AI service error — try again, or switch to manual override.</div>'
            '</div>'
        )
    primary = assignments[0]
    weapon = primary.get("weapon", "iron_dome")
    specs = DEFENSE_SYSTEMS.get(weapon, {})
    kp = float(primary.get("predicted_kill_probability") or specs.get("kill_rate") or 0.0)
    cost = primary.get("estimated_cost_usd") or specs.get("cost") or 0
    intercept_alt_km = round((specs.get("alt_m", 0) or 0) / 1000, 1)
    intercept_range = primary.get("intercept_range_km") or "—"
    backup = _backup_weapon(weapon)
    thaad_cost = DEFENSE_SYSTEMS.get("thaad", {}).get("cost", 11_000_000)
    savings = max(0, int(thaad_cost) - int(cost or 0))
    threat_label = (active or {}).get("threat_class", "?")
    target_label = (active or {}).get("target_name", "?")
    rationale = primary.get("rationale") or plan.get("summary") or ""
    ready_banner = ""
    if kp >= 0.45:
        ready_banner = (
            '<div class="aegis-missile-intercepted" style="border-color:#00d4ff;color:#00d4ff;'
            'text-shadow:0 0 10px rgba(0,212,255,0.6);">'
            "ENGAGEMENT READY — commit with <b>LAUNCH INTERCEPTOR</b> below (not intercepted yet)"
            "</div>"
        )
    commit_hint = (
        '<p style="color:#9ca3af;font-size:11px;margin:10px 0 0 0;line-height:1.4;">'
        "After review, use the <b>LAUNCH INTERCEPTOR</b> or <b>STAND DOWN</b> buttons "
        '<span style="color:#6b7280;">(under DEFENSE MODE, below this panel)</span> '
        "to arm the firing solution or allow impact.</p>"
    )

    return (
        '<div class="defense-result">'
        f"{ready_banner}"
        '<h3>DEFENSE RECOMMENDATION</h3>'
        '<table>'
        f'<tr><td>Threat:</td><td>{html_lib.escape(str(threat_label))} -> '
        f'{html_lib.escape(str(target_label))}</td></tr>'
        f'<tr><td>Optimal Weapon:</td><td><b>{html_lib.escape(weapon.upper().replace("_", " "))}</b></td></tr>'
        f'<tr><td>Kill Probability:</td><td><span class="ok">{kp * 100:.1f}%</span></td></tr>'
        f'<tr><td>Cost / shot:</td><td>${int(cost):,}</td></tr>'
        f'<tr><td>Intercept Range:</td><td>{intercept_range} km</td></tr>'
        f'<tr><td>Intercept Altitude:</td><td>{intercept_alt_km} km (max ceiling)</td></tr>'
        f'<tr><td>Backup Weapon:</td><td><span class="alt">{html_lib.escape(backup["name"].upper().replace("_", " "))}</span> '
        f'({float(backup["kill_rate"]) * 100:.0f}% kill)</td></tr>'
        f'<tr><td>Cost Savings vs THAAD:</td><td><span class="ok">${savings:,}</span></td></tr>'
        '</table>'
        f'<div style="margin-top:8px; color:#9ca3af; font-style:italic;">{html_lib.escape(str(rationale))[:240]}</div>'
        f"{commit_hint}"
        "</div>"
    )


def _build_attack_threat(threat_label: str, origin_country: str, origin_loc: str,
                         target_label: str, speed_mult: float) -> dict | None:
    """Build a single threat dict with explicit user-chosen origin and target."""
    threat_class = THREAT_LABEL_TO_CLASS.get(threat_label, "drone")
    target_name = LOCATION_LABEL_TO_NAME.get(target_label) if target_label else None
    target_loc = find_location(target_name) if target_name else None
    if target_loc is None:
        target_loc = random.choice(PAKISTAN_LOCATIONS)
    origin = origin_get_coordinates(origin_country, origin_loc) if origin_country and origin_loc else None
    if origin is None:
        return None  # caller should show an error
    origin_lat, origin_lng = origin
    t = generate_threat()
    t["threat_class"] = threat_class
    specs = THREAT_CLASSES.get(threat_class, {})
    if specs:
        t["speed_kmh"] = random.uniform(*specs["speed_kmh"])
        t["altitude_m"] = random.uniform(*specs["alt_m"])
    t["speed_kmh"] = float(t.get("speed_kmh", 0)) * float(speed_mult or 1.0)
    t["origin_lat"] = origin_lat
    t["origin_lng"] = origin_lng
    t["origin_name"] = origin_loc
    t["origin_country"] = origin_country
    t["target_lat"] = target_loc["lat"]
    t["target_lng"] = target_loc["lng"]
    t["target_name"] = target_loc["name"]
    t["target_city"] = target_loc.get("city")
    # Compute approximate ETA + inbound bearing for radar mapping.
    from src.ui.map_builder import calculate_bearing, haversine
    dist_km = haversine(origin_lat, origin_lng, target_loc["lat"], target_loc["lng"])
    t["distance_km"] = dist_km
    t["bearing_to_target_deg"] = calculate_bearing(
        origin_lat, origin_lng, target_loc["lat"], target_loc["lng"],
    )
    t["eta_sec"] = (dist_km / max(t["speed_kmh"], 1.0)) * 3600.0 if t["speed_kmh"] else None
    return t


def handle_attack(threat_label, origin_country, origin_loc, target_label, speed_mult, history, feed_accum, session_stats):
    """ATTACK MODE: client-side Leaflet trajectory (no iframe flicker), then pipeline."""
    pri = feed_accum or ""
    threat = _build_attack_threat(threat_label, origin_country, origin_loc, target_label,
                                  float(speed_mult or 1.0))
    inventory = get_inventory()
    sess = _norm_session_stats(session_stats)

    if threat is None:
        err_html = (
            '<div class="agent-card" style="border-left-color:#ff0033;">'
            '<div class="head"><span class="badge" style="color:#ff0033;border:1px solid #ff003388;">[ERR] LAUNCH</span>'
            f'<span class="ts">{_ts()}</span></div>'
            '<div class="body">No origin selected — pick a country AND a launch site.</div>'
            '</div>'
        )
        feed_out = err_html + pri
        nav = render_top_nav("DEFCON-3", "amber")
        status_bar = render_status_bar({**sess, "inventory": inventory})
        map_html_idle = _iframe(build_pakistan_map(inventory=inventory),
                                height=540, elem_id="aegis-map-frame")
        yield (
            feed_out, map_html_idle, _bus_payload([]), nav, status_bar,
            render_arsenal(inventory), render_threat_history(history or []),
            history or [], None,
            render_active_threat_banner(None),
            feed_out,
            sess,
            None,
        )
        return

    threats = [threat]
    threats_by_id = {threat["id"]: threat}
    base = dict(sess)
    base["detected"] += 1

    # Initial transmission card (prepend — accumulate with prior log)
    intro = (
        '<div class="agent-card" style="border-left-color:#ffb800;">'
        '<div class="head"><span class="badge" style="color:#ffb800;border:1px solid #ffb80055;">'
        '[CMD] ATTACK</span>'
        f'<span class="ts">{_ts()}</span></div>'
        '<div class="body">'
        f'<span class="k">threat:</span> <span class="v">{threat["threat_class"]}</span> &nbsp;'
        f'<span class="k">origin:</span> <span class="v">'
        f'{get_country_flag(origin_country)} {html_lib.escape(origin_loc)}</span> &nbsp;'
        f'<span class="k">target:</span> <span class="v">{html_lib.escape(threat["target_name"])}</span>'
        f' ({html_lib.escape(threat.get("target_city") or "")})'
        '</div></div>'
    )
    feed_html = intro + pri
    nav = render_top_nav("DEFCON-2", "red")
    status_bar = render_status_bar(_session_status_payload(base, 0, 0, 0, inventory))
    new_history = list(history or [])
    new_history.append({"threat_class": threat["threat_class"],
                        "target_name": threat["target_name"], "ts": _ts()})
    new_history = new_history[-20:]

    bus = _bus_payload(_initial_bus_commands(threats))

    traj_html = build_client_trajectory_map_html(
        threat["origin_lat"],
        threat["origin_lng"],
        threat["target_lat"],
        threat["target_lng"],
        threat["threat_class"],
        str(threat.get("id", "")),
        speed_kmh=float(threat.get("speed_kmh") or 0),
        inventory=inventory,
    )
    map_html = _iframe(traj_html, height=540, elem_id="aegis-map-frame")
    yield (
        feed_html, map_html, bus, nav, status_bar,
        render_arsenal(inventory), render_threat_history(new_history),
        new_history, threat,
        render_active_threat_banner(threat),
        feed_html,
        gr.update(),
        gr.update(),
    )
    bus = _bus_payload([])

    # ---- Detection / planning only (intercept held until DEFENSE commit) ----
    pending_cmds: list[dict] = []
    last_plan: dict = {}
    last_weather: dict = {}
    for node, partial in _run_pipeline_sync(threats, defer_intercept=True):
        feed_html = _agent_card_html(node, partial, threats_by_id) + feed_html
        if node == "weather_intel":
            last_weather = dict(partial.get("weather") or {})
        elif node == "tactical_commander":
            last_plan = dict(partial.get("engagement_plan") or {})
        frame_cmds = pending_cmds
        pending_cmds = []
        bus = _bus_payload(frame_cmds)
        inventory = get_inventory()
        status_bar = render_status_bar(_session_status_payload(base, 0, 0, 0, inventory))
        time.sleep(0.04)  # Let streamed gr.HTML updates flush between LangGraph nodes
        yield (
            feed_html, map_html, bus, nav, status_bar,
            render_arsenal(inventory), render_threat_history(new_history),
            new_history, threat,
            render_active_threat_banner(threat),
            feed_html,
            gr.update(),
            gr.update(),
        )

    inventory = get_inventory()
    map_html = _iframe(
        build_pakistan_map(threats=threats, intercepts=[], inventory=inventory),
        height=540, elem_id="aegis-map-frame",
    )
    nav = render_top_nav("DEFCON-3", "amber")
    session_out = dict(base)
    pending_payload = {
        "threats": list(threats),
        "engagement_plan": last_plan,
        "weather": last_weather,
    }
    yield (
        feed_html, map_html, _bus_payload([]), nav,
        render_status_bar({**session_out, "inventory": inventory}),
        render_arsenal(inventory), render_threat_history(new_history),
        new_history, threat,
        render_active_threat_banner(threat),
        feed_html,
        session_out,
        pending_payload,
    )


def handle_defense(active_threat, pending_raw):
    """DEFENSE MODE: step animation + recommendation from attack-phase plan when available."""
    pending = pending_raw if isinstance(pending_raw, dict) else None
    pending_threats = (pending or {}).get("threats") or []
    if not active_threat and not pending_threats:
        yield (_defense_no_threat_error_html(), gr.update())
        return

    effective = active_threat if active_threat else pending_threats[0]

    steps = [
        "Initializing threat assessment...",
        "Cross-referencing radar databases...",
        "Running interception algorithms...",
        "Calculating weapon-to-target match...",
        "Optimizing for cost + accuracy...",
    ]
    done: list[str] = []
    for step in steps:
        yield (_defense_steps_html(done, step), gr.update())
        time.sleep(0.8)
        done.append(step)
        yield (_defense_steps_html(done, None), gr.update())

    stored_plan = (pending or {}).get("engagement_plan") if pending else None
    assignments = (stored_plan or {}).get("assignments") if stored_plan else None
    if assignments:
        plan = stored_plan
    else:
        weather = get_weather()
        inventory = get_inventory()
        severity = 9 if effective.get("threat_class") in {"icbm", "hypersonic", "ballistic"} else 6
        analyses = [{
            "threat_id": effective.get("id"),
            "threat_class": effective.get("threat_class"),
            "classification": effective.get("threat_class"),
            "severity": severity,
            "time_to_impact_seconds": effective.get("eta_sec"),
            "confidence": 0.9,
            "recommended_response_layer": "air defense",
            "reasoning": "Phase-2 defense-mode synthesised analysis (origin + class fixed by user).",
        }]
        try:
            from src.agents import tactical_commander
            plan = tactical_commander.plan_engagement(analyses, weather, inventory)
        except Exception as exc:
            plan = {"assignments": [], "summary": f"agent error: {exc}"}

    yield (
        _render_defense_recommendation(plan, effective),
        gr.update(),
    )


def handle_launch(
    threat_label,
    target_label,
    speed_mult,
    swarm_mode,
    history,
    origin_country,
    origin_loc,
    feed_accum,
    session_stats,
):
    pri = feed_accum or ""
    # region agent log
    _debug_log(
        "pre-audit",
        "H1,H3",
        "app.py:handle_launch.entry",
        "Launch handler entered",
        {
            "threat_label": threat_label,
            "target_label": target_label,
            "speed_mult": speed_mult,
            "swarm_mode": swarm_mode,
            "history_len": len(history or []),
            "origin_set": bool(origin_country and origin_loc),
        },
    )
    # endregion
    threats = _build_threats_for_launch(
        threat_label,
        target_label,
        float(speed_mult or 1.0),
        bool(swarm_mode),
        origin_country=origin_country or None,
        origin_loc=origin_loc or None,
    )
    threats_by_id = {t["id"]: t for t in threats}
    # region agent log
    _debug_log(
        "pre-audit",
        "H1,H2",
        "app.py:handle_launch.threats_built",
        "Threats enriched",
        {
            "count": len(threats),
            "first_keys": sorted(threats[0].keys()) if threats else [],
            "first_id": threats[0].get("id") if threats else None,
            "first_class": threats[0].get("threat_class") if threats else None,
            "first_target": threats[0].get("target_name") if threats else None,
        },
    )
    # endregion

    # Initial UI state
    sess = _norm_session_stats(session_stats)
    base = dict(sess)
    base["detected"] += len(threats)
    inventory = get_inventory()
    feed_html = pri

    # Initial agent card
    intro = (
        f'<div class="agent-card" style="border-left-color:#ffb800;">'
        f'  <div class="head"><span class="badge" style="color:#ffb800;border:1px solid #ffb80055;">[CMD] LAUNCH</span>'
        f'  <span class="ts">{_ts()}</span></div>'
        f'  <div class="body">'
        f'    <span class="k">threats:</span> <span class="v">{len(threats)}</span> &nbsp;'
        f'    <span class="k">primary class:</span> <span class="v">{threats[0]["threat_class"]}</span><br>'
        f'    <span class="k">primary target:</span> <span class="v">{threats[0]["target_name"]}</span> '
        f'    <span class="k">city:</span> <span class="v">{threats[0]["target_city"]}</span>'
        f'  </div>'
        f'</div>'
    )
    feed_html = intro + feed_html

    # Initial bus dispatch (3D + radar)
    bus = _bus_payload(_initial_bus_commands(threats))

    # Build map (with threats, no intercepts yet)
    map_html = _iframe(build_pakistan_map(threats=threats, inventory=inventory), height=540, elem_id="aegis-map-frame")
    # region agent log
    try:
        bus_obj = json.loads(bus)
    except Exception:
        bus_obj = {}
    _debug_log(
        "pre-audit",
        "H2,H4",
        "app.py:handle_launch.initial_artifacts",
        "Initial map and bus payload built",
        {
            "map_html_len": len(map_html),
            "bus_command_count": len(bus_obj.get("commands", [])),
            "bus_actions": [c.get("action") for c in bus_obj.get("commands", [])],
        },
    )
    # endregion

    # Update history
    new_history = list(history or [])
    for t in threats:
        new_history.append({"threat_class": t["threat_class"], "target_name": t["target_name"], "ts": _ts()})
    new_history = new_history[-20:]

    nav = render_top_nav("DEFCON-2", "red")
    status_bar = render_status_bar(_session_status_payload(base, 0, 0, 0, inventory))
    primary = threats[0] if threats else None

    yield (
        feed_html, map_html, bus, nav, status_bar,
        render_arsenal(inventory), render_threat_history(new_history),
        new_history,
        primary,
        render_active_threat_banner(primary),
        feed_html,
        gr.update(),
        gr.update(),
    )

    # Planning only — intercepts commit via DEFENSE / LAUNCH INTERCEPTOR
    pending_cmds: list[dict] = []
    last_plan: dict = {}
    last_weather: dict = {}

    for node, partial in _run_pipeline_sync(threats, defer_intercept=True):
        # region agent log
        _debug_log(
            "pre-audit",
            "H2,H5",
            "app.py:handle_launch.pipeline_update",
            "Pipeline yielded node update",
            {
                "node": node,
                "partial_keys": sorted((partial or {}).keys()),
                "assignment_count": len(((partial or {}).get("engagement_plan") or {}).get("assignments", []))
                if node == "tactical_commander" else None,
                "intercept_count": None,
                "report_keys": None,
            },
        )
        # endregion
        feed_html = _agent_card_html(node, partial, threats_by_id) + feed_html
        if node == "weather_intel":
            last_weather = dict(partial.get("weather") or {})
        elif node == "tactical_commander":
            last_plan = dict(partial.get("engagement_plan") or {})
        pending_cmds = []
        bus = _bus_payload(pending_cmds)
        inventory = get_inventory()
        status_bar = render_status_bar(_session_status_payload(base, 0, 0, 0, inventory))
        time.sleep(0.04)

        yield (
            feed_html, map_html, bus, nav, status_bar,
            render_arsenal(inventory), render_threat_history(new_history),
            new_history,
            primary,
            render_active_threat_banner(primary),
            feed_html,
            gr.update(),
            gr.update(),
        )

    inventory = get_inventory()
    map_html = _iframe(
        build_pakistan_map(threats=threats, intercepts=[], inventory=inventory),
        height=540, elem_id="aegis-map-frame",
    )
    nav = render_top_nav("DEFCON-3", "amber")
    session_out = dict(base)
    pending_payload = {
        "threats": list(threats),
        "engagement_plan": last_plan,
        "weather": last_weather,
    }
    status_bar = render_status_bar({**session_out, "inventory": inventory})
    # region agent log
    _debug_log(
        "pre-audit",
        "H3,H5",
        "app.py:handle_launch.final",
        "Launch handler completed",
        {
            "detected": session_out["detected"],
            "neutralized": session_out["neutralized"],
            "leaked": session_out["leaked"],
            "total_cost": session_out["cost"],
            "intercept_records": 0,
            "inventory": inventory,
        },
    )
    # endregion
    yield (
        feed_html, map_html, bus, nav, status_bar,
        render_arsenal(inventory), render_threat_history(new_history),
        new_history,
        primary,
        render_active_threat_banner(primary),
        feed_html,
        session_out,
        pending_payload,
    )


def handle_commit_intercept(pending_raw, session_stats, feed_accum):
    """Run intercept + assessor for a pending attack/swarm; drives bus + session tallies."""
    pri = feed_accum or ""
    pending = pending_raw if isinstance(pending_raw, dict) else None
    base = _norm_session_stats(session_stats)
    if not pending or not pending.get("threats"):
        err = (
            '<div class="agent-card" style="border-left-color:#ff0033;">'
            '<div class="head"><span class="badge" style="color:#ff0033;">[ERR] COMMIT</span>'
            f'<span class="ts">{_ts()}</span></div>'
            '<div class="body">No pending engagement — launch ATTACK or SWARM first.</div></div>'
        )
        inv = get_inventory()
        nav = render_top_nav("DEFCON-3", "amber")
        yield (
            err + pri,
            gr.update(),
            _bus_payload([]),
            nav,
            render_status_bar({**base, "inventory": inv}),
            render_arsenal(inv),
            gr.update(),
            pending_raw,
            err + pri,
        )
        return

    threats = pending["threats"]
    plan = pending.get("engagement_plan") or {}
    weather = pending.get("weather") or get_weather()
    threats_by_id = {t["id"]: t for t in threats}
    intro = (
        '<div class="agent-card" style="border-left-color:#00ff41;">'
        f'<div class="head"><span class="badge" style="color:#00ff41;border:1px solid #00ff4188;">'
        f'[CMD] INTERCEPT COMMIT</span><span class="ts">{_ts()}</span></div>'
        f'<div class="body">Executing stored firing solution for <span class="v">{len(threats)}</span> track(s).</div>'
        "</div>"
    )
    feed_html = intro + pri
    nav = render_top_nav("DEFCON-2", "red")
    wave_n, wave_l, wave_c = 0, 0, 0
    pending_cmds: list[dict] = []
    intercept_records: list[dict] = []
    map_html = gr.update()

    for node, partial in _run_intercept_sync(threats, plan, weather):
        feed_html = _agent_card_html(node, partial, threats_by_id) + feed_html
        if node == "intercept_executor":
            results = partial.get("intercept_results", []) or []
            for r in results:
                intercept_records.append(r)
                tid = r.get("threat_id")
                weapon = r.get("weapon", "iron_dome")
                bat = battery_for_weapon(weapon)
                if bat:
                    pending_cmds.append({
                        "action": "launch_interceptor",
                        "payload": {
                            "battery_lat": bat["lat"],
                            "battery_lng": bat["lng"],
                            "threat_id": tid,
                            "weapon": weapon,
                        },
                    })
                if r.get("success"):
                    pending_cmds.append({"action": "remove_contact", "payload": {"id": tid}})
                    pending_cmds.append({
                        "action": "aegis_trajectory_outcome",
                        "payload": {"threat_id": tid, "outcome": "intercept"},
                    })
                    wave_n += 1
                else:
                    pending_cmds.append({
                        "action": "aegis_trajectory_outcome",
                        "payload": {"threat_id": tid, "outcome": "impact"},
                    })
                    wave_l += 1
                wave_c += int(r.get("cost", 0) or 0)
        elif node == "battle_assessor":
            rep = partial.get("final_report", {}) or {}
            n2 = rep.get("neutralized")
            l2 = rep.get("leakers")
            c2 = rep.get("total_cost")
            if n2 is not None:
                wave_n = int(n2)
            if l2 is not None:
                wave_l = int(l2)
            if c2 is not None:
                wave_c = int(c2)
        bus = _bus_payload(pending_cmds)
        pending_cmds = []
        inv = get_inventory()
        status_bar = render_status_bar(
            _session_status_payload(base, wave_n, wave_l, wave_c, inv),
        )
        time.sleep(0.04)
        yield (
            feed_html,
            map_html,
            bus,
            nav,
            status_bar,
            render_arsenal(inv),
            gr.update(),
            gr.update(),
            feed_html,
        )

    inv = get_inventory()
    map_html = _iframe(
        build_pakistan_map(threats=threats, intercepts=intercept_records, inventory=inv),
        height=540,
        elem_id="aegis-map-frame",
    )
    nav = render_top_nav("DEFCON-3", "amber")
    session_out = dict(base)
    session_out["neutralized"] += wave_n
    session_out["leaked"] += wave_l
    session_out["cost"] += wave_c
    yield (
        feed_html,
        map_html,
        _bus_payload([]),
        nav,
        render_status_bar({**session_out, "inventory": inv}),
        render_arsenal(inv),
        session_out,
        None,
        feed_html,
    )


def handle_stand_down(pending_raw, session_stats, feed_accum):
    """Abandon pending wave: impact visuals + leak tally, no agent intercept."""
    pri = feed_accum or ""
    pending = pending_raw if isinstance(pending_raw, dict) else None
    base = _norm_session_stats(session_stats)
    threats = (pending or {}).get("threats") or []
    if not threats:
        err = (
            '<div class="agent-card" style="border-left-color:#ffb800;">'
            '<div class="head"><span class="badge" style="color:#ffb800;">[WARN]</span>'
            f'<span class="ts">{_ts()}</span></div>'
            '<div class="body">Nothing to stand down — no pending engagement.</div></div>'
        )
        inv = get_inventory()
        nav = render_top_nav("DEFCON-3", "amber")
        return (
            err + pri,
            gr.update(),
            _bus_payload([]),
            nav,
            render_status_bar({**base, "inventory": inv}),
            render_arsenal(inv),
            gr.update(),
            pending_raw,
            err + pri,
        )
    cmds: list[dict] = []
    for t in threats:
        tid = str(t.get("id", ""))
        cmds.append({
            "action": "aegis_trajectory_outcome",
            "payload": {"threat_id": tid, "outcome": "impact"},
        })
        cmds.append({"action": "remove_contact", "payload": {"id": tid}})
    bus = _bus_payload(cmds)
    session_out = dict(base)
    session_out["leaked"] += len(threats)
    inv = get_inventory()
    card = (
        '<div class="agent-card" style="border-left-color:#ff0033;">'
        f'<div class="head"><span class="badge" style="color:#ff0033;">[CMD] STAND DOWN</span>'
        f'<span class="ts">{_ts()}</span></div>'
        f'<div class="body">Wave written off — <span class="v">{len(threats)}</span> impact(s) simulated.</div>'
        "</div>"
    )
    feed_out = card + pri
    nav = render_top_nav("DEFCON-3", "amber")
    return (
        feed_out,
        gr.update(),
        bus,
        nav,
        render_status_bar({**session_out, "inventory": inv}),
        render_arsenal(inv),
        session_out,
        None,
        feed_out,
    )


def handle_reset(history, session_stats):
    nav = render_top_nav("DEFCON-3", "amber")
    inventory = get_inventory()
    map_html = _iframe(build_pakistan_map(inventory=inventory), height=540, elem_id="aegis-map-frame")
    bus = _bus_payload([{"action": "reset", "payload": {}}, {"action": "clear", "payload": {}}])
    sess = _norm_session_stats(session_stats)
    return (
        "", map_html, bus, nav,
        render_status_bar({**sess, "inventory": inventory}),
        render_arsenal(inventory),
        render_threat_history(history or []),
        history or [],
        None,
        render_active_threat_banner(None),
        "",
        sess,
        None,
    )


def handle_start_feed():
    """Clear accumulated LIVE TRANSMISSION log (explicit operator ack)."""
    return "", ""


# ---------------------------------------------------------------------------
# Bus dispatcher JS (installed via demo.load(js=...))
# ---------------------------------------------------------------------------

DISPATCHER_JS = r"""
() => {
  if (window.__aegisBootstrapped) return;
  window.__aegisBootstrapped = true;
  let lastSeq = 0;
  function tick() {
    const bus = document.querySelector('#aegis-bus textarea');
    if (!bus || !bus.value) return;
    let payload;
    try { payload = JSON.parse(bus.value); } catch { return; }
    if (!payload || payload.seq === lastSeq) return;
    lastSeq = payload.seq;
    const cmds = payload.commands || [];
    const iframes = document.querySelectorAll('iframe.aegis-vp');
    cmds.forEach(c => {
      iframes.forEach(f => {
        try { f.contentWindow.postMessage(c, '*'); } catch {}
      });
    });
  }
  setInterval(tick, 200);

  // Keyboard shortcut: 'C' toggles command console FAB
  document.addEventListener('keydown', (e) => {
    if (e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA')) return;
    if (e.key === 'c' || e.key === 'C') {
      const fab = document.getElementById('aegis-console-toggle');
      if (fab) fab.click();
    }
  });
}
"""


# ---------------------------------------------------------------------------
# UI builder
# ---------------------------------------------------------------------------


def build_app() -> gr.Blocks:
    initial_inventory = get_inventory()

    with gr.Blocks(title="AI AEGIS Command Center") as demo:
        # Top nav (live-updated by handlers)
        nav = gr.HTML(value=render_top_nav(), elem_id="aegis-nav")

        gr.HTML(
            '<div id="aegis-console-hint" style="font-size:11px;color:#9ca3af;padding:6px 14px;'
            'border-bottom:1px solid #1f2937;background:rgba(19,24,32,0.65);">'
            '<span style="color:#00ff41;font-weight:600;">LEFT PANEL</span>: '
            '<span style="color:#00d4ff;">ATTACK MODE</span> (launch) and '
            '<span style="color:#ffb800;">DEFENSE MODE</span> (recommendation) — '
            'toggle with <span style="color:#00ff41;">CMD</span> or key '
            '<span style="border:1px solid #374151;padding:0 5px;border-radius:3px;">C</span>.</div>'
        )

        # Floating command console toggle FAB
        fab = gr.Button("CMD", elem_id="aegis-console-toggle")

        # State (console starts open so Attack/Defense tabs are visible immediately)
        console_open = gr.State(True)
        history_state = gr.State([])
        active_threat_state = gr.State(None)
        feed_accum_state = gr.State("")
        session_stats_state = gr.State(
            {"detected": 0, "neutralized": 0, "leaked": 0, "cost": 0},
        )
        pending_intercept_state = gr.State(None)

        # Hidden bus
        bus = gr.Textbox(value="", elem_id="aegis-bus", visible=True)

        with gr.Row():
            # ---- Command Console (left, collapsible) ----
            with gr.Column(visible=True, scale=0, min_width=380, elem_classes=["aegis-console"]) as console_col:
                with gr.Tabs():
                    with gr.TabItem("ATTACK MODE"):
                        gr.HTML('<h3>SIMULATE INCOMING THREAT</h3>')
                        threat_dd = gr.Dropdown(
                            THREAT_LABELS, value=THREAT_LABELS[0],
                            label="Threat Type", elem_id="aegis-threat-dd",
                        )
                        countries = get_country_list()
                        country_dd = gr.Dropdown(
                            countries, value=countries[0],
                            label="Origin Country", elem_id="aegis-country-dd",
                        )
                        origin_loc_dd = gr.Dropdown(
                            get_locations_for_country(countries[0]),
                            value=(get_locations_for_country(countries[0]) or [None])[0],
                            label="Origin Location", elem_id="aegis-origin-loc-dd",
                        )
                        gr.Dropdown(
                            ["Pakistan"], value="Pakistan",
                            label="Target Country", interactive=False,
                        )
                        target_dd = gr.Dropdown(
                            LOCATION_LABELS, value=LOCATION_LABELS[0],
                            label="Target Location", elem_id="aegis-target-dd",
                        )
                        speed_slider = gr.Slider(
                            minimum=0.5,
                            maximum=2.0,
                            value=1.0,
                            step=0.05,
                            label="Threat speed multiplier (× class cruise / transit speed)",
                        )
                        launch_btn = gr.Button("LAUNCH ATTACK", elem_classes=["aegis-launch-btn"])
                        swarm_btn = gr.Button("SWARM ATTACK (20)", elem_classes=["aegis-swarm-btn"])
                        reset_btn = gr.Button("Reset Engagement", variant="secondary")
                        gr.HTML('<h3 style="margin-top:14px;">RECENT ATTACKS</h3>')
                        history_html = gr.HTML(render_threat_history([]))

                    with gr.TabItem("DEFENSE MODE"):
                        gr.HTML('<h3>RECOMMEND OPTIMAL COUNTER-STRIKE</h3>')
                        defense_banner = gr.HTML(
                            value=render_active_threat_banner(None),
                            html_template='<div class="aegis-ds-root">${value}</div>',
                            css_template=DEFENSE_STATUS_SCOPED_CSS,
                            js_on_load=None,
                            apply_default_css=False,
                        )
                        defend_btn = gr.Button("ANALYZE & DEFEND",
                                               elem_classes=["aegis-launch-btn"])
                        commit_intercept_btn = gr.Button(
                            "LAUNCH INTERCEPTOR",
                            elem_classes=["aegis-launch-btn"],
                            elem_id="aegis-commit-intercept",
                        )
                        stand_down_btn = gr.Button(
                            "STAND DOWN (allow impact)",
                            variant="secondary",
                            elem_id="aegis-stand-down",
                        )
                        defense_status = gr.HTML(
                            value=_defense_steps_html(["Standby — awaiting active threat."], None),
                            elem_id="aegis-defense-status",
                            html_template='<div class="aegis-ds-root">${value}</div>',
                            css_template=DEFENSE_STATUS_SCOPED_CSS,
                            js_on_load=None,
                            apply_default_css=False,
                            min_height=140,
                        )

                    with gr.TabItem("Tactical Map"):
                        gr.HTML('<h3>PAKISTAN AIRSPACE OVERVIEW</h3>')
                        gr.Checkbox(label="Show Defense Coverage", value=True)
                        gr.Checkbox(label="Show Active Threats", value=True)
                        gr.Checkbox(label="Show Defense Batteries", value=True)
                        gr.Button("Center on Pakistan")
                        gr.HTML('<h3 style="margin-top:10px;">DEFENSE BATTERIES</h3>')
                        gr.HTML(render_battery_status())

                    with gr.TabItem("Radar Network"):
                        gr.HTML('<h3>GLOBAL DETECTION GRID</h3>')
                        gr.Checkbox(label="Long-range early warning (2000km)", value=True)
                        gr.Checkbox(label="Medium-range tracking (400km)", value=True)
                        gr.Checkbox(label="Short-range fire control (100km)", value=True)
                        gr.HTML(
                            '<div style="margin-top:10px;color:#00d4ff;font-size:11px;letter-spacing:1px;">'
                            'LIVE DETECTION GRID ACTIVE</div>'
                            '<div style="color:#6b7280;font-size:10px;margin-top:4px;">'
                            'Active contacts updated in real-time on the radar scope.</div>'
                        )

                    with gr.TabItem("Arsenal"):
                        gr.HTML('<h3>DEFENSE INVENTORY</h3>')
                        arsenal_html = gr.HTML(render_arsenal(initial_inventory))
                        gr.Button("Reload All (refresh inventory display)")

            # ---- Main viewport (center) ----
            with gr.Column(scale=3):
                with gr.Tabs():
                    with gr.TabItem("Live Map"):
                        map_html = gr.HTML(
                            value=_iframe(
                                build_pakistan_map(inventory=initial_inventory),
                                height=540, elem_id="aegis-map-frame",
                            ),
                        )
                    with gr.TabItem("3D Engagement"):
                        gr.HTML(
                            value=_iframe(MISSILE_HTML, height=540, elem_id="aegis-3d-frame"),
                        )
                    with gr.TabItem("Radar Scope"):
                        gr.HTML(
                            value=_iframe(RADAR_HTML, height=540, elem_id="aegis-radar-frame"),
                        )

            # ---- Right sidebar: Agent stream ----
            with gr.Column(scale=0, min_width=340, elem_classes=["aegis-stream"]):
                with gr.Row():
                    gr.HTML(
                        '<div class="aegis-stream-title" style="flex:1;margin-bottom:0;">'
                        '<span class="dot"></span>LIVE TRANSMISSION'
                        "</div>"
                    )
                    start_now_btn = gr.Button("START NOW", scale=0)
                gr.HTML(
                    '<div style="font-size:10px;color:#6b7280;margin:0 0 8px 0;">'
                    "Feed persists across launches — click START NOW to clear.</div>"
                )
                feed_html = gr.HTML(
                    value="",
                    elem_id="aegis-agent-feed",
                    html_template='<div class="aegis-feed-root">${value}</div>',
                    css_template=FEED_SCOPED_CSS,
                    js_on_load=None,
                    apply_default_css=False,
                    autoscroll=True,
                    max_height=520,
                    min_height=320,
                )

        # ---- Bottom status bar ----
        status_bar_html = gr.HTML(
            value=render_status_bar(
                {"detected": 0, "neutralized": 0, "leaked": 0, "cost": 0, "inventory": initial_inventory}
            ),
            elem_classes=["aegis-status-bar"],
        )

        # ---- Wiring ----
        # FAB toggles console column visibility.
        def _toggle_console(open_):
            now_open = not bool(open_)
            return now_open, gr.update(visible=now_open)
        fab.click(_toggle_console, inputs=[console_open], outputs=[console_open, console_col])

        # Cascading dropdown: when the country changes, refresh the origin-location list.
        def _cascade_origins(country: str):
            opts = get_locations_for_country(country)
            return gr.update(choices=opts, value=(opts[0] if opts else None))
        country_dd.change(_cascade_origins, inputs=[country_dd], outputs=[origin_loc_dd])

        COMMON_OUTPUTS_AFTER_HISTORY = [
            feed_html, map_html, bus, nav, status_bar_html,
            arsenal_html, history_html, history_state,
            active_threat_state, defense_banner, feed_accum_state,
            session_stats_state, pending_intercept_state,
        ]
        COMMIT_OUTPUTS = [
            feed_html, map_html, bus, nav, status_bar_html,
            arsenal_html, session_stats_state, pending_intercept_state, feed_accum_state,
        ]

        # ATTACK MODE — slow-mo trajectory + pipeline stream.
        launch_btn.click(
            handle_attack,
            inputs=[
                threat_dd, country_dd, origin_loc_dd, target_dd, speed_slider,
                history_state, feed_accum_state, session_stats_state,
            ],
            outputs=COMMON_OUTPUTS_AFTER_HISTORY,
            concurrency_limit=1,
        )

        def _swarm_go(threat, tgt, spd, hist, country, oloc, f_acc, sess):
            yield from handle_launch(threat, tgt, spd, True, hist, country, oloc, f_acc, sess)

        swarm_btn.click(
            _swarm_go,
            inputs=[
                threat_dd, target_dd, speed_slider, history_state,
                country_dd, origin_loc_dd, feed_accum_state, session_stats_state,
            ],
            outputs=COMMON_OUTPUTS_AFTER_HISTORY,
            concurrency_limit=1,
        )

        reset_btn.click(
            handle_reset,
            inputs=[history_state, session_stats_state],
            outputs=COMMON_OUTPUTS_AFTER_HISTORY,
        )

        start_now_btn.click(
            handle_start_feed,
            inputs=[],
            outputs=[feed_html, feed_accum_state],
        )

        # DEFENSE MODE — animated calculation steps then recommendation card.
        defend_btn.click(
            handle_defense,
            inputs=[active_threat_state, pending_intercept_state],
            outputs=[defense_status, bus],
            concurrency_limit=1,
        )

        commit_intercept_btn.click(
            handle_commit_intercept,
            inputs=[pending_intercept_state, session_stats_state, feed_accum_state],
            outputs=COMMIT_OUTPUTS,
            concurrency_limit=1,
        )

        stand_down_btn.click(
            handle_stand_down,
            inputs=[pending_intercept_state, session_stats_state, feed_accum_state],
            outputs=COMMIT_OUTPUTS,
        )

        # Boot dispatcher JS once on load.
        demo.load(fn=None, inputs=None, outputs=None, js=DISPATCHER_JS)

    return demo


def main():
    app = build_app()
    share = os.getenv("AEGIS_SHARE", "1") not in {"0", "false", "False"}
    app.launch(
        share=share,
        allowed_paths=[str(TEMPLATES_DIR)],
        show_error=True,
        css=CSS,
        theme=gr.themes.Base(),
    )


if __name__ == "__main__":
    main()
