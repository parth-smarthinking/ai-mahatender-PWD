"""Pieces of a Word file that python-docx has no call for."""

from typing import Any

from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn

_TC_AFTER_SHADE = ("w:noWrap", "w:tcMar", "w:textDirection", "w:vAlign")
_RPR_AFTER_SIZE = ("w:highlight", "w:u", "w:effect", "w:vertAlign", "w:cs", "w:lang")


def element(tag: str, **attributes: Any) -> Any:
    made = OxmlElement(tag)
    for name, value in attributes.items():
        made.set(qn(f"w:{name}"), str(value))
    return made


def set_font(run: Any, name: str, size: float | None, bold: bool) -> None:
    """Font and size, also for Marathi: Word keeps those of complex scripts apart."""
    properties = run._r.get_or_add_rPr()
    if name:
        fonts = properties.get_or_add_rFonts()
        for script in ("ascii", "hAnsi"):
            fonts.set(qn(f"w:{script}"), name)
    if bold:
        run.font.cs_bold = True
    if size is not None:
        run.font.size = int(size * 12700)
        half = element("w:szCs", val=round(size * 2))
        later = next((e for e in properties if e.tag in map(qn, _RPR_AFTER_SIZE)), None)
        if later is None:
            properties.append(half)
        else:
            later.addprevious(half)


def field(paragraph: Any, code: str, shown: str) -> list[Any]:
    """Text that Word and LibreOffice work out: `code` is e.g. PAGEREF s_notice. Its runs."""
    runs = []
    for kind in ("begin", "code", "separate", "text", "end"):
        if kind == "code":
            made = element("w:instrText")
            made.text = f" {code} "
            made.set(qn("xml:space"), "preserve")
        elif kind == "text":
            made = element("w:t")
            made.text = shown
        else:
            made = element("w:fldChar", fldCharType=kind)
        run = paragraph.add_run()
        run._r.append(made)
        runs.append(run)
    return runs


def bookmark(paragraph: Any, name: str, number: int) -> None:
    start = element("w:bookmarkStart", id=number, name=name)
    properties = paragraph._p.pPr
    if properties is None:
        paragraph._p.insert(0, start)
    else:
        properties.addnext(start)
    start.addnext(element("w:bookmarkEnd", id=number))


