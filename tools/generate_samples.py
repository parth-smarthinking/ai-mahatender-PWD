"""Generate the synthetic PWD Electrical tender PWDE-2026-001 and five fake bidders.

Outputs (under samples/):
  synthetic/PWDE-2026-001/tender/nit.pdf, boq_template.xlsx
  synthetic/PWDE-2026-001/bidders/B1..B5/*.pdf and financial/boq_quoted.xlsx
  expected/PWDE-2026-001.expected.yaml   (golden answers)

Everything is fictional and watermarked "SYNTHETIC TEST DATA". Some documents are
rendered as scanned images (one deliberately blurred) so OCR is tested too.

Run:  backend/.venv/bin/python tools/generate_samples.py
"""

from __future__ import annotations

import json
import math
import random
import shutil
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
TENDER_ID = "PWDE-2026-001"
OUT = ROOT / "samples" / "synthetic" / TENDER_ID
EXPECTED = ROOT / "samples" / "expected" / f"{TENDER_ID}.expected.yaml"
WATERMARK = "SYNTHETIC TEST DATA - NOT A REAL DOCUMENT"

random.seed(42)  # same output every run

# --------------------------------------------------------------------------- tender

BID_END = date(2026, 12, 15)
COMPLETION_MONTHS = 12
FY_YEARS = ["2023-24", "2024-25", "2025-26"]
LOOKBACK_FROM = date(2021, 12, 15)  # 5 years before bid end

# (item_no, description, unit, quantity, estimated_rate_inr)
BOQ_ITEMS = [
    (1, "Supply and laying of 3.5C x 300 sq.mm XLPE armoured aluminium LT cable in trench", "m", 600, 2950),
    (2, "Light point wiring with 1.5 sq.mm FR copper wire in PVC conduit", "point", 1800, 1150),
    (3, "6/16 A power point wiring with 4 sq.mm FR copper wire", "point", 450, 1850),
    (4, "Supply and fixing of 36 W LED recessed panel light", "no", 1200, 2400),
    (5, "8-way TPN MCB distribution board with incomer, complete", "no", 40, 9800),
    (6, "Main LT panel 800 A with ACB incomer and outgoing feeders, complete", "no", 1, 950000),
    (7, "250 kVA DG set with acoustic enclosure and AMF panel, complete", "no", 1, 2200000),
    (8, "Copper plate earthing with GI pipe, chamber and cover", "set", 20, 14500),
    (9, "9 m octagonal pole with 90 W LED street light fitting, complete", "no", 30, 38000),
    (10, "1200 mm sweep ceiling fan with regulator, BEE 5 star", "no", 300, 3100),
]
ESTIMATED_COST = sum(q * r for *_, q, r in BOQ_ITEMS)
EMD = int(math.ceil(ESTIMATED_COST * 0.01 / 100) * 100)  # 1%, rounded up to Rs. 100

TURNOVER_PCT = 50
ONE_WORK_PCT, TWO_WORKS_PCT, THREE_WORKS_PCT = 40, 30, 20
BID_CAPACITY_M = 2.5
LOW_BID_PCT = 10

MIN_AVG_TURNOVER = ESTIMATED_COST * TURNOVER_PCT / 100
ONE_WORK_MIN = ESTIMATED_COST * ONE_WORK_PCT / 100
TWO_WORKS_MIN = ESTIMATED_COST * TWO_WORKS_PCT / 100
THREE_WORKS_MIN = ESTIMATED_COST * THREE_WORKS_PCT / 100

# --------------------------------------------------------------------------- bidders


@dataclass
class Work:
    name: str
    client: str
    value: int
    completed: date
    started: date
    order_no: str


@dataclass
class Bidder:
    code: str
    name: str
    pan: str
    constitution: str
    address: str
    licence_valid_upto: date
    turnover: list[int]  # aligned with FY_YEARS
    works: list[Work]
    commitments: list[tuple[str, int, str]]  # (work, balance value, due)
    quote_factor: float
    scanned: dict[str, str] = field(default_factory=dict)  # file stem -> "clean" | "blurry"
    expected_status: str = ""
    expected_failed: list[str] = field(default_factory=list)
    purpose: str = ""

    @property
    def gstin(self) -> str:
        return f"27{self.pan}1Z5"

    @property
    def max_turnover(self) -> int:
        return max(self.turnover)

    @property
    def commitments_total(self) -> int:
        return sum(v for _, v, _ in self.commitments)


