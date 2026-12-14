# app/ui/art.py
# Every picture in the app. Most are drawn by hand as SVG (shapes written as text).
# A few spots can show a photo from app/assets/photos/ instead. That folder is not in git,
# because the photos may not be ours to publish; without it the drawings are used.
from base64 import b64encode
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

PHOTOS = Path(__file__).resolve().parents[1] / "assets" / "photos"


@lru_cache(maxsize=None)
def photo(name) -> str | None:
    """Address of a photo, ready for an <img> tag or a CSS background. None if we don't have it."""
    file = PHOTOS / f"{name}.jpg"
    return f"data:image/jpeg;base64,{b64encode(file.read_bytes()).decode()}" if file.exists() else None


def as_url(svg: str) -> str:
    """Turn an SVG into an address an <img> tag or a CSS background can use directly."""
    return "data:image/svg+xml," + quote(svg)


def _svg(width, height, body, fit="xMidYMid slice", left=0):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{left} 0 {width} {height}" '
            f'preserveAspectRatio="{fit}">{body}</svg>')


# The heartbeat line used in the logo, the hero and the welcome screen.
PULSE = "M6 60 H36 L44 44 L54 78 L64 26 L74 68 L81 60 H114"


def logo(animated=False) -> str:
    """A cricket ball with a pulse line across it. Animated = the line draws itself once."""
    motion = """<style>
      .pulse{stroke-dasharray:260;stroke-dashoffset:260;animation:draw 1.5s ease-out .2s forwards}
      @keyframes draw{to{stroke-dashoffset:0}}
      @media (prefers-reduced-motion:reduce){.pulse{animation:none;stroke-dashoffset:0}}
    </style>""" if animated else ""
    return _svg(120, 120, f"""{motion}
      <defs><radialGradient id="b" cx=".35" cy=".3" r=".8">
        <stop offset="0" stop-color="#4FB286"/><stop offset="1" stop-color="#143D2D"/></radialGradient></defs>
      <circle cx="60" cy="60" r="46" fill="url(#b)"/>
      <g fill="none" stroke="#E9EFEB" stroke-opacity=".45" stroke-width="1.6">
        <path d="M32 24 Q50 60 32 96"/><path d="M88 24 Q70 60 88 96"/>
        <path stroke-dasharray="2 5" stroke-width="6" d="M36 24 Q54 60 36 96"/>
        <path stroke-dasharray="2 5" stroke-width="6" d="M84 24 Q66 60 84 96"/></g>
      <path d="{PULSE}" fill="none" stroke="#0A0E0D" stroke-width="9" stroke-linejoin="round" class="pulse"/>
      <path d="{PULSE}" fill="none" stroke="#E3BC54" stroke-width="4" stroke-linecap="round"
            stroke-linejoin="round" class="pulse"/>""", fit="xMidYMid meet")


def _floodlight(x, y, size=1.0) -> str:
    """A tower with a 3 x 4 grid of lamps and a soft glow around it."""
    lamps = "".join(f'<circle cx="{-18 + 12 * c}" cy="{-12 + 12 * r}" r="4" fill="#F4FFF7"/>'
                    for r in range(3) for c in range(4))
    return (f'<g transform="translate({x} {y}) scale({size})"><circle r="150" fill="url(#glow)"/>'
            f'<path d="M-4 22 L-9 210 M4 22 L9 210 M-6 80 L7 110 M6 80 L-7 110 M-7 130 L8 165 M7 130 L-8 165" '
            f'stroke="#2A4A38" stroke-width="2.5" fill="none"/>'
            f'<rect x="-27" y="-21" width="54" height="42" rx="4" fill="#16291F"/>{lamps}</g>')


_GLOW = """<radialGradient id="glow"><stop offset="0" stop-color="#D9FFE6" stop-opacity=".75"/>
  <stop offset=".25" stop-color="#9CCDB5" stop-opacity=".22"/><stop offset="1" stop-color="#4FB286" stop-opacity="0"/>
</radialGradient>"""


def stadium() -> str:
    """Night stadium: sky, floodlights, stands full of dots for the crowd, and the field."""
    # A fixed pattern (not random) so the picture is the same every time.
    crowd = "".join(
        f'<circle cx="{(i * 47) % 1200}" cy="{262 + (i * 29) % 62}" r="1.6" '
        f'fill="{("#9CCDB5", "#E3BC54", "#E9EFEB")[i % 3]}" opacity="{0.25 + (i % 5) * 0.1:.2f}"/>'
        for i in range(330)
    )
    return _svg(1200, 520, f"""<defs>{_GLOW}
      <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#080B0A"/>
        <stop offset="1" stop-color="#12251D"/></linearGradient>
      <linearGradient id="field" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1F5A40"/>
        <stop offset="1" stop-color="#0A0E0D"/></linearGradient></defs>
      <rect width="1200" height="520" fill="url(#sky)"/>
      <path d="M0 250 Q600 200 1200 250 V345 H0 Z" fill="#0D1714"/>{crowd}
      <path d="M0 250 Q600 200 1200 250" fill="none" stroke="#2F5546" stroke-width="3"/>
      <path d="M0 340 Q600 310 1200 340 V520 H0 Z" fill="url(#field)"/>
      <path d="M0 356 Q600 326 1200 356" fill="none" stroke="#E9EFEB" stroke-opacity=".35" stroke-width="2"/>
      <path d="M850 345 L910 345 L965 520 L795 520 Z" fill="#C9B57A" opacity=".28"/>
      {_floodlight(150, 90)}{_floodlight(470, 110, .7)}{_floodlight(790, 110, .7)}{_floodlight(1080, 90)}""")


