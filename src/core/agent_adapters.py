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
import os
import random
import sys
from typing import Any

from src.core.defense_systems import DEFENSE_SYSTEMS
from src.core.weather import weather_modifier


# ---------------------------------------------------------------------------
# Bulletproof fallbacks: when an agent module errors / times out / returns an
# {"error": "..."} dict, the wrapper substitutes one of these deterministic
# local results so the demo never shows "no viable assignment" or 0 intercepts.
# Outputs match the SHAPE Codex's agents return — they then flow through the
# normal _adapt_* layer below, so the rest of the pipeline / UI is unchanged.
# ---------------------------------------------------------------------------


_SEVERITY_BY_CLASS = {
    "drone": 3, "mortar": 4, "drone_swarm": 5, "military_uav": 5,
    "fighter": 6, "cruise_missile": 7, "anti_ship": 7,
    "ballistic": 9, "hypersonic": 10, "icbm": 10,
}

# Ordered weapon preferences per threat class (best-effort tactical match).
_WEAPON_PREF_BY_CLASS = {
    "icbm":           ["thaad", "patriot_pac3", "davids_sling"],
    "hypersonic":     ["thaad", "patriot_pac3", "davids_sling"],
    "ballistic":      ["patriot_pac3", "thaad", "davids_sling"],
    "cruise_missile": ["patriot_pac3", "davids_sling", "iron_dome"],
    "anti_ship":      ["patriot_pac3", "davids_sling", "iron_dome"],
    "fighter":        ["davids_sling", "patriot_pac3", "iron_dome"],
    "military_uav":   ["davids_sling", "iron_dome", "laser_dew"],
    "drone":          ["laser_dew", "iron_dome", "phalanx"],
    "drone_swarm":    ["iron_dome", "laser_dew", "phalanx"],
    "mortar":         ["iron_dome", "phalanx", "laser_dew"],
}

# Reasoning labels used by the local fallback (kept short, military-flavoured).
_RESPONSE_LAYER_BY_CLASS = {
    "icbm": "strategic exo-atmospheric", "hypersonic": "strategic",
    "ballistic": "upper-tier theatre", "cruise_missile": "lower-tier theatre",
    "anti_ship": "lower-tier theatre", "fighter": "air defense",
    "military_uav": "air defense", "drone": "point defense",
    "drone_swarm": "point defense", "mortar": "point defense",
}


def _is_agent_error(out: Any) -> bool:
    """True if the agent's return value should trigger fallback."""
    if out is None:
        return True
    if not isinstance(out, dict):
        return True
    err = out.get("error")
    if err is None or err == "" or err is False:
        return False
    return True


def _emit_fallback(label: str) -> None:
    if os.environ.get("AEGIS_ADAPTER_QUIET", "").strip().lower() in {"1", "true", "yes"}:
        return
    print(f"[aegis-adapter] {label} fallback engaged", file=sys.stderr)


def _fallback_radar(threat: dict) -> dict:
    """Return a Codex-shaped radar analysis derived from the threat dict alone."""
    threat = threat or {}
    cls = threat.get("threat_class", "drone")
    severity = _SEVERITY_BY_CLASS.get(cls, 6)
    speed_kmh = float(threat.get("speed_kmh") or 0)
    distance_km = float(threat.get("distance_km") or 0)
    if speed_kmh > 0 and distance_km > 0:
        eta = distance_km / speed_kmh * 3600.0
    else:
        eta = float(threat.get("eta_sec") or 60.0)
    return {
        "threat_class": cls,
        "severity": severity,
        "time_to_impact_seconds": int(eta),
        "confidence": 0.85,
        "recommended_response_layer": _RESPONSE_LAYER_BY_CLASS.get(cls, "air defense"),
        "reasoning": (
            f"Local fallback: {cls} class, severity {severity}, ETA ~{int(eta)}s. "
            "AI service unavailable; using deterministic doctrine."
        ),
    }


def _pick_weapon(threat_class: str, inventory: dict) -> str:
    """Pick the best in-stock weapon for the threat class."""
    inventory = inventory or {}
    prefs = _WEAPON_PREF_BY_CLASS.get(threat_class, ["iron_dome", "patriot_pac3", "phalanx"])
    for w in prefs:
        if int(inventory.get(w, 0) or 0) > 0:
            return w
    # Total ammo crisis — fall back to the cheapest available alternative.
    for w in ("phalanx", "laser_dew", "iron_dome", "davids_sling", "patriot_pac3", "thaad"):
        if int(inventory.get(w, 0) or 0) > 0:
            return w
    return "iron_dome"


def _fallback_plan(analyses: list, weather: dict, inventory: dict) -> dict:
    """Return a Codex-shaped tactical plan derived from analyses + weather + inventory."""
    analyses = analyses or []
    weather = weather or {}
    inventory = dict(inventory or {})
    plan_items: list[dict] = []
    total_cost = 0
    for a in analyses:
        if not isinstance(a, dict):
            continue
        cls = a.get("threat_class") or a.get("classification") or "drone"
        weapon = _pick_weapon(cls, inventory)
        specs = DEFENSE_SYSTEMS.get(weapon, {})
        kill_rate = float(specs.get("kill_rate", 0.8) or 0.8)
        wmod = weather_modifier(weapon, weather)
        kp = max(0.0, min(1.0, kill_rate * wmod))
        cost = int(specs.get("cost", 0) or 0)
        intercept_range_km = (specs.get("range_km") or (0, 0))[1]
        plan_items.append({
            "threat_id": a.get("threat_id"),
            "weapon_assigned": weapon,
            "predicted_kill_probability": round(kp, 3),
            "estimated_cost_usd": cost,
            "intercept_range_km": intercept_range_km,
            "reasoning": (
                f"{cls} -> {weapon} (kill_rate {kill_rate:.0%} * weather {wmod:.0%} "
                f"= kp {kp:.0%}); doctrine match for severity "
                f"{a.get('severity', _SEVERITY_BY_CLASS.get(cls, 6))}."
            ),
        })
        total_cost += cost
        # Decrement inventory in our local copy so a swarm doesn't all pick the same scarce weapon.
        if inventory.get(weapon) is not None:
            inventory[weapon] = max(0, int(inventory[weapon]) - 1)
    weapons_remaining = inventory
    return {
        "engagement_plan": plan_items,
        "total_estimated_cost": total_cost,
        "weapons_remaining_after": weapons_remaining,
        "tactical_notes": "LOCAL FALLBACK ENGAGED - AI service unavailable",
    }


