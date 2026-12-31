"""Read-only tracking state/geometry regressions using the actual React app.

Synthetic state records always run. The demo export
adds the exact BC-DEMO-003/006 geometry without connecting to any remote service.
All mutations, including document generation, are rejected by the harness.
"""
from __future__ import annotations

import json
import unittest

import test_visual_redesign_ui as visual

PRIVATE_TRACKING = visual.ROOT / 'frontend/tests/demo-fixtures/tracking-demo-cases.json'
SECTIONS = ('actuaciones', 'vencimientos', 'esperas')


class TrackingPolishBrowserTest(unittest.TestCase):
    setUpClass = classmethod(visual.VisualRedesignBrowserTest.setUpClass.__func__)
    endpoint = classmethod(visual.VisualRedesignBrowserTest.endpoint.__func__)
    execute = classmethod(visual.VisualRedesignBrowserTest.execute.__func__)
    wait_for = classmethod(visual.VisualRedesignBrowserTest.wait_for.__func__)
    cleanup = classmethod(visual.VisualRedesignBrowserTest.cleanup.__func__)
    open_fixture = classmethod(visual.VisualRedesignBrowserTest.open_fixture.__func__)
    open_tab = visual.VisualRedesignBrowserTest.open_tab
    settle_frames = visual.VisualRedesignBrowserTest.settle_frames
    pointer_move = visual.VisualRedesignBrowserTest.pointer_move

    def open_tracking(self, width=1440, state='normal', fixture='tracking-contract', case_reference='BC-DEMO-006'):
        self.open_fixture(width=width, state=state, fixture=fixture, case_reference=case_reference)
        self.open_tab('tracking')
        self.wait_for("document.querySelector('#tracking-panel .tracking-item')")
        self.settle_frames()

    def test_open_items_have_no_redundant_open_label_and_closed_items_are_collapsed(self):
        self.open_tracking()
        for identifier in SECTIONS:
            result = self.execute(r"""const s=document.getElementById(arguments[0]);
              const closed=[...s.querySelectorAll('details')].find(d=>/^Cerradas \(/.test(d.querySelector('summary')?.textContent.trim()||''));
              const main=[...s.querySelectorAll('.tracking-item')].filter(e=>!e.closest('details'));
              return {closed:Boolean(closed),open:closed?.open,label:closed?.querySelector('summary').textContent.trim(),
                mainCount:main.length,mainText:main.map(e=>e.innerText).join('\n'),
                closedCount:closed?.querySelectorAll('.tracking-item').length};""", [identifier])
            with self.subTest(section=identifier):
                self.assertEqual(result['mainCount'], 1, result)
                self.assertNotRegex(result['mainText'], r'\bAbiert[ao]s?\b')
                self.assertTrue(result['closed'], result)
                self.assertFalse(result['open'], result)
                self.assertEqual(result['label'], 'Cerradas (2)', result)
                self.assertEqual(result['closedCount'], 2, result)

    def test_closed_items_show_actual_close_date_or_only_status_and_never_overdue_alarm(self):
        self.open_tracking()
        for identifier in SECTIONS:
            result = self.execute(r"""const s=document.getElementById(arguments[0]);
              const d=[...s.querySelectorAll('details')].find(d=>/^Cerradas \(/.test(d.querySelector('summary')?.textContent.trim()||''));d.open=true;
              return [...d.querySelectorAll('.tracking-item')].map(e=>({text:e.innerText,
                status:e.querySelector('.closed-item-status')?.textContent.trim(),
                statusColor:e.querySelector('.closed-item-status')?getComputedStyle(e.querySelector('.closed-item-status')).color:null,
                alarms:e.querySelectorAll('.danger-text,.overdue,.unverified,.warning-text').length,
                actions:e.querySelectorAll('.item-actions').length}));""", [identifier])
            with self.subTest(section=identifier):
                self.assertEqual(len(result), 2)
                self.assertRegex(result[0]['text'], r'(?:Terminad[ao]|Recibida) el 12 oct 2026')
                self.assertNotRegex(result[1]['status'] or '', r'\d|Sin fecha|Invalid')
                self.assertNotIn('Sin fecha de cierre registrada', result[1]['text'])
                self.assertRegex(result[1]['status'] or '', r'Anulad[ao]')
                self.assertTrue(all(item['alarms'] == 0 and item['actions'] == 0 for item in result), result)
                self.assertTrue(all(item['statusColor'] == 'rgb(74, 79, 87)' for item in result), result)

    def test_only_closed_items_keep_explanatory_empty_state_before_closed_details(self):
        self.open_tracking(state='tracking-only-closed')
        for identifier in SECTIONS:
            result = self.execute(r"""const s=document.getElementById(arguments[0]),empty=s.querySelector('.empty-inline');
              const closed=[...s.querySelectorAll('details')].find(d=>/^Cerradas \(/.test(d.querySelector('summary')?.textContent.trim()||''));
              return {empty:empty?.textContent.trim(),before:Boolean(empty&&closed&&(empty.compareDocumentPosition(closed)&Node.DOCUMENT_POSITION_FOLLOWING)),open:closed?.open};""", [identifier])
            with self.subTest(section=identifier):
                self.assertTrue(result['empty'], result)
                self.assertTrue(result['before'], result)
                self.assertFalse(result['open'], result)

    def action_geometry(self):
        return self.execute(r"""return [...document.querySelectorAll('#tracking-panel .tracking-item')].filter(e=>!e.closest('details')&&e.querySelector('.item-actions')).map(e=>{
          const row=e.querySelector('.item-actions'),r=row.getBoundingClientRect(),main=e.querySelector('.tracking-item-main').getBoundingClientRect(),
            title=e.querySelector('.item-title-line strong').getBoundingClientRect();
          return {text:e.querySelector('.item-title-line strong').textContent,title:{top:title.top,left:title.left},main:{left:main.left,bottom:main.bottom},row:{top:r.top,left:r.left},
            buttons:[...row.querySelectorAll('button')].map(b=>{const r=b.getBoundingClientRect(),range=document.createRange();range.selectNodeContents(b);
              return {text:b.textContent.trim(),top:r.top,bottom:r.bottom,left:r.left,right:r.right,
                lines:new Set([...range.getClientRects()].filter(x=>x.width>0).map(x=>Math.round(x.top))).size,
                nowrap:getComputedStyle(b).whiteSpace,color:getComputedStyle(b).color};})};});""")

    def assert_desktop_geometry(self, width):
        rows = self.action_geometry()
        self.assertGreaterEqual(len(rows), 3)
        for row in rows:
            with self.subTest(width=width, title=row['text']):
                self.assertLessEqual(max(button['top'] for button in row['buttons']) - min(button['top'] for button in row['buttons']), 2, row)
                self.assertLessEqual(abs(row['row']['top'] - row['title']['top']), 4, row)
                self.assertTrue(all(button['nowrap'] == 'nowrap' and button['lines'] == 1 for button in row['buttons']), row)
                self.assertEqual(row['buttons'][-1]['text'], 'Anular', row)
                self.assertEqual(row['buttons'][-1]['color'], 'rgb(74, 79, 87)', row)
                for previous, following in zip(row['buttons'], row['buttons'][1:]):
                    self.assertGreaterEqual(following['left'] - previous['right'], 8 - .1, row)

    def test_desktop_action_rows_align_with_title_and_never_wrap(self):
        for width in (1024, 1440, 1920):
            self.open_tracking(width=width)
            self.assert_desktop_geometry(width)

    def test_mobile_action_rows_follow_content_and_align_left(self):
        self.open_tracking(width=390)
        for row in self.action_geometry():
            with self.subTest(title=row['text']):
                self.assertGreaterEqual(row['row']['top'], row['main']['bottom'] + 8 - .1, row)
                self.assertLessEqual(abs(row['row']['left'] - row['main']['left']), 2, row)
                self.assertLessEqual(max(button['top'] for button in row['buttons']) - min(button['top'] for button in row['buttons']), 2, row)
                self.assertTrue(all(button['lines'] == 1 for button in row['buttons']), row)
        self.assertLessEqual(self.execute('return document.documentElement.scrollWidth'), 390)

    def test_history_does_not_show_unexplained_disabled_register_response(self):
        self.open_tracking(state='tracking-no-pending')
        result = self.execute("return [...document.querySelectorAll('#tracking-panel button')].filter(b=>b.textContent.trim()==='Registrar respuesta').map(b=>({disabled:b.disabled,explanation:b.parentElement.textContent}))")
        self.assertTrue(not result or all('No hay comunicaciones pendientes de respuesta' in item['explanation'] for item in result), result)
        self.assertTrue(self.execute("return window.visualRedesignFixture.requests.every(r=>r.method==='GET')"))

    @unittest.skipUnless(PRIVATE_TRACKING.is_file(), 'BC-DEMO-003/006 tracking export absent: optional real-demo geometry skipped; export frontend/tests/demo-fixtures/tracking-demo-cases.json')
    def test_private_real_demo_tracking_geometry_has_no_overflow_or_wrapped_actions(self):
        for reference in ('BC-DEMO-003', 'BC-DEMO-006'):
            for width in (390, 1024, 1440, 1920):
                self.open_tracking(width=width, fixture='local-tracking', case_reference=reference)
                with self.subTest(reference=reference, width=width):
                    expected_documents = 0 if reference == 'BC-DEMO-003' else 8
                    self.assertEqual(self.execute("return document.getElementById('documents-tab').textContent.trim()"),
                        f'Documentos ({expected_documents})', 'Fixture must preserve each case\'s real document count')
                    self.assertLessEqual(self.execute('return document.documentElement.scrollWidth'), width)
                    if width >= 768:
                        # Some demo cases have no item of a particular kind.
                        rows = self.action_geometry()
                        self.assertTrue(rows, reference)
                        for row in rows:
                            self.assertLessEqual(max(b['top'] for b in row['buttons']) - min(b['top'] for b in row['buttons']), 2, row)
                            self.assertLessEqual(abs(row['row']['top'] - row['title']['top']), 4, row)
                            self.assertTrue(all(b['lines'] == 1 for b in row['buttons']), row)
                    else:
                        for row in self.action_geometry():
                            self.assertGreaterEqual(row['row']['top'], row['main']['bottom'], row)
                    self.assertTrue(self.execute("return window.visualRedesignFixture.requests.every(r=>r.method==='GET')"))


if __name__ == '__main__':
    unittest.main()
