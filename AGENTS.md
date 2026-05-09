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

## BLOCKERS
(List any cross-zone dependencies here)
