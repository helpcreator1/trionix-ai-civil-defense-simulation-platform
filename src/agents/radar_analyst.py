import json

from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI()

SYSTEM_PROMPT = """You are RADAR ANALYST AI. Classify threats fast.
Reference: drone <100km/h alt<1km RCS<0.1; UAV 200-500 alt 1-10km; 
cruise 800-1000 alt 10-50m; ballistic Mach5+ alt 50-100km; 
hypersonic Mach 5-10 erratic.
Return JSON: threat_class, severity (1-10), time_to_impact_seconds, 
confidence (0-1), recommended_response_layer, reasoning (one sentence).
If confidence <0.6, default high severity. Under 200 tokens."""


def analyze_threat(threat_data: dict) -> dict:
    try:
        response = client.chat.completions.create(
            model="gpt-4o",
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
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        return {"error": str(e)}
