"""Only-ink palette contract against the real app and isolated local fixtures.

No production or external request is made. The walker audits computed paint and
real text contrast; it does not infer correctness from a CSS class name alone.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

import test_visual_redesign_ui as visual

ALERT = 'rgb(158, 59, 47)'
INK = 'rgb(21, 23, 26)'
INK_2 = 'rgb(74, 79, 87)'
WHITE = 'rgb(255, 255, 255)'

PAINT_AUDIT = r"""
const root=document.querySelector('dialog[open]')||document.body;
const rgba=value=>{const values=value.match(/[\d.]+/g)?.map(Number);return values&&values.length>=3?[...values.slice(0,3),values.length>3?values[3]:1]:null};
const visible=e=>{if(e.closest('script,style,noscript,.sr-only'))return false;const s=getComputedStyle(e);return e.getClientRects().length&&s.visibility==='visible'&&Number(s.opacity)>0};
const alert=value=>{const v=rgba(value);return v&&v[0]===158&&v[1]===59&&v[2]===47&&v[3]>0};
const name=e=>e.tagName.toLowerCase()+'.'+String(e.getAttribute('class')||'').trim().replace(/\s+/g,'.');
const redUses=[],unmarked=[],broadMarkers=[];
for(const e of root.querySelectorAll('*')){
 if(!visible(e))continue;const s=getComputedStyle(e),uses=[];
 for(const property of ['color','backgroundColor','fill','stroke'])if(alert(s[property]))uses.push(property);
 for(const side of ['Top','Right','Bottom','Left'])if(parseFloat(s['border'+side+'Width'])>0&&s['border'+side+'Style']!=='none'&&alert(s['border'+side+'Color']))uses.push('border'+side);
 if(!uses.length)continue;const marker=e.closest('[data-tone=alert]'),brand=e.closest('.brand-dot');
 const record={element:name(e),text:(e.textContent||'').trim().slice(0,90),uses,marker:marker?name(marker):null,brand:!!brand};
 redUses.push(record);if(!marker&&!brand)unmarked.push(record);
 if(marker&&marker.matches('html,body,#root,main'))broadMarkers.push(name(marker));
}
const blend=(fg,bg)=>fg.slice(0,3).map((v,i)=>v*fg[3]+bg[i]*(1-fg[3]));
const luminance=rgb=>rgb.map(v=>v/255).map(v=>v<=.04045?v/12.92:Math.pow((v+.055)/1.055,2.4)).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
const background=e=>{const chain=[];for(let n=e;n;n=n.parentElement)chain.unshift(n);let bg=[255,255,255];for(const n of chain){const value=rgba(getComputedStyle(n).backgroundColor);if(value)bg=blend(value,bg);}return bg;};
let samples=0,minimum=Infinity;const failures=[];
const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let node;
while((node=walker.nextNode())){
 const e=node.parentElement;if(!node.textContent.trim()||!visible(e)||e.closest('[aria-hidden=true]'))continue;
 const range=document.createRange();range.selectNodeContents(node);if(![...range.getClientRects()].some(r=>r.width>0&&r.height>0))continue;
 const s=getComputedStyle(e),fg=rgba(s.color);if(!fg)continue;const bg=background(e),text=blend(fg,bg),a=luminance(text),b=luminance(bg),ratio=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
 samples++;minimum=Math.min(minimum,ratio);if(ratio<4.495)failures.push({element:name(e),text:node.textContent.trim().slice(0,90),ratio,color:s.color,background:bg});
}
return {redUses,unmarked,broadMarkers,samples,minimum:Number.isFinite(minimum)?minimum:null,failures};
"""


class InkPaletteBrowserTest(unittest.TestCase):
    setUpClass = classmethod(visual.VisualRedesignBrowserTest.setUpClass.__func__)
    cleanup = classmethod(visual.VisualRedesignBrowserTest.cleanup.__func__)
    endpoint = classmethod(visual.VisualRedesignBrowserTest.endpoint.__func__)
    execute = classmethod(visual.VisualRedesignBrowserTest.execute.__func__)
    wait_for = classmethod(visual.VisualRedesignBrowserTest.wait_for.__func__)
    open_fixture = classmethod(visual.VisualRedesignBrowserTest.open_fixture.__func__)
    open_tab = visual.VisualRedesignBrowserTest.open_tab
    click_text = visual.VisualRedesignBrowserTest.click_text
    pointer_move = visual.VisualRedesignBrowserTest.pointer_move
    pointer_click = visual.VisualRedesignBrowserTest.pointer_click
    escape = visual.VisualRedesignBrowserTest.escape
    settle_frames = visual.VisualRedesignBrowserTest.settle_frames

    def audit(self, surface):
        result = self.execute(PAINT_AUDIT)
        self.assertEqual(result['unmarked'], [], json.dumps({'surface':surface,'unmarked':result['unmarked']}, ensure_ascii=False))
        self.assertEqual(result['broadMarkers'], [], 'An entire screen must not be exempted as an alert')
        self.assertGreater(result['samples'], 0, surface)
        self.assertEqual(result['failures'], [], json.dumps({'surface':surface,'contrast':result['failures']}, ensure_ascii=False))
        self.__class__.paint_measurements = getattr(self.__class__, 'paint_measurements', []) + [{'surface':surface,**result}]
        destination = os.environ.get('INK_ONLY_AUDIT_REPORT')
        if destination:
            path = Path(destination);path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps({'browser':'Firefox','method':'Computed visible foreground/fill/stroke/background/borders and text sRGB over composited ancestor backgrounds; decorative logo dot excluded from text contrast; only data-tone=alert may use alert paint','surfaces':self.__class__.paint_measurements},ensure_ascii=False,indent=2)+'\n')
        return result

    def test_tokens_and_browser_surfaces_use_ink(self):
        self.open_fixture()
        tokens = self.execute("const s=getComputedStyle(document.documentElement);return Object.fromEntries(arguments[0].map(n=>[n,s.getPropertyValue('--'+n).trim().toUpperCase()]))", [['alert','alert-tint','warn','verified','paper-3','underline','brand-dot','paper','paper-2','surface','ink','ink-2','ink-hover','rule','bar']])
        self.assertEqual(tokens, {'alert':'#9E3B2F','alert-tint':'#F6EBE8','warn':'#80612A','verified':'#3E6650','paper-3':'#F1F0EC','underline':'#B9B9B2','brand-dot':'#9E3B2F','paper':'#FAFAF8','paper-2':'#EFEFEA','surface':'#FFFFFF','ink':'#15171A','ink-2':'#4A4F57','ink-hover':'#2A2D32','rule':'#DEDED8','bar':'#111214'})
        for source in (visual.ROOT/'frontend/src').glob('*'):
            if source.suffix in ('.css','.tsx','.ts'):
                self.assertNotIn('--rubric',source.read_text(),str(source))
        result=self.execute("const s=getComputedStyle(document.documentElement),sel=getComputedStyle(document.documentElement,'::selection');return {caret:s.caretColor,accent:s.accentColor,selection:sel.backgroundColor}")
        self.assertEqual(result,{'caret':INK,'accent':INK,'selection':'rgb(239, 239, 234)'})
        self.execute("document.querySelector('.main-nav a').focus()")
        self.assertEqual(self.execute("return getComputedStyle(document.activeElement).outlineColor"), WHITE)
        self.execute("document.getElementById('documents-tab').focus()")
        self.assertEqual(self.execute("return getComputedStyle(document.activeElement).outlineColor"), INK)

    def test_visible_red_is_reserved_for_alerts_and_all_text_has_aa_contrast(self):
        for width in (390,1440):
            for page in ('login','panel','list','summary'):
                with self.subTest(width=width,page=page):
                    self.open_fixture(page=page,width=width)
                    if page=='summary':self.click_text('Desplegar todo')
                    self.audit(f'{page}-{width}')
            for tab in ('documents','tracking'):
                self.open_fixture(width=width);self.open_tab(tab);self.audit(f'{tab}-{width}')
            self.open_fixture(width=width)
            self.execute("document.querySelector('#summary-section-executive .summary-reference-button').click()")
            self.wait_for("document.querySelector('dialog[open]')" if width<1200 else "document.querySelector('.summary-source-panel[data-pinned=true]')")
            self.audit(f'pinned-or-sheet-{width}')
        for state in ('error','ink-generation-error'):
            self.open_fixture(page='panel' if state=='error' else 'case',state=state)
            self.wait_for("document.querySelector('[data-tone=alert]')")
            self.audit(state)
        self.open_fixture(state='ink-document-error');self.open_tab('documents')
        self.wait_for("document.querySelector('[data-tone=alert]')")
        self.audit('document-processing-error')
        self.open_fixture(state='ink-ocr-error');self.open_tab('documents')
        self.execute("document.querySelectorAll('.document-actions button')[1].click()")
        self.wait_for("document.querySelector('.ocr-failed[data-tone=alert]')")
        self.assertTrue(self.execute("return !!document.querySelector('.ocr-failed svg')"))
        self.audit('ocr-error')

    def test_case_references_and_action_titles_have_the_chosen_weights(self):
        for page,selector in (('panel','.work-reference'),('list','.work-reference'),('summary','.case-metadata .reference-tag')):
            self.open_fixture(page=page)
            records=self.execute("return [...document.querySelectorAll(arguments[0])].map(e=>{const s=getComputedStyle(e);return {text:e.textContent,color:s.color,weight:s.fontWeight,figures:s.fontVariantNumeric,spacing:parseFloat(s.letterSpacing),size:parseFloat(s.fontSize)}})",[selector])
            self.assertTrue(records,selector)
            for row in records:
                with self.subTest(page=page,reference=row['text']):
                    self.assertEqual(row['weight'],'400');self.assertEqual(row['color'],INK_2)
                    self.assertIn('tabular-nums',row['figures']);self.assertAlmostEqual(row['spacing']/row['size'],.01,delta=.0005)
        self.open_fixture(page='panel')
        weights=self.execute("return [...document.querySelectorAll('.hitos-table .wide-cell > strong')].map(e=>getComputedStyle(e).fontWeight)")
        self.assertTrue(weights);self.assertEqual(set(weights),{'500'})
        self.open_fixture(page='list')
        weights=self.execute("return [...document.querySelectorAll('.cases-table .action-title')].map(e=>getComputedStyle(e).fontWeight)")
        self.assertTrue(weights);self.assertEqual(set(weights),{'500'})
        self.open_fixture(state='ink-history-reference');self.open_tab('tracking')
        weights=self.execute("return [...document.querySelectorAll('.tracking-item .item-title-line > strong')].map(e=>getComputedStyle(e).fontWeight)")
        self.assertTrue(weights);self.assertEqual(set(weights),{'500'})
        self.assertEqual(self.execute("return getComputedStyle(document.querySelector('.case-hero h1')).fontWeight"),'500')
        self.assertIn('Source Serif 4',self.execute("return getComputedStyle(document.querySelector('.case-hero h1')).fontFamily"))
        reference=self.execute("const e=document.querySelector('.history-title .reference-tag'),s=e&&getComputedStyle(e);return s?{color:s.color,weight:s.fontWeight,figures:s.fontVariantNumeric}:null")
        self.assertIsNotNone(reference)
        self.assertEqual(reference,{'color':INK_2,'weight':'400','figures':'tabular-nums'})

    def test_verified_sources_are_neutral_unverified_are_alert_and_pin_stays_readable(self):
        self.open_fixture()
        self.click_text('Desplegar todo')
        self.wait_for("document.querySelector('.summary-reference-button[data-tone=alert]')")
        verified=self.execute("return [...document.querySelectorAll('.summary-reference-button')].filter(e=>!e.matches('[data-tone=alert]')).map(e=>{const s=getComputedStyle(e);return {color:s.color,decoration:s.textDecorationLine,underline:s.textDecorationColor}})")
        self.assertTrue(verified)
        for row in verified:
            self.assertEqual(row['color'],INK_2);self.assertIn('underline',row['decoration']);self.assertEqual(row['underline'],'rgb(185, 185, 178)')
        warning=self.execute("const e=document.querySelector('.summary-reference-button[data-tone=alert]'),s=getComputedStyle(e);return {color:s.color,weight:s.fontWeight,icon:!!e.querySelector('svg'),text:e.textContent.trim()}")
        self.assertEqual(warning['color'],ALERT);self.assertEqual(warning['weight'],'600');self.assertTrue(warning['icon']);self.assertTrue(warning['text'])
        self.execute("document.querySelector('#summary-section-executive .summary-reference-button').click()")
        self.wait_for("document.querySelector('.summary-source-panel[data-pinned=true]')")
        pin=self.execute("const e=document.querySelector('.summary-reference-button.is-pinned'),s=getComputedStyle(e);return {color:s.color,background:s.backgroundColor,padding:s.padding,borderRadius:s.borderRadius}")
        self.assertEqual(pin,{'color':WHITE,'background':INK,'padding':'1px 6px','borderRadius':'2px'})
        self.audit('verified-pin')
        self.execute("document.querySelector('.summary-reference-button[data-tone=alert]').click()")
        self.wait_for("document.querySelector('.summary-reference-button.is-unverified.is-pinned')")
        warning=self.execute("const e=document.querySelector('.summary-reference-button.is-unverified.is-pinned'),s=getComputedStyle(e);return {color:s.color,background:s.backgroundColor,icon:!!e.querySelector('svg')}")
        self.assertEqual(warning['color'],ALERT);self.assertNotEqual(warning['background'],INK);self.assertTrue(warning['icon'])
        self.audit('unverified-pin')
        self.assertEqual(self.execute("return getComputedStyle(document.querySelector('.summary-attention')).backgroundColor"),'rgb(241, 240, 236)')

    def test_printed_references_are_black_except_unverified_sources(self):
        self.open_fixture(width=390)
        self.click_text('Plegar todo')
        expected_alert_documents=set(re.findall(r'DOC-\d+',self.execute("return [...document.querySelectorAll('.summary-reference-print [data-tone=alert]')].map(e=>e.textContent).join(' ')")))
        encoded=self.endpoint('print','POST',{'background':True,'orientation':'portrait','scale':1,
            'page':{'width':21,'height':29.7},'margin':{'top':1.2,'bottom':1.2,'left':1.2,'right':1.2}})
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'ink-only.pdf';path.write_bytes(base64.b64decode(encoded))
            xml=subprocess.check_output(['pdftohtml','-xml','-hidden','-stdout',str(path)],text=True,stderr=subprocess.DEVNULL)
        document=ET.fromstring(xml)
        fonts={font.attrib['id']:font.attrib for font in document.iter('fontspec')}
        references=[{'text':''.join(node.itertext()),'color':fonts[node.attrib['font']]['color'].lower()}
          for node in document.iter('text') if re.search(r'DOC-\d+', ''.join(node.itertext()))
          and 'LibreFranklin_500wght' in fonts[node.attrib['font']]['family']]
        self.assertGreater(len(references),20,'Print must include citations from collapsed sections too')
        def same_color(actual,expected):
            # Firefox serializes normalized PDF RGB components as floats;
            # Poppler can quantize one channel by one 8-bit step (47 -> 46).
            return all(abs(int(actual[index:index+2],16)-int(expected[index:index+2],16))<=1 for index in (1,3,5))
        red=[]
        for item in references:
            self.assertTrue(same_color(item['color'],'#15171a') or same_color(item['color'],'#9e3b2f'),item)
            if same_color(item['color'],'#9e3b2f'):
                red.append(item)
                self.assertLessEqual(set(re.findall(r'DOC-\d+',item['text'])),expected_alert_documents,item)
        self.assertTrue(red,'The unverified reference must stay visibly alert in print')


if __name__=='__main__':unittest.main()
