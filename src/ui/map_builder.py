"""Folium tactical map builder: dark theme, Pakistan border, defense batteries,
animated AntPath threat trajectories, intercept/impact markers, legend.

Also provides ``animate_threat_path`` which yields a sequence of full-map HTML
strings for slow-motion frame-by-frame trajectory animation in Gradio.
"""

from __future__ import annotations

import math
from typing import Optional

import folium
from folium.plugins import AntPath

from src.core.defense_systems import DEFENSE_SYSTEMS
from src.core.locations import DEFENSE_BATTERIES
from src.core.threat_generator import THREAT_CLASSES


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
        center = (30.3753, 69.3451)  # Pakistan centroid

    m = folium.Map(
        location=list(center),
        zoom_start=zoom,
        tiles="CartoDB dark_matter",
        control_scale=True,
        min_zoom=4,
        max_zoom=10,
        zoom_control=True,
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

    # ---- Auto-frame: tightly fit the engagement when threats are present ----
    if threats:
        lats: list[float] = []
        lngs: list[float] = []
        for t in threats:
            for k_lat, k_lng in (("origin_lat", "origin_lng"), ("target_lat", "target_lng")):
                la = t.get(k_lat)
                ln = t.get(k_lng)
                if la is not None and ln is not None:
                    lats.append(float(la))
                    lngs.append(float(ln))
        if lats and lngs:
            lat_lo, lat_hi = min(lats), max(lats)
            lng_lo, lng_hi = min(lngs), max(lngs)
            pad_lat = max(0.5, 0.30 * (lat_hi - lat_lo))
            pad_lng = max(0.5, 0.30 * (lng_hi - lng_lo))
            m.fit_bounds([[lat_lo - pad_lat, lng_lo - pad_lng],
                          [lat_hi + pad_lat, lng_hi + pad_lng]])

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


# ---------------------------------------------------------------------------
# Geo utilities + slow-mo trajectory animation
# ---------------------------------------------------------------------------


_EARTH_R_KM = 6371.0


def haversine(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in km."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * _EARTH_R_KM * math.asin(math.sqrt(a))


def calculate_bearing(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Initial compass bearing (deg, 0=N, 90=E) from point 1 to point 2."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dl = math.radians(lng2 - lng1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def great_circle_path(
    lat1: float, lng1: float, lat2: float, lng2: float, n: int
) -> list[tuple[float, float]]:
    """Sample ``n`` points along the great-circle arc between two coordinates,
    inclusive of both endpoints."""
    if n <= 1:
        return [(lat1, lng1), (lat2, lng2)]

    p1_lat = math.radians(lat1)
    p1_lng = math.radians(lng1)
    p2_lat = math.radians(lat2)
    p2_lng = math.radians(lng2)

    d_lat = p2_lat - p1_lat
    d_lng = p2_lng - p1_lng
    a = math.sin(d_lat / 2) ** 2 + math.cos(p1_lat) * math.cos(p2_lat) * math.sin(d_lng / 2) ** 2
    c = 2 * math.asin(min(1.0, math.sqrt(a)))
    if c == 0:
        return [(lat1, lng1)] * n

    pts: list[tuple[float, float]] = []
    for i in range(n):
        f = i / (n - 1)
        A = math.sin((1 - f) * c) / math.sin(c)
        B = math.sin(f * c) / math.sin(c)
        x = A * math.cos(p1_lat) * math.cos(p1_lng) + B * math.cos(p2_lat) * math.cos(p2_lng)
        y = A * math.cos(p1_lat) * math.sin(p1_lng) + B * math.cos(p2_lat) * math.sin(p2_lng)
        z = A * math.sin(p1_lat) + B * math.sin(p2_lat)
        lat = math.atan2(z, math.sqrt(x * x + y * y))
        lng = math.atan2(y, x)
        pts.append((math.degrees(lat), math.degrees(lng)))
    return pts


def get_threat_speed(threat_class: str) -> int:
    """Return a representative km/h for the threat class (midpoint of its range)."""
    spec = THREAT_CLASSES.get(threat_class, {})
    rng = spec.get("speed_kmh", (0, 0))
    try:
        return int((rng[0] + rng[1]) / 2)
    except Exception:
        return 0


# ---- Slow-motion animation ------------------------------------------------


def _moving_threat_marker_html(bearing_deg: float) -> str:
    return (
        f"<div style=\"transform: rotate({bearing_deg - 90:.1f}deg); font-size: 26px; "
        f"color: #ff0033; text-shadow: 0 0 10px #ff0033, 0 0 20px #ff0033;\">&#10148;</div>"
    )


def _info_overlay_html(remaining_km: float, eta_sec: float, threat_class: str) -> str:
    speed = get_threat_speed(threat_class)
    return (
        f"<div style=\"background:#0a0e14; color:#00d4ff; border:1px solid #00d4ff; "
        f"padding:6px 8px; font-family:'JetBrains Mono', monospace; font-size:11px; "
        f"box-shadow:0 0 8px rgba(0,212,255,0.3);\">"
        f"<div style=\"color:#ff0033; font-weight:700;\">INCOMING THREAT</div>"
        f"<div>class: {threat_class}</div>"
        f"<div>distance: {remaining_km:.0f} km</div>"
        f"<div>ETA: {eta_sec:.1f} s</div>"
        f"<div>speed: {speed} km/h</div>"
        f"</div>"
    )


def _frame_map(
    origin_lat: float,
    origin_lng: float,
    target_lat: float,
    target_lng: float,
    threat_class: str,
    progress: float,
    path_points: list[tuple[float, float]],
    inventory: Optional[dict] = None,
    total_duration_sec: float = 8.0,
) -> str:
    """Render a single animation frame as a full Folium map HTML string."""
    # Base map (batteries + Pakistan border + auto-fit handled below).
    n = len(path_points)
    cur_idx = max(0, min(n - 1, int(progress * (n - 1))))
    cur_lat, cur_lng = path_points[cur_idx]

    # Build the map but suppress the default "threats" rendering — we'll draw
    # the partial trajectory ourselves so it stays in sync with the animation.
    m = folium.Map(
        location=[(origin_lat + target_lat) / 2, (origin_lng + target_lng) / 2],
        zoom_start=5,
        tiles="CartoDB dark_matter",
        control_scale=True,
        min_zoom=4, max_zoom=10, zoom_control=True,
    )

    # Pakistan border (same passes as build_pakistan_map for consistency).
    folium.PolyLine(locations=PAKISTAN_BORDER, color=ACCENT_GREEN,
                    weight=2.5, opacity=0.9).add_to(m)
    folium.PolyLine(locations=PAKISTAN_BORDER, color=ACCENT_GREEN,
                    weight=8, opacity=0.15).add_to(m)

    # Defense batteries + coverage rings (lightweight; just markers).
    for bat in DEFENSE_BATTERIES:
        color = _bat_color(bat)
        folium.Circle(
            location=(bat["lat"], bat["lng"]),
            radius=max(bat.get("range_km", 1), 1) * 1000.0,
            color=color, weight=1.0, fill=True,
            fill_opacity=0.05, opacity=0.4,
        ).add_to(m)
        folium.Marker(
            location=(bat["lat"], bat["lng"]),
            tooltip=bat["name"],
            icon=folium.Icon(color="lightblue", icon="shield", prefix="fa"),
        ).add_to(m)

    # Origin marker (red dot)
    folium.CircleMarker(
        location=(origin_lat, origin_lng),
        radius=5, color=ACCENT_RED, fill=True, fill_opacity=1.0,
        tooltip="Origin",
    ).add_to(m)

    # Target marker (gold star)
    folium.Marker(
        location=(target_lat, target_lng),
        tooltip="Target",
        icon=folium.Icon(color="orange", icon="star", prefix="fa"),
    ).add_to(m)

    # Completed path (solid red, dashed)
    completed = path_points[: cur_idx + 1]
    if len(completed) > 1:
        folium.PolyLine(
            locations=completed,
            color=ACCENT_RED, weight=3, opacity=0.9,
            dash_array="10,5",
        ).add_to(m)

    # Remaining preview (faint, dotted)
    remaining = path_points[cur_idx:]
    if len(remaining) > 1:
        folium.PolyLine(
            locations=remaining,
            color="#ff6666", weight=1, opacity=0.3,
            dash_array="3,8",
        ).add_to(m)

    # Live missile arrow at current position (DivIcon, rotated by bearing)
    bearing = calculate_bearing(cur_lat, cur_lng, target_lat, target_lng)
    folium.Marker(
        location=(cur_lat, cur_lng),
        icon=folium.DivIcon(
            icon_size=(40, 40),
            icon_anchor=(20, 20),
            html=_moving_threat_marker_html(bearing),
        ),
    ).add_to(m)

    # Info overlay anchored slightly off the missile so it doesn't overlap
    remaining_km = haversine(cur_lat, cur_lng, target_lat, target_lng)
    eta_sec = max(0.0, (1.0 - progress) * total_duration_sec)
    info_lat = cur_lat + 0.4
    info_lng = cur_lng + 0.4
    folium.Marker(
        location=(info_lat, info_lng),
        icon=folium.DivIcon(
            icon_size=(180, 80),
            html=_info_overlay_html(remaining_km, eta_sec, threat_class),
        ),
    ).add_to(m)

    # Legend
    m.get_root().html.add_child(folium.Element(_legend_html()))

    # Smart zoom: keep both endpoints in view.
    lats = [origin_lat, target_lat]
    lngs = [origin_lng, target_lng]
    pad_lat = max(0.5, 0.30 * (max(lats) - min(lats)))
    pad_lng = max(0.5, 0.30 * (max(lngs) - min(lngs)))
    m.fit_bounds([[min(lats) - pad_lat, min(lngs) - pad_lng],
                  [max(lats) + pad_lat, max(lngs) + pad_lng]])

    return m.get_root().render()


def animate_threat_path(
    origin_lat: float,
    origin_lng: float,
    target_lat: float,
    target_lng: float,
    threat_class: str,
    total_duration_sec: float = 8.0,
    n_frames: int = 20,
    inventory: Optional[dict] = None,
) -> list[str]:
    """Build a list of full-map HTML strings, one per animation frame.

    The caller is expected to yield these into a Gradio component on a timer
    (~ ``total_duration_sec / n_frames`` seconds between frames).
    """
    n_frames = max(2, int(n_frames))
    path = great_circle_path(origin_lat, origin_lng, target_lat, target_lng, n_frames)
    frames: list[str] = []
    for i in range(n_frames):
        progress = i / (n_frames - 1)
        frames.append(
            _frame_map(
                origin_lat, origin_lng, target_lat, target_lng, threat_class,
                progress, path, inventory=inventory,
                total_duration_sec=total_duration_sec,
            )
        )
    return frames
