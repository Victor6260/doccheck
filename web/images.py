"""Document pictures: sharp rendering, evidence boxes and cropping."""
import pypdfium2 as pdfium
from PIL import Image, ImageDraw

SHARP_DPI = 200


def sharpen(pdf_path, document, dpi):
    """Render the page again at a higher resolution and move the boxes to match."""
    image = pdfium.PdfDocument(pdf_path)[0].render(scale=SHARP_DPI / 72).to_pil().convert("RGB")
    scale = SHARP_DPI / dpi
    for field in document["fields"]:
        if "boxes" in field:
            field["boxes"] = [[round(side * scale) for side in box] for box in field["boxes"]]
    return image, document


def text_area(image):
    """The part of the page with ink, without the margins and the footer line."""
    ink = image.convert("L").point(lambda level: 255 if level < 128 else 0)
    ink = ink.crop((0, 0, image.width, int(image.height * 0.94)))
    left, top, right, bottom = ink.getbbox() or (0, 0, *image.size)
    margin = image.width // 34
    return (max(0, left - margin), max(0, top - margin),
            min(image.width, right + margin), min(image.height, bottom + margin))


def mark(image, boxes):
    """Outline the evidence. boxes: (list of boxes, hex color, is this the selected field)."""
    page = image.convert("RGB")
    draw = ImageDraw.Draw(page, "RGBA")
    pad, line = page.width // 240, max(2, page.width // 700)
    for field_boxes, color, selected in sorted(boxes, key=lambda item: item[2]):
        rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
        for left, top, right, bottom in field_boxes:
            draw.rectangle([left - pad, top - pad, right + pad, bottom + pad], outline=rgb,
                           width=line * 2 if selected else line, fill=(*rgb, 50) if selected else None)
    return page.crop(text_area(image))
