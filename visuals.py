"""Pure functions that return HTML/SVG strings for the AirNest UI.

No Streamlit import here, so everything is unit-testable. All user text is escaped.
"""
from __future__ import annotations

import random
from html import escape
from typing import Dict, List, Sequence, Tuple

from ..core.constants import SENSITIVITY, WHO_PM25_24H

INK = "#14262B"
MIST = "#EEF1F2"
SLATE = "#5A6C73"
CLEAN = "#178F83"

BANDS: List[Tuple[float, str, str]] = [
    (15, "Good", "#178F83"),
    (30, "Fair", "#8DB255"),
    (60, "Poor", "#E8A33D"),
    (120, "Very poor", "#D9622B"),
    (float("inf"), "Severe", "#A93A2B"),
]

KIND_LABEL = {
    "adult": "Adult", "child": "Child", "elder": "Elder",
    "pregnant": "Pregnant", "asthma_copd": "Asthma or COPD",
}
KIND_COLOR = {
    "adult": "#5A6C73", "child": "#E8A33D", "elder": "#7A5C99",
    "pregnant": "#C4577F", "asthma_copd": "#2F6FA8",
}

ROOM_W, ROOM_H = 340, 230


def flat(html: str) -> str:
    """Join lines so Markdown never treats indented HTML as a code block."""
    return " ".join(line.strip() for line in html.splitlines() if line.strip())


def band_index(pm: float) -> int:
    for i, (limit, _, _) in enumerate(BANDS):
        if pm <= limit:
            return i
    return len(BANDS) - 1


def band_color(pm: float) -> str:
    return BANDS[band_index(pm)][2]


def band_name(pm: float) -> str:
    return BANDS[band_index(pm)][1]


def sleeping_corner(stove: Tuple[float, float], door: Tuple[float, float],
                    w: float = ROOM_W, h: float = ROOM_H) -> str:
    """Corner (tl/tr/bl/br) farthest from both the stove and the door."""
    corners = {"tl": (0, 0), "tr": (w, 0), "bl": (0, h), "br": (w, h)}

    def score(pt: Tuple[float, float]) -> float:
        d_stove = ((pt[0] - stove[0]) ** 2 + (pt[1] - stove[1]) ** 2) ** 0.5
        d_door = ((pt[0] - door[0]) ** 2 + (pt[1] - door[1]) ** 2) ** 0.5
        return min(d_stove, d_door)

    return max(corners, key=lambda k: score(corners[k]))


def _scale_pos(pm: float) -> float:
    """Marker position 0-100 on the five-band scale."""
    i = band_index(pm)
    lo = 0.0 if i == 0 else BANDS[i - 1][0]
    hi = BANDS[i][0] if BANDS[i][0] != float("inf") else 240.0
    frac = min(1.0, max(0.0, (pm - lo) / (hi - lo)))
    return round(i * 20 + frac * 20, 1)


def air_scale_html(pm: float) -> str:
    segs = "".join(
        f'<div class="seg" style="background:{c}"><span>{escape(n)}</span></div>'
        for _, n, c in BANDS
    )
    return flat(f"""
    <div class="scale">
      <div class="scale-bar">{segs}</div>
      <div class="scale-pin" style="left:{_scale_pos(pm)}%"><b>{escape(band_name(pm))}</b></div>
    </div>""")


def hero_html() -> str:
    return flat("""
    <div class="hero">
      <h1>The air inside your home, hour by hour.</h1>
      <p>Built for compact homes where people share the same air.
      Choose your location and rooms to see when to open a window, where to sleep,
      and what different budgets can do.</p>
    </div>""")


def _particles(pm: float, color: str, seed: int) -> str:
    rng = random.Random(seed)
    n = int(min(260, pm * 2.4))
    dots = []
    for i in range(n):
        x = rng.uniform(26, ROOM_W + 14)
        y = rng.uniform(26, ROOM_H + 14)
        r = rng.uniform(1.4, 3.2)
        cls = "pm a" if i % 2 else "pm b"
        dots.append(f'<circle class="{cls}" cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" '
                    f'fill="{color}" opacity="0.6"/>')
    return "".join(dots)