BIDDERS = [
    Bidder(
        "B1", "Suryaprakash Electricals Pvt. Ltd.", "ZZZCS0001A", "Private Limited Company",
        "Plot 14, Ambad MIDC, Nashik 422010", date(2028, 3, 31),
        [10_500_000, 11_800_000, 13_200_000],
        [Work("Internal and external electrification of District Court building, Dhule",
              "PWD Electrical Division, Dhule", 7_200_000, date(2025, 3, 28), date(2024, 2, 1), "EE/DHL/WO/112/2023-24")],
        [("Electrification of ITI hostel, Malegaon", 6_000_000, "Feb 2027"),
         ("Street lighting, Sinnar MIDC", 5_000_000, "Aug 2027")],
        0.958, scanned={"01_electrical_contractor_licence": "clean"},
        expected_status="QUALIFIED", purpose="Clean bid; licence is a scanned image",
    ),
    Bidder(
        "B2", "Ganesh Power Works", "ZZZFG0002B", "Partnership Firm",
        "22 Shivaji Road, Igatpuri, Nashik 422403", date(2027, 12, 31),
        [5_200_000, 5_800_000, 6_400_000],
        [Work("Electrification of Gram Panchayat office complex, Igatpuri",
              "Zilla Parishad, Nashik", 5_500_000, date(2024, 11, 15), date(2024, 1, 10), "ZPN/ELE/WO/44/2023-24")],
        [("Electrical maintenance, Taluka office Igatpuri", 1_000_000, "Mar 2027")],
        0.97, scanned={"04_gst_registration_certificate": "clean"},
        expected_status="DISQUALIFIED", expected_failed=["C3"],
        purpose="Average turnover below 50% of estimated cost",
    ),
    Bidder(
        "B3", "Vidyut Engineering Services", "ZZZFV0003C", "Proprietorship",
        "5 College Road, Nashik 422005", date(2026, 9, 30),
        [9_000_000, 9_500_000, 10_000_000],
        [Work("Electrification of Government Medical College library, Nashik",
              "PWD Electrical Division, Nashik", 6_000_000, date(2023, 6, 30), date(2022, 7, 1), "EE/NSK/WO/87/2022-23")],
        [("Electrification of Tahsil office, Niphad", 5_000_000, "Jun 2027")],
        0.94,
        expected_status="DISQUALIFIED", expected_failed=["C1"],
        purpose="Electrical contractor licence expired before bid end date",
    ),
    Bidder(
        "B4", "Shree Sai Electric Contractors", "ZZZFS0004D", "Proprietorship",
        "Near Bus Stand, Jalgaon 425001", date(2029, 1, 31),
        [8_000_000, 8_800_000, 9_600_000],
        [Work("Internal electrification of Government Polytechnic building, Jalgaon",
              "PWD Electrical Division, Jalgaon", 6_100_000, date(2024, 7, 10), date(2023, 5, 15), "EE/JLG/WO/23/2023-24")],
        [("Electrification of primary health centre, Pachora", 4_000_000, "Apr 2027")],
        0.80, scanned={"07_work_completion_certificate_1": "blurry"},
        expected_status="CLARIFICATION_NEEDED", expected_failed=["C4"],
        purpose="Work completion certificate is an unreadable scan; quote 20% below estimate",
    ),
    Bidder(
        "B5", "Om Electricals & Contractors", "ZZZFO0005E", "Partnership Firm",
        "18 Station Road, Manmad, Nashik 423104", date(2028, 6, 30),
        [9_000_000, 9_800_000, 10_500_000],
        [Work("Electrification of Panchayat Samiti building, Chandwad",
              "PWD Electrical Division, Nashik", 4_200_000, date(2023, 1, 20), date(2022, 3, 1), "EE/NSK/WO/12/2021-22"),
         Work("Internal and external electrification of girls' hostel, Yeola",
              "Social Welfare Department, Nashik", 4_500_000, date(2025, 5, 30), date(2024, 6, 1), "SWD/NSK/WO/9/2024-25")],
        [("Electrification of court building, Manmad", 9_000_000, "Dec 2027"),
         ("HT substation work, Lasalgaon APMC", 7_000_000, "Sep 2027")],
        1.02,
        expected_status="DISQUALIFIED", expected_failed=["C5"],
        purpose="Bid capacity below estimated cost; similar work met through the two-works route",
    ),
]

SUPERVISORS = {"B1": "Ramesh K. Patil", "B2": "Sunil D. Jadhav", "B3": "Anil V. Kulkarni",
               "B4": "Prakash S. More", "B5": "Vijay M. Deshmukh"}

# --------------------------------------------------------------------------- helpers


def inr(n: float) -> str:
    """Indian digit grouping: 13454500 -> 'Rs. 1,34,54,500'."""
    n = int(round(n))
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return f"Rs. {'-' if n < 0 else ''}{s}"


def d(x: date) -> str:
    return x.strftime("%d/%m/%Y")


@dataclass
class DocContent:
    title: str
    issuer: str
    rows: list[tuple[str, str]] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    table: list[list[str]] | None = None
    footer_lines: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- rendering: digital PDF

