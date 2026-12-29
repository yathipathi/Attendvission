import re
from PIL import Image, ImageOps, ImageFilter
import zxingcpp
from fastapi import HTTPException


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
    hits = zxingcpp.read_barcodes(gray, formats=zxingcpp.BarcodeFormat.Code128)
    if not hits:
        # Small printed bars can merge in a full-frame phone photo.
        scale = min(3, int((9_000_000 / (gray.width * gray.height)) ** 0.5))
        if scale >= 1:
            enlarged = gray.resize((gray.width * scale, gray.height * scale))
            sharp = enlarged.filter(ImageFilter.UnsharpMask(scale, 200, 1))
            hits = zxingcpp.read_barcodes(sharp, formats=zxingcpp.BarcodeFormat.Code128)
    if not hits:
        return None
    if len(hits) != 1:
        raise HTTPException(400, "Show only one ID card.")
    code = hits[0].text.strip()
    if not re.fullmatch(r"[a-zA-Z0-9]{10}", code):
        raise HTTPException(400, "Expected a 10-character college ID.")
    return code.upper()
