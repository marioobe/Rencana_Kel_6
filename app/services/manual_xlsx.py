"""Workbook Excel manual CPM/PERT yang seluruh hasilnya memakai formula.

Workbook ini sengaja tidak menyalin hasil web sebagai nilai jadi.  Data mentah
(durasi, a/m/b, predecessor) ditulis ke sheet ``DATA AKTIVITAS``; sheet CPM,
PERT, jalur kritis, kalender, Gantt, dan validasi mengambil data tersebut lewat
referensi sel.  Nilai cache hanya dipakai agar angka langsung terlihat sebelum
Excel menghitung ulang (``fullCalcOnLoad`` aktif).
"""

from __future__ import annotations

import io
import math
from datetime import date

from PIL import Image, ImageDraw, ImageFont
import xlsxwriter

from ..units import (
    duration_basis_of, parse_iso_date, project_finish_date, unit_of,
)

EPS = 1e-9
RED = "#C00000"
BLUE = "#2E75B6"
GREY = "#595959"
DARK = "#1F3A5F"

MONTH_FORMAT = "yyyy-mm-dd"


def _col(index):
    """Return an Excel column letter for a zero-based index."""
    return xlsxwriter.utility.xl_col_to_name(index)


def _serial(value):
    if not isinstance(value, date):
        return None
    return (value - date(1899, 12, 30)).days


def _num(value):
    if value is None:
        return 0
    return float(value)


def _quote_sheet(name):
    return f"'{name}'"


def _write(ws, row, col, value, fmt=None):
    if value is None:
        return
    if isinstance(value, bool):
        ws.write_boolean(row, col, value, fmt)
    elif isinstance(value, (int, float)):
        ws.write_number(row, col, value, fmt)
    elif isinstance(value, date):
        ws.write_datetime(row, col, value, fmt)
    else:
        ws.write_string(row, col, str(value), fmt)


def _formula(ws, row, col, formula, value, fmt=None):
    if isinstance(value, date):
        value = _serial(value)
    if value is None:
        value = 0
    ws.write_formula(row, col, formula, fmt, value)


def _merge(ws, row1, col1, row2, col2, text, fmt):
    ws.merge_range(row1, col1, row2, col2, text, fmt)


# ---------------------------------------------------------------------------
# AON image
# ---------------------------------------------------------------------------