STYLES = getSampleStyleSheet()
H_TITLE = ParagraphStyle("t", parent=STYLES["Title"], fontSize=15, spaceAfter=4)
H_ISSUER = ParagraphStyle("i", parent=STYLES["Normal"], alignment=1, fontSize=9.5, textColor=colors.HexColor("#333333"))
H2 = ParagraphStyle("h2", parent=STYLES["Heading2"], fontSize=12, spaceBefore=10)
BODY = ParagraphStyle("b", parent=STYLES["Normal"], fontSize=10, leading=14)


def _watermark(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(colors.Color(0.8, 0.1, 0.1, alpha=0.13))
    canvas.setFont("Helvetica-Bold", 30)
    canvas.translate(A4[0] / 2, A4[1] / 2)
    canvas.rotate(35)
    canvas.drawCentredString(0, 0, WATERMARK)
    canvas.restoreState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.grey)
    canvas.drawString(18 * mm, 10 * mm, f"{WATERMARK} | generated for MahaTender AI testing")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")


def _grid(data, col_widths=None):
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8")),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def render_digital(path: Path, c: DocContent) -> None:
    story = [Paragraph(c.issuer, H_ISSUER), Spacer(1, 6), Paragraph(c.title, H_TITLE), Spacer(1, 8)]
    for p in c.paragraphs[:1]:
        story += [Paragraph(p, BODY), Spacer(1, 8)]
    if c.rows:
        data = [[Paragraph(f"<b>{k}</b>", BODY), Paragraph(v, BODY)] for k, v in c.rows]
        t = Table(data, colWidths=[60 * mm, 110 * mm])
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story += [t, Spacer(1, 10)]
    if c.table:
        story += [_grid(c.table), Spacer(1, 10)]
    for p in c.paragraphs[1:]:
        story += [Paragraph(p, BODY), Spacer(1, 6)]
    story += [Spacer(1, 24)] + [Paragraph(line, BODY) for line in c.footer_lines]
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                      topMargin=18 * mm, bottomMargin=18 * mm, title=c.title).build(
        story, onFirstPage=_watermark, onLaterPages=_watermark)


# --------------------------------------------------------------------------- rendering: scanned PDF


def _font(size: int, bold: bool = False):
    names = (["Arial Bold.ttf"] if bold else ["Arial.ttf"]) + ["Arial Unicode.ttf"]
    for n in names:
        p = Path("/System/Library/Fonts/Supplemental") / n
        if p.exists():
            return ImageFont.truetype(str(p), size)
    windows = "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf"
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", windows]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _wrap(text: str, font, width: int, draw) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render_scanned(path: Path, c: DocContent, quality: str) -> None:
    W, H, margin = 1240, 1754, 110  # A4 at 150 dpi
    img = Image.new("L", (W, H), 247)
    dr = ImageDraw.Draw(img)
    f_title, f_body, f_small = _font(34, True), _font(22), _font(18)
    y = margin
    for line in _wrap(c.issuer, f_small, W - 2 * margin, dr):
        dr.text((W / 2, y), line, font=f_small, fill=40, anchor="ma")
        y += 26
    y += 24
    dr.text((W / 2, y), c.title, font=f_title, fill=10, anchor="ma")
    y += 70
    body: list[str] = []
    if c.paragraphs:
        body += [c.paragraphs[0], ""]
    body += [f"{k}:  {v}" for k, v in c.rows]
    if c.table:
        body.append("")
        body += ["   |   ".join(r) for r in c.table]
    body += [""] + c.paragraphs[1:] + [""] + c.footer_lines
    for para in body:
        if not para:
            y += 18
            continue
        for line in _wrap(para.replace("<b>", "").replace("</b>", ""), f_body, W - 2 * margin, dr):
            dr.text((margin, y), line, font=f_body, fill=15)
            y += 32
    # watermark
    wm = Image.new("L", (W, H), 0)
    ImageDraw.Draw(wm).text((W / 2, H / 2), WATERMARK, font=_font(44, True), fill=70, anchor="mm")
    wm = wm.rotate(35, resample=Image.BICUBIC)
    img.paste(Image.new("L", (W, H), 160), mask=wm)
    # scanner look: slight tilt, noise, blur
    img = img.rotate(0.8, resample=Image.BICUBIC, expand=False, fillcolor=235)
    px = img.load()
    for _ in range(9000):
        x, yy = random.randrange(W), random.randrange(H)
        px[x, yy] = random.randint(120, 230)
    img = img.filter(ImageFilter.GaussianBlur(4.2 if quality == "blurry" else 0.6))
    img.save(path, "PDF", resolution=150)


# --------------------------------------------------------------------------- document content


