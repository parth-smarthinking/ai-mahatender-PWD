"""The comparative statement (Excel), laid out like the e-tender portal's BOQ comparative
chart: the tender block, then one row per BOQ item with each bidder's rate and amount and the
lowest amount for that item, then each bidder's total, rank (L1, L2, ...) and the lowest.

Made on request and returned; never stored. The rates are values; every amount, total, L1,
rank and the lowest line is an Excel formula, so an officer who corrects a rate or a quantity in
the file sees the rest follow. The ranking in the system is not changed by that. A hidden sheet
"Calc" holds the bidders' names and totals side by side for the rank formulas.
Only formulas that work in any Excel (no TEXTJOIN, no dynamic arrays).
"""

import io
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.price.sheet import Item

IST = ZoneInfo("Asia/Kolkata")
NUMBER = "0.00"

TITLE = PatternFill("solid", fgColor="CCCCFF")  # the tender block and labels
BIDDER = PatternFill("solid", fgColor="9999FF")  # bidder headings
RATE = PatternFill("solid", fgColor="E0E0E0")
AMOUNT = PatternFill("solid", fgColor="C0C0C0")
THIN = Side(style="thin", color="808080")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
BOLD = Font(name="Arial", size=9, bold=True)
PLAIN = Font(name="Arial", size=9)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="top", wrap_text=True)
RIGHT = Alignment(horizontal="right", vertical="top")


@dataclass(frozen=True)
class SheetBidder:
    bid_id: str
    company: str
    gstin: str | None
    official_bid_id: str | None
    rates: list[Decimal | None]

    @property
    def heading(self) -> str:
        bid = f" BID ID -{self.official_bid_id}" if self.official_bid_id else ""
        return f"{self.company} (GSTN-{self.gstin or 'NA'}){bid}"


@dataclass(frozen=True)
class SheetData:
    office: str
    created_by: str
    created_at: datetime
    tender_title: str
    tender_id: str
    authority: str
    items: list[Item]
    bidders: list[SheetBidder]  # in rank order, L1 first


def _sl(value: str) -> str | Decimal:
    try:
        return Decimal(value)
    except ArithmeticError:
        return value


