# -*- coding: utf-8 -*-
"""Genera los documentos ficticios del expediente de demostración BC-DEMO-006.

El caso se inspira en una sentencia pública de fraude bancario. Las identidades, la
entidad, la localidad y los comercios son inventados.

Uso: python generate_documents.py  (requiere reportlab)
"""
import os
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER, TA_RIGHT
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                TableStyle, PageBreak)

OUT = os.path.dirname(os.path.abspath(__file__))

# --- Identidades ficticias -------------------------------------------------
CLIENTE   = "D. Andrés Vilanova Soler"
DNI       = "00000000T"           # DNI de prueba, letra valida para 00000000
IBAN      = "ES00 0000 0000 0000 0000 0000"   # checksum invalido a proposito
TARJETA   = "4921 **** **** 7310"
DOMICILIO = "C/ de Ejemplo 14, 3º 2ª — 00000 Vallserena (Barcelona)"
TELEFONO  = "+34 6XX XXX 310"
BANCO     = "BANCO EJEMPLO, S.A."
DESPACHO  = "Despacho de demostración"

ss = getSampleStyleSheet()
def st(name, **kw):
    base = dict(fontName="Helvetica", fontSize=9.5, leading=13.5, alignment=TA_JUSTIFY)
    base.update(kw)
    return ParagraphStyle(name, **base)

S_BODY   = st("body", spaceAfter=6)
S_H1     = st("h1", fontName="Helvetica-Bold", fontSize=13, leading=17,
              alignment=TA_CENTER, spaceAfter=10, spaceBefore=4)
S_H2     = st("h2", fontName="Helvetica-Bold", fontSize=10.5, leading=14,
              alignment=0, spaceBefore=10, spaceAfter=5)
S_SMALL  = st("small", fontSize=7.5, leading=10, textColor=colors.HexColor("#555555"))
S_RIGHT  = st("right", alignment=TA_RIGHT, fontSize=9)
S_CENTER = st("center", alignment=TA_CENTER, fontSize=9.5)
S_MONO   = st("mono", fontName="Courier", fontSize=8, leading=11, alignment=0)

AVISO = ("Documento ficticio de demostración, inspirado en una sentencia pública. "
         "Identidades, entidad y localidad inventadas.")

def build(fname, flow, title):
    doc = SimpleDocTemplate(
        os.path.join(OUT, fname), pagesize=A4,
        leftMargin=22*mm, rightMargin=22*mm, topMargin=20*mm, bottomMargin=20*mm, invariant=1,
        title=title, author="BriefCite AI — expediente de demostración")
    def deco(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 6.5)
        canvas.setFillColor(colors.HexColor("#888888"))
        canvas.drawString(22*mm, 12*mm, AVISO[:118])
        canvas.drawRightString(A4[0]-22*mm, 12*mm, "pág. %d" % d.page)
        canvas.restoreState()
    doc.build(flow, onFirstPage=deco, onLaterPages=deco)
    print("  ->", fname)

def P(t, s=S_BODY): return Paragraph(t, s)
def SP(h=5):        return Spacer(1, h*mm)

def kv_table(rows, w=(46*mm, 112*mm)):
    t = Table([[P("<b>%s</b>" % a, S_BODY), P(b, S_BODY)] for a, b in rows], colWidths=w)
    t.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("BOTTOMPADDING", (0,0), (-1,-1), 3),
        ("TOPPADDING", (0,0), (-1,-1), 3),
        ("LINEBELOW", (0,0), (-1,-2), 0.25, colors.HexColor("#DDDDDD")),
    ]))
    return t

