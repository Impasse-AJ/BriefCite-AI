"""Check actual browser rendering with Firefox and standard-library WebDriver.

Run: python3 frontend/tests/test_summary_gap_ui.py
Requires existing frontend/node_modules, Firefox, and geckodriver. No browser
package is installed and all API data comes from the synthetic TSX harness.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import socket
import subprocess
import time
import unittest
import urllib.error
import urllib.request


FRONTEND = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request(url: str, method: str = "GET", payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=body, method=method,
            headers={"Content-Type": "application/json"}), timeout=10) as response:
        return json.load(response)


class GapCitationBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.processes = []
        cls.session = None
        cls.addClassCleanup(cls.cleanup)
        cls.frontend_port, driver_port = free_port(), free_port()
        cls.driver_url = f"http://127.0.0.1:{driver_port}"
        cached = sorted((Path.home() / ".cache/selenium/geckodriver").glob("**/geckodriver"))
        driver = shutil.which("geckodriver") or (str(cached[-1]) if cached else None)
        if not driver:
            raise RuntimeError("geckodriver is required; no dependencies are downloaded")
        for arguments in [
            ["node", str(FRONTEND / "node_modules/vite/bin/vite.js"), "--host", "127.0.0.1",
                "--port", str(cls.frontend_port), "--strictPort"],
            [driver, "--host", "127.0.0.1", "--port", str(driver_port)],
        ]:
            cls.processes.append(subprocess.Popen(arguments, cwd=FRONTEND,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                request(f"{cls.driver_url}/status")
                with urllib.request.urlopen(f"http://127.0.0.1:{cls.frontend_port}/tests/summary-gap.html",
                        timeout=1) as response:
                    assert response.status == 200
                break
            except (OSError, urllib.error.URLError):
                time.sleep(0.1)
        else:
            raise RuntimeError("Local Vite/WebDriver servers did not start")
        # geckodriver starts an isolated temporary Firefox profile. The active
        # user's browser session and credentials are never opened.
        result = request(f"{cls.driver_url}/session", "POST", {"capabilities": {
            "alwaysMatch": {"browserName": "firefox", "moz:firefoxOptions": {
                "binary": shutil.which("firefox"), "args": ["-headless"],
            }}
        }})
        cls.session = result["value"]["sessionId"]
        request(f"{cls.driver_url}/session/{cls.session}/window/rect", "POST", {"width": 1024, "height": 1000})
        cls.execute("return document.readyState")
        request(f"{cls.driver_url}/session/{cls.session}/url", "POST", {
            "url": f"http://127.0.0.1:{cls.frontend_port}/tests/summary-gap.html"})
        cls.wait_for("document.querySelectorAll('.summary-statement').length === 4")

    @classmethod
    def cleanup(cls):
        if cls.session:
            try:
                request(f"{cls.driver_url}/session/{cls.session}", "DELETE")
            except OSError:
                pass
        for process in cls.processes:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    @classmethod
    def execute(cls, script: str):
        return request(f"{cls.driver_url}/session/{cls.session}/execute/sync", "POST",
            {"script": script, "args": []})["value"]

    @classmethod
    def wait_for(cls, expression: str):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if cls.execute(f"return Boolean({expression})"):
                return
            time.sleep(0.05)
        raise AssertionError(f"Browser condition not met: {expression}")

    def close_source_dialogs(self):
        for _ in range(2):
            if not self.execute("return Boolean(document.querySelector('dialog[open]'))"):
                return
            self.execute("document.querySelector('dialog[open] [aria-label=\"Cerrar ventana\"]').click()")
        self.wait_for("!document.querySelector('dialog[open]')")

    def open_group_detail(self):
        self.wait_for("document.querySelector('dialog[open]') !== null")
        self.execute("""const button=[...document.querySelectorAll('dialog[open] button')]
            .find(b=>['Abrir documento','Ver detalle de la fuente'].includes(b.textContent.trim()));
            if(!button)throw Error('Missing grouped source detail action');button.click();""")
        self.wait_for("document.querySelector('.citation-details,.quoted-source') !== null")

    def test_gap_citations_render_and_open(self):
        rendered = self.execute("""return [...document.querySelectorAll('.summary-statement')].map(
            article => ({ id: article.dataset.statementId, text: article.textContent,
                buttons: article.querySelectorAll('.summary-reference-button').length,
                explanation: article.querySelector('.citation-explanation')?.textContent }));""")
        by_id = {entry["id"]: entry for entry in rendered}
        gap = by_id["gap-without-source"]
        self.assertEqual(gap["buttons"], 0)
        self.assertIn("Dato no localizado", gap["text"])
        self.assertNotIn("Sin fuente comprobable", gap["text"])
        self.assertNotIn("no incluye una fuente", gap["text"])
        self.assertEqual(by_id["gap-with-source"]["buttons"], 1)
        self.assertIsNone(by_id["gap-with-source"]["explanation"])
        unbacked = by_id["gap-with-unbacked-datum"]
        self.assertEqual(unbacked["buttons"], 1)
        self.assertIn("Requiere revisión", unbacked["text"])
        self.assertNotIn("Dato no encontrado en la fuente: 16:30", unbacked["text"])
        self.assertIn("requiere revisión manual", unbacked["explanation"])
        self.assertTrue(self.execute("""const button=document.querySelector('[data-statement-id="gap-with-invalid-source"] .summary-reference-button');
            return button.getAttribute('aria-label').includes('no verificada') && Boolean(button.querySelector('svg'));"""))

        self.execute("document.querySelector('[data-statement-id=\"gap-with-source\"] .summary-reference-button').click()")
        self.open_group_detail()
        self.wait_for("document.querySelector('.citation-page-match mark') !== null")
        self.assertIn("Fuente verificada", self.execute("return document.querySelector('[role=dialog]').textContent"))
        self.assertEqual(self.execute("return document.querySelector('.citation-page-match mark').textContent"),
            "El registro anota el envío de OTP a las 14:32.")
        self.close_source_dialogs()
        self.wait_for("document.querySelector('[role=dialog]') === null")
        self.execute("document.querySelector('[data-statement-id=\"gap-with-invalid-source\"] .summary-reference-button').click()")
        self.open_group_detail()
        self.wait_for("document.querySelector('[role=dialog]') !== null")
        self.assertIn("El texto citado no aparece en la fuente.",
            self.execute("return document.querySelector('[role=dialog]').textContent"))

    def test_provider_failures_describe_the_problem_without_blaming_documents(self):
        fixture_url = f"http://127.0.0.1:{self.frontend_port}/tests/summary-gap.html"
        try:
            for code, explanation in [
                ("provider_max_tokens", "La IA alcanzó el límite de longitud de la respuesta antes de terminar."),
                ("provider_timeout", "La generación superó el tiempo máximo permitido."),
                ("provider_malformed_response", "La respuesta de la IA no pudo interpretarse de forma segura."),
            ]:
                with self.subTest(code=code):
                    request(f"{self.driver_url}/session/{self.session}/url", "POST", {
                        "url": f"{fixture_url}?error={code}"})
                    self.wait_for("document.querySelector('.summary-failed') !== null")
                    rendered = self.execute("return document.querySelector('.summary-failed').textContent")
                    self.assertIn(explanation, rendered)
                    self.assertIn("No se ha guardado ningún resumen. Avise al administrador.", rendered)
                    self.assertNotIn("expediente era demasiado extenso", rendered)
                    self.assertNotIn(code, rendered)
                    self.assertEqual(self.execute("return document.querySelectorAll('.summary-statement').length"), 0)
        finally:
            request(f"{self.driver_url}/session/{self.session}/url", "POST", {"url": fixture_url})
            self.wait_for("document.querySelectorAll('.summary-statement').length === 4")


if __name__ == "__main__":
    unittest.main(verbosity=2)