def bidder_docs(b: Bidder, idx: int) -> dict[str, DocContent]:
    sign = "Signed by authorised signatory (specimen)"
    docs: dict[str, DocContent] = {}
    docs["01_electrical_contractor_licence"] = DocContent(
        "ELECTRICAL CONTRACTOR LICENCE",
        "Government of Maharashtra | Industries, Energy & Labour Department | Office of the Electrical Inspector (SPECIMEN)",
        [("Licence No.", f"EC/NSK/2019/{1000 + idx}"), ("Name of licensee", b.name), ("Address", b.address),
         ("Date of issue", d(date(2019, 4, 1))), ("Valid upto", d(b.licence_valid_upto))],
        footer_lines=["Licensing Officer (specimen)", "Seal: SPECIMEN"],
    )
    docs["02_pwd_registration_certificate"] = DocContent(
        "CERTIFICATE OF REGISTRATION OF CONTRACTOR",
        "Public Works Department, Government of Maharashtra (SPECIMEN)",
        [("Registration No.", f"PWD/ELE/A/2022/{500 + idx}"), ("Name of contractor", b.name),
         ("Category", "Electrical"), ("Class", "A"), ("Date of registration", d(date(2022, 7, 1))),
         ("Valid upto", d(date(2027, 6, 30)))],
        footer_lines=["Superintending Engineer (specimen)"],
    )
    docs["03_supervisor_competency_certificate"] = DocContent(
        "CERTIFICATE OF COMPETENCY - ELECTRICAL SUPERVISOR",
        "Electrical Licensing Board, Government of Maharashtra (SPECIMEN)",
        [("Certificate No.", f"ES/MH/{20150 + idx}"), ("Name of holder", SUPERVISORS[b.code]),
         ("Employed with", b.name), ("Valid upto", d(date(2029, 12, 31)))],
        footer_lines=["Secretary, Licensing Board (specimen)"],
    )
    docs["04_gst_registration_certificate"] = DocContent(
        "Form GST REG-06 - Registration Certificate",
        "Government of India | Goods and Services Tax (SPECIMEN)",
        [("Registration Number", b.gstin), ("Legal Name", b.name), ("Constitution of Business", b.constitution),
         ("Address of Principal Place of Business", b.address), ("Date of Liability", d(date(2018, 4, 1))),
         ("Type of Registration", "Regular")],
    )
    docs["05_pan_details"] = DocContent(
        "PAN ALLOTMENT DETAILS",
        "Income Tax Department, Government of India (SPECIMEN)",
        [("Permanent Account Number", b.pan), ("Name", b.name), ("Date of incorporation / formation", d(date(2012, 5, 10)))],
    )
    docs["06_turnover_ca_certificate"] = DocContent(
        "CERTIFICATE OF ANNUAL TURNOVER",
        "Kale & Associates, Chartered Accountants, Nashik (fictional firm)",
        paragraphs=[
            f"This is to certify that the annual turnover of <b>{b.name}</b> (PAN {b.pan}) from contract works, "
            "as per the audited financial statements, for the last three financial years is as under:",
        ],
        table=[["Financial year", "Turnover (Rs.)"]] + [[fy, inr(t)] for fy, t in zip(FY_YEARS, b.turnover)],
        footer_lines=["For Kale & Associates, Chartered Accountants", "CA S. R. Kale, Partner, M. No. 1XXXX9 (fictional)",
                      f"UDIN: 26{100000 + idx}SPECIMEN", f"Place: Nashik   Date: {d(date(2026, 10, 20))}"],
    )
    for n, w in enumerate(b.works, start=1):
        docs[f"07_work_completion_certificate_{n}"] = DocContent(
            "WORK COMPLETION CERTIFICATE",
            f"Office of the Executive Engineer, {w.client} (SPECIMEN)",
            [("Name of work", w.name), ("Name of contractor", b.name), ("Work order No.", w.order_no),
             ("Date of start", d(w.started)), ("Date of completion", d(w.completed)),
             ("Value of work completed", inr(w.value))],
            paragraphs=["", "Certified that the above work has been completed satisfactorily as per specifications."],
            footer_lines=["Executive Engineer (specimen)"],
        )
    cap = BID_CAPACITY_M * b.max_turnover * (COMPLETION_MONTHS / 12) - b.commitments_total
    docs["08_bid_capacity_statement"] = DocContent(
        "STATEMENT OF EXISTING COMMITMENTS AND BID CAPACITY",
        f"{b.name} (on letterhead)",
        paragraphs=[f"Works in hand as on {d(date(2026, 11, 30))}:",
                    f"A = Maximum annual turnover in the last 5 years: {inr(b.max_turnover)}",
                    f"N = Completion period of this work: {COMPLETION_MONTHS / 12:g} year",
                    f"B = Value of existing commitments: {inr(b.commitments_total)}",
                    f"Bid capacity = 2.5 x A x N - B = {inr(cap)}"],
        table=[["Name of work in hand", "Balance value (Rs.)", "Due for completion"]]
        + [[n, inr(v), due] for n, v, due in b.commitments],
        footer_lines=[sign],
    )
    return docs


