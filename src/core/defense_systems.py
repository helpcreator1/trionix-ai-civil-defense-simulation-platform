DEFENSE_SYSTEMS = {
    "iron_dome": {
        "range_km": (4, 70), "alt_m": 10000, "cost": 50000, "kill_rate": 0.9, "inventory": 50
    },
    "patriot_pac3": {
        "range_km": (70, 160), "alt_m": 40000, "cost": 4000000, "kill_rate": 0.92, "inventory": 20
    },
    "thaad": {
        "range_km": (150, 200), "alt_m": 150000, "cost": 11000000, "kill_rate": 0.95, "inventory": 10
    },
    "laser_dew": {
        "range_km": (1, 10), "alt_m": 5000, "cost": 5, "kill_rate": 0.8, "inventory": 999
    },
    "phalanx": {
        "range_km": (0, 1.5), "alt_m": 1500, "cost": 0, "kill_rate": 0.75, "inventory": 9999
    },
    "davids_sling": {
        "range_km": (40, 300), "alt_m": 50000, "cost": 1000000, "kill_rate": 0.9, "inventory": 30
    }
}

def get_inventory():
    return {name: sys["inventory"] for name, sys in DEFENSE_SYSTEMS.items()}

def update_inventory(weapon, count_used):
    if weapon in DEFENSE_SYSTEMS:
        DEFENSE_SYSTEMS[weapon]["inventory"] = max(0, DEFENSE_SYSTEMS[weapon]["inventory"] - count_used)
        return True
    return False
