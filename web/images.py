"""Document pictures: sharp rendering, evidence boxes and cropping."""
import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont, ImageStat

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


def tag_place(gray, box, size, taken):
    """Where the number of a box covers the least text: right, left, above or below."""
    left, top, right, bottom = box
    middle = (top + bottom - size) // 2
    places = [(right, middle), (right + size + size // 4, middle), (left - size, middle),
              (right - size, top - size), (left, bottom)]

    def covered(place):
        area = (*place, place[0] + size, place[1] + size)
        clash = any(area[0] < t[2] and t[0] < area[2] and area[1] < t[3] and t[1] < area[3] for t in taken)
        return 1000 * clash + 255 - ImageStat.Stat(gray.crop(area)).mean[0]
    return min(places, key=covered)


def mark(image, boxes):
    """Outline and number the evidence. boxes: (list of boxes, hex color, is it selected, number or None)."""
    page = image.convert("RGB")
    draw = ImageDraw.Draw(page, "RGBA")
    gray = image.convert("L")
    pad, line, size = page.width // 240, max(2, page.width // 700), page.width // 42
    font, taken = ImageFont.load_default(size * 0.78), []
    for field_boxes, color, selected, number in sorted(boxes, key=lambda item: item[2]):
        rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
        for left, top, right, bottom in field_boxes:
            draw.rectangle([left - pad, top - pad, right + pad, bottom + pad], outline=rgb,
                           width=line * 2 if selected else line, fill=(*rgb, 50) if selected else None)
        if field_boxes and number:
            box = field_boxes[0]
            x, y = tag_place(gray, (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad), size, taken)
            taken.append((x, y, x + size, y + size))
            draw.rectangle(taken[-1], fill=rgb)
            draw.text((x + size / 2, y + size / 2), str(number), fill="white", font=font, anchor="mm")
    return page.crop(text_area(image))
