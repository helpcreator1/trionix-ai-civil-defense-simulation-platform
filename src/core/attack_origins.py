"""Hostile origin countries + their candidate launch sites.

Used by the ATTACK MODE tab in app.py to let a user choose
"Threat from <Country> / <Base> -> <Pakistani target>".

Pure data + tiny helpers; no I/O, no side effects.
"""

from __future__ import annotations

from typing import Optional


ATTACK_ORIGINS: dict[str, dict] = {
    "India": {
        "flag": "IN",
        "locations": [
            {"name": "Amritsar Air Base",     "lat": 31.7096, "lng": 74.7973},
            {"name": "Pathankot Air Base",    "lat": 32.2336, "lng": 75.6347},
            {"name": "Adampur Air Base",      "lat": 31.4339, "lng": 75.7589},
            {"name": "Halwara Air Base",      "lat": 30.7486, "lng": 75.6294},
            {"name": "Bhuj Naval Base",       "lat": 23.2533, "lng": 69.6700},
            {"name": "Jamnagar Air Base",     "lat": 22.4655, "lng": 70.0867},
            {"name": "Srinagar Air Base",     "lat": 33.9871, "lng": 74.7742},
            {"name": "Awantipur Air Base",    "lat": 33.8761, "lng": 74.7561},
            {"name": "Leh Air Base",          "lat": 34.1359, "lng": 77.5465},
            {"name": "Mumbai Naval Command",  "lat": 18.9220, "lng": 72.8347},
        ],
    },
    "Afghanistan": {
        "flag": "AF",
        "locations": [
            {"name": "Bagram Airfield",       "lat": 34.9460, "lng": 69.2650},
            {"name": "Kabul Intl Airport",    "lat": 34.5658, "lng": 69.2122},
            {"name": "Shindand Airbase",      "lat": 33.3913, "lng": 62.2610},
            {"name": "Kandahar Airfield",     "lat": 31.5058, "lng": 65.8478},
            {"name": "Mazar-i-Sharif",        "lat": 36.7069, "lng": 67.1100},
            {"name": "Herat Airbase",         "lat": 34.2099, "lng": 62.2283},
            {"name": "Jalalabad Airport",     "lat": 34.3997, "lng": 70.4983},
            {"name": "Khost Airfield",        "lat": 33.3334, "lng": 69.9520},
            {"name": "Camp Marmal",           "lat": 36.7050, "lng": 67.2092},
            {"name": "Bastion-Leatherneck",   "lat": 31.8633, "lng": 64.2244},
        ],
    },
    "Iran": {
        "flag": "IR",
        "locations": [
            {"name": "Bandar Abbas Naval",      "lat": 27.2186, "lng": 56.3777},
            {"name": "Chabahar Port",           "lat": 25.2919, "lng": 60.6432},
            {"name": "Konarak Airbase",         "lat": 25.4439, "lng": 60.3700},
            {"name": "Zahedan Airbase",         "lat": 29.4756, "lng": 60.9061},
            {"name": "Mehrabad Tehran",         "lat": 35.6892, "lng": 51.3133},
            {"name": "Bushehr Naval",           "lat": 28.9684, "lng": 50.8385},
            {"name": "Hamedan Shahrokhi",       "lat": 35.2117, "lng": 48.6534},
            {"name": "Birjand Airbase",         "lat": 32.8981, "lng": 59.2661},
            {"name": "Isfahan TAB-8",           "lat": 32.7508, "lng": 51.8614},
            {"name": "Chah Bahar Missile Base", "lat": 25.2697, "lng": 60.6031},
        ],
    },
    "China": {
        "flag": "CN",
        "locations": [
            {"name": "Hotan Airbase",            "lat": 37.0382, "lng": 79.8649},
            {"name": "Kashgar Airbase",          "lat": 39.5429, "lng": 76.0200},
            {"name": "Ngari Gunsa",              "lat": 32.1003, "lng": 80.0531},
            {"name": "Shigatse Peace Airport",   "lat": 29.3519, "lng": 89.3127},
            {"name": "Lhasa Gonggar",            "lat": 29.2978, "lng": 90.9119},
            {"name": "Urumqi Diwopu",            "lat": 43.9071, "lng": 87.4742},
            {"name": "Korla Airbase",            "lat": 41.6978, "lng": 86.1289},
            {"name": "Yarkant Airbase",          "lat": 38.4275, "lng": 77.2603},
            {"name": "Aksu Airbase",             "lat": 41.2625, "lng": 80.2917},
            {"name": "Ali Kunsha Airport",       "lat": 32.1003, "lng": 80.0531},
        ],
    },
    "Saudi Arabia": {
        "flag": "SA",
        "locations": [
            {"name": "King Abdulaziz Naval",  "lat": 26.4572, "lng": 50.0628},
            {"name": "Dhahran Airbase",       "lat": 26.2654, "lng": 50.1520},
            {"name": "Tabuk Airbase",         "lat": 28.3835, "lng": 36.6189},
            {"name": "Khamis Mushait",        "lat": 18.2974, "lng": 42.8033},
            {"name": "Riyadh Airbase",        "lat": 24.7099, "lng": 46.7259},
        ],
    },
    "Israel": {
        "flag": "IL",
        "locations": [
            {"name": "Ramat David Airbase",  "lat": 32.6650, "lng": 35.1797},
            {"name": "Hatzerim Airbase",     "lat": 31.2333, "lng": 34.6625},
            {"name": "Nevatim Airbase",      "lat": 31.2083, "lng": 35.0125},
            {"name": "Tel Nof Airbase",      "lat": 31.8392, "lng": 34.8217},
            {"name": "Palmachim Airbase",    "lat": 31.8975, "lng": 34.6906},
        ],
    },
}


def get_country_list() -> list[str]:
    """Return list of country names for the ATTACK MODE country dropdown."""
    return list(ATTACK_ORIGINS.keys())


def get_locations_for_country(country: str) -> list[str]:
    """Return list of base/site names for the cascading origin location dropdown."""
    block = ATTACK_ORIGINS.get(country)
    if not block:
        return []
    return [loc["name"] for loc in block["locations"]]


def get_coordinates(country: str, location_name: str) -> Optional[tuple[float, float]]:
    """Return (lat, lng) for the chosen country + location, or None if unknown."""
    block = ATTACK_ORIGINS.get(country)
    if not block:
        return None
    for loc in block["locations"]:
        if loc["name"] == location_name:
            return (loc["lat"], loc["lng"])
    return None


def get_country_flag(country: str) -> str:
    """Return short ISO-style flag tag (e.g. 'IN'). Cosmetic helper for UI labels."""
    block = ATTACK_ORIGINS.get(country)
    return block["flag"] if block else ""
