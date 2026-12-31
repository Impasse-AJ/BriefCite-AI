"""Regression tests for immediate and physical source activation on mobile.

The real React application mounts with fictitious records and refuses writes.
No production data, external request or generation is involved.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import unittest

import test_visual_redesign_ui as visual


class SourceSheetBrowserTest(unittest.TestCase):
    # Reuse transport/setup only: inheriting VisualBrowser would silently run
    # its entire suite a second time.
    setUpClass = classmethod(visual.VisualRedesignBrowserTest.setUpClass.__func__)
    cleanup = classmethod(visual.VisualRedesignBrowserTest.cleanup.__func__)
    endpoint = classmethod(visual.VisualRedesignBrowserTest.endpoint.__func__)
    execute = classmethod(visual.VisualRedesignBrowserTest.execute.__func__)
    wait_for = classmethod(visual.VisualRedesignBrowserTest.wait_for.__func__)
    open_fixture = classmethod(visual.VisualRedesignBrowserTest.open_fixture.__func__)
    open_tab = visual.VisualRedesignBrowserTest.open_tab
    pointer_click = visual.VisualRedesignBrowserTest.pointer_click
    escape = visual.VisualRedesignBrowserTest.escape
    settle_frames = visual.VisualRedesignBrowserTest.settle_frames

    def record_failure(self, name):
        """Optional local diagnostics; never turn them into fixture inputs."""
        destination = os.environ.get('SOURCE_SHEET_FAILURE_ARTIFACTS')
        if not destination:
            return
        output = Path(destination)
        output.mkdir(parents=True, exist_ok=True)
        probe = self.execute('return window.sourceSheetProbe ?? null')
        (output / f'{name}.json').write_text(json.dumps(probe, ensure_ascii=False, indent=2) + '\n')
        (output / f'{name}.png').write_bytes(base64.b64decode(self.endpoint('screenshot')))

    def test_source_opens_when_activated_at_first_summary_commit(self):
        self.open_fixture(width=390)
        self.open_tab('tracking')
        self.execute(r'''
          const probe=window.sourceSheetProbe={clicked:false,expected:null,frames:[],events:[]};
          const status=()=>({open:!!document.querySelector('dialog[open]'),
            sourceKey:document.querySelector('dialog[open] .summary-source-context')?.dataset.sourceKey??null});
          const observer=new MutationObserver(()=>{
            const button=document.querySelectorAll('#summary-section-executive .summary-reference-button')[1];
            if(!button||probe.clicked)return;
            // This microtask runs as soon as the reference DOM exists, without
            // waiting for the previous render's passive effects or any delay.
            probe.clicked=true;probe.expected=button.dataset.sourceKey;
            const r=button.getBoundingClientRect(),point={x:(r.left+r.right)/2,y:(r.top+r.bottom)/2};
            const hit=document.elementFromPoint(point.x,point.y);
            probe.events.push({type:'activate',point,hit:hit?{tag:hit.tagName,className:hit.className,
              sourceKey:hit.closest('[data-source-key]')?.dataset.sourceKey??null}:null,
              scrollX,scrollY,detail:0});
            observer.disconnect();button.click();
            let remaining=3;
            const paint=()=>{probe.frames.push(status());if(--remaining)requestAnimationFrame(paint);};
            requestAnimationFrame(paint);
          });
          observer.observe(document.querySelector('#root'),{childList:true,subtree:true});
        ''')
        self.open_tab('summary')
        try:
            self.wait_for('window.sourceSheetProbe.clicked')
            self.wait_for('document.querySelector("dialog[open] .summary-source-context")')
            self.wait_for('window.sourceSheetProbe.frames.length===3')
            self.settle_frames()
            snapshot = self.execute('''return {expected:sourceSheetProbe.expected,
              actual:document.querySelector('dialog[open] .summary-source-context')?.dataset.sourceKey??null,
              open:!!document.querySelector('dialog[open]'),errors:window.visualFixtureErrors};''')
            self.assertTrue(snapshot['open'], snapshot)
            self.assertEqual(snapshot['actual'], snapshot['expected'], snapshot)
            self.assertEqual(snapshot['errors'], [])
        except BaseException:
            self.record_failure('immediate-activation')
            raise

    def test_each_wrapped_reference_opens_the_physically_clicked_source(self):
        self.open_fixture(width=390)
        self.open_tab('tracking')
        self.open_tab('summary')
        self.wait_for("document.querySelector('#summary-section-executive .summary-reference-more')")
        self.execute("document.querySelector('#summary-section-executive .summary-reference-more').click()")
        self.wait_for("document.querySelectorAll('#summary-section-executive .summary-reference-button').length===6")
        self.execute("document.querySelector('#summary-section-executive .summary-reference-line').scrollIntoView({block:'center',behavior:'instant'})")
        self.settle_frames()
        geometry = self.execute('''return [...document.querySelectorAll('#summary-section-executive .summary-reference-button')].map(button=>{
          const r=button.getBoundingClientRect();return {key:button.dataset.sourceKey,top:r.top};});''')
        self.assertEqual(len(geometry), 6)
        self.assertGreaterEqual(len({round(item['top']) for item in geometry}), 2)
        for index, expected in enumerate(geometry):
            with self.subTest(index=index, source=expected['key']):
                self.execute("document.querySelector('#summary-section-executive .summary-reference-line').scrollIntoView({block:'center',behavior:'instant'})")
                self.settle_frames()
                point = self.execute('''const button=document.querySelectorAll('#summary-section-executive .summary-reference-button')[arguments[0]],r=button.getBoundingClientRect();
                  return {x:(r.left+r.right)/2,y:(r.top+r.bottom)/2,key:button.dataset.sourceKey,width:innerWidth,height:innerHeight};''', [index])
                self.assertGreaterEqual(point['x'], 0)
                self.assertLess(point['x'], point['width'])
                self.assertGreaterEqual(point['y'], 0)
                self.assertLess(point['y'], point['height'])
                self.pointer_click(point['x'], point['y'])
                self.wait_for('document.querySelector("dialog[open] .summary-source-context")')
                self.settle_frames()
                actual = self.execute("return document.querySelector('dialog[open] .summary-source-context').dataset.sourceKey")
                self.assertEqual(actual, expected['key'], {'index': index, 'point': point, 'actual': actual})
                self.escape()
                self.wait_for("!document.querySelector('dialog[open]')")


if __name__ == '__main__':
    unittest.main()
