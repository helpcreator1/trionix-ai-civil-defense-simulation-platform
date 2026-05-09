"""Schema/signature adapters between Codex's agent modules and the LangGraph pipeline.

Codex's `src.agents.*` shipped with slightly different shapes than the contract
documented at the top of `src.core.pipeline`. Rather than modify either side
(both are owned by other AIs), this module monkeypatches the agent functions
at app startup with thin wrappers that translate inputs/outputs into the
shapes the pipeline expects.

Call ``install()`` exactly once at app startup. It is idempotent.
"""

from __future__ import annotations

import inspect
from typing import Any

from src.core.defense_systems import DEFENSE_SYSTEMS
from src.core.weather import weather_modifier


# ---------------------------------------------------------------------------
# Output shape adapters
# ---------------------------------------------------------------------------


def _severity_to_priority(severity: Any) -> str:
    try:
        s = float(severity)
    except (TypeError, ValueError):
        return "medium"
    if s >= 8:
        return "critical"
    if s >= 6:
        return "high"
    if s >= 3:
        return "medium"
    return "low"


def _adapt_radar(out: dict, threat_id: str | None) -> dict:
    """Codex returns {threat_class, severity, time_to_impact_seconds, confidence,
    recommended_response_layer, reasoning, ...}. Add backward-compat keys for the
    pipeline's `radar_analyses` reducer and the UI renderer.
    """
    if not isinstance(out, dict):
        out = {"raw": out}
    adapted = dict(out)
    adapted.setdefault("threat_id", threat_id)
    adapted.setdefault("classification", out.get("threat_class", "unknown"))
    adapted.setdefault("priority", _severity_to_priority(out.get("severity")))
    return adapted


def _adapt_plan(out: dict, analyses: list) -> dict:
    """Codex returns:
        {engagement_plan: [{threat_id, weapon_assigned, predicted_kill_probability,
                            estimated_cost_usd, intercept_range_km, reasoning}],
         total_estimated_cost, weapons_remaining_after, tactical_notes}.
    Pipeline expects:
        {assignments: [{threat_id, weapon, rationale, ...}], summary}.
    """
    if not isinstance(out, dict):
        return {"assignments": [], "summary": "agent returned non-dict"}

    raw_plan = out.get("engagement_plan") or out.get("assignments") or []
    if isinstance(raw_plan, dict):
        # Some agent runs nest a single assignment as a dict — wrap it.
        raw_plan = [raw_plan]

    # Build a quick threat_id index for filling in missing ids in the order analyses arrived.
    fallback_ids = [a.get("threat_id") for a in analyses if isinstance(a, dict)]

    assignments = []
    for i, item in enumerate(raw_plan):
        if not isinstance(item, dict):
            continue
        weapon = (
            item.get("weapon")
            or item.get("weapon_assigned")
            or item.get("weapon_system")
            or "iron_dome"
        )
        threat_id = item.get("threat_id")
        if threat_id is None and i < len(fallback_ids):
            threat_id = fallback_ids[i]
        assignments.append(
            {
                "threat_id": threat_id,
                "weapon": weapon,
                "rationale": item.get("rationale") or item.get("reasoning") or "",
                "predicted_kill_probability": item.get("predicted_kill_probability"),
                "estimated_cost_usd": item.get("estimated_cost_usd"),
                "intercept_range_km": item.get("intercept_range_km"),
            }
        )

    summary = (
        out.get("summary")
        or out.get("tactical_notes")
        or f"{len(assignments)} engagements planned"
    )
    return {
        "assignments": assignments,
        "summary": summary,
        "total_estimated_cost": out.get("total_estimated_cost"),
        "weapons_remaining_after": out.get("weapons_remaining_after"),
        "tactical_notes": out.get("tactical_notes"),
    }


def _outcome_to_success(outcome: Any) -> bool:
    if isinstance(outcome, bool):
        return outcome
    if not isinstance(outcome, str):
        return False
    return outcome.lower() in {"kill", "killed", "neutralized", "success", "hit"}


def _adapt_intercept(out: dict, assignment: dict) -> dict:
    """Codex returns {outcome, intercept_time_seconds, intercept_altitude_m,
    intercept_distance_km, final_kill_probability_used, timeline,
    ammunition_used, next_action}. Pipeline expects {threat_id, weapon, success,
    kill_probability, shots_fired, cost}.
    """
    if not isinstance(out, dict):
        out = {"error": str(out)}

    weapon = assignment.get("weapon") or "iron_dome"
    weapon_specs = DEFENSE_SYSTEMS.get(weapon, {})
    cost_per_shot = weapon_specs.get("cost", 0)

    shots = out.get("ammunition_used") or out.get("shots_fired") or 1
    try:
        shots = int(shots)
    except (TypeError, ValueError):
        shots = 1

    kp = out.get("final_kill_probability_used")
    if kp is None:
        kp = assignment.get("predicted_kill_probability")
    try:
        kp = float(kp) if kp is not None else 0.0
    except (TypeError, ValueError):
        kp = 0.0

    success = _outcome_to_success(out.get("outcome"))

    return {
        "threat_id": assignment.get("threat_id"),
        "weapon": weapon,
        "success": success,
        "kill_probability": kp,
        "shots_fired": shots,
        "cost": cost_per_shot * shots,
        # Preserve Codex extras for the 3D scene + UI:
        "outcome": out.get("outcome"),
        "intercept_time_seconds": out.get("intercept_time_seconds"),
        "intercept_altitude_m": out.get("intercept_altitude_m"),
        "intercept_distance_km": out.get("intercept_distance_km"),
        "timeline": out.get("timeline"),
        "next_action": out.get("next_action"),
        "error": out.get("error"),
    }


