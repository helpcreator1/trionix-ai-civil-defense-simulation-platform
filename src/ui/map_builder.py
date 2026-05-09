"""Folium tactical map builder: dark theme, Pakistan border, defense batteries,
animated AntPath threat trajectories, intercept/impact markers, legend.

Also provides ``animate_threat_path`` (legacy Folium frames) and
``build_client_trajectory_map_html`` for a single Leaflet iframe with
client-side RAF animation and zoom-aware arrows.
"""

from __future__ import annotations

import json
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
# Simplified Pakistan border (clockwise, Natural Earth-style coordinates).
# ---------------------------------------------------------------------------

PAKISTAN_BORDER: list[tuple[float, float]] = [
    (37.133031, 75.158028), (36.666806, 75.896897),
    (35.898403, 76.192848), (35.494010, 77.837451),
    (34.653544, 76.871722), (34.504923, 75.757061),
    (34.748887, 74.240203), (34.317699, 73.749948),
    (33.441473, 74.104294), (32.764900, 74.451559),
    (32.271105, 75.258642), (31.692639, 74.405929),
    (30.979815, 74.421380), (29.976413, 73.450638),
    (28.961592, 72.823752), (27.913180, 71.777666),
    (27.989196, 70.616496), (26.940966, 69.514393),
    (26.491872, 70.168927), (25.722229, 70.282873),
    (25.215102, 70.844699), (24.356524, 71.043240),
    (24.359134, 68.842599), (23.691965, 68.176645),
    (23.944844, 67.443667), (24.663611, 67.145442),
    (25.425141, 66.372828), (25.237039, 64.530408),
    (25.218409, 62.905701), (25.078237, 61.497363),
    (26.239975, 61.874187), (26.756532, 63.316632),
    (27.217047, 63.233898), (27.378923, 62.755426),
    (28.259645, 62.727830), (28.699334, 61.771868),
    (29.303276, 61.369309), (29.829239, 60.874248),
    (29.318572, 62.549857), (29.468331, 63.550261),
    (29.340819, 64.148002), (29.560031, 64.350419),
    (29.472181, 65.046862), (29.887943, 66.346473),
    (30.738899, 66.381458), (31.304911, 66.938891),
    (31.303154, 67.683394), (31.582930, 67.792689),
    (31.713310, 68.556932), (31.620189, 68.926677),
    (31.901412, 69.317764), (32.501944, 69.262522),
    (33.105499, 69.687147), (33.358533, 70.323594),
    (34.020120, 69.930543), (33.988856, 70.881803),
    (34.348911, 71.156773), (34.733126, 71.115019),
    (35.153203, 71.613076), (35.650563, 71.498768),
    (36.074388, 71.262348), (36.509942, 71.846292),
    (36.720007, 72.920025), (36.836176, 74.067552),
    (37.020841, 74.575893), (37.133031, 75.158028),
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
              border-radius:50%;margin-right:6px;"></span>Defender vector</div>
      <div><span style="display:inline-block;width:10px;height:10px;background:{ACCENT_RED};
              border-radius:50%;margin-right:6px;"></span>Attacker vector</div>
      <div><span style="display:inline-block;width:10px;height:10px;background:{ACCENT_AMBER};
              border-radius:50%;margin-right:6px;"></span>Target</div>
    </div>
    """


def _arrow_marker_html(color: str, bearing_deg: float, label: str, size: int = 32) -> str:
    """Return a rotated arrow DivIcon. Bearing 0=N, 90=E."""
    return (
        f"<div style=\"transform: rotate({bearing_deg - 90:.1f}deg); "
        f"font-size:{size}px; line-height:{size}px; color:{color}; "
        f"text-shadow:0 0 10px {color}, 0 0 22px {color};\">"
        f"&#10148;"
        f"<span style=\"position:absolute; left:34px; top:8px; font-size:10px; "
        f"font-family:'JetBrains Mono',monospace; color:{color}; "
        f"white-space:nowrap; text-shadow:0 0 8px #000;\">{label}</span>"
        f"</div>"
    )


def _nearest_battery_to(lat: float, lng: float) -> dict:
    """Pick the defense battery closest to a target point."""
    return min(
        DEFENSE_BATTERIES,
        key=lambda b: haversine(lat, lng, float(b["lat"]), float(b["lng"])),
    )


def _battery_for_weapon_name(weapon: str | None, target_lat: float, target_lng: float) -> dict:
    if weapon:
        for bat in DEFENSE_BATTERIES:
            if bat.get("weapon") == weapon:
                return bat
    return _nearest_battery_to(target_lat, target_lng)


def _draw_attack_defense_vectors(
    m: folium.Map,
    origin_lat: float,
    origin_lng: float,
    target_lat: float,
    target_lng: float,
    threat_class: str,
    threat_id: str | None = None,
    intercept: Optional[dict] = None,
) -> None:
    """Draw exactly one red attacker vector and one blue defender vector."""
    mid_lat = (origin_lat + target_lat) / 2
    mid_lng = (origin_lng + target_lng) / 2
    weapon = (intercept or {}).get("weapon")
    bat = _battery_for_weapon_name(weapon, target_lat, target_lng)

    attacker_bearing = calculate_bearing(origin_lat, origin_lng, target_lat, target_lng)
    defender_bearing = calculate_bearing(bat["lat"], bat["lng"], mid_lat, mid_lng)

    folium.PolyLine(
        locations=[(origin_lat, origin_lng), (target_lat, target_lng)],
        color=ACCENT_RED,
        weight=4,
        opacity=0.9,
        dash_array="10,6",
        tooltip="Attacker path",
    ).add_to(m)
    folium.Marker(
        location=(mid_lat, mid_lng),
        icon=folium.DivIcon(
            icon_size=(120, 44),
            icon_anchor=(20, 20),
            html=_arrow_marker_html(ACCENT_RED, attacker_bearing, "ATTACKER"),
        ),
    ).add_to(m)
    folium.CircleMarker(
        location=(origin_lat, origin_lng),
        radius=7,
        color=ACCENT_RED,
        weight=2,
        fill=True,
        fill_opacity=0.9,
        tooltip=f"Attacker origin: {threat_class}",
    ).add_to(m)

    folium.PolyLine(
        locations=[(bat["lat"], bat["lng"]), (mid_lat, mid_lng)],
        color=ACCENT_CYAN,
        weight=4,
        opacity=0.9,
        dash_array="8,5",
        tooltip="Defender path",
    ).add_to(m)
    folium.Marker(
        location=(bat["lat"], bat["lng"]),
        icon=folium.DivIcon(
            icon_size=(180, 42),
            icon_anchor=(18, 18),
            html=(
                f"<div style=\"font-size:22px;color:{ACCENT_CYAN};"
                f"text-shadow:0 0 10px {ACCENT_CYAN};\">&#9679;"
                f"<span style=\"font-size:10px;margin-left:6px;white-space:nowrap;\">DEFENDER</span>"
                f"</div>"
            ),
        ),
    ).add_to(m)
    folium.Marker(
        location=((bat["lat"] + mid_lat) / 2, (bat["lng"] + mid_lng) / 2),
        icon=folium.DivIcon(
            icon_size=(120, 44),
            icon_anchor=(20, 20),
            html=_arrow_marker_html(ACCENT_CYAN, defender_bearing, "DEFENDER"),
        ),
    ).add_to(m)

    folium.Marker(
        location=(target_lat, target_lng),
        tooltip="Target",
        icon=folium.Icon(color="orange", icon="star", prefix="fa"),
    ).add_to(m)

    if intercept:
        if intercept.get("success"):
            folium.Marker(
                location=(mid_lat, mid_lng),
                tooltip="NEUTRALIZED",
                icon=folium.Icon(color="green", icon="check", prefix="fa"),
            ).add_to(m)
        else:
            folium.Marker(
                location=(target_lat, target_lng),
                tooltip="IMPACT",
                icon=folium.Icon(color="red", icon="bomb", prefix="fa"),
            ).add_to(m)


# ---------------------------------------------------------------------------
# Map builder
# ---------------------------------------------------------------------------


def build_pakistan_map(
    threats: Optional[list[dict]] = None,
    intercepts: Optional[list[dict]] = None,
    inventory: Optional[dict] = None,
    center: Optional[tuple[float, float]] = None,
    zoom: int = 5,
    show_coverage: bool = False,
    show_batteries: bool = False,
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

    # ---- Threats: one red attacker vector + one blue defender vector ----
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
            _draw_attack_defense_vectors(
                m,
                float(origin_lat), float(origin_lng),
                float(target_lat), float(target_lng),
                t.get("threat_class", "threat"),
                str(tid) if tid else None,
                intercept_by_tid.get(tid),
            )
            continue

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


# Real time-to-target is compressed for the Leaflet player so cross-country
# flights stay watchable (roughly ``real_seconds / DEFAULT_TRAJECTORY_TIME_COMPRESS``).
DEFAULT_TRAJECTORY_TIME_COMPRESS = 96.0


def trajectory_animation_duration_ms(
    origin_lat: float,
    origin_lng: float,
    target_lat: float,
    target_lng: float,
    speed_kmh: float,
    *,
    time_compress: float = DEFAULT_TRAJECTORY_TIME_COMPRESS,
    min_ms: int = 26_000,
    max_ms: int = 600_000,
) -> tuple[int, float]:
    """Return ``(animation_duration_ms, real_eta_minutes)`` from great-circle distance."""
    dist_km = haversine(origin_lat, origin_lng, target_lat, target_lng)
    v = max(45.0, float(speed_kmh))
    real_sec = (dist_km / v) * 3600.0
    real_eta_min = real_sec / 60.0
    tc = max(12.0, float(time_compress))
    anim_ms = int((real_sec / tc) * 1000.0)
    return max(min_ms, min(max_ms, anim_ms)), real_eta_min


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


def _info_overlay_fixed_element(
    remaining_km: float, eta_sec: float, threat_class: str
) -> folium.Element:
    """Screen-fixed HUD so the map bbox never shifts as telemetry updates."""
    inner = _info_overlay_html(remaining_km, eta_sec, threat_class)
    html = (
        f"<div style=\"position:fixed;top:72px;left:16px;z-index:10050;pointer-events:none;\">"
        f"{inner}</div>"
    )
    return folium.Element(html)


def _static_viewport_for_engagement(
    origin_lat: float,
    origin_lng: float,
    target_lat: float,
    target_lng: float,
) -> tuple[tuple[float, float], int]:
    """One center + zoom for the whole trajectory animation (no per-frame refit)."""
    defender = _nearest_battery_to(target_lat, target_lng)
    lats = [origin_lat, target_lat, float(defender["lat"])]
    lngs = [origin_lng, target_lng, float(defender["lng"])]
    lat_span_raw = max(lats) - min(lats)
    lng_span_raw = max(lngs) - min(lngs)
    pad_lat = max(0.35, 0.28 * lat_span_raw)
    pad_lng = max(0.35, 0.28 * lng_span_raw)
    lat_lo, lat_hi = min(lats) - pad_lat, max(lats) + pad_lat
    lng_lo, lng_hi = min(lngs) - pad_lng, max(lngs) + pad_lng
    center = ((lat_lo + lat_hi) / 2.0, (lng_lo + lng_hi) / 2.0)
    lat_span = lat_hi - lat_lo
    lng_span = lng_hi - lng_lo
    mid_lat = math.radians(center[0])
    cos_lat = abs(math.cos(mid_lat)) or 1e-6
    eff = max(lat_span, lng_span * cos_lat)
    if eff > 20:
        z = 4
    elif eff > 12:
        z = 5
    elif eff > 7:
        z = 6
    elif eff > 3.5:
        z = 7
    else:
        z = 8
    return center, z


def _frame_map(
    origin_lat: float,
    origin_lng: float,
    target_lat: float,
    target_lng: float,
    threat_class: str,
    progress: float,
    path_points: list[tuple[float, float]],
    map_center: tuple[float, float],
    map_zoom: int,
    inventory: Optional[dict] = None,
    total_duration_sec: float = 8.0,
) -> str:
    """Render a single animation frame as a full Folium map HTML string."""
    n = len(path_points)
    cur_idx = max(0, min(n - 1, int(progress * (n - 1))))
    cur_lat, cur_lng = path_points[cur_idx]

    # Fixed center/zoom every frame — avoids fit_bounds jitter and full map jumps.
    m = folium.Map(
        location=[map_center[0], map_center[1]],
        zoom_start=int(map_zoom),
        tiles="CartoDB dark_matter",
        control_scale=True,
        min_zoom=4,
        max_zoom=10,
        zoom_control=True,
    )

    # Pakistan border (same passes as build_pakistan_map for consistency).
    folium.PolyLine(locations=PAKISTAN_BORDER, color=ACCENT_GREEN,
                    weight=2.5, opacity=0.9).add_to(m)
    folium.PolyLine(locations=PAKISTAN_BORDER, color=ACCENT_GREEN,
                    weight=8, opacity=0.15).add_to(m)

    # Pick one defender so the engagement reads clearly on stage.
    defender = _nearest_battery_to(target_lat, target_lng)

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

    # Defender path: one blue interceptor arrow from the selected battery to
    # the midcourse intercept point.
    intercept_idx = max(0, min(n - 1, int(0.60 * (n - 1))))
    intercept_lat, intercept_lng = path_points[intercept_idx]
    defender_path = great_circle_path(
        defender["lat"], defender["lng"], intercept_lat, intercept_lng, n,
    )
    defender_progress = max(0.0, min(1.0, (progress - 0.15) / 0.65))
    defender_idx = max(0, min(n - 1, int(defender_progress * (n - 1))))
    defender_cur_lat, defender_cur_lng = defender_path[defender_idx]
    defender_completed = defender_path[: defender_idx + 1]
    if len(defender_completed) > 1:
        folium.PolyLine(
            locations=defender_completed,
            color=ACCENT_CYAN,
            weight=3,
            opacity=0.9,
            dash_array="8,5",
        ).add_to(m)
    folium.CircleMarker(
        location=(defender["lat"], defender["lng"]),
        radius=6,
        color=ACCENT_CYAN,
        fill=True,
        fill_opacity=0.9,
        tooltip="Defender battery",
    ).add_to(m)
    defender_bearing = calculate_bearing(
        defender_cur_lat, defender_cur_lng, intercept_lat, intercept_lng,
    )
    folium.Marker(
        location=(defender_cur_lat, defender_cur_lng),
        icon=folium.DivIcon(
            icon_size=(110, 42),
            icon_anchor=(20, 20),
            html=_arrow_marker_html(ACCENT_CYAN, defender_bearing, "DEFENDER", size=26),
        ),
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
            icon_size=(120, 44),
            icon_anchor=(20, 20),
            html=_arrow_marker_html(ACCENT_RED, bearing, "ATTACKER", size=30),
        ),
    ).add_to(m)

    remaining_km = haversine(cur_lat, cur_lng, target_lat, target_lng)
    eta_sec = max(0.0, (1.0 - progress) * total_duration_sec)

    # Legend + fixed HUD (not geo-located — keeps the Leaflet view stable).
    m.get_root().html.add_child(folium.Element(_legend_html()))
    m.get_root().html.add_child(
        _info_overlay_fixed_element(remaining_km, eta_sec, threat_class)
    )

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
    center, zoom = _static_viewport_for_engagement(
        origin_lat, origin_lng, target_lat, target_lng
    )
    frames: list[str] = []
    for i in range(n_frames):
        progress = i / (n_frames - 1)
        frames.append(
            _frame_map(
                origin_lat,
                origin_lng,
                target_lat,
                target_lng,
                threat_class,
                progress,
                path,
                center,
                zoom,
                inventory=inventory,
                total_duration_sec=total_duration_sec,
            )
        )
    return frames


def build_client_trajectory_map_html(
    origin_lat: float,
    origin_lng: float,
    target_lat: float,
    target_lng: float,
    threat_class: str,
    threat_id: str = "",
    *,
    path_resolution: int = 192,
    speed_kmh: float | None = None,
    duration_ms: int | None = None,
    time_compress: float = DEFAULT_TRAJECTORY_TIME_COMPRESS,
    inventory: Optional[dict] = None,
) -> str:
    """Standalone Leaflet map: one iframe, client RAF animation (no Gradio re-yields).

    Animation length follows ``distance / speed`` (time-compressed vs real ETA). Lines
    track the basemap on zoom; arrow glyph scales with zoom level. Listens for
    ``postMessage`` commands ``{action: 'aegis_trajectory_outcome', ...}``.
    """
    del inventory  # reserved — battery rings use static DEFENSE_BATTERIES
    spd = float(speed_kmh) if speed_kmh is not None else float(get_threat_speed(threat_class))
    if duration_ms is None:
        duration_ms, real_eta_min = trajectory_animation_duration_ms(
            origin_lat,
            origin_lng,
            target_lat,
            target_lng,
            spd,
            time_compress=time_compress,
        )
    else:
        dist_km = haversine(origin_lat, origin_lng, target_lat, target_lng)
        v = max(45.0, spd)
        real_eta_min = ((dist_km / v) * 3600.0) / 60.0
    path = great_circle_path(origin_lat, origin_lng, target_lat, target_lng, path_resolution)
    (cen_lat, cen_lng), zoom = _static_viewport_for_engagement(
        origin_lat, origin_lng, target_lat, target_lng,
    )
    path_json = json.dumps([[float(a), float(b)] for a, b in path])
    border_json = json.dumps([[float(a), float(b)] for a, b in PAKISTAN_BORDER])
    bats = []
    for b in DEFENSE_BATTERIES:
        bats.append({
            "lat": float(b["lat"]),
            "lng": float(b["lng"]),
            "name": str(b.get("name", b.get("id", ""))),
            "range_km": float(b.get("range_km", 80)),
        })
    batteries_json = json.dumps(bats)
    tid_js = json.dumps(str(threat_id or ""))
    cls_js = json.dumps(str(threat_class or "?"))
    hud_meta = (
        f"nominal {spd:.0f} km/h · real ETA ≈ {real_eta_min:.1f} min "
        f"(playback ~{time_compress:.0f}× faster than real time)"
    )
    hud_meta_js = json.dumps(hud_meta)

    # templating without f-string brace conflicts
    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<style>
html,body{margin:0;padding:0;height:100%;background:#0a0e14;overflow:hidden;}
#map{height:100%;width:100%;background:#0a0e14;}
.aegis-hud{
  position:fixed;z-index:800;top:10px;left:50%;transform:translateX(-50%);
  font:11px 'JetBrains Mono',ui-monospace,monospace;color:#00d4ff;
  background:rgba(10,14,20,0.92);border:1px solid #00d4ff88;padding:8px 12px;border-radius:4px;
  pointer-events:none;white-space:normal;max-width:min(520px,92vw);text-align:center;line-height:1.35;
}
.aegis-toast{
  position:fixed;z-index:900;bottom:18px;left:50%;transform:translateX(-50%);
  font:13px Orbitron,system-ui,sans-serif;padding:12px 22px;border-radius:4px;display:none;
  letter-spacing:1px;text-align:center;
}
.aegis-toast.show{display:block;animation:aegisPop .45s ease-out;}
.aegis-toast.ok{color:#0f0;border:2px solid #00ff41;background:rgba(0,40,20,0.95);text-shadow:0 0 12px #0f0;}
.aegis-toast.bad{color:#ff3355;border:2px solid #ff0033;background:rgba(40,0,12,0.95);}
@keyframes aegisPop{from{opacity:0;transform:translateX(-50%) scale(.92);}to{opacity:1;transform:translateX(-50%) scale(1);}}
.leaflet-div-icon.aegis-tip{border:none;background:transparent;}
.aegis-missile-inner{
  font-size:26px;color:#ff0033;text-shadow:0 0 12px #ff0033;
  transform-origin:center center;line-height:1;
}
</style></head><body>
<div id="map"></div>
<div class="aegis-hud" id="hud"><div id="hLine1">INCOMING · <span id="hClass"></span> · <span id="hDist">—</span></div>
<div id="hMeta" style="font-size:10px;color:#8ecfff;margin-top:6px;opacity:.92"></div></div>
<div class="aegis-toast ok" id="toastOk">MISSILE INTERCEPTED</div>
<div class="aegis-toast bad" id="toastBad">TARGET IMPACT — defensive window missed</div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
(function(){
const PATH = """ + path_json + """;
const CENTER = [""" + str(cen_lat) + """, """ + str(cen_lng) + """];
const ZOOM = """ + str(int(zoom)) + """;
const TGT = [""" + str(target_lat) + """, """ + str(target_lng) + """];
const DURATION = """ + str(int(duration_ms)) + """;
const BORDER = """ + border_json + """;
const BATS = """ + batteries_json + """;
const THREAT_ID =  """ + tid_js + """;
const THREAT_CLASS = """ + cls_js + """;
const HUDMETA = """ + hud_meta_js + """;

function haversineKm(a,b){
  const R=6371, p1=Math.PI*a[0]/180, p2=Math.PI*b[0]/180;
  const dP=Math.PI*(b[0]-a[0])/180, dL=Math.PI*(b[1]-a[1])/180;
  const x=Math.sin(dP/2)**2+Math.cos(p1)*Math.cos(p2)*Math.sin(dL/2)**2;
  return 2*R*Math.asin(Math.min(1,Math.sqrt(x)));
}
function bearing(a,b){
  const y=Math.sin((b[1]-a[1])*Math.PI/180)*Math.cos(b[0]*Math.PI/180);
  const x=Math.cos(a[0]*Math.PI/180)*Math.sin(b[0]*Math.PI/180)-
    Math.sin(a[0]*Math.PI/180)*Math.cos(b[0]*Math.PI/180)*Math.cos((b[1]-a[1])*Math.PI/180);
  return (Math.atan2(y,x)*180/Math.PI+360)%360;
}
function posAlongPath(t){
  if(!PATH.length)return [0,0];
  t=Math.max(0,Math.min(1,t));
  const n=PATH.length;
  if(n===1)return PATH[0];
  const f=t*(n-1), i=Math.floor(f), u=f-i;
  const p0=PATH[i], p1=PATH[Math.min(n-1,i+1)];
  return [p0[0]+(p1[0]-p0[0])*u, p0[1]+(p1[1]-p0[1])*u];
}
const map=L.map('map',{zoomControl:true,attributionControl:true}).setView(CENTER,ZOOM);
L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',{
  attribution:'&copy; OpenStreetMap &copy; CARTO',subdomains:'abcd',maxZoom:20,
}).addTo(map);
if(BORDER&&BORDER.length>1){
  L.polyline(BORDER.map(([a,b])=>[a,b]),{color:'#00ff41',weight:2,opacity:0.55}).addTo(map);
}
BATS.forEach(b=>{
  L.circle([b.lat,b.lng],{
    radius:(b.range_km||80)*1000,color:'#00d4ff',fill:false,weight:1,opacity:0.35,
  }).addTo(map);
  L.circleMarker([b.lat,b.lng],{radius:4,color:'#00d4ff',fillOpacity:0.9}).addTo(map);
});
const fullLine=L.polyline(PATH.map(([a,b])=>[a,b]),{color:'#663333',weight:2,opacity:0.35,
  dashArray:'6 10'}).addTo(map);
let trail=L.polyline([],{color:'#ff0033',weight:3,opacity:0.92}).addTo(map);
const tip=document.createElement('div');
tip.className='aegis-missile-inner';
tip.innerHTML='&#10148;';
const marker=L.marker(PATH[0],{
  icon:L.divIcon({className:'aegis-tip',html:tip,iconSize:[36,36],iconAnchor:[18,18]}),
}).addTo(map);
let hitPulse=null;
function zoomScale(){
  const z=map.getZoom();
  return Math.max(0.48,Math.min(2.5,Math.pow(1.18,z-5.6)));
}
function applyZoomToArrow(){
  const sc=zoomScale();
  const br=marker._bearing!=null?marker._bearing:0;
  tip.style.transform='rotate('+(br-90)+'deg) scale('+sc+')';
}
map.on('zoom zoomend', applyZoomToArrow);

let raf=0, t0=0, running=false, intercepted=false, finished=false;
function showToast(el){ el.classList.add('show'); }
function stopAll(){
  running=false;
  if(raf)cancelAnimationFrame(raf);
  raf=0;
}
function onIntercept(){
  if(intercepted||finished)return;
  intercepted=true; finished=true; stopAll();
  const tHit=0.58;
  const p=posAlongPath(tHit);
  marker.setLatLng(p);
  trail.setLatLngs(PATH.slice(0,Math.max(2,Math.floor(tHit*(PATH.length-1)))).map(x=>[x[0],x[1]]));
  fullLine.setStyle({opacity:0.15});
  L.polyline([[p[0],p[1]],[TGT[0],TGT[1]]],{color:'#00d4ff',weight:2,dashArray:'4 6',opacity:0.85}).addTo(map);
  document.getElementById('toastOk').classList.add('show');
  document.getElementById('hLine1').innerHTML='<span style="color:#00ff41;font-weight:700">INTERCEPT CONFIRMED</span>';
  document.getElementById('hMeta').textContent=HUDMETA;
  map.once('click',()=>{}); // keep map live
}
function runImpactGlow(){
  if(hitPulse)return;
  let step=0;
  const mk=L.circleMarker(TGT,{radius:3,color:'#ff0033',fillColor:'#ff2200',fillOpacity:0.15,weight:1}).addTo(map);
  hitPulse=setInterval(()=>{
    step++;
    const r=3+step*22/40, op=0.08+step*0.018;
    mk.setRadius(r); mk.setStyle({fillOpacity:Math.min(0.85,op)});
    if(step>=40){clearInterval(hitPulse); hitPulse=null;}
  },48);
  showToast(document.getElementById('toastBad'));
}
function tick(ts){
  if(!running||intercepted)return;
  if(!t0)t0=ts;
  let u=(ts-t0)/DURATION;
  if(u>=1){
    u=1; running=false; finished=true;
    if(!intercepted)runImpactGlow();
    trail.setLatLngs(PATH.map(x=>[x[0],x[1]]));
    marker.setLatLng(TGT);
    return;
  }
  const p=posAlongPath(u);
  marker.setLatLng(p);
  const br=bearing(p,TGT);
  marker._bearing=br;
  applyZoomToArrow();
  const cut=Math.max(1,Math.ceil(u*(PATH.length-1))+1);
  trail.setLatLngs(PATH.slice(0,cut).map(x=>[x[0],x[1]]));
  const rem=haversineKm(p,TGT);
  document.getElementById('hDist').textContent=rem.toFixed(0)+' km to target';
  document.getElementById('hClass').textContent=THREAT_CLASS;
  document.getElementById('hMeta').textContent=HUDMETA;
  raf=requestAnimationFrame(tick);
}
function go(){ running=true; t0=0; raf=requestAnimationFrame(tick); document.getElementById('hMeta').textContent=HUDMETA; }

window.addEventListener('message',(e)=>{
  const d=e.data;
  if(!d||typeof d!=='object')return;
  if(d.action!=='aegis_trajectory_outcome')return;
  const p=d.payload||{};
  if(THREAT_ID&&p.threat_id&&p.threat_id!==THREAT_ID)return;
  const out=(p.outcome||'').toLowerCase();
  if(out==='intercept'||out==='success')onIntercept();
  else if(out==='impact'||out==='leak'||out==='miss'){ intercepted=false; finished=true; stopAll(); runImpactGlow(); }
});

document.getElementById('hClass').textContent=THREAT_CLASS;
go();
})();
</script>
</body></html>"""
