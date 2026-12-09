NODE_RADIUS = 34.0
COLUMN_GAP = 200.0
ROW_GAP = 110.0
EDGE_GAP = 3.0
PADDING = NODE_RADIUS + 40.0
MIN_WIDTH = 760
MIN_HEIGHT = 230


def _edge_curve(x1, y1, x2, y2):
    """Kurva bezier dari tepi kanan simpul sumber ke tepi kiri simpul tujuan."""
    span = max(x2 - x1, 0.0)
    control = min(max(span * 0.4, 20.0), 80.0)
    return {
        "x1": x1, "y1": y1,
        "c1x": x1 + control, "c1y": y1,
        "c2x": x2 - control, "c2y": y2,
        "x2": x2, "y2": y2,
    }


def network_layout(activities, cpm_result, compact=False):
    """Susun simpul Activity-on-Node berlapis kiri→kanan sesuai level dependensi.

    Setiap aktivitas digambar sebagai lingkaran berukuran sama. Kolom mengikuti
    level topologis (kolom 0 = aktivitas tanpa predecessor), sedangkan baris di
    dalam kolom dipusatkan secara vertikal. Panah berupa kurva dari tepi kanan
    lingkaran sumber ke tepi kiri lingkaran tujuan sehingga tidak menembus node.
    """
    radius = 40.0 if compact else NODE_RADIUS
    column_gap = 140.0 if compact else COLUMN_GAP
    row_gap = 120.0 if compact else ROW_GAP
    padding = radius + 26.0 if compact else PADDING
    min_width = 960 if compact else MIN_WIDTH
    min_height = 420 if compact else MIN_HEIGHT

    by_id = {str(a["id"]): a for a in activities}
    order = [k for k in cpm_result["order"] if k in by_id]
    n = len(order)

    if n == 0:
        return {"width": min_width, "height": min_height, "nodes": [], "edges": [],
                "node_radius": radius}

    if n == 1:
        key = order[0]
        node = {
            "id": key, "name": by_id[key]["name"],
            "x": min_width / 2, "y": min_height / 2,
            "critical": key in cpm_result["critical_activities"],
            "es": cpm_result["timings"][key]["es"],
            "ef": cpm_result["timings"][key]["ef"],
            "duration": by_id[key]["cpm_duration"],
        }
        return {"width": min_width, "height": min_height, "nodes": [node], "edges": [],
                "node_radius": radius}

    preds = {}
    for key in order:
        preds[key] = [str(p) for p in by_id[key].get("predecessors", [])
                      if str(p) in by_id]

    levels = {}
    for key in order:
        levels[key] = max((levels[p] + 1 for p in preds[key]), default=0)

    columns = {}
    for key in order:
        columns.setdefault(levels[key], []).append(key)

    max_level = max(columns, default=0)
    max_count = max((len(items) for items in columns.values()), default=1)
    width = max(min_width, int(round(2 * padding + max_level * column_gap)))
    height = max(min_height, int(round(2 * padding + (max_count - 1) * row_gap)))

    positions = {}
    for level, items in columns.items():
        start_y = (height - (len(items) - 1) * row_gap) / 2
        for index, key in enumerate(items):
            positions[key] = (padding + level * column_gap,
                              start_y + index * row_gap)

    edges = []
    for key in order:
        for pred in preds[key]:
            sx = positions[pred][0] + radius + EDGE_GAP
            sy = positions[pred][1]
            ex = positions[key][0] - radius - EDGE_GAP
            ey = positions[key][1]
            edge = _edge_curve(sx, sy, ex, ey)
            edge["critical"] = (
                pred in cpm_result["critical_activities"]
                and key in cpm_result["critical_activities"]
                and abs(cpm_result["timings"][pred]["ef"] - cpm_result["timings"][key]["es"]) < 1e-9
            )
            edges.append(edge)

    nodes = []
    for key in order:
        x, y = positions[key]
        nodes.append({
            "id": key, "name": by_id[key]["name"], "x": x, "y": y,
            "critical": key in cpm_result["critical_activities"],
            "es": cpm_result["timings"][key]["es"],
            "ef": cpm_result["timings"][key]["ef"],
            "duration": by_id[key]["cpm_duration"],
        })

    return {"width": width, "height": height, "nodes": nodes, "edges": edges,
            "node_radius": radius}