# ===========================================================================
# DOC-01  Contrato de banca electrónica  (DOC. 1 de la contestación)
# ===========================================================================
f = [P("CONTRATO DE PRESTACIÓN DE SERVICIOS DE BANCA ELECTRÓNICA", S_H1),
     P("Condiciones generales — extracto", S_CENTER), SP(6),
     kv_table([("Entidad", BANCO),
               ("Titular", "%s, con DNI %s" % (CLIENTE, DNI)),
               ("Domicilio", DOMICILIO),
               ("Cuenta asociada", IBAN),
               ("Tarjeta asociada", TARJETA),
               ("Fecha de firma", "14 de marzo de 2019"),
               ("Nº de contrato", "BE-2019-0314-88217")]), SP(7),
     P("CLÁUSULA 4.ª — CREDENCIALES DE SEGURIDAD PERSONALIZADAS", S_H2),
     P("El Titular se obliga a custodiar sus credenciales de seguridad personalizadas "
       "y a adoptar todas las medidas razonables para su protección, conforme al "
       "artículo 41 del Real Decreto-ley 19/2018, de 23 de noviembre, de servicios de pago."),
     P("La Entidad se cerciorará de que dichas credenciales solo sean accesibles para el "
       "usuario facultado para utilizar el instrumento de pago, conforme al artículo 42 "
       "del mismo Real Decreto-ley."),
     P("CLÁUSULA 7.ª — AUTENTICACIÓN REFORZADA DE CLIENTE", S_H2),
     P("La Entidad aplicará autenticación reforzada de cliente cuando el Titular acceda a "
       "su cuenta de pago en línea, inicie una operación de pago electrónico o realice por "
       "canal remoto cualquier acción que pueda entrañar riesgo de fraude, en los términos "
       "del artículo 68 del Real Decreto-ley 19/2018."),
     P("CLÁUSULA 9.ª — ALTA DE DISPOSITIVOS", S_H2),
     P("El Titular podrá vincular hasta tres dispositivos móviles al servicio de banca "
       "electrónica. El alta de un nuevo dispositivo requerirá la introducción de una clave "
       "de un solo uso remitida al número de teléfono registrado."),
     P("CLÁUSULA 12.ª — COMUNICACIÓN DE OPERACIONES NO AUTORIZADAS", S_H2),
     P("El Titular comunicará sin demora indebida a la Entidad, a través del servicio de "
       "atención telefónica 24 horas, cualquier operación de pago no autorizada de la que "
       "tenga conocimiento."),
     SP(8),
     P("Conforme, en Vallserena, a 14 de marzo de 2019.", S_CENTER), SP(10),
     Table([[P("El Titular", S_CENTER), P("Por la Entidad", S_CENTER)]],
           colWidths=(79*mm, 79*mm))]
build("DOC-01_Contrato-banca-electronica.pdf", f, "Contrato de banca electrónica")