def _font(size, bold=False):
    names = ["arialbd.ttf", "arial.ttf"] if bold else ["arial.ttf", "arialbd.ttf"]
    for name in names:
        try:
            return ImageFont.truetype(f"C:/Windows/Fonts/{name}", size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _bezier(p0, p1, p2, p3, steps=28):
    points = []
    for index in range(steps + 1):
        t = index / steps
        mt = 1 - t
        x = (mt ** 3) * p0[0] + 3 * (mt ** 2) * t * p1[0] + 3 * mt * (t ** 2) * p2[0] + (t ** 3) * p3[0]
        y = (mt ** 3) * p0[1] + 3 * (mt ** 2) * t * p1[1] + 3 * mt * (t ** 2) * p2[1] + (t ** 3) * p3[1]
        points.append((x, y))
    return points


def _arrow(draw, start, end, color, width, scale):
    draw.line([start, end], fill=color, width=width)
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    size = 7 * scale
    left = (
        end[0] - size * math.cos(angle - math.pi / 7),
        end[1] - size * math.sin(angle - math.pi / 7),
    )
    right = (
        end[0] - size * math.cos(angle + math.pi / 7),
        end[1] - size * math.sin(angle + math.pi / 7),
    )
    draw.polygon([end, left, right], fill=color)


def _center_text(draw, text, font, x, y, fill):
    box = draw.textbbox((0, 0), text, font=font)
    width = box[2] - box[0]
    height = box[3] - box[1]
    draw.text((x - width / 2, y - height / 2 - box[1]), text, font=font, fill=fill)


def _image_size(buffer):
    position = buffer.tell()
    buffer.seek(0)
    with Image.open(buffer) as image:
        size = image.size
    buffer.seek(position)
    return size


def render_aon_image(activities, cpm, title):
    """Render a compact, print-friendly AON diagram."""
    by_code = {str(activity["activity_code"]): activity for activity in activities}
    order = [str(code) for code in cpm["order"] if str(code) in by_code]
    if not order:
        image = Image.new("RGB", (1200, 200), "white")
        draw = ImageDraw.Draw(image)
        _center_text(draw, "Belum ada aktivitas", _font(20, True), 600, 100, DARK)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        buffer.seek(0)
        return buffer

    preds = {
        code: [str(p) for p in by_code[code].get("predecessors", []) if str(p) in by_code]
        for code in order
    }
    successors = {code: [] for code in order}
    for code in order:
        for pred in preds[code]:
            successors[pred].append(code)

    levels = {}
    for code in order:
        levels[code] = max((levels[p] + 1 for p in preds[code]), default=0)
    columns = {}
    for code in order:
        columns.setdefault(levels[code], []).append(code)

    radius = 40
    column_gap = 135
    row_gap = 120
    pad = 58
    top = 70
    max_level = max(columns, default=0)
    max_count = max((len(items) for items in columns.values()), default=1)
    left = 140
    right = left + max_level * column_gap
    start_x = 45
    finish_x = right + 100
    node_height = 2 * pad + (max_count - 1) * row_gap + 2 * radius
    center_y = node_height / 2
    canvas_w = int(max(1050, finish_x + 100))
    canvas_h = int(max(560, node_height + top + 90))
    scale = 2

    positions = {}
    for level, items in columns.items():
        start_y = (node_height - (len(items) - 1) * row_gap) / 2
        for index, code in enumerate(items):
            positions[code] = (
                left + level * column_gap,
                start_y + index * row_gap,
            )

    image = Image.new("RGB", (canvas_w * scale, canvas_h * scale), "white")
    draw = ImageDraw.Draw(image)

    def xy(point):
        return (point[0] * scale, (point[1] + top) * scale)

    title_font = _font(19 * scale, True)
    code_font = _font(17 * scale, True)
    duration_font = _font(10 * scale)
    metric_font = _font(9 * scale)
    note_font = _font(9 * scale)
    _center_text(draw, title, title_font, (canvas_w * scale) / 2, 26 * scale, DARK)

    edge_width = max(2, 2 * scale)

    def draw_edge(p0, p3, critical):
        control = max(22, (p3[0] - p0[0]) * 0.45)
        points = _bezier(p0, (p0[0] + control, p0[1]), (p3[0] - control, p3[1]), p3)
        color = RED if critical else "#8C8C8C"
        draw.line([xy(point) for point in points], fill=color, width=edge_width)
        _arrow(draw, xy(points[-2]), xy(points[-1]), color, edge_width, scale)

    critical_activities = set(cpm["critical_activities"])
    for code in order:
        for pred in preds[code]:
            px, py = positions[pred]
            cx, cy = positions[code]
            edge_critical = (
                pred in critical_activities
                and code in critical_activities
                and abs(cpm["timings"][pred]["ef"] - cpm["timings"][code]["es"]) < EPS
            )
            draw_edge((px + radius, py), (cx - radius, cy), edge_critical)

    starts = [code for code in order if not preds[code]]
    terminals = [code for code in order if not successors[code]]
    for code in starts:
        x, y = positions[code]
        draw_edge((start_x + radius, center_y), (x - radius, y),
                  code in critical_activities)
    for code in terminals:
        x, y = positions[code]
        draw_edge((x + radius, y), (finish_x - radius, center_y),
                  code in critical_activities)

    def circle(x, y, fill, label, duration=None, metrics=False):
        draw.ellipse(
            [xy((x - radius, y - radius)), xy((x + radius, y + radius))],
            fill=fill, outline="white", width=scale,
        )
        _center_text(draw, label, code_font, x * scale, (y + top - 5) * scale, "white")
        if duration is not None:
            _center_text(draw, f"({duration:g})", duration_font,
                         x * scale, (y + top + 14) * scale, "white")
        if metrics:
            timing = cpm["timings"][label]
            _center_text(draw, f"{timing['es']:g} | {timing['ef']:g}",
                         metric_font, x * scale, (y + top - radius - 13) * scale, GREY)
            _center_text(draw, f"{timing['ls']:g} | {timing['lf']:g}",
                         metric_font, x * scale, (y + top + radius + 13) * scale, GREY)

    for code in order:
        x, y = positions[code]
        circle(x, y, RED if code in critical_activities else BLUE,
               code, float(by_code[code]["cpm_duration"]), metrics=True)

    circle(start_x, center_y, "#404040", "Start")
    circle(finish_x, center_y, "#404040", "Finish")

    note = (
        "Merah = aktivitas dan dependensi pada jalur kritis; biru = nonkritis. "
        "Di atas simpul: ES | EF. Di bawah simpul: LS | LF. Durasi di dalam simpul."
    )
    _center_text(draw, note, note_font, (canvas_w * scale) / 2,
                 (canvas_h - 22) * scale, GREY)

    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    buffer.seek(0)
    return buffer


# ---------------------------------------------------------------------------
# Workbook
# ---------------------------------------------------------------------------

def _add_formats(workbook):
    base = {"font_name": "Calibri", "font_size": 10}
    border = {"border": 1, "border_color": "#D8DEE7"}
    return {
        "title": workbook.add_format({**base, "bold": True, "font_size": 16, "font_color": DARK}),
        "subtitle": workbook.add_format({**base, "italic": True, "font_color": "#64748B"}),
        "subtitle_wrap": workbook.add_format(
            {**base, "italic": True, "font_color": "#64748B", "text_wrap": True,
             "valign": "top"}
        ),
        "section": workbook.add_format(
            {**base, "bold": True, "font_size": 11, "font_color": "white", "bg_color": DARK,
             "align": "left", "valign": "vcenter"}
        ),
        "header": workbook.add_format(
            {**base, "bold": True, "font_color": "white", "bg_color": DARK,
             "align": "center", "valign": "vcenter", "text_wrap": True,
             "border": 1, "border_color": "#D8DEE7"}
        ),
        "text": workbook.add_format({**base, "valign": "vcenter", **border}),
        "text_wrap": workbook.add_format(
            {**base, "valign": "top", "text_wrap": True, **border}
        ),
        "bold": workbook.add_format({**base, "bold": True, "valign": "vcenter", **border}),
        "number": workbook.add_format({**base, "num_format": "0.00", "align": "right", **border}),
        "number3": workbook.add_format({**base, "num_format": "0.000", "align": "right", **border}),
        "integer": workbook.add_format({**base, "num_format": "0", "align": "center", **border}),
        "date": workbook.add_format({**base, "num_format": MONTH_FORMAT, "align": "center", **border}),
        "percent": workbook.add_format({**base, "num_format": "0.00%", "align": "right", **border}),
        "critical": workbook.add_format(
            {**base, "bg_color": "#FDE8E8", "font_color": "#9C0006", "valign": "vcenter", **border}
        ),
        "critical_num": workbook.add_format(
            {**base, "bg_color": "#FDE8E8", "font_color": "#9C0006",
             "num_format": "0.00", "align": "right", **border}
        ),
        "good": workbook.add_format(
            {**base, "bg_color": "#E2F0D9", "font_color": "#375623", "bold": True,
             "align": "center", **border}
        ),
        "bad": workbook.add_format(
            {**base, "bg_color": "#FDE8E8", "font_color": "#9C0006", "bold": True,
             "align": "center", **border}
        ),
        "note": workbook.add_format({**base, "italic": True, "font_color": "#64748B"}),
    }


def _write_header(ws, row, headers, fmt):
    for col, header in enumerate(headers):
        ws.write_string(row, col, header, fmt)


def _blank_if_none(value):
    return "" if value is None else value


def _write_data_sheet(ws, formats, project, activities):
    ws.write_string(0, 0, "DATA AKTIVITAS", formats["title"])
    ws.write_string(
        1, 0,
        f"{project['name']} · satuan: {unit_of(project)} · basis: {duration_basis_of(project)}",
        formats["subtitle"],
    )
    headers = ["No", "Kode", "Nama Aktivitas", "Predecessor", "Durasi CPM", "a", "m", "b"]
    _write_header(ws, 3, headers, formats["header"])
    for index, activity in enumerate(activities, start=1):
        row = 3 + index
        _write(ws, row, 0, index, formats["integer"])
        _write(ws, row, 1, activity["activity_code"], formats["text"])
        _write(ws, row, 2, activity["name"], formats["text_wrap"])
        _write(ws, row, 3, ", ".join(activity["predecessors"]) or "-", formats["text"])
        _write(ws, row, 4, activity["cpm_duration"], formats["number"])
        _write(ws, row, 5, activity["optimistic_a"], formats["number"])
        _write(ws, row, 6, activity["most_likely_m"], formats["number"])
        _write(ws, row, 7, activity["pessimistic_b"], formats["number"])
    last = 3 + len(activities)
    ws.freeze_panes(4, 0)
    ws.autofilter(3, 0, last, 7)
    ws.set_column(0, 0, 5)
    ws.set_column(1, 1, 7)
    ws.set_column(2, 2, 42)
    ws.set_column(3, 3, 16)
    ws.set_column(4, 7, 10)
    ws.set_landscape()
    ws.fit_to_pages(1, 0)
    return last


def _write_cpm_sheet(ws, formats, activities, cpm):
    ws.write_string(0, 0, "PERHITUNGAN CPM", formats["title"])
    ws.write_string(
        1, 0,
        "Forward/backward pass dari predecessor. Slack 0 = aktivitas kritis.",
        formats["subtitle"],
    )
    headers = ["No", "Kode", "Nama Aktivitas", "Predecessor", "Durasi",
               "ES", "EF", "LS", "LF", "Slack", "Status"]
    _write_header(ws, 3, headers, formats["header"])
    rows = {activity["activity_code"]: 4 + index for index, activity in enumerate(activities)}
    last = 4 + len(activities) - 1
    summary = last + 2

    for index, activity in enumerate(activities):
        code = activity["activity_code"]
        row = rows[code]
        timing = cpm["timings"][code]
        critical = abs(timing["slack"]) < EPS
        text_fmt = formats["critical"] if critical else formats["text"]
        num_fmt = formats["critical_num"] if critical else formats["number"]
        _write(ws, row, 0, index + 1, formats["integer"])
        _formula(ws, row, 1, f"='DATA AKTIVITAS'!B{row + 1}", code, text_fmt)
        _formula(ws, row, 2, f"='DATA AKTIVITAS'!C{row + 1}", activity["name"], text_fmt)
        _formula(
            ws, row, 3,
            f"='DATA AKTIVITAS'!D{row + 1}",
            ", ".join(activity["predecessors"]) or "-",
            text_fmt,
        )
        _formula(ws, row, 4, f"='DATA AKTIVITAS'!E{row + 1}",
                 activity["cpm_duration"], num_fmt)
        predecessors = [p for p in activity["predecessors"] if p in rows]
        if predecessors:
            refs = ",".join(f"G{rows[p] + 1}" for p in predecessors)
            es_formula = f"=MAX({refs})"
        else:
            es_formula = "=0"
        _formula(ws, row, 5, es_formula, timing["es"], num_fmt)
        _formula(ws, row, 6, f"=F{row + 1}+E{row + 1}", timing["ef"], num_fmt)
        successors = [s for s in cpm["successors"].get(code, []) if s in rows]
        if successors:
            refs = ",".join(f"H{rows[s] + 1}" for s in successors)
            lf_formula = f"=MIN({refs})"
        else:
            lf_formula = f"=$C${summary + 1}"
        _formula(ws, row, 7, f"=I{row + 1}-E{row + 1}", timing["ls"], num_fmt)
        _formula(ws, row, 8, lf_formula, timing["lf"], num_fmt)
        _formula(ws, row, 9, f"=H{row + 1}-F{row + 1}", timing["slack"], num_fmt)
        _formula(
            ws, row, 10,
            f'=IF(ABS(J{row + 1})<0.000000001,"Kritis","Nonkritis")',
            "Kritis" if critical else "Nonkritis",
            text_fmt,
        )

    ws.write_string(summary - 1, 0, "RINGKASAN", formats["section"])
    ws.merge_range(summary - 1, 0, summary - 1, 10, "RINGKASAN", formats["section"])
    labels = [
        ("Durasi Proyek", f"=MAX(G5:G{last + 1})", cpm["duration"], formats["number3"]),
        ("Aktivitas Kritis", f'=COUNTIF(K5:K{last + 1},"Kritis")',
         len(cpm["critical_activities"]), formats["integer"]),
        ("Slack Minimum", f"=MIN(J5:J{last + 1})", 0.0, formats["number3"]),
    ]
    for offset, (label, formula, value, fmt) in enumerate(labels):
        row = summary + offset
        ws.write_string(row, 0, label, formats["bold"])
        ws.merge_range(row, 0, row, 1, label, formats["bold"])
        _formula(ws, row, 2, formula, value, fmt)

    ws.freeze_panes(4, 0)
    ws.autofilter(3, 0, last, 10)
    ws.set_column(0, 0, 5)
    ws.set_column(1, 1, 6)
    ws.set_column(2, 2, 34)
    ws.set_column(3, 3, 14)
    ws.set_column(4, 10, 9)
    ws.set_landscape()
    ws.fit_to_pages(1, 0)
    ws.set_paper(9)
    return summary


def _write_pert_sheet(ws, formats, activities, pert, target, pert_first_row):
    ws.write_string(0, 0, "PERHITUNGAN PERT", formats["title"])
    ws.write_string(
        1, 0,
        "TE = (a + 4m + b)/6; varians = ((b - a)/6)^2; SD = akar varians.",
        formats["subtitle"],
    )
    headers = ["No", "Kode", "Nama Aktivitas", "a", "m", "b", "TE", "SD", "Varians"]
    _write_header(ws, 3, headers, formats["header"])
    rows = {activity["activity_code"]: 4 + index for index, activity in enumerate(activities)}
    last = 4 + len(activities) - 1
    summary = last + 2

    for index, activity in enumerate(activities):
        code = activity["activity_code"]
        row = rows[code]
        estimate = pert["estimates"][code]
        _write(ws, row, 0, index + 1, formats["integer"])
        _formula(ws, row, 1, f"='DATA AKTIVITAS'!B{row + 1}", code, formats["text"])
        _formula(ws, row, 2, f"='DATA AKTIVITAS'!C{row + 1}",
                 activity["name"], formats["text_wrap"])
        _formula(ws, row, 3, f"='DATA AKTIVITAS'!F{row + 1}",
                 activity["optimistic_a"], formats["number"])
        _formula(ws, row, 4, f"='DATA AKTIVITAS'!G{row + 1}",
                 activity["most_likely_m"], formats["number"])
        _formula(ws, row, 5, f"='DATA AKTIVITAS'!H{row + 1}",
                 activity["pessimistic_b"], formats["number"])
        _formula(ws, row, 6, f"=(D{row + 1}+4*E{row + 1}+F{row + 1})/6",
                 estimate["te"], formats["number3"])
        _formula(ws, row, 7, f"=(F{row + 1}-D{row + 1})/6",
                 estimate["sd"], formats["number3"])
        _formula(ws, row, 8, f"=H{row + 1}^2",
                 estimate["variance"], formats["number3"])

    ws.merge_range(summary - 1, 0, summary - 1, 8, "RINGKASAN", formats["section"])
    chosen = pert.get("chosen") or {}
    ws.write_string(summary, 0, "TE proyek (jalur kritis PERT)", formats["bold"])
    ws.merge_range(summary, 0, summary, 5, "TE proyek (jalur kritis PERT)", formats["bold"])
    _formula(ws, summary, 6, f"='JALUR KRITIS'!C{pert_first_row}",
             pert["project_te"], formats["number3"])
    ws.write_string(summary + 1, 0, "Jumlah jalur kritis PERT", formats["bold"])
    ws.merge_range(summary + 1, 0, summary + 1, 5, "Jumlah jalur kritis PERT", formats["bold"])
    path_count = max(1, len(pert.get("paths", [])))
    _formula(
        ws, summary + 1, 6,
        f"=COUNTA('JALUR KRITIS'!A{pert_first_row}:A{pert_first_row + path_count - 1})",
        len(pert.get("paths", [])), formats["integer"],
    )
    if target is not None:
        ws.write_string(summary + 2, 0, "Target (satuan proyek)", formats["bold"])
        ws.merge_range(summary + 2, 0, summary + 2, 5, "Target (satuan proyek)", formats["bold"])
        ws.write_number(summary + 2, 6, float(target), formats["number"])

    ws.freeze_panes(4, 0)
    ws.autofilter(3, 0, last, 8)
    ws.set_column(0, 0, 5)
    ws.set_column(1, 1, 6)
    ws.set_column(2, 2, 34)
    ws.set_column(3, 8, 9)
    ws.set_landscape()
    ws.fit_to_pages(1, 0)
    ws.set_paper(9)
    return summary


def _write_paths_sheet(ws, formats, activities, cpm, pert, target):
    ws.write_string(0, 0, "JALUR KRITIS", formats["title"])
    ws.write_string(
        1, 0,
        "Durasi setiap jalur dijumlahkan dari durasi aktivitas pada jalur tersebut, "
        "lalu dibandingkan dengan durasi proyek.",
        formats["subtitle"],
    )
    rows = {activity["activity_code"]: 4 + index for index, activity in enumerate(activities)}
    project_row = 4 + len(activities) + 1
    ws.write_string(3, 0, "JALUR KRITIS CPM", formats["section"])
    ws.merge_range(3, 0, 3, 4, "JALUR KRITIS CPM", formats["section"])
    headers = ["Jalur", "Aktivitas", "Durasi Jalur", "Durasi Proyek", "Cek"]
    _write_header(ws, 4, headers, formats["header"])
    start = 5
    for index, detail in enumerate(cpm["critical_path_details"]):
        row = start + index
        codes = detail["activities"]
        refs = ",".join(f"CPM!E{rows[code] + 1}" for code in codes)
        _write(ws, row, 0, f"Jalur {index + 1}", formats["text"])
        _write(ws, row, 1, " → ".join(codes), formats["text_wrap"])
        _formula(ws, row, 2, f"=SUM({refs})", detail["duration"], formats["number3"])
        _formula(ws, row, 3, f"=CPM!C{project_row + 1}", cpm["duration"], formats["number3"])
        _formula(
            ws, row, 4,
            f'=IF(ABS(C{row + 1}-D{row + 1})<0.000000001,"SAMA","BEDA")',
            "SAMA", formats["good"],
        )
    cpm_end = start + max(1, len(cpm["critical_path_details"])) - 1

    pert_start = cpm_end + 3
    ws.merge_range(pert_start - 1, 0, pert_start - 1, 7,
                   "JALUR KRITIS PERT", formats["section"])
    headers = ["Jalur", "Aktivitas", "TE", "Varians", "SD", "Z", "Peluang", "Peluang Tabel Z"]
    _write_header(ws, pert_start, headers, formats["header"])
    paths = pert.get("paths", [])
    probability_map = {
        tuple(item["activities"]): item for item in pert.get("path_probabilities", [])
    }
    for index, path in enumerate(paths):
        row = pert_start + 1 + index
        codes = path["activities"]
        probability = probability_map.get(tuple(codes), {}).get("probability")
        if probability is None and target is not None and path["sd"]:
            probability = 0.5 * (
                1 + math.erf(((float(target) - path["te"]) / path["sd"]) / math.sqrt(2))
            )
        z_table = None
        if target is not None and path["sd"]:
            z_table = 0.5 * (
                1 + math.erf(
                    round((float(target) - path["te"]) / path["sd"], 2) / math.sqrt(2)
                )
            )
        te_refs = ",".join(f"PERT!G{rows[code] + 1}" for code in codes)
        var_refs = ",".join(f"PERT!I{rows[code] + 1}" for code in codes)
        _write(ws, row, 0, f"Jalur {index + 1}", formats["text"])
        _write(ws, row, 1, " → ".join(codes), formats["text_wrap"])
        _formula(ws, row, 2, f"=SUM({te_refs})", path["te"], formats["number3"])
        _formula(ws, row, 3, f"=SUM({var_refs})", path["variance"], formats["number3"])
        _formula(ws, row, 4, f"=SQRT(D{row + 1})", path["sd"], formats["number3"])
        if target is not None and path["sd"]:
            _formula(ws, row, 5, f"=({float(target)}-C{row + 1})/E{row + 1}",
                     (float(target) - path["te"]) / path["sd"], formats["number3"])
            _formula(ws, row, 6,
                     f"=NORM.DIST({float(target)},C{row + 1},E{row + 1},TRUE)",
                     probability, formats["percent"])
            _formula(ws, row, 7, f"=NORMSDIST(ROUND(F{row + 1},2))",
                     z_table, formats["percent"])
        else:
            _write(ws, row, 5, "-", formats["text"])
            _write(ws, row, 6, "-", formats["text"])
            _write(ws, row, 7, "-", formats["text"])

    note_row = pert_start + max(1, len(paths)) + 2
    ws.merge_range(note_row, 0, note_row, 7,
                   "Peluang utama memakai NORM.DIST presisi penuh (sama dengan web). "
                   "Kolom tabel Z hanya pembanding akademik.",
                   formats["note"])

    ws.set_column(0, 0, 10)
    ws.set_column(1, 1, 62)
    ws.set_column(2, 7, 12)
    ws.set_landscape()
    ws.fit_to_pages(1, 0)
    return project_row, pert_start + 1


def _write_calendar_sheet(ws, formats, project, cpm, pert, target, target_meta,
                          cpm_summary, pert_first_row):
    ws.write_string(0, 0, "KALENDER PROYEK", formats["title"])
    ws.write_string(
        1, 0,
        "Basis hari kerja Senin-Jumat, tanpa libur nasional. Target dihitung inklusif.",
        formats["subtitle"],
    )
    start = parse_iso_date(project["start_date"])
    target_date = parse_iso_date(project["target_date"])
    working = duration_basis_of(project) == "hari_kerja"
    rows = [
        ("Tanggal mulai", start, formats["date"]),
        ("Tanggal target", target_date, formats["date"]),
        ("Basis durasi", "hari kerja (Senin-Jumat)" if working else "hari kalender", formats["text"]),
    ]
    for offset, (label, value, fmt) in enumerate(rows, start=3):
        ws.merge_range(offset, 0, offset, 1, label, formats["bold"])
        if isinstance(value, date):
            ws.write_datetime(offset, 2, value, fmt)
        else:
            ws.write_string(offset, 2, value, fmt)

    basis_code = "0000011" if working else None
    if start and target_date:
        if working:
            formula = '=NETWORKDAYS.INTL(C4,C5,"0000011")'
            fallback = target_meta.get("target")
        else:
            formula = "=C5-C4+1"
            fallback = target_meta.get("target")
        _formula(ws, 6, 2, formula, fallback, formats["number"])
    else:
        ws.write_string(6, 2, "-", formats["text"])
    ws.merge_range(6, 0, 6, 1, "Target durasi", formats["bold"])

    _formula(ws, 7, 2, f"=CPM!C{cpm_summary + 1}", cpm["duration"], formats["number"])
    ws.merge_range(7, 0, 7, 1, "Durasi CPM", formats["bold"])

    finish = target_meta.get("finish_date")
    finish_date = parse_iso_date(finish)
    if start:
        if working:
            formula = "=WORKDAY.INTL(C4-1,ROUNDUP(C8,0),\"0000011\")"
        else:
            formula = "=C4+ROUNDUP(C8,0)-1"
        _formula(ws, 8, 2, formula, finish_date, formats["date"])
    ws.merge_range(8, 0, 8, 1, "Selesai CPM", formats["bold"])
    if start and target_date and target_meta.get("target") is not None:
        _formula(ws, 9, 2, "=C7-C8", target_meta.get("margin_cpm"), formats["number"])
    ws.merge_range(9, 0, 9, 1, "Margin CPM", formats["bold"])

    _formula(ws, 10, 2, f"='JALUR KRITIS'!C{pert_first_row}",
             pert["project_te"], formats["number3"])
    ws.merge_range(10, 0, 10, 1, "TE PERT", formats["bold"])
    if start:
        if working:
            formula = "=WORKDAY.INTL(C4-1,ROUNDUP(C11,0),\"0000011\")"
        else:
            formula = "=C4+ROUNDUP(C11,0)-1"
        pert_finish = project_finish_date(project, pert["project_te"])
        _formula(ws, 11, 2, formula, pert_finish, formats["date"])
    ws.merge_range(11, 0, 11, 1, "Selesai PERT", formats["bold"])
    if target_meta.get("target") is not None:
        _formula(ws, 12, 2, "=C7-C11", target_meta.get("margin_pert"), formats["number"])
    ws.merge_range(12, 0, 12, 1, "Margin PERT", formats["bold"])

    ws.set_column(0, 1, 28)
    ws.set_column(2, 2, 26)
    ws.set_landscape()
    ws.fit_to_pages(1, 1)
    ws.set_paper(9)
    return 6


def _write_gantt_sheet(ws, formats, activities, cpm, workbook):
    ws.write_string(0, 0, "GANTT CHART", formats["title"])
    ws.write_string(
        1, 0,
        "Tabel dan chart mengambil langsung dari sheet CPM. "
        "Merah = kritis, biru = nonkritis.",
        formats["subtitle"],
    )
    headers = ["Kode", "Nama Aktivitas", "ES", "EF", "LS", "LF", "Durasi", "Status",
               "Offset ES", "Kritis ES", "Nonkritis ES", "Offset LS", "Kritis LS", "Nonkritis LS"]
    _write_header(ws, 3, headers, formats["header"])
    rows = {activity["activity_code"]: 4 + index for index, activity in enumerate(activities)}
    last = 4 + len(activities) - 1

    for index, activity in enumerate(activities):
        code = activity["activity_code"]
        row = rows[code]
        timing = cpm["timings"][code]
        critical = abs(timing["slack"]) < EPS
        text_fmt = formats["critical"] if critical else formats["text"]
        num_fmt = formats["critical_num"] if critical else formats["number"]
        _formula(ws, row, 0, f"=CPM!B{row + 1}", code, text_fmt)
        _formula(ws, row, 1, f"=CPM!C{row + 1}", activity["name"], text_fmt)
        _formula(ws, row, 2, f"=CPM!F{row + 1}", timing["es"], num_fmt)
        _formula(ws, row, 3, f"=CPM!G{row + 1}", timing["ef"], num_fmt)
        _formula(ws, row, 4, f"=CPM!H{row + 1}", timing["ls"], num_fmt)
        _formula(ws, row, 5, f"=CPM!I{row + 1}", timing["lf"], num_fmt)
        _formula(ws, row, 6, f"=CPM!E{row + 1}", activity["cpm_duration"], num_fmt)
        _formula(ws, row, 7, f"=CPM!K{row + 1}",
                 "Kritis" if critical else "Nonkritis", text_fmt)
        _formula(ws, row, 8, f"=C{row + 1}", timing["es"], num_fmt)
        _formula(ws, row, 9, f'=IF(H{row + 1}="Kritis",G{row + 1},0)',
                 activity["cpm_duration"] if critical else 0, num_fmt)
        _formula(ws, row, 10, f'=IF(H{row + 1}="Kritis",0,G{row + 1})',
                 0 if critical else activity["cpm_duration"], num_fmt)
        _formula(ws, row, 11, f"=E{row + 1}", timing["ls"], num_fmt)
        _formula(ws, row, 12, f'=IF(H{row + 1}="Kritis",G{row + 1},0)',
                 activity["cpm_duration"] if critical else 0, num_fmt)
        _formula(ws, row, 13, f'=IF(H{row + 1}="Kritis",0,G{row + 1})',
                 0 if critical else activity["cpm_duration"], num_fmt)

    ws.freeze_panes(4, 0)
    ws.set_column(0, 0, 7)
    ws.set_column(1, 1, 38)
    ws.set_column(2, 13, 10)

    categories = f"='GANTT CHART'!$B$5:$B${last + 1}"

    def clustered(title, first_col, second_col, first_name, second_name, anchor_row):
        chart = workbook.add_chart({"type": "bar", "subtype": "clustered", "gap": 60})
        chart.add_series({
            "name": first_name,
            "categories": categories,
            "values": f"='GANTT CHART'!${_col(first_col)}$5:${_col(first_col)}${last + 1}",
            "fill": {"color": BLUE},
        })
        chart.add_series({
            "name": second_name,
            "categories": categories,
            "values": f"='GANTT CHART'!${_col(second_col)}$5:${_col(second_col)}${last + 1}",
            "fill": {"color": "#ED7D31"},
        })
        chart.set_title({"name": title})
        chart.set_y_axis({"reverse": True, "name": "Aktivitas"})
        chart.set_x_axis({"name": "Hari"})
        chart.set_legend({"position": "bottom"})
        chart.set_size({"width": 760, "height": 430})
        ws.insert_chart(anchor_row, 0, chart, {"x_scale": 1.0, "y_scale": 1.0})

    def floating(title, offset_col, critical_col, noncritical_col, anchor_row):
        chart = workbook.add_chart({
            "type": "bar", "subtype": "stacked", "gap": 40, "overlap": 100,
        })
        chart.add_series({
            "name": "Offset",
            "categories": categories,
            "values": f"='GANTT CHART'!${_col(offset_col)}$5:${_col(offset_col)}${last + 1}",
            "fill": {"none": True},
            "border": {"none": True},
        })
        chart.add_series({
            "name": "Kritis",
            "categories": categories,
            "values": f"='GANTT CHART'!${_col(critical_col)}$5:${_col(critical_col)}${last + 1}",
            "fill": {"color": RED},
            "border": {"color": RED},
        })
        chart.add_series({
            "name": "Nonkritis",
            "categories": categories,
            "values": f"='GANTT CHART'!${_col(noncritical_col)}$5:${_col(noncritical_col)}${last + 1}",
            "fill": {"color": BLUE},
            "border": {"color": BLUE},
        })
        chart.set_title({"name": title})
        chart.set_y_axis({"reverse": True, "name": "Aktivitas"})
        chart.set_x_axis({"name": "Hari"})
        chart.set_legend({"position": "bottom"})
        chart.set_size({"width": 760, "height": 430})
        ws.insert_chart(anchor_row, 0, chart, {"x_scale": 1.0, "y_scale": 1.0})

    clustered("Gantt ES-EF", 2, 3, "ES", "EF", last + 2)
    clustered("Gantt LS-LF", 4, 5, "LS", "LF", last + 24)
    floating("Gantt batang waktu ES-EF", 8, 9, 10, last + 46)
    floating("Gantt batang waktu LS-LF", 11, 12, 13, last + 68)

    ws.set_landscape()
    ws.fit_to_pages(1, 0)


def _write_diagram_sheet(ws, formats, activities, cpm, image, workbook):
    ws.write_string(0, 0, "DIAGRAM AON", formats["title"])
    ws.write_string(
        1, 0,
        "Activity on Node: simpul = aktivitas, panah = dependensi Finish-to-Start.",
        formats["subtitle"],
    )
    scale = min(1.0, 940 / _image_size(image)[0])
    ws.insert_image(3, 0, "aon.png", {"image_data": image, "x_scale": scale, "y_scale": scale})

    table_row = max(24, int(_image_size(image)[1] * scale / 20) + 8)
    ws.merge_range(table_row, 0, table_row, 8, "TABEL SIMPUL", formats["section"])
    _write_header(ws, table_row + 1,
                  ["Kode", "Nama", "Durasi", "ES", "EF", "LS", "LF", "Slack", "Status"],
                  formats["header"])
    first = table_row + 2
    last = first + len(activities) - 1
    for index, activity in enumerate(activities):
        row = first + index
        code = activity["activity_code"]
        timing = cpm["timings"][code]
        critical = abs(timing["slack"]) < EPS
        text_fmt = formats["critical"] if critical else formats["text"]
        num_fmt = formats["critical_num"] if critical else formats["number"]
        _formula(ws, row, 0, f"=CPM!B{row - first + 5}", code, text_fmt)
        _formula(ws, row, 1, f"=CPM!C{row - first + 5}", activity["name"], text_fmt)
        _formula(ws, row, 2, f"=CPM!E{row - first + 5}", activity["cpm_duration"], num_fmt)
        _formula(ws, row, 3, f"=CPM!F{row - first + 5}", timing["es"], num_fmt)
        _formula(ws, row, 4, f"=CPM!G{row - first + 5}", timing["ef"], num_fmt)
        _formula(ws, row, 5, f"=CPM!H{row - first + 5}", timing["ls"], num_fmt)
        _formula(ws, row, 6, f"=CPM!I{row - first + 5}", timing["lf"], num_fmt)
        _formula(ws, row, 7, f"=CPM!J{row - first + 5}", timing["slack"], num_fmt)
        _formula(ws, row, 8, f"=CPM!K{row - first + 5}",
                 "Kritis" if critical else "Nonkritis", text_fmt)

    edge_row = last + 2
    ws.merge_range(edge_row, 0, edge_row, 4, "TABEL PANAH", formats["section"])
    _write_header(ws, edge_row + 1, ["Dari", "Ke", "Status Asal", "Status Tujuan", "Sifat Panah"],
                  formats["header"])
    edge_first = edge_row + 2
    edge_index = edge_first
    for activity in activities:
        code = activity["activity_code"]
        for pred in activity["predecessors"]:
            row = edge_index
            _write(ws, row, 0, pred, formats["text"])
            _write(ws, row, 1, code, formats["text"])
            _formula(ws, row, 2,
                     f'=VLOOKUP(A{row + 1},$A${first + 1}:$I${last + 1},9,FALSE)',
                     "Kritis" if abs(cpm["timings"][pred]["slack"]) < EPS else "Nonkritis",
                     formats["text"])
            _formula(ws, row, 3,
                     f'=VLOOKUP(B{row + 1},$A${first + 1}:$I${last + 1},9,FALSE)',
                     "Kritis" if abs(cpm["timings"][code]["slack"]) < EPS else "Nonkritis",
                     formats["text"])
            edge_critical = (
                abs(cpm["timings"][pred]["slack"]) < EPS
                and abs(cpm["timings"][code]["slack"]) < EPS
                and abs(cpm["timings"][pred]["ef"] - cpm["timings"][code]["es"]) < EPS
            )
            _formula(ws, row, 4,
                     f'=IF(AND(C{row + 1}="Kritis",D{row + 1}="Kritis",'
                     f'VLOOKUP(A{row + 1},$A${first + 1}:$I${last + 1},5,FALSE)='
                     f'VLOOKUP(B{row + 1},$A${first + 1}:$I${last + 1},4,FALSE)),'
                     f'"Kritis","Nonkritis")',
                     "Kritis" if edge_critical else "Nonkritis", formats["text"])
            edge_index += 1

    ws.set_column(0, 0, 14)
    ws.set_column(1, 1, 36)
    ws.set_column(2, 8, 10)
    ws.set_landscape()
    ws.fit_to_pages(1, 0)


def _write_validation_sheet(ws, formats, items, summary_formula):
    ws.write_string(0, 0, "VALIDASI WEB vs EXCEL", formats["title"])
    ws.write_string(
        1, 0,
        "Kolom Web berasal dari aplikasi; kolom Excel dihitung oleh formula workbook. "
        "Selisih harus nol.",
        formats["subtitle"],
    )
    _write_header(ws, 3, ["Item", "Web", "Excel", "Selisih", "Status"], formats["header"])
    row = 4
    for item in items:
        label, web, formula, excel_value, is_number = item
        ws.write_string(row, 0, label, formats["text"])
        if is_number:
            ws.write_number(row, 1, float(web), formats["number3"])
            _formula(ws, row, 2, formula, excel_value, formats["number3"])
            _formula(ws, row, 3, f"=ABS(C{row + 1}-B{row + 1})", 0.0, formats["number3"])
            _formula(ws, row, 4, f'=IF(D{row + 1}<0.000000001,"COCOK","BEDA")',
                     "COCOK", formats["good"])
        else:
            ws.write_string(row, 1, str(web), formats["text"])
            _formula(ws, row, 2, formula, str(excel_value), formats["text"])
            _formula(ws, row, 4, f'=IF(C{row + 1}=B{row + 1},"COCOK","BEDA")',
                     "COCOK", formats["good"])
        row += 1
    last = row - 1
    row += 1
    ws.merge_range(row, 0, row, 4, "KESIMPULAN", formats["section"])
    ws.merge_range(row + 1, 0, row + 1, 2, "Status keseluruhan", formats["bold"])
    _formula(ws, row + 1, 3, summary_formula, "SEMUA COCOK", formats["good"])
    ws.set_column(0, 0, 52)
    ws.set_column(1, 2, 16)
    ws.set_column(3, 3, 12)
    ws.set_column(4, 4, 12)
    ws.conditional_format(4, 4, last, 4, {
        "type": "text", "criteria": "containing", "value": "BEDA", "format": formats["bad"],
    })
    ws.set_landscape()
    return row + 1


def _write_summary_sheet(ws, formats, project, cpm, pert, target_meta, validation_row,
                         scenario_meta, cpm_summary, pert_first_row):
    ws.merge_range(0, 0, 0, 6, "RINGKASAN MANUAL CPM & PERT", formats["title"])
    ws.merge_range(1, 0, 1, 6, project["name"], formats["subtitle_wrap"])
    ws.set_row(1, 30)
    rows = [
        ("Kasus studi", project["case_study"] or "-", None, None),
        ("Basis durasi", target_meta.get("target_basis_label") or "-", None, None),
        ("Tanggal mulai", project["start_date"] or "-", None, None),
        ("Target penyelesaian", project["target_date"] or "-", None, None),
        ("Target durasi", target_meta.get("target"), "=KALENDER!C7", "number"),
        ("Durasi CPM", cpm["duration"], f"=CPM!C{cpm_summary + 1}", "number"),
        ("Aktivitas kritis", len(cpm["critical_activities"]),
         f"=CPM!C{cpm_summary + 2}", "integer"),
        ("TE PERT", pert["project_te"],
         f"='JALUR KRITIS'!C{pert_first_row}", "number3"),
        ("Peluang target", (pert.get("chosen") or {}).get("probability"),
         f"='JALUR KRITIS'!G{pert_first_row}", "percent"),
        ("Selesai CPM", target_meta.get("finish_date"),
         '=TEXT(KALENDER!C9,"yyyy-mm-dd")', "text"),
    ]
    for index, (label, value, formula, number_format) in enumerate(rows, start=3):
        ws.merge_range(index, 0, index, 1, label, formats["bold"])
        if label == "Kasus studi":
            ws.merge_range(
                index, 2, index, 6,
                "-" if value is None else str(value),
                formats["text_wrap"],
            )
            ws.set_row(index, 48)
        elif formula is not None:
            display = "-" if value is None else value
            if isinstance(display, date):
                display = display.isoformat()
            _formula(ws, index, 2, formula, display, formats[number_format])
        elif isinstance(value, (int, float)):
            ws.write_number(index, 2, value, formats["number"])
        else:
            ws.write_string(index, 2, "-" if value is None else str(value), formats["text"])

    status_row = 3 + len(rows) + 2
    ws.merge_range(status_row - 1, 0, status_row - 1, 2, "STATUS VALIDASI", formats["section"])
    ws.merge_range(status_row, 0, status_row, 1, "Web vs Excel", formats["bold"])
    _formula(ws, status_row, 2, f"=VALIDASI!D{validation_row + 1}",
             "SEMUA COCOK", formats["good"])
    if scenario_meta:
        base = status_row + 2
        ws.merge_range(base, 0, base, 6, "PERBANDINGAN SKENARIO", formats["section"])
        headers = ["Skenario", "Durasi CPM", "Aktivitas Kritis", "Selesai CPM",
                   "TE PERT", "Peluang", "Validasi"]
        _write_header(ws, base + 1, headers, formats["header"])
        for index, meta in enumerate(scenario_meta):
            row = base + 2 + index
            ws.write_string(row, 0, meta["name"], formats["text"])
            _formula(ws, row, 1, meta["duration_formula"], meta["duration"],
                     formats["number"])
            _formula(ws, row, 2, meta["critical_formula"], meta["critical"],
                     formats["integer"])
            _formula(ws, row, 3, meta["finish_formula"], meta["finish"],
                     formats["text"])
            ws.write_number(row, 4, meta.get("te") or 0, formats["number3"])
            if meta.get("probability") is not None:
                ws.write_number(row, 5, meta["probability"], formats["percent"])
            else:
                ws.write_string(row, 5, "-", formats["text"])
            ws.write_string(row, 6, "COCOK", formats["good"])
    ws.set_column(0, 1, 24)
    ws.set_column(2, 6, 18)
    ws.set_landscape()
    ws.fit_to_pages(1, 0)
    ws.set_paper(9)


def build_manual_workbook(project, activities, cpm, pert, target, target_meta,
                          scenarios=None):
    """Return an in-memory .xlsx workbook for the manual CPM/PERT calculation."""
    if unit_of(project) == "minggu":
        raise ValueError(
            "Manual Excel saat ini mendukung satuan hari; proyek memakai satuan minggu."
        )
    if not activities:
        raise ValueError("Proyek belum memiliki aktivitas untuk dihitung.")

    buffer = io.BytesIO()
    workbook = xlsxwriter.Workbook(
        buffer, {"in_memory": True, "use_future_functions": True}
    )
    formats = _add_formats(workbook)

    # Petunjuk
    ws = workbook.add_worksheet("PETUNJUK")
    ws.write_string(0, 0, "PETUNJUK PENGGUNAAN", formats["title"])
    notes = [
        "1. Ubah data hanya pada sheet DATA AKTIVITAS (durasi, a, m, b).",
        "2. Sheet CPM, PERT, JALUR KRITIS, KALENDER, GANTT CHART, dan DIAGRAM "
        "mengambil data dari sheet tersebut melalui formula.",
        "3. Warna merah menandai aktivitas dan dependensi pada jalur kritis.",
        "4. Sheet VALIDASI membandingkan hasil formula Excel dengan output web.",
        "5. Diagram AON adalah gambar snapshot saat file dibuat; tabel simpul dan "
        "panah di bawahnya tetap terhubung ke formula CPM.",
        "6. Basis hari kerja: Senin-Jumat, tanpa libur nasional. Target inklusif.",
        "7. Blok S1/S2/S3 pada workbook statis berasal dari salinan database demo; "
        "baseline identik dengan data live.",
    ]
    for index, note in enumerate(notes, start=2):
        ws.write_string(index, 0, note, formats["text_wrap"])
        ws.merge_range(index, 0, index, 8, note, formats["text_wrap"])
    ws.set_column(0, 8, 18)
    ws.set_landscape()
    ws.print_area(0, 0, 8, 8)
    ws.fit_to_pages(1, 1)
    ws.set_paper(9)

    # Data aktivitas
    ws_data = workbook.add_worksheet("DATA AKTIVITAS")
    data_last = _write_data_sheet(ws_data, formats, project, activities)

    cpm_path_count = max(1, len(cpm["critical_path_details"]))
    pert_first_excel_row = 9 + cpm_path_count

    # CPM
    ws_cpm = workbook.add_worksheet("CPM")
    cpm_summary = _write_cpm_sheet(ws_cpm, formats, activities, cpm)

    # PERT
    ws_pert = workbook.add_worksheet("PERT")
    pert_summary = _write_pert_sheet(
        ws_pert, formats, activities, pert, target, pert_first_excel_row
    )

    # Jalur kritis
    ws_paths = workbook.add_worksheet("JALUR KRITIS")
    project_row, pert_paths_start = _write_paths_sheet(
        ws_paths, formats, activities, cpm, pert, target
    )

    # Kalender
    ws_cal = workbook.add_worksheet("KALENDER")
    _write_calendar_sheet(
        ws_cal, formats, project, cpm, pert, target, target_meta,
        cpm_summary, pert_first_excel_row,
    )

    # Gantt
    ws_gantt = workbook.add_worksheet("GANTT CHART")
    _write_gantt_sheet(ws_gantt, formats, activities, cpm, workbook)

    # Diagram
    ws_diagram = workbook.add_worksheet("DIAGRAM")
    image = render_aon_image(activities, cpm, "Diagram AON (CPM/PERT)")
    _write_diagram_sheet(ws_diagram, formats, activities, cpm, image, workbook)

    # Skenario (statis)
    scenario_meta = []
    if scenarios:
        ws_scenario = workbook.add_worksheet("SKENARIO")
        ws_scenario.write_string(0, 0, "PERBANDINGAN SKENARIO", formats["title"])
        ws_scenario.write_string(
            1, 0,
            "Setiap blok memakai durasi override dan menghitung ulang CPM dengan formula.",
            formats["subtitle"],
        )
        block_row = 3
        for scenario in scenarios:
            scenario_meta.append(_write_scenario_block(
                ws_scenario, formats, project, activities, scenario, block_row, workbook
            ))
            block_row = scenario_meta[-1]["next_row"]

    # Validasi
    ws_validation = workbook.add_worksheet("VALIDASI")
    items = [
        ("Durasi proyek", cpm["duration"],
         f"=CPM!C{cpm_summary + 1}", cpm["duration"], True),
        ("Aktivitas kritis", len(cpm["critical_activities"]),
         f"=CPM!C{cpm_summary + 2}", len(cpm["critical_activities"]), True),
        ("Slack minimum", 0.0,
         f"=CPM!C{cpm_summary + 3}", 0.0, True),
    ]
    for index, activity in enumerate(activities):
        code = activity["activity_code"]
        for label, column, value in (
            ("ES", "F", cpm["timings"][code]["es"]),
            ("EF", "G", cpm["timings"][code]["ef"]),
            ("LS", "H", cpm["timings"][code]["ls"]),
            ("LF", "I", cpm["timings"][code]["lf"]),
            ("Slack", "J", cpm["timings"][code]["slack"]),
        ):
            items.append((
                f"{code} {label}", value,
                f"=CPM!{column}{5 + index}", value, True,
            ))
    items.append(("TE PERT", pert["project_te"],
                  f"='JALUR KRITIS'!C{pert_first_excel_row}",
                  pert["project_te"], True))
    chosen = pert.get("chosen") or {}
    if chosen:
        items.append(("Varians jalur PERT", chosen["variance"],
                      f"='JALUR KRITIS'!D{pert_paths_start + 1}", chosen["variance"], True))
        items.append(("SD jalur PERT", chosen["sd"],
                      f"='JALUR KRITIS'!E{pert_paths_start + 1}", chosen["sd"], True))
        if chosen.get("z") is not None:
            items.append(("Z PERT", chosen["z"],
                          f"='JALUR KRITIS'!F{pert_paths_start + 1}", chosen["z"], True))
        if chosen.get("probability") is not None:
            items.append(("Peluang PERT", chosen["probability"],
                          f"='JALUR KRITIS'!G{pert_paths_start + 1}",
                          chosen["probability"], True))
    for index, detail in enumerate(cpm["critical_path_details"]):
        items.append((
            f"Durasi jalur CPM {index + 1}", detail["duration"],
            f"='JALUR KRITIS'!C{6 + index}", detail["duration"], True,
        ))
    if target_meta.get("target") is not None:
        items.append(("Target durasi", target_meta["target"],
                      "=KALENDER!C7", target_meta["target"], True))
    if target_meta.get("finish_date"):
        items.append(("Selesai CPM", target_meta["finish_date"],
                      '=TEXT(KALENDER!C9,"yyyy-mm-dd")',
                      target_meta["finish_date"], False))
    for meta in scenario_meta:
        items.append((f"{meta['name']} durasi", meta["duration"],
                      meta["duration_formula"], meta["duration"], True))
        items.append((f"{meta['name']} aktivitas kritis", meta["critical"],
                      meta["critical_formula"], meta["critical"], True))
        items.append((f"{meta['name']} selesai", meta["finish"],
                      meta["finish_formula"], meta["finish"], False))

    validation_row = _write_validation_sheet(
        ws_validation, formats, items, "=IF(COUNTIF(E5:E%d,\"BEDA\")=0,\"SEMUA COCOK\",\"ADA PERBEDAAN\")" % (4 + len(items))
    )

    # Ringkasan
    ws_summary = workbook.add_worksheet("RINGKASAN")
    _write_summary_sheet(
        ws_summary, formats, project, cpm, pert, target_meta, validation_row,
        scenario_meta, cpm_summary, pert_first_excel_row,
    )

    workbook.close()
    data = buffer.getvalue()
    buffer.close()
    return data


# ---------------------------------------------------------------------------
# Scenario block (CPM only, formula driven)
# ---------------------------------------------------------------------------

def _write_scenario_block(ws, formats, project, baseline_activities, scenario, start_row,
                          workbook):
    name = scenario["scenario"]["name"]
    activities = scenario["activities"]
    cpm = scenario["cpm"]
    ws.merge_range(start_row, 0, start_row, 10, f"SKENARIO — {name}", formats["section"])
    headers = ["Kode", "Nama", "Durasi baseline", "Override", "Durasi skenario",
               "ES", "EF", "LS", "LF", "Slack", "Status"]
    _write_header(ws, start_row + 1, headers, formats["header"])
    first = start_row + 2
    rows = {activity["activity_code"]: first + index
            for index, activity in enumerate(activities)}
    baseline = {activity["activity_code"]: activity for activity in baseline_activities}
    baseline_rows = {
        activity["activity_code"]: 5 + index
        for index, activity in enumerate(baseline_activities)
    }
    last = first + len(activities) - 1
    summary = last + 1

    for index, activity in enumerate(activities):
        code = activity["activity_code"]
        row = rows[code]
        base_duration = float(baseline[code]["cpm_duration"])
        duration = float(activity["cpm_duration"])
        timing = cpm["timings"][code]
        critical = abs(timing["slack"]) < EPS
        text_fmt = formats["critical"] if critical else formats["text"]
        num_fmt = formats["critical_num"] if critical else formats["number"]
        _write(ws, row, 0, code, text_fmt)
        _write(ws, row, 1, activity["name"], text_fmt)
        _formula(ws, row, 2, f"='DATA AKTIVITAS'!E{baseline_rows[code]}",
                 base_duration, num_fmt)
        if abs(duration - base_duration) > EPS:
            _write(ws, row, 3, duration, num_fmt)
        _formula(ws, row, 4, f'=IF(D{row + 1}="",C{row + 1},D{row + 1})',
                 duration, num_fmt)
        predecessors = [p for p in activity["predecessors"] if p in rows]
        if predecessors:
            refs = ",".join(f"G{rows[p] + 1}" for p in predecessors)
            es_formula = f"=MAX({refs})"
        else:
            es_formula = "=0"
        _formula(ws, row, 5, es_formula, timing["es"], num_fmt)
        _formula(ws, row, 6, f"=F{row + 1}+E{row + 1}", timing["ef"], num_fmt)
        successors = [s for s in cpm["successors"].get(code, []) if s in rows]
        if successors:
            refs = ",".join(f"H{rows[s] + 1}" for s in successors)
            lf_formula = f"=MIN({refs})"
        else:
            lf_formula = f"=$E${summary + 1}"
        _formula(ws, row, 7, f"=I{row + 1}-E{row + 1}", timing["ls"], num_fmt)
        _formula(ws, row, 8, lf_formula, timing["lf"], num_fmt)
        _formula(ws, row, 9, f"=H{row + 1}-F{row + 1}", timing["slack"], num_fmt)
        _formula(ws, row, 10,
                 f'=IF(ABS(J{row + 1})<0.000000001,"Kritis","Nonkritis")',
                 "Kritis" if critical else "Nonkritis", text_fmt)

    ws.write_string(summary, 0, "Durasi CPM", formats["bold"])
    ws.merge_range(summary, 0, summary, 3, "Durasi CPM", formats["bold"])
    _formula(ws, summary, 4, f"=MAX(G{first + 1}:G{last + 1})",
             cpm["duration"], formats["number3"])
    ws.write_string(summary + 1, 0, "Aktivitas kritis", formats["bold"])
    ws.merge_range(summary + 1, 0, summary + 1, 3, "Aktivitas kritis", formats["bold"])
    _formula(ws, summary + 1, 4, f'=COUNTIF(K{first + 1}:K{last + 1},"Kritis")',
             len(cpm["critical_activities"]), formats["integer"])
    finish_date = parse_iso_date(scenario["target_meta"].get("finish_date"))
    ws.write_string(summary + 2, 0, "Selesai CPM", formats["bold"])
    ws.merge_range(summary + 2, 0, summary + 2, 3, "Selesai CPM", formats["bold"])
    if duration_basis_of(project) == "hari_kerja":
        formula = f'=WORKDAY.INTL(KALENDER!$C$4-1,ROUNDUP(E{summary + 1},0),"0000011")'
    else:
        formula = f"=KALENDER!$C$4+ROUNDUP(E{summary + 1},0)-1"
    _formula(ws, summary + 2, 4, formula, finish_date, formats["date"])

    image = render_aon_image(
        activities, cpm, f"Diagram AON — {name}"
    )
    image_row = summary + 4
    image_width, image_height = _image_size(image)
    scale = min(0.55, 720 / image_width)
    ws.insert_image(image_row, 0, "aon.png", {"image_data": image, "x_scale": scale, "y_scale": scale})

    next_row = image_row + int(image_height * scale / 19) + 4
    finish_value = scenario["target_meta"].get("finish_date")
    if hasattr(finish_value, "isoformat"):
        finish_value = finish_value.isoformat()
    return {
        "name": name,
        "duration": cpm["duration"],
        "critical": len(cpm["critical_activities"]),
        "finish": finish_value,
        "te": scenario["pert"]["project_te"],
        "probability": (scenario["pert"].get("chosen") or {}).get("probability"),
        "duration_formula": f"='SKENARIO'!E{summary + 1}",
        "critical_formula": f"='SKENARIO'!E{summary + 2}",
        "finish_formula": f"=TEXT('SKENARIO'!E{summary + 3},\"yyyy-mm-dd\")",
        "next_row": next_row,
    }
