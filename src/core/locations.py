"""Pakistani target locations + defense battery placements for the simulator."""

from __future__ import annotations

import math
import random
from typing import Optional


# ---------------------------------------------------------------------------
# 50 high-value targets (lat, lng, type) across Pakistan
# ---------------------------------------------------------------------------

PAKISTAN_LOCATIONS: list[dict] = [
    # ---- Islamabad / Rawalpindi (10) ----
    {"name": "Faisal Mosque",            "city": "Islamabad",  "lat": 33.7295, "lng": 73.0372, "type": "landmark"},
    {"name": "Pakistan Monument",        "city": "Islamabad",  "lat": 33.6938, "lng": 73.0683, "type": "landmark"},
    {"name": "Centaurus Mall",           "city": "Islamabad",  "lat": 33.7077, "lng": 73.0498, "type": "commercial"},
    {"name": "Rawal Lake",               "city": "Islamabad",  "lat": 33.7000, "lng": 73.1167, "type": "lake"},
    {"name": "Daman-e-Koh",              "city": "Islamabad",  "lat": 33.7367, "lng": 73.0540, "type": "landmark"},
    {"name": "Lok Virsa Museum",         "city": "Islamabad",  "lat": 33.6994, "lng": 73.0710, "type": "cultural"},
    {"name": "Islamabad Intl Airport",   "city": "Islamabad",  "lat": 33.5610, "lng": 72.8253, "type": "airport"},
    {"name": "Saidpur Village",          "city": "Islamabad",  "lat": 33.7444, "lng": 73.0631, "type": "cultural"},
    {"name": "F-9 Park",                 "city": "Islamabad",  "lat": 33.7045, "lng": 73.0173, "type": "park"},
    {"name": "Rawalpindi Saddar",        "city": "Rawalpindi", "lat": 33.5969, "lng": 73.0488, "type": "commercial"},

    # ---- Karachi (8) ----
    {"name": "Mazar-e-Quaid",            "city": "Karachi", "lat": 24.8754, "lng": 67.0408, "type": "landmark"},
    {"name": "Clifton Beach",            "city": "Karachi", "lat": 24.8139, "lng": 67.0299, "type": "landmark"},
    {"name": "Port Grand",               "city": "Karachi", "lat": 24.8450, "lng": 66.9714, "type": "commercial"},
    {"name": "Karachi Intl Airport",     "city": "Karachi", "lat": 24.9008, "lng": 67.1681, "type": "airport"},
    {"name": "Empress Market",           "city": "Karachi", "lat": 24.8635, "lng": 67.0250, "type": "commercial"},
    {"name": "Sea View",                 "city": "Karachi", "lat": 24.8023, "lng": 67.0339, "type": "landmark"},
    {"name": "Bahria Icon Tower",        "city": "Karachi", "lat": 24.8147, "lng": 67.0288, "type": "commercial"},
    {"name": "Frere Hall",               "city": "Karachi", "lat": 24.8484, "lng": 67.0293, "type": "cultural"},

    # ---- Lahore (8) ----
    {"name": "Badshahi Mosque",          "city": "Lahore", "lat": 31.5881, "lng": 74.3098, "type": "landmark"},
    {"name": "Minar-e-Pakistan",         "city": "Lahore", "lat": 31.5925, "lng": 74.3095, "type": "landmark"},
    {"name": "Lahore Fort",              "city": "Lahore", "lat": 31.5882, "lng": 74.3142, "type": "landmark"},
    {"name": "Allama Iqbal Intl Airport","city": "Lahore", "lat": 31.5217, "lng": 74.4036, "type": "airport"},
    {"name": "Liberty Market",           "city": "Lahore", "lat": 31.5099, "lng": 74.3441, "type": "commercial"},
    {"name": "Wagah Border",             "city": "Lahore", "lat": 31.6047, "lng": 74.5731, "type": "landmark"},
    {"name": "Lahore Museum",            "city": "Lahore", "lat": 31.5687, "lng": 74.3082, "type": "cultural"},
    {"name": "Shalimar Gardens",         "city": "Lahore", "lat": 31.5862, "lng": 74.3815, "type": "landmark"},

    # ---- Peshawar (4) ----
    {"name": "Bala Hisar Fort",          "city": "Peshawar", "lat": 34.0144, "lng": 71.5697, "type": "landmark"},
    {"name": "Peshawar Airport",         "city": "Peshawar", "lat": 33.9939, "lng": 71.5147, "type": "airport"},
    {"name": "University of Peshawar",   "city": "Peshawar", "lat": 34.0036, "lng": 71.4849, "type": "education"},
    {"name": "Mahabat Khan Mosque",      "city": "Peshawar", "lat": 34.0083, "lng": 71.5736, "type": "landmark"},

    # ---- Quetta (3) ----
    {"name": "Quetta Intl Airport",      "city": "Quetta", "lat": 30.2514, "lng": 66.9377, "type": "airport"},
    {"name": "Hanna Lake",               "city": "Quetta", "lat": 30.2444, "lng": 67.0758, "type": "lake"},
    {"name": "Quetta Railway Station",   "city": "Quetta", "lat": 30.1869, "lng": 66.9908, "type": "infrastructure"},

    # ---- Other major (17) ----
    {"name": "Multan Intl Airport",              "city": "Multan",      "lat": 30.2032, "lng": 71.4191, "type": "airport"},
    {"name": "Shrine of Bahauddin Zakariya",     "city": "Multan",      "lat": 30.1989, "lng": 71.4711, "type": "landmark"},
    {"name": "Faisalabad Clock Tower",           "city": "Faisalabad",  "lat": 31.4181, "lng": 73.0789, "type": "landmark"},
    {"name": "Faisalabad Intl Airport",          "city": "Faisalabad",  "lat": 31.3651, "lng": 72.9947, "type": "airport"},
    {"name": "Hyderabad Airport",                "city": "Hyderabad",   "lat": 25.3181, "lng": 68.3661, "type": "airport"},
    {"name": "Sialkot Intl Airport",             "city": "Sialkot",     "lat": 32.5354, "lng": 74.3639, "type": "airport"},
    {"name": "Gwadar Port",                      "city": "Gwadar",      "lat": 25.1216, "lng": 62.3254, "type": "port"},
    {"name": "Gwadar Intl Airport",              "city": "Gwadar",      "lat": 25.2330, "lng": 62.3293, "type": "airport"},
    {"name": "Hammerhead Beach Gwadar",          "city": "Gwadar",      "lat": 25.1206, "lng": 62.3305, "type": "landmark"},
    {"name": "Skardu Airport",                   "city": "Skardu",      "lat": 35.3354, "lng": 75.5360, "type": "airport"},
    {"name": "Gilgit Airport",                   "city": "Gilgit",      "lat": 35.9188, "lng": 74.3336, "type": "airport"},
    {"name": "Hunza Valley Karimabad",           "city": "Hunza",       "lat": 36.3167, "lng": 74.6500, "type": "landmark"},
    {"name": "Naltar Valley",                    "city": "Gilgit",      "lat": 36.1631, "lng": 74.1881, "type": "landmark"},
    {"name": "Fairy Meadows",                    "city": "Diamer",      "lat": 35.3856, "lng": 74.5878, "type": "landmark"},
    {"name": "Mangla Dam",                       "city": "Mirpur",      "lat": 33.1428, "lng": 73.6453, "type": "dam"},
    {"name": "Tarbela Dam",                      "city": "Haripur",     "lat": 34.0908, "lng": 72.6975, "type": "dam"},
    {"name": "Murree Mall Road",                 "city": "Murree",      "lat": 33.9075, "lng": 73.3825, "type": "landmark"},
]