def minar() -> str:
    """Line drawing of Minar-e-Pakistan for the bottom of the sidebar."""
    return _svg(600, 360, """
      <path d="M-300 330 H0 Q90 285 170 312 T300 282 H600 V360 H-300 Z" fill="#1F5F45" opacity=".28"/>
      <path d="M-300 345 H0 Q110 308 190 332 T300 312 H600 V360 H-300 Z" fill="#4FB286" opacity=".22"/>
      <g fill="none" stroke="#4FB286" stroke-opacity=".55" stroke-width="2" stroke-linejoin="round">
        <path d="M150 34 V58 M143 74 Q143 58 150 56 Q157 58 157 74 Z"/>
        <path d="M138 74 H162 V86 H138 Z M141 86 L136 226 M159 86 L164 226 M150 86 V226"/>
        <path d="M139 120 H161 M138 155 H162 M137 190 H163"/>
        <path d="M136 226 Q128 250 108 268 M164 226 Q172 250 192 268 M145 226 Q141 252 132 268 M155 226 Q159 252 168 268"/>
        <path d="M96 268 H204 V280 H96 Z M78 280 H222 V294 H78 Z M58 294 H242 V310 H58 Z"/></g>""",
                fit="xMidYMax meet", left=-150)


# --- Small pictures for the Explore cards (all 320 x 150) -----------------------------

def _card(body) -> str:
    return _svg(320, 150, f"""<defs>{_GLOW}<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#1F5F45"/><stop offset="1" stop-color="#0E1613"/></linearGradient></defs>
      <rect width="320" height="150" fill="url(#bg)"/>{body}""")


def card_replay() -> str:
    return _card("""<ellipse cx="160" cy="120" rx="190" ry="60" fill="#4FB286" opacity=".25"/>
      <ellipse cx="160" cy="120" rx="130" ry="38" fill="none" stroke="#E9EFEB" stroke-opacity=".3" stroke-width="2"/>
      <circle cx="160" cy="75" r="34" fill="#0A0E0D" fill-opacity=".65" stroke="#4FB286" stroke-width="3"/>
      <path d="M150 58 L178 75 L150 92 Z" fill="#E9EFEB"/>""")


def card_what_if() -> str:
    # One situation, three possible futures.
    return _card("""<g fill="none" stroke-width="4" stroke-linecap="round">
        <path d="M40 78 H130" stroke="#E9EFEB"/><path d="M130 78 Q190 78 270 32" stroke="#4FB286"/>
        <path d="M130 78 H270" stroke="#E3BC54" stroke-dasharray="3 10"/>
        <path d="M130 78 Q190 78 270 124" stroke="#E07070"/></g>
      <circle cx="130" cy="78" r="17" fill="#0A0E0D" stroke="#E9EFEB" stroke-width="3"/>
      <text x="130" y="85" text-anchor="middle" font-family="sans-serif" font-weight="700" font-size="20" fill="#E9EFEB">?</text>
      <circle cx="276" cy="30" r="7" fill="#4FB286"/><circle cx="276" cy="78" r="7" fill="#E3BC54"/>
      <circle cx="276" cy="126" r="7" fill="#E07070"/>""")


def card_turning_points() -> str:
    return _card("""<path d="M0 75 H320" stroke="#E9EFEB" stroke-opacity=".25" stroke-width="2" stroke-dasharray="6 8"/>
      <path d="M20 52 L60 60 L95 44 L130 66 L165 112 L195 104 L225 118 L250 34 L300 26" fill="none"
        stroke="#E3BC54" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>
      <circle cx="250" cy="34" r="15" fill="none" stroke="#E9EFEB" stroke-width="3"/>
      <circle cx="165" cy="112" r="7" fill="#E07070"/>""")


def card_grounds() -> str:
    bars = "".join(f'<rect x="{78 + i * 36}" y="{118 - h}" width="22" height="{h}" rx="4" fill="#4FB286" '
                   f'opacity="{0.95 - i * 0.14:.2f}"/>' for i, h in enumerate((74, 62, 50, 38, 26)))
    return _card(f"""<g transform="translate(40 34) scale(.45)"><circle r="120" fill="url(#glow)"/></g>
      <g transform="translate(284 34) scale(.45)"><circle r="120" fill="url(#glow)"/></g>
      <path d="M20 122 Q160 104 300 122 L286 146 Q160 130 34 146 Z" fill="#0A0E0D" opacity=".6"/>{bars}""")


# --- Line icons for the number cards (24 x 24) ----------------------------------------

_ICONS = {
    "matches": '<path d="M4 20V11M10 20V4M16 20v-7M22 20H2"/>',
    "loss": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    "winner": '<path d="M7 4h10v6a5 5 0 0 1-10 0zM7 6H3c0 4 2 5 4 5M17 6h4c0 4-2 5-4 5M12 15v4M8 20h8"/>',
}


def icon(name) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#7CCBA6" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{_ICONS[name]}</svg>')
