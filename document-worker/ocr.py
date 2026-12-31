"""Page-at-a-time OCR with PDF-point coordinates."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from typing import Protocol

import pypdfium2 as pdfium
import pytesseract
from PIL import Image


MIN_RENDER_DPI = 72
MAX_RENDER_DPI = 300
LANGUAGE = re.compile(r"^[A-Za-z0-9_+\-]{2,32}$")


@dataclass(frozen=True)
class OcrLine:
    text: str
    x_min: Decimal
    y_min: Decimal
    x_max: Decimal
    y_max: Decimal
    confidence: Decimal


@dataclass(frozen=True)
class OcrResult:
    text: str
    lines: tuple[OcrLine, ...]
    confidence: Decimal
    engine: str
    engine_version: str
    renderer: str
    renderer_version: str
    render_dpi: int
    language: str


class OcrEngine(Protocol):
    def recognize(self, path: Path, page_number: int,
            width_pt: Decimal, height_pt: Decimal) -> OcrResult: ...


class TesseractOcrEngine:
    def __init__(self, render_dpi: int = 300, language: str = "spa",
            timeout_seconds: int = 120) -> None:
        if render_dpi < MIN_RENDER_DPI or render_dpi > MAX_RENDER_DPI:
            raise ValueError(
                f"OCR_RENDER_DPI must be between {MIN_RENDER_DPI} and {MAX_RENDER_DPI}"
            )
        if not LANGUAGE.fullmatch(language):
            raise ValueError("OCR_LANGUAGE contains unsupported characters")
        if timeout_seconds <= 0 or timeout_seconds > 600:
            raise ValueError("OCR_PAGE_TIMEOUT_SECONDS must be between 1 and 600")
        self.render_dpi = render_dpi
        self.language = language
        self.timeout_seconds = timeout_seconds
        self.engine_version = str(pytesseract.get_tesseract_version()).splitlines()[0][:64]
        self.renderer_version = version("pypdfium2")[:64]
        available = set(pytesseract.get_languages(config=""))
        requested = set(language.split("+"))
        missing = sorted(requested - available)
        if missing:
            raise ValueError("Tesseract languages are not installed: " + ", ".join(missing))

    def recognize(self, path: Path, page_number: int,
            width_pt: Decimal, height_pt: Decimal) -> OcrResult:
        document = pdfium.PdfDocument(path)
        page = None
        bitmap = None
        image: Image.Image | None = None
        try:
            if page_number < 1 or page_number > len(document):
                raise ValueError(f"La página OCR {page_number} no existe en el PDF")
            page = document[page_number - 1]
            bitmap = page.render(
                scale=self.render_dpi / 72.0,
                grayscale=True,
                optimize_mode="print",
            )
            image = bitmap.to_pil()
            data = pytesseract.image_to_data(
                image,
                lang=self.language,
                config="--oem 1 --psm 3",
                output_type=pytesseract.Output.DICT,
                timeout=self.timeout_seconds,
            )
            lines = tesseract_lines(data, image.width, image.height, width_pt, height_pt)
            text = "\n".join(line.text for line in lines)
            confidence = weighted_confidence(lines)
            return OcrResult(
                text=text,
                lines=lines,
                confidence=confidence,
                engine="TESSERACT",
                engine_version=self.engine_version,
                renderer="PDFIUM",
                renderer_version=self.renderer_version,
                render_dpi=self.render_dpi,
                language=self.language,
            )
        finally:
            if image is not None:
                image.close()
            if bitmap is not None:
                bitmap.close()
            if page is not None:
                page.close()
            document.close()


def tesseract_lines(data: dict[str, list[object]], image_width: int, image_height: int,
        width_pt: Decimal, height_pt: Decimal) -> tuple[OcrLine, ...]:
    if image_width <= 0 or image_height <= 0 or width_pt <= 0 or height_pt <= 0:
        raise ValueError("Las dimensiones del render OCR no son válidas")

    grouped: dict[tuple[int, int, int], list[tuple[int, str, float, int, int, int, int]]] = {}
    texts = data.get("text", [])
    for index, raw_text in enumerate(texts):
        text = str(raw_text or "").replace("\x00", "").strip()
        if not text:
            continue
        try:
            confidence = float(data["conf"][index])
            if confidence < 0:
                continue
            key = (
                int(data["block_num"][index]),
                int(data["par_num"][index]),
                int(data["line_num"][index]),
            )
            word = (
                int(data["word_num"][index]),
                text,
                min(100.0, max(0.0, confidence)),
                int(data["left"][index]),
                int(data["top"][index]),
                int(data["width"][index]),
                int(data["height"][index]),
            )
        except (KeyError, IndexError, TypeError, ValueError) as exception:
            raise ValueError("Tesseract devolvió datos de posición no válidos") from exception
        grouped.setdefault(key, []).append(word)

    scale_x = width_pt / Decimal(image_width)
    scale_y = height_pt / Decimal(image_height)
    lines: list[OcrLine] = []
    for words in grouped.values():
        words.sort(key=lambda word: (word[0], word[3], word[4]))
        text = " ".join(word[1] for word in words)
        left = min(word[3] for word in words)
        top = min(word[4] for word in words)
        right = max(word[3] + max(0, word[5]) for word in words)
        bottom = max(word[4] + max(0, word[6]) for word in words)
        character_count = sum(max(1, len(word[1])) for word in words)
        confidence = sum(Decimal(str(word[2])) * max(1, len(word[1])) for word in words)
        confidence /= Decimal(character_count)
        lines.append(OcrLine(
            text=text,
            x_min=point(left, scale_x, width_pt),
            y_min=point(top, scale_y, height_pt),
            x_max=point(right, scale_x, width_pt),
            y_max=point(bottom, scale_y, height_pt),
            confidence=decimal2(confidence),
        ))
    return tuple(lines)


def weighted_confidence(lines: tuple[OcrLine, ...]) -> Decimal:
    if not lines:
        return Decimal("0.00")
    characters = [max(1, sum(not char.isspace() for char in line.text)) for line in lines]
    weighted = sum(line.confidence * count for line, count in zip(lines, characters))
    return decimal2(weighted / Decimal(sum(characters)))


def point(pixel: int, scale: Decimal, maximum: Decimal) -> Decimal:
    return min(maximum, max(Decimal(0), Decimal(pixel) * scale)).quantize(Decimal("0.001"))


def decimal2(value: Decimal) -> Decimal:
    return min(Decimal(100), max(Decimal(0), value)).quantize(Decimal("0.01"))
