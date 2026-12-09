"""Pembuat berkas Excel (.xlsx) memakai standar library saja.

Modul ini menulis paket OOXML minimal (ZIP + XML) tanpa library eksternal,
sehingga ekspor Excel tidak menambah dependency proyek.
"""
import io
import zipfile
from xml.sax.saxutils import escape, quoteattr

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

STYLES = {
    "default": 0,
    "title": 1,
    "subtitle": 2,
    "header": 3,
    "text": 4,
    "number": 5,
    "integer": 6,
    "critical_text": 7,
    "critical_number": 8,
    "critical_integer": 9,
    "section": 10,
}

STYLES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="5">
<font><sz val="11"/><color rgb="FF1F2937"/><name val="Calibri"/></font>
<font><b/><sz val="15"/><color rgb="FF1F3A5F"/><name val="Calibri"/></font>
<font><i/><sz val="10"/><color rgb="FF64748B"/><name val="Calibri"/></font>
<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
<font><b/><sz val="11"/><color rgb="FF1F3A5F"/><name val="Calibri"/></font>
</fonts>
<fills count="4">
<fill><patternFill patternType="none"/></fill>
<fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF1F3A5F"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFDE8E8"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="2">
<border><left/><right/><top/><bottom/><diagonal/></border>
<border><left style="thin"><color rgb="FFD8DEE7"/></left><right style="thin"><color rgb="FFD8DEE7"/></right><top style="thin"><color rgb="FFD8DEE7"/></top><bottom style="thin"><color rgb="FFD8DEE7"/></bottom><diagonal/></border>
</borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="11">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="center"/></xf>
<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="center"/></xf>
<xf numFmtId="0" fontId="3" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>
<xf numFmtId="2" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
<xf numFmtId="1" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
<xf numFmtId="0" fontId="0" fillId="3" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>
<xf numFmtId="2" fontId="0" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
<xf numFmtId="1" fontId="0" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
<xf numFmtId="0" fontId="4" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="center"/></xf>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
<dxfs count="0"/>
<tableStyles count="0" defaultTableStyle="TableStyleMedium2" defaultPivotStyle="PivotStyleLight16"/>
</styleSheet>
"""


def _column_name(index):
    name = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(65 + remainder) + name
    return name


def _resolve_style(value, style):
    if style:
        return STYLES.get(style, STYLES["text"])
    if isinstance(value, bool):
        return STYLES["integer"]
    if isinstance(value, int):
        return STYLES["integer"]
    if isinstance(value, float):
        return STYLES["number"]
    return STYLES["text"]


def _cell_xml(reference, value, style_index):
    if value is None:
        return ""
    if isinstance(value, bool):
        return f'<c r="{reference}" s="{style_index}" t="b"><v>{int(value)}</v></c>'
    if isinstance(value, (int, float)):
        number = f"{value:.10g}" if isinstance(value, float) else str(value)
        return f'<c r="{reference}" s="{style_index}"><v>{number}</v></c>'
    return (
        f'<c r="{reference}" s="{style_index}" t="inlineStr">'
        f'<is><t xml:space="preserve">{escape(str(value))}</t></is></c>'
    )


def _sheet_xml(sheet):
    rows = sheet.get("rows") or []
    widths = sheet.get("widths") or []
    freeze_rows = int(sheet.get("freeze_rows") or 0)
    autofilter = sheet.get("autofilter")

    max_columns = max((len(row) for row in rows), default=1)
    max_rows = max(len(rows), 1)
    dimension = f"A1:{_column_name(max_columns)}{max_rows}"

    if freeze_rows > 0:
        pane = (
            f'<pane ySplit="{freeze_rows}" topLeftCell="A{freeze_rows + 1}" '
            'activePane="bottomLeft" state="frozen"/>'
            f'<selection pane="bottomLeft" activeCell="A{freeze_rows + 1}" '
            f'sqref="A{freeze_rows + 1}"/>'
        )
    else:
        pane = ""

    cols = "".join(
        f'<col min="{index}" max="{index}" width="{width}" customWidth="1"/>'
        for index, width in enumerate(widths, start=1)
    )

    row_xml = []
    for row_index, row in enumerate(rows, start=1):
        cells = []
        styles = set()
        for column_index, cell in enumerate(row, start=1):
            if isinstance(cell, tuple) and len(cell) == 2 and isinstance(cell[1], str):
                value, style = cell
            else:
                value, style = cell, None
            styles.add(style)
            xml = _cell_xml(
                f"{_column_name(column_index)}{row_index}",
                value,
                _resolve_style(value, style),
            )
            if xml:
                cells.append(xml)
        height = ""
        if "title" in styles:
            height = ' ht="26" customHeight="1"'
        elif "header" in styles:
            height = ' ht="22" customHeight="1"'
        if cells:
            row_xml.append(f'<row r="{row_index}"{height}>{"".join(cells)}</row>')
        else:
            row_xml.append(f'<row r="{row_index}"{height}/>')

    filter_xml = f'<autoFilter ref="{autofilter}"/>' if autofilter else ""

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
        f'<dimension ref="{dimension}"/>'
        f'<sheetViews><sheetView workbookViewId="0">{pane}</sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="16"/>'
        f"<cols>{cols}</cols>"
        f"<sheetData>{''.join(row_xml)}</sheetData>"
        f"{filter_xml}"
        '<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/>'
        '<pageSetup orientation="landscape" fitToWidth="1" fitToHeight="0" paperSize="9"/>'
        "</worksheet>"
    )


def _sanitize_name(name):
    cleaned = "".join(char for char in str(name) if char not in '[]:*?/\\')
    cleaned = cleaned.strip().strip("'").strip() or "Sheet"
    return cleaned[:31]


def build_workbook(sheets):
    """Bangun berkas .xlsx dari daftar sheet.

    Setiap sheet: {"name", "rows", "widths", "freeze_rows", "autofilter"}.
    Sel dapat berupa nilai langsung atau tuple (nilai, nama_gaya).
    """
    sheets = list(sheets) or [{"name": "Sheet1", "rows": []}]

    names = []
    used = set()
    for index, sheet in enumerate(sheets, start=1):
        base = _sanitize_name(sheet.get("name") or f"Sheet{index}")
        name = base
        counter = 2
        while name.lower() in used:
            name = f"{base[:28]} {counter}"[:31]
            counter += 1
        used.add(name.lower())
        names.append(name)

    content_overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{index}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for index in range(1, len(sheets) + 1)
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        f"{content_overrides}</Types>"
    )

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )

    sheet_entries = "".join(
        f'<sheet name={quoteattr(name)} sheetId="{index}" r:id="rId{index}"/>'
        for index, name in enumerate(names, start=1)
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{sheet_entries}</sheets>"
        "</workbook>"
    )

    workbook_rels_entries = "".join(
        f'<Relationship Id="rId{index}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{index}.xml"/>'
        for index in range(1, len(sheets) + 1)
    )
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{workbook_rels_entries}"
        '<Relationship Id="rId100" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
        "</Relationships>"
    )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        archive.writestr("xl/styles.xml", STYLES_XML)
        for index, sheet in enumerate(sheets, start=1):
            archive.writestr(f"xl/worksheets/sheet{index}.xml", _sheet_xml(sheet))
    return buffer.getvalue()
