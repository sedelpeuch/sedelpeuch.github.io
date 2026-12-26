# /// script
# requires-python = ">=3.11"
# dependencies = ["pymupdf"]
# ///
"""Turn an HTML file into an A4 PDF that follows the delpeuch.net charter.

uv run build.py document.html -o document.pdf
uv run build.py --backgrounds    # regenerate fonds/
"""

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
FONTS = HERE / "fonts"
BACKGROUNDS = HERE / "fonds"
ACCENT = (0.106, 0.63, 0.9)
NAVY = (0.08, 0.21, 0.31)
GREY = (0.35, 0.42, 0.48)
RULE = (0.72, 0.8, 0.86)
FACES = [
    ("Charte Text", 400, "Inter-Regular"),
    ("Charte Text", 500, "Inter-Medium"),
    ("Charte Text", 600, "Inter-SemiBold"),
    ("Charte Display", 300, "InterDisplay-Light"),
    ("Charte Display", 400, "InterDisplay-Regular"),
    ("Charte Display", 500, "InterDisplay-Medium"),
]
GRADIENTS = {
    "page": "radial-gradient(150mm 120mm at 100% 0%,"
    "#d3e8f6 0%,#eaf2f8 48%,#f3f6f9 100%)",
    "couverture": "radial-gradient(135mm 120mm at 92% 16%,"
    "#8fd0f5 0%,#bfe2f7 36%,#e3f0f9 68%,#f3f6f9 100%)",
}


def print_html(html: str) -> pymupdf.Document:
    names = ("google-chrome", "chromium", "chromium-browser")
    chrome = next(filter(None, map(shutil.which, names)), None)
    if not chrome:
        raise SystemExit("Chrome or Chromium is required")
    with tempfile.TemporaryDirectory() as tmp:
        source, target = Path(tmp, "d.html"), Path(tmp, "d.pdf")
        source.write_text(html, encoding="utf-8")
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={target}",
                source.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )
        return pymupdf.open("pdf", target.read_bytes())


def build_backgrounds() -> None:
    BACKGROUNDS.mkdir(exist_ok=True)
    for name, gradient in GRADIENTS.items():
        doc = print_html(
            "<!doctype html><style>@page{size:A4;margin:0}body{margin:0;"
            "-webkit-print-color-adjust:exact}div{width:210mm;height:297mm;"
            f"background:{gradient}}}</style><div></div>"
        )
        image = doc[0].get_pixmap(dpi=150)
        image.save(BACKGROUNDS / f"{name}.png")
        # Raster background: every viewer shows the same gradient.
        out = pymupdf.open()
        page = out.new_page(width=595.28, height=841.89)
        page.insert_image(page.rect, stream=image.tobytes("jpeg", jpg_quality=92))
        out.save(BACKGROUNDS / f"{name}.pdf", garbage=4, deflate=True)


def full_html(source: Path) -> str:
    faces = "".join(
        f'@font-face{{font-family:"{family}";font-weight:{weight};'
        f"src:url({(FONTS / f'{name}.ttf').as_uri()})}}"
        for family, weight, name in FACES
    )
    css = (HERE / "charte.css").read_text(encoding="utf-8")
    return (
        '<!doctype html><html lang="fr"><meta charset="utf-8">'
        f'<base href="{source.parent.as_uri()}/"><style>{faces}{css}</style>'
        f"{source.read_text(encoding='utf-8')}</html>"
    )


def add_footer(page: pymupdf.Page, number: int, total: int, contact: dict) -> None:
    width, height = page.rect.width, page.rect.height
    regular, bold = FONTS / "Inter-Regular.ttf", FONTS / "Inter-SemiBold.ttf"

    def text(x, value, size=8.0, color=GREY, font=regular, align=0.0):
        x -= pymupdf.Font(fontfile=str(font)).text_length(value, size) * align
        page.insert_text(
            (x, height - 16),
            value,
            fontsize=size,
            fontname="semi" if font == bold else "text",
            fontfile=str(font),
            color=color,
        )

    y = height - 31
    page.draw_line((38, y), (width - 38, y), color=RULE, width=0.6)
    page.draw_circle((41, height - 18.6), 2.6, color=ACCENT, width=1.1)
    text(49, contact["name"], color=NAVY, font=bold)
    if contact.get("email"):
        text(width / 2 - 60, contact["email"], align=0.5)
    if contact.get("phone"):
        text(width / 2 + 75, contact["phone"], align=0.5)
    text(width - 38, f"{number} / {total}", 8.4, NAVY, bold, 1)


def build(source: Path, target: Path, contact: dict) -> None:
    html = full_html(source)
    doc = print_html(html)
    has_cover = bool(re.search(r'class="cover"', html))
    background = pymupdf.open(BACKGROUNDS / "page.pdf")
    for index, page in enumerate(doc):
        if index == 0 and has_cover:
            continue
        page.show_pdf_page(page.rect, background, 0, overlay=False)
        add_footer(page, index + 1, len(doc), contact)
    title = re.search(r"<title>(.*?)</title>", html, re.DOTALL)
    doc.set_metadata(
        {
            "title": title[1].strip() if title else source.stem,
            "author": contact["name"],
        }
    )
    doc.subset_fonts()
    doc.save(target, garbage=4, deflate=True)
    print(f"{target}: {len(doc)} pages")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--contact", type=Path)
    parser.add_argument("--backgrounds", action="store_true")
    args = parser.parse_args()
    if args.backgrounds:
        build_backgrounds()
    if args.source:
        local = HERE / "contact.json"
        default = local if local.exists() else HERE / "contact.example.json"
        contact = json.loads((args.contact or default).read_text(encoding="utf-8"))
        source = args.source.resolve()
        build(source, args.output or source.with_suffix(".pdf"), contact)
    elif not args.backgrounds:
        parser.error("give an HTML file or --backgrounds")


if __name__ == "__main__":
    main()
