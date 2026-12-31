"""Lock down wrapped case metadata and the sticky header's actual raster.

The header can have top=0 and own every hit-test point while Firefox's default
drawSnapshot reports a one-pixel gap after fractional scrolling. Check the real
compositor's PNG pixels as well as geometry, using the existing transport and
stdlib.
"""
from __future__ import annotations

import base64
import struct
import unittest
import zlib

import test_visual_redesign_ui as visual


def first_png_row(data):
    """Decode the first opaque RGB/RGBA PNG row (WebDriver's screenshot format)."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AssertionError("WebDriver screenshot is not a PNG")
    offset, compressed, header = 8, bytearray(), None
    while offset < len(data):
        length = struct.unpack_from(">I", data, offset)[0]
        kind = data[offset + 4:offset + 8]
        content = data[offset + 8:offset + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", content)
        elif kind == b"IDAT":
            compressed.extend(content)
        offset += length + 12
    width, _, depth, colour, _, _, interlace = header
    if depth != 8 or colour not in (2, 6) or interlace:
        raise AssertionError(f"Unexpected WebDriver PNG format: {header}")
    channels = 4 if colour == 6 else 3
    raw = zlib.decompress(compressed)
    filter_type, scanline = raw[0], bytearray(raw[1:1 + width * channels])
    # Previous-row and upper-left bytes are zero on the first PNG row. Paeth's
    # predictor therefore equals left, and Up contributes zero.
    for index in range(len(scanline)):
        left = scanline[index - channels] if index >= channels else 0
        if filter_type in (1, 4):
            scanline[index] = (scanline[index] + left) & 255
        elif filter_type == 3:
            scanline[index] = (scanline[index] + left // 2) & 255
        elif filter_type not in (0, 2):
            raise AssertionError(f"Unknown PNG filter: {filter_type}")
    return [tuple(scanline[start:start + channels])
            for start in range(0, len(scanline), channels)]


class HeaderMetadataBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        visual.VisualRedesignBrowserTest.setUpClass.__func__(cls)
        # Read the pixels actually presented by Firefox's compositor. Its
        # default drawSnapshot path can invent a one-pixel gap at scrollY=.5.
        # Keep this preference local: readback deliberately returns only the
        # viewport and must never replace full-page captures in other suites.
        cls.endpoint("moz/context", "POST", {"context": "chrome"})
        try:
            cls.execute('Services.prefs.setBoolPref("remote.screenshot.use_readback",true)')
        finally:
            cls.endpoint("moz/context", "POST", {"context": "content"})

    endpoint = classmethod(visual.VisualRedesignBrowserTest.endpoint.__func__)
    execute = classmethod(visual.VisualRedesignBrowserTest.execute.__func__)
    wait_for = classmethod(visual.VisualRedesignBrowserTest.wait_for.__func__)
    cleanup = classmethod(visual.VisualRedesignBrowserTest.cleanup.__func__)
    open_fixture = classmethod(visual.VisualRedesignBrowserTest.open_fixture.__func__)

    def settle(self):
        self.endpoint("execute/async", "POST", {
            "script": "const done=arguments[arguments.length-1];requestAnimationFrame(()=>requestAnimationFrame(done))",
            "args": [],
        })

    def test_case_metadata_never_starts_a_wrapped_row_with_a_separator(self):
        self.open_fixture(width=390)
        # Exercise the exact long AEPD label that wrapped in the reported case.
        self.execute("const spans=document.querySelector('.case-metadata').children;"
                     "spans[2].textContent='Procedimiento ante la AEPD'")
        self.settle()
        items = self.execute("""return [...document.querySelector('.case-metadata').children].map(e=>{
          const r=e.getBoundingClientRect(),before=getComputedStyle(e,'::before'),after=getComputedStyle(e,'::after');
          return {text:e.textContent.trim(),top:r.top,left:r.left,right:r.right,
            before:before.content,after:after.content,afterDisplay:after.display};});""")
        rows = []
        for item in items:
            row = next((row for row in rows if abs(row[0]["top"] - item["top"]) < 4), None)
            if row is None:
                row = []
                rows.append(row)
            row.append(item)
        self.assertGreaterEqual(len(rows), 3, "Fixture must actually wrap metadata")
        for row in rows:
            first = min(row, key=lambda item: item["left"])
            self.assertNotIn("·", first["before"], first)
            self.assertFalse(first["text"].startswith("·"), first)
        for item in items[:-1]:
            self.assertIn("·", item["after"], "Separators must stay with the preceding group")
        self.assertNotIn("·", items[-1]["after"])
        self.assertLessEqual(self.execute("return document.documentElement.scrollWidth"), 390)

    def test_scrolled_header_covers_every_top_pixel_and_owns_its_hit_area(self):
        for width in (390, 1024, 1440):
            self.open_fixture(width=width)
            # The old raster exposes content at scrollY=100.5, despite top=0.
            # Include fractions from the reported tracking screenshots too.
            for offset in (100.5, 752.5, 1029.7667236328125):
                with self.subTest(width=width, offset=offset):
                    self.execute("scrollTo(0,arguments[0])", [offset])
                    self.settle()
                    geometry = self.execute("""const h=document.querySelector('.app-header'),r=h.getBoundingClientRect();
                      const uncovered=[];
                      // Recent Firefox overlays the scrollbar on the last pixels; it owns that strip.
                      const right=document.documentElement.clientWidth-16;
                      for(let y=.25;y<r.bottom;y+=2)for(let x=2;x<right;x+=11){
                        const e=document.elementFromPoint(x,y);if(!e||!(e===h||h.contains(e)))
                          uncovered.push({x,y,element:e?.tagName,className:e?.className});
                      }
                      return {top:r.top,bottom:r.bottom,height:r.height,scrollY,clientWidth:document.documentElement.clientWidth,
                        dpr:devicePixelRatio,background:getComputedStyle(h).backgroundColor,uncovered:uncovered.slice(0,8)};""")
                    self.assertAlmostEqual(geometry["top"], 0, places=3)
                    self.assertGreater(geometry["height"], 44)
                    self.assertEqual(geometry["background"], "rgb(17, 18, 20)")
                    self.assertEqual(geometry["uncovered"], [], geometry)
                    pixels = first_png_row(base64.b64decode(self.endpoint("screenshot")))
                    # Exclude the native scrollbar, which is outside page paint.
                    document_pixels = round(geometry["clientWidth"] * geometry["dpr"])
                    leaked = [index for index, pixel in enumerate(pixels[:document_pixels])
                              if pixel[:3] != (17, 18, 20) or (len(pixel) == 4 and pixel[3] != 255)]
                    self.assertEqual(leaked, [], {"geometry": geometry,
                        "nonHeaderPixels": len(leaked), "first": leaked[:10]})


if __name__ == "__main__":
    unittest.main()