def build(data: SheetData) -> bytes:
    book = Workbook()
    ws = book.active
    ws.title = "Comparative Statement"

    first_bidder = 6  # columns A-E: Sl.No, Description, Qty, Units, Estimated Rate
    last_bidder = first_bidder + 2 * len(data.bidders) - 1
    l1_amount, l1_vendor = last_bidder + 2, last_bidder + 3  # one empty column between
    widths = {1: 8, 2: 45, 3: 10, 4: 8, 5: 11, l1_amount: 12, l1_vendor: 24}
    for col in range(first_bidder, last_bidder + 1):
        widths[col] = 13
    widths[last_bidder + 1] = 3
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = width

    def put(
        row: int, col: int, value: object, *, font: Font = PLAIN, fill: PatternFill | None = None,
        align: Alignment = LEFT, number: str | None = None, box: bool = True,
        formula: bool = False,
    ) -> None:  # fmt: skip
        cell = ws.cell(row=row, column=col, value=value)
        if isinstance(value, str) and not formula:
            # Text from a file or a person ("=..." in a description) never becomes a formula
            cell.data_type = "s"
        cell.font = font
        cell.alignment = align
        if fill is not None:
            cell.fill = fill
        if number is not None:
            cell.number_format = number
        if box:
            cell.border = BOX

    def banner(
        row: int, last_col: int, text: str, *, fill: PatternFill | None = TITLE,
        font: Font = BOLD, align: Alignment = CENTER, height: float | None = None,
        formula: bool = False,
    ) -> None:  # fmt: skip
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
        put(row, 1, text, font=font, fill=fill, align=align, formula=formula)
        for col in range(2, last_col + 1):
            ws.cell(row=row, column=col).border = BOX
            if fill is not None:
                ws.cell(row=row, column=col).fill = fill
        if height:
            ws.row_dimensions[row].height = height

    # ---- the tender block
    block = max(first_bidder, last_bidder)
    created = data.created_at.astimezone(IST).strftime("%d-%b-%Y %I:%M %p")
    lines = [
        data.office,
        f"Created By: {data.created_by}",
        f"Created Date/Time: {created}",
        f"Tender Title: {data.tender_title}",
        f"Tender ID: {data.tender_id}",
    ]
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=block)
    put(1, 1, "\n".join(lines), font=BOLD, fill=TITLE, align=CENTER)
    for col in range(2, block + 1):
        ws.cell(row=1, column=col).fill = TITLE
        ws.cell(row=1, column=col).border = BOX
    ws.row_dimensions[1].height = 13 * (len(lines) + len(data.tender_title) // 90 + 1)

    banner(3, block, f"Tender Inviting Authority: {data.authority}", fill=None, align=LEFT)
    banner(4, block, f"Name of Work: {data.tender_title}", fill=None, align=LEFT,
           height=15 * (1 + len(data.tender_title) // 120))  # fmt: skip
    banner(5, block, "Contract No:", fill=None, align=LEFT)
    banner(6, 5, "SCHEDULE OF WORK / ITEM(S)")

    # ---- headings
    head, sub = 7, 8
    for col, text in enumerate(
        ("Sl.No", "Description of Work / Item(s)", "No.of Qty", "Units", "Estimated Rate"), 1
    ):
        ws.merge_cells(start_row=head, start_column=col, end_row=sub, end_column=col)
        put(head, col, text, font=BOLD, align=CENTER)
        ws.cell(row=sub, column=col).border = BOX
    for n, bidder in enumerate(data.bidders):
        col = first_bidder + 2 * n
        ws.merge_cells(start_row=head, start_column=col, end_row=head, end_column=col + 1)
        put(head, col, bidder.heading, font=BOLD, fill=BIDDER, align=CENTER)
        ws.cell(row=head, column=col + 1).fill = BIDDER
        ws.cell(row=head, column=col + 1).border = BOX
        put(sub, col, "Rate", font=BOLD, fill=TITLE, align=CENTER)
        put(sub, col + 1, "Amount", font=BOLD, fill=TITLE, align=CENTER)
    put(sub, l1_amount, "L1 Amount", font=BOLD, fill=TITLE, align=CENTER)
    put(sub, l1_vendor, "L1 Vendor", font=BOLD, fill=TITLE, align=LEFT)
    ws.row_dimensions[head].height = 54

    # ---- items: rates are values, everything worked out from them is an Excel formula
    def letter(col: int) -> str:
        return str(get_column_letter(col))

    rate_cols = [letter(first_bidder + 2 * n) for n in range(len(data.bidders))]
    amount_cols = [letter(first_bidder + 2 * n + 1) for n in range(len(data.bidders))]
    calc_cols = [letter(2 + n) for n in range(len(data.bidders))]  # B, C, ... on the Calc sheet
    totals = f"Calc!$B$2:${calc_cols[-1]}$2"
    l1 = letter(l1_amount)

    first_item = row = sub + 1
    for index, item in enumerate(data.items):
        put(row, 1, _sl(item.sl), align=RIGHT, number=NUMBER)
        put(row, 2, item.description)
        if item.qty is None:  # a heading row
            for col in range(3, 6):
                put(row, col, None)
            for n in range(len(data.bidders)):
                put(row, first_bidder + 2 * n, None, fill=RATE)
                put(row, first_bidder + 2 * n + 1, None, fill=AMOUNT)
            row += 1
            continue
        put(row, 3, item.qty, align=RIGHT, number=NUMBER)
        put(row, 4, item.unit)
        put(row, 5, item.estimated_rate, align=RIGHT, number=NUMBER)
        for n, bidder in enumerate(data.bidders):
            rate = bidder.rates[index] if index < len(bidder.rates) else None
            r, a = rate_cols[n], amount_cols[n]
            put(row, first_bidder + 2 * n, rate, fill=RATE, align=RIGHT, number=NUMBER)
            # Qty x Rate, rounded to paise (as the system works it out)
            put(row, first_bidder + 2 * n + 1, f'=IF({r}{row}="","",ROUND($C{row}*{r}{row},2))',
                fill=AMOUNT, align=RIGHT, number=NUMBER, formula=True)  # fmt: skip
        cells = ",".join(f"{a}{row}" for a in amount_cols)
        put(row, l1_amount, f'=IF(COUNT({cells})=0,"",MIN({cells}))',
            fill=RATE, align=RIGHT, number=NUMBER, formula=True)  # fmt: skip
        # Every bidder whose amount equals the lowest, joined with ", " (works in any Excel)
        joined = "&".join(
            f'IF(AND(ISNUMBER({a}{row}),{a}{row}=${l1}{row}),", "&Calc!${c}$1,"")'
            for a, c in zip(amount_cols, calc_cols, strict=True)
        )
        put(row, l1_vendor, f"=MID({joined},3,9999)", fill=AMOUNT, formula=True)
        row += 1
    last_item = row - 1

    # ---- totals, ranks, the lowest
    row += 1
    total_row = row
    put(row, 2, "Total in Figures", font=BOLD, fill=TITLE)
    put(row + 1, 2, "Rank", font=BOLD, fill=TITLE)
    for n in range(len(data.bidders)):
        a, c = amount_cols[n], calc_cols[n]
        col = first_bidder + 2 * n + 1
        put(row, col, f"=SUM({a}{first_item}:{a}{last_item})",
            font=BOLD, fill=AMOUNT, align=RIGHT, number=NUMBER, formula=True)  # fmt: skip
        # Lowest total = L1; equal totals share a rank and say "(tie)", as in the system
        rank = (
            f'="L"&(SUMPRODUCT(({totals}<Calc!{c}2)/COUNTIF({totals},{totals}))+1)'
            f'&IF(COUNTIF({totals},Calc!{c}2)>1," (tie)","")'
        )
        put(row + 1, col, rank, font=BOLD, fill=TITLE, align=CENTER, formula=True)
    row += 3
    who = "&".join(f'IF(Calc!{c}2=MIN({totals})," / "&Calc!{c}1,"")' for c in calc_cols)
    banner(
        row, 5,
        f'="Lowest Amount Quoted BY: "&MID({who},4,9999)&"("&TEXT(MIN({totals}),"0.00")&")"',
        align=LEFT, formula=True,
    )  # fmt: skip

    # ---- the hidden helper sheet: names and totals side by side, for the rank formulas
    calc = book.create_sheet("Calc")
    calc.sheet_state = "hidden"
    calc["A1"] = "Bidder"
    calc["A2"] = "Total"
    sheet = ws.title.replace("'", "''")
    for n, bidder in enumerate(data.bidders):
        name = calc.cell(row=1, column=2 + n, value=bidder.company)
        name.data_type = "s"  # always text, even if a name starts with "="
        calc.cell(row=2, column=2 + n, value=f"=ROUND('{sheet}'!{amount_cols[n]}{total_row},2)")

    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{head}:{sub}"  # the headings repeat on every printed page

    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
