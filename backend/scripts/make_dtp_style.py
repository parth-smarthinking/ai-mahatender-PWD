"""Make the Word style file of a DTP format: page size, fonts, header and footer (run once).

    python scripts/make_dtp_style.py ../domain/tender_templates/south_mumbai/format_A.docx \\
        --header "For Dy.Ex.Engineer" \\
        --footer "Signature of Contractor|No. of Corrections|Executive Engineer"

After that the file is changed in Word, not here: every DTP takes its margins, fonts, header
and footer from it. The header and footer texts must be the same as in format_<X>.yaml.
"""

import argparse
from pathlib import Path
from typing import Any

import docx
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

FONT, MARATHI = "Times New Roman", "Lohit Devanagari"


def _fonts(style: Any) -> None:
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for name in ("w:ascii", "w:hAnsi", "w:eastAsia"):
        fonts.set(qn(name), FONT)
    fonts.set(qn("w:cs"), MARATHI)
    for name in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        fonts.attrib.pop(qn(name), None)


def _page_number(paragraph: Any) -> None:
    run = paragraph.add_run()
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        element = OxmlElement("w:fldChar" if kind else "w:instrText")
        if kind:
            element.set(qn("w:fldCharType"), kind)
        else:
            element.text = text
        run._r.append(element)


def make(path: Path, header: str, footer: list[str]) -> None:
    doc = docx.Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Pt(612), Pt(792)  # Letter, as the division prints it
    page.left_margin, page.right_margin = Pt(72), Pt(60)
    page.top_margin, page.bottom_margin = Pt(60), Pt(64)
    page.header_distance = page.footer_distance = Pt(30)
    width = page.page_width - page.left_margin - page.right_margin

    normal = doc.styles["Normal"]
    _fonts(normal)
    normal.font.size = Pt(11)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.08

    top = page.header.paragraphs[0]
    top.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
    _page_number(top)
    top.add_run(f"\t{header}")
    bottom = page.footer.paragraphs[0]
    stops = bottom.paragraph_format.tab_stops
    stops.add_tab_stop(width // 2, WD_TAB_ALIGNMENT.CENTER)
    stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
    bottom.add_run("\t".join(footer))
    for paragraph in (top, bottom):
        # Word's own header style has stops of its own, in other places
        paragraph.style = normal
        for run in paragraph.runs:
            run.font.size = Pt(9)
    doc.save(str(path))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("file", type=Path)
    parser.add_argument("--header", default="")
    parser.add_argument("--footer", default="")
    args = parser.parse_args()
    make(args.file, args.header, args.footer.split("|"))
    print("wrote", args.file)