# ===========================================================================
# DOC-03  Extracto de movimientos   (DOC. 4 de la demanda)
# ===========================================================================
head = ["Fecha", "Fecha valor", "Concepto", "Importe (€)", "Saldo (€)"]
mov = [
 ["16/09/2022","16/09/2022","NÓMINA SEPT. — CONSTRUCCIONES EJEMPLO SL","2.410,00","4.118,72"],
 ["19/09/2022","19/09/2022","COMPRA TARJ. 7310 — SUPERMERCADO EJEMPLO","-86,41","4.032,31"],
 ["20/09/2022","20/09/2022","ALTA DISPOSITIVO APP — NO RECONOCIDO","0,00","4.032,31"],
 ["20/09/2022","20/09/2022","COMPRA TARJ. 7310 — TECHSTORE EXAMPLE LTD (GB)","-1.003,53","3.028,78"],
 ["20/09/2022","20/09/2022","COMPRA TARJ. 7310 — TECHSTORE EXAMPLE LTD (GB)","-1.003,53","2.025,25"],
 ["21/09/2022","21/09/2022","BLOQUEO CAUTELAR TARJETA 7310","0,00","2.025,25"],
 ["23/09/2022","23/09/2022","RECIBO SUMINISTRO ELÉCTRICO","-71,18","1.954,07"],
 ["30/09/2022","30/09/2022","COMISIÓN MANTENIMIENTO","-12,00","1.942,07"],
]
t = Table([head] + mov, colWidths=(20*mm, 22*mm, 74*mm, 22*mm, 22*mm), repeatRows=1)
t.setStyle(TableStyle([
    ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
    ("FONTNAME", (0,1), (-1,-1), "Helvetica"),
    ("FONTSIZE", (0,0), (-1,-1), 7.6),
    ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#E8E8E8")),
    ("ALIGN", (3,0), (-1,-1), "RIGHT"),
    ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
    ("GRID", (0,0), (-1,-1), 0.25, colors.HexColor("#BBBBBB")),
    ("TOPPADDING", (0,0), (-1,-1), 3.5),
    ("BOTTOMPADDING", (0,0), (-1,-1), 3.5),
    ("TEXTCOLOR", (0,4), (-1,5), colors.HexColor("#B00000")),
    ("FONTNAME", (0,4), (-1,5), "Helvetica-Bold"),
    ("BACKGROUND", (0,3), (-1,3), colors.HexColor("#FFF2CC")),
]))
f = [P("EXTRACTO DE MOVIMIENTOS DE CUENTA", S_H1),
     P(BANCO, S_CENTER), SP(5),
     kv_table([("Titular", CLIENTE), ("IBAN", IBAN),
               ("Período", "del 16 al 30 de septiembre de 2022"),
               ("Tarjeta asociada", TARJETA),
               ("Emitido", "3 de octubre de 2022")]), SP(6),
     t, SP(6),
     P("Los apuntes marcados en rojo corresponden a operaciones sobre las que el titular "
       "ha manifestado desconocimiento. El apunte de 20/09/2022 «ALTA DISPOSITIVO APP — NO "
       "RECONOCIDO» refleja la vinculación de la tarjeta a una aplicación de pago desde un "
       "terminal distinto de los registrados por el titular.", S_SMALL)]
build("DOC-03_Extracto-movimientos.pdf", f, "Extracto de movimientos")

# ===========================================================================
# DOC-04  Denuncia ante los Mossos d'Esquadra  (DOC. 6 de la demanda)
# ===========================================================================
f = [P("DENÚNCIA / DENUNCIA", S_H1),
     P("POLICIA DE LA GENERALITAT — MOSSOS D'ESQUADRA", S_CENTER),
     P("Comissaria de Vallserena", S_CENTER), SP(6),
     kv_table([("Nº de atestado", "MEG-2022-093-114577"),
               ("Fecha de presentación", "25 de septiembre de 2022, 10:20 h"),
               ("Denunciante", "%s, DNI %s" % (CLIENTE, DNI)),
               ("Domicilio", DOMICILIO),
               ("Tipología", "Estafa informática (art. 248.2 CP)"),
               ("Autor", "Desconocido")]), SP(7),
     P("EXPOSICIÓN DE LOS HECHOS", S_H2),
     P("Que el día 20 de septiembre de 2022, sobre las 12:46 horas, el denunciante recibió "
       "en su teléfono móvil un mensaje de texto que aparentaba proceder de su entidad "
       "bancaria, en el que se le informaba de un pre-cargo de <b>984,75 euros</b> y se le "
       "indicaba que, de no reconocer dicho movimiento, accediera al enlace adjunto para "
       "anularlo."),
     P("Que el mensaje se recibió en el mismo hilo de conversación en el que constaban "
       "mensajes anteriores legítimos de la entidad, por lo que el denunciante no albergó "
       "sospecha alguna sobre su procedencia."),
     P("Que al pulsar el enlace accedió a una interfaz que reproducía la apariencia de la "
       "banca electrónica de la entidad, donde introdujo su código de acceso. No llegó a "
       "visualizar en ningún momento el movimiento de 984,75 euros anunciado."),
     P("Que aproximadamente una hora después recibió un nuevo mensaje de la entidad "
       "advirtiendo del registro de operaciones poco habituales, momento en que advirtió "
       "que podía haber sido víctima de un fraude."),
     P("Que puesto en contacto con el departamento de ciberseguridad de la entidad, se le "
       "informó de la existencia de <b>dos cargos fraudulentos por importe de 1.003,53 euros "
       "cada uno</b>, y de que con carácter previo a los mismos se había producido un cambio "
       "de dispositivo móvil por un cliente no identificado."),
     P("Que el denunciante no ha autorizado dichas operaciones ni ha facilitado sus "
       "credenciales a tercero alguno de forma consciente."),
     SP(6),
     P("SOLICITA", S_H2),
     P("Que se tenga por presentada esta denuncia y se proceda a la investigación de los "
       "hechos a los efectos legales oportunos."),
     SP(8),
     Table([[P("El denunciante", S_CENTER), P("El funcionario receptor\nTIP 14.882", S_CENTER)]],
           colWidths=(79*mm, 79*mm))]
