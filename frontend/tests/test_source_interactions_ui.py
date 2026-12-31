"""Pointer/keyboard and real-text regressions against the isolated full app.

The demo export is fictional and read only
from local Vite. No remote service or AI call is made by this suite.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import unittest

import test_visual_redesign_ui as visual

PRIVATE_FIXTURE = visual.ROOT / 'frontend/tests/demo-fixtures/bc-demo-006-v5.json'

# Composite transparent ancestors instead of treating a transparent button as
# black. Text and backgrounds are the browser's computed sRGB values, including
# the actual :hover / focus state induced by native WebDriver interactions.
CONTRAST = r"""
const e=document.querySelector('[data-contrast-id="'+arguments[0]+'"]');if(!e)return null;
const rgba=value=>{const n=value.match(/[\d.]+/g)?.map(Number)||[0,0,0,0];return [n[0],n[1],n[2],n.length>3?n[3]:1]};
const blend=(top,bottom)=>top.slice(0,3).map((v,i)=>v*top[3]+bottom[i]*(1-top[3]));
const chain=[];for(let a=e;a;a=a.parentElement)chain.unshift(a);
let background=[255,255,255];for(const a of chain)background=blend(rgba(getComputedStyle(a).backgroundColor),background);
const style=getComputedStyle(e),foreground=blend(rgba(style.color),background);
const luminance=rgb=>rgb.map(v=>v/255).map(v=>v<=.04045?v/12.92:Math.pow((v+.055)/1.055,2.4)).reduce((n,v,i)=>n+v*[.2126,.7152,.0722][i],0);
const l1=luminance(foreground),l2=luminance(background);
return {label:(e.textContent.trim()||e.getAttribute('aria-label')||e.title).slice(0,90),tag:e.tagName,
  className:e.className,ratio:(Math.max(l1,l2)+.05)/(Math.min(l1,l2)+.05),foreground,background,
  hover:e.matches(':hover'),focus:document.activeElement===e,disabled:e.disabled===true,
  computedColor:style.color,computedBackground:style.backgroundColor,
  borderColors:['Top','Right','Bottom','Left'].map(side=>style['border'+side+'Color']),
  sourceReference:e.matches('.summary-reference-button,.summary-reference-more'),
  navigationLink:e.matches('.table-action,.summary-source-open,.summary-source-page'),
  selectedSection:e.getAttribute('aria-selected')==='true'||e.getAttribute('aria-current')!==null};