def borders(table: Any, kind: str) -> None:
    """grid: every line; open: none; plain: none."""
    line = {"val": "single", "sz": 4, "space": 0, "color": "auto"} if kind == "grid" else {
        "val": "nil"}  # fmt: skip
    made = element("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        made.append(element(f"w:{side}", **line))
    _table_property(table, made)


def cell_border(cell: Any, side: str, kind: str = "single", size: int = 4) -> None:
    properties = cell._tc.get_or_add_tcPr()
    all_sides = properties.find(qn("w:tcBorders"))
    if all_sides is None:
        all_sides = element("w:tcBorders")
        place = next(
            (
                e
                for e in properties
                if e.tag
                in map(
                    qn,
                    ("w:shd", "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign"),
                )
            ),
            None,
        )
        if place is None:
            properties.append(all_sides)
        else:
            place.addprevious(all_sides)
    order = ("top", "left", "bottom", "right")
    made = element(f"w:{side}", val=kind, sz=size, space=0, color="auto")
    later = next(
        (e for e in all_sides if e.tag in [qn(f"w:{o}") for o in order[order.index(side) + 1 :]]),
        None,
    )
    if later is None:
        all_sides.append(made)
    else:
        later.addprevious(made)


def shade(cell: Any, colour: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    made = element("w:shd", val="clear", color="auto", fill=colour)
    place = next((e for e in properties if e.tag in map(qn, _TC_AFTER_SHADE)), None)
    if place is None:
        properties.append(made)
    else:
        place.addprevious(made)


def upwards(cell: Any) -> None:
    """The text runs from the bottom of the cell to its top."""
    properties = cell._tc.get_or_add_tcPr()
    made = element("w:textDirection", val="btLr")
    place = properties.find(qn("w:vAlign"))
    if place is None:
        properties.append(made)
    else:
        place.addprevious(made)


_TBL_ORDER = ("tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize",
              "tblStyleColBandSize", "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders",
              "shd", "tblLayout", "tblCellMar", "tblLook")  # fmt: skip


def _table_property(table: Any, made: Any) -> None:
    properties = table._tbl.tblPr
    name = made.tag.rsplit("}", 1)[-1]
    old = properties.find(made.tag)
    if old is not None:
        properties.remove(old)
    later = {qn(f"w:{t}") for t in _TBL_ORDER[_TBL_ORDER.index(name) + 1 :]}
    place = next((e for e in properties if e.tag in later), None)
    if place is None:
        properties.append(made)
    else:
        place.addprevious(made)


def place_table(table: Any, left: float, width: float, pad: float) -> None:
    """Its left edge, whole width and the space at the sides of its cells, in points."""
    old = table._tbl.tblPr.find(qn("w:jc"))
    if old is not None:
        table._tbl.tblPr.remove(old)
    _table_property(table, element("w:tblW", w=round(width * 20), type="dxa"))
    _table_property(table, element("w:tblInd", w=round(left * 20), type="dxa"))
    margins = element("w:tblCellMar")
    for side in ("left", "right"):
        margins.append(element(f"w:{side}", w=round(pad * 20), type="dxa"))
    _table_property(table, margins)


def rule(paragraph: Any, colour: str = "") -> None:
    """Below a paragraph: a thick and a thin line across the page, or one in this colour."""
    properties = paragraph._p.get_or_add_pPr()
    made = element("w:pBdr")
    line = {"val": "single", "sz": 6, "space": 4, "color": colour} if colour else {
        "val": "thickThinSmallGap", "sz": 24, "space": 1, "color": "auto"}  # fmt: skip
    made.append(element("w:bottom", **line))
    place = next(
        (
            e
            for e in properties
            if e.tag
            in map(qn, ("w:shd", "w:tabs", "w:spacing", "w:ind", "w:jc", "w:rPr", "w:sectPr"))
        ),
        None,
    )
    if place is None:
        properties.append(made)
    else:
        place.addprevious(made)


_STAMP = """
<w:r {ns}><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing>
 <wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="9" behindDoc="0"
   locked="0" layoutInCell="0" allowOverlap="1"><wp:simplePos x="0" y="0"/>
  <wp:positionH relativeFrom="margin"><wp:posOffset>{x}</wp:posOffset></wp:positionH>
  <wp:positionV relativeFrom="margin"><wp:posOffset>{y}</wp:posOffset></wp:positionV>
  <wp:extent cx="{w}" cy="{h}"/><wp:wrapNone/><wp:docPr id="900" name="Stamp"/>
  <a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">
   <wps:wsp><wps:cNvSpPr/><wps:spPr>
     <a:xfrm><a:off x="0" y="0"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>
     <a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val 50000"/></a:avLst>
     </a:prstGeom>
     <a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>
     <a:ln w="38100" cmpd="dbl"><a:solidFill><a:srgbClr val="000000"/></a:solidFill></a:ln>
    </wps:spPr><wps:txbx><w:txbxContent><w:p><w:pPr><w:spacing w:before="0" w:after="0"/>
     <w:jc w:val="center"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}"/>
     <w:sz w:val="32"/></w:rPr><w:t>{text}</w:t></w:r></w:p></w:txbxContent></wps:txbx>
    <wps:bodyPr vert="vert270" lIns="0" tIns="0" rIns="0" bIns="0" anchor="ctr"/></wps:wsp>
  </a:graphicData></a:graphic></wp:anchor></w:drawing></mc:Choice></mc:AlternateContent></w:r>"""
_STAMP_NS = " ".join(
    f'xmlns:{prefix}="http://schemas.{rest}"'
    for prefix, rest in {
        "w": "openxmlformats.org/wordprocessingml/2006/main",
        "mc": "openxmlformats.org/markup-compatibility/2006",
        "wp": "openxmlformats.org/drawingml/2006/wordprocessingDrawing",
        "a": "openxmlformats.org/drawingml/2006/main",
        "wps": "microsoft.com/office/word/2010/wordprocessingShape",
    }.items()
)


def stamp(paragraph: Any, text: str, font: str, x: float, y: float, w: float, h: float) -> None:
    """A word in a rounded frame, turned upwards, over what is on the page there."""
    place = {name: round(points * 12700) for name, points in zip("xywh", (x, y, w, h), strict=True)}
    paragraph._p.append(parse_xml(_STAMP.format(ns=_STAMP_NS, text=text, font=font, **place)))


def turned_page(section: Any) -> Any:
    """The settings of a page, for the same page in landscape."""
    size = section.find(qn("w:pgSz"))
    wide, high = size.get(qn("w:w")), size.get(qn("w:h"))
    size.set(qn("w:w"), high)
    size.set(qn("w:h"), wide)
    size.set(qn("w:orient"), "landscape")
    margins = section.find(qn("w:pgMar"))
    for side, points in (("left", 24), ("right", 24), ("top", 44), ("bottom", 56)):
        margins.set(qn(f"w:{side}"), str(points * 20))
    return section