build("DOC-04_Denuncia-Mossos-Esquadra.pdf", f, "Denuncia Mossos d'Esquadra")

# ===========================================================================
# DOC-05  Reclamación ante el SAC de la entidad
# ===========================================================================
f = [P("RECLAMACIÓN ANTE EL SERVICIO DE ATENCIÓN AL CLIENTE", S_H1), SP(4),
     kv_table([("Destinatario", "Servicio de Atención al Cliente — %s" % BANCO),
               ("Reclamante", "%s, DNI %s" % (CLIENTE, DNI)),
               ("Cuenta", IBAN),
               ("Fecha", "4 de octubre de 2022"),
               ("Nº de referencia", "SAC-2022-0410-33918")]), SP(7),
     P("HECHOS", S_H2),
     P("<b>PRIMERO.—</b> El reclamante es cliente de esa entidad en virtud de contrato de "
       "banca electrónica suscrito el 14 de marzo de 2019."),
     P("<b>SEGUNDO.—</b> El 20 de septiembre de 2022, a las 12:46 horas, recibió un SMS que "
       "suplantaba la identidad de la entidad, anunciando un pre-cargo de 984,75 euros e "
       "invitándole a pulsar un enlace para anularlo."),
     P("<b>TERCERO.—</b> Con posterioridad se ejecutaron contra su cuenta dos operaciones de "
       "pago no autorizadas de 1.003,53 euros cada una, en un comercio electrónico situado "
       "en el extranjero, que suman <b>2.007,06 euros</b>."),
     P("<b>CUARTO.—</b> Según información facilitada por el propio departamento de "
       "ciberseguridad de la entidad, con carácter previo a dichas operaciones se produjo "
       "el alta de un dispositivo móvil no reconocido por el titular."),
     P("<b>QUINTO.—</b> El reclamante presentó denuncia ante los Mossos d'Esquadra el 25 de "
       "septiembre de 2022, atestado MEG-2022-093-114577."),
     P("FUNDAMENTOS", S_H2),
     P("El artículo 45.1 del Real Decreto-ley 19/2018 obliga al proveedor de servicios de "
       "pago a devolver de inmediato el importe de las operaciones no autorizadas."),
     P("El artículo 44.3 del mismo texto atribuye a la entidad la carga de probar que el "
       "usuario cometió fraude o incurrió en negligencia grave."),
     P("El artículo 68 impone a la entidad la aplicación de autenticación reforzada de "
       "cliente en el acceso a la cuenta en línea y en el inicio de operaciones de pago "
       "electrónico remotas."),
     P("SOLICITA", S_H2),
     P("La devolución íntegra de <b>2.007,06 euros</b> y la restitución de la cuenta al "
       "estado en que se habría encontrado de no haberse ejecutado las operaciones no "
       "autorizadas."),
     SP(8), P("En Vallserena, a 4 de octubre de 2022.", S_CENTER)]
build("DOC-05_Reclamacion-SAC.pdf", f, "Reclamación ante el SAC")

