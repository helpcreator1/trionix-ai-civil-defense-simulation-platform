import uuid
import random

THREAT_CLASSES = {
    "drone": {"speed_kmh": (50, 100), "alt_m": (0, 1000), "rcs_m2": 0.05, "heat": "low", "traj": "erratic"},
    "military_uav": {"speed_kmh": (200, 500), "alt_m": (1000, 10000), "rcs_m2": 1.0, "heat": "low", "traj": "cruise"},
    "drone_swarm": {"speed_kmh": (100, 300), "alt_m": (0, 2000), "rcs_m2": 0.5, "heat": "medium", "traj": "erratic"},
    "cruise_missile": {"speed_kmh": (800, 1000), "alt_m": (10, 50), "rcs_m2": 0.2, "heat": "high", "traj": "cruise"},
    "anti_ship": {"speed_kmh": (2450, 3675), "alt_m": (5, 20), "rcs_m2": 0.3, "heat": "high", "traj": "cruise"},
    "ballistic": {"speed_kmh": (6125, 9800), "alt_m": (50000, 100000), "rcs_m2": 1.5, "heat": "extreme", "traj": "ballistic"},
    "icbm": {"speed_kmh": (24500, 30625), "alt_m": (1000000, 1500000), "rcs_m2": 2.0, "heat": "extreme", "traj": "ballistic"},
    "hypersonic": {"speed_kmh": (6125, 12250), "alt_m": (30000, 80000), "rcs_m2": 0.5, "heat": "extreme", "traj": "erratic"},
    "fighter": {"speed_kmh": (1225, 3062), "alt_m": (5000, 20000), "rcs_m2": 3.0, "heat": "high", "traj": "cruise"},
    "mortar": {"speed_kmh": (720, 3240), "alt_m": (0, 5000), "rcs_m2": 0.05, "heat": "low", "traj": "ballistic"}
}

def generate_threat():
    threat_class = random.choice(list(THREAT_CLASSES.keys()))
    specs = THREAT_CLASSES[threat_class]
    
    return {
        "id": str(uuid.uuid4()),
        "threat_class": threat_class,
        "distance_km": random.uniform(10.0, 500.0),
        "altitude_m": random.uniform(specs["alt_m"][0], specs["alt_m"][1]),
        "speed_kmh": random.uniform(specs["speed_kmh"][0], specs["speed_kmh"][1]),
        "rcs_m2": specs["rcs_m2"],
        "heat_signature": specs["heat"],
        "trajectory": specs["traj"],
        "approach_vector_deg": random.uniform(0.0, 360.0)
    }

def generate_swarm(count=20):
    return [generate_threat() for _ in range(count)]
