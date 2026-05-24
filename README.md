# Trionix — AI Civil Defense Simulation Platform

Trionix is a hackathon-built AI civil defense simulation platform that models incoming aerial threats, recommends defensive responses, and visualizes engagements through a command-center style interface.

The project combines multi-agent AI reasoning, simulated radar analysis, tactical engagement planning, interceptor execution, after-action battle assessment, live maps, radar visuals, and 3D engagement animations.

## Features

- **AI Command Center UI** built with Gradio
- **Threat simulation** for drones, UAVs, cruise missiles, ballistic missiles, hypersonic threats, fighter jets, mortar salvos, and swarms
- **Multi-agent defense pipeline**
  - Radar Analyst
  - Tactical Commander
  - Intercept Executor
  - Battle Assessor
- **LangGraph workflow** with parallel threat analysis and interception flow
- **Live tactical map** using Folium and Leaflet
- **Pakistan-focused simulation map** with target locations and defense batteries
- **3D missile/interceptor engagement view**
- **Radar scope visualization**
- **Weather-aware defense logic**
- **Inventory tracking for defense systems**
- **Fallback mode** so the demo can still run even if the AI API is unavailable

## Tech Stack

- Python
- Gradio
- LangGraph
- OpenAI API-compatible client
- Folium / Leaflet
- Three.js
- HTML / CSS / JavaScript
- python-dotenv

## Project Structure

```text
.
├── app.py
├── requirements.txt
├── .env.example
├── AGENTS.md
├── src/
│   ├── agents/
│   │   ├── radar_analyst.py
│   │   ├── tactical_commander.py
│   │   ├── intercept_executor.py
│   │   ├── battle_assessor.py
│   │   └── _runtime.py
│   ├── core/
│   │   ├── pipeline.py
│   │   ├── threat_generator.py
│   │   ├── defense_systems.py
│   │   ├── weather.py
│   │   ├── locations.py
│   │   ├── attack_origins.py
│   │   └── agent_adapters.py
│   └── ui/
│       ├── components.py
│       ├── map_builder.py
│       └── templates/
│           ├── dashboard.html
│           ├── missile_3d.html
│           └── radar.html
└── tests/
    └── test_aegis_bulletproof.py
