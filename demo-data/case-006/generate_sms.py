# -*- coding: utf-8 -*-
"""DOC-02: captura de pantalla del SMS fraudulento.

Se genera como imagen y se empaqueta en un PDF SIN capa de texto, para que el
dato clave (el importe de 984,75 EUR y la hora) solo sea recuperable por OCR.
"""
import os
import time
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.dirname(os.path.abspath(__file__))
FONTS = os.getenv("DEJAVU_DIR", "/usr/share/fonts/TTF")
F = os.path.join(FONTS, "DejaVuSans.ttf")
FB = os.path.join(FONTS, "DejaVuSans-Bold.ttf")
def fnt(p, s): return ImageFont.truetype(p, s)

W, H = 1080, 1920
img = Image.new("RGB", (W, H), "#ECE9E4")
d = ImageDraw.Draw(img)

f_tiny, f_sm, f_md, f_bd = fnt(F,26), fnt(F,30), fnt(F,34), fnt(FB,38)

# barra de estado
d.rectangle([0,0,W,66], fill="#0B3C5D")
d.text((28,20), "09:41", font=f_tiny, fill="white")
d.text((W-210,20), "4G  ▮▮▮  87%", font=f_tiny, fill="white")

# cabecera del hilo
d.rectangle([0,66,W,214], fill="#F7F5F2")
d.ellipse([34,96,124,186], fill="#C8102E")
d.text((60,120), "B", font=fnt(FB,48), fill="white")
d.text((150,104), "BANCO EJEMPLO", font=f_bd, fill="#111111")
d.text((150,156), "Remitente alfanumérico", font=f_tiny, fill="#777777")
d.line([0,214,W,214], fill="#D8D4CE", width=3)

y = 268

def bubble(text_lines, ts, incoming=True, danger=False):
    global y
    pad, maxw = 30, 720
    lh = 46
    hgt = lh*len(text_lines) + pad*2 + 34
    x0 = 44 if incoming else W-44-maxw
    fill = "#FFFFFF" if incoming else "#DCF8C6"
    if danger: fill = "#FFFFFF"
    d.rounded_rectangle([x0, y, x0+maxw, y+hgt], radius=26, fill=fill,
                        outline="#D8D4CE", width=2)
    ty = y + pad
    for ln in text_lines:
        d.text((x0+pad, ty), ln, font=f_sm, fill="#111111")
        ty += lh
    d.text((x0+maxw-pad-110, y+hgt-42), ts, font=f_tiny, fill="#888888")
    y += hgt + 26

# mensajes legitimos previos, mismo hilo
bubble(["Hemos abonado su nomina de",
        "septiembre en la cuenta *0000."], "16 sept 08:05")
bubble(["Su clave de un solo uso para la",
        "operacion en SUPER es 447192.",
        "No la comparta con nadie."], "19 sept 18:22")

# separador de dia
d.text((W//2-90, y+6), "20 de septiembre", font=f_tiny, fill="#8A8A8A")
y += 62

# el SMS fraudulento
bubble(["BANCO EJEMPLO: Se ha registrado un",
        "pre-cargo de 984,75 EUR en su",
        "cuenta a las 12:46 h.",
        "",
        "Si NO reconoce este movimiento,",
        "anulelo de inmediato en:",
        "http://bancoejemplo-seguridad.",
        "verificacion-cliente.invalid/anular",
        "",
        "Dispone de 15 minutos."], "20 sept 12:46", danger=True)

bubble(["BANCO EJEMPLO: Hemos detectado",
        "operaciones poco habituales en su",
        "cuenta. Si no las reconoce, llame",
        "al 900 000 000."], "20 sept 13:49")

# barra inferior de composicion
d.rectangle([0,H-140,W,H], fill="#F7F5F2")
d.rounded_rectangle([40,H-116,W-170,H-28], radius=44, fill="white", outline="#D8D4CE", width=2)
d.text((76,H-88), "Mensaje de texto", font=f_sm, fill="#A0A0A0")
d.ellipse([W-146,H-118,W-36,H-26], fill="#0B3C5D")

png = os.path.join(OUT, ".sms.png")
img.save(png, "PNG")

# a PDF sin capa de texto
pdf = os.path.join(OUT, "DOC-02_Captura-SMS-fraudulento.pdf")
img.convert("RGB").save(pdf, "PDF", resolution=180.0,
                         creationDate=time.gmtime(0), modDate=time.gmtime(0))
os.remove(png)
print("  ->", os.path.basename(pdf))
