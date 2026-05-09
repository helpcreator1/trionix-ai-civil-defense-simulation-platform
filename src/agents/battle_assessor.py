import json

from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI()

SYSTEM_PROMPT = """You are BATTLE ASSESSOR AI. After-action analysis.
Calculate kill rate %, cost per kill, identify leakers, forecast 
ammunition. Tactical lessons. Threat patterns.
Return JSON: summary {kill_rate_percent, total_threats, neutralized, 
leakers, cost_per_kill_usd, session_total_cost_usd}, tactical_assessment 
(2-3 sentences, military tone), lessons_learned (list), 
predicted_next_attack {likely_within_minutes, expected_threat_type, 
recommended_posture}, inventory_warning (or null), commander_recommendation."""


def assess_battle(
    engagements: list, history: dict, inventory: dict, total_spent: int
) -> dict:
    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            response_format={"type": "json_object"},
            temperature=0.2,
            max_tokens=800,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": "Return JSON for this battle assessment input:\n"
                    + json.dumps(
                        {
                            "engagements": engagements,
                            "history": history,
                            "inventory": inventory,
                            "total_spent": total_spent,
                        },
                        default=str,
                    ),
                },
            ],
        )
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        return {"error": str(e)}