# ===========================================================================
# DOC-06  Respuesta denegatoria del SAC
# ===========================================================================
f = [P("%s" % BANCO, S_H1),
     P("Servicio de Atención al Cliente", S_CENTER), SP(5),
     kv_table([("Referencia", "SAC-2022-0410-33918"),
               ("Destinatario", CLIENTE),
               ("Fecha", "28 de octubre de 2022"),
               ("Asunto", "Resolución de su reclamación")]), SP(7),
     P("Estimado cliente:"), SP(2),
     P("Acusamos recibo de su reclamación de fecha 4 de octubre de 2022, relativa a dos "
       "operaciones de pago de 1.003,53 euros cada una, ejecutadas el 20 de septiembre de "
       "2022 contra la cuenta de su titularidad."),
     P("Analizadas las circunstancias concurrentes, le comunicamos que <b>no procede acceder "
       "a su solicitud de devolución</b>, con base en las siguientes consideraciones:"),
     P("<b>1.</b> Los registros de esta entidad acreditan que las operaciones fueron "
       "autenticadas mediante la introducción correcta de las credenciales de seguridad "
       "personalizadas del titular, registradas con exactitud y contabilizadas, sin que se "
       "aprecie fallo técnico ni deficiencia alguna en el servicio prestado."),
     P("<b>2.</b> Del relato facilitado por usted mismo se desprende que accedió "
       "voluntariamente a un enlace recibido por mensaje de texto e introdujo en él su "
       "código de acceso a la banca electrónica, su firma electrónica y su documento "
       "nacional de identidad."),
     P("<b>3.</b> Esta conducta supone, a juicio de esta entidad, un incumplimiento de las "
       "obligaciones de guarda y custodia de las credenciales de seguridad que le incumben "
       "en virtud de la cláusula 4.ª del contrato suscrito y del artículo 41 del Real "
       "Decreto-ley 19/2018, y constituye <b>negligencia grave</b> a los efectos del "
       "artículo 46 del mismo texto legal."),
     P("<b>4.</b> En consecuencia, la responsabilidad por las pérdidas derivadas de dichas "
       "operaciones corresponde al ordenante."),
     SP(3),
     P("Le informamos de que, agotada esta vía, puede dirigirse al Departamento de Conducta "
       "de Entidades del Banco de España en el plazo y forma legalmente previstos."),
     SP(6), P("Atentamente,", S_BODY), SP(8),
     P("El Titular del Servicio de Atención al Cliente", S_SMALL)]
build("DOC-06_Respuesta-SAC-denegatoria.pdf", f, "Respuesta denegatoria del SAC")

# ===========================================================================
# DOC-07  Log de autenticación aportado por la entidad (DOC. 1 contestación)
# ===========================================================================
log = [
 ["2022-09-20 12:46:02","SMS_IN","—","Mensaje entrante en hilo 21582 (remitente alfanumérico)"],
 ["2022-09-20 12:51:44","LOGIN_OK","83.45.XXX.XXX","Acceso banca electrónica. Credenciales correctas"],
 ["2022-09-20 12:52:10","OTP_SENT","—","Clave de un solo uso enviada a +34 6XX XXX 310"],
 ["2022-09-20 12:52:58","OTP_OK","83.45.XXX.XXX","Clave validada"],
 ["2022-09-20 12:53:31","DEVICE_ADD","91.211.XXX.XXX","Alta de dispositivo: SM-A525F / Android 12"],
 ["2022-09-20 12:53:31","DEVICE_META","91.211.XXX.XXX","Terminal NO presente en la lista de dispositivos del titular"],
 ["2022-09-20 13:07:19","TOKEN_PROV","91.211.XXX.XXX","Tarjeta 7310 provisionada en aplicación de pago"],
 ["2022-09-20 13:12:04","PAY_OK","—","TECHSTORE EXAMPLE LTD (GB) — 1.003,53 EUR — 3DS frictionless"],
 ["2022-09-20 13:12:55","PAY_OK","—","TECHSTORE EXAMPLE LTD (GB) — 1.003,53 EUR — 3DS frictionless"],
 ["2022-09-20 13:49:37","SMS_OUT","—","Aviso al cliente: operaciones poco habituales"],
 ["2022-09-21 09:02:11","CARD_BLOCK","—","Bloqueo cautelar de la tarjeta 7310"],
]
t = Table([["Marca temporal","Evento","IP origen","Detalle"]] + log,
          colWidths=(30*mm, 22*mm, 26*mm, 82*mm), repeatRows=1)