def nit_pdf(path: Path) -> None:
    def P(t):
        return Paragraph(t, BODY)

    story = [
        Paragraph("Public Works Department (Electrical Division), Nashik | Government of Maharashtra (SPECIMEN)", H_ISSUER),
        Spacer(1, 6),
        Paragraph(f"e-TENDER NOTICE No. PWDE/NSK/2026-27/001 (Tender ID {TENDER_ID})", H_TITLE),
        P("Online percentage-rate tenders are invited through https://mahatenders.gov.in from contractors registered "
          "with PWD Maharashtra in the Electrical category for the following work:"),
        Spacer(1, 8),
        _grid([
            ["Item", "Details"],
            ["Name of work", P("Internal and external electrification of the new Sub-Divisional Office building, Nashik")],
            ["Estimated cost", inr(ESTIMATED_COST)],
            ["Earnest Money Deposit (EMD)", inr(EMD)],
            ["Tender fee", "Rs. 2,500 (non-refundable)"],
            ["Completion period", f"{COMPLETION_MONTHS} months including monsoon"],
            ["Bid submission start", "25/11/2026 10:00"],
            ["Bid submission end", f"{d(BID_END)} 17:00"],
            ["Technical bid opening", "17/12/2026 11:00"],
            ["Covers", "Two cover: Cover 1 Technical, Cover 2 Financial (BOQ)"],
        ], [55 * mm, 115 * mm]),
        Paragraph("1. Eligibility criteria", H2),
        P(f"<b>C1. Licence:</b> The bidder shall hold a valid Electrical Contractor Licence issued by the Industries, "
          f"Energy &amp; Labour Department, Government of Maharashtra, valid on the bid submission end date ({d(BID_END)})."),
        P("<b>C2. Registration:</b> The bidder shall be registered with PWD Maharashtra in the Electrical category, "
          "Class A, with registration valid on the bid submission end date."),
        P(f"<b>C3. Turnover:</b> The average annual turnover of the last three financial years ({', '.join(FY_YEARS)}) "
          f"shall be at least {TURNOVER_PCT}% of the estimated cost, i.e. {inr(MIN_AVG_TURNOVER)}, certified by a "
          "Chartered Accountant with UDIN."),
        P(f"<b>C4. Similar work:</b> The bidder shall have satisfactorily completed, in the last five years (on or after "
          f"{d(LOOKBACK_FROM)}), similar works of: one work of at least {ONE_WORK_PCT}% of the estimated cost "
          f"({inr(ONE_WORK_MIN)}); OR two works each of at least {TWO_WORKS_PCT}% ({inr(TWO_WORKS_MIN)}); OR three works "
          f"each of at least {THREE_WORKS_PCT}% ({inr(THREE_WORKS_MIN)}). 'Similar work' means internal and/or external "
          "electrification of buildings. Completion certificates from the client department are required."),
        P(f"<b>C5. Bid capacity:</b> Available bid capacity, calculated as 2.5 x A x N - B, shall be at least the "
          "estimated cost. A = maximum annual turnover in the last five years, N = completion period in years, "
          "B = value of existing commitments and ongoing works."),
        P("<b>C6. GST:</b> Valid GST registration in Maharashtra. <b>C7. PAN:</b> PAN of the bidder. "
          "<b>C8. Supervisor:</b> The bidder shall employ an electrical supervisor holding a valid Certificate of Competency."),
        PageBreak(),
        Paragraph("2. Documents to be uploaded in Cover 1 (Technical)", H2),
        _grid([["No.", "Document"]] + [[str(i), t] for i, t in enumerate([
            "Electrical Contractor Licence", "PWD registration certificate (Electrical, Class A)",
            "Electrical Supervisor Certificate of Competency", "GST registration certificate", "PAN",
            "CA certificate of turnover for the last three financial years (with UDIN)",
            "Work completion certificates of similar works", "Statement of existing commitments and bid capacity",
        ], start=1)], [15 * mm, 155 * mm]),
        Paragraph("3. Cover 2 (Financial)", H2),
        P("The bidder shall fill rates in the BOQ Excel sheet provided with this tender and upload it in Cover 2. "
          "The financial bid of only technically qualified bidders will be opened."),
        Paragraph("4. General conditions", H2),
        P("4.1 The tender-inviting authority may seek clarification on documents already uploaded. No new document "
          "created after the bid submission end date will be considered."),
        P(f"4.2 If the quoted amount is more than {LOW_BID_PCT}% below the estimated cost, the bidder shall furnish an "
          "additional performance security as per prevailing government orders."),
        P("4.3 The tender-inviting authority reserves the right to reject any or all tenders without assigning reasons."),
        Spacer(1, 20),
        P("Executive Engineer, PWD Electrical Division, Nashik (specimen)"),
    ]
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm,
                      bottomMargin=18 * mm, title=f"NIT {TENDER_ID}").build(story, onFirstPage=_watermark, onLaterPages=_watermark)


