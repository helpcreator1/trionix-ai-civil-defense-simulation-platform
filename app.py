"""AI AEGIS — Gradio command-center UI wired to the LangGraph defense pipeline."""

from __future__ import annotations

import asyncio
import html
import json
import os
from datetime import datetime
from pathlib import Path

import gradio as gr

from src.config import CITY_COORDINATES
from src.core.defense_systems import get_inventory
from src.core.pipeline import stream_defense_pipeline
from src.core.threat_generator import generate_swarm, generate_threat
from src.core.weather import get_weather

# ---------------------------------------------------------------------------
# Static visualisation templates
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent
TEMPLATES_DIR = ROOT / "src" / "ui" / "templates"

CITY_NAMES = list(CITY_COORDINATES.keys())


def _read_template(name: str) -> str:
    path = TEMPLATES_DIR / name
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return f"<html><body style='background:#0a0a0a;color:#00ff41;font-family:monospace;padding:20px'>[{name} not found]</body></html>"


def _iframe(srcdoc: str, height: int = 280) -> str:
    escaped = html.escape(srcdoc, quote=True)
    return (
        f'<iframe srcdoc="{escaped}" '
        f'style="width:100%;height:{height}px;border:1px solid #00ff41;'
        f'background:#0a0a0a;border-radius:6px" '
        f'sandbox="allow-scripts allow-same-origin"></iframe>'
    )


RADAR_HTML = _read_template("radar.html")
MISSILE_HTML = _read_template("missile_3d.html")
DASHBOARD_HTML = _read_template("dashboard.html")

# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _threats_to_rows(threats: list[dict]) -> list[list]:
    rows = []
    for t in threats:
        rows.append(
            [
                t.get("id", "")[:8],
                t.get("threat_class", ""),
                round(float(t.get("distance_km", 0)), 1),
                round(float(t.get("altitude_m", 0)), 0),
                round(float(t.get("speed_kmh", 0)), 0),
                t.get("trajectory", ""),
            ]
        )
    return rows


def _format_node_update(node: str, partial: dict) -> str:
    """Render a streamed pipeline update into a chat-style line."""
    if not partial:
        return f"[{_ts()}] {node}: (no update)"

    if node == "weather_intel":
        weather = partial.get("weather", {})
        cond = weather.get("condition", "?")
        wind = weather.get("wind_kmh", 0)
        vis = weather.get("visibility_km", 0)
        return (
            f"[{_ts()}] WEATHER INTEL  | condition={cond}  "
            f"wind={wind:.0f}km/h  visibility={vis:.1f}km"
        )

    if node == "radar_analyst":
        analyses = partial.get("radar_analyses", []) or []
        a = analyses[0] if analyses else {}
        return (
            f"[{_ts()}] RADAR ANALYST  | id={str(a.get('threat_id',''))[:8]}  "
            f"class={a.get('classification','?')}  "
            f"priority={a.get('priority','?')}  "
            f"conf={a.get('confidence','?')}"
        )

    if node == "tactical_commander":
        plan = partial.get("engagement_plan", {}) or {}
        assignments = plan.get("assignments", []) or []
        summary = plan.get("summary", "")
        lines = [f"[{_ts()}] TACTICAL CMDR  | {len(assignments)} assignments  ({summary})"]
        for a in assignments[:6]:
            lines.append(
                f"           -> {str(a.get('threat_id',''))[:8]} "
                f"=> {a.get('weapon','?')}"
            )
        if len(assignments) > 6:
            lines.append(f"           -> (+{len(assignments)-6} more)")
        return "\n".join(lines)

    if node == "intercept_executor":
        results = partial.get("intercept_results", []) or []
        r = results[0] if results else {}
        flag = "HIT" if r.get("success") else "MISS"
        return (
            f"[{_ts()}] INTERCEPT EXEC | id={str(r.get('threat_id',''))[:8]}  "
            f"weapon={r.get('weapon','?')}  {flag}  "
            f"kp={r.get('kill_probability',0):.2f}  cost=${r.get('cost',0):,}"
        )

    if node == "battle_assessor":
        rep = partial.get("final_report", {}) or {}
        return (
            f"[{_ts()}] BATTLE ASSESS  | neutralized={rep.get('neutralized','?')}  "
            f"leakers={rep.get('leakers','?')}  "
            f"total_cost=${rep.get('total_cost',0):,}\n"
            f"           summary: {rep.get('summary','')}"
        )

    if node == "battle_assessor_passthrough":
        return f"[{_ts()}] (no assignments — skipping intercepts)"

    return f"[{_ts()}] {node}: {json.dumps(partial, default=str)[:200]}"