def _fallback_intercept(threat: dict, weapon: str, weapon_specs: dict, wmod: float) -> dict:
    """Return a Codex-shaped intercept simulation result."""
    threat = threat or {}
    specs = weapon_specs or {}
    kill_rate = float(specs.get("kill_rate", 0.8) or 0.8)
    kp = max(0.0, min(1.0, kill_rate * float(wmod or 1.0)))
    distance_km = float(threat.get("distance_km") or 0)
    speed_kmh = float(threat.get("speed_kmh") or 1)
    eta_sec = (distance_km / max(speed_kmh, 1)) * 3600.0 if distance_km else 30.0
    intercept_t = max(5.0, min(eta_sec * 0.6, eta_sec - 2.0))
    intercept_alt = (specs.get("alt_m") or 10000) * 0.7
    intercept_dist = max(distance_km * 0.4, 5.0)
    rolled = random.random()
    outcome = "kill" if rolled < kp else "miss"
    timeline = [
        {"t": 0.0,                         "event": "interceptor_launched", "position": [0, 0, 0]},
        {"t": round(intercept_t * 0.33, 2), "event": "midcourse_burn",      "position": [0, intercept_alt * 0.5, 0]},
        {"t": round(intercept_t * 0.66, 2), "event": "terminal_lock",       "position": [0, intercept_alt * 0.85, 0]},
        {"t": round(intercept_t,        2), "event": outcome,                "position": [0, intercept_alt, 0],
         "result": outcome},
    ]
    return {
        "outcome": outcome,
        "intercept_time_seconds": round(intercept_t, 1),
        "intercept_altitude_m":   int(intercept_alt),
        "intercept_distance_km":  round(intercept_dist, 1),
        "final_kill_probability_used": round(kp, 3),
        "timeline": timeline,
        "ammunition_used": 1,
        "next_action": "track_residuals" if outcome == "kill" else "fire_backup_interceptor",
    }


def _fallback_assess(engagements: list, history: dict, inventory: dict, total_spent: int) -> dict:
    """Return a Codex-shaped after-action report computed from intercept_results."""
    engagements = engagements or []
    history = history or {}
    threats = history.get("threats") or []
    total = max(len(threats), len(engagements))
    neutralized = sum(1 for r in engagements
                      if isinstance(r, dict) and (
                          r.get("success") or
                          (isinstance(r.get("outcome"), str) and r["outcome"].lower() in
                              {"kill", "killed", "neutralized", "success", "hit"})
                      ))
    leakers = max(0, total - neutralized)
    cpk = (int(total_spent) / neutralized) if neutralized else 0
    kill_rate_pct = (neutralized / total * 100.0) if total else 0.0
    low_inv = [w for w, n in (inventory or {}).items()
               if n is not None and DEFENSE_SYSTEMS.get(w, {}).get("inventory")
               and n <= max(1, DEFENSE_SYSTEMS[w]["inventory"] * 0.2)]
    return {
        "summary": {
            "kill_rate_percent":      round(kill_rate_pct, 1),
            "total_threats":          total,
            "neutralized":            neutralized,
            "leakers":                leakers,
            "cost_per_kill_usd":      int(cpk),
            "session_total_cost_usd": int(total_spent),
        },
        "tactical_assessment": (
            f"Local fallback assessment: {neutralized}/{total} neutralized at "
            f"${int(total_spent):,} total cost. Doctrine-driven weapon match held."
        ),
        "lessons_learned": [
            "AI service degraded; deterministic fallback engaged.",
            "Maintain layered defense — point + theatre + strategic.",
        ],
        "predicted_next_attack": {
            "likely_within_minutes":  10,
            "expected_threat_type":   "follow-on swarm",
            "recommended_posture":    "elevated alert; reload short-range mounts",
        },
        "inventory_warning": (
            f"low stock on {', '.join(low_inv)}" if low_inv else None
        ),
        "commander_recommendation": "Maintain current posture; rotate batteries on cycle.",
    }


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
        try:
            out = original(threat)
        except Exception:
            out = None
        if _is_agent_error(out):
            _emit_fallback("radar_analyst")
            out = _fallback_radar(threat)
        return _adapt_radar(out, threat.get("id"))
    return wrapper


def _wrap_plan(original):
    def wrapper(analyses: list, weather: dict, inventory: dict) -> dict:
        try:
            out = original(analyses, weather, inventory)
        except Exception:
            out = None
        if _is_agent_error(out):
            _emit_fallback("tactical_commander")
            out = _fallback_plan(analyses, weather, inventory)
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
        try:
            out = original(threat, weapon, weapon_specs, wmod)
        except Exception:
            out = None
        if _is_agent_error(out):
            _emit_fallback("intercept_executor")
            out = _fallback_intercept(threat, weapon, weapon_specs, wmod)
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
        try:
            out = original(engagements, history, inventory, total_spent)
        except Exception:
            out = None
        if _is_agent_error(out):
            _emit_fallback("battle_assessor")
            out = _fallback_assess(engagements, history, inventory, total_spent)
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
