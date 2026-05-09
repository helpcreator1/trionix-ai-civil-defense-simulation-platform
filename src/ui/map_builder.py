"""Folium tactical map builder: dark theme, Pakistan border, defense batteries,
animated AntPath threat trajectories, intercept/impact markers, legend."""

from __future__ import annotations

from typing import Optional

import folium
from folium.plugins import AntPath

from src.core.defense_systems import DEFENSE_SYSTEMS
from src.core.locations import DEFENSE_BATTERIES


# ---------------------------------------------------------------------------
# Style tokens (mirror app.py design system)
# ---------------------------------------------------------------------------

ACCENT_GREEN  = "#00ff41"
ACCENT_CYAN   = "#00d4ff"
ACCENT_RED    = "#ff0033"
ACCENT_AMBER  = "#ffb800"
TEXT_PRIMARY  = "#e4e9f0"
BG_PANEL      = "rgba(10,14,20,0.85)"


# ---------------------------------------------------------------------------
# Simplified Pakistan border (clockwise, ~38 points)
# ---------------------------------------------------------------------------

PAKISTAN_BORDER: list[tuple[float, float]] = [
    # Northern tip / Wakhan
    (37.05, 74.90),
    (36.80, 75.50),
    (36.40, 76.10),
    (35.90, 76.80),
    (35.40, 76.90),
    (34.80, 76.40),
    (34.10, 75.30),
    (33.40, 74.30),
    (32.70, 74.70),
    (32.10, 74.65),
    (31.30, 74.65),
    # East border (with India)
    (30.40, 74.50),
    (29.50, 73.70),
    (28.60, 72.10),
    (27.70, 71.10),
    (26.50, 70.30),
    (25.30, 69.80),
    (24.40, 68.90),
    (23.80, 68.20),
    # South coast (Arabian Sea)
    (24.10, 67.20),
    (24.80, 66.40),
    (25.10, 64.60),
    (25.20, 63.10),
    (25.20, 61.65),  # Iran corner near Gwadar
    # West border (Iran/Afghanistan)
    (26.40, 61.80),
    (27.50, 62.40),
    (28.60, 62.30),
    (29.50, 60.90),
    (30.80, 61.70),
    (31.50, 60.80),
    (32.40, 60.50),
    (33.20, 60.90),
    (34.10, 61.20),
    (34.80, 62.40),
    (35.30, 64.20),
    (36.20, 67.80),
    (36.70, 71.20),
    (37.05, 74.90),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _bat_color(bat: dict) -> str:
    """Color the battery's coverage ring by weapon range tier."""
    r = bat.get("range_km", 0)
    if r >= 200:
        return ACCENT_RED
    if r >= 70:
        return ACCENT_AMBER
    if r >= 10:
        return ACCENT_CYAN
    return ACCENT_GREEN


def _battery_popup_html(bat: dict, inventory: Optional[dict] = None) -> str:
    weapon = bat.get("weapon", "?")
    specs = DEFENSE_SYSTEMS.get(weapon, {})
    cost = specs.get("cost", 0)
    inv = (inventory or {}).get(weapon, specs.get("inventory", "?"))
    return (
        f"<div style='font-family: monospace; color: {TEXT_PRIMARY}; min-width: 180px;'>"
        f"<div style='color: {ACCENT_CYAN}; font-weight:700; margin-bottom:4px;'>{bat['name']}</div>"
        f"<div>ID: <b>{bat.get('id','?')}</b></div>"
        f"<div>Weapon: <b>{weapon}</b></div>"
        f"<div>Range: <b>{bat.get('range_km',0)} km</b></div>"
        f"<div>Inventory: <b>{inv}</b></div>"
        f"<div>Cost/shot: <b>${cost:,}</b></div>"
        f"</div>"
    )


def _threat_popup_html(threat: dict) -> str:
    return (
        f"<div style='font-family: monospace; color: {TEXT_PRIMARY};'>"
        f"<div style='color: {ACCENT_RED}; font-weight:700;'>HOSTILE: {threat.get('threat_class','?')}</div>"
        f"<div>ID: {str(threat.get('id',''))[:8]}</div>"
        f"<div>Speed: {threat.get('speed_kmh',0):.0f} km/h</div>"
        f"<div>Alt: {threat.get('altitude_m',0):.0f} m</div>"
        f"<div>Target: {threat.get('target_name','?')}</div>"
        f"</div>"
    )


def _legend_html() -> str:
    return f"""
    <div style="
        position: fixed; bottom: 14px; right: 14px; z-index: 9999;
        background: {BG_PANEL}; backdrop-filter: blur(10px);
        border: 1px solid #1f2937; border-radius: 6px;
        padding: 10px 14px; font-family: 'JetBrains Mono', monospace;
        color: {TEXT_PRIMARY}; font-size: 12px; box-shadow: 0 0 12px rgba(0,255,65,0.15);">
      <div style="font-weight: 700; color: {ACCENT_GREEN}; margin-bottom: 6px;
                  letter-spacing: 1px;">LEGEND</div>
      <div><span style="display:inline-block;width:10px;height:10px;background:{ACCENT_GREEN};
              border-radius:50%;margin-right:6px;"></span>Pakistan border</div>
      <div><span style="display:inline-block;width:10px;height:10px;background:{ACCENT_CYAN};
              border-radius:50%;margin-right:6px;"></span>Defense battery</div>
      <div><span style="display:inline-block;width:10px;height:10px;background:{ACCENT_RED};
              border-radius:50%;margin-right:6px;"></span>Inbound threat</div>
      <div><span style="display:inline-block;width:10px;height:10px;background:{ACCENT_AMBER};
              border-radius:50%;margin-right:6px;"></span>Target</div>
    </div>
    """


# ---------------------------------------------------------------------------
# Map builder
# ---------------------------------------------------------------------------


def build_pakistan_map(
    threats: Optional[list[dict]] = None,
    intercepts: Optional[list[dict]] = None,
    inventory: Optional[dict] = None,
    center: Optional[tuple[float, float]] = None,
    zoom: int = 5,
    show_coverage: bool = True,
    show_batteries: bool = True,
    show_threats: bool = True,
) -> str:
    """Build the dark tactical map and return its full HTML string.

    Parameters
    ----------
    threats : list of threat dicts, each with origin_lat, origin_lng, target_lat,
              target_lng, target_name, threat_class, id (optional but useful).
    intercepts : list of intercept-result dicts with threat_id, success, and an
                 optional intercept_lat/intercept_lng (otherwise drawn at midpoint).
    inventory : current inventory dict for battery popups.
    """
    threats = threats or []
    intercepts = intercepts or []

    if center is None:
        center = (30.5, 70.0)  # roughly geometric centre of Pakistan

    m = folium.Map(
        location=list(center),
        zoom_start=zoom,
        tiles="CartoDB dark_matter",
        control_scale=True,
    )

    # ---- Pakistan border (glowing green) ----
    folium.PolyLine(
        locations=PAKISTAN_BORDER,
        color=ACCENT_GREEN,
        weight=2.5,
        opacity=0.9,
        tooltip="Pakistan border",
    ).add_to(m)
    # Subtle inner glow via a wider, lower-opacity pass.
    folium.PolyLine(
        locations=PAKISTAN_BORDER,
        color=ACCENT_GREEN,
        weight=8,
        opacity=0.15,
    ).add_to(m)

    # ---- Defense batteries + coverage rings ----
    if show_batteries:
        for bat in DEFENSE_BATTERIES:
            color = _bat_color(bat)
            if show_coverage:
                folium.Circle(
                    location=(bat["lat"], bat["lng"]),
                    radius=max(bat.get("range_km", 1), 1) * 1000.0,  # km -> m
                    color=color,
                    weight=1.5,
                    fill=True,
                    fill_opacity=0.06,
                    opacity=0.6,
                ).add_to(m)
            folium.Marker(
                location=(bat["lat"], bat["lng"]),
                popup=folium.Popup(_battery_popup_html(bat, inventory), max_width=260),
                tooltip=bat["name"],
                icon=folium.Icon(color="lightblue", icon="shield", prefix="fa"),
            ).add_to(m)

    # ---- Threats: animated AntPath origin -> target ----
    if show_threats:
        intercept_by_tid = {r.get("threat_id"): r for r in intercepts}
        for t in threats:
            tid = t.get("id")
            origin_lat = t.get("origin_lat")
            origin_lng = t.get("origin_lng")
            target_lat = t.get("target_lat")
            target_lng = t.get("target_lng")
            if None in (origin_lat, origin_lng, target_lat, target_lng):
                continue

            # Marching-ants animated trajectory
            AntPath(
                locations=[(origin_lat, origin_lng), (target_lat, target_lng)],
                color=ACCENT_RED,
                weight=3,
                opacity=0.85,
                delay=600,
                dash_array=[12, 24],
                pulse_color=ACCENT_AMBER,
            ).add_to(m)

            # Origin marker (red dot)
            folium.CircleMarker(
                location=(origin_lat, origin_lng),
                radius=5,
                color=ACCENT_RED,
                fill=True,
                fill_opacity=1.0,
                popup=folium.Popup(
                    f"<div style='font-family: monospace; color:{TEXT_PRIMARY};'>"
                    f"<b style='color:{ACCENT_RED};'>ORIGIN</b><br>"
                    f"{t.get('threat_class','?')}<br>"
                    f"id: {str(tid or '')[:8]}</div>",
                    max_width=200,
                ),
            ).add_to(m)

            # Target marker (gold star icon — folium has 'star' fa icon)
            folium.Marker(
                location=(target_lat, target_lng),
                popup=folium.Popup(_threat_popup_html(t), max_width=260),
                tooltip=t.get("target_name", "Target"),
                icon=folium.Icon(color="orange", icon="star", prefix="fa"),
            ).add_to(m)

            # Outcome marker (intercept or impact)
            ir = intercept_by_tid.get(tid)
            if ir:
                if ir.get("success"):
                    # Green checkmark at midpoint (approx intercept point)
                    mid_lat = (origin_lat + target_lat) / 2
                    mid_lng = (origin_lng + target_lng) / 2
                    folium.Marker(
                        location=(mid_lat, mid_lng),
                        popup=folium.Popup(
                            f"<div style='font-family: monospace; color:{TEXT_PRIMARY};'>"
                            f"<b style='color:{ACCENT_GREEN};'>NEUTRALIZED</b><br>"
                            f"weapon: {ir.get('weapon','?')}<br>"
                            f"kp: {ir.get('kill_probability',0):.2f}<br>"
                            f"cost: ${ir.get('cost',0):,}</div>",
                            max_width=240,
                        ),
                        tooltip="NEUTRALIZED",
                        icon=folium.Icon(color="green", icon="check", prefix="fa"),
                    ).add_to(m)
                else:
                    # Red explosion at target with damage radius
                    folium.Circle(
                        location=(target_lat, target_lng),
                        radius=2500,
                        color=ACCENT_RED,
                        fill=True,
                        fill_opacity=0.25,
                        weight=2,
                        dash_array="5,5",
                        tooltip="Damage radius",
                    ).add_to(m)
                    folium.Marker(
                        location=(target_lat, target_lng),
                        popup=folium.Popup(
                            f"<div style='font-family: monospace; color:{TEXT_PRIMARY};'>"
                            f"<b style='color:{ACCENT_RED};'>IMPACT</b><br>"
                            f"weapon attempted: {ir.get('weapon','?')}<br>"
                            f"kp: {ir.get('kill_probability',0):.2f}</div>",
                            max_width=240,
                        ),
                        tooltip="IMPACT",
                        icon=folium.Icon(color="red", icon="bomb", prefix="fa"),
                    ).add_to(m)

    # ---- Legend overlay ----
    m.get_root().html.add_child(folium.Element(_legend_html()))

    return m.get_root().render()


# Backwards-compat shim for any older code calling the prior signature.
def build_pakistan_map_legacy(city_name: str = "Islamabad") -> str:
    cities = {
        "Peshawar":  (34.0151, 71.5249),
        "Lahore":    (31.5204, 74.3587),
        "Karachi":   (24.8607, 67.0011),
        "Islamabad": (33.6844, 73.0479),
        "Quetta":    (30.1798, 66.9750),
    }
    return build_pakistan_map(center=cities.get(city_name, cities["Islamabad"]), zoom=8)