t.setStyle(TableStyle([
    ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
    ("FONTNAME", (0,1), (-1,-1), "Courier"),
    ("FONTSIZE", (0,0), (-1,-1), 6.6),
    ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#E8E8E8")),
    ("GRID", (0,0), (-1,-1), 0.25, colors.HexColor("#BBBBBB")),
    ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
    ("TOPPADDING", (0,0), (-1,-1), 3),
    ("BOTTOMPADDING", (0,0), (-1,-1), 3),
    ("BACKGROUND", (0,5), (-1,6), colors.HexColor("#FFF2CC")),
]))
f = [P("REGISTRO DE AUTENTICACIÓN Y TRAZA DE OPERACIONES", S_H1),
     P("Documento aportado por %s con su escrito de contestación a la demanda" % BANCO, S_CENTER),
     SP(5),
     kv_table([("Cuenta", IBAN), ("Tarjeta", TARJETA),
               ("Rango consultado", "20/09/2022 00:00 — 21/09/2022 23:59 (CEST)"),
               ("Sistema", "Plataforma de autenticación — entorno de producción")]), SP(6),
     t, SP(6),
     P("Nota: las marcas «3DS frictionless» indican que las operaciones se completaron sin "
       "solicitar un segundo factor adicional al titular, por aplicación del análisis de "
       "riesgo transaccional. No consta comunicación al titular del número de terminal "
       "desde el que se solicitó el alta del dispositivo.", S_SMALL)]
build("DOC-07_Log-autenticacion-entidad.pdf", f, "Registro de autenticación")