def _adapt_assess(out: dict, threats: list, intercept_results: list) -> dict:
    """Codex returns nested {summary: {kill_rate_percent, total_threats,
    neutralized, leakers, cost_per_kill_usd, session_total_cost_usd},
    tactical_assessment, lessons_learned, predicted_next_attack,
    inventory_warning, commander_recommendation}.
    Pipeline expects flat {neutralized, leakers, total_cost, summary}.
    """
    if not isinstance(out, dict):
        out = {}

    summary_block = out.get("summary") if isinstance(out.get("summary"), dict) else {}

    neutralized = (
        summary_block.get("neutralized")
        if summary_block.get("neutralized") is not None
        else sum(1 for r in intercept_results if r.get("success"))
    )
    leakers = (
        summary_block.get("leakers")
        if summary_block.get("leakers") is not None
        else len(threats) - neutralized
    )
    total_cost = (
        summary_block.get("session_total_cost_usd")
        if summary_block.get("session_total_cost_usd") is not None
        else sum(r.get("cost", 0) for r in intercept_results)
    )

    text_summary = (
        out.get("tactical_assessment")
        or out.get("commander_recommendation")
        or f"{neutralized}/{len(threats)} neutralized"
    )

    return {
        "neutralized": neutralized,
        "leakers": leakers,
        "total_cost": total_cost,
        "summary": text_summary,
        # Preserve Codex extras for the UI sidebar:
        "kill_rate_percent": summary_block.get("kill_rate_percent"),
        "cost_per_kill_usd": summary_block.get("cost_per_kill_usd"),
        "tactical_assessment": out.get("tactical_assessment"),
        "lessons_learned": out.get("lessons_learned"),
        "predicted_next_attack": out.get("predicted_next_attack"),
        "inventory_warning": out.get("inventory_warning"),
        "commander_recommendation": out.get("commander_recommendation"),
    }


# ---------------------------------------------------------------------------
# Wrapped agent functions (signature shims)
# ---------------------------------------------------------------------------


_INSTALLED = False
_ORIGINALS: dict[str, Any] = {}


def _wrap_radar(original):
    def wrapper(threat: dict) -> dict:
        out = original(threat)
        return _adapt_radar(out, threat.get("id"))
    return wrapper


def _wrap_plan(original):
    def wrapper(analyses: list, weather: dict, inventory: dict) -> dict:
        out = original(analyses, weather, inventory)
        return _adapt_plan(out, analyses)
    return wrapper


def _wrap_intercept(original):
    """Pipeline calls execute_intercept(assignment, weather, threat).
    Codex's signature is execute_intercept(threat, weapon, weapon_specs, weather_modifier).
    """
    def wrapper(assignment: dict, weather: dict, threat: dict) -> dict:
        weapon = assignment.get("weapon", "iron_dome")
        weapon_specs = DEFENSE_SYSTEMS.get(weapon, {})
        wmod = weather_modifier(weapon, weather or {})
        out = original(threat, weapon, weapon_specs, wmod)
        return _adapt_intercept(out, assignment)
    return wrapper


def _wrap_assess(original):
    """Pipeline calls assess_battle(threats, intercept_results, inventory).
    Codex's signature is assess_battle(engagements, history, inventory, total_spent).
    """
    def wrapper(threats: list, intercept_results: list, inventory: dict) -> dict:
        engagements = intercept_results
        history: dict = {"threats": threats}
        total_spent = sum(r.get("cost", 0) for r in intercept_results)
        out = original(engagements, history, inventory, total_spent)
        return _adapt_assess(out, threats, intercept_results)
    return wrapper


# ---------------------------------------------------------------------------
# Install
# ---------------------------------------------------------------------------


def install() -> bool:
    """Monkeypatch agent functions with adapter wrappers. Returns True on success.

    Idempotent — calling repeatedly is a no-op after the first call.
    Silently no-ops if the agent modules can't be imported (e.g., during tests).
    """
    global _INSTALLED
    if _INSTALLED:
        return True

    try:
        from src.agents import radar_analyst, tactical_commander, intercept_executor, battle_assessor
    except Exception:
        return False

    _ORIGINALS["radar"] = radar_analyst.analyze_threat
    _ORIGINALS["plan"] = tactical_commander.plan_engagement
    _ORIGINALS["intercept"] = intercept_executor.execute_intercept
    _ORIGINALS["assess"] = battle_assessor.assess_battle

    radar_analyst.analyze_threat = _wrap_radar(_ORIGINALS["radar"])
    tactical_commander.plan_engagement = _wrap_plan(_ORIGINALS["plan"])
    intercept_executor.execute_intercept = _wrap_intercept(_ORIGINALS["intercept"])
    battle_assessor.assess_battle = _wrap_assess(_ORIGINALS["assess"])

    _INSTALLED = True
    return True


def uninstall() -> None:
    """Restore original agent functions. Mostly useful for tests."""
    global _INSTALLED
    if not _INSTALLED:
        return
    from src.agents import radar_analyst, tactical_commander, intercept_executor, battle_assessor
    radar_analyst.analyze_threat = _ORIGINALS["radar"]
    tactical_commander.plan_engagement = _ORIGINALS["plan"]
    intercept_executor.execute_intercept = _ORIGINALS["intercept"]
    battle_assessor.assess_battle = _ORIGINALS["assess"]
    _INSTALLED = False


def is_installed() -> bool:
    return _INSTALLED
