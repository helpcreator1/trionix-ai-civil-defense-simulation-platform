"""LangGraph defense pipeline with parallel fan-out.

Topology:

    START ----------> weather_intel ---\\
       |                                 \\
       +-(Send per threat)--> radar_analyst --> tactical_commander
                                                       |
                                          (Send per assignment)
                                                       v
                                              intercept_executor --> battle_assessor --> END

Agent contract (Codex zone — write-as-if-exists):

    src.agents.radar_analyst.analyze_threat(threat: dict) -> dict
        returns {threat_id, classification, priority, confidence, reasoning}

    src.agents.tactical_commander.plan_engagement(
        analyses: list, weather: dict, inventory: dict
    ) -> dict
        returns {assignments: [{threat_id, weapon, rationale}], summary}

    src.agents.intercept_executor.execute_intercept(
        assignment: dict, weather: dict, threat: dict
    ) -> dict
        returns {threat_id, weapon, success, kill_probability, shots_fired, cost}

    src.agents.battle_assessor.assess_battle(
        threats: list, intercept_results: list, inventory: dict
    ) -> dict
        returns {neutralized, leakers, total_cost, summary}

Each agent function may be sync or async; this module dispatches both.
"""

from __future__ import annotations

import inspect
import operator
from typing import Annotated, Any, AsyncIterator, TypedDict

try:
    from langgraph.types import Send
except ImportError:  # older langgraph
    from langgraph.constants import Send  # type: ignore[no-redef]
from langgraph.graph import END, START, StateGraph

from src.core.defense_systems import get_inventory, update_inventory
from src.core.weather import get_weather, weather_modifier


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------


class DefenseState(TypedDict, total=False):
    threats: list[dict]
    radar_analyses: Annotated[list[dict], operator.add]
    weather: dict
    inventory: dict
    engagement_plan: dict
    intercept_results: Annotated[list[dict], operator.add]
    final_report: dict
    defer_intercept: bool


# ---------------------------------------------------------------------------
# Agent dispatch helpers
# ---------------------------------------------------------------------------


async def _maybe_await(fn, *args, **kwargs):
    """Call a function that may be sync or async, awaiting if needed."""
    result = fn(*args, **kwargs)
    if inspect.isawaitable(result):
        return await result
    return result


def _stub_radar_analysis(threat: dict) -> dict:
    """Fallback used while Codex hasn't shipped src.agents.radar_analyst yet."""
    return {
        "threat_id": threat.get("id"),
        "classification": threat.get("threat_class", "unknown"),
        "priority": "high" if threat.get("speed_kmh", 0) > 3000 else "medium",
        "confidence": 0.5,
        "reasoning": "stub analysis (agent module unavailable)",
    }


def _stub_engagement_plan(analyses: list, weather: dict, inventory: dict) -> dict:
    """Fallback used while Codex hasn't shipped src.agents.tactical_commander yet."""
    assignments = []
    for a in analyses:
        weapon = "iron_dome" if inventory.get("iron_dome", 0) > 0 else "phalanx"
        assignments.append(
            {
                "threat_id": a.get("threat_id"),
                "weapon": weapon,
                "rationale": "stub plan (agent module unavailable)",
            }
        )
    return {"assignments": assignments, "summary": f"stub plan for {len(assignments)} threats"}


def _stub_intercept_result(assignment: dict, weather: dict, threat: dict) -> dict:
    """Fallback used while Codex hasn't shipped src.agents.intercept_executor yet."""
    weapon = assignment.get("weapon", "phalanx")
    base = 0.8
    kp = base * weather_modifier(weapon, weather)
    return {
        "threat_id": assignment.get("threat_id"),
        "weapon": weapon,
        "success": kp > 0.5,
        "kill_probability": kp,
        "shots_fired": 1,
        "cost": 0,
    }


def _stub_battle_report(threats: list, intercept_results: list, inventory: dict) -> dict:
    """Fallback used while Codex hasn't shipped src.agents.battle_assessor yet."""
    neutralized = sum(1 for r in intercept_results if r.get("success"))
    leakers = len(threats) - neutralized
    total_cost = sum(r.get("cost", 0) for r in intercept_results)
    return {
        "neutralized": neutralized,
        "leakers": leakers,
        "total_cost": total_cost,
        "summary": f"stub assessment: {neutralized}/{len(threats)} neutralized",
    }