def _sleep_origin(corner: str, mat_w: float, mat_h: float) -> Tuple[float, float]:
    pad = 14
    x = 20 + pad if corner in ("tl", "bl") else 20 + ROOM_W - pad - mat_w
    y = 20 + pad if corner in ("tl", "tr") else 20 + ROOM_H - pad - mat_h
    return x, y


def floorplan_svg(pm: float, members: Sequence[Tuple[str, str]], ventilation: str,
                  device: str, fuel: str, caption: str, seed: int = 7) -> str:
    """Top-down room tinted by indoor PM2.5, with stove, door, window, filter, sleepers.

    `members` is a list of (name, kind). Sensitive members are placed first so they
    get the spot closest to the filter.
    """
    color = band_color(pm)
    stove = (ROOM_W - 30, 40)
    door = (60, ROOM_H)
    corner = sleeping_corner(stove, door)

    order = {"asthma_copd": 0, "elder": 1, "pregnant": 2, "child": 3, "adult": 4}
    ranked = sorted(members, key=lambda m: order.get(m[1], 9))
    cols = 4
    rows = max(1, -(-len(ranked) // cols))
    mat_w, mat_h = cols * 26 + 10, rows * 26 + 10
    ox, oy = _sleep_origin(corner, mat_w, mat_h)

    people = []
    for i, (name, kind) in enumerate(ranked):
        cx = ox + 18 + (i % cols) * 26
        cy = oy + 18 + (i // cols) * 26
        initial = escape((name.strip() or "?")[0].upper())
        people.append(
            f'<g><title>{escape(name)} ({escape(KIND_LABEL.get(kind, kind))})</title>'
            f'<circle cx="{cx}" cy="{cy}" r="11" fill="{KIND_COLOR.get(kind, SLATE)}"/>'
            f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" font-size="11" '
            f'font-weight="700" fill="#fff">{initial}</text></g>')

    stove_svg = ""
    if fuel != "none":
        stove_svg = (f'<rect x="{ROOM_W - 40}" y="26" width="52" height="36" rx="6" '
                     f'fill="{INK}"/><text x="{ROOM_W - 14}" y="48" text-anchor="middle" '
                     f'font-size="10" fill="#fff">Stove</text>')

    win_dash = ' stroke-dasharray="6 5"' if ventilation == "windows_sealed" else ""
    window_svg = (f'<line x1="130" y1="20" x2="230" y2="20" stroke="#4A9BD0" '
                  f'stroke-width="7"{win_dash}/>'
                  f'<text x="180" y="12" text-anchor="middle" font-size="10" '
                  f'fill="{SLATE}">Window</text>')
    door_svg = (f'<line x1="40" y1="{20 + ROOM_H}" x2="84" y2="{20 + ROOM_H}" '
                f'stroke="{MIST}" stroke-width="8"/>'
                f'<text x="62" y="{20 + ROOM_H + 16}" text-anchor="middle" '
                f'font-size="10" fill="{SLATE}">Door</text>')

    device_svg = ""
    if device != "none":
        dx = ox + mat_w + 20 if corner in ("tl", "bl") else ox - 20
        dy = oy + 16
        label = "Filter box" if device == "diy_filter_box" else "Purifier"
        device_svg = (f'<rect x="{dx - 12}" y="{dy - 12}" width="24" height="24" rx="5" '
                      f'fill="{CLEAN}"/><text x="{dx}" y="{dy + 24}" text-anchor="middle" '
                      f'font-size="9" fill="{INK}">{label}</text>')

    mat = (f'<rect x="{ox}" y="{oy}" width="{mat_w}" height="{mat_h}" rx="10" '
           f'fill="#fff" opacity="0.8" stroke="{CLEAN}" stroke-width="1.5" '
           f'stroke-dasharray="4 3"/>')
    note_y = oy + mat_h + 14 if corner in ("tl", "tr") else oy - 6
    note = (f'<text x="{ox}" y="{note_y}" font-size="9.5" fill="{CLEAN}" '
            f'font-weight="700">Safest sleeping corner</text>')

    return flat(f"""
    <figure class="room">
      <svg viewBox="0 0 {ROOM_W + 40} {ROOM_H + 40}" role="img"
           aria-label="{escape(caption)}">
        <rect x="20" y="20" width="{ROOM_W}" height="{ROOM_H}" rx="6"
              fill="{color}" fill-opacity="0.16" stroke="{INK}" stroke-width="3"/>
        {_particles(pm, color, seed)}
        {window_svg}{door_svg}{stove_svg}{mat}{''.join(people)}{device_svg}{note}
      </svg>
      <figcaption><b>{escape(caption)}</b>
        <span><i class="dot" style="background:{color}"></i>Estimated indoor air: {band_name(pm)}</span>
      </figcaption>
    </figure>""")


def home_layout_svg(rooms: Sequence[Tuple[str, float]], structure: str,
                    air_quality: float, area_unit: str = "m²") -> str:
    """Schematic room list based on the user's chosen room counts and sizes."""
    columns = 3
    cell_w, cell_h, gap, margin = 190, 82, 12, 18
    rows = max(1, -(-len(rooms) // columns))
    width = margin * 2 + columns * cell_w + (columns - 1) * gap
    height = 86 + rows * cell_h + (rows - 1) * gap + margin
    color = band_color(air_quality)
    tiles = []
    for i, (name, size) in enumerate(rooms):
        col, row = i % columns, i // columns
        x = margin + col * (cell_w + gap)
        y = 78 + row * (cell_h + gap)
        tiles.append(
            f'<g><rect x="{x}" y="{y}" width="{cell_w}" height="{cell_h}" rx="12" '
            f'fill="{color}" fill-opacity="0.14" stroke="{color}" stroke-width="2"/>'
            f'<text x="{x + 14}" y="{y + 32}" fill="{INK}" font-size="15" '
            f'font-weight="700">{escape(name)}</text>'
            f'<text x="{x + 14}" y="{y + 58}" fill="{SLATE}" font-size="13">'
            f'{size:.1f} {escape(area_unit)}</text></g>'
        )
    return flat(f"""
    <div class="home-layout">
      <svg viewBox="0 0 {width} {height}" role="img"
           aria-label="Schematic {escape(structure)} layout with {len(rooms)} selected rooms">
        <text x="{margin}" y="27" fill="{INK}" font-size="16" font-weight="700">
          {escape(structure)} · {len(rooms)} rooms</text>
        <text x="{margin}" y="51" fill="{SLATE}" font-size="13">
          Shared whole-home air estimate: {band_name(air_quality)}</text>
        {''.join(tiles)}
      </svg>
    </div>""")


def member_cards_html(impact: Dict[str, Dict[str, float]],
                      kinds: Dict[str, str]) -> str:
    """One card per person, highest risk first. Bars show sensitivity-weighted risk,
    so an elder or asthma patient looks different from a healthy adult."""
    rows = []
    for name, r in impact.items():
        kind = kinds.get(name, "adult")
        w = SENSITIVITY.get(kind, 1.0)
        rows.append((name, kind, r, r["before"] * w / WHO_PM25_24H,
                     r["after"] * w / WHO_PM25_24H))
    rows.sort(key=lambda t: -t[3])
    top = max((t[3] for t in rows), default=1.0) or 1.0
    cards = []
    for name, kind, r, risk_b, risk_a in rows:
        initial = escape((name.strip() or "?")[0].upper())
        cards.append(f"""
        <div class="pcard">
          <div class="avatar" style="background:{KIND_COLOR.get(kind, SLATE)}">{initial}</div>
          <div class="pbody">
            <div class="pname">{escape(name)}
              <span>{escape(KIND_LABEL.get(kind, kind))}</span></div>
            <div class="bar"><i style="width:{min(100, risk_b / top * 100):.0f}%;background:#E8A33D"></i></div>
            <div class="bar"><i style="width:{min(100, risk_a / top * 100):.0f}%;background:{CLEAN}"></i></div>
            <div class="pnote">Estimated daily exposure: {band_name(r['before'])} to
              {band_name(r['after'])} air.</div>
          </div>
          <div class="pdrop">-{r['reduction_pct']:.0f}%</div>
        </div>""")
    return flat('<div class="pcards">' + "".join(cards) + "</div>")


CSS = """
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@600;800&family=Source+Sans+3:wght@400;600&display=swap');
.stApp{background:#EEF1F2;color:#14262B;font-family:'Source Sans 3',system-ui,sans-serif}
h1,h2,h3{font-family:'Bricolage Grotesque','Source Sans 3',sans-serif;color:#14262B;letter-spacing:-0.01em}
section[data-testid="stSidebar"]{background:#E1E7E8}
.hero{padding:36px 32px;border-radius:18px;margin-bottom:18px;
 background:linear-gradient(120deg,#CFD9DB 0%,#E4DCCB 62%,#EBCF98 100%)}
.hero h1{font-size:clamp(28px,4.4vw,48px);font-weight:800;line-height:1.08;margin:0 0 12px;max-width:16em}
.hero p{font-size:18px;line-height:1.5;max-width:40em;margin:0;color:#1F3A41}
.rooms{display:grid;grid-template-columns:1fr 1fr;gap:20px}
@media(max-width:760px){.rooms{grid-template-columns:1fr}}
.home-layout{background:#fff;border-radius:14px;padding:14px;overflow-x:auto}
.home-layout svg{width:100%;height:auto;display:block;min-width:620px}
figure.room{margin:0;background:#fff;border-radius:14px;padding:14px 14px 10px}
figure.room svg{width:100%;height:auto;display:block}
figure.room figcaption{display:flex;flex-direction:column;gap:2px;padding:6px 4px 2px;font-size:15px}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:8px}
.pm.a{animation:drift 7s ease-in-out infinite alternate}
.pm.b{animation:drift 9s ease-in-out infinite alternate-reverse}
@keyframes drift{from{transform:translate(0,0)}to{transform:translate(7px,-6px)}}
@media(prefers-reduced-motion:reduce){.pm{animation:none!important}}
.scale{position:relative;padding-top:30px;margin:6px 0 22px}
.scale-bar{display:flex;border-radius:10px;overflow:hidden;height:30px}
.scale-bar .seg{flex:1;display:flex;align-items:center;justify-content:center;
 color:#fff;font-size:13px;font-weight:600}
.scale-pin{position:absolute;top:0;transform:translateX(-50%);background:#14262B;color:#fff;
 padding:2px 9px;border-radius:8px;font-size:14px}
.scale-pin:after{content:"";position:absolute;left:50%;bottom:-6px;margin-left:-6px;
 border:6px solid transparent;border-top-color:#14262B;border-bottom:0}
.pcards{display:flex;flex-direction:column;gap:12px}
.pcard{display:flex;align-items:center;gap:14px;background:#fff;border-radius:14px;padding:14px 16px}
.avatar{width:44px;height:44px;border-radius:50%;color:#fff;font-weight:800;font-size:19px;
 display:flex;align-items:center;justify-content:center;flex:none}
.pbody{flex:1;min-width:0}
.pname{font-weight:600;font-size:17px}
.pname span{font-weight:400;color:#5A6C73;margin-left:8px;font-size:14px}
.bar{height:7px;background:#E3E8E9;border-radius:4px;margin-top:6px;overflow:hidden}
.bar i{display:block;height:100%;border-radius:4px}
.pnote{font-size:13px;color:#5A6C73;margin-top:6px}
.pdrop{font-family:'Bricolage Grotesque',sans-serif;font-weight:800;font-size:30px;color:#178F83}
div.stButton>button[kind="primary"]{background:#14262B;border:0;color:#fff;border-radius:12px;
 padding:.6rem 1.6rem;font-weight:600}
div.stButton>button[kind="primary"]:hover{background:#178F83}
div.stButton>button:focus-visible{outline:3px solid #E8A33D;outline-offset:2px}
"""