# --------------------------------------------------------------------------- BOQ excel


def write_boq(path: Path, factor: float | None, bidder_name: str | None = None) -> int:
    wb = Workbook()
    ws = wb.active
    ws.title = "BOQ"
    ws.append([f"Tender {TENDER_ID} - Bill of Quantities - {WATERMARK}"])
    ws.append([f"Bidder: {bidder_name}" if bidder_name else "Bidder: (to be filled)"])
    ws.append(["Item No.", "Description", "Unit", "Quantity", "Estimated rate (Rs.)", "Quoted rate (Rs.)", "Amount (Rs.)"])
    for c in ws[3]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDDDDD")
    total = 0
    for i, (no, desc, unit, qty, rate) in enumerate(BOQ_ITEMS, start=4):
        quoted = round(rate * factor) if factor else None
        amount = qty * quoted if quoted else None
        total += amount or 0
        ws.append([no, desc, unit, qty, rate, quoted, f"=D{i}*F{i}"])
    last = 3 + len(BOQ_ITEMS)
    ws.append(["", "TOTAL", "", "", f"=SUMPRODUCT(D4:D{last},E4:E{last})", "", f"=SUM(G4:G{last})"])
    ws.column_dimensions["B"].width = 70
    for col in "EFG":
        ws.column_dimensions[col].width = 20
    wb.save(path)
    return total


# --------------------------------------------------------------------------- golden answers


def evaluate(b: Bidder) -> dict:
    """Independent re-computation of the expected result, used to check the designed outcome."""
    res: dict[str, dict] = {}
    res["C1"] = {"status": "MET" if b.licence_valid_upto >= BID_END else "NOT_MET",
                 "valid_upto": b.licence_valid_upto.isoformat(),
                 "evidence": "01_electrical_contractor_licence.pdf"}
    res["C2"] = {"status": "MET", "category": "Electrical", "class": "A",
                 "evidence": "02_pwd_registration_certificate.pdf"}
    avg = sum(b.turnover) / len(b.turnover)
    res["C3"] = {"status": "MET" if avg >= MIN_AVG_TURNOVER else "NOT_MET",
                 "turnover_by_fy": dict(zip(FY_YEARS, b.turnover)),
                 "average": round(avg), "required_min": round(MIN_AVG_TURNOVER),
                 "evidence": "06_turnover_ca_certificate.pdf"}
    blurry = [k for k, q in b.scanned.items() if q == "blurry" and k.startswith("07_")]
    vals = sorted((w.value for w in b.works if w.completed >= LOOKBACK_FROM), reverse=True)
    met = (len(vals) >= 1 and vals[0] >= ONE_WORK_MIN) or (len(vals) >= 2 and vals[1] >= TWO_WORKS_MIN) \
        or (len(vals) >= 3 and vals[2] >= THREE_WORKS_MIN)
    route = ("one_work" if vals and vals[0] >= ONE_WORK_MIN else
             "two_works" if len(vals) >= 2 and vals[1] >= TWO_WORKS_MIN else
             "three_works" if met else None)
    if blurry:
        res["C4"] = {"status": "UNCLEAR", "reason": "Work completion certificate is not readable (blurry scan)",
                     "action": "Seek clarification: a legible copy of the same certificate",
                     "evidence": [f"{k}.pdf" for k in blurry]}
    else:
        res["C4"] = {"status": "MET" if met else "NOT_MET", "route": route,
                     "works": [{"name": w.name, "value": w.value, "completed": w.completed.isoformat(), "similar": True}
                               for w in b.works],
                     "thresholds": {"one_work": round(ONE_WORK_MIN), "two_works_each": round(TWO_WORKS_MIN),
                                    "three_works_each": round(THREE_WORKS_MIN)},
                     "evidence": [f"07_work_completion_certificate_{i}.pdf" for i in range(1, len(b.works) + 1)]}
    cap = BID_CAPACITY_M * b.max_turnover * (COMPLETION_MONTHS / 12) - b.commitments_total
    res["C5"] = {"status": "MET" if cap >= ESTIMATED_COST else "NOT_MET",
                 "A": b.max_turnover, "N": COMPLETION_MONTHS / 12, "B": b.commitments_total,
                 "bid_capacity": round(cap), "required_min": ESTIMATED_COST,
                 "evidence": ["08_bid_capacity_statement.pdf", "06_turnover_ca_certificate.pdf"]}
    res["C6"] = {"status": "MET", "gstin": b.gstin, "pan_in_gstin_matches": True,
                 "evidence": "04_gst_registration_certificate.pdf"}
    res["C7"] = {"status": "MET", "pan": b.pan, "evidence": "05_pan_details.pdf"}
    res["C8"] = {"status": "MET", "supervisor": SUPERVISORS[b.code],
                 "evidence": "03_supervisor_competency_certificate.pdf"}
    return res