async def _call_agent(module_path: str, attr: str, fallback, *args, **kwargs):
    """Import and invoke an agent function, falling back gracefully if missing."""
    try:
        module = __import__(module_path, fromlist=[attr])
        fn = getattr(module, attr, None)
        if fn is None:
            return fallback(*args, **kwargs)
        return await _maybe_await(fn, *args, **kwargs)
    except Exception:
        # Agent module not implemented yet, or runtime failure — degrade gracefully.
        return fallback(*args, **kwargs)


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


async def radar_analyst_node(state: dict) -> dict:
    """Analyze a single threat. Receives one threat via Send() fan-out."""
    threat = state["threat"]
    analysis = await _call_agent(
        "src.agents.radar_analyst",
        "analyze_threat",
        _stub_radar_analysis,
        threat,
    )
    if "threat_id" not in analysis:
        analysis["threat_id"] = threat.get("id")
    return {"radar_analyses": [analysis]}


async def weather_intel_node(state: DefenseState) -> dict:
    """Gather weather conditions and seed inventory snapshot."""
    return {
        "weather": get_weather(),
        "inventory": get_inventory(),
    }


async def tactical_commander_node(state: DefenseState) -> dict:
    """Aggregate radar analyses + weather to produce an engagement plan."""
    analyses = state.get("radar_analyses", [])
    weather = state.get("weather", {})
    inventory = state.get("inventory", get_inventory())
    plan = await _call_agent(
        "src.agents.tactical_commander",
        "plan_engagement",
        _stub_engagement_plan,
        analyses,
        weather,
        inventory,
    )
    if "assignments" not in plan:
        plan["assignments"] = []
    return {"engagement_plan": plan}


async def intercept_executor_node(state: dict) -> dict:
    """Execute one interception. Receives one assignment via Send() fan-out."""
    assignment = state["assignment"]
    weather = state.get("weather", {})
    threat = state.get("threat", {})
    result = await _call_agent(
        "src.agents.intercept_executor",
        "execute_intercept",
        _stub_intercept_result,
        assignment,
        weather,
        threat,
    )
    if "threat_id" not in result:
        result["threat_id"] = assignment.get("threat_id")
    weapon = result.get("weapon") or assignment.get("weapon")
    shots = result.get("shots_fired", 1)
    if weapon:
        update_inventory(weapon, shots)
    return {"intercept_results": [result]}


async def battle_assessor_node(state: DefenseState) -> dict:
    """Aggregate intercept results into a final battle report."""
    threats = state.get("threats", [])
    intercept_results = state.get("intercept_results", [])
    inventory = get_inventory()
    report = await _call_agent(
        "src.agents.battle_assessor",
        "assess_battle",
        _stub_battle_report,
        threats,
        intercept_results,
        inventory,
    )
    return {"final_report": report, "inventory": inventory}


# ---------------------------------------------------------------------------
# Fan-out routers (Send())
# ---------------------------------------------------------------------------


def fan_out_to_radar(state: DefenseState):
    """Route from START: one Send to radar_analyst per threat."""
    return [Send("radar_analyst", {"threat": t}) for t in state.get("threats", [])]


def fan_out_to_intercept(state: DefenseState):
    """Route from tactical_commander: intercept fan-out, or hold if UI defers commits."""
    if state.get("defer_intercept"):
        return [Send("tactical_hold", {})]
    plan = state.get("engagement_plan", {}) or {}
    assignments = plan.get("assignments", []) or []
    weather = state.get("weather", {})
    threats_by_id = {t.get("id"): t for t in state.get("threats", [])}
    sends = []
    for a in assignments:
        sends.append(
            Send(
                "intercept_executor",
                {
                    "assignment": a,
                    "weather": weather,
                    "threat": threats_by_id.get(a.get("threat_id"), {}),
                },
            )
        )
    if not sends:
        # Nothing to intercept — short-circuit straight to assessor with a no-op send.
        sends.append(Send("battle_assessor_passthrough", {}))
    return sends


async def tactical_hold_node(state: dict) -> dict:
    """No intercept / assessor — attack phase stops after tactical plan for manual commit."""
    return {}


async def battle_assessor_passthrough(state: dict) -> dict:
    """No-op landing node when there are no assignments to fan out to."""
    return {}


# ---------------------------------------------------------------------------
# Graph construction (cached)
# ---------------------------------------------------------------------------


