"""PostgreSQL polling, native PDF text extraction, and page OCR orchestration."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Iterable
from uuid import UUID

import psycopg
from pdfminer.high_level import extract_pages
from pdfminer.layout import LTContainer, LTImage, LTItem, LTPage, LTTextLine
from psycopg.rows import dict_row

from ocr import OcrEngine, OcrLine, OcrResult, weighted_confidence


LOG = logging.getLogger("briefcite.worker.processor")
DEFAULT_OCR_IMAGE_AREA_MIN_RATIO = 0.08
TEXT_IMAGE_OVERLAP_RATIO = 0.5


@dataclass(frozen=True)
class DatabaseConfig:
    host: str
    port: int
    dbname: str
    user: str
    password: str

    def connect(self) -> psycopg.Connection:
        return psycopg.connect(
            host=self.host,
            port=self.port,
            dbname=self.dbname,
            user=self.user,
            password=self.password,
            connect_timeout=5,
        )


@dataclass(frozen=True)
class ClaimedDocument:
    id: UUID
    case_id: UUID
    storage_path: str
    attempt: int


@dataclass(frozen=True)
class ClaimedOcrPage:
    id: UUID
    document_id: UUID
    case_id: UUID
    storage_path: str
    page_number: int
    width: Decimal
    height: Decimal
    attempt: int


@dataclass(frozen=True)
class TextLine:
    text: str
    x_min: float
    y_min: float
    x_max: float
    y_max: float

    @property
    def height(self) -> float:
        return max(0.0, self.y_max - self.y_min)


@dataclass
class LineBand:
    anchor_y_min: float
    anchor_y_max: float
    lines: list[TextLine] = field(default_factory=list)

    def overlap_ratio(self, line: TextLine) -> float:
        overlap = min(self.anchor_y_max, line.y_max) - max(self.anchor_y_min, line.y_min)
        reference = min(self.anchor_y_max - self.anchor_y_min, line.height)
        return max(0.0, overlap) / reference if reference > 0 else 0.0


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    width: Decimal
    height: Decimal
    text: str
    char_count: int
    has_text_layer: bool
    requires_ocr: bool
    ocr_reason: str | None
    image_area_ratio: Decimal
    lines: tuple[TextLine, ...]


class StaleClaimError(RuntimeError):
    """The work attempt was superseded before it could replace any rows."""


class DocumentProcessor:
    def __init__(self, database: DatabaseConfig, documents_root: str | Path,
            native_text_min_chars: int = 20, stale_after_seconds: int = 1800,
            ocr_engine: OcrEngine | None = None, ocr_max_attempts: int = 3,
            ocr_image_area_min_ratio: float = DEFAULT_OCR_IMAGE_AREA_MIN_RATIO) -> None:
        if native_text_min_chars <= 0:
            raise ValueError("native_text_min_chars must be greater than zero")
        if stale_after_seconds <= 0:
            raise ValueError("stale_after_seconds must be greater than zero")
        if ocr_max_attempts <= 0:
            raise ValueError("ocr_max_attempts must be greater than zero")
        if ocr_image_area_min_ratio <= 0 or ocr_image_area_min_ratio > 1:
            raise ValueError("ocr_image_area_min_ratio must be between 0 and 1")
        self.database = database
        self.documents_root = Path(documents_root).absolute()
        self.native_text_min_chars = native_text_min_chars
        self.stale_after_seconds = stale_after_seconds
        self.ocr_engine = ocr_engine
        self.ocr_max_attempts = ocr_max_attempts
        self.ocr_image_area_min_ratio = ocr_image_area_min_ratio

    def process_next(self) -> bool:
        job = self.claim_next()
        if job is None:
            return False
        try:
            replaced = self.process_claim(job)
            if replaced:
                LOG.info("Processed document %s attempt %d", job.id, job.attempt)
            else:
                LOG.info("Ignored superseded document %s attempt %d", job.id, job.attempt)
        except Exception as exception:
            LOG.warning("Document %s attempt %d failed: %s",
                    job.id, job.attempt, type(exception).__name__)
            self.mark_error(job, exception)
        return True

    def claim_next(self) -> ClaimedDocument | None:
        with self.database.connect() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    "WITH stale AS (SELECT id FROM documents WHERE status = 'PROCESSING' "
                    "AND (processing_started_at IS NULL OR processing_started_at < "
                    "now() - (%s * interval '1 second')) "
                    "FOR UPDATE SKIP LOCKED) "
                    "UPDATE documents d SET status = 'RECEIVED', processing_started_at = NULL "
                    "FROM stale WHERE d.id = stale.id",
                    (self.stale_after_seconds,),
                )
                cursor.execute(
                    "WITH candidate AS ("
                    " SELECT id FROM documents WHERE status = 'RECEIVED'"
                    " ORDER BY created_at, id FOR UPDATE SKIP LOCKED LIMIT 1"
                    ") UPDATE documents d SET status = 'PROCESSING',"
                    " processing_started_at = now(), processing_error = NULL,"
                    " processing_attempts = d.processing_attempts + 1"
                    " FROM candidate c WHERE d.id = c.id"
                    " RETURNING d.id, d.case_id, d.storage_path, d.processing_attempts",
                )
                row = cursor.fetchone()
                if row is None:
                    return None
                return ClaimedDocument(
                    id=row["id"],
                    case_id=row["case_id"],
                    storage_path=row["storage_path"],
                    attempt=row["processing_attempts"],
                )

    def process_next_ocr(self) -> bool:
        if self.ocr_engine is None:
            return False
        job = self.claim_next_ocr()
        if job is None:
            return False
        try:
            original = self.safe_original(job)
            result = self.ocr_engine.recognize(
                original, job.page_number, job.width, job.height
            )
            replaced = self.replace_ocr(job, result)
            if replaced:
                LOG.info("Processed OCR page %s attempt %d", job.id, job.attempt)
            else:
                LOG.info("Ignored superseded OCR page %s attempt %d", job.id, job.attempt)
        except Exception as exception:
            LOG.warning("OCR page %s attempt %d failed: %s",
                    job.id, job.attempt, type(exception).__name__)
            self.mark_ocr_error(job, exception)
        return True

    def claim_next_ocr(self) -> ClaimedOcrPage | None:
        with self.database.connect() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    "WITH stale AS ("
                    " SELECT id, ocr_attempts FROM document_pages"
                    " WHERE ocr_status = 'PROCESSING'"
                    " AND (ocr_started_at IS NULL OR ocr_started_at <"
                    " now() - (%s * interval '1 second'))"
                    " FOR UPDATE SKIP LOCKED"
                    ") UPDATE document_pages p SET"
                    " ocr_status = CASE WHEN s.ocr_attempts >= %s THEN 'ERROR' ELSE 'PENDING' END,"
                    " ocr_started_at = NULL,"
                    " ocr_next_attempt_at = CASE WHEN s.ocr_attempts >= %s THEN NULL ELSE now() END,"
                    " ocr_error = CASE WHEN s.ocr_attempts >= %s"
                    " THEN COALESCE(p.ocr_error, 'El procesamiento OCR excedió el tiempo máximo')"
                    " ELSE p.ocr_error END"
                    " FROM stale s WHERE p.id = s.id",
                    (self.stale_after_seconds, self.ocr_max_attempts,
                     self.ocr_max_attempts, self.ocr_max_attempts),
                )
                cursor.execute(
                    "WITH candidate AS ("
                    " SELECT p.id FROM document_pages p"
                    " JOIN documents d ON d.id = p.document_id"
                    " WHERE p.requires_ocr AND p.ocr_status = 'PENDING'"
                    " AND p.ocr_attempts < %s"
                    " AND (p.ocr_next_attempt_at IS NULL OR p.ocr_next_attempt_at <= now())"
                    " AND d.status = 'PROCESSED'"
                    " ORDER BY d.created_at, p.page_number, p.id"
                    " FOR UPDATE OF p SKIP LOCKED LIMIT 1"
                    ") UPDATE document_pages p SET ocr_status = 'PROCESSING',"
                    " ocr_started_at = now(), ocr_next_attempt_at = NULL, ocr_error = NULL,"
                    " ocr_attempts = p.ocr_attempts + 1"
                    " FROM candidate c, documents d"
                    " WHERE p.id = c.id AND d.id = p.document_id"
                    " RETURNING p.id, p.document_id, d.case_id, d.storage_path,"
                    " p.page_number, p.width_pt, p.height_pt, p.ocr_attempts",
                    (self.ocr_max_attempts,),
                )
                row = cursor.fetchone()
                if row is None:
                    return None
                return ClaimedOcrPage(
                    id=row["id"],
                    document_id=row["document_id"],
                    case_id=row["case_id"],
                    storage_path=row["storage_path"],
                    page_number=row["page_number"],
                    width=row["width_pt"],
                    height=row["height_pt"],
                    attempt=row["ocr_attempts"],
                )

    def replace_ocr(self, job: ClaimedOcrPage, result: OcrResult) -> bool:
        with self.database.connect() as connection:
            with connection.cursor() as cursor:
                # Match the document -> page lock order used by native replacement.
                # The witness check, OCR block replacement, page update and document flag
                # are one transaction, so a stale worker cannot overwrite a newer result.
                cursor.execute(
                    "SELECT d.id FROM documents d JOIN document_pages p ON p.document_id = d.id "
                    "WHERE d.id = %s AND p.id = %s AND d.status = 'PROCESSED' FOR UPDATE OF d",
                    (job.document_id, job.id),
                )
                if cursor.fetchone() is None:
                    return False
                cursor.execute(
                    "SELECT id FROM document_pages WHERE id = %s AND requires_ocr "
                    "AND ocr_status = 'PROCESSING' AND ocr_attempts = %s FOR UPDATE",
                    (job.id, job.attempt),
                )
                if cursor.fetchone() is None:
                    return False

                native_rows = cursor.execute(
                    "SELECT text, x_min, y_min, x_max, y_max "
                    "FROM document_text_blocks WHERE page_id = %s "
                    "AND extraction_method = 'NATIVE' ORDER BY block_index",
                    (job.id,),
                ).fetchall()
                native_lines = tuple(TextLine(
                    text=row[0], x_min=float(row[1]), y_min=float(row[2]),
                    x_max=float(row[3]), y_max=float(row[4])
                ) for row in native_rows)
                ocr_lines = tuple(
                    line for line in result.lines
                    if not overlaps_any_native_line(line, native_lines)
                )
                combined_text = combined_page_text(native_lines, ocr_lines)
                confidence = weighted_confidence(ocr_lines)

                cursor.execute(
                    "DELETE FROM document_text_blocks "
                    "WHERE page_id = %s AND extraction_method = 'OCR'",
                    (job.id,),
                )
                if ocr_lines:
                    cursor.executemany(
                        "INSERT INTO document_text_blocks (page_id, block_index, text, "
                        "x_min, y_min, x_max, y_max, extraction_method, confidence) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, 'OCR', %s)",
                        [
                            (job.id, index, line.text, line.x_min, line.y_min,
                             line.x_max, line.y_max, line.confidence)
                            for index, line in enumerate(ocr_lines)
                        ],
                    )
                cursor.execute(
                    "UPDATE document_pages SET text = %s, char_count = %s,"
                    " ocr_status = 'PROCESSED', ocr_started_at = NULL,"
                    " ocr_next_attempt_at = NULL, ocr_processed_at = now(), ocr_error = NULL,"
                    " ocr_engine = %s, ocr_engine_version = %s, ocr_renderer = %s,"
                    " ocr_renderer_version = %s, ocr_render_dpi = %s, ocr_language = %s,"
                    " ocr_confidence = %s"
                    " WHERE id = %s AND ocr_status = 'PROCESSING' AND ocr_attempts = %s",
                    (combined_text, len(combined_text), result.engine, result.engine_version,
                     result.renderer, result.renderer_version, result.render_dpi,
                     result.language, confidence, job.id, job.attempt),
                )
                if cursor.rowcount != 1:
                    raise StaleClaimError("The OCR page claim was superseded")
                cursor.execute(
                    "UPDATE documents SET ocr_used = true WHERE id = %s",
                    (job.document_id,),
                )
        return True

    def mark_ocr_error(self, job: ClaimedOcrPage, exception: Exception) -> None:
        terminal = job.attempt >= self.ocr_max_attempts
        retry_delay = min(300, 30 * (2 ** max(0, job.attempt - 1)))
        with self.database.connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE document_pages SET ocr_status = %s, ocr_started_at = NULL,"
                    " ocr_next_attempt_at = CASE WHEN %s THEN NULL"
                    " ELSE now() + (%s * interval '1 second') END, ocr_error = %s"
                    " WHERE id = %s AND ocr_status = 'PROCESSING' AND ocr_attempts = %s",
                    ("ERROR" if terminal else "PENDING", terminal, retry_delay,
                     self.error_message(exception), job.id, job.attempt),
                )

    def process_claim(self, job: ClaimedDocument) -> bool:
        original = self.safe_original(job)
        with self.database.connect() as connection:
            with connection.cursor() as cursor:
                # The claim check, its row lock, all replacement writes, and the final
                # state transition share this transaction. A superseded worker therefore
                # cannot delete or insert a single page from an obsolete attempt.
                cursor.execute(
                    "SELECT id FROM documents WHERE id = %s AND status = 'PROCESSING' "
                    "AND processing_attempts = %s FOR UPDATE",
                    (job.id, job.attempt),
                )
                if cursor.fetchone() is None:
                    return False

                cursor.execute("DELETE FROM document_pages WHERE document_id = %s", (job.id,))
                page_count = 0
                for page in self.extract(original):
                    page_count += 1
                    cursor.execute(
                        "INSERT INTO document_pages (document_id, page_number, width_pt, height_pt, "
                        "char_count, has_text_layer, requires_ocr, ocr_reason, image_area_ratio, text, "
                        "ocr_status, ocr_next_attempt_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                        "CASE WHEN %s THEN now() ELSE NULL END) RETURNING id",
                        (job.id, page.page_number, page.width, page.height, page.char_count,
                         page.has_text_layer, page.requires_ocr, page.ocr_reason,
                         page.image_area_ratio, page.text,
                         "PENDING" if page.requires_ocr else "NOT_REQUIRED", page.requires_ocr),
                    )
                    page_id = cursor.fetchone()[0]
                    if page.lines:
                        cursor.executemany(
                            "INSERT INTO document_text_blocks (page_id, block_index, text, "
                            "x_min, y_min, x_max, y_max, extraction_method, confidence) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, 'NATIVE', NULL)",
                            [
                                (page_id, index, line.text, decimal3(line.x_min),
                                 decimal3(line.y_min), decimal3(line.x_max), decimal3(line.y_max))
                                for index, line in enumerate(page.lines)
                            ],
                        )
                if page_count == 0:
                    raise ValueError("El PDF no contiene páginas")

                cursor.execute(
                    "UPDATE documents SET page_count = %s, ocr_used = false, processed_at = now(), "
                    "status = 'PROCESSED', processing_started_at = NULL, processing_error = NULL "
                    "WHERE id = %s AND status = 'PROCESSING' AND processing_attempts = %s",
                    (page_count, job.id, job.attempt),
                )
                if cursor.rowcount != 1:
                    raise StaleClaimError("The processing claim was superseded")
        return True

    def mark_error(self, job: ClaimedDocument, exception: Exception) -> None:
        message = self.error_message(exception)
        with self.database.connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE documents SET status = 'ERROR', processing_started_at = NULL, "
                    "processing_error = %s WHERE id = %s AND status = 'PROCESSING' "
                    "AND processing_attempts = %s",
                    (message, job.id, job.attempt),
                )

    def extract(self, path: Path) -> Iterable[ExtractedPage]:
        for page_number, layout in enumerate(extract_pages(path), start=1):
            yield extract_page(
                layout,
                page_number,
                self.native_text_min_chars,
                self.ocr_image_area_min_ratio,
            )

    def safe_original(self, job: ClaimedDocument | ClaimedOcrPage) -> Path:
        document_id = job.document_id if isinstance(job, ClaimedOcrPage) else job.id
        expected_relative = PurePosixPath(
            "originals", str(job.case_id), f"{document_id}.pdf"
        )
        if PurePosixPath(job.storage_path) != expected_relative:
            raise ValueError("La ruta almacenada del documento no es válida")

        originals = self.documents_root / "originals"
        candidate = originals / str(job.case_id) / f"{document_id}.pdf"
        for component in (originals, candidate.parent, candidate):
            if component.is_symlink():
                raise ValueError("La ruta del documento contiene un enlace simbólico")
        resolved_originals = originals.resolve(strict=True)
        resolved_candidate = candidate.resolve(strict=True)
        if not resolved_candidate.is_relative_to(resolved_originals) or not resolved_candidate.is_file():
            raise ValueError("El fichero del documento no está disponible")
        return resolved_candidate

    def error_message(self, exception: Exception) -> str:
        detail = " ".join(str(exception).split())
        root = str(self.documents_root)
        if root:
            detail = detail.replace(root, "<documents>")
        message = f"{type(exception).__name__}: {detail}" if detail else type(exception).__name__
        return message[:2000]


def extract_page(page: LTPage, page_number: int, minimum_chars: int,
        image_area_min_ratio: float = DEFAULT_OCR_IMAGE_AREA_MIN_RATIO) -> ExtractedPage:
    x0, y0, x1, y1 = page.bbox
    width = x1 - x0
    height = y1 - y0
    if width <= 0 or height <= 0:
        raise ValueError(f"La página {page_number} tiene dimensiones no válidas")

    lines: list[TextLine] = []
    image_rectangles: list[tuple[float, float, float, float]] = []
    for item in walk_layout(page):
        if isinstance(item, LTTextLine):
            text = item.get_text().replace("\x00", "").rstrip("\r\n")
            if not text.strip():
                continue
            lx0, ly0, lx1, ly1 = to_top_left_rectangle(item.bbox, page.bbox)
            lines.append(TextLine(
                text=text.strip(),
                x_min=lx0,
                y_min=ly0,
                x_max=lx1,
                y_max=ly1,
            ))
        elif isinstance(item, LTImage):
            rectangle = to_top_left_rectangle(item.bbox, page.bbox)
            if rectangle[2] > rectangle[0] and rectangle[3] > rectangle[1]:
                image_rectangles.append(rectangle)

    ordered_lines, page_text = order_lines(lines)
    useful_characters = sum(not character.isspace() for character in page_text)
    ratio = rectangle_union_area(image_rectangles) / (width * height)
    if useful_characters < minimum_chars:
        ocr_reason = "NO_NATIVE_TEXT"
    elif image_without_native_text(
            ordered_lines, image_rectangles, width * height,
            image_area_min_ratio, minimum_chars):
        ocr_reason = "IMAGE_WITHOUT_NATIVE_TEXT"
    else:
        ocr_reason = None
    return ExtractedPage(
        page_number=page_number,
        width=decimal3(width),
        height=decimal3(height),
        text=page_text,
        char_count=len(page_text),
        has_text_layer=useful_characters > 0,
        requires_ocr=ocr_reason is not None,
        ocr_reason=ocr_reason,
        image_area_ratio=Decimal(f"{clamp(ratio, 0.0, 1.0):.5f}"),
        lines=tuple(ordered_lines),
    )


def line_covered_by_images(line: TextLine,
        images: list[tuple[float, float, float, float]]) -> bool:
    line_rectangle = (line.x_min, line.y_min, line.x_max, line.y_max)
    line_area = rectangle_area(line_rectangle)
    if line_area <= 0:
        return False
    intersections = [intersection(line_rectangle, image) for image in images]
    covered = rectangle_union_area([rectangle for rectangle in intersections if rectangle])
    return covered / line_area >= TEXT_IMAGE_OVERLAP_RATIO


def image_without_native_text(lines: list[TextLine],
        images: list[tuple[float, float, float, float]], page_area: float,
        minimum_image_ratio: float, minimum_chars: int) -> bool:
    if page_area <= 0:
        return False
    for image in images:
        if rectangle_area(image) / page_area < minimum_image_ratio:
            continue
        characters = sum(
            sum(not character.isspace() for character in line.text)
            for line in lines
            if line_covered_by_images(line, [image])
        )
        if characters < minimum_chars:
            return True
    return False


def to_top_left_rectangle(box: tuple[float, float, float, float],
        page_box: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    page_x0, page_y0, page_x1, page_y1 = page_box
    box_x0, box_y0, box_x1, box_y1 = box
    width = page_x1 - page_x0
    height = page_y1 - page_y0
    return (
        clamp(box_x0 - page_x0, 0.0, width),
        clamp(page_y1 - box_y1, 0.0, height),
        clamp(box_x1 - page_x0, 0.0, width),
        clamp(page_y1 - box_y0, 0.0, height),
    )


def overlaps_any_native_line(ocr_line: OcrLine, native_lines: tuple[TextLine, ...]) -> bool:
    ocr_rectangle = (
        float(ocr_line.x_min), float(ocr_line.y_min),
        float(ocr_line.x_max), float(ocr_line.y_max),
    )
    ocr_area = rectangle_area(ocr_rectangle)
    if ocr_area <= 0:
        return False
    for native in native_lines:
        native_rectangle = (native.x_min, native.y_min, native.x_max, native.y_max)
        native_area = rectangle_area(native_rectangle)
        if native_area <= 0:
            continue
        shared = intersection(ocr_rectangle, native_rectangle)
        if (shared and rectangle_area(shared) / min(ocr_area, native_area)
                >= TEXT_IMAGE_OVERLAP_RATIO):
            return True
    return False


def combined_page_text(native_lines: tuple[TextLine, ...],
        ocr_lines: tuple[OcrLine, ...]) -> str:
    combined = list(native_lines)
    combined.extend(TextLine(
        text=line.text,
        x_min=float(line.x_min),
        y_min=float(line.y_min),
        x_max=float(line.x_max),
        y_max=float(line.y_max),
    ) for line in ocr_lines)
    return order_lines(combined)[1]


def rectangle_area(rectangle: tuple[float, float, float, float]) -> float:
    return max(0.0, rectangle[2] - rectangle[0]) * max(0.0, rectangle[3] - rectangle[1])


def intersection(first: tuple[float, float, float, float],
        second: tuple[float, float, float, float]) -> tuple[float, float, float, float] | None:
    rectangle = (
        max(first[0], second[0]),
        max(first[1], second[1]),
        min(first[2], second[2]),
        min(first[3], second[3]),
    )
    return rectangle if rectangle[2] > rectangle[0] and rectangle[3] > rectangle[1] else None


def walk_layout(item: LTItem) -> Iterable[LTItem]:
    if isinstance(item, (LTTextLine, LTImage)):
        yield item
        return
    if isinstance(item, LTContainer):
        for child in item:
            yield from walk_layout(child)


def order_lines(lines: list[TextLine]) -> tuple[list[TextLine], str]:
    """Order lines in visual rows, tolerating different baselines in one row."""
    bands: list[LineBand] = []
    for line in sorted(lines, key=lambda item: (item.y_min, item.x_min, item.y_max)):
        matching = [band for band in bands if band.overlap_ratio(line) > 0.5]
        if matching:
            band = max(matching, key=lambda candidate: candidate.overlap_ratio(line))
            band.lines.append(line)
        else:
            bands.append(LineBand(line.y_min, line.y_max, [line]))

    bands.sort(key=lambda band: (band.anchor_y_min, min(line.x_min for line in band.lines)))
    ordered: list[TextLine] = []
    row_texts: list[str] = []
    for band in bands:
        row = sorted(band.lines, key=lambda item: (item.x_min, item.y_min))
        ordered.extend(row)
        row_texts.append(" ".join(line.text for line in row))
    return ordered, "\n".join(row_texts)


def rectangle_union_area(rectangles: list[tuple[float, float, float, float]]) -> float:
    if not rectangles:
        return 0.0
    x_values = sorted({coordinate for rectangle in rectangles for coordinate in (rectangle[0], rectangle[2])})
    area = 0.0
    for left, right in zip(x_values, x_values[1:]):
        if right <= left:
            continue
        intervals = sorted(
            (bottom, top)
            for x_min, bottom, x_max, top in rectangles
            if x_min < right and x_max > left
        )
        covered = 0.0
        if intervals:
            current_bottom, current_top = intervals[0]
            for bottom, top in intervals[1:]:
                if bottom <= current_top:
                    current_top = max(current_top, top)
                else:
                    covered += current_top - current_bottom
                    current_bottom, current_top = bottom, top
            covered += current_top - current_bottom
        area += (right - left) * covered
    return area


def decimal3(value: float) -> Decimal:
    return Decimal(f"{value:.3f}")


def clamp(value: float, minimum: float, maximum: float) -> float:
    return min(maximum, max(minimum, value))
