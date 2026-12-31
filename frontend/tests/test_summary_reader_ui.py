"""Exercise the actual summary reader in isolated Firefox with synthetic records.

Run: python3 frontend/tests/test_summary_reader_ui.py
Screenshots/PDF: SUMMARY_READER_ARTIFACTS=docs/screenshots/summary-reader \
    python3 frontend/tests/test_summary_reader_ui.py
Existing Vite, Firefox and geckodriver are reused. No library is installed;
fetch is replaced by a local synthetic harness and rejects writes/generation.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import time
import unittest
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

FRONTEND = Path(__file__).resolve().parents[1]
ROOT = FRONTEND.parent


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request(url, method="GET", payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, method=method,
                headers={"Content-Type": "application/json"}), timeout=90) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise AssertionError(f"WebDriver HTTP {error.code}: {error.read().decode()}") from error


class SummaryReaderBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.processes, cls.session = [], None
        cls.addClassCleanup(cls.cleanup)
        cls.frontend_port, driver_port = free_port(), free_port()
        cls.driver_url = f"http://127.0.0.1:{driver_port}"
        cls.fixture_url = f"http://127.0.0.1:{cls.frontend_port}/tests/summary-reader.html"
        cached = sorted((Path.home() / ".cache/selenium/geckodriver").glob("**/geckodriver"))
        driver = shutil.which("geckodriver") or (str(cached[-1]) if cached else None)
        if not driver:
            raise RuntimeError("Existing geckodriver is required; no dependencies are downloaded")
        for arguments in [
            ["node", str(FRONTEND / "node_modules/vite/bin/vite.js"), "--host", "127.0.0.1",
                "--port", str(cls.frontend_port), "--strictPort"],
            [driver, "--allow-system-access", "--host", "127.0.0.1", "--port", str(driver_port)],
        ]:
            cls.processes.append(subprocess.Popen(arguments, cwd=FRONTEND,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                request(f"{cls.driver_url}/status")
                with urllib.request.urlopen(cls.fixture_url, timeout=1) as response:
                    assert response.status == 200
                break
            except (OSError, AssertionError, urllib.error.URLError):
                time.sleep(.1)
        else:
            raise RuntimeError("Local Vite/WebDriver servers did not start")
        result = request(f"{cls.driver_url}/session", "POST", {"capabilities": {
            "alwaysMatch": {"browserName": "firefox", "moz:firefoxOptions": {
                "binary": shutil.which("firefox"), "args": ["-headless"],
                "prefs": {"ui.prefersReducedMotion": 1},
            }}}})
        cls.session = result["value"]["sessionId"]
        cls.execute("document.documentElement.style.scrollBehavior = 'auto'")

    @classmethod
    def cleanup(cls):
        if cls.session:
            try:
                request(f"{cls.driver_url}/session/{cls.session}", "DELETE")
            except (OSError, AssertionError):
                pass
        for process in cls.processes:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    @classmethod
    def endpoint(cls, path, method="GET", payload=None):
        return request(f"{cls.driver_url}/session/{cls.session}/{path}", method, payload)["value"]

    @classmethod
    def execute(cls, script, args=None):
        return cls.endpoint("execute/sync", "POST", {"script": script, "args": args or []})

    @classmethod
    def wait_for(cls, expression, timeout=12):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if cls.execute(f"return Boolean({expression})"):
                return
            time.sleep(.05)
        raise AssertionError(f"Browser condition not met: {expression}")

    @classmethod
    def open_fixture(cls, role="LAWYER", fixture="long", width=1440, storage="clear"):
        cls.endpoint("window/rect", "POST", {"width": max(width, 600), "height": 1000})
        # Desktop Firefox imposes a 500px native window minimum. Size the isolated
        # content frame before mounting: initial mobile folding must use the
        # actual responsive viewport, not the width of the previous test.
        cls.endpoint("moz/context", "POST", {"context": "chrome"})
        try:
            cls.execute("const browser = gBrowser.selectedBrowser; for (const name of ['width','min-width','max-width']) browser.style.setProperty(name, arguments[0]+'px', 'important')", [width])
        finally:
            cls.endpoint("moz/context", "POST", {"context": "content"})
        cls.endpoint("url", "POST", {"url": cls.fixture_url + "?" + urllib.parse.urlencode({"role": role, "fixture": fixture, "storage": storage})})
        cls.wait_for("document.querySelector('[aria-label=\"Secciones del resumen\"]') !== null")
        cls.execute("document.documentElement.style.scrollBehavior='auto'")
        cls.wait_for(f"window.innerWidth === {width}")

    def setUp(self):
        self.open_fixture()

    def click_text(self, text):
        self.execute("const button = [...document.querySelectorAll('button')].find(item => item.textContent.trim() === arguments[0]); if (!button) throw Error('Missing button '+arguments[0]); button.click()", [text])

    def test_fixture_structure_attention_and_reading_order(self):
        structure = self.execute("return window.summaryReaderFixture.summary.content.sections.map(section => section.statements.length)")
        self.assertEqual(structure, [4, 8, 16, 8, 12, 10, 7, 7])
        rendered = self.execute("return [...document.querySelectorAll('.summary-statement[data-statement-id]')].map(item => item.dataset.statementId)")
        self.assertEqual(len(rendered), 72)
        self.assertEqual(len(set(rendered)), 72, "Attention items must not be repeated in Lagunas")
        self.assertEqual(self.execute("return document.querySelectorAll('#summary-attention .summary-statement[data-statement-id]').length"), 4)
        self.assertEqual(self.execute("return document.querySelectorAll('#summary-section-gaps .summary-statement[data-statement-id]').length"), 5)
        self.assertEqual(self.execute("return document.querySelectorAll('#summary-attention .summary-versions').length"), 1)
        self.assertEqual(self.execute("return document.querySelectorAll('#summary-attention .summary-attention-card').length"), 4)
        self.assertEqual(self.execute("return [...document.querySelectorAll('#summary-attention .summary-statement[data-statement-id]')].slice(0,2).map(item => item.dataset.statementId)"),
            ["gaps-1", "gaps-2"], "Differences between accounts must precede the review notices")
        self.assertEqual(self.execute("return [...document.querySelectorAll('.summary-reader-section-toggle')].length"), 8)
        self.assertFalse(self.execute("return document.body.innerText.includes('SECTION_TOO_LONG')"))

    def test_navigation_collapse_expand_and_review_shortcut(self):
        self.execute("document.querySelector('.summary-reader-nav a[href=\"#summary-section-facts\"]').click()")
        self.wait_for("document.querySelector('.summary-reader-nav [aria-current=\"location\"]').getAttribute('href') === '#summary-section-facts'")
        self.assertEqual(self.execute("return document.querySelectorAll('.summary-reader-nav [aria-current]').length"), 1)
        toggle = "document.querySelector('#summary-section-facts .summary-reader-section-toggle')"
        self.execute(f"{toggle}.click()")
        self.assertEqual(self.execute(f"return {toggle}.getAttribute('aria-expanded')"), "false")
        self.assertFalse(self.execute("return Boolean(document.querySelector('#summary-section-facts [data-statement-id]').getClientRects().length)"))
        self.click_text("Plegar todo")
        self.assertEqual(self.execute("return [...document.querySelectorAll('.summary-reader-section-toggle')].every(item => item.getAttribute('aria-expanded') === 'false')"), True)
        self.click_text("Desplegar todo")
        self.assertEqual(self.execute("return [...document.querySelectorAll('.summary-reader-section-toggle')].every(item => item.getAttribute('aria-expanded') === 'true')"), True)
        self.execute("[...document.querySelectorAll('button,a')].find(item => /requieren revisión/.test(item.textContent)).click()")
        self.wait_for("document.activeElement.closest('#summary-attention') !== null")

    def test_warning_details_restricted_to_admin(self):
        self.assertEqual(self.execute("return document.querySelectorAll('.summary-policy-mark').length"), 2)
        self.assertFalse(self.execute("return document.documentElement.outerHTML.includes(window.summaryReaderFixture.technicalWarning)"))
        self.assertEqual(self.execute("return document.querySelectorAll('.summary-admin-diagnostics').length"), 0)
        self.open_fixture(role="ADMIN")
        self.assertGreater(self.execute("return document.querySelectorAll('details.summary-admin-diagnostics').length"), 0)
        self.assertFalse(self.execute("return [...document.querySelectorAll('details.summary-admin-diagnostics')].some(item => item.open)"))
        self.assertFalse(self.execute("return document.body.innerText.includes(window.summaryReaderFixture.technicalWarning)"))
        self.execute("[...document.querySelectorAll('details.summary-admin-diagnostics')].find(item => item.textContent.includes(window.summaryReaderFixture.technicalWarning)).open = true")
        self.assertTrue(self.execute("return document.body.innerText.includes(window.summaryReaderFixture.technicalWarning)"))

    def test_presentation_helpers_and_immutable_input(self):
        results = self.execute("""const h=window.summaryReaderFixture.presentation; return {
            leading:h.leadingChronologyDate('El 4 de marzo de 2026: El cliente reclama.'),
            numeric:h.leadingChronologyDate('04/03/2026: Se anotó la reclamación.'),
            dotted:h.leadingChronologyDate('4.3.2026: Se anotó la reclamación.'),
            lowercase:h.leadingChronologyDate('4 de marzo de 2026: la clienta recibió un mensaje.'),
            timePrefix:h.leadingChronologyDate('A las 12:46 del 4 de marzo de 2026 la clienta recibió un mensaje.'),
            dangling:h.leadingChronologyDate('4 de marzo de 2026: A las 12:46 del'),
            invalid:h.leadingChronologyDate('31 de febrero de 2026: Imposible.'),
            noYear:h.leadingChronologyDate('4 de marzo: No consta el año.'),
            inside:h.leadingChronologyDate('La reclamación es de 4 de marzo de 2026.'),
            split:h.splitAttributedVersions('El cliente afirma que dio una clave; la entidad afirma que dio dos.'),
            uncertain:h.splitAttributedVersions('Los relatos tienen un alcance distinto y precisan contraste.'),
            same:h.splitAttributedVersions('El cliente afirma una cosa; el cliente afirma otra.'),
            inform:h.communicationPurpose('Puede informarse al cliente del estado.'),
            ask:h.communicationPurpose('Conviene pedirle el justificante.'),
            normal:h.communicationPurpose('Consta una comunicación del cliente.')
        }""")
        self.assertEqual(results["leading"], {"date": "4 mar 2026", "text": "El cliente reclama."})
        self.assertEqual(results["numeric"]["date"], "4 mar 2026")
        self.assertEqual(results["dotted"]["date"], "4 mar 2026")
        self.assertEqual(results["lowercase"]["text"], "La clienta recibió un mensaje.")
        self.assertEqual(results["timePrefix"], {"date": "4 mar 2026", "text": "A las 12:46 del 4 de marzo de 2026 la clienta recibió un mensaje."})
        self.assertEqual(results["dangling"]["text"], "4 de marzo de 2026: A las 12:46 del")
        for key in ("invalid", "noYear", "inside", "uncertain", "same", "normal"):
            self.assertIsNone(results[key], key)
        self.assertEqual([item["label"] for item in results["split"]], ["Según el cliente", "Según la entidad"])
        self.assertEqual(results["inform"], "inform")
        self.assertEqual(results["ask"], "ask")
        self.click_text("Plegar todo")
        self.click_text("Desplegar todo")
        self.execute("document.querySelector('.summary-reference-button').click()")
        self.wait_for("document.querySelector('.summary-source-panel[data-mode=context]') !== null")
        self.assertTrue(self.execute("return JSON.stringify(window.summaryReaderFixture.summary) === window.summaryReaderFixture.originalSerialized"))
        self.assertTrue(self.execute("return Object.isFrozen(window.summaryReaderFixture.summary.content.sections[0].statements[0])"))

    def test_empty_and_short_summaries(self):
        self.open_fixture(fixture="empty")
        self.assertEqual(self.execute("return document.querySelectorAll('.summary-reader-section-toggle').length"), 8)
        self.assertEqual(self.execute("return document.querySelectorAll('.summary-statement[data-statement-id]').length"), 0)
        self.assertIn("No hay información en esta sección.", self.execute("return document.body.innerText"))
        self.assertEqual(self.execute("return document.querySelectorAll('#summary-attention').length"), 0)
        self.open_fixture(fixture="short")
        self.assertEqual(self.execute("return document.querySelectorAll('.summary-statement[data-statement-id]').length"), 2)
        self.assertEqual(self.execute("return document.querySelectorAll('#summary-attention').length"), 0)

    def test_v10_executive_six_complete_sentences_on_mobile_and_desktop(self):
        capture_root = os.environ.get("SUMMARY_V10_ARTIFACTS")
        output = Path(capture_root) if capture_root else None
        if output and not output.is_absolute():
            output = ROOT / output
        if output:
            output.mkdir(parents=True, exist_ok=True)
        measurements = []
        for width in (360, 1440):
            with self.subTest(width=width):
                self.open_fixture(fixture="executive-six", width=width)
                title = self.execute("return document.querySelector('#summary-section-executive h3').textContent")
                self.assertIn("Situación del asunto", title)
                self.assertNotIn("tres líneas", title)
                geometry = self.execute("""const section=document.querySelector('#summary-section-executive');
                    const body=section.querySelector('.summary-reader-section-body');
                    const sectionRect=section.getBoundingClientRect();
                    const originals=window.summaryReaderFixture.summary.content.sections.find(item=>item.key==='executive').statements;
                    const statements=[...section.querySelectorAll('.summary-statement[data-statement-id]')];
                    return {width:innerWidth,documentWidth:document.documentElement.scrollWidth,
                        sectionHeight:sectionRect.height,sectionWidth:sectionRect.width,
                        expanded:section.querySelector('button').getAttribute('aria-expanded'),
                        bodyClientHeight:body.clientHeight,bodyScrollHeight:body.scrollHeight,
                        statements:statements.map((item,index)=>{
                            const copy=item.querySelector('.summary-statement-copy');
                            const rect=copy.getBoundingClientRect(),style=getComputedStyle(copy);
                            return {text:copy.textContent,expected:originals[index].text,
                                withinSection:rect.top>=sectionRect.top && rect.bottom<=sectionRect.bottom,
                                visible:copy.getClientRects().length>0,
                                overflow:style.overflow,lineClamp:style.webkitLineClamp,
                                cited:item.querySelectorAll('.summary-reference-button').length>0};
                        })};""")
                self.assertEqual(len(geometry["statements"]), 6)
                self.assertEqual(geometry["expanded"], "true")
                self.assertLessEqual(geometry["documentWidth"], width)
                self.assertLessEqual(geometry["bodyScrollHeight"], geometry["bodyClientHeight"] + 1)
                for statement in geometry["statements"]:
                    self.assertEqual(statement["text"], statement["expected"])
                    self.assertTrue(statement["withinSection"] and statement["visible"])
                    self.assertTrue(statement["cited"])
                    self.assertNotIn(statement["overflow"], ("hidden", "clip"))
                    self.assertIn(statement["lineClamp"], ("none", "", "0"))
                measurements.append(geometry)
                if output:
                    # Firefox clips element screenshots to the viewport when
                    # the element is taller than the window. Keep the tested
                    # width and give the six-statement block enough height so the
                    # capture includes its heading and all six statements.
                    self.endpoint("window/rect", "POST", {"width": max(width, 600), "height": 2000})
                    self.execute("document.activeElement?.blur(); scrollTo(0,0)")
                    self.wait_for("document.querySelector('#summary-section-executive').getBoundingClientRect().bottom < innerHeight")
                    element = self.endpoint("element", "POST", {
                        "using": "css selector", "value": "#summary-section-executive"})
                    element_id = element["element-6066-11e4-a52e-4f735466cecf"]
                    (output / f"situacion-del-asunto-{width}.png").write_bytes(
                        base64.b64decode(self.endpoint(f"element/{element_id}/screenshot")))
        if output:
            (output / "verification.json").write_text(json.dumps({
                "fixture": "Six complete fictitious executive statements; no production data or AI call.",
                "measurements": measurements,
            }, ensure_ascii=False, indent=2) + "\n")

    def test_mobile_initial_fold_desktop_open_and_saved_choice(self):
        self.open_fixture(width=360)
        self.assertEqual(self.execute("return [...document.querySelectorAll('.summary-reader-section-toggle[aria-expanded=true]')].map(item=>item.closest('[id]').id)"), ["summary-section-executive"])
        self.assertTrue(self.execute("return Boolean(document.querySelector('#summary-attention').getClientRects().length)"))
        self.assertEqual(self.execute("return document.querySelector('#summary-section-facts .summary-reader-section-toggle').getAttribute('aria-expanded')"), "false")
        self.assertIn("16", self.execute("return document.querySelector('#summary-section-facts .summary-reader-section-toggle').textContent"))
        self.execute("document.querySelector('#summary-section-facts .summary-reader-section-toggle').click()")
        self.open_fixture(width=360, storage="preserve")
        self.assertEqual(self.execute("return document.querySelector('#summary-section-facts .summary-reader-section-toggle').getAttribute('aria-expanded')"), "true")
        self.assertEqual(self.execute("return document.querySelector('#summary-section-evidence .summary-reader-section-toggle').getAttribute('aria-expanded')"), "false")
        for width in (768, 1440):
            self.open_fixture(width=width)
            self.assertTrue(self.execute("return [...document.querySelectorAll('.summary-reader-section-toggle')].every(item=>item.getAttribute('aria-expanded')==='true')"))

    def test_unavailable_or_corrupt_local_preferences_do_not_break_reader(self):
        self.open_fixture(width=360, storage="blocked")
        self.click_text("Desplegar todo")
        self.assertTrue(self.execute("return [...document.querySelectorAll('.summary-reader-section-toggle')].every(item=>item.getAttribute('aria-expanded')==='true')"))
        self.open_fixture(width=360)
        self.execute("localStorage.setItem('briefcite:summary-fold:v1:case-reader-fixture:summary-reader-fixture:mobile','{not JSON')")
        self.open_fixture(width=360, storage="preserve")
        self.assertEqual(self.execute("return document.querySelector('#summary-section-facts .summary-reader-section-toggle').getAttribute('aria-expanded')"), "false")

    def test_timeline_uppercase_and_undated_rows_keep_text_column(self):
        self.execute("document.querySelector('#summary-section-facts').scrollIntoView({block:'center'})")
        rows = self.execute("""return [...document.querySelectorAll('#summary-section-facts .summary-statement[data-statement-id]')].slice(0,4).map(item=>({
            id:item.dataset.statementId,timeline:item.classList.contains('summary-timeline-item'),
            left:item.querySelector('.summary-timeline-text')?.getBoundingClientRect().left,
            date:item.querySelector('.summary-timeline-date')?.textContent,
            copy:item.querySelector('.summary-statement-copy')?.textContent,
            dot:getComputedStyle(item.querySelector('.summary-timeline-text'),'::before').content}));""")
        self.assertTrue(all(row["timeline"] for row in rows))
        self.assertEqual(rows[0]["copy"][0], "L")
        self.assertEqual(rows[3]["date"], "")
        self.assertLess(max(row["left"] for row in rows)-min(row["left"] for row in rows), 1)
        self.assertTrue(all(row["dot"] not in (None, "none") for row in rows))

    def test_communication_labels_have_visible_separation(self):
        self.assertTrue(self.execute("""return [...document.querySelectorAll('.summary-communication-label')].every(label=>{
            const copy=label.parentElement.querySelector('.summary-statement-copy');
            if (!copy) return false;
            const range=document.createRange(); range.selectNodeContents(copy);
            const l=label.getBoundingClientRect(),c=range.getClientRects()[0];
            return c.top>=l.bottom || c.left-l.right>=2;
        });"""))

    def test_responsive_no_overflow_and_navigation_targets(self):
        for width in (360, 390, 768, 1024, 1280, 1440, 1920):
            with self.subTest(width=width):
                self.open_fixture(width=width)
                self.assertLessEqual(self.execute("return document.documentElement.scrollWidth"), width)
                targets = self.execute("return [...document.querySelectorAll('.summary-panel button:not(.summary-reference-button):not(.summary-reference-more), .summary-reader-nav a')].filter(item => item.getClientRects().length).map(item => ({text:item.textContent.trim(), width:item.getBoundingClientRect().width, height:item.getBoundingClientRect().height}))")
                self.assertFalse([target for target in targets if target["height"] < 43.9 or target["width"] < 43.9])
                self.assertEqual(self.execute("return getComputedStyle(document.querySelector('.summary-reader-nav')).flexDirection"),
                    "column" if width >= 1200 else "row")
                self.execute("document.querySelector('.summary-reader-nav a[href=\"#summary-section-facts\"]').click()")
                self.wait_for("document.querySelector('.summary-reader-nav [aria-current=\"location\"]').getAttribute('href') === '#summary-section-facts'")
                self.execute("document.querySelector('.summary-reference-button').click()")
                if width < 1200:
                    self.wait_for("document.querySelector('[role=dialog]') !== null")
                    self.assertLessEqual(self.execute("return document.documentElement.scrollWidth"), width)
                    self.execute("document.querySelector('[aria-label=\"Cerrar ventana\"]').click()")
                else:
                    self.wait_for("document.querySelector('.summary-source-panel[data-mode=context][data-pinned=true]') !== null")


if __name__ == "__main__":
    unittest.main(verbosity=2)
