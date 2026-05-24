import json

from src.agents._runtime import (
    AGENT_MODEL,
    api_disabled_reason,
    make_client,
    missing_required,
    parse_json_response,
)

SYSTEM_PROMPT = """You are INTERCEPT EXECUTOR AI. Simulate engagement.
Calculate time-to-intercept from speeds and geometry. Probability check: 
kill_rate × weather_modifier × range_penalty. Generate timeline events 
for 3D animation.
Return JSON: outcome (kill/partial_kill/miss/leaker), 
intercept_time_seconds, intercept_altitude_m, intercept_distance_km, 
final_kill_probability_used, timeline (list of {t, event, position 
[x,y,z], result?}), ammunition_used, next_action."""


def execute_intercept(
    threat: dict, weapon: str, weapon_specs: dict, weather_modifier: float
) -> dict:
    disabled = api_disabled_reason()
    if disabled:
        return {"error": disabled}
    try:
        client = make_client()
        response = client.chat.completions.create(
            model=AGENT_MODEL,
            response_format={"type": "json_object"},
            temperature=0.2,
            max_tokens=800,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": "Return JSON for this intercept input:\n"
                    + json.dumps(
                        {
                            "threat": threat,
                            "weapon": weapon,
                            "weapon_specs": weapon_specs,
                            "weather_modifier": weather_modifier,
                        },
                        default=str,
                    ),
                },
            ],
        )
        result = parse_json_response(response)
        missing = missing_required(
            result,
            {"outcome", "intercept_time_seconds", "final_kill_probability_used"},
        )
        if missing:
            return {"error": f"intercept executor missing fields: {missing}"}
        return result
    except Exception as e:
        return {"error": str(e)}
