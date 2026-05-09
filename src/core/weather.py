import random

CONDITIONS = ["clear", "rain", "fog", "storm"]

def get_weather():
    return {
        "condition": random.choice(CONDITIONS),
        "wind_kmh": random.uniform(0.0, 120.0),
        "visibility_km": random.uniform(0.1, 20.0)
    }

def weather_modifier(weapon_name, weather):
    condition = weather.get("condition", "clear")
    
    if condition == "rain":
        return 0.6 if weapon_name == "laser_dew" else 0.95
    elif condition == "fog":
        return 0.4 if weapon_name == "laser_dew" else 0.9  # Assumed all others are radar-guided for simplicity
    elif condition == "storm":
        return 0.8
    else:  # clear
        return 1.0
