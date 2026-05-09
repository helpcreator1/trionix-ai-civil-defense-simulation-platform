import folium

def build_pakistan_map(city_name="Islamabad"):
    cities = {
        "Peshawar": (34.0151, 71.5249),
        "Lahore": (31.5204, 74.3587),
        "Karachi": (24.8607, 67.0011),
        "Islamabad": (33.6844, 73.0479),
        "Quetta": (30.1798, 66.9750)
    }
    
    coords = cities.get(city_name, cities["Islamabad"])
    
    # Create map centered on city
    m = folium.Map(location=coords, zoom_start=10, tiles='CartoDB dark_matter')
    
    # Add defense battery markers around the city
    # Simple logic: 4 batteries in a cross pattern around the center
    battery_offsets = [
        (0.05, 0), (-0.05, 0), (0, 0.05), (0, -0.05)
    ]
    
    for i, offset in enumerate(battery_offsets):
        bat_coords = (coords[0] + offset[0], coords[1] + offset[1])
        folium.Marker(
            location=bat_coords,
            popup=f"Defense Battery {i+1}",
            icon=folium.Icon(color="green", icon="shield")
        ).add_to(m)
        
    return m