_compiled_graph = None
_GRAPH_BUILD_ID = 2  # bump when LangGraph topology changes
_compiled_graph_build_id: int | None = None


def _build_graph():
    graph = StateGraph(DefenseState)

    graph.add_node("radar_analyst", radar_analyst_node)
    graph.add_node("weather_intel", weather_intel_node)
    graph.add_node("tactical_commander", tactical_commander_node)
    graph.add_node("intercept_executor", intercept_executor_node)
    graph.add_node("battle_assessor", battle_assessor_node)
    graph.add_node("battle_assessor_passthrough", battle_assessor_passthrough)
    graph.add_node("tactical_hold", tactical_hold_node)

    # START fans out to radar_analyst (one Send per threat) AND to weather_intel.
    graph.add_conditional_edges(START, fan_out_to_radar, ["radar_analyst"])
    graph.add_edge(START, "weather_intel")

    # tactical_commander joins on radar_analyst (all sends) + weather_intel.
    # The list-source form makes this an explicit barrier — tactical_commander
    # only fires after BOTH upstream branches have fully completed, which avoids
    # an eager-fire race where the Send fan-out into radar_analyst hadn't yet
    # finished aggregating into state["radar_analyses"].
    graph.add_edge(["radar_analyst", "weather_intel"], "tactical_commander")

    # tactical_commander fans out per assignment to intercept_executor.
    graph.add_conditional_edges(
        "tactical_commander",
        fan_out_to_intercept,
        ["intercept_executor", "battle_assessor_passthrough", "tactical_hold"],
    )

    # All intercept results flow into battle_assessor.
    graph.add_edge("intercept_executor", "battle_assessor")
    graph.add_edge("battle_assessor_passthrough", "battle_assessor")
    graph.add_edge("tactical_hold", END)
    graph.add_edge("battle_assessor", END)

    return graph.compile()


def get_graph():
    """Return the compiled LangGraph (built once per topology version)."""
    global _compiled_graph, _compiled_graph_build_id
    if _compiled_graph is None or _compiled_graph_build_id != _GRAPH_BUILD_ID:
        _compiled_graph = _build_graph()
        _compiled_graph_build_id = _GRAPH_BUILD_ID
    return _compiled_graph


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def run_defense_pipeline(threats: list[dict]) -> dict:
    """Run the full defense pipeline against a list of threats.

    Returns the final state dict including radar_analyses, engagement_plan,
    intercept_results, weather, inventory, and final_report.
    """
    graph = get_graph()
    initial: DefenseState = {"threats": list(threats), "defer_intercept": False}
    final_state = await graph.ainvoke(initial)
    return dict(final_state)


async def stream_defense_pipeline(
    threats: list[dict],
    *,
    defer_intercept: bool = False,
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """Stream pipeline updates for live UIs.

    When ``defer_intercept`` is True, the graph stops after ``tactical_commander``
    so the operator can review the plan before commits (see ``stream_intercept_and_assess``).

    Yields ``(node_name, partial_update)`` tuples as each node completes.
    """
    graph = get_graph()
    initial: DefenseState = {"threats": list(threats), "defer_intercept": defer_intercept}
    async for chunk in graph.astream(initial, stream_mode="updates"):
        # chunk is {node_name: partial_update_dict}
        for node_name, partial in chunk.items():
            yield node_name, partial or {}


async def stream_intercept_and_assess(
    threats: list[dict],
    engagement_plan: dict,
    weather: dict,
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """Execute stored engagement assignments + battle assessment (manual-commit phase)."""
    threats_by_id = {t.get("id"): t for t in threats}
    assignments = (engagement_plan or {}).get("assignments") or []
    all_results: list[dict] = []

    if not assignments:
        partial_ba = await battle_assessor_node({
            "threats": list(threats),
            "intercept_results": [],
        })
        yield ("battle_assessor", partial_ba)
        return

    for a in assignments:
        partial_ie = await intercept_executor_node({
            "assignment": a,
            "weather": weather,
            "threat": threats_by_id.get(a.get("threat_id"), {}),
        })
        chunk = partial_ie.get("intercept_results", [])
        all_results.extend(chunk)
        yield ("intercept_executor", {"intercept_results": chunk})

    partial_ba = await battle_assessor_node({
        "threats": list(threats),
        "intercept_results": all_results,
    })
    yield ("battle_assessor", partial_ba)
