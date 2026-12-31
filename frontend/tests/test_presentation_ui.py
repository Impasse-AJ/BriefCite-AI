"""Frontend enum contract and Madrid rendering, with synthetic data and no external network.

Run: python3 -m unittest discover -s frontend/tests -p 'test_*ui.py' -v
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import unittest

import test_summary_gap_ui as browser_helpers
from test_summary_gap_ui import request

ROOT = Path(__file__).resolve().parents[2]


def sql_enum_contracts():
    """Read every finite enum CHECK from the actual backend migrations, not a test copy."""
    contracts = []
    for path in sorted((ROOT / "backend/src/main/resources/db/migration/common").glob("V*.sql")):
        source = path.read_text()
        for match in re.finditer(r"\b([a-z_]+)\s+IN\s*\(\s*((?:'[^']*'\s*,?\s*)+)\)", source):
            column, raw = match.groups()
            values = re.findall(r"'([^']*)'", raw)
            if not all(re.fullmatch(r"[A-Z][A-Z0-9_]*", value) for value in values):
                continue
            contracts.append((path.name, column, values))
    return contracts


def backend_templates():
    source = (ROOT / "backend/src/main/java/com/briefcite/api/StageTemplateCatalog.java").read_text()
    templates = []
    for match in re.finditer(r'template\((.*?)\)', source, re.S):
        values = re.findall(r'"([^"\\]*(?:\\.[^"\\]*)*)"', match.group(1))
        if len(values) == 7:
            templates.append(dict(zip(["type", "label", "route", "routeLabel", "step", "stepLabel",
                "defaultAuthority"], values)))
    return templates


class PresentationBrowserTest(unittest.TestCase):
    cleanup = classmethod(browser_helpers.GapCitationBrowserTest.cleanup.__func__)
    execute = classmethod(browser_helpers.GapCitationBrowserTest.execute.__func__)
    wait_for = classmethod(browser_helpers.GapCitationBrowserTest.wait_for.__func__)
    open_group_detail = browser_helpers.GapCitationBrowserTest.open_group_detail
    close_source_dialogs = browser_helpers.GapCitationBrowserTest.close_source_dialogs

    @classmethod
    def setUpClass(cls):
        # The UI must remain Madrid-local even for a browser running in Hawaii.
        previous = os.environ.get("TZ")
        os.environ["TZ"] = "Pacific/Honolulu"
        try:
            browser_helpers.GapCitationBrowserTest.setUpClass.__func__(cls)
        finally:
            if previous is None:
                del os.environ["TZ"]
            else:
                os.environ["TZ"] = previous

    def setUp(self):
        request(f"{self.driver_url}/session/{self.session}/url", "POST", {
            "url": f"http://127.0.0.1:{self.frontend_port}/tests/presentation.html"})
        self.wait_for("document.querySelectorAll('.summary-statement').length === 4 && window.presentation")

    def test_all_backend_enum_values_have_labels(self):
        mappings = {
            "role": "roleLabels", "case_type": "matterLabels", "status": "statusLabels",
            "outcome_assessment": "assessmentLabels", "termination_type": "terminationLabels",
            "direction": "directionLabels", "channel": "channelLabels", "counterparty_type": "waitingForLabels",
            "kind": "actionKindLabels", "deadline_type": "deadlineTypeLabels", "waiting_for": "waitingForLabels",
            "source": "documentSourceLabels", "extraction_method": "extractionMethodLabels",
            "ocr_status": "statusLabels", "ocr_reason": "ocrReasonLabels",
            "stage_type": "type", "route": "route",
        }
        templates = backend_templates()
        self.assertEqual(len(templates), 11)
        contracts = sql_enum_contracts()
        self.assertGreater(len(contracts), 20)
        checked = 0
        for path, column, values in contracts:
            with self.subTest(migration=path, column=column):
                self.assertIn(column, mappings, "New backend enum needs a frontend label contract")
                field = mappings[column]
                expression = (f"window.presentation.stageLabels({json.dumps(templates)}, '{field}')"
                    if field in {"type", "route", "step"} else f"window.presentation.{field}")
                labels = self.execute(f"return {expression}")
                for value in values:
                    self.assertTrue(labels.get(value), f"{column}.{value} lacks Spanish label")
                    self.assertNotEqual(labels[value], value)
                    checked += 1
        for field in ["type", "route", "step"]:
            labels = self.execute(f"return window.presentation.stageLabels({json.dumps(templates)}, '{field}')")
            self.assertTrue(all(labels.get(template[field]) != template[field] for template in templates))
        self.assertGreater(checked, 100)
        service = (ROOT / "backend/src/main/java/com/briefcite/api/TrackingService.java").read_text()
        categories = re.findall(r"SELECT \d+(?: AS priority)?, '([A-Z_]+)'", service)
        self.assertEqual(len(categories), 7)
        labels = self.execute("return window.presentation.attentionLabels")
        self.assertTrue(all(labels.get(value) and labels[value] != value for value in categories))
        self.assertEqual(self.execute("return window.presentation.label({}, 'NEW_INTERNAL_ENUM')"), "Sin clasificar")
        text = self.execute("return window.presentation.readableGeneratedText('Paso: UNKNOWN_STEP. Estado: FUTURE_STATUS.', [])")
        self.assertEqual(text, "Paso: Sin clasificar. Estado: Sin clasificar.")
        for field in ["Tipo", "Tipo de plazo", "Interlocutor", "Valoración", "Forma de terminación"]:
            with self.subTest(field=field):
                text = self.execute(f"return window.presentation.readableGeneratedText('{field}: FUTURE_KIND.', [])")
                self.assertEqual(text, f"{field}: Sin clasificar.")
        # Fuente is also free-form legal provenance, not necessarily an enum.
        # Preserve document references rather than treating DOC as an enum key.
        self.assertEqual(self.execute("return window.presentation.readableGeneratedText('Fuente: DOC-01.', [])"),
            "Fuente: DOC-01.")

    def test_waiting_recipient_contractions(self):
        recipients = {
            "COURT": ("al juzgado", "del juzgado"),
            "CLIENT": ("al cliente", "del cliente"),
            "BANK": ("al banco", "del banco"),
            "AUTHORITY": ("al organismo", "del organismo"),
            "EXPERT": ("al perito", "del perito"),
            "COUNTERPARTY": ("a la otra parte", "de la otra parte"),
            "PLATFORM": ("a la plataforma", "de la plataforma"),
            "OTHER": ("a un tercero", "de un tercero"),
        }
        for recipient, (to_text, from_text) in recipients.items():
            with self.subTest(recipient=recipient):
                self.assertEqual(self.execute(
                    f"return window.presentation.waitingForLabel('{recipient}')"), to_text)
                self.assertEqual(self.execute(
                    f"return window.presentation.waitingForLabel('{recipient}', 'de')"), from_text)
                self.assertEqual(self.execute(
                    f"return window.presentation.readableGeneratedText('Esperando a {recipient}. Espera de {recipient}.', [])"),
                    f"Esperando {to_text}. Espera {from_text}.")
        self.execute("document.querySelector('[data-statement-id=\"statement-wait\"] .summary-reference-button').click()")
        self.open_group_detail()
        self.wait_for("document.querySelector('dialog[open] .citation-details') !== null")
        recipient = self.execute("""const row=[...document.querySelectorAll('dialog[open] .citation-details > div')]
            .find(row=>row.querySelector('dt').textContent==='Se espera');
            return row?.querySelector('dd').textContent;""")
        self.assertEqual(recipient, "al banco")

    def test_non_mock_tracking_dialog_labels_and_dates(self):
        text = self.execute("return document.querySelector('.summary-statement').textContent")
        self.assertIn("Reclamación bancaria", text)
        self.assertIn("28 oct 2022", text)
        self.assertNotIn("BANK_CLAIM", text)
        self.assertNotIn("2026-10-13T", text)
        self.execute("document.querySelector('.summary-reference-button').click()")
        self.open_group_detail()
        self.wait_for("document.querySelector('[role=dialog]') !== null")
        text = self.execute("return document.querySelector('[role=dialog]').textContent")
        for internal in ["BANK_CLAIM", "EXTRAJUDICIAL", "BANK_CUSTOMER_SERVICE", "COMPLETED", "2022-10-"]:
            self.assertNotIn(internal, text)
        self.assertIn("Reclamación bancaria", text)
        self.assertIn("4 oct 2022", text)
        self.assertIn("28 oct 2022", text)
        self.assertNotIn("2:00", text)
        self.assertIn("Fuente verificada", text)
        self.assertIn("Respuesta recibida", text)
        self.assertEqual(self.execute("return window.presentation.readableGeneratedText('X'.repeat(500), [])"), "X" * 500)
        self.close_source_dialogs()
        self.execute("document.querySelectorAll('.summary-reference-button')[1].click()")
        self.open_group_detail()
        self.wait_for("document.querySelector('[role=dialog]') !== null")
        # Original document evidence must not be reformatted or translated.
        self.assertEqual(self.execute("return document.querySelector('.quoted-source mark').textContent"),
            "El registro original indica BANK_CLAIM a las 2026-10-13T10:00:00Z.")

    def test_calendar_days_and_real_timestamps_keep_different_precision(self):
        for timestamp in ["2022-10-04T00:00:00+00:00", "2022-10-04T00:00:00Z",
                "2022-10-04T00:00:00.000000Z"]:
            with self.subTest(timestamp=timestamp):
                self.assertEqual(self.execute(
                    f"return window.presentation.trackingDate('{timestamp}')"), "4 oct 2022")
                self.assertEqual(self.execute(
                    f"return window.presentation.readableGeneratedText('El trámite terminó el {timestamp}.', [])"),
                    "El trámite terminó el 4 oct 2022.")
        # A midnight with a nonzero microsecond is not the day-only convention.
        self.assertEqual(self.execute(
            "return window.presentation.trackingDate('2022-10-04T00:00:00.000001Z')"), "4 oct 2022, 2:00")
        # Known timestamps retain a real midnight in emails, receipts and timed deadlines.
        self.assertEqual(self.execute(
            "return window.presentation.dateTime('2022-10-04T00:00:00Z')"), "4 oct 2022, 2:00")
        for field in ["Inicio", "Fin", "Revisión", "Desde", "Fecha prevista"]:
            with self.subTest(field=field):
                self.assertEqual(self.execute(
                    f"return window.presentation.readableGeneratedText('{field}: 2022-10-04T10:30:00Z.', [])"),
                    f"{field}: 4 oct 2022.")
        for field in ["Fecha", "Vencimiento", "Fecha anotada", "Recepción", "Incorporado", "Respuesta registrada"]:
            with self.subTest(field=field):
                self.assertEqual(self.execute(
                    f"return window.presentation.readableGeneratedText('{field}: 2022-10-04T00:00:00Z.', [])"),
                    f"{field}: 4 oct 2022, 2:00.")
        self.execute("document.querySelectorAll('.summary-reference-button')[2].click()")
        self.open_group_detail()
        self.wait_for("document.querySelector('[role=dialog]') !== null")
        text = self.execute("return document.querySelector('[role=dialog]').textContent")
        self.assertIn("4 oct 2022", text)
        self.assertIn("28 oct 2022", text)
        self.assertNotIn("2:00", text)
        self.close_source_dialogs()
        self.execute("document.querySelectorAll('.summary-reference-button')[3].click()")
        self.open_group_detail()
        self.wait_for("document.querySelector('[role=dialog]') !== null")
        # The same UTC midnight in a communication represents an actual instant.
        text = self.execute("return document.querySelector('[role=dialog]').textContent")
        self.assertIn("4 oct 2022, 2:00", text)
        self.assertIn("Fecha: 4 oct 2022, 2:00", text)

    def test_madrid_dates_and_input_independent_of_browser_timezone(self):
        self.assertEqual(self.execute("return new Intl.DateTimeFormat().resolvedOptions().timeZone"), "Pacific/Honolulu")
        self.assertEqual(self.execute("return window.presentation.dateTime('2026-12-13T23:30:00Z')"), "14 dic 2026, 0:30")
        self.assertEqual(self.execute("return window.presentation.dateTime('2026-07-13T22:30:00Z')"), "14 jul 2026, 0:30")
        for local, expected in [("2026-01-13T10:30", "2026-01-13T09:30:00.000Z"),
                ("2026-07-13T10:30", "2026-07-13T08:30:00.000Z")]:
            self.assertEqual(self.execute(f"return window.presentation.toIso('{local}')"), expected)
        for local in ["2026-03-29T02:30", "2026-10-25T02:30"]:
            self.assertIn("cambio horario de Madrid", self.execute(
                f"try {{window.presentation.toIso('{local}'); return ''}} catch(e) {{return e.message}}"))
        text = self.execute("return window.presentation.readableGeneratedText('Revisar el 2026-10-18T18:54:54.365896+00:00 y el 2026-10-20.', [])")
        self.assertEqual(text, "Revisar el 18 oct 2026, 20:54 y el 20 oct 2026.")
        for timestamp in ["2026-10-18T18:54:54.365896Z", "2026-10-18T18:54:54.365896",
                "2026-10-18T18:54", "2026-10-18T20:54:54+02:00"]:
            with self.subTest(timestamp=timestamp):
                self.assertEqual(self.execute(
                    f"return window.presentation.readableGeneratedText('Revisar el {timestamp}.', [])"),
                    "Revisar el 18 oct 2026, 20:54.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
