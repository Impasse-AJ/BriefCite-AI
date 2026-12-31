"""BriefCite document worker entry point and health endpoint."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ai_summary import (
    AnthropicProvider,
    MockAiProvider,
    SUMMARY_GENERATION_TIMEOUT_SECONDS,
    SectionCatalog,
    SummaryProcessor,
)
from ocr import TesseractOcrEngine
from demo_raw_capture import DemoRawCapture
from processor import DEFAULT_OCR_IMAGE_AREA_MIN_RATIO, DatabaseConfig, DocumentProcessor


LOG = logging.getLogger("briefcite.worker")


def positive_integer(name: str, default: int) -> int:
    raw = os.getenv(name, str(default))
    try:
        value = int(raw)
    except ValueError as exception:
        raise ValueError(f"{name} must be an integer") from exception
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


def positive_float(name: str, default: float) -> float:
    raw = os.getenv(name, str(default))
    try:
        value = float(raw)
    except ValueError as exception:
        raise ValueError(f"{name} must be numeric") from exception
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


def ratio(name: str, default: float) -> float:
    value = positive_float(name, default)
    if value > 1:
        raise ValueError(f"{name} must be no greater than 1")
    return value


def boolean(name: str, default: bool = False) -> bool:
    raw = os.getenv(name, "true" if default else "false").strip().lower()
    if raw not in {"true", "false"}:
        raise ValueError(f"{name} must be true or false")
    return raw == "true"


@dataclass(frozen=True)
class WorkerConfig:
    database: DatabaseConfig
    documents_path: str
    native_text_min_chars: int
    poll_interval_seconds: float
    stale_after_seconds: int
    ocr_render_dpi: int
    ocr_language: str
    ocr_max_attempts: int
    ocr_page_timeout_seconds: int
    ocr_image_area_min_ratio: float
    ai_provider: str
    ai_model: str
    ai_effort: str
    anthropic_api_key: str
    ai_real_cases_approved: bool
    ai_summary_max_tokens: int
    ai_summary_stale_after_seconds: int
    ai_summary_sections_path: str
    ai_demo_raw_capture: bool

    @classmethod
    def from_environment(cls) -> "WorkerConfig":
        config = cls(
            database=DatabaseConfig(
                host=os.getenv("POSTGRES_HOST", "postgres"),
                port=positive_integer("POSTGRES_PORT", 5432),
                dbname=required_environment("POSTGRES_DB"),
                user=required_environment("POSTGRES_USER"),
                password=required_environment("POSTGRES_PASSWORD"),
            ),
            documents_path=os.getenv("DOCUMENTS_PATH", "/app/documents"),
            native_text_min_chars=positive_integer("NATIVE_TEXT_MIN_CHARS", 20),
            poll_interval_seconds=positive_float("WORKER_POLL_INTERVAL_SECONDS", 5.0),
            stale_after_seconds=positive_integer("WORKER_STALE_AFTER_SECONDS", 1800),
            ocr_render_dpi=positive_integer("OCR_RENDER_DPI", 300),
            ocr_language=os.getenv("OCR_LANGUAGE", "spa").strip(),
            ocr_max_attempts=positive_integer("OCR_MAX_ATTEMPTS", 3),
            ocr_page_timeout_seconds=positive_integer("OCR_PAGE_TIMEOUT_SECONDS", 120),
            ocr_image_area_min_ratio=ratio(
                "OCR_IMAGE_AREA_MIN_RATIO", DEFAULT_OCR_IMAGE_AREA_MIN_RATIO
            ),
            ai_provider=os.getenv("AI_PROVIDER", "mock").strip().lower(),
            ai_model=os.getenv("AI_MODEL", "claude-opus-5-5").strip(),
            ai_effort=choice(
                "AI_EFFORT", "high", {"low", "medium", "high", "xhigh", "max"}
            ),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
            ai_real_cases_approved=boolean("AI_REAL_CASES_APPROVED"),
            ai_summary_max_tokens=positive_integer("AI_SUMMARY_MAX_TOKENS", 32000),
            ai_summary_stale_after_seconds=positive_integer(
                "AI_SUMMARY_STALE_AFTER_SECONDS", 1800
            ),
            ai_summary_sections_path=os.getenv(
                "AI_SUMMARY_SECTIONS_PATH", "/app/summary-sections.json"
            ),
            ai_demo_raw_capture=boolean("AI_DEMO_RAW_CAPTURE"),
        )
        # Leave ten minutes after the hard request deadline for verification and
        # the final database transaction before another worker may rescue a job.
        if (config.ai_provider == "anthropic"
                and config.ai_summary_stale_after_seconds < SUMMARY_GENERATION_TIMEOUT_SECONDS + 600):
            raise ValueError("AI_SUMMARY_STALE_AFTER_SECONDS must be at least 1800 for Anthropic")
        return config


def required_environment(name: str) -> str:
    value = os.getenv(name)
    if value is None or not value.strip():
        raise ValueError(f"{name} must be set")
    return value


def choice(name: str, default: str, allowed: set[str]) -> str:
    value = os.getenv(name, default).strip().lower()
    if value not in allowed:
        raise ValueError(f"{name} must be one of: {', '.join(sorted(allowed))}")
    return value


class HealthState:
    def __init__(self) -> None:
        self._ready = False
        self._lock = threading.Lock()

    def set_ready(self, ready: bool) -> None:
        with self._lock:
            self._ready = ready

    def is_ready(self) -> bool:
        with self._lock:
            return self._ready


class HealthHandler(BaseHTTPRequestHandler):
    state: HealthState

    def do_GET(self) -> None:
        if self.path != "/health":
            self.send_error(404)
            return
        ready = self.state.is_ready()
        payload = json.dumps({"status": "ok" if ready else "starting"}).encode()
        self.send_response(200 if ready else 503)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        return


def start_health_server(state: HealthState) -> ThreadingHTTPServer:
    handler = type("BoundHealthHandler", (HealthHandler,), {"state": state})
    server = ThreadingHTTPServer(("0.0.0.0", 8081), handler)
    threading.Thread(target=server.serve_forever, name="health-server", daemon=True).start()
    return server


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    config = WorkerConfig.from_environment()
    ocr_engine = TesseractOcrEngine(
        render_dpi=config.ocr_render_dpi,
        language=config.ocr_language,
        timeout_seconds=config.ocr_page_timeout_seconds,
    )
    processor = DocumentProcessor(
        database=config.database,
        documents_root=config.documents_path,
        native_text_min_chars=config.native_text_min_chars,
        stale_after_seconds=config.stale_after_seconds,
        ocr_engine=ocr_engine,
        ocr_max_attempts=config.ocr_max_attempts,
        ocr_image_area_min_ratio=config.ocr_image_area_min_ratio,
    )
    if config.ai_provider == "mock":
        ai_provider = MockAiProvider()
    elif config.ai_provider == "anthropic":
        ai_provider = AnthropicProvider(
            api_key=config.anthropic_api_key,
            model=config.ai_model,
            max_tokens=config.ai_summary_max_tokens,
            effort=config.ai_effort,
        )
    else:
        raise ValueError("AI_PROVIDER must be mock or anthropic")
    summary_processor = SummaryProcessor(
        database=config.database,
        provider=ai_provider,
        sections=SectionCatalog.load(config.ai_summary_sections_path),
        stale_after_seconds=config.ai_summary_stale_after_seconds,
        real_cases_approved=config.ai_real_cases_approved,
        demo_raw_capture=DemoRawCapture(enabled=config.ai_demo_raw_capture),
    )
    state = HealthState()
    start_health_server(state)
    LOG.info("Document worker started")

    while True:
        try:
            processed_document = processor.process_next()
            processed_ocr = processor.process_next_ocr()
            processed_summary = summary_processor.process_next()
            state.set_ready(True)
            if not processed_document and not processed_ocr and not processed_summary:
                time.sleep(config.poll_interval_seconds)
        except Exception:
            state.set_ready(False)
            LOG.exception("Worker cycle failed; it will retry")
            time.sleep(config.poll_interval_seconds)


if __name__ == "__main__":
    main()