# ---------------------------------------------------------------------------
# 6 defense batteries placed across Pakistan, one weapon system each
# ---------------------------------------------------------------------------

DEFENSE_BATTERIES: list[dict] = [
    {
        "id": "BAT-ISL-01",
        "name": "Capital Defense Battery (Islamabad)",
        "weapon": "iron_dome",
        "lat": 33.6844, "lng": 73.0479,
        "range_km": 70,
    },
    {
        "id": "BAT-KHI-01",
        "name": "Karachi Coastal Battery",
        "weapon": "patriot_pac3",
        "lat": 24.8607, "lng": 67.0011,
        "range_km": 160,
    },
    {
        "id": "BAT-LHE-01",
        "name": "Lahore Eastern Battery",
        "weapon": "thaad",
        "lat": 31.5204, "lng": 74.3587,
        "range_km": 200,
    },
    {
        "id": "BAT-PEW-01",
        "name": "Peshawar Frontier Battery",
        "weapon": "davids_sling",
        "lat": 34.0151, "lng": 71.5249,
        "range_km": 300,
    },
    {
        "id": "BAT-UET-01",
        "name": "Quetta Western Battery",
        "weapon": "laser_dew",
        "lat": 30.1798, "lng": 66.9750,
        "range_km": 10,
    },
    {
        "id": "BAT-MUX-01",
        "name": "Multan Central Battery",
        "weapon": "phalanx",
        "lat": 30.1575, "lng": 71.5249,
        "range_km": 1.5,
    },
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def find_location(name: str) -> Optional[dict]:
    """Return a location dict by exact name, or None."""
    if not name:
        return None
    lname = name.strip().lower()
    for loc in PAKISTAN_LOCATIONS:
        if loc["name"].lower() == lname:
            return loc
    return None


def get_locations_by_type(t: str) -> list[dict]:
    """Return all locations of a given type (landmark/airport/dam/etc)."""
    return [loc for loc in PAKISTAN_LOCATIONS if loc["type"] == t]


# Realistic standoff distances (km) by threat class — origin walks back this far
# from the target along a class-appropriate inbound vector.
_ORIGIN_DISTANCE_KM = {
    "drone":           (30, 100),
    "drone_swarm":     (30, 100),
    "mortar":          (5, 30),
    "fighter":         (200, 600),
    "military_uav":    (200, 600),
    "cruise_missile":  (200, 500),
    "anti_ship":       (200, 500),
    "ballistic":       (1000, 2000),
    "icbm":            (3000, 5000),
    "hypersonic":      (1000, 2000),
}

# Inbound bearing preferences (degrees, 0=N) per class — give different threat
# types different hostile axes for visual variety on the map.
_ORIGIN_BEARING_DEG = {
    "drone":           (45, 135),    # eastern border
    "drone_swarm":     (45, 135),
    "mortar":          (45, 135),
    "fighter":         (45, 135),
    "military_uav":    (45, 135),
    "cruise_missile":  (135, 225),   # southern coast
    "anti_ship":       (135, 225),
    "ballistic":       (270, 360),   # western quadrant
    "icbm":            (0, 360),
    "hypersonic":      (270, 360),
}


def _destination_point(lat: float, lng: float, bearing_deg: float, distance_km: float) -> tuple[float, float]:
    """Compute a lat/lng `distance_km` away from (lat,lng) along `bearing_deg`.

    Standard great-circle direct formula. Bearing 0 = north, 90 = east.
    """
    R = 6371.0
    brng = math.radians(bearing_deg)
    lat1 = math.radians(lat)
    lng1 = math.radians(lng)
    d_over_r = distance_km / R

    lat2 = math.asin(
        math.sin(lat1) * math.cos(d_over_r)
        + math.cos(lat1) * math.sin(d_over_r) * math.cos(brng)
    )
    lng2 = lng1 + math.atan2(
        math.sin(brng) * math.sin(d_over_r) * math.cos(lat1),
        math.cos(d_over_r) - math.sin(lat1) * math.sin(lat2),
    )
    return math.degrees(lat2), math.degrees(lng2)


def compute_origin(
    target_lat: float,
    target_lng: float,
    threat_class: str,
    rng: Optional[random.Random] = None,
) -> tuple[float, float, float, float]:
    """Compute a plausible origin point for a threat aimed at a target.

    Returns ``(origin_lat, origin_lng, distance_km, bearing_from_origin_deg)``.
    The bearing is from origin -> target (the inbound heading).
    """
    rng = rng or random
    dist_lo, dist_hi = _ORIGIN_DISTANCE_KM.get(threat_class, (200, 500))
    distance_km = rng.uniform(dist_lo, dist_hi)

    bear_lo, bear_hi = _ORIGIN_BEARING_DEG.get(threat_class, (0, 360))
    if bear_hi <= bear_lo:
        bear_hi += 360
    bearing_to_target_from_origin = rng.uniform(bear_lo, bear_hi) % 360

    # Walk from target along the OPPOSITE bearing to find the origin.
    bearing_back = (bearing_to_target_from_origin + 180.0) % 360.0
    origin_lat, origin_lng = _destination_point(
        target_lat, target_lng, bearing_back, distance_km
    )
    return origin_lat, origin_lng, distance_km, bearing_to_target_from_origin


def battery_for_weapon(weapon: str) -> Optional[dict]:
    """Return the defense battery configured with the given weapon, if any."""
    for bat in DEFENSE_BATTERIES:
        if bat["weapon"] == weapon:
            return bat
    return None
