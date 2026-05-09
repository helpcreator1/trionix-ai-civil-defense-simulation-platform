# AI AEGIS — Multi-Agent Coordination File

## PROJECT OVERVIEW
Building a multi-agent civil defense simulation for a hackathon.
Stack: Python + LangGraph + Gradio + Folium + Three.js + OpenAI GPT-4o
Deadline: May 10, 2026 at 3:00 PM

## CRITICAL RULES FOR ALL AIs
1. READ THIS FILE BEFORE DOING ANYTHING
2. Only work on files listed under "YOUR ZONE" below
3. Run `git status` before starting; commit when done
4. Update "PROGRESS LOG" at the bottom when you finish a task
5. If a file you need is owned by another AI, request it in "BLOCKERS"
6. Never edit files in another AI's zone

## OWNERSHIP MAP

### CURSOR's ZONE (UI + Frontend)
- src/ui/templates/radar.html
- src/ui/templates/missile_3d.html
- src/ui/templates/dashboard.html
- src/ui/components.py
- src/ui/map_builder.py

### CLAUDE CODE's ZONE (Core Logic + Pipeline)
- src/core/pipeline.py
- src/core/threat_generator.py
- src/core/defense_systems.py
- src/core/weather.py
- app.py
- requirements.txt
- .env.example

### CODEX's ZONE (AI Agents)
- src/agents/radar_analyst.py
- src/agents/tactical_commander.py
- src/agents/intercept_executor.py
- src/agents/battle_assessor.py
- src/agents/__init__.py

### SHARED (only edit during commit handoff)
- AGENTS.md (this file — anyone can update progress log)
- README.md
- src/config.py

## CURRENT TASK ASSIGNMENTS

### CURSOR — Building radar sweep animation
Status: Complete
File: src/ui/templates/radar.html
Spec: Rotating green CSS sweep, blip dots for threats, dark theme

### CLAUDE CODE — Building threat generator + pipeline
Status: Complete
File: src/core/threat_generator.py and src/core/pipeline.py
Spec: 10 threat types, LangGraph parallel pipeline

### CODEX — Building 4 AI agents
Status: Not started
Files: src/agents/*.py
Spec: Each agent uses GPT-4o, returns valid JSON

## PROGRESS LOG
(Each AI appends here when finishing a task)
- 2026-05-09: CLAUDE CODE - Built complete folder structure, initialized core simulation engine files (`config.py`, `threat_generator.py`, `defense_systems.py`, `weather.py`, `app.py`, `requirements.txt`, `.env.example`). Verified no import errors.
- 2026-05-09: [ANTIGRAVITY] UI complete
- 2026-05-09: [CODEX] Agents complete
- 2026-05-09: [CLAUDE CODE] Core complete — built `src/core/pipeline.py` (LangGraph StateGraph with `Send()` fan-out for radar + intercept, weather/tactical/assessor nodes, defensive sync-or-async agent dispatch with stub fallbacks so the graph runs even before `src/agents/*` is shipped, public `run_defense_pipeline()` and `stream_defense_pipeline()` APIs); rewrote `app.py` as a Gradio Blocks command center (city dropdown, single + swarm buttons, streaming agent feed, threats dataframe, three iframes for radar/missile_3d/dashboard, `share=True`); expanded `requirements.txt` (gradio, langgraph, langchain-core, langchain-openai, openai, folium, python-dotenv).
- 2026-05-09: [CLAUDE CODE] Pro UI overhaul (cross-zone with user override) — added `src/core/locations.py` (50 Pakistani targets + 6 defense batteries + `compute_origin` helper) and `src/core/agent_adapters.py` (monkeypatches Codex's `tactical_commander`/`intercept_executor`/`battle_assessor` to align signatures and output schemas with the pipeline; pipeline.py and src/agents/ stay untouched). User explicitly authorized cross-zone rebuild of `src/ui/templates/radar.html` (full SVG radar with 6 range rings, compass, multi-blip types, sweep-paint + trail effects, postMessage API), `src/ui/templates/missile_3d.html` (cinematic Three.js scene with starfield, lat/lng grid, glowing Pakistan outline, 6 defense battery shields with pulsing lights, threat missile + interceptor with bezier trajectories and exhaust particles, multi-component explosions with shockwave + flash + smoke + camera shake, DOM overlays for timecode/cam mode/event log, postMessage API), and `src/ui/map_builder.py` (dark CartoDB Folium map with Pakistan border, 6 battery markers + coverage rings, AntPath animated trajectories, intercept/impact markers, legend). Full `app.py` rebuild: design-system CSS (Orbitron + JetBrains Mono, color tokens, glassmorphism, glows, alert pulse), top nav with live clock + status pills, floating Command Console FAB with C-key shortcut, 4-tab Command Console (Threat Launch / Tactical Map / Radar Network / Arsenal), 3-tab Main Viewport (Live Map / 3D Engagement / Radar Scope), right Agent Stream sidebar with colored cards per agent, bottom 6-cell status bar (Detected / Neutralized / Leaked / Success% / Cost / Readiness%), hidden JSON bus + client-side polling dispatcher that posts events into the iframes. End-to-end smoke (Faisal Mosque cruise-missile launch) emits 7 yields with 28KB animated map and JSON command bus; HTTP probe of `:7861` returns 200 with full UI. Note: removed `.queue(default_concurrency_limit=4)` because that param hangs Gradio 6.14 launch.
- 2026-05-09: [CLAUDE CODE] Realistic threat cruise/transit `speed_kmh` bands in `threat_generator.py`; Leaflet trajectory duration from haversine distance ÷ speed with ~96× time compression + HUD real ETA note; speed slider relabeled as multiplier on class nominal speed.
- 2026-05-09: [CURSOR/CLAUDE] Client-side Leaflet trajectory player in `map_builder.build_client_trajectory_map_html` (RAF path, zoom-scaled arrow, slow red impact if window missed); `app.py` ATTACK MODE yields one iframe + optional Folium summary; pipeline + defense emit `aegis_trajectory_outcome` on bus; LIVE TRANSMISSION log accumulates via `feed_accum_state` with START NOW to clear; SWARM uses one origin cluster from Origin Country/Location (fallback synthetic axis); DEFENSE card buttons + kill-probability auto-bus signal intercept.

- 2026-05-09: [CLAUDE CODE] Persistent session status bar: cumulative detected / neutralized / leaked / cost in `gr.State` (survives Reset + START NOW; clears on page reload); success rate = neutralized ÷ (neutralized + leaked); readiness still live from ammo inventory.
- 2026-05-09: [CLAUDE CODE] Manual intercept commit: `pending_intercept_state` stores threats + plan + weather after ATTACK/SWARM (pipeline `defer_intercept`); Gradio wires **LAUNCH INTERCEPTOR** / **STAND DOWN** to `handle_commit_intercept` / `handle_stand_down` (bus + session tallies only then); **ANALYZE & DEFEND** takes pending for stored plan; `handle_reset` clears banner + pending; integration tests expect NEUTRALIZED 0 after launch, ≥1 after commit.
- 2026-05-09: [CLAUDE CODE] Gradio 6 **Live Transmission** fix: scoped `css_template` + wrapper on `gr.HTML` feed (global CSS does not pierce isolated HTML); `autoscroll` + `max_height` on feed; same scoping for defense banner/status; short sleeps between streamed pipeline yields so cards flush incrementally.

## BLOCKERS
(List any cross-zone dependencies here)