def _initial_chat(city: str, threats: list[dict]) -> str:
    coords = CITY_COORDINATES.get(city, ("?", "?"))
    lines = [
        "================= AI AEGIS DEFENSE PIPELINE =================",
        f"[{_ts()}] City: {city}  ({coords[0]}, {coords[1]})",
        f"[{_ts()}] Threats inbound: {len(threats)}",
    ]
    for t in threats[:10]:
        lines.append(
            f"           - {str(t.get('id',''))[:8]} {t.get('threat_class','?')} "
            f"@ {t.get('distance_km',0):.1f}km, "
            f"alt {t.get('altitude_m',0):.0f}m, "
            f"spd {t.get('speed_kmh',0):.0f}km/h"
        )
    if len(threats) > 10:
        lines.append(f"           - (+{len(threats)-10} more)")
    lines.append("-------------------------------------------------------------")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Async-to-sync streaming bridge for Gradio generators
# ---------------------------------------------------------------------------


def _run_pipeline_sync(threats: list[dict]):
    """Drive the async stream from a sync generator (Gradio handler).

    Yields ``(node_name, partial_update)`` tuples in arrival order.
    """
    loop = asyncio.new_event_loop()
    try:
        agen = stream_defense_pipeline(threats).__aiter__()
        while True:
            try:
                node, partial = loop.run_until_complete(agen.__anext__())
            except StopAsyncIteration:
                break
            yield node, partial
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# Gradio handlers
# ---------------------------------------------------------------------------


def _run(city: str, threats: list[dict]):
    """Common generator for both single-threat and swarm runs.

    Yields tuples matching the outputs: (chat_text, threat_rows, status).
    """
    chat = _initial_chat(city, threats)
    rows = _threats_to_rows(threats)
    status = f"Engaging {len(threats)} threat(s) over {city}…"
    yield chat, rows, status

    for node, partial in _run_pipeline_sync(threats):
        line = _format_node_update(node, partial)
        chat = chat + "\n" + line
        yield chat, rows, status

    inv = get_inventory()
    inv_line = "  ".join(f"{k}={v}" for k, v in inv.items())
    chat += f"\n[{_ts()}] INVENTORY: {inv_line}"
    chat += "\n=============== ENGAGEMENT COMPLETE ==============="
    yield chat, rows, f"Engagement complete over {city}."


def handle_single(city: str):
    threats = [generate_threat()]
    yield from _run(city, threats)


def handle_swarm(city: str):
    threats = generate_swarm(20)
    yield from _run(city, threats)


def handle_reset():
    return (
        "",
        [],
        "Idle.",
    )


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------


CSS = """
.aegis-title { color: #00ff41; font-family: 'Courier New', monospace; letter-spacing: 2px; }
.aegis-chat textarea {
    background-color: #0a0a0a !important;
    color: #00ff41 !important;
    font-family: 'Courier New', monospace !important;
    font-size: 12px !important;
}
.aegis-status { color: #ffcc00; font-family: 'Courier New', monospace; }
"""


def build_app() -> gr.Blocks:
    with gr.Blocks(title="AI AEGIS Command Center", css=CSS, theme=gr.themes.Base()) as demo:
        gr.Markdown("# AI AEGIS — Multi-Agent Civil Defense", elem_classes=["aegis-title"])

        with gr.Row():
            city = gr.Dropdown(
                CITY_NAMES,
                value="Islamabad",
                label="Defended City",
                scale=2,
            )
            single_btn = gr.Button("Generate Single Threat", variant="primary", scale=1)
            swarm_btn = gr.Button("Swarm Attack (20)", variant="stop", scale=1)
            reset_btn = gr.Button("Reset", scale=1)

        status = gr.Markdown("Idle.", elem_classes=["aegis-status"])

        with gr.Row():
            with gr.Column(scale=1):
                gr.Markdown("### Live Agent Feed")
                chat = gr.Textbox(
                    value="",
                    lines=22,
                    max_lines=40,
                    interactive=False,
                    show_label=False,
                    elem_classes=["aegis-chat"],
                )
                gr.Markdown("### Active Threats")
                threat_table = gr.Dataframe(
                    headers=["ID", "Class", "Dist (km)", "Alt (m)", "Spd (km/h)", "Traj"],
                    datatype=["str", "str", "number", "number", "number", "str"],
                    interactive=False,
                    wrap=True,
                )

            with gr.Column(scale=1):
                gr.Markdown("### Radar")
                gr.HTML(_iframe(RADAR_HTML, height=320))
                gr.Markdown("### 3D Engagement")
                gr.HTML(_iframe(MISSILE_HTML, height=320))
                gr.Markdown("### Dashboard")
                gr.HTML(_iframe(DASHBOARD_HTML, height=320))

        single_btn.click(
            handle_single,
            inputs=[city],
            outputs=[chat, threat_table, status],
        )
        swarm_btn.click(
            handle_swarm,
            inputs=[city],
            outputs=[chat, threat_table, status],
        )
        reset_btn.click(
            handle_reset,
            inputs=[],
            outputs=[chat, threat_table, status],
        )

    return demo


def main():
    app = build_app()
    share = os.getenv("AEGIS_SHARE", "1") not in {"0", "false", "False"}
    app.queue().launch(
        share=share,
        allowed_paths=[str(TEMPLATES_DIR)],
    )


if __name__ == "__main__":
    main()
