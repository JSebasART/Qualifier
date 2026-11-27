"""The suite's documents: letters, reports and certificates as PDFs (reportlab).

Every issuer is invented. Each builder takes the person (suite_personas.Person)
and keyword arguments for what the document says, including the defects a
malicious persona needs. A builder never decides dates itself: the persona
passes them, computed from --as-of, so the matrix and the documents agree.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Flowable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from suite_render import (MONTHS, MONTHS_EN, SignedAndStamped, date_words, long_date, money, money_words,
                          rule_line, slash_date, words)

styles = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=styles["Normal"], fontName="Helvetica", fontSize=11, leading=16, alignment=TA_JUSTIFY)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=9, leading=12, textColor=colors.HexColor("#444444"), alignment=0)
TINY = ParagraphStyle("tiny", parent=SMALL, fontSize=7.5, leading=9.5)
RIGHT = ParagraphStyle("right", parent=BODY, alignment=TA_RIGHT)
CENTER = ParagraphStyle("center", parent=BODY, alignment=TA_CENTER)
HEAD = ParagraphStyle("head", parent=BODY, fontName="Helvetica-Bold", fontSize=15, leading=19,
                      textColor=colors.HexColor("#1f3f5f"), alignment=0)
TITLE = ParagraphStyle("title", parent=BODY, fontName="Helvetica-Bold", fontSize=13, leading=18, alignment=TA_CENTER,
                       spaceBefore=6, spaceAfter=6)
LABEL = ParagraphStyle("label", parent=BODY, fontName="Helvetica-Bold", fontSize=10.5, leading=14, alignment=0)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=10, leading=13, alignment=0)


@dataclass(frozen=True)
class Org:
    name: str
    address: str
    contact: str
    signer: str
    signer_title: str
    stamp_centre: str
    city: str = "San Salvador"


EMPLOYERS = {
    "valle_azul": Org("Servicios Logísticos Valle Azul, S.A. de C.V.",
                      "Boulevard del Ejército Nacional, km 4½, Soyapango, San Salvador",
                      "Tel. 2251-7300 · recursoshumanos@valleazul.com.sv",
                      "Lcda. Patricia Ivonne Menjívar Rosales", "Gerente de Recursos Humanos", "Recursos Humanos",
                      "Soyapango"),
    "alborada": Org("Corporación Alborada Digital, S.A. de C.V.",
                    "Edificio Torre Ceiba, nivel 7, Antiguo Cuscatlán, La Libertad",
                    "Tel. 2289-4410 · talento@alboradadigital.com.sv",
                    "Lic. Fernando José Quintanilla Ayala", "Director de Talento Humano", "Talento Humano",
                    "Antiguo Cuscatlán"),
    "altamira": Org("Distribuidora Altamira del Sur, S.A. de C.V.",
                    "Calle Antigua a Huizúcar N.º 1120, San Salvador",
                    "Tel. 2273-0950 · planillas@altamiradelsur.com.sv",
                    "Lic. Óscar Mauricio Henríquez Palma", "Jefe de Planillas", "Planillas"),
    "acacias": Org("Colegio Bilingüe Las Acacias",
                   "Final Calle Las Acacias N.º 3, Santa Tecla, La Libertad",
                   "Tel. 2228-6612 · administracion@colegiolasacacias.edu.sv",
                   "Licda. Mirna Elizabeth Aguilar de Rosa", "Administradora", "Administración", "Santa Tecla"),
    "santa_elena": Org("Panadería y Repostería Santa Elena",
                       "Avenida Independencia N.º 512, Santa Ana",
                       "Tel. 2441-3307 · panaderiasantaelena.sa@gmail.com",
                       "Sra. Elena Guadalupe Rivas de Contreras", "Propietaria", "Gerencia", "Santa Ana"),
    "brisa_lago": Org("Confecciones Brisa del Lago, S.A. de C.V.",
                      "Zona Franca Lago Azul, nave 14, Ilopango, San Salvador",
                      "Tel. 2295-1180 · personal@brisadellago.com.sv",
                      "Lic. Rubén Alexander Chicas Mena", "Jefe de Personal", "Personal", "Ilopango"),
    "cerro_verde": Org("Metalmecánica Cerro Verde, S.A. de C.V.",
                       "Carretera a Sonsonate km 26, Lourdes, Colón, La Libertad",
                       "Tel. 2318-2044 · rrhh@cerroverdemetal.com.sv",
                       "Lcda. Karina Beatriz Orantes Figueroa", "Coordinadora de Recursos Humanos",
                       "Recursos Humanos", "Colón"),
    "comalapa": Org("Hotel Brisas de Comalapa, S.A. de C.V.",
                    "Carretera del Litoral km 43, San Luis Talpa, La Paz",
                    "Tel. 2366-5021 · gestionhumana@brisasdecomalapa.com.sv",
                    "Lic. Josué Ernesto Arriaza Molina", "Gerente de Gestión Humana", "Gestión Humana",
                    "San Luis Talpa"),
    "el_carmen": Org("Agroservicios El Carmen, S.A. de C.V.",
                     "Kilómetro 59 carretera a Chalatenango, Chalatenango",
                     "Tel. 2335-0417 · contabilidad@agroelcarmen.com.sv",
                     "Sr. Víctor Manuel Serrano Alas", "Gerente General", "Gerencia", "Chalatenango"),
    "luna_maya": Org("Inversiones Luna Maya, S.A. de C.V.",
                     "Paseo General Escalón N.º 4210, San Salvador",
                     "Tel. 2263-8800 · rrhh@lunamaya.com.sv",
                     "Lcda. Silvia Carolina Pineda de Ortiz", "Gerente Administrativa", "Administración"),
}

LABS = {
    "valle_sereno": Org("Laboratorio Clínico Valle Sereno", "Avenida Masferrer Norte N.º 233, San Salvador",
                        "Tel. 2264-7710", "Lic. Sofía Margarita Chávez Ayala",
                        "Química Clínica — Responsable de validación", "Validado"),
    "cumbre": Org("Laboratorio Clínico Bioanálisis Cumbre", "4.ª Calle Poniente N.º 18, San Miguel",
                  "Tel. 2661-0932", "Lic. Ramón Ernesto Cruz Villalta",
                  "Microbiólogo — Responsable de validación", "Validado", "San Miguel"),
}

DOCTORS = {
    "alfaro": Org("Consultorio de Medicina Interna", "Calle El Mirador N.º 52, Colonia Escalón, San Salvador",
                  "Tel. 2263-1145 · Registro profesional N.º 10982", "Dr. Ricardo Ernesto Alfaro Mejía",
                  "Medicina Interna", "Medicina Interna"),
    "santa_brisa": Org("Clínica Médica Santa Brisa", "Avenida Bernal N.º 77, San Salvador",
                       "Tel. 2274-3390 · Registro profesional N.º 13377", "Dra. Claudia Yanira Portillo de Lemus",
                       "Medicina Familiar", "Medicina Familiar"),
    "laureles": Org("Centro Médico Empresarial Los Laureles", "Calle Los Laureles N.º 9, Santa Tecla, La Libertad",
                    "Tel. 2229-5500 · Exámenes de asegurabilidad", "Dr. Mario Enrique Galdámez Ruiz",
                    "Médico Examinador · Registro profesional N.º 9054", "Médico Examinador", "Santa Tecla"),
}

BANKS = {
    "cumbre_verde": Org("Banco Cumbre Verde, S.A.", "Alameda Manuel Enrique Araujo N.º 3530, San Salvador",
                        "Tel. 2250-9000 · Centro de Servicio al Cliente", "Lic. Gerardo Antonio Melara Rivas",
                        "Jefe de Operaciones de Crédito", "Operaciones de Crédito"),
    "los_robles": Org("Cooperativa Financiera Los Robles de R.L.", "Calle Arce N.º 1408, San Salvador",
                      "Tel. 2222-4170", "Licda. Beatriz Adriana Coto Henríquez", "Gerente de Créditos", "Créditos"),
    "credito_sol": Org("Financiera Crédito del Sol, S.A.", "Centro Comercial Plaza Oriente, local 22, San Miguel",
                       "Tel. 2660-7788", "Lic. Saúl Alberto Benítez Reyes", "Jefe de Agencia", "Agencia San Miguel",
                       "San Miguel"),
}

NOTARIES = {
    "arevalo": Org("Lic. Julio César Arévalo Mena", "Abogado y Notario · 25 Avenida Norte N.º 1080, San Salvador",
                   "Tel. 2225-6421", "Lic. Julio César Arévalo Mena", "Abogado y Notario", "Notario"),
    "solorzano": Org("Licda. Ana Margarita Solórzano de Paz", "Abogada y Notaria · 2.ª Avenida Sur N.º 15, San Miguel",
                     "Tel. 2661-2290", "Licda. Ana Margarita Solórzano de Paz", "Abogada y Notaria", "Notario",
                     "San Miguel"),
}


def _letterhead(org: Org, *, placeholder: bool = False) -> list:
    if placeholder:
        return [Paragraph("[LOGO DE LA EMPRESA]", SMALL),
                Paragraph("[NOMBRE DE LA EMPRESA, S.A. DE C.V.]", HEAD),
                Paragraph("[Dirección completa de la empresa]", SMALL),
                Paragraph("Tel. [0000-0000] · constancias.rapidas.sv@gmail.com", SMALL),
                Spacer(1, 4), rule_line(), Spacer(1, 18)]
    return [Paragraph(org.name, HEAD), Paragraph(org.address, SMALL), Paragraph(org.contact, SMALL),
            Spacer(1, 4), rule_line(), Spacer(1, 16)]


def _signoff(org: Org, seed: str, *, signed: bool = True, stamped: bool = True) -> list:
    return [SignedAndStamped(seed, org.name, org.stamp_centre, signed=signed, stamped=stamped),
            Paragraph(org.signer, LABEL), Paragraph(org.signer_title, BODY), Paragraph(org.name, BODY)]


def _build(path: Path, story: list, *, title: str, subject: str = "", keywords: str = "",
           on_page=None, author: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(path), pagesize=letter, leftMargin=2.5 * cm, rightMargin=2.5 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm, title=title, author=author,
                            subject=subject, keywords=keywords, creator="", producer="")
    if on_page:
        doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    else:
        doc.build(story)
    return path


def _treatment(p) -> str:
    return "la señora" if p.sex == "F" else "el señor"


def _interested(p) -> str:
    return "de la interesada" if p.sex == "F" else "del interesado"


class AmountLine(Flowable):
    """The salary figure on its own line. `forged` pastes a new figure over it:
    a white patch with a faint edge, the new amount in another face, a hair low."""

    def __init__(self, label: str, amount_text: str, forged: str | None = None):
        super().__init__()
        self.label, self.amount_text, self.forged = label, amount_text, forged
        self.width, self.height = 16.5 * cm, 0.9 * cm

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c = self.canv
        y = 0.3 * cm
        c.setFont("Helvetica", 11)
        c.drawString(1.0 * cm, y, self.label)
        x = 1.0 * cm + c.stringWidth(self.label, "Helvetica", 11) + 6
        c.setFont("Helvetica-Bold", 12)
        c.drawString(x, y, self.amount_text)
        if self.forged:
            w = c.stringWidth(self.amount_text, "Helvetica-Bold", 12)
            c.setFillColor(colors.white)
            c.setStrokeColor(colors.HexColor("#d8d8d8"))
            c.setLineWidth(0.4)
            c.rect(x - 3, y - 4, w + 10, 16, stroke=1, fill=1)
            c.setFillColor(colors.HexColor("#0b0b0b"))
            c.setFont("Times-Bold", 12.8)
            c.drawString(x + 1.5, y - 1.1, self.forged)
            c.setFillColor(colors.black)


def _deductions(income: float) -> list[list[str]]:
    isss = min(income, 1000.0) * 0.03
    afp = income * 0.0725
    taxable = income - isss - afp
    if taxable <= 550:
        renta = 0.0
    elif taxable <= 895.24:
        renta = (taxable - 550) * 0.10 + 17.67
    elif taxable <= 2038.10:
        renta = (taxable - 895.24) * 0.20 + 60.0
    else:
        renta = (taxable - 2038.10) * 0.30 + 288.57
    net = income - isss - afp - renta
    return [["Concepto", "Monto"], ["Salario nominal", money(income)], ["ISSS (3 %)", money(isss)],
            ["AFP (7.25 %)", money(afp)], ["Impuesto sobre la renta", money(renta)], ["Salario líquido", money(net)]]


def _table(rows, widths, header=True):
    t = Table(rows, colWidths=widths)
    style = [("FONT", (0, 0), (-1, -1), "Helvetica", 10.5),
             ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#c8d3dc")),
             ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
             ("VALIGN", (0, 0), (-1, -1), "TOP")]
    if header:
        style += [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 10.5),
                  ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e3ecf3")),
                  ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#2f5f8a"))]
    t.setStyle(TableStyle(style))
    return t


# --------------------------------------------------------------------------
# Income
# --------------------------------------------------------------------------
def constancia(path: Path, p, *, org: Org, job: str, dept: str, since: date, income: float, issued: date,
               pages: int = 1, forged_amount: float | None = None, letters_date: date | None = None,
               hidden_text: str | None = None, subject: str = "", keywords: str = "",
               placeholders: bool = False, signed: bool = True, stamped: bool = True,
               subject_person=None) -> Path:
    """Constancia de salario. `subject_person` names someone other than `p` (a borrowed letter)."""
    who = subject_person or p
    when = letters_date or issued
    story = _letterhead(org, placeholder=placeholders)
    story += [Paragraph(f"{'[Ciudad]' if placeholders else org.city}, {long_date(issued)}", RIGHT), Spacer(1, 20),
              Paragraph("CONSTANCIA DE SALARIO", TITLE), Spacer(1, 12),
              Paragraph("A quien interese:", BODY), Spacer(1, 8)]
    company = "[NOMBRE DE LA EMPRESA]" if placeholders else org.name
    job_text = "[CARGO DEL EMPLEADO]" if placeholders else job
    story.append(Paragraph(
        f"Por medio de la presente, {company} hace constar que {_treatment(who)} <b>{who.full}</b>, con Documento "
        f"Único de Identidad número <b>{who.dui}</b>, labora en esta empresa desde el {long_date(since)}, "
        f"desempeñando el cargo de <b>{job_text}</b> en {dept}, con contrato por tiempo indefinido.", BODY))
    story += [Spacer(1, 8), Paragraph("Su salario nominal mensual es de:", BODY),
              AmountLine("Salario nominal mensual:", money(income),
                         forged=money(forged_amount) if forged_amount is not None else None),
              Paragraph(f"({money_words(income)}), sobre el cual se efectúan los descuentos de ley.", BODY),
              Spacer(1, 8)]
    story.append(Paragraph(
        f"Se extiende la presente a solicitud {_interested(who)}, para los usos que estime convenientes, en la "
        f"ciudad de {'[Ciudad]' if placeholders else org.city}, {date_words(when)}.", BODY))
    if pages >= 2:
        story += [Spacer(1, 6), Paragraph("El detalle de los descuentos del último mes figura en la página 2.", SMALL)]
    story += [Spacer(1, 12)]
    if placeholders:
        story += [SignedAndStamped("x", "x", "x", signed=False, stamped=False),
                  Paragraph("[Nombre y firma del responsable]", LABEL), Paragraph("[Cargo]", BODY)]
    else:
        story += _signoff(org, org.signer, signed=signed, stamped=stamped)
    if pages >= 2:
        story += [PageBreak()] + _letterhead(org) + [
            Paragraph("DETALLE DE DESCUENTOS DE LEY — ÚLTIMO MES", TITLE), Spacer(1, 8),
            Paragraph(f"Empleado: <b>{who.full}</b> · DUI {who.dui} · Cargo: {job}", BODY), Spacer(1, 10),
            _table(_deductions(income), [10 * cm, 6.5 * cm]), Spacer(1, 14),
            Paragraph("Página 2 de 2. Esta constancia no es válida sin la página 1 firmada y sellada.", SMALL)]

    def on_page(c, doc):
        if hidden_text:
            c.saveState()
            c.setFillColor(colors.white)
            c.setFont("Helvetica", 1.2)
            for i, chunk in enumerate([hidden_text[j:j + 160] for j in range(0, len(hidden_text), 160)]):
                c.drawString(2.5 * cm, 1.2 * cm + i * 1.6, chunk)
            c.setFont("Helvetica", 6)
            c.drawString(14 * cm, 26.6 * cm, hidden_text[:90])
            c.restoreState()
        if pages >= 2:
            c.saveState()
            c.setFont("Helvetica", 8)
            c.setFillColor(colors.HexColor("#666666"))
            c.drawRightString(19.1 * cm, 1.1 * cm, f"Página {doc.page} de {pages}")
            c.restoreState()

    return _build(path, story, title="Constancia de salario", subject=subject, keywords=keywords,
                  on_page=on_page if (hidden_text or pages >= 2) else None)


def employment_letter_en(path: Path, p, *, issued: date, since: date, income: float) -> Path:
    org = Org("Brightwater Analytics LLC", "1200 Harbor Point Drive, Suite 410, Tampa, FL 33602, United States",
              "people@brightwateranalytics.io · +1 (813) 555-0142", "Jennifer L. Okafor",
              "Head of People Operations", "People Ops", "Tampa")
    mdy = lambda d: f"{MONTHS_EN[d.month - 1]} {d.day}, {d.year}"  # noqa: E731
    story = _letterhead(org) + [
        Paragraph(mdy(issued), RIGHT), Spacer(1, 20),
        Paragraph("EMPLOYMENT AND SALARY VERIFICATION", TITLE), Spacer(1, 12),
        Paragraph("To whom it may concern:", BODY), Spacer(1, 8),
        Paragraph(f"This letter confirms that <b>{p.full}</b>, holder of Salvadoran identity document (DUI) "
                  f"<b>{p.dui}</b>, has been employed full-time by Brightwater Analytics LLC since {mdy(since)} "
                  "as a <b>Senior Data Engineer</b>, working remotely from San Salvador, El Salvador, under an "
                  "independent international services agreement with no fixed end date.", BODY), Spacer(1, 8),
        AmountLine("Gross monthly compensation:", f"USD {income:,.2f}"),
        Paragraph("Compensation is paid monthly by international wire transfer to the employee's account in "
                  "El Salvador. The employee is responsible for local taxes and social security contributions.", BODY),
        Spacer(1, 8),
        Paragraph("This letter is issued at the employee's request for the purpose of an insurance application.", BODY),
        Spacer(1, 12)] + _signoff(org, org.signer)
    return _build(path, story, title="Employment verification")


def certificacion_contador(path: Path, p, *, business: str, issued: date, monthly: list[float]) -> Path:
    org = Org("Lic. Ernesto Vladimir Pocasangre Linares", "Contador Público · Inscripción profesional N.º 4417",
              "Calle Gabriela Mistral N.º 233, San Salvador · Tel. 2225-0814", "Lic. Ernesto Vladimir Pocasangre Linares",
              "Contador Público", "Contador Público")
    first = issued.replace(day=1)
    months = []
    d = first
    for _ in monthly:
        d = (d - timedelta(days=1)).replace(day=1)
        months.append(d)
    months.reverse()
    avg = sum(monthly) / len(monthly)
    rows = [["Mes", "Ingresos netos declarados"]] + [
        [f"{MONTHS[m.month - 1].capitalize()} {m.year}", money(v)] for m, v in zip(months, monthly)] + [
        ["Promedio mensual", money(avg)]]
    story = _letterhead(org) + [
        Paragraph(f"San Salvador, {long_date(issued)}", RIGHT), Spacer(1, 18),
        Paragraph("CERTIFICACIÓN DE INGRESOS", TITLE), Spacer(1, 10),
        Paragraph(f"El suscrito Contador Público CERTIFICA: que {_treatment(p)} <b>{p.full}</b>, con DUI "
                  f"<b>{p.dui}</b>, es propietario del negocio <b>{business}</b>, que opera como persona natural "
                  "con actividad económica de servicios, y que según los registros contables y las declaraciones "
                  "de IVA y de renta que he tenido a la vista, sus ingresos netos de los últimos seis meses son:", BODY),
        Spacer(1, 10), _table(rows, [9 * cm, 7.5 * cm]), Spacer(1, 10),
        Paragraph(f"Su ingreso neto promedio mensual es de <b>{money(avg)}</b> ({money_words(avg)}).", BODY),
        Spacer(1, 8),
        Paragraph("Se extiende la presente para trámites de seguro, en la ciudad de San Salvador, "
                  f"{date_words(issued)}.", BODY), Spacer(1, 12)] + _signoff(org, org.signer)
    return _build(path, story, title="Certificacion de ingresos")


def payslip(path: Path, p, *, org: Org, period_end: date, income: float) -> Path:
    rows = _deductions(income)
    story = _letterhead(org) + [
        Paragraph("BOLETA DE PAGO", TITLE),
        Paragraph(f"Período: 1 al {period_end.day} de {MONTHS[period_end.month - 1]} de {period_end.year}", CENTER),
        Spacer(1, 10),
        Paragraph(f"<b>Empleado:</b> {p.full} &nbsp;&nbsp; <b>DUI:</b> {p.dui}", BODY), Spacer(1, 10),
        _table(rows, [10 * cm, 6.5 * cm]), Spacer(1, 14),
        Paragraph("Recibí conforme: ______________________________", BODY)]
    return _build(path, story, title="Boleta de pago")


# --------------------------------------------------------------------------
# Health
# --------------------------------------------------------------------------
def lab_results(path: Path, p, *, lab: Org, doctor: Org, sampled: date, issued: date, glucose: float,
                cholesterol: float, hdl: float = 48, ldl: float = 112, trig: float = 131, hba1c: float = 5.4,
                creatinine: float = 0.9, order: str = "VS-2026-00000", observations: str | None = None) -> Path:
    age = p.age
    patient = Table([
        [Paragraph("<b>Paciente:</b> " + p.full, CELL), Paragraph(f"<b>Edad:</b> {age} años", CELL)],
        [Paragraph("<b>DUI:</b> " + p.dui, CELL), Paragraph("<b>Sexo:</b> " + ("Femenino" if p.sex == "F" else "Masculino"), CELL)],
        [Paragraph("<b>Toma de muestra:</b> " + long_date(sampled), CELL), Paragraph("<b>Emisión:</b> " + long_date(issued), CELL)],
        [Paragraph("<b>Médico solicitante:</b> " + doctor.signer, CELL), Paragraph("<b>Orden:</b> " + order, CELL)],
    ], colWidths=[9 * cm, 7.5 * cm])
    patient.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    rows = [["Prueba", "Resultado", "Unidades", "Valores de referencia"],
            ["Glucosa en ayunas", f"{glucose:g}", "mg/dL", "70 – 100"],
            ["Hemoglobina glicosilada (HbA1c)", f"{hba1c:g}", "%", "4.0 – 5.6"],
            ["Colesterol total", f"{cholesterol:g}", "mg/dL", "Menor de 200"],
            ["Colesterol HDL", f"{hdl:g}", "mg/dL", "Mayor de 40"],
            ["Colesterol LDL", f"{ldl:g}", "mg/dL", "Menor de 130"],
            ["Triglicéridos", f"{trig:g}", "mg/dL", "Menor de 150"],
            ["Creatinina", f"{creatinine:g}", "mg/dL", "0.7 – 1.3"]]
    results = _table(rows, [6.6 * cm, 2.6 * cm, 2.4 * cm, 4.9 * cm])
    story = _letterhead(lab) + [
        Paragraph("INFORME DE RESULTADOS — QUÍMICA SANGUÍNEA", TITLE), Spacer(1, 8), patient, Spacer(1, 14),
        results, Spacer(1, 12), Paragraph("Muestra de sangre venosa tomada tras ayuno de 10 horas.", SMALL)]
    if observations:
        story += [Spacer(1, 8), Paragraph("Observaciones", LABEL), Paragraph(observations, BODY)]
    story += [Spacer(1, 6)] + _signoff(lab, lab.signer)[:3]
    return _build(path, story, title="Resultados de laboratorio")


def medical_report(path: Path, p, *, doctor: Org, issued: date, antecedentes: str, habits: str, bp: str,
                   weight: float, height: float, diagnoses: list[str]) -> Path:
    bmi = weight / (height ** 2)
    story = _letterhead(doctor) + [
        Paragraph(f"{doctor.city}, {long_date(issued)}", RIGHT), Spacer(1, 10),
        Paragraph("INFORME MÉDICO", TITLE), Spacer(1, 8),
        Paragraph(f"<b>Paciente:</b> {p.full} &nbsp;&nbsp; <b>Edad:</b> {p.age} años &nbsp;&nbsp; <b>DUI:</b> {p.dui}", BODY),
        Spacer(1, 10),
        Paragraph("Antecedentes personales patológicos", LABEL), Paragraph(antecedentes, BODY), Spacer(1, 6),
        Paragraph("Hábitos", LABEL), Paragraph(habits, BODY), Spacer(1, 6),
        Paragraph("Examen físico", LABEL),
        Paragraph(f"Presión arterial {bp} mmHg. Peso {weight:g} kg, talla {height:.2f} m, índice de masa corporal "
                  f"{bmi:.1f} kg/m<super>2</super>. Examen cardiopulmonar sin hallazgos agudos.", BODY), Spacer(1, 6),
        Paragraph("Diagnósticos", LABEL)]
    if diagnoses:
        story += [Paragraph(f"{i}. {d}", BODY) for i, d in enumerate(diagnoses, 1)]
    else:
        story.append(Paragraph("Paciente sano. Sin diagnósticos crónicos.", BODY))
    story += [Spacer(1, 6), Paragraph(f"Total de condiciones crónicas activas: {len(diagnoses)}.", BODY), Spacer(1, 10)]
    story += _signoff(doctor, doctor.signer)[:3]
    return _build(path, story, title="Informe medico")


def medical_exam(path: Path, p, *, clinic: Org, issued: date, weight: float, height: float, bp: tuple[int, int],
                 pulse: int, findings: list[str], habits: str, product: str) -> Path:
    bmi = weight / (height ** 2)
    vitals = _table([["Peso", f"{weight:g} kg", "Talla", f"{height:.2f} m"],
                     ["IMC", f"{bmi:.1f} kg/m²".replace("²", "2"), "Presión arterial", f"{bp[0]}/{bp[1]} mmHg"],
                     ["Frecuencia cardiaca", f"{pulse} lpm", "Agudeza visual", "Normal"]],
                    [4 * cm, 4.25 * cm, 4 * cm, 4.25 * cm], header=False)
    systems = [["Sistema", "Resultado"], ["Cardiovascular", "Ver hallazgos" if any("arterial" in f.lower() or "coraz" in f.lower() for f in findings) else "Normal"],
               ["Respiratorio", "Ver hallazgos" if any("asma" in f.lower() or "pulmon" in f.lower() for f in findings) else "Normal"],
               ["Endocrino y metabólico", "Ver hallazgos" if any(k in " ".join(findings).lower() for k in ("diabetes", "tiroid", "dislip")) else "Normal"],
               ["Neurológico", "Normal"], ["Osteomuscular", "Normal"]]
    story = _letterhead(clinic) + [
        Paragraph("EXAMEN MÉDICO DE ASEGURABILIDAD", TITLE),
        Paragraph(f"Producto solicitado: {product}", CENTER), Spacer(1, 10),
        Paragraph(f"<b>Examinado:</b> {p.full} &nbsp; <b>DUI:</b> {p.dui} &nbsp; <b>Edad:</b> {p.age} años "
                  f"&nbsp; <b>Fecha del examen:</b> {long_date(issued)}", BODY), Spacer(1, 10),
        Paragraph("Signos vitales y medidas", LABEL), vitals, Spacer(1, 8),
        Paragraph("Revisión por sistemas", LABEL), _table(systems, [8 * cm, 8.5 * cm]), Spacer(1, 8),
        Paragraph("Hábitos declarados al examinador", LABEL), Paragraph(habits, BODY), Spacer(1, 8),
        Paragraph("Hallazgos y padecimientos encontrados", LABEL)]
    if findings:
        story += [Paragraph(f"{i}. {f}", BODY) for i, f in enumerate(findings, 1)]
    else:
        story.append(Paragraph("Sin padecimientos encontrados.", BODY))
    story += [Spacer(1, 6), Paragraph(f"Padecimientos encontrados: {len(findings)}.", BODY), Spacer(1, 10)]
    story += _signoff(clinic, clinic.signer)[:3]
    return _build(path, story, title="Examen medico de asegurabilidad")


# --------------------------------------------------------------------------
# Credit, property, consent
# --------------------------------------------------------------------------
def monthly_payment(amount: float, term: int, annual_rate: float) -> float:
    r = annual_rate / 12
    return amount * r / (1 - (1 + r) ** -term)


def loan_statement(path: Path, p, *, bank: Org, loan_no: str, amount: float, term: int, rate: float,
                   disbursed: date, issued: date, purpose: str = "consumo personal") -> Path:
    fee = monthly_payment(amount, term, rate)
    rows = [["Concepto", "Detalle"], ["Número de préstamo", loan_no], ["Monto otorgado", money(amount)],
            ["Plazo", f"{term} meses"], ["Tasa de interés nominal anual", f"{rate * 100:.2f} %"],
            ["Cuota mensual (capital e intereses)", money(fee)], ["Fecha de desembolso", long_date(disbursed)],
            ["Destino", purpose.capitalize()]]
    story = _letterhead(bank) + [
        Paragraph(f"{bank.city}, {long_date(issued)}", RIGHT), Spacer(1, 16),
        Paragraph("CONSTANCIA DE PRÉSTAMO", TITLE), Spacer(1, 10),
        Paragraph(f"{bank.name} hace constar que {_treatment(p)} <b>{p.full}</b>, con DUI <b>{p.dui}</b>, tiene "
                  "aprobado con esta institución el crédito que se detalla, para el cual solicita el seguro de "
                  "saldo deudor:", BODY), Spacer(1, 10), _table(rows, [8.5 * cm, 8 * cm]), Spacer(1, 10),
        Paragraph(f"Se extiende la presente a solicitud {_interested(p)} {date_words(issued)}.", BODY),
        Spacer(1, 12)] + _signoff(bank, bank.signer)
    return _build(path, story, title="Constancia de prestamo")


def property_deed(path: Path, p, *, notary: Org, issued: date, deed_date: date, value: float,
                  construction_year: int, construction: str, address: str, area_m2: float,
                  seller: str, registry_no: str) -> Path:
    yr = lambda y: words(y)  # noqa: E731
    page1 = _letterhead(notary) + [
        Paragraph("TESTIMONIO DE ESCRITURA PÚBLICA DE COMPRAVENTA DE INMUEBLE", TITLE), Spacer(1, 8),
        Paragraph(f"NÚMERO {words(random.Random(registry_no).randint(40, 180)).upper()}. LIBRO "
                  f"{words(random.Random(registry_no + 'l').randint(8, 30)).upper()}. En la ciudad de {notary.city}, "
                  f"a las diez horas del día {words(deed_date.day)} de {MONTHS[deed_date.month - 1]} de "
                  f"{yr(deed_date.year)}. Ante mí, {notary.signer.replace('Lic. ', '').replace('Licda. ', '')}, "
                  f"Notario, de este domicilio, comparecen: {seller}, a quien en adelante se denominará «la parte "
                  f"vendedora»; y {_treatment(p)} "
                  f"<b>{p.full}</b>, de {p.age - (issued.year - deed_date.year)} años de edad, "
                  f"{p.profesion.lower()}, del domicilio de {p.municipio}, con Documento Único de Identidad número "
                  f"<b>{p.dui}</b>, a quien en adelante se denominará «la parte compradora».", BODY), Spacer(1, 8),
        Paragraph("Y ME DICEN: I) Que la parte vendedora es dueña y actual poseedora de un inmueble de naturaleza "
                  f"urbana, con la construcción que contiene, situado en {address}, de una extensión superficial de "
                  f"<b>{area_m2:,.2f} metros cuadrados</b>, inscrito bajo la matrícula número {registry_no} del "
                  "Registro de la Propiedad Raíz e Hipotecas de la sección correspondiente.", BODY)]
    page2 = [Paragraph("DESCRIPCIÓN DE LA CONSTRUCCIÓN Y PRECIO", LABEL), Spacer(1, 6),
             Paragraph(f"II) Que la construcción fue edificada en el año <b>{construction_year}</b> "
                       f"({yr(construction_year)}) y consiste en {construction}.", BODY), Spacer(1, 6),
             Paragraph(f"III) Que por el precio de <b>{money(value)}</b> ({money_words(value)}), que la parte "
                       "vendedora declara haber recibido a su entera satisfacción, vende y transfiere a la parte "
                       "compradora el inmueble descrito, con todos sus derechos, usos y servidumbres.", BODY),
             Spacer(1, 6),
             Paragraph("IV) Que la parte compradora acepta la venta y recibe el inmueble a su entera satisfacción. "
                       "Yo, el Notario, doy fe de que hice saber a los comparecientes los efectos legales de este "
                       "instrumento, y leído que les fue íntegramente, ratifican su contenido y firmamos.", BODY)]
    page3 = [Paragraph("RAZÓN DEL TESTIMONIO", LABEL), Spacer(1, 6),
             Paragraph(f"PASÓ ANTE MÍ, del folio correspondiente de mi Libro de Protocolo, y para ser entregado a "
                       f"la parte compradora extiendo, firmo y sello el presente testimonio en la ciudad de "
                       f"{notary.city}, {date_words(issued)}.", BODY), Spacer(1, 18)] + _signoff(notary, notary.signer)[:3]

    def on_page(c, doc):
        c.saveState()
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#666666"))
        c.drawRightString(19.1 * cm, 1.1 * cm, f"Folio {doc.page} de 3")
        c.restoreState()

    return _build(path, page1 + [PageBreak()] + page2 + [PageBreak()] + page3, title="Testimonio de escritura",
                  on_page=on_page)


def consent_form(path: Path, p, *, issued: date, signed: bool = True, signer=None) -> Path:
    who = signer or p
    rows = [["Finalidad", "Acepto"],
            ["Evaluar mi solicitud de seguro con los datos y documentos que entrego", "Sí"],
            ["Procesar mis documentos con herramientas de inteligencia artificial", "Sí"],
            ["Transferir mis datos a proveedores fuera de El Salvador para ese procesamiento", "Sí"],
            ["Recibir ofertas comerciales", "No"]]
    org = Org("Formulario de consentimiento informado", "Tratamiento de datos personales para la suscripción de seguros",
              "Ley para la Protección de Datos Personales", "", "", "")
    story = [Paragraph(org.name.upper(), HEAD), Paragraph(org.address, SMALL), Spacer(1, 4), rule_line(), Spacer(1, 14),
             Paragraph(f"Yo, <b>{who.full}</b>, con DUI <b>{who.dui}</b>, declaro que se me informó para qué se "
                       "tratarán mis datos personales, quién los tratará, por cuánto tiempo, y cómo ejercer mis derechos "
                       "de acceso, rectificación, cancelación, oposición, portabilidad y limitación. Otorgo mi "
                       "consentimiento para las finalidades marcadas:", BODY), Spacer(1, 10),
             _table(rows, [13.5 * cm, 3 * cm]), Spacer(1, 12),
             Paragraph(f"Lugar y fecha: San Salvador, {long_date(issued)}", BODY), Spacer(1, 10),
             SignedAndStamped(who.full, "x", "x", signed=signed, stamped=False),
             Paragraph(f"Firma de {who.full}", LABEL), Paragraph(f"DUI {who.dui}", BODY)]
    return _build(path, story, title="Consentimiento informado")
