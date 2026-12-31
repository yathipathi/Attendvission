import re
from PIL import Image, ImageOps, ImageFilter
import zxingcpp
from fastapi import HTTPException


FMT = zxingcpp.BarcodeFormat
CARD_FORMATS = FMT.Code128 | FMT.Code39 | FMT.Code93 | FMT.ITF


def decode(image):
    return zxingcpp.read_barcodes(image, formats=CARD_FORMATS, try_rotate=True)


def read_card(file):
    if not file.size or file.size > 10_000_000:
        raise HTTPException(400, "Use a card image under 10 MB.")
    try:
        with Image.open(file.file) as image:
            if image.width * image.height > 20000000:
                raise HTTPException(400, "Use a smaller image.")
            gray = ImageOps.exif_transpose(image).convert("L")
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(400, "Choose a readable card image.")
    hits = decode(gray)
    if not hits:
        # Small printed bars can merge in a full-frame phone photo.
        gray.thumbnail((2200, 2200))
        gray = ImageOps.autocontrast(gray)
        scale = min(3, int((5_000_000 / (gray.width * gray.height)) ** 0.5))
        if scale >= 1:
            enlarged = gray.resize((gray.width * scale, gray.height * scale))
            sharp = enlarged.filter(ImageFilter.UnsharpMask(scale, 200, 1))
            hits = decode(sharp)
    if not hits:
        return None
    if len(hits) != 1:
        raise HTTPException(400, "Show only one ID card.")
    code = hits[0].text.strip()
    if not re.fullmatch(r"[a-zA-Z0-9]{10}", code):
        raise HTTPException(400, "Expected a 10-character college ID.")
    return code.upper()
