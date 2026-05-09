from src.config import CITY_COORDINATES
from src.core.threat_generator import generate_threat, generate_swarm
from src.core.defense_systems import get_inventory, update_inventory
from src.core.weather import get_weather, weather_modifier

def main():
    print("AI AEGIS Core Simulation Engine initialized.")
    print("Cities:", list(CITY_COORDINATES.keys()))
    
    weather = get_weather()
    print("Current Weather:", weather)
    
    threats = generate_swarm(5)
    print(f"Generated {len(threats)} threats.")
    
    print("Initial Inventory:", get_inventory())

if __name__ == "__main__":
    main()
