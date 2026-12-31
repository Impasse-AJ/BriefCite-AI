"""Full-app visual contract in isolated Firefox; entirely fictitious fetch data.

Run: python3 frontend/tests/test_visual_redesign_ui.py
Capture: GROUPED_SOURCES_ARTIFACTS=docs/screenshots/grouped-sources python3 frontend/tests/test_visual_redesign_ui.py
Uses the Firefox, geckodriver and Vite already installed. No packages, external
requests, production records, writes or AI generations are used.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import time
import unittest
import unicodedata
import urllib.parse
import urllib.error
import urllib.request

import test_summary_reader_ui as browser_tools

ROOT = browser_tools.ROOT


class VisualRedesignBrowserTest(unittest.TestCase):
    # Share the existing dependency-free WebDriver transport, not the earlier
    # presentation assertions. This suite mounts main.tsx and every real screen.
    endpoint = classmethod(browser_tools.SummaryReaderBrowserTest.endpoint.__func__)
    execute = classmethod(browser_tools.SummaryReaderBrowserTest.execute.__func__)
    wait_for = classmethod(browser_tools.SummaryReaderBrowserTest.wait_for.__func__)
    cleanup = classmethod(browser_tools.SummaryReaderBrowserTest.cleanup.__func__)

    @classmethod
    def setUpClass(cls):
        cls.processes, cls.session = [], None
        cls.addClassCleanup(cls.cleanup)
        cls.frontend_port, driver_port = browser_tools.free_port(), browser_tools.free_port()
        cls.driver_url = f"http://127.0.0.1:{driver_port}"
        cls.fixture_url = f"http://127.0.0.1:{cls.frontend_port}/tests/visual-redesign.html"
        cached = sorted((Path.home() / ".cache/selenium/geckodriver").glob("**/geckodriver"))
        driver = shutil.which("geckodriver") or (str(cached[-1]) if cached else None)
        if not driver: raise RuntimeError("Existing geckodriver is required; nothing is downloaded")
        for arguments in [
            ["node", str(browser_tools.FRONTEND / "node_modules/vite/bin/vite.js"), "--host", "127.0.0.1",
                "--port", str(cls.frontend_port), "--strictPort", "--config", "tests/visual-redesign.vite.ts"],
            [driver, "--allow-system-access", "--host", "127.0.0.1", "--port", str(driver_port)],
        ]:
            cls.processes.append(subprocess.Popen(arguments, cwd=browser_tools.FRONTEND,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                browser_tools.request(f"{cls.driver_url}/status")
                with urllib.request.urlopen(cls.fixture_url, timeout=1) as response: assert response.status == 200
                break
            except (OSError, AssertionError, urllib.error.URLError): time.sleep(.1)
        else: raise RuntimeError("Local Vite/WebDriver servers did not start")
        cls.session = browser_tools.request(f"{cls.driver_url}/session", "POST", {"capabilities": {
            "alwaysMatch": {"browserName": "firefox", "moz:firefoxOptions": {"binary": shutil.which("firefox"),
                "args": ["-headless"], "prefs": {"ui.prefersReducedMotion": 1}}}}})["value"]["sessionId"]

    @classmethod
    def open_fixture(cls, page="summary", width=1440, role="LAWYER", state="normal", fixture="real-shape", storage="clear", case_reference="BC-DEMO-006"):
        cls.endpoint("window/rect", "POST", {"width": max(width, 600), "height": 900})
        cls.endpoint("moz/context", "POST", {"context": "chrome"})
        try:
            cls.execute("const browser=gBrowser.selectedBrowser; for(const name of ['width','min-width','max-width']) browser.style.setProperty(name, arguments[0]+'px','important')", [width])
        finally:
            cls.endpoint("moz/context", "POST", {"context": "content"})
        cls.endpoint("url", "POST", {"url": cls.fixture_url + "?" + urllib.parse.urlencode({
            "page": page, "role": role, "state": state, "fixture": fixture, "storage": storage,
            "caseReference": case_reference})})
        try:
            cls.wait_for("window.visualRedesignFixture && document.querySelector('#root').children.length > 0")
        except AssertionError as error:
            raise AssertionError(str(error) + " Errors: " + str(cls.execute("return {errors:window.visualFixtureErrors,body:document.body.innerText,url:location.href}"))) from error
        cls.wait_for(f"innerWidth === {width}")
        # WebDriver's window rect includes browser chrome. Capture a true
        # 900px content viewport, rather than reporting the outer window height.
        content_height = cls.execute("return innerHeight")
        if content_height != 900:
            cls.endpoint("window/rect", "POST", {"width": max(width, 600), "height": 900 + (900 - content_height)})
        cls.wait_for("innerHeight === 900")
        if page == "login":
            cls.wait_for("document.querySelector('#email')")
        elif state == "error":
            cls.wait_for("document.querySelector('[role=alert]')")
        elif state != "loading":
            cls.wait_for("document.querySelector('.main-nav')")
            cls.wait_for("!document.body.innerText.includes('Cargando expedientes')")
            if page == "summary":
                cls.wait_for("document.querySelector('[aria-label=\"Secciones del resumen\"]')")
            elif page == "list":
                cls.wait_for("document.querySelector('table') || document.querySelector('.empty-state')")
            elif page == "panel":
                cls.wait_for("document.querySelector('.dashboard-section')")
        cls.execute("document.documentElement.style.scrollBehavior='auto'; document.documentElement.style.setProperty('--fixture-ready','1')")
        cls.endpoint("execute/async", "POST", {"script": "const done=arguments[arguments.length-1]; document.fonts.ready.then(()=>requestAnimationFrame(()=>requestAnimationFrame(done)))", "args": []})

    def click_text(self, text):
        self.execute("const b=[...document.querySelectorAll('button')].find(item=>item.textContent.trim()===arguments[0]); if(!b)throw Error('Missing button '+arguments[0]); b.click()", [text])

    def open_tab(self, tab):
        self.execute("document.querySelector('[role=tab][id=\"'+arguments[0]+'-tab\"]').click()", [tab])
        self.wait_for(f"document.getElementById('{tab}-tab').getAttribute('aria-selected')==='true'")
        if tab != "summary": self.wait_for(f"document.getElementById('{tab}-panel')")

    def test_detail_sections_and_document_upload_are_open_with_filets(self):
        for width in (390, 1440):
            self.open_fixture(width=width)
            for tab in ("documents", "tracking"):
                self.open_tab(tab)
                sections = self.execute("""return [...document.querySelectorAll('.detail-section,.upload-form')].map(x=>{
                  const s=getComputedStyle(x);
                  return {id:x.id||x.className,background:s.backgroundColor,left:s.borderLeftWidth,
                    right:s.borderRightWidth,borders:['Top','Right','Bottom','Left'].map(side=>parseFloat(s['border'+side+'Width'])),
                    paddingLeft:s.paddingLeft,paddingRight:s.paddingRight,shadow:s.boxShadow,radius:s.borderRadius};
                });""")
                self.assertGreaterEqual(len(sections), 2 if tab == "documents" else 5)
                for section in sections:
                    with self.subTest(width=width, tab=tab, section=section["id"]):
                        self.assertEqual(section["background"], "rgba(0, 0, 0, 0)")
                        self.assertEqual(section["left"], "0px")
                        self.assertEqual(section["right"], "0px")
                        self.assertFalse(all(border > 0 for border in section["borders"]), "Sections must not be enclosed cards")
                        self.assertEqual(section["shadow"], "none")
                        self.assertEqual(section["radius"], "0px")

    def test_waiting_recipient_contractions(self):
        self.open_fixture(page="panel")
        text = self.execute("return document.querySelector('.dashboard-grid').innerText")
        self.assertIn("Se espera al juzgado", text)
        self.assertNotRegex(text, r"\b(?:a|de)\s+el\b")
        self.open_fixture()
        self.open_tab("tracking")
        text = self.execute("return document.querySelector('.wait-item').innerText")
        self.assertIn("Esperando al juzgado", text)
        self.assertNotRegex(text, r"\b(?:a|de)\s+el\b")
        self.assertIn("al juzgado", self.execute("return document.querySelector('.tracking-overview').innerText"))

    def test_all_routes_are_real_application_with_synthetic_fetch_only(self):
        for page in ("login", "panel", "list", "summary"):
            with self.subTest(page=page):
                self.open_fixture(page=page)
                self.assertEqual(self.execute("return document.querySelector('.login-brand,.app-header .brand').textContent.trim()"), "BriefCite·AI")
                if page == "login":
                    self.assertEqual(self.execute("return document.querySelector('.login-brand').getAttribute('aria-label')"), "BriefCite AI")
                self.assertLessEqual(self.execute("return document.documentElement.scrollWidth"), 1440)
                self.assertTrue(self.execute("return window.visualRedesignFixture.requests.every(r=>r.path.startsWith('/api/') && r.method==='GET')"))
        self.assertEqual(self.execute("return window.visualRedesignFixture.summary.content.sections.reduce((n,s)=>n+s.statements.length,0)"), 57)
        self.assertEqual(self.execute("return document.querySelectorAll('.summary-statement[data-statement-id]').length"), 57)
        self.assertEqual(self.execute("return window.visualRedesignFixture.summary.content.sections.flatMap(s=>s.statements).filter(s=>s.statementKind==='CONTRADICTION').length"), 0)

    def test_app_loading_error_empty_and_login_error_states(self):
        self.open_fixture(page="panel", state="loading")
        self.assertTrue(self.execute("return Boolean(document.querySelector('.skeleton,[aria-busy=true],[role=status]'))"))
        self.open_fixture(page="panel", state="error")
        self.assertIn("cargar", self.execute("return document.querySelector('[role=alert]').textContent").lower())
        self.open_fixture(page="panel", state="empty")
        empty_backgrounds = self.execute("return [...document.querySelectorAll('.dashboard-section .empty-state')].map(x=>getComputedStyle(x).backgroundColor)")
        self.assertEqual(empty_backgrounds, ["rgba(0, 0, 0, 0)"] * 3)
        self.open_fixture(page="list", state="empty")
        self.assertIn("expediente", self.execute("return document.body.innerText").lower())
        self.open_fixture(page="login")
        self.execute("const input=document.querySelector('#email'); input.value='prueba@example.invalid'; input.dispatchEvent(new Event('input',{bubbles:true})); const password=document.querySelector('#password'); password.value='not-a-real-secret'; password.dispatchEvent(new Event('input',{bubbles:true})); document.querySelector('form').requestSubmit()")
        self.wait_for("document.querySelector('[role=alert]')")
        self.assertIn("contraseña", self.execute("return document.querySelector('[role=alert]').textContent"))
        self.assertTrue(self.execute("return window.visualRedesignFixture.requests.filter(r=>r.method!=='GET').every(r=>r.path==='/api/auth/login')"))
        self.open_fixture(page="login", state="login-loading")
        self.execute("document.querySelector('#email').value='prueba@example.invalid'; document.querySelector('#password').value='not-a-real-secret'; document.querySelector('form').requestSubmit()")
        self.wait_for("document.querySelector('button[type=submit]').disabled")
        self.assertTrue(self.execute("return Boolean(document.querySelector('.login-loading.skeleton,.login-loading [aria-busy=true],.login-loading'))"))

    def test_panel_lists_dated_milestones_and_three_waits_with_sibling_spacing(self):
        self.open_fixture(page="panel", width=1440)
        geometry = self.execute("return {height:innerHeight,scrollHeight:document.documentElement.scrollHeight,width:innerWidth}")
        self.assertEqual(geometry["height"], 900)
        self.assertEqual(self.execute("return window.visualRedesignFixture.summary.citations.length"), 160)
        self.assertIn("Próximos hitos", self.execute("return document.body.innerText"))
        dates = self.execute("return [...document.querySelectorAll('.hitos-table tbody tr')].map(row=>row.cells[0].textContent)")
        self.assertEqual(len(dates), 4)
        self.assertIn("venció", dates[0])
        self.assertIn("desde", dates[-1])
        sections = self.execute("""return [...document.querySelectorAll('.dashboard-section')].map(s=>({
          title:s.querySelector('h2,h3')?.textContent,background:getComputedStyle(s).backgroundColor,
          rows:s.querySelectorAll('.dashboard-mini-row').length}));""")
        self.assertEqual(len(sections), 3)
        self.assertTrue(all(section["background"]=="rgba(0, 0, 0, 0)" for section in sections))
        waits=next(s for s in sections if "Esperando" in s["title"])
        missing=next(s for s in sections if "Sin siguiente actuación" in s["title"])
        self.assertEqual(waits["rows"], 3)
        self.assertEqual(missing["rows"], 1)

    def test_responsive_tabs_and_document_tracking_views(self):
        for width in (390, 768, 1024, 1280, 1440, 1920):
            with self.subTest(width=width):
                self.open_fixture(width=width)
                self.click_text("Desplegar todo")
                for tab in ("documents", "tracking", "summary"):
                    self.open_tab(tab)
                    self.assertLessEqual(self.execute("return document.documentElement.scrollWidth"), width)
                self.assertTrue(self.execute("return [...document.querySelectorAll('[role=tab]')].every(b=>b.getBoundingClientRect().height>=44)"))

    def test_self_hosted_fonts_keyboard_tabs_and_reduced_motion(self):
        self.open_fixture()
        self.assertTrue(self.execute("return document.fonts.check('17px \"Source Serif 4\"') && document.fonts.check('14px \"Libre Franklin\"')"))
        self.assertGreaterEqual(self.execute("return [...document.fonts].filter(f=>f.status==='loaded').length"), 2)
        # Firefox can reuse already-parsed cached font resources without adding
        # resource timing entries on every navigation. Inspect the actual loaded
        # FontFace rules as well as the optional network timings.
        sources = self.execute("return [...document.styleSheets].flatMap(s=>[...s.cssRules]).filter(r=>r.type===CSSRule.FONT_FACE_RULE).map(r=>r.style.getPropertyValue('src'))")
        self.assertGreaterEqual(len(sources), 2)
        self.assertTrue(all('/fonts/' in source and '.woff2' in source and 'http' not in source for source in sources))
        resources = self.execute("return performance.getEntriesByType('resource').filter(r=>/\\.woff2(?:$|\\?)/.test(r.name)).map(r=>r.name)")
        self.assertTrue(all(urllib.parse.urlparse(url).hostname in ("127.0.0.1", "localhost") and "/fonts/" in url for url in resources))
        self.execute("document.querySelector('.main-nav a').focus()")
        header_focus = self.execute("const s=getComputedStyle(document.activeElement);return {background:s.backgroundColor,outline:s.outlineColor,style:s.outlineStyle}")
        self.assertEqual(header_focus["background"], "rgb(17, 18, 20)")
        self.assertEqual(header_focus["outline"], "rgb(255, 255, 255)")
        self.assertNotEqual(header_focus["style"], "none")
        self.execute("document.getElementById('summary-tab').focus()")
        self.endpoint("actions", "POST", {"actions": [{"type": "key", "id": "keyboard", "actions": [
            {"type": "keyDown", "value": "\ue014"}, {"type": "keyUp", "value": "\ue014"}]}]})
        self.wait_for("document.activeElement.id==='documents-tab'")
        self.assertEqual(self.execute("return document.activeElement.getAttribute('aria-selected')"), "true")
        self.assertNotEqual(self.execute("return getComputedStyle(document.activeElement).outlineStyle"), "none")
        self.open_tab("summary")
        self.assertTrue(self.execute("return matchMedia('(prefers-reduced-motion: reduce)').matches"))
        durations = self.execute("return [...document.querySelectorAll('.summary-source-panel,.summary-reference-button,.summary-statement')].map(x=>getComputedStyle(x).transitionDuration)")
        self.assertTrue(all(all(float(part.strip().rstrip('s')) <= .001 for part in duration.split(',')) for duration in durations))


    def escape(self):
        self.endpoint("actions", "POST", {"actions": [{"type": "key", "id": "keyboard", "actions": [
            {"type": "keyDown", "value": "\ue00c"}, {"type": "keyUp", "value": "\ue00c"}]}]})

    def settle_frames(self):
        self.endpoint("execute/async", "POST", {"script": "const done=arguments[arguments.length-1];requestAnimationFrame(()=>requestAnimationFrame(done))", "args": []})

    def test_real_shape_matches_fifty_seven_bullets_one_hundred_sixty_citations(self):
        self.open_fixture()
        shape = self.execute("""const summary=window.visualRedesignFixture.summary,sections=summary.content.sections;
          const statements=sections.flatMap(s=>s.statements),citations=summary.citations;
          return {sections:sections.length,statements:statements.length,citations:citations.length,
            executive:sections[0].statements.map(s=>({sentences:s.text.split(/(?<=[.!?])\\s+/).length,citations:s.citationIds.length})),
            documents:new Set(citations.filter(c=>c.documentId).map(c=>c.documentId)).size,
            nondoc:citations.filter(c=>!c.documentId).length,unverified:citations.filter(c=>!c.verified).length,
            counts:[...new Set(statements.slice(1).map(s=>s.citationIds.length))].sort((a,b)=>a-b),
            repeatedPage:citations.some((a,i)=>a.documentId&&citations.some((b,j)=>j!==i&&a.statementId===b.statementId&&a.documentId===b.documentId&&a.pageNumber===b.pageNumber&&a.quotedText!==b.quotedText))};""")
        self.assertEqual({key: shape[key] for key in ("sections", "statements", "citations", "documents", "unverified")},
            {"sections": 8, "statements": 57, "citations": 160, "documents": 8, "unverified": 1})
        self.assertEqual(shape["executive"], [{"sentences": 7, "citations": 14}])
        self.assertEqual(shape["counts"], list(range(1, 9)))
        self.assertGreater(shape["nondoc"], 0)
        self.assertTrue(shape["repeatedPage"])

    def test_executive_groups_in_first_appearance_order_pages_union_and_expand_inline(self):
        for width in (390, 1024, 1440):
            with self.subTest(width=width):
                self.open_fixture(width=width)
                result = self.execute("""const s=document.querySelector('#summary-section-executive'),line=s.querySelector('.summary-reference-line');
                  const copy=s.querySelector('.summary-statement-copy'),r=document.createRange();r.selectNodeContents(copy);
                  const last=[...r.getClientRects()].at(-1);
                  return {statements:s.querySelectorAll('.summary-statement').length,
                    superscripts:s.querySelectorAll('sup,.summary-citation-numeral').length,
                    labels:[...line.querySelectorAll('.summary-reference-button')].map(b=>b.textContent.trim()),
                    aria:[...line.querySelectorAll('.summary-reference-button')].map(b=>b.getAttribute('aria-label')),
                    more:line.querySelector('.summary-reference-more')?.textContent.trim(),
                    lineTop:line.getBoundingClientRect().top,copyBottom:last.bottom};""")
                self.assertEqual(result["statements"], 1)
                self.assertEqual(result["superscripts"], 0)
                self.assertEqual(result["labels"], ["DOC-05, p. 1", "DOC-06, pp. 1–2", "DOC-07, p. 1", "Seguimiento"])
                self.assertEqual(result["more"], "+2")
                self.assertTrue(all(label.startswith("Fuente:") and "citas verificadas" in label for label in result["aria"]))
                self.assertIn("páginas 1 y 2", result["aria"][1])
                self.assertGreaterEqual(result["lineTop"], result["copyBottom"])
                self.execute("document.querySelector('#summary-section-executive .summary-reference-more').click()")
                self.assertEqual(self.execute("return document.querySelectorAll('#summary-section-executive .summary-reference-button').length"), 6)
                self.assertEqual(self.execute("return [...document.querySelectorAll('#summary-section-executive .summary-reference-button')].slice(4).map(b=>b.textContent.trim())"),
                    ["DOC-02, p. 1", "DOC-08, pp. 1–2"])

    def test_grouping_deduplicates_same_fragment_but_preserves_distinct_same_page_quotes(self):
        self.open_fixture()
        result = self.execute("""const h=window.visualRedesignFixture.sources;
          const original=window.visualRedesignFixture.summary.citations.filter(c=>c.statementId==='executive-1');
          const duplicate={...original[2],id:'synthetic-duplicate-id'};
          const groups=h.groupSummaryCitations([...original,duplicate]);
          const doc=groups.find(g=>g.shortName==='DOC-06');
          return {names:groups.map(g=>g.shortName),pages:doc.pages,count:doc.citations.length,
            samePage:doc.citations.filter(c=>c.pageNumber===1).map(c=>c.quotedText),
            unchanged:JSON.stringify(window.visualRedesignFixture.summary)===window.visualRedesignFixture.originalSerialized};""")
        self.assertEqual(result["names"], ["DOC-05", "DOC-06", "DOC-07", "Seguimiento", "DOC-02", "DOC-08"])
        self.assertEqual(result["pages"], [1, 2])
        self.assertEqual(result["count"], 4)
        self.assertEqual(len(set(result["samePage"])), 2)
        self.assertTrue(result["unchanged"])

    def test_inventory_lists_eight_distinct_documents_and_warning(self):
        self.open_fixture()
        inventory = self.execute("""const panel=document.querySelector('.summary-source-panel');
          return {mode:panel.dataset.mode,title:panel.querySelector('h2,h3,h4')?.textContent,
            documents:[...panel.querySelectorAll('[data-source-document=true]')].map(x=>({key:x.dataset.sourceKey,text:x.textContent})),
            text:panel.textContent};""")
        self.assertEqual(inventory["mode"], "inventory")
        self.assertEqual(inventory["title"], "Fuente citada")
        self.assertEqual(len(inventory["documents"]), 8)
        self.assertEqual(len({entry["key"] for entry in inventory["documents"]}), 8)
        for entry in inventory["documents"]:
            self.assertRegex(entry["text"], r"\d+ citas?")
            self.assertRegex(entry["text"], r"\d+ páginas?")
        self.assertIn("Documentos citados en este resumen", inventory["text"])
        self.assertIn("Seguimiento", inventory["text"])
        self.assertIn("Selecciona una referencia para ver el fragmento citado", inventory["text"])
        self.assertNotIn("Concordancias", self.execute("return document.body.innerText"))
        self.assertTrue(self.execute("return [...document.querySelectorAll('.summary-reference-button')].some(b=>/no verificada/.test(b.getAttribute('aria-label')) && b.querySelector('svg'))"))

    def test_inventory_natural_document_order_before_non_document_sources(self):
        self.open_fixture()
        inventory = self.execute("""return [...document.querySelectorAll('.summary-source-inventory > *')].map(item=>({
          document:item.dataset.sourceDocument==='true',name:item.querySelector('strong')?.textContent||item.textContent,
          key:item.dataset.sourceKey}));""")
        self.assertEqual(len(inventory), 9)
        self.assertTrue(all(item["document"] for item in inventory[:8]))
        self.assertTrue(all(not item["document"] for item in inventory[8:]))
        self.assertEqual([re.search(r"DOC-\d+", item["name"])[0] for item in inventory[:8]],
            [f"DOC-{number:02d}" for number in range(1, 9)])
        self.assertIn("Seguimiento", inventory[-1]["name"])

    def test_review_count_agrees_in_singular_and_plural(self):
        for fixture, expected in (("real-shape", "1 requiere revisión"),
                ("real-shape-two-review", "2 requieren revisión")):
            with self.subTest(fixture=fixture):
                self.open_fixture(fixture=fixture)
                self.assertEqual(self.execute("return document.querySelector('.summary-review-link').textContent.trim()"), expected)

    def test_context_and_section_scrollbars_are_thin_and_visible(self):
        for width, selector in ((1024, ".summary-reader-nav"), (1440, ".summary-source-panel")):
            self.open_fixture(width=width)
            scrollbar = self.execute("const s=getComputedStyle(document.querySelector(arguments[0]));return {width:s.scrollbarWidth,color:s.scrollbarColor}", [selector])
            self.assertEqual(scrollbar["width"], "thin")
            self.assertEqual(scrollbar["color"], "rgb(222, 222, 216) rgba(0, 0, 0, 0)")

    def test_mobile_reference_rows_keep_separators_at_end_and_normal_line_spacing(self):
        self.open_fixture(width=390)
        more = self.execute("""const b=document.querySelector('#summary-section-executive .summary-reference-more'),r=b.getBoundingClientRect(),s=getComputedStyle(b,'::before');
          return {x:(r.left+r.right)/2,y:(r.top+r.bottom)/2,width:parseFloat(s.width),height:parseFloat(s.height)};""")
        self.assertGreaterEqual(more["width"], 43.9)
        self.assertGreaterEqual(more["height"], 43.9)
        self.execute("document.querySelector('#summary-section-executive .summary-reference-line').scrollIntoView({block:'center',behavior:'instant'})")
        more = self.execute("const r=document.querySelector('#summary-section-executive .summary-reference-more').getBoundingClientRect();return {x:(r.left+r.right)/2,y:(r.top+r.bottom)/2}")
        self.pointer_click(more["x"], more["y"])
        self.wait_for("document.querySelectorAll('#summary-section-executive .summary-reference-button').length === 6")
        rows = self.execute("""const line=document.querySelector('#summary-section-executive .summary-reference-line');
          const groups=[];for(const item of line.querySelectorAll('.summary-reference-item')){
            const button=item.querySelector('button'),r=button.getBoundingClientRect(),separator=item.querySelector('.summary-reference-separator');
            if(!button)continue;const sr=separator?.getBoundingClientRect();
            let row=groups.find(row=>Math.abs(row.top-r.top)<1);if(!row){row={top:r.top,font:parseFloat(getComputedStyle(button).fontSize),items:[]};groups.push(row);}
            row.items.push({text:button.textContent.trim(),left:r.left,right:r.right,
              separator:sr?{left:sr.left,right:sr.right,top:sr.top,bottom:sr.bottom}:null});
          }return groups.sort((a,b)=>a.top-b.top);""")
        self.assertGreaterEqual(len(rows), 2, "Fixture must exercise wrapping")
        for index, row in enumerate(rows):
            first = min(row["items"], key=lambda item: item["left"])
            # Each separator belongs to the previous reference and follows it
            # geometrically, rather than occupying the beginning of a new row.
            for item in row["items"]:
                if item["separator"]:
                    self.assertGreaterEqual(item["separator"]["left"], item["right"] - .5)
                    self.assertAlmostEqual(item["separator"]["top"], row["top"], delta=2)
                    self.assertGreater(item["separator"]["left"], first["left"])
            if index:
                self.assertLessEqual(row["top"] - rows[index - 1]["top"], row["font"] * 1.6 + .1)
        self.__class__.compact_reference_rows = rows

    def test_waiting_status_mobile_below_copy_and_desktop_top_aligned(self):
        measurements = []
        for width in (390, 1440):
            self.open_fixture(page="panel", width=width)
            rows = self.execute("""const section=[...document.querySelectorAll('.dashboard-section')].find(s=>s.querySelector('h2')?.textContent.startsWith('Esperando'));
              return [...section.querySelectorAll('.dashboard-mini-row')].map(row=>{
                const rect=e=>{const r=e.getBoundingClientRect();return {top:r.top,bottom:r.bottom,left:r.left,right:r.right}};
                const reference=row.querySelector('.work-reference'),copy=row.firstElementChild,status=row.querySelector('.row-state');
                const textRects=element=>{const walker=document.createTreeWalker(element,NodeFilter.SHOW_TEXT),rects=[];
                  while(walker.nextNode()){if(!walker.currentNode.textContent.trim()||walker.currentNode.parentElement.closest('svg'))continue;
                    const range=document.createRange();range.selectNodeContents(walker.currentNode);rects.push(...[...range.getClientRects()].filter(r=>r.width>0&&r.height>0));}return rects;};
                const statusText=textRects(status),referenceText=textRects(reference);
                return {reference:rect(reference),copy:rect(copy),status:rect(status),
                  referenceTextTop:referenceText[0].top,statusTextTop:statusText[0].top,
                  textRows:[...new Set(statusText.map(r=>Math.round(r.top)))],
                  icon:status.querySelector('svg')?rect(status.querySelector('svg')):null};});""")
            self.assertEqual(len(rows), 3)
            for row in rows:
                with self.subTest(width=width, row=row):
                    if width < 768:
                        self.assertGreaterEqual(row["status"]["top"], row["copy"]["bottom"])
                        self.assertAlmostEqual(row["status"]["left"], row["copy"]["left"], delta=1)
                        self.assertEqual(len(row["textRows"]), 1)
                    else:
                        self.assertAlmostEqual(row["referenceTextTop"], row["statusTextTop"], delta=4)
                    if row["icon"]:
                        self.assertGreater(row["icon"]["bottom"], row["status"]["top"])
                        self.assertLess(row["icon"]["top"], row["status"]["bottom"])
            measurements.append({"width": width, "rows": rows})
        self.__class__.waiting_status_measurements = measurements

    def test_action_buttons_never_wrap_at_desktop_widths(self):
        measurements = []
        for width in (1280, 1440, 1920):
            self.open_fixture(page="panel", width=width)
            buttons = self.execute("""return [...document.querySelectorAll('.hitos-table td:last-child button,.dashboard-mini-row > button')].map(button=>{
              const walker=document.createTreeWalker(button,NodeFilter.SHOW_TEXT);const tops=[];
              while(walker.nextNode()){if(!walker.currentNode.textContent.trim())continue;const range=document.createRange();range.selectNodeContents(walker.currentNode);
                for(const rect of range.getClientRects())if(rect.width&&rect.height)tops.push(Math.round(rect.top));}
              const r=button.getBoundingClientRect();return {text:button.textContent.trim(),lines:[...new Set(tops)].length,
                left:r.left,right:r.right,documentWidth:document.documentElement.scrollWidth};});""")
            self.assertGreaterEqual(len(buttons), 5)
            for button in buttons:
                with self.subTest(width=width, button=button["text"]):
                    self.assertEqual(button["lines"], 1)
                    self.assertGreaterEqual(button["left"], 0)
                    self.assertLessEqual(button["right"], width)
                    self.assertLessEqual(button["documentWidth"], width)
            measurements.append({"width": width, "buttons": buttons})
        self.__class__.action_button_measurements = measurements

    def test_context_hover_focus_click_pin_close_and_escape(self):
        self.open_fixture()
        self.execute("document.querySelector('#summary-section-executive .summary-reference-line').scrollIntoView({block:'center',behavior:'instant'})")
        def center(index):
            return self.execute("const r=document.querySelectorAll('#summary-section-executive .summary-reference-button')[arguments[0]].getBoundingClientRect();return {x:(r.left+r.right)/2,y:(r.top+r.bottom)/2}", [index])
        a, b = center(0), center(1)
        self.pointer_move(a["x"], a["y"])
        self.wait_for("document.querySelector('.summary-source-panel[data-mode=context]')")
        self.assertFalse(self.execute("return Boolean(document.querySelector('.summary-statement.is-citation-highlighted'))"))
        self.assertEqual(self.execute("return document.querySelectorAll('.summary-source-panel .summary-source-fragment').length"), 2)
        self.pointer_click(a["x"], a["y"])
        self.wait_for("document.querySelector('.summary-source-panel[data-pinned=true]')")
        b = center(1)
        self.pointer_move(b["x"], b["y"])
        self.wait_for("document.querySelector('.summary-source-panel .summary-source-context')?.dataset.sourceKey===document.querySelectorAll('#summary-section-executive .summary-reference-button')[1].dataset.sourceKey")
        self.assertIn("Vista previa", self.execute("return document.querySelector('.summary-source-panel').textContent"))
        self.assertEqual(self.execute("return document.querySelectorAll('.summary-source-panel .summary-source-fragment').length"), 4)
        self.assertEqual(self.execute("return document.querySelectorAll('#summary-section-executive .summary-reference-button')[0].getAttribute('aria-pressed')"), "true")
        self.pointer_move(5, 250)
        self.wait_for("document.querySelector('.summary-source-panel .summary-source-context')?.dataset.sourceKey===document.querySelectorAll('#summary-section-executive .summary-reference-button')[0].dataset.sourceKey")
        self.assertIn("Fijada", self.execute("return document.querySelector('.summary-source-panel').textContent"))
        self.pointer_click(b["x"], b["y"])
        self.pointer_move(5, 250)
        self.wait_for("document.querySelectorAll('#summary-section-executive .summary-reference-button')[1].getAttribute('aria-pressed')==='true'")
        self.assertIn("DOC-06", self.execute("return document.querySelector('.summary-source-panel').textContent"))
        self.escape()
        self.wait_for("document.querySelector('.summary-source-panel[data-mode=inventory]')")
        self.execute("document.querySelector('#summary-section-executive .summary-reference-button').focus()")
        self.wait_for("document.querySelector('.summary-source-panel[data-mode=context]')")
        self.endpoint("actions", "POST", {"actions": [{"type": "key", "id": "keyboard", "actions": [
            {"type": "keyDown", "value": "\ue007"}, {"type": "keyUp", "value": "\ue007"}]}]})
        self.wait_for("document.querySelector('#summary-section-executive .summary-reference-button').getAttribute('aria-pressed')==='true'")
        self.execute("document.querySelectorAll('#summary-section-executive .summary-reference-button')[1].focus()")
        self.wait_for("document.querySelector('.summary-source-panel .summary-source-context')?.dataset.sourceKey===document.querySelectorAll('#summary-section-executive .summary-reference-button')[1].dataset.sourceKey")
        self.execute("document.getElementById('summary-tab').focus()")
        self.wait_for("document.querySelector('.summary-source-panel .summary-source-context')?.dataset.sourceKey===document.querySelectorAll('#summary-section-executive .summary-reference-button')[0].dataset.sourceKey")
        self.execute("document.querySelectorAll('#summary-section-executive .summary-reference-button')[1].focus()")
        self.endpoint("actions", "POST", {"actions": [{"type": "key", "id": "keyboard", "actions": [
            {"type": "keyDown", "value": "\ue007"}, {"type": "keyUp", "value": "\ue007"}]}]})
        self.wait_for("document.querySelectorAll('#summary-section-executive .summary-reference-button')[1].getAttribute('aria-pressed')==='true'")
        self.escape()
        self.wait_for("document.querySelector('.summary-source-panel[data-mode=inventory]')")
        self.execute("document.querySelector('#summary-section-executive .summary-reference-button').click()")
        self.wait_for("document.querySelector('.summary-source-panel[data-pinned=true]')")
        self.execute("[...document.querySelectorAll('.summary-source-panel button')].find(b=>b.textContent.trim()==='Cerrar').click()")
        self.wait_for("document.querySelector('.summary-source-panel[data-mode=inventory]')")

    def test_sticky_context_panel_fits_viewport_and_scrolls_its_own_fragments(self):
        measurements = []
        for width in (1280, 1440, 1920):
            self.open_fixture(width=width)
            self.execute("document.querySelectorAll('#summary-section-executive .summary-reference-button')[1].click()")
            self.wait_for("document.querySelector('.summary-source-panel[data-pinned=true]')")
            for state in ("natural", "sticky", "resized"):
                if state == "sticky": self.execute("scrollTo(0,600)")
                if state == "resized":
                    rectangle = self.endpoint("window/rect")
                    self.endpoint("window/rect", "POST", {"width": rectangle["width"],
                        "height": rectangle["height"] + 700 - self.execute("return innerHeight")})
                    self.wait_for("innerHeight === 700")
                # Height follows the available space after React/layout and the
                # scroll/resize animation frame have updated the sticky panel.
                self.settle_frames()
                self.wait_for("document.querySelector('.summary-source-panel').getBoundingClientRect().bottom <= innerHeight + 1")
                geometry = self.execute("""const p=document.querySelector('.summary-source-panel'),r=p.getBoundingClientRect();
                  const scroll=[p,...p.querySelectorAll('*')].find(x=>getComputedStyle(x).overflowY==='auto');
                  return {position:getComputedStyle(p).position,top:r.top,bottom:r.bottom,height:innerHeight,
                    panelHeight:r.height,availableHeight:innerHeight-r.top-parseFloat(getComputedStyle(p).paddingBottom),
                    maxHeight:getComputedStyle(p).maxHeight,
                    scroll:scroll?{client:scroll.clientHeight,total:scroll.scrollHeight}:null};""")
                measurements.append({"width": width, "state": state, **geometry})
                with self.subTest(width=width, state=state):
                    self.assertEqual(geometry["position"], "sticky")
                    self.assertGreaterEqual(geometry["top"], 0)
                    self.assertLessEqual(geometry["bottom"], geometry["height"] + 1)
                    self.assertAlmostEqual(geometry["panelHeight"], geometry["availableHeight"], delta=1)
                    self.assertIsNotNone(geometry["scroll"])
                    self.assertGreater(geometry["scroll"]["total"], geometry["scroll"]["client"])
        self.__class__.source_panel_measurements = measurements

    def test_group_dialog_below_twelve_hundred_and_open_document(self):
        for width in (390, 768, 1024):
            self.open_fixture(width=width)
            self.assertEqual(self.execute("return getComputedStyle(document.querySelector('.summary-source-panel')).display"), "none")
            self.execute("document.querySelectorAll('#summary-section-executive .summary-reference-button')[1].click()")
            self.wait_for("document.querySelector('dialog[open]')")
            self.assertIn("Fuente citada", self.execute("return document.querySelector('dialog[open]').textContent"))
            self.assertEqual(self.execute("return document.querySelectorAll('dialog[open] .summary-source-fragment').length"), 4)
            self.assertTrue(self.execute("return Boolean(document.activeElement.closest('dialog[open]'))"))
            self.execute("[...document.querySelectorAll('dialog[open] button')].find(b=>b.textContent.trim()==='Abrir documento').click()")
            self.wait_for("document.querySelector('.citation-page-match mark')")
            self.assertLessEqual(self.execute("return document.documentElement.scrollWidth"), width)
            self.escape()
            if self.execute("return Boolean(document.querySelector('dialog[open]'))"):
                self.escape()
            self.wait_for("!document.querySelector('dialog[open]')")

    def reference_target_geometry(self):
        return self.execute("""return [...document.querySelectorAll('#summary-section-executive .summary-reference-button')].map((b,index)=>{
          const r=b.getBoundingClientRect(),s=getComputedStyle(b,'::before');
          let left=r.left,top=r.top,right=r.right,bottom=r.bottom;
          if(s.content!=='none'&&s.content!=='normal'&&s.position==='absolute') {
            const resolve=(v,size)=>v.endsWith('%')?parseFloat(v)*size/100:parseFloat(v)||0;
            const m=s.transform==='none'?new DOMMatrix():new DOMMatrix(s.transform);
            const x=r.left+resolve(s.left,r.width)+m.e,y=r.top+resolve(s.top,r.height)+m.f;
            left=Math.min(left,x);top=Math.min(top,y);right=Math.max(right,x+parseFloat(s.width));bottom=Math.max(bottom,y+parseFloat(s.height));
          }
          return {index,key:b.dataset.sourceKey,left,top,right,bottom,width:right-left,height:bottom-top,
            visible:{left:r.left,top:r.top,right:r.right,bottom:r.bottom,width:r.width,height:r.height}};
        });""")

    def pointer_click(self, x, y):
        self.endpoint("actions", "POST", {"actions": [{"type": "pointer", "id": "reference-pointer",
            "parameters": {"pointerType": "mouse"}, "actions": [
                {"type": "pointerMove", "origin": "viewport", "x": round(x), "y": round(y), "duration": 0},
                {"type": "pointerDown", "button": 0}, {"type": "pointerUp", "button": 0}]}]})

    def pointer_move(self, x, y):
        self.endpoint("actions", "POST", {"actions": [{"type": "pointer", "id": "reference-pointer",
            "parameters": {"pointerType": "mouse"}, "actions": [
                {"type": "pointerMove", "origin": "viewport", "x": round(x), "y": round(y), "duration": 0}]}]})

    def test_group_reference_forty_four_pixel_targets_and_wrapped_pointer_resolution(self):
        measurements = []
        for width in (390, 1024, 1440):
            self.open_fixture(width=width)
            if width == 390:
                self.execute("document.querySelector('#summary-section-executive .summary-reference-more').click()")
            self.execute("document.querySelector('#summary-section-executive .summary-reference-line').scrollIntoView({block:'center',behavior:'instant'})")
            targets = self.reference_target_geometry()
            measurements.append({"width": width, "targets": targets})
            self.assertEqual(len(targets), 6 if width == 390 else 4)
            for target in targets:
                with self.subTest(width=width, source=target["key"]):
                    self.assertGreaterEqual(target["width"], 43.9)
                    self.assertGreaterEqual(target["height"], 43.9)
            # Pseudo-elements can overlap vertically. Check real pointer clicks,
            # not element.click(): the nearest visible row must win even when
            # Firefox hit-tests the pseudo-element of a later row.
            points = [{"x": (t["visible"]["left"]+t["visible"]["right"])/2,
                "y": (t["visible"]["top"]+t["visible"]["bottom"])/2,
                "expected": t["key"], "kind": "label-center"} for t in targets]
            if width == 390:
                rows = sorted({round(t["visible"]["top"], 1) for t in targets})
                self.assertGreater(len(rows), 1, "Fixture must exercise wrapping")
                for row_top in rows[:-1]:
                    current = next(t for t in targets if abs(t["visible"]["top"]-row_top)<1)
                    next_top = next(top for top in rows if top > row_top)
                    below = next(t for t in targets if abs(t["visible"]["top"]-next_top)<1)
                    left=max(current["visible"]["left"],below["visible"]["left"])
                    right=min(current["visible"]["right"],below["visible"]["right"])
                    if right <= left: continue
                    x=(left+right)/2
                    center_a=(current["visible"]["top"]+current["visible"]["bottom"])/2
                    center_b=(below["visible"]["top"]+below["visible"]["bottom"])/2
                    for offset, expected in ((-2,current["key"]),(2,below["key"])):
                        points.append({"x":x,"y":(center_a+center_b)/2+offset,"expected":expected,"kind":"overlapping-targets"})
            for point in points:
                self.pointer_click(point["x"], point["y"])
                self.wait_for("document.querySelector('dialog[open] .summary-source-context')" if width < 1200
                    else "document.querySelector('.summary-source-panel[data-pinned=true] .summary-source-context')")
                selected = self.execute("return document.querySelector('dialog[open] .summary-source-context,.summary-source-panel[data-pinned=true] .summary-source-context').dataset.sourceKey")
                self.assertEqual(selected, point["expected"], {"width":width,"point":point,"selected":selected})
                self.escape()
                self.wait_for("!document.querySelector('dialog[open]')" if width < 1200
                    else "document.querySelector('.summary-source-panel[data-mode=inventory]')")
            measurements[-1]["pointerChecks"] = points
        self.__class__.reference_target_measurements = measurements

    def spacing_violations(self):
        # Decorative top/bottom filets and inline <mark> highlights do not enclose
        # text. Every actual painted box and enclosed border participates.
        report = self.execute("""const violations=[],walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
          const minimum={left:Infinity,right:Infinity,top:Infinity,bottom:Infinity};let textNodes=0,textRects=0;
          const painted=e=>{const s=getComputedStyle(e),bg=s.backgroundColor;
            const alpha=bg==='transparent'?0:bg.startsWith('rgba')?Number(bg.split(',').at(-1).replace(')','')):1;
            const enclosed=(parseFloat(s.borderLeftWidth)>0||parseFloat(s.borderRightWidth)>0)&&
              (parseFloat(s.borderTopWidth)>0||parseFloat(s.borderBottomWidth)>0);
            return (alpha>0||s.backgroundImage!=='none'||enclosed)&&!(e.tagName==='MARK'&&s.display==='inline')&&!e.matches('.summary-reference-button,.summary-reference-more');};
          while(walker.nextNode()) {const n=walker.currentNode,p=n.parentElement;
            if(!n.textContent.trim()||!p||p.closest('script,style,svg,noscript')||!p.getClientRects().length)continue;
            const ps=getComputedStyle(p);if(ps.visibility!=='visible'||Number(ps.opacity)===0)continue;
            let hidden=false;for(let a=p;a&&a!==document.body;a=a.parentElement){const s=getComputedStyle(a);
              if(s.clip==='rect(0px, 0px, 0px, 0px)'||s.clipPath==='inset(50%)'){hidden=true;break;}}
            if(hidden)continue;
            let box=p;while(box&&box!==document.body&&box!==document.documentElement&&!painted(box))box=box.parentElement;
            if(!box||box===document.body||box===document.documentElement)continue;
            const b=box.getBoundingClientRect(),range=document.createRange();range.selectNodeContents(n);textNodes++;
            // A scrollport clips a larger content box: its content begins at
            // scrollLeft/scrollTop and still needs padding at both outer ends.
            const bounds={left:b.left,right:b.right,top:b.top,bottom:b.bottom};
            // A transparent inner scrollport (the grouped dialog body) scrolls
            // inside its painted ancestor. Account for that logical content
            // extent as well; offscreen ranges are not flush with its clip edge.
            for(let scroll=p;scroll;scroll=scroll.parentElement){const style=getComputedStyle(scroll);
              if(['auto','scroll'].includes(style.overflowX)&&scroll.scrollWidth>scroll.clientWidth){
                bounds.left-=scroll.scrollLeft;bounds.right+=scroll.scrollWidth-scroll.clientWidth-scroll.scrollLeft;}
              if(['auto','scroll'].includes(style.overflowY)&&scroll.scrollHeight>scroll.clientHeight){
                bounds.top-=scroll.scrollTop;bounds.bottom+=scroll.scrollHeight-scroll.clientHeight-scroll.scrollTop;}
              if(scroll===box)break;
            }
            for(const r of range.getClientRects()) {if(!r.width||!r.height)continue;
              textRects++;
              const distances={left:r.left-bounds.left,right:bounds.right-r.right,top:r.top-bounds.top,bottom:bounds.bottom-r.bottom};
              for(const side of Object.keys(minimum))minimum[side]=Math.min(minimum[side],distances[side]);
              if(Object.values(distances).some(v=>v<11.9))violations.push({text:n.textContent.trim().slice(0,90),box:box.tagName.toLowerCase()+'.'+box.className,
                distances:Object.fromEntries(Object.entries(distances).map(([k,v])=>[k,Math.round(v*10)/10]))});
            }
          }return {violations,textNodes,textRects,minimumDistances:Object.fromEntries(Object.entries(minimum).map(([k,v])=>[k,Number.isFinite(v)?Math.round(v*100)/100:null]))};""")
        self.latest_spacing_measurement = report
        return report["violations"]

    def test_text_has_twelve_pixels_inside_painted_or_bordered_containers(self):
        measurements = []
        def measure(width, page, surface):
            violations = self.spacing_violations()
            geometry = self.execute("""const main=document.querySelector('main.content')?.getBoundingClientRect();
              return {viewportWidth:innerWidth,viewportHeight:innerHeight,documentWidth:document.documentElement.scrollWidth,
                mainGutter:main?{left:main.left,right:innerWidth-main.right}:null};""")
            measurements.append({"width": width, "page": page, "surface": surface,
                **geometry, **self.latest_spacing_measurement})
            return violations
        for width in (390, 768, 1024, 1280, 1440, 1920):
            for page in ("login", "panel", "list", "summary"):
                with self.subTest(width=width, page=page):
                    self.open_fixture(page=page, width=width)
                    if page == "summary": self.click_text("Desplegar todo")
                    violations = measure(width, page, "summary-expanded" if page == "summary" else page)
                    self.assertEqual(violations, [], json.dumps(violations[:15], ensure_ascii=False, indent=2))
                    self.assertLessEqual(self.execute("return document.documentElement.scrollWidth"), width)
                    if page != "login":
                        gutter = 16 if width < 768 else 32
                        bounds = self.execute("const r=document.querySelector('main.content').getBoundingClientRect();return {left:r.left,right:innerWidth-r.right}")
                        self.assertGreaterEqual(bounds["left"], gutter)
                        self.assertGreaterEqual(bounds["right"], gutter)
                    if page == "summary":
                        for tab in ("documents", "tracking"):
                            self.open_tab(tab)
                            violations = measure(width, page, tab)
                            self.assertEqual(violations, [], json.dumps(violations[:15], ensure_ascii=False, indent=2))
                        if width in (390, 1024, 1440):
                            self.open_tab("summary")
                            self.execute("document.querySelectorAll('#summary-section-executive .summary-reference-button')[1].click()")
                            self.wait_for("document.querySelector('dialog[open]')" if width < 1200 else "document.querySelector('.summary-source-panel[data-pinned=true]')")
                            violations = measure(width, page, "grouped-dialog" if width < 1200 else "selected-source")
                            self.assertEqual(violations, [], json.dumps(violations[:15], ensure_ascii=False, indent=2))
        self.spacing_measurements = measurements
        if os.environ.get("GROUPED_SOURCES_ARTIFACTS"):
            output = Path(os.environ["GROUPED_SOURCES_ARTIFACTS"])
            if not output.is_absolute(): output = ROOT / output
            self.assertEqual(output.resolve(), (ROOT / "docs/screenshots/grouped-sources").resolve())
            output.mkdir(parents=True, exist_ok=True)
            (output / "geometry.json").write_text(json.dumps({"minimumPaddingPx": 12,
                "roundingTolerancePx": .1, "fixture": "real-shape", "productionData": False,
                "method": "Visible text ranges to nearest painted/enclosed container; logical bounds include nested scroll content. Only script/style/svg, truly clipped assistive text, inline mark and decorative filets excluded.",
                "checks": measurements, "sourcePanelChecks": getattr(self.__class__, "source_panel_measurements", []),
                "referenceTargets": getattr(self.__class__, "reference_target_measurements", [])}, ensure_ascii=False, indent=2) + "\n")

    def test_print_preserves_reference_lines_and_grouped_section_fragments(self):
        self.open_fixture(width=390)
        self.click_text("Plegar todo")
        encoded = self.endpoint("print", "POST", {"background": True, "orientation": "portrait", "scale": 1,
            "page": {"width": 21, "height": 29.7}, "margin": {"top": 1.2, "bottom": 1.2, "left": 1.2, "right": 1.2}})
        import tempfile
        with tempfile.TemporaryDirectory() as temporary:
            pdf = Path(temporary) / "grouped-sources.pdf"; pdf.write_bytes(base64.b64decode(encoded))
            text = unicodedata.normalize("NFKC", subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True))
        for section in ("Situación del asunto", "Hechos y cronología", "Comunicación con el cliente", "Lagunas"):
            self.assertIn(section, text)
        self.assertIn("DOC-05", text)
        self.assertIn("Fragmento ficticio 1.4", text)
        self.assertIn("Fragmento ficticio 57.3", text)
        self.assertNotIn("Generar nueva versión", text)

    @unittest.skipUnless(os.environ.get("GROUPED_SOURCES_ARTIFACTS"), "Set GROUPED_SOURCES_ARTIFACTS to capture")
    def test_z_capture_real_shape_review_surfaces(self):
        output = Path(os.environ["GROUPED_SOURCES_ARTIFACTS"])
        if not output.is_absolute(): output = ROOT / output
        expected = ROOT / "docs/screenshots/grouped-sources"
        self.assertEqual(output.resolve(), expected.resolve(), "New evidence must never overwrite historical captures")
        output.mkdir(parents=True, exist_ok=True)
        polish = os.environ.get("GROUPED_SOURCES_CAPTURE_MODE") == "polish"
        provenance = {"fixture": "real-shape", "baseCommit": "fe09d4a", "statements": 57, "sections": 8,
            "citations": 160, "documents": 8, "executive": {"bullets": 1, "sentences": 7, "citations": 14, "groups": 6},
            "dashboard": {"waits": 3, "withoutNextStep": 1}, "productionData": False, "providerCalls": 0,
            "browser": "isolated headless Firefox, prefers-reduced-motion", "artifacts": []}
        provenance["capturedAtUtc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        source_paths = ["frontend/src/style.css", "frontend/src/case-detail.css", "frontend/src/summary-reader.css",
            "frontend/src/SummarySection.tsx", "frontend/src/summarySources.ts", "frontend/src/Dashboard.tsx",
            "frontend/tests/visual-redesign.ts", "frontend/tests/summary-reader-fixtures.ts", "frontend/tests/test_visual_redesign_ui.py"]
        provenance["sourceHashes"] = {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in source_paths}
        if polish and (output / "provenance.json").exists():
            previous = json.loads((output / "provenance.json").read_text())
            previous.setdefault("captureBatches", [{"id": "grouped-sources-initial", "baseCommit": previous["baseCommit"],
                "capturedAtUtc": previous["capturedAtUtc"], "sourceHashes": previous["sourceHashes"],
                "files": [entry["file"] for entry in previous["artifacts"]]}])
            current_batch = {"id": "grouped-sources-polish", "baseCommit": "a2ab045",
                "capturedAtUtc": provenance["capturedAtUtc"], "sourceHashes": provenance["sourceHashes"], "files": []}
            previous["captureBatches"] = [batch for batch in previous["captureBatches"] if batch["id"] != current_batch["id"]] + [current_batch]
            previous["latestCaptureBatch"] = current_batch["id"]
            provenance = previous
        def record(artifact):
            if polish:
                artifact["captureBatch"] = "grouped-sources-polish"
                provenance["artifacts"] = [entry for entry in provenance["artifacts"] if entry["file"] != artifact["file"]]
                provenance["captureBatches"][-1]["files"].append(artifact["file"])
            provenance["artifacts"].append(artifact)
        def png(name, width, full=False):
            self.execute("document.activeElement?.blur()")
            original_rect = None
            if name == "situacion-del-asunto":
                # The real-shaped mobile bullet is taller than 900px. Preserve
                # the complete paragraph and its reference line in one image.
                required = self.execute("return Math.ceil(document.querySelector('#summary-section-executive').getBoundingClientRect().bottom+16)")
                if required > self.execute("return innerHeight"):
                    original_rect = self.endpoint("window/rect")
                    self.endpoint("window/rect", "POST", {"width": original_rect["width"],
                        "height": original_rect["height"] + required - self.execute("return innerHeight")})
                    self.wait_for(f"innerHeight === {required}")
            self.settle_frames()
            geometry = self.execute("""const rect=e=>{if(!e||!e.getClientRects().length)return null;
              const r=e.getBoundingClientRect();return {left:r.left,top:r.top,right:r.right,bottom:r.bottom,width:r.width,height:r.height};};
              const source=document.querySelector('dialog[open]')||document.querySelector('.summary-source-panel');
              return {viewportWidth:innerWidth,viewportHeight:innerHeight,documentWidth:document.documentElement.scrollWidth,
                documentHeight:document.documentElement.scrollHeight,scrollY,
                executive:rect(document.querySelector('#summary-section-executive')),
                referenceLine:rect(document.querySelector('#summary-section-executive .summary-reference-line')),
                source:rect(source),sourceMode:source?.dataset.mode||source?.tagName.toLowerCase()||null,
                sourceScrollports:source?[source,...source.querySelectorAll('*')].filter(e=>getComputedStyle(e).overflowY==='auto').map(e=>({
                  selector:e.tagName.toLowerCase()+'.'+e.className,clientHeight:e.clientHeight,scrollHeight:e.scrollHeight,scrollTop:e.scrollTop})):[]};""")
            data = base64.b64decode(self.endpoint("moz/screenshot/full" if full else "screenshot"))
            path = output / f"{name}-{width}.png"; path.write_bytes(data)
            image_width, height = struct.unpack(">II", data[16:24])
            record({"file": path.name, "viewportWidth": width, "viewportHeight": geometry["viewportHeight"],
                "imageWidth": image_width, "imageHeight": height, "fullPage": full, "fixtureOnly": True,
                "geometry": geometry})
            if name == "situacion-del-asunto":
                self.assertLessEqual(geometry["referenceLine"]["bottom"], geometry["viewportHeight"])
                self.assertGreaterEqual(geometry["referenceLine"]["top"], 0)
            if original_rect:
                self.endpoint("window/rect", "POST", original_rect)
                self.wait_for("innerHeight === 900")
        if polish:
            for width in (390, 1440):
                self.open_fixture(page="panel", width=width); png("panel-despacho", width, full=True)
            self.open_fixture(width=390)
            self.execute("document.querySelector('#summary-section-executive').scrollIntoView({block:'start',behavior:'instant'})")
            png("situacion-del-asunto", 390)
            self.execute("document.querySelectorAll('#summary-section-executive .summary-reference-button')[1].click()")
            self.wait_for("document.querySelector('dialog[open]')")
            png("hoja-fuente-agrupada", 390)
            self.open_fixture(width=1440)
            self.execute("document.querySelector('#summary-section-executive').scrollIntoView({block:'start',behavior:'instant'})")
            png("inventario-fuentes", 1440)
            self.open_fixture(width=1024)
            self.execute("document.querySelector('.summary-reader-nav').scrollIntoView({block:'start',behavior:'instant'})")
            png("indice-secciones", 1024)
            if (output / "geometry.json").exists():
                geometry_path = output / "geometry.json"
                geometry = json.loads(geometry_path.read_text())
                geometry["compactReferenceRows"] = getattr(self.__class__, "compact_reference_rows", [])
                geometry["waitingStatuses"] = getattr(self.__class__, "waiting_status_measurements", [])
                geometry["actionButtons"] = getattr(self.__class__, "action_button_measurements", [])
                geometry_path.write_text(json.dumps(geometry, ensure_ascii=False, indent=2) + "\n")
                record({"file": "geometry.json", "kind": "spacing and compact-reference measurements",
                    "checks": len(geometry["checks"]), "fixtureOnly": True})
            for artifact in provenance["artifacts"]:
                artifact["sha256"] = hashlib.sha256((output / artifact["file"]).read_bytes()).hexdigest()
            (output / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n")
            return
        for width in (390, 1024, 1440):
            self.open_fixture(page="panel", width=width); png("panel-despacho", width, full=True)
            self.open_fixture(width=width)
            self.execute("document.querySelector('#summary-section-executive').scrollIntoView({block:'start',behavior:'instant'})")
            png("situacion-del-asunto", width)
            if width == 1440: png("inventario-fuentes", width)
            self.execute("document.querySelectorAll('#summary-section-executive .summary-reference-button')[1].click()")
            self.wait_for("document.querySelector('dialog[open]')" if width < 1200 else "document.querySelector('.summary-source-panel[data-pinned=true]')")
            png("hoja-fuente-agrupada" if width < 1200 else "fuente-seleccionada", width)
            self.escape()
            self.wait_for("!document.querySelector('dialog[open]')" if width < 1200 else "document.querySelector('.summary-source-panel[data-mode=inventory]')")
            self.execute("const b=document.querySelector('#summary-section-facts .summary-reader-section-toggle');if(b.getAttribute('aria-expanded')==='false')b.click();document.querySelector('#summary-section-facts').scrollIntoView({block:'start',behavior:'instant'})")
            png("hechos-y-cronologia", width)
            self.click_text("Plegar todo")
            pdf = self.endpoint("print", "POST", {"background": True, "orientation": "portrait", "scale": 1,
                "page": {"width": 21, "height": 29.7}, "margin": {"top": 1.2, "bottom": 1.2, "left": 1.2, "right": 1.2}})
            path = output / f"impresion-{width}.pdf"; path.write_bytes(base64.b64decode(pdf))
            provenance["artifacts"].append({"file": path.name, "printedFromWidth": width, "allSectionsExpanded": True, "fixtureOnly": True})
        if (output / "geometry.json").exists():
            geometry = json.loads((output / "geometry.json").read_text())
            provenance["artifacts"].append({"file": "geometry.json", "kind": "spacing measurements",
                "checks": len(geometry["checks"]), "fixtureOnly": True})
        for artifact in provenance["artifacts"]:
            artifact["sha256"] = hashlib.sha256((output / artifact["file"]).read_bytes()).hexdigest()
        (output / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
