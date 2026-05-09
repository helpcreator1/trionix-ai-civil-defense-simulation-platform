import json

from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI()

SYSTEM_PROMPT = """You are TACTICAL COMMANDER AI. Match threats to weapons.
Prioritize by severity × (1/time_to_impact). Match weapon range.
Weather: rain reduces laser 40%, fog reduces laser 60% + radar 10%, 
storm reduces all 20%. Don't waste $11M THAAD on $500 drone.
If <3 of any weapon, save for severity 8+. Hypersonics/ICBMs require THAAD. 
Drones below severity 5 → laser.
Return JSON: engagement_plan (list of {threat_id, weapon_assigned, 
predicted_kill_probability, estimated_cost_usd, intercept_range_km, 
reasoning}), total_estimated_cost, weapons_remaining_after, tactical_notes."""


def plan_engagement(analyses: list, weather: dict, inventory: dict) -> dict:
    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            response_format={"type": "json_object"},
            temperature=0.2,
            max_tokens=900,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": "Return JSON for this engagement input:\n"
                    + json.dumps(
                        {
                            "analyses": analyses,
                            "weather": weather,
                            "inventory": inventory,
                        },
                        default=str,
                    ),
                },
            ],
        )
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        return {"error": str(e)}