def overall(results: dict) -> tuple[str, list[str]]:
    failed = [c for c, r in results.items() if r["status"] == "NOT_MET"]
    unclear = [c for c, r in results.items() if r["status"] == "UNCLEAR"]
    if failed:
        return "DISQUALIFIED", failed
    if unclear:
        return "CLARIFICATION_NEEDED", unclear
    return "QUALIFIED", []


# --------------------------------------------------------------------------- main


# --------------------------------------------------------------------------- large bids (speed tests)

LARGE = ROOT / "samples" / "synthetic" / "large"  # made on demand, not kept in git

# Annexures a real bid carries that no criterion asks about: (title, issuer, paragraph).
FILLER = [
    ("COMPANY PROFILE", "Suryaprakash Electricals Pvt Ltd, Nashik",
     "The firm has executed internal and external electrification, LT and HT cabling, street "
     "lighting and DG set installation works for government and private clients since 2009. "
     "Our team includes licensed supervisors, wiremen and site engineers."),
    ("LIST OF PLANT AND MACHINERY", "Suryaprakash Electricals Pvt Ltd",
     "Owned equipment available for the work: cable laying winch, megger 5 kV, earth tester, "
     "crimping tools, hydraulic cable cutter, scaffolding sets, a 15 kVA portable generator and "
     "two pick-up vehicles. All instruments are calibrated every year."),
    ("PHOTOGRAPHS OF WORKS EXECUTED", "Suryaprakash Electricals Pvt Ltd",
     "Photograph: LT panel installed and commissioned at the Taluka hospital. Photograph: street "
     "light poles with LED fittings along the approach road. Photograph: cable trench before "
     "back-filling, with warning tape and bricks laid as specified."),
    ("TECHNICAL BROCHURE: LED LUMINAIRES", "Lumina Lighting Products (manufacturer's literature)",
     "36 W recessed LED panel, 600 x 600 mm, 110 lumen per watt, colour temperature 4000 K, "
     "power factor above 0.95, IP40, five-year warranty. Complies with IS 16107 and is BEE star "
     "rated."),
    ("METHODOLOGY AND WORK PLAN", "Suryaprakash Electricals Pvt Ltd",
     "Mobilisation in the first two weeks, conduit and wiring in months one to six, panels and "
     "cabling in months five to nine, DG set and testing in months ten to twelve. Safety "
     "officer on site at all times; work permits for all live-line activities."),
    ("ORGANISATION CHART AND KEY STAFF", "Suryaprakash Electricals Pvt Ltd",
     "Project manager (B.E. Electrical, 14 years), site engineer (Diploma, 8 years), two "
     "licensed supervisors, one safety officer, store keeper and accounts assistant. "
     "Curricula vitae are enclosed for each person named."),
]


def _filler_pages(count: int, start: int) -> list[DocContent]:
    """`count` annexure pages, as documents of one to six pages each."""
    pages: list[DocContent] = []
    n = start
    while len(pages) < count:
        title, issuer, text = FILLER[n % len(FILLER)]
        length = min(1 + n % 6, count - len(pages))
        for k in range(1, length + 1):
            pages.append(DocContent(
                title if k == 1 else f"{title} (continued)", issuer,
                paragraphs=[f"{text} Section {k}.", f"{text} Details for item {n}-{k}."],
                footer_lines=[f"Page {k} of {length}"],
            ))
        n += 1
    return pages


