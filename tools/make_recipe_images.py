# -*- coding: utf-8 -*-
"""Generate one illustration per recipe for the Use It Soon cards.

Flat SVG rather than photographs, on purpose:

  * it renders with no internet connection, which matters when the app
    is being demonstrated on someone else's network;
  * there is no licensing question about where a photograph came from;
  * the colours come from the app's own palette, so fifteen cards look
    like one product rather than fifteen stock photos.

Each recipe gets a shape that matches how the dish is actually served
(a bowl, a pan, a sandwich) and its own colour, so no two cards on
screen look the same.

Run from the project root:  python make_recipe_images.py
"""

import io
import os
import re

OUT = os.path.join("app", "static", "images", "recipes")

# The app's palette, so the illustrations belong to the same product.
CREAM = "#faf7f0"
SAGE_SOFT = "#d8f3dc"
FOREST = "#2d6a4f"
CRUST = "#e0b877"
CRUST_DARK = "#c99a52"


def shade(hex_colour: str, factor: float) -> str:
    """Lighten (factor > 1) or darken (factor < 1) a hex colour."""
    r = int(hex_colour[1:3], 16)
    g = int(hex_colour[3:5], 16)
    b = int(hex_colour[5:7], 16)
    out = []
    for channel in (r, g, b):
        value = int(channel * factor)
        out.append(max(0, min(255, value)))
    return "#%02x%02x%02x" % tuple(out)


def tint(hex_colour: str, amount: float) -> str:
    """Blend a colour towards the app's cream background.

    Lightening a saturated colour keeps it saturated: the first version
    of these tiles had a hot pink smoothie and a neon yellow curry, which
    fought with the calm sage-and-cream palette of every other card on
    the page. Blending towards the background colour instead keeps the
    hue recognisable and the tile quiet.
    """
    br, bg_, bb = 0xFA, 0xF7, 0xF0
    r = int(hex_colour[1:3], 16)
    g = int(hex_colour[3:5], 16)
    b = int(hex_colour[5:7], 16)
    mix = lambda c, base: int(c + (base - c) * amount)
    return "#%02x%02x%02x" % (mix(r, br), mix(g, bg_), mix(b, bb))


