import json

from src.agents._runtime import (
    AGENT_MODEL,
    api_disabled_reason,
    make_client,
    missing_required,
    parse_json_response,
)

SYSTEM_PROMPT = """You are RADAR ANALYST AI. Classify threats fast.
Reference: drone <100km/h alt<1km RCS<0.1; UAV 200-500 alt 1-10km; 
cruise 800-1000 alt 10-50m; ballistic Mach5+ alt 50-100km; 
hypersonic Mach 5-10 erratic.
Return JSON: threat_class, severity (1-10), time_to_impact_seconds, 
confidence (0-1), recommended_response_layer, reasoning (one sentence).
If confidence <0.6, default high severity. Under 200 tokens."""


def analyze_threat(threat_data: dict) -> dict:
    disabled = api_disabled_reason()
    if disabled:
        return {"error": disabled}
    try:
        client = make_client()
        response = client.chat.completions.create(
            model=AGENT_MODEL,
            response_format={"type": "json_object"},
            temperature=0.2,
            max_tokens=250,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": "Return JSON for this threat data:\n"
                    + json.dumps({"threat_data": threat_data}, default=str),
                },
            ],
        )
        result = parse_json_response(response)
        missing = missing_required(
            result,
            {"threat_class", "severity", "time_to_impact_seconds", "confidence"},
        )
        if missing:
            return {"error": f"radar analyst missing fields: {missing}"}
        return result
    except Exception as e:
        return {"error": str(e)}