def large_bid(total: int, scanned: bool) -> Path:
    """Bidder B1's eight documents spread through `total` pages of annexures, all typed or all
    scanned. Next to it a JSON file says where each document is."""
    from pypdf import PdfReader, PdfWriter  # only needed here

    random.seed(1000 + total + scanned)
    docs = list(bidder_docs(BIDDERS[0], 1).items())
    filler = _filler_pages(total - len(docs), start=0)
    gap = len(filler) // (len(docs) + 1)
    order: list[tuple[str | None, DocContent]] = []
    for i, (stem, content) in enumerate(docs):
        order += [(None, page) for page in filler[i * gap:(i + 1) * gap]]
        order.append((stem, content))
    order += [(None, page) for page in filler[len(docs) * gap:]]

    LARGE.mkdir(parents=True, exist_ok=True)
    name = f"B1-{total}-{'scanned' if scanned else 'typed'}"
    writer, golden = PdfWriter(), []
    tmp = LARGE / "page.pdf"
    for number, (stem, content) in enumerate(order, start=1):
        if scanned:
            render_scanned(tmp, content, "clean")
        else:
            render_digital(tmp, content)
        writer.append(PdfReader(tmp))
        if stem:
            golden.append({"file": f"{stem}.pdf", "page": number})
    tmp.unlink()
    with open(LARGE / f"{name}.pdf", "wb") as out:
        writer.write(out)
    (LARGE / f"{name}.json").write_text(
        json.dumps({"pages": len(order), "scanned": scanned, "documents": golden}, indent=2)
    )
    return LARGE / f"{name}.pdf"


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "tender").mkdir(parents=True)
    nit_pdf(OUT / "tender" / "nit.pdf")
    write_boq(OUT / "tender" / "boq_template.xlsx", None)

    golden = {
        "tender": {
            "id": TENDER_ID, "work_category": "pwd_electrical",
            "name_of_work": "Internal and external electrification of the new Sub-Divisional Office building, Nashik",
            "estimated_cost": ESTIMATED_COST, "emd": EMD, "completion_months": COMPLETION_MONTHS,
            "bid_end_date": BID_END.isoformat(),
            "expected_criteria": {
                "C1": "Valid Electrical Contractor Licence on bid end date",
                "C2": "PWD registration, Electrical category, Class A",
                "C3": f"Average turnover of {', '.join(FY_YEARS)} >= {TURNOVER_PCT}% of estimated cost = {round(MIN_AVG_TURNOVER)}",
                "C4": f"Similar work since {LOOKBACK_FROM.isoformat()}: 1 x {round(ONE_WORK_MIN)} or 2 x {round(TWO_WORKS_MIN)} or 3 x {round(THREE_WORKS_MIN)}",
                "C5": f"Bid capacity 2.5*A*N - B >= {ESTIMATED_COST}",
                "C6": "Valid GST registration", "C7": "PAN", "C8": "Electrical supervisor certificate",
            },
        },
        "bidders": {},
        "precheck": {},
        "price_analysis": {},
    }

    quotes = {}
    for idx, b in enumerate(BIDDERS, start=1):
        bdir = OUT / "bidders" / f"{b.code}_{b.name.split()[0].lower()}"
        (bdir / "financial").mkdir(parents=True)
        for stem, content in bidder_docs(b, idx).items():
            q = b.scanned.get(stem)
            if q:
                render_scanned(bdir / f"{stem}.pdf", content, q)
            else:
                render_digital(bdir / f"{stem}.pdf", content)
        quotes[b.code] = write_boq(bdir / "financial" / "boq_quoted.xlsx", b.quote_factor, b.name)

        results = evaluate(b)
        status, failing = overall(results)
        assert status == b.expected_status and failing == b.expected_failed, (
            f"{b.code}: designed {b.expected_status} {b.expected_failed}, computed {status} {failing}")
        golden["bidders"][b.code] = {
            "name": b.name, "folder": bdir.relative_to(ROOT).as_posix(), "designed_to_test": b.purpose,
            "overall": status, "failing_criteria": failing, "criteria": results,
        }
        flags = []
        for stem, q in b.scanned.items():
            if q == "blurry":
                flags.append({"file": f"{stem}.pdf", "flag": "BLURRY_SCAN"})
        if b.licence_valid_upto < BID_END:
            flags.append({"file": "01_electrical_contractor_licence.pdf", "flag": "EXPIRED_BEFORE_BID_END"})
        golden["precheck"][b.code] = flags

    ranked = sorted(quotes.items(), key=lambda kv: kv[1])
    golden["price_analysis"] = {
        "note": "Financial bids are opened only for technically qualified bidders. B4 is included only if its clarification is accepted.",
        "estimated_cost": ESTIMATED_COST,
        "abnormally_low_threshold_pct": LOW_BID_PCT,
        "quotes": {c: {"total": t, "vs_estimate_pct": round((t - ESTIMATED_COST) / ESTIMATED_COST * 100, 2),
                       "abnormally_low": t < ESTIMATED_COST * (1 - LOW_BID_PCT / 100)} for c, t in ranked},
        "ranking_if_only_B1_qualified": ["B1"],
        "ranking_if_B4_clarified": [c for c, _ in ranked if c in ("B1", "B4")],
    }

    EXPECTED.parent.mkdir(parents=True, exist_ok=True)
    with EXPECTED.open("w") as fh:
        fh.write("# Golden answers for the synthetic tender. Generated by tools/generate_samples.py; do not edit by hand.\n")
        yaml.safe_dump(golden, fh, sort_keys=False, allow_unicode=True, width=120)

    print(f"Estimated cost {inr(ESTIMATED_COST)}, EMD {inr(EMD)}")
    for code, g in golden["bidders"].items():
        print(f"  {code}: {g['overall']:<22} {g['failing_criteria']}")
    print(f"Wrote {OUT.relative_to(ROOT)} and {EXPECTED.relative_to(ROOT)}")


if __name__ == "__main__":
    import sys

    if "--large" in sys.argv:  # python tools/generate_samples.py --large 100 [--scan]
        pages = int(sys.argv[sys.argv.index("--large") + 1])
        print("written", large_bid(pages, "--scan" in sys.argv))
    else:
        main()
