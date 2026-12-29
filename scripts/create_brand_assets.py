"""Create original release artwork. Requires Pillow only when regenerating assets."""
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets"
OUT.mkdir(exist_ok=True)

MARK = [
    [(50, 4), (90, 27), (90, 73), (50, 96), (10, 73), (10, 27), (50, 4)],
    [(50, 15), (77, 67), (23, 67), (50, 15)],
    [(23, 67), (50, 84), (77, 67)],
    [(50, 15), (50, 84)], [(34, 47), (66, 47)],
]
NODES = [(50, 15), (23, 67), (77, 67), (50, 84), (50, 47)]


def mark_svg():
    paths = "".join('<polyline points="' + " ".join(f"{x},{y}" for x, y in p) +
                    '" fill="none" stroke="#66ead5" stroke-width="2.5" stroke-linejoin="round"/>'
                    for p in MARK)
    return paths + "".join(f'<circle cx="{x}" cy="{y}" r="3.5" fill="#b2fff0"/>' for x, y in NODES)


def font(size, bold=False):
    names = ("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "DejaVuSans.ttf")
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def main():
    (OUT / "logo.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img" '
        'aria-label="Neural Genesis logo">' + mark_svg() + '</svg>\n', encoding="utf-8")
    im = Image.new("RGB", (1280, 640), "#0a141e")
    d = ImageDraw.Draw(im)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 640" role="img" '
           'aria-label="Neural Genesis release banner">', '<rect width="1280" height="640" fill="#0a141e"/>']
    def line(points, color, width=1):
        d.line(points, fill=color, width=width, joint="curve")
        svg.append('<polyline points="' + " ".join(f"{x},{y}" for x, y in points) +
                   f'" fill="none" stroke="{color}" stroke-width="{width}"/>')
    def dot(x, y, r, color):
        d.ellipse((x-r, y-r, x+r, y+r), fill=color)
        svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>')
    def label(x, y, text, size, color, bold=False):
        d.text((x, y), text, font=font(size, bold), fill=color, anchor="ls")
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-family="Segoe UI,Arial,sans-serif" '
                   f'font-size="{size}" font-weight="{700 if bold else 400}">{escape(text)}</text>')
    for x in range(0, 1280, 40):
        line([(x, 0), (x, 640)], "#10212b")
    for y in range(0, 640, 40):
        line([(0, y), (1280, y)], "#10212b")
    svg.append('<g transform="translate(72 76) scale(.85)">' + mark_svg() + '</g>')
    for path in MARK:
        line([(round(72+x*.85), round(76+y*.85)) for x,y in path], "#66ead5", 2)
    for x,y in NODES:
        dot(round(72+x*.85), round(76+y*.85), 3, "#b2fff0")
    label(178, 128, "ARTIFICIAL LIFE LABORATORY", 18, "#66ead5", True)
    label(72, 318, "NEURAL GENESIS", 68, "#e2f3f5", True)
    label(74, 382, "Life begins with an algorithm.", 30, "#a5c3ca")
    line([(74, 452), (540, 452)], "#397c78", 2)
    label(74, 497, "LOCAL-FIRST  /  ALPHA 0.1.0", 17, "#66ead5", True)
    # An original network illustration, independent of simulation data.
    import math
    rings = []
    for row in range(7):
        radius = 65 + row * 19
        points = []
        for col in range(14):
            a = 2*math.pi*col/14 + row*.19
            points.append((round(1000+radius*math.cos(a)), round(320+radius*math.sin(a))))
        rings.append(points)
    for row, points in enumerate(rings):
        line(points + [points[0]], "#244d55", 1)
        if row:
            for col, p in enumerate(points):
                line([p, rings[row-1][col]], "#305d68", 1)
        for col, (x,y) in enumerate(points):
            dot(x, y, 3 if row % 2 else 4, ("#66ead5", "#9b85f7", "#69b8ed")[col % 3])
    svg.append("</svg>")
    (OUT / "social-preview.svg").write_text("".join(svg) + "\n", encoding="utf-8")
    im.save(OUT / "social-preview.png", optimize=True)


if __name__ == "__main__":
    main()
