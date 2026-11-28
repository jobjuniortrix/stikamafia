"""Local asset preparation for the StikaMafia landing page.

Run after replacing the concept JPGs with real product photography:
    python build_assets.py

Requires Pillow. Segno is optional; if missing, existing QR files are kept.
"""
from __future__ import annotations

import io
import json
import math
import os
import urllib.parse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

BLACK = (0, 0, 0)
CREAM = (248, 245, 228)
OLIVE = (85, 107, 47)
OLIVE_LIGHT = (158, 181, 101)
WHATSAPP_NUMBER = "254714929896"


def avif_supported() -> bool:
    try:
        Image.init()
        with Image.open(ROOT / "assets" / "hero-stickers.jpg") as image:
            image.save(io.BytesIO(), "AVIF")
        return True
    except Exception:
        return False


def font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    windows_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    candidates = [
        str(windows_fonts / ("arialbd.ttf" if bold else "arial.ttf")),
        "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def optimize_images() -> dict[str, dict[str, int]]:
    manifest: dict[str, dict[str, int]] = {}
    can_save_avif = avif_supported()
    for path in sorted(ASSETS.glob("*.jpg")):
        if path.name.startswith("og-") or path.name.startswith("whatsapp-qr"):
            continue
        with Image.open(path) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
        image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        image.save(path, "JPEG", quality=84, optimize=True, progressive=True)
        # Version replacements to avoid stale browser caches.
        output_stem = f"{path.stem}-v2" if path.stem in {"product-business", "work-sheets", "work-laptop", "work-bottles", "work-branding", "work-events", "work-fabric"} else path.stem
        full_webp = path.with_name(f"{output_stem}.webp")
        image.save(full_webp, "WEBP", quality=82, method=6)
        if can_save_avif:
            full_avif = path.with_name(f"{output_stem}.avif")
            image.save(full_avif, "AVIF", quality=55, speed=6)
        if path.stem == "hero-stickers":
            compact = image.copy()
            compact.thumbnail((480, 640), Image.Resampling.LANCZOS)
            compact.save(path.with_name(f"{path.stem}-480.webp"), "WEBP", quality=78, method=4)
            if can_save_avif:
                compact.save(path.with_name(f"{path.stem}-480.avif"), "AVIF", quality=52, speed=10)
        else:
            small = image.copy()
            small.thumbnail((800, 800), Image.Resampling.LANCZOS)
            small_webp = path.with_name(f"{output_stem}-800.webp")
            small.save(small_webp, "WEBP", quality=78, method=6)
            if can_save_avif:
                small_avif = path.with_name(f"{output_stem}-800.avif")
                small.save(small_avif, "AVIF", quality=52, speed=6)
        manifest[path.name] = {"width": image.width, "height": image.height}
    return manifest


def make_qr() -> None:
    try:
        import segno
    except ImportError:
        print("segno not installed; keeping existing QR assets")
        return
    message = "Hello StikaMafia, I'd like to make an inquiry."
    target = f"https://wa.me/{WHATSAPP_NUMBER}?text={urllib.parse.quote(message)}"
    qr = segno.make(target, error="h")
    qr.save(
        ASSETS / "whatsapp-qr.svg",
        scale=12,
        border=4,
        dark="#000000",
        light="#F8F5E4",
        xmldecl=False,
    )
    qr.save(
        ASSETS / "whatsapp-qr.png",
        scale=12,
        border=4,
        dark="#000000",
        light="#F8F5E4",
    )

    # A print-ready lockup for packaging, flyers and business cards.
    card = Image.new("RGB", (1200, 1800), CREAM)
    draw = ImageDraw.Draw(card)
    draw.rectangle((50, 50, 1150, 1750), outline=BLACK, width=8)
    draw.rectangle((50, 50, 1150, 210), fill=BLACK)
    draw.text((600, 130), "STIKAMAFIA", font=font(82), fill=CREAM, anchor="mm")
    draw.text((600, 285), "SCAN TO ORDER", font=font(74), fill=BLACK, anchor="mm")
    draw.text((600, 360), "ON WHATSAPP", font=font(52), fill=OLIVE, anchor="mm")

    with Image.open(ASSETS / "whatsapp-qr.png") as qr_opened:
        qr_image = qr_opened.convert("RGB")
    qr_image.thumbnail((850, 850), Image.Resampling.LANCZOS)
    qr_x = (1200 - qr_image.width) // 2
    qr_y = 455
    draw.rectangle(
        (qr_x - 24, qr_y - 24, qr_x + qr_image.width + 24, qr_y + qr_image.height + 24),
        fill=CREAM,
        outline=OLIVE,
        width=8,
    )
    card.paste(qr_image, (qr_x, qr_y))
    draw.text((600, 1430), "0714 929 896", font=font(66), fill=BLACK, anchor="mm")
    draw.text((600, 1520), "COLLECT. CUSTOMIZE. EXPRESS.", font=font(39), fill=OLIVE, anchor="mm")
    draw.text((600, 1600), "EMBU, KENYA  •  A PLUGSHOP CREATIVE BRAND", font=font(27, bold=False), fill=BLACK, anchor="mm")
    draw.text((600, 1685), "Made-to-order sticker inquiries", font=font(28, bold=False), fill=BLACK, anchor="mm")
    card.save(ASSETS / "whatsapp-qr-lockup.png", "PNG", optimize=True)
    card.save(ASSETS / "whatsapp-qr-print.pdf", "PDF", resolution=300.0)


def make_og_image() -> None:
    hero = ASSETS / "hero-stickers.jpg"
    if not hero.exists():
        return
    with Image.open(hero) as opened:
        photo = ImageOps.contain(opened.convert("RGB"), (580, 630), method=Image.Resampling.LANCZOS)
    base = Image.new("RGB", (1200, 630), BLACK)
    base.paste(photo, (1200 - photo.width, (630 - photo.height) // 2))
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)
    overlay_draw.rectangle((0, 0, 620, 630), fill=(0, 0, 0, 230))
    for x in range(620, 760):
        alpha = int(230 * (1 - (x - 620) / 140))
        overlay_draw.line((x, 0, x, 630), fill=(0, 0, 0, alpha))
    overlay_draw.rectangle((0, 0, 18, 630), fill=OLIVE_LIGHT + (255,))
    image = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(image)

    def fitted(line: str, max_width: int, start_size: int, bold: bool = True):
        size = start_size
        while size > 18:
            candidate = font(size, bold)
            if draw.textlength(line, font=candidate) <= max_width:
                return candidate
            size -= 2
        return font(size, bold)

    text_left = 58
    max_text_width = 540
    draw.text((text_left, 72), "STIKAMAFIA", font=fitted("STIKAMAFIA", max_text_width, 70), fill=CREAM)
    draw.line((text_left, 154, 588, 154), fill=OLIVE_LIGHT, width=4)
    draw.text((text_left, 180), "YOUR IDEAS.", font=fitted("YOUR IDEAS.", max_text_width, 72), fill=CREAM)
    draw.text((text_left, 258), "YOUR STYLE.", font=fitted("YOUR STYLE.", max_text_width, 72), fill=CREAM)
    draw.text((text_left, 336), "YOUR STICKERS.", font=fitted("YOUR STICKERS.", max_text_width, 72), fill=OLIVE_LIGHT)
    draw.text((text_left, 482), "CUSTOM STICKERS IN EMBU, KENYA", font=fitted("CUSTOM STICKERS IN EMBU, KENYA", max_text_width, 31), fill=CREAM)
    draw.text((text_left, 535), "Collect. Customize. Express.", font=fitted("Collect. Customize. Express.", max_text_width, 26, bold=False), fill=(220, 220, 205))
    image.save(ASSETS / "og-image.jpg", "JPEG", quality=88, optimize=True, progressive=True)


def make_favicon() -> None:
    image = Image.new("RGB", (512, 512), BLACK)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((48, 48, 464, 464), radius=96, outline=CREAM, width=28)
    draw.polygon([(150, 320), (240, 145), (330, 320), (256, 270)], fill=OLIVE_LIGHT)
    draw.ellipse((210, 105, 302, 197), fill=CREAM)
    draw.text((256, 405), "SM", font=font(112), fill=CREAM, anchor="mm")
    image.save(ASSETS / "favicon.png", "PNG", optimize=True)


def main() -> None:
    manifest = optimize_images()
    make_qr()
    make_og_image()
    make_favicon()
    (ASSETS / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    print("QR, OG image and favicon written to", ASSETS)


if __name__ == "__main__":
    main()