# ===========================================================================
# DOC-08  Escrito de demanda
# ===========================================================================
f = [P("AL JUZGADO DE PRIMERA INSTANCIA DE VALLSERENA QUE POR TURNO CORRESPONDA", S_H1),
     SP(4),
     P("DEMANDA DE JUICIO VERBAL EN RECLAMACIÓN DE CANTIDAD", S_CENTER), SP(6),
     kv_table([("Demandante", "%s, DNI %s" % (CLIENTE, DNI)),
               ("Demandado", BANCO),
               ("Cuantía", "2.007,06 euros"),
               ("Procedimiento", "Juicio verbal, art. 250.2 LEC"),
               ("Dirección letrada", DESPACHO)]), SP(7),
     P("HECHOS", S_H2),
     P("<b>PRIMERO.— De la relación contractual.</b> Mi mandante es cliente de la entidad "
       "demandada en virtud de contrato de banca electrónica suscrito el 14 de marzo de "
       "2019, que se acompaña."),
     P("<b>SEGUNDO.— Del mensaje fraudulento.</b> El 20 de septiembre de 2022, a las 12:46 "
       "horas, mi mandante recibió un SMS aparentemente procedente de la entidad, en el que "
       "se le informaba de un pre-cargo de 984,75 euros y se le indicaba que, de no "
       "reconocer el movimiento, accediera al enlace adjunto para anularlo. El mensaje se "
       "recibió en el mismo hilo que las comunicaciones legítimas anteriores de la entidad."),
     P("<b>TERCERO.— De la interfaz simulada.</b> Al pulsar el enlace, mi mandante accedió a "
       "una interfaz que reproducía la de la banca electrónica de la entidad, donde "
       "introdujo su código de acceso, sin llegar a visualizar el movimiento anunciado."),
     P("<b>CUARTO.— De las operaciones no autorizadas.</b> Se ejecutaron contra la cuenta de "
       "mi mandante dos operaciones de pago de 1.003,53 euros cada una, que suman "
       "<b>2.007,06 euros</b>, en un comercio electrónico radicado en el extranjero. Con "
       "carácter previo a las mismas se produjo el alta de un dispositivo móvil por un "
       "cliente no identificado, extremo confirmado por el propio departamento de "
       "ciberseguridad de la demandada."),
     P("<b>QUINTO.— De la denuncia.</b> El 25 de septiembre de 2022 se presentó denuncia "
       "ante los Mossos d'Esquadra, atestado MEG-2022-093-114577."),
     P("<b>SEXTO.— De la reclamación previa.</b> El 4 de octubre de 2022 se formuló "
       "reclamación ante el Servicio de Atención al Cliente de la demandada, que fue "
       "desestimada por escrito de 28 de octubre de 2022 alegando negligencia grave del "
       "titular."),
     PageBreak(),
     P("FUNDAMENTOS DE DERECHO", S_H2),
     P("<b>I.— Acción ejercitada.</b> Se ejercita acción de reclamación de cantidad por "
       "incumplimiento contractual al amparo del artículo 1.101 del Código Civil."),
     P("<b>II.— Responsabilidad cuasi-objetiva.</b> La responsabilidad de la banca en línea "
       "es cuasi-objetiva: la entidad está obligada a adoptar medidas de seguridad para "
       "evitar los fraudes informáticos y únicamente queda exenta si acredita negligencia "
       "grave del usuario, con inversión de la carga probatoria al presumirse la falta de "
       "autorización."),
     P("<b>III.— Carga de la prueba.</b> El artículo 44.3 del Real Decreto-ley 19/2018 "
       "atribuye expresamente al proveedor de servicios de pago la carga de probar que el "
       "usuario cometió fraude o negligencia grave. El apartado 2 del mismo precepto "
       "advierte que el mero registro de la utilización del instrumento de pago no basta "
       "para demostrar que la operación fue autorizada."),
     P("<b>IV.— Obligación de devolución.</b> El artículo 45.1 impone la devolución "
       "inmediata del importe de la operación no autorizada y la restitución de la cuenta "
       "al estado anterior."),
     P("<b>V.— Autenticación reforzada.</b> El artículo 68 obliga a aplicar autenticación "
       "reforzada de cliente. La demandada no ha acreditado haber implementado mecanismos "
       "antiphishing, ni haber comunicado al titular el número de terminal desde el que se "
       "solicitó el alta del dispositivo, ni haberle advertido del intento de adquisición "
       "de productos de importe relevante en comercios electrónicos extranjeros."),
     P("<b>VI.— Inexistencia de negligencia grave.</b> El mero hecho de pulsar un enlace no "
       "permite concluir falta de diligencia en la protección de las credenciales, dado el "
       "grado de perfeccionamiento de la simulación empleada."),
     P("<b>VII.— Costas.</b> Artículo 394 LEC."),
     SP(4),
     P("SUPLICO AL JUZGADO", S_H2),
     P("Que teniendo por presentado este escrito lo admita, y en su día dicte sentencia por "
       "la que se condene a la demandada a abonar a mi mandante la cantidad de "
       "<b>2.007,06 euros</b>, más los intereses legales desde la interposición de la "
       "demanda hasta su completa restitución, con expresa imposición de costas."),
     SP(6),
     P("DOCUMENTOS QUE SE ACOMPAÑAN", S_H2),
     P("DOC. 1 — Contrato de banca electrónica.<br/>"
       "DOC. 2 y 3 — Captura del mensaje de texto fraudulento y del enlace.<br/>"
       "DOC. 4 — Extracto de movimientos de la cuenta.<br/>"
       "DOC. 5 — Reclamación ante el Servicio de Atención al Cliente y su respuesta.<br/>"
       "DOC. 6 — Denuncia ante los Mossos d'Esquadra."),
     SP(8), P("En Vallserena, a 21 de noviembre de 2023.", S_CENTER)]
build("DOC-08_Demanda-juicio-verbal.pdf", f, "Demanda de juicio verbal")