"""


class SourceInteractionsBrowserTest(unittest.TestCase):
    # Reuse transport only. Avoid inheriting the prior suite and running all its
    # tests for a second time merely to get browser helpers.
    setUpClass = classmethod(visual.VisualRedesignBrowserTest.setUpClass.__func__)
    endpoint = classmethod(visual.VisualRedesignBrowserTest.endpoint.__func__)
    execute = classmethod(visual.VisualRedesignBrowserTest.execute.__func__)
    wait_for = classmethod(visual.VisualRedesignBrowserTest.wait_for.__func__)
    cleanup = classmethod(visual.VisualRedesignBrowserTest.cleanup.__func__)
    open_fixture = classmethod(visual.VisualRedesignBrowserTest.open_fixture.__func__)
    click_text = visual.VisualRedesignBrowserTest.click_text
    open_tab = visual.VisualRedesignBrowserTest.open_tab
    pointer_move = visual.VisualRedesignBrowserTest.pointer_move
    pointer_click = visual.VisualRedesignBrowserTest.pointer_click
    escape = visual.VisualRedesignBrowserTest.escape
    settle_frames = visual.VisualRedesignBrowserTest.settle_frames

    def assert_control_contrast(self, surface):
        controls = self.execute(r"""const root=document.querySelector('dialog[open]')||document;return [...root.querySelectorAll('button,a[href]')].filter(e=>{
          const s=getComputedStyle(e);return e.getClientRects().length&&s.visibility==='visible'&&Number(s.opacity)>0&&
            !e.closest('[hidden]')&&(e.textContent.trim()||e.getAttribute('aria-label')||e.title);
          }).map((e,i)=>{e.dataset.contrastId='control-'+i;return {id:e.dataset.contrastId,disabled:e.disabled===true}});""")
        self.assertGreater(len(controls), 0, surface)
        measured = []
        for control in controls:
            result = self.execute(CONTRAST, [control['id']])
            with self.subTest(surface=surface, state='initial-rest', control=result['label']):
                self.assertGreaterEqual(result['ratio'], 4.5 - .005, json.dumps(result, ensure_ascii=False))
        for control in controls:
            identifier = control['id']
            exists = self.execute("return Boolean(document.querySelector('[data-contrast-id=\"'+arguments[0]+'\"]'))", [identifier])
            # A hover preview replaces the inventory's controls. Those removed
            # controls were measured in their resting state before the preview.
            if not exists:
                continue
            self.execute("document.querySelector('[data-contrast-id=\"'+arguments[0]+'\"]').scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})", [identifier])
            self.settle_frames()
            states = ['rest'] if control['disabled'] else ['rest', 'hover', 'focus', 'active']
            for state in states:
                if state == 'rest':
                    self.execute('document.activeElement?.blur()')
                    self.pointer_move(1, 1)
                elif state == 'hover':
                    rect = self.execute("const e=document.querySelector('[data-contrast-id=\"'+arguments[0]+'\"]');if(!e)return null;const r=e.getBoundingClientRect();return {x:(r.left+r.right)/2,y:(r.top+r.bottom)/2}", [identifier])
                    if rect is None:
                        break
                    if not (0 <= rect['x'] < self.execute('return innerWidth') and 0 <= rect['y'] < self.execute('return innerHeight')):
                        continue
                    self.pointer_move(rect['x'], rect['y'])
                elif state == 'focus':
                    self.pointer_move(1, 1)
                    self.endpoint('actions', 'POST', {'actions': [{'type': 'key', 'id': 'contrast-keyboard',
                        'actions': [{'type': 'keyDown', 'value': '\ue004'}, {'type': 'keyUp', 'value': '\ue004'}]}]})
                    self.execute("document.querySelector('[data-contrast-id=\"'+arguments[0]+'\"]')?.focus()", [identifier])
                else:
                    rect = self.execute("const e=document.querySelector('[data-contrast-id=\"'+arguments[0]+'\"]');if(!e)return null;const r=e.getBoundingClientRect();return {x:(r.left+r.right)/2,y:(r.top+r.bottom)/2}", [identifier])
                    if rect is None:
                        break
                    if not (0 <= rect['x'] < self.execute('return innerWidth') and 0 <= rect['y'] < self.execute('return innerHeight')):
                        continue
                    self.pointer_move(rect['x'], rect['y'])
                    self.endpoint('actions', 'POST', {'actions': [{'type': 'pointer', 'id': 'reference-pointer',
                        'parameters': {'pointerType': 'mouse'}, 'actions': [{'type': 'pointerDown', 'button': 0}]}]})
                try:
                    result = self.execute(CONTRAST, [identifier])
                    if result is None:
                        break
                    measured.append({'surface': surface, 'state': state, **result})
                    with self.subTest(surface=surface, state=state, control=result['label']):
                        self.assertGreaterEqual(result['ratio'], 4.5 - .005, json.dumps(result, ensure_ascii=False))
                        if state == 'hover' and result['tag'] == 'BUTTON' and not result['sourceReference'] and not result['navigationLink'] and not result['selectedSection']:
                            # An unverified source retains its semantic alert;
                            # a selected tab remains selected while hovered. Every
                            # ordinary control, including destructive controls,
                            # has a neutral mouse response. Keyboard focus is
                            # deliberately checked separately above.
                            alert_colors = {'rgb(158, 59, 47)', 'rgb(246, 235, 232)'}
                            for color in [result['computedColor'], result['computedBackground'], *result['borderColors']]:
                                self.assertNotIn(color, alert_colors, json.dumps(result, ensure_ascii=False))
                finally:
                    if state == 'active':
                        # Release away from the target: no button is activated,
                        # so this test cannot generate, upload or alter data.
                        self.pointer_move(1, 1)
                        self.endpoint('actions', 'POST', {'actions': [{'type': 'pointer', 'id': 'reference-pointer',
                            'parameters': {'pointerType': 'mouse'}, 'actions': [{'type': 'pointerUp', 'button': 0}]}]})
        return measured

    def test_every_visible_button_and_link_has_aa_contrast_in_interactive_states(self):
        measurements = []
        for page in ('login', 'panel', 'list', 'summary'):
            self.open_fixture(page=page, width=1440)
            measurements += self.assert_control_contrast(page)
        for tab in ('documents', 'tracking'):
            self.open_fixture(width=1440)
            self.open_tab(tab)
            measurements += self.assert_control_contrast(tab)
        for label, surface in (('Cambiar de trámite', 'stage-dialog'), ('Cerrar expediente', 'close-dialog')):
            self.open_fixture(width=1440)
            self.click_text(label)
            self.wait_for("document.querySelector('dialog[open]')")
            measurements += self.assert_control_contrast(surface)
        self.open_fixture(page='panel', width=1440)
        self.click_text('Registrar respuesta')
        self.wait_for("document.querySelector('dialog[open]')")
        measurements += self.assert_control_contrast('response-dialog')
        self.open_fixture(width=1440)
        self.execute("document.querySelector('#summary-section-executive .summary-reference-button').click()")
        self.wait_for("document.querySelector('.summary-source-panel[data-pinned=true]')")
        measurements += self.assert_control_contrast('pinned-source')
        self.open_fixture(width=390)
        self.execute("document.querySelector('#summary-section-executive .summary-reference-button').click()")
        self.wait_for("document.querySelector('dialog[open]')")
        measurements += self.assert_control_contrast('source-dialog')
        self.__class__.contrast_measurements = measurements
        if os.environ.get('SOURCE_INTERACTION_CONTRAST_REPORT'):
            destination = Path(os.environ['SOURCE_INTERACTION_CONTRAST_REPORT'])
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(json.dumps({'browser': 'Firefox', 'method': 'Native pointer hover and active, keyboard modality with DOM focus; computed sRGB foreground over composited ancestor backgrounds',
                'samples': len(measurements), 'minimumRatio': min(item['ratio'] for item in measurements),
                'surfaces': {surface: {'samples': len([item for item in measurements if item['surface'] == surface]),
                    'minimumRatio': min(item['ratio'] for item in measurements if item['surface'] == surface)}
                    for surface in sorted({item['surface'] for item in measurements})},
                'states': sorted({item['state'] for item in measurements})}, ensure_ascii=False, indent=2) + '\n')

    def toolbar_spacing(self):
        return self.execute(r"""const buttons=[...document.querySelectorAll('.summary-reader-toolbar button,.summary-reader-verification button')]
          .filter(e=>e.getClientRects().length&&getComputedStyle(e).visibility==='visible');
          const result=[];for(let i=0;i<buttons.length;i++)for(let j=i+1;j<buttons.length;j++){
            const a=buttons[i].getBoundingClientRect(),b=buttons[j].getBoundingClientRect();
            const dx=Math.max(b.left-a.right,a.left-b.right,0),dy=Math.max(b.top-a.bottom,a.top-b.bottom,0);
            result.push({a:buttons[i].textContent.trim(),b:buttons[j].textContent.trim(),gap:Math.max(dx,dy)});
          }return result;""")

    def assert_toolbar_spacing(self):
        for state in ('rest', 'hover'):
            if state == 'hover':
                self.execute("const b=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='Plegar todo');b.scrollIntoView({block:'center',behavior:'instant'})")
                r = self.execute("const r=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='Plegar todo').getBoundingClientRect();return {x:(r.left+r.right)/2,y:(r.top+r.bottom)/2}")
                self.pointer_move(r['x'], r['y'])
            for pair in self.toolbar_spacing():
                with self.subTest(state=state, pair=pair):
                    self.assertGreaterEqual(pair['gap'], 7.9)

    def test_summary_toolbar_controls_keep_eight_pixel_gap(self):
        for width in (1024, 1280, 1440, 1920):
            with self.subTest(width=width):
                self.open_fixture(width=width)
                self.assert_toolbar_spacing()

    def test_desktop_summary_toolbar_stays_below_header_during_manual_scroll(self):
        for width in (1024, 1280, 1440, 1920):
            self.open_fixture(width=width)
            self.click_text('Desplegar todo')
            for position in (0, 250, 900, 1800):
                self.execute('scrollTo(0, arguments[0])', [position])
                self.settle_frames()
                for state in ('rest', 'hover'):
                    if state == 'hover':
                        r = self.execute("const r=[...document.querySelectorAll('.summary-reader-toolbar button')].find(b=>b.textContent.trim()==='Plegar todo').getBoundingClientRect();return {x:(r.left+r.right)/2,y:(r.top+r.bottom)/2}")
                        self.pointer_move(r['x'], r['y'])
                    result = self.execute("const header=document.querySelector('.app-header').getBoundingClientRect(),toolbar=document.querySelector('.summary-reader-toolbar').getBoundingClientRect(),nav=document.querySelector('.summary-reader-nav').getBoundingClientRect();return {headerBottom:header.bottom,toolbarTop:toolbar.top,toolbarBottom:toolbar.bottom,navTop:nav.top,buttons:[...document.querySelectorAll('.summary-reader-toolbar button')].map(b=>{const r=b.getBoundingClientRect();return {text:b.textContent.trim(),top:r.top,bottom:r.bottom}})}")
                    with self.subTest(width=width, scroll=position, state=state):
                        self.assertGreaterEqual(result['toolbarTop'], result['headerBottom'] - 1, result)
                        self.assertGreaterEqual(result['navTop'], result['toolbarBottom'] - 1, result)
                        for button in result['buttons']:
                            self.assertGreaterEqual(button['top'], result['headerBottom'] - 1, result)
                        for pair in self.toolbar_spacing():
                            self.assertGreaterEqual(pair['gap'], 7.9, pair)

    def test_reference_selection_does_not_paint_statement(self):
        self.open_fixture()
        before = self.execute("return getComputedStyle(document.querySelector('#summary-section-executive .summary-statement')).backgroundColor")
        self.execute("document.querySelector('#summary-section-executive .summary-reference-button').click()")
        self.wait_for("document.querySelector('.summary-source-panel[data-pinned=true]')")
        result = self.execute("const b=document.querySelector('#summary-section-executive .summary-reference-button'),s=getComputedStyle(b);return {copy:getComputedStyle(b.closest('.summary-statement')).backgroundColor,bg:s.backgroundColor,color:s.color,section:document.querySelector('.summary-source-panel').textContent}")
        self.assertEqual(result['copy'], before)
        self.assertEqual(result['bg'], 'rgb(21, 23, 26)')
        self.assertEqual(result['color'], 'rgb(255, 255, 255)')
        self.assertIn('Citado en: Situación del asunto', result['section'])

    def test_wrapped_desktop_references_can_preview_and_pin_each_visible_group(self):
        self.open_fixture(width=1440)
        # A deliberately constrained reference row exercises the same overlap
        # resolver used at narrower reading widths and browser zoom. Recompute
        # native pointer coordinates after every pin; the 2x6 label can reflow.
        self.execute("const line=document.querySelector('#summary-section-executive .summary-reference-line');line.style.maxWidth='240px';line.querySelector('.summary-reference-more').click()")
        self.wait_for("document.querySelectorAll('#summary-section-executive .summary-reference-button').length===6")
        self.execute("document.querySelector('#summary-section-executive .summary-reference-line').scrollIntoView({block:'center',behavior:'instant'})")
        self.assertGreater(self.execute("return new Set([...document.querySelectorAll('#summary-section-executive .summary-reference-button')].map(b=>Math.round(b.getBoundingClientRect().top))).size"), 1)
        for index in range(6):
            result = self.execute("const b=document.querySelectorAll('#summary-section-executive .summary-reference-button')[arguments[0]],r=b.getBoundingClientRect();return {key:b.dataset.sourceKey,x:(r.left+r.right)/2,y:(r.top+r.bottom)/2}", [index])
            self.pointer_move(result['x'], result['y'])
            self.wait_for("document.querySelector('.summary-source-panel .summary-source-context')?.dataset.sourceKey===" + json.dumps(result['key']))
            self.pointer_click(result['x'], result['y'])
            self.wait_for("document.querySelectorAll('#summary-section-executive .summary-reference-button')[" + str(index) + "].getAttribute('aria-pressed')==='true'")
            self.assertLessEqual(self.execute('return document.documentElement.scrollWidth'), 1440)
        self.escape()
        self.wait_for("document.querySelector('.summary-source-panel[data-mode=inventory]')")

    def test_mobile_sticky_index_has_opaque_paper_background_after_scroll(self):
        self.open_fixture(width=390)
        self.click_text('Desplegar todo')
        self.execute("document.querySelector('#summary-section-facts').scrollIntoView({block:'start',behavior:'instant'});scrollBy(0,250)")
        self.settle_frames()
        result = self.execute("const n=document.querySelector('.summary-reader-nav'),r=n.getBoundingClientRect(),s=getComputedStyle(n);return {bg:s.backgroundColor,border:s.borderBottomWidth,top:r.top,bottom:r.bottom,viewport:innerHeight,visible:r.bottom>0&&r.top<innerHeight}")
        self.assertTrue(result['visible'], result)
        self.assertEqual(result['bg'], 'rgb(250, 250, 248)')
        self.assertEqual(result['border'], '1px')

    @unittest.skipUnless(PRIVATE_FIXTURE.is_file(), 'BC-DEMO-006 v5 export is absent: real-text overflow/spacing checks skipped; export frontend/tests/demo-fixtures/bc-demo-006-v5.json to run them')
    def test_private_demo_text_never_overflows_and_keeps_toolbar_spacing(self):
        for width in (390, 1024, 1280, 1366, 1440, 1536, 1920):
            with self.subTest(width=width):
                self.open_fixture(width=width, fixture='local-production')
                self.click_text('Desplegar todo')
                self.assertLessEqual(self.execute('return document.documentElement.scrollWidth'), width)
                if width >= 1024:
                    self.assert_toolbar_spacing()
                self.execute("document.querySelector('#summary-section-executive .summary-reference-button').click()")
                self.wait_for("document.querySelector('dialog[open]')" if width < 1200 else "document.querySelector('.summary-source-panel[data-pinned=true]')")
                self.assertLessEqual(self.execute('return document.documentElement.scrollWidth'), width)
                self.escape()
                self.assertTrue(self.execute("return window.visualRedesignFixture.requests.every(r=>r.method==='GET')"))
                self.assertTrue(self.execute("return JSON.stringify(window.visualRedesignFixture.summary)===window.visualRedesignFixture.originalSerialized"))


if __name__ == '__main__':
    unittest.main(verbosity=2)