def frame(accent: str, body: str) -> str:
    """The background every illustration shares.

    The canvas is wide and short (400x210) because these are shown in a
    150px-tall strip with object-fit: cover. A squarer canvas puts the
    food where the crop removes it.
    """
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 210"
     width="400" height="210" role="img">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{tint(accent, 0.90)}"/>
      <stop offset="1" stop-color="{tint(accent, 0.74)}"/>
    </linearGradient>
  </defs>
  <rect width="400" height="210" fill="url(#bg)"/>
  <circle cx="338" cy="34" r="56" fill="{CREAM}" opacity="0.45"/>
  <circle cx="46" cy="190" r="44" fill="{CREAM}" opacity="0.35"/>
{body}
</svg>
'''


# ── The shapes ───────────────────────────────────────────────────────

def bowl(accent, bits, rim=None):
    """A bowl seen from the side: soup, curry, rice, porridge, halwa."""
    rim = rim or shade(accent, 1.1)
    return f'''  <ellipse cx="200" cy="178" rx="92" ry="11" fill="{FOREST}" opacity="0.13"/>
  <path d="M92 104 Q200 200 308 104 Z" fill="{CREAM}"/>
  <path d="M92 104 Q200 200 308 104 Z" fill="{FOREST}" opacity="0.07"/>
  <ellipse cx="200" cy="104" rx="108" ry="24" fill="{shade(accent, 0.84)}"/>
  <ellipse cx="200" cy="101" rx="99" ry="20" fill="{accent}"/>
  <ellipse cx="200" cy="98" rx="80" ry="13" fill="{rim}" opacity="0.5"/>
  <g transform="translate(0,-36)">
{bits}
  </g>'''


def pan(accent, bits):
    """A skillet seen from above: omelette, stir fry, mushrooms."""
    return f'''  <rect x="262" y="96" width="118" height="18" rx="9"
        fill="#4a4a46" transform="rotate(-12 262 96)"/>
  <circle cx="182" cy="104" r="88" fill="#3c3c38"/>
  <circle cx="182" cy="100" r="81" fill="#55554f"/>
  <circle cx="182" cy="100" r="72" fill="{shade(accent, 0.8)}"/>
  <circle cx="182" cy="98" r="66" fill="{accent}"/>
  <g transform="translate(-4,-34)">
{bits}
  </g>'''


def plate(accent, bits):
    """A plate seen from above, for anything served flat."""
    return f'''  <ellipse cx="200" cy="176" rx="118" ry="15" fill="{CREAM}" opacity="0.75"/>
  <ellipse cx="200" cy="179" rx="96" ry="10" fill="{FOREST}" opacity="0.12"/>
  <g transform="translate(0,-26)">
{bits}
  </g>'''


def steam(x, colour=CREAM):
    return (f'  <path d="M{x} 92 q-9 -16 0 -30 q9 -14 0 -28" stroke="{colour}" '
            f'stroke-width="5" fill="none" stroke-linecap="round" opacity="0.65"/>')


# ── One entry per recipe ─────────────────────────────────────────────
# (recipe name, accent colour, builder)

def soup(accent):
    bits = "\n".join([
        f'  <circle cx="170" cy="133" r="9" fill="{shade(accent, 1.5)}" opacity="0.9"/>',
        f'  <circle cx="226" cy="139" r="6" fill="{shade(accent, 1.5)}" opacity="0.8"/>',
        f'  <path d="M196 126 q12 -9 24 2 q-13 9 -24 -2 Z" fill="#4a8f5f"/>',
        f'  <path d="M164 146 q11 -8 22 2 q-12 8 -22 -2 Z" fill="#5aa56e"/>',
        steam(176), steam(214),
    ])
    return bowl(accent, bits)


def curry(accent):
    bits = "\n".join([
        f'  <circle cx="168" cy="134" r="11" fill="{shade(accent, 1.45)}"/>',
        f'  <circle cx="206" cy="142" r="9" fill="#e8c17a"/>',
        f'  <circle cx="236" cy="131" r="8" fill="{shade(accent, 1.3)}"/>',
        f'  <circle cx="190" cy="127" r="7" fill="#7cb083"/>',
        f'  <path d="M212 122 q13 -10 26 2 q-14 10 -26 -2 Z" fill="#4a8f5f"/>',
        steam(182),
    ])
    return bowl(accent, bits)


def rice(accent):
    grains = []
    spots = [(166, 130), (186, 139), (210, 128), (232, 137), (196, 125),
             (220, 144), (176, 146), (244, 128), (154, 138)]
    for i, (x, y) in enumerate(spots):
        grains.append(f'  <ellipse cx="{x}" cy="{y}" rx="7" ry="4" fill="{CREAM}" '
                      f'opacity="0.9" transform="rotate({(i * 37) % 90 - 45} {x} {y})"/>')
    grains.append(f'  <circle cx="202" cy="134" r="6" fill="#e2744f"/>')
    grains.append(f'  <circle cx="228" cy="126" r="5" fill="#6aa96f"/>')
    grains.append(steam(192))
    return bowl(accent, "\n".join(grains))


def porridge(accent):
    bits = "\n".join([
        f'  <circle cx="178" cy="130" r="13" fill="{shade(accent, 0.82)}" opacity="0.55"/>',
        f'  <circle cx="218" cy="138" r="10" fill="{shade(accent, 0.82)}" opacity="0.45"/>',
        f'  <circle cx="166" cy="140" r="7" fill="#c9456b"/>',
        f'  <circle cx="232" cy="128" r="7" fill="#7b4bb7"/>',
        f'  <circle cx="202" cy="124" r="8" fill="#e8a13b"/>',
        f'  <path d="M186 142 q12 -9 24 2 q-13 9 -24 -2 Z" fill="#5aa56e"/>',
    ])
    return bowl(accent, bits)


def halwa(accent):
    bits = "\n".join([
        f'  <ellipse cx="200" cy="130" rx="62" ry="11" fill="{shade(accent, 0.78)}"/>',
        f'  <circle cx="176" cy="126" r="6" fill="#f3e2c0"/>',
        f'  <circle cx="200" cy="122" r="6" fill="#e8d2a6"/>',
        f'  <circle cx="224" cy="127" r="6" fill="#f3e2c0"/>',
        f'  <circle cx="212" cy="133" r="5" fill="#d8b98a"/>',
    ])
    return bowl(accent, bits)


def omelette(accent):
    bits = "\n".join([
        f'  <ellipse cx="186" cy="132" rx="58" ry="42" fill="#f2c452"/>',
        f'  <ellipse cx="186" cy="128" rx="50" ry="35" fill="#f7d873"/>',
        f'  <path d="M158 120 q16 -13 32 3 q-17 13 -32 -3 Z" fill="#4a8f5f"/>',
        f'  <path d="M192 140 q15 -12 30 3 q-16 12 -30 -3 Z" fill="#59a56c"/>',
        f'  <circle cx="206" cy="118" r="7" fill="#fff6d8"/>',
    ])
    return pan(accent, bits)


def mushrooms(accent):
    caps = []
    for x, y, r in ((160, 124, 24), (206, 140, 20), (196, 108, 16)):
        caps.append(f'  <circle cx="{x}" cy="{y}" r="{r}" fill="#b98c62"/>')
        caps.append(f'  <circle cx="{x - r // 4}" cy="{y - r // 4}" r="{r // 2}" '
                    f'fill="#d2a87c" opacity="0.8"/>')
    caps.append(f'  <path d="M232 112 q14 -11 28 3 q-15 11 -28 -3 Z" fill="#4a8f5f"/>')
    caps.append(f'  <circle cx="150" cy="160" r="6" fill="#f2d98a" opacity="0.85"/>')
    return pan(accent, "\n".join(caps))


def stirfry(accent):
    bits = []
    chunks = [(162, 120, "#d98a52"), (198, 136, "#5aa56e"), (214, 110, "#e2b84f"),
              (170, 152, "#c9553f"), (232, 142, "#4a8f5f"), (186, 108, "#e0a06a")]
    for x, y, colour in chunks:
        bits.append(f'  <rect x="{x}" y="{y}" width="24" height="16" rx="6" '
                    f'fill="{colour}" transform="rotate({(x % 7) * 9 - 20} {x} {y})"/>')
    bits.append(steam(176))
    return pan(accent, "\n".join(bits))


def sandwich(accent):
    bits = "\n".join([
        f'  <path d="M118 176 L200 86 L282 176 Z" fill="{CRUST}"/>',
        f'  <path d="M130 170 L200 96 L270 170 Z" fill="#fdf3dc"/>',
        f'  <path d="M136 156 q64 -22 128 0 q-64 16 -128 0 Z" fill="#79b36d"/>',
        f'  <path d="M142 142 q58 -20 116 0 q-58 15 -116 0 Z" fill="#e2744f"/>',
        f'  <path d="M148 128 q52 -18 104 0 q-52 13 -104 0 Z" fill="#f2c452"/>',
        f'  <path d="M118 176 L282 176 L282 186 Q200 196 118 186 Z" fill="{CRUST_DARK}"/>',
        f'  <circle cx="312" cy="168" r="18" fill="#c9553f"/>',
        f'  <circle cx="306" cy="162" r="6" fill="#e07a63" opacity="0.8"/>',
    ])
    return plate(accent, bits)


def toast(accent):
    bits = "\n".join([
        f'  <rect x="124" y="118" width="116" height="78" rx="14" fill="{CRUST_DARK}"/>',
        f'  <rect x="124" y="112" width="116" height="78" rx="14" fill="{CRUST}"/>',
        f'  <rect x="136" y="124" width="92" height="54" rx="10" fill="#f6dba4"/>',
        f'  <rect x="176" y="96" width="112" height="76" rx="14" fill="{CRUST_DARK}"/>',
        f'  <rect x="176" y="90" width="112" height="76" rx="14" fill="#e8c88a"/>',
        f'  <rect x="188" y="102" width="88" height="52" rx="10" fill="#fae7bd"/>',
        f'  <path d="M200 90 q16 22 34 6 q16 20 36 2" stroke="#b9772f" stroke-width="7" '
        f'fill="none" stroke-linecap="round" opacity="0.85"/>',
        f'  <circle cx="150" cy="186" r="11" fill="#c9456b"/>',
        f'  <circle cx="172" cy="192" r="8" fill="#7b4bb7"/>',
    ])
    return plate(accent, bits)


def loaf(accent):
    bits = "\n".join([
        f'  <ellipse cx="200" cy="192" rx="96" ry="12" fill="{FOREST}" opacity="0.12"/>',
        f'  <path d="M108 180 L108 134 Q108 92 200 92 Q292 92 292 134 L292 180 Z" '
        f'fill="{CRUST_DARK}"/>',
        f'  <path d="M116 174 L116 136 Q116 102 200 102 Q284 102 284 136 L284 174 Z" '
        f'fill="{CRUST}"/>',
        f'  <rect x="214" y="110" width="70" height="64" rx="8" fill="#f3dcae"/>',
        f'  <circle cx="232" cy="130" r="6" fill="#9c6b42"/>',
        f'  <circle cx="258" cy="146" r="7" fill="#9c6b42"/>',
        f'  <circle cx="240" cy="158" r="5" fill="#b07f4f"/>',
        f'  <circle cx="266" cy="120" r="5" fill="#b07f4f"/>',
        f'  <path d="M140 116 q24 -14 48 0" stroke="{CRUST_DARK}" stroke-width="6" '
        f'fill="none" stroke-linecap="round"/>',
    ])
    return plate(accent, bits)


RECIPES = [
    ("Tomato and Basil Soup",      "#d9654f", soup),
    ("Mixed Vegetable Curry",      "#e09a3c", curry),
    ("Paneer Bhurji",              "#e8b04b", curry),
    ("Vegetable Fried Rice",       "#cfa85e", rice),
    ("Curd Rice",                  "#9bb8c4", rice),
    ("Bread Upma",                 "#d9a14e", rice),
    ("Fruit Smoothie Bowl",        "#c9568b", porridge),
    ("Apple Cinnamon Porridge",    "#c99a66", porridge),
    ("Carrot Halwa",               "#d9703f", halwa),
    ("Spinach and Cheese Omelette", "#5c9e6a", omelette),
    ("Garlic Butter Mushrooms",    "#8a7a5c", mushrooms),
    ("Chicken Stir Fry",           "#b4703f", stirfry),
    ("Vegetable Sandwich",         "#7cb083", sandwich),
    ("French Toast",               "#e0a95c", toast),
    ("Banana Walnut Bread",        "#c99a52", loaf),
]

# Shown for any recipe added later that has no illustration of its own.
FALLBACK = ("default", "#95d5b2", curry)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    written = 0

    for name, accent, builder in RECIPES + [FALLBACK]:
        svg = frame(accent, builder(accent))
        path = os.path.join(OUT, slug(name) + ".svg")
        io.open(path, "w", encoding="utf-8").write(svg)
        written += 1
        print(f"  {slug(name)}.svg")

    print(f"\n{written} illustrations in {OUT}")


if __name__ == "__main__":
    main()
