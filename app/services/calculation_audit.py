"""Build human-readable, data-derived CPM and PERT calculation traces."""

import math

from .pert import analyze_pert, normal_cdf


def _number(value, places=6):
    value = float(value)
    if abs(value) < 0.5 * 10 ** (-places):
        value = 0.0
    return f"{value:.{places}f}".rstrip("0").rstrip(".") or "0"


def build_cpm_audit(activities, cpm_result):
    """Return forward/backward substitutions for each activity in graph order."""
    by_code = {str(a.get("activity_code", a["id"])): a for a in activities}
    timings = cpm_result["timings"]
    successors = cpm_result.get("successors", {})
    rows = []

    for code in cpm_result.get("order", []):
        activity = by_code[code]
        timing = timings[code]
        duration = float(activity["cpm_duration"])
        predecessors = [str(p) for p in activity.get("predecessors", [])]
        following = successors.get(code, [])

        if predecessors:
            ef_terms = [
                f"EF({pred})={_number(timings[pred]['ef'])}"
                for pred in predecessors
            ]
            es_formula = (
                f"ES({code}) = max({', '.join(ef_terms)}) "
                f"= {_number(timing['es'])}"
            )
        else:
            es_formula = f"ES({code}) = 0 (tidak memiliki predecessor)"

        ef_formula = (
            f"EF({code}) = ES({code}) + durasi "
            f"= {_number(timing['es'])} + {_number(duration)} "
            f"= {_number(timing['ef'])}"
        )

        if following:
            ls_terms = [
                f"LS({successor})={_number(timings[successor]['ls'])}"
                for successor in following
            ]
            lf_formula = (
                f"LF({code}) = min({', '.join(ls_terms)}) "
                f"= {_number(timing['lf'])}"
            )
        else:
            lf_formula = (
                f"LF({code}) = durasi proyek "
                f"= {_number(cpm_result['duration'])} (aktivitas terminal)"
            )

        ls_formula = (
            f"LS({code}) = LF({code}) - durasi "
            f"= {_number(timing['lf'])} - {_number(duration)} "
            f"= {_number(timing['ls'])}"
        )
        slack_formula = (
            f"Slack({code}) = LS({code}) - ES({code}) "
            f"= {_number(timing['ls'])} - {_number(timing['es'])} "
            f"= {_number(timing['slack'])}"
        )
        rows.append({
            "code": code,
            "name": activity["name"],
            "duration": duration,
            "predecessors": predecessors,
            "successors": following,
            "es": timing["es"],
            "ef": timing["ef"],
            "ls": timing["ls"],
            "lf": timing["lf"],
            "slack": timing["slack"],
            "critical": abs(timing["slack"]) < 1e-9,
            "forward_es_formula": es_formula,
            "forward_ef_formula": ef_formula,
            "backward_lf_formula": lf_formula,
            "backward_ls_formula": ls_formula,
            "slack_formula": slack_formula,
        })

    return rows


def build_pert_audit(activities, cpm_result, target=34, selected_path=0):
    """Return per-activity substitutions and path-level PERT aggregation."""
    by_code = {str(a.get("activity_code", a["id"])): a for a in activities}
    pert = analyze_pert(activities, cpm_result, target, selected_path)
    rows = []
    for code in cpm_result.get("order", []):
        activity = by_code[code]
        a = float(activity["optimistic_a"])
        m = float(activity["most_likely_m"])
        b = float(activity["pessimistic_b"])
        estimate = pert["estimates"][code]
        te_formula = (
            f"TE({code}) = ({_number(a)} + 4×{_number(m)} + {_number(b)}) / 6 "
            f"= {_number(estimate['te'])}"
        )
        variance_formula = (
            f"Var({code}) = (({_number(b)} - {_number(a)}) / 6)² "
            f"= {_number(estimate['variance'])}"
        )
        rows.append({
            "code": code,
            "name": activity["name"],
            "a": a,
            "m": m,
            "b": b,
            "te": estimate["te"],
            "variance": estimate["variance"],
            "sd": estimate["sd"],
            "te_formula": te_formula,
            "variance_formula": variance_formula,
        })

    path_audits = []
    for index, path in enumerate(pert["paths"]):
        te_terms = [pert["estimates"][code]["te"] for code in path["activities"]]
        variance_terms = [
            pert["estimates"][code]["variance"] for code in path["activities"]
        ]
        te_expression = " + ".join(
            f"TE({code})={_number(value)}"
            for code, value in zip(path["activities"], te_terms)
        )
        variance_expression = " + ".join(
            f"Var({code})={_number(value)}"
            for code, value in zip(path["activities"], variance_terms)
        )
        te_sum = sum(te_terms)
        variance_sum = sum(variance_terms)
        sd = math.sqrt(variance_sum)
        path_target = float(target) if target is not None else None
        if path_target is None:
            z_score = probability = None
            z_formula = probability_formula = None
        elif sd == 0:
            z_score = None
            probability = 1.0 if path_target >= te_sum else 0.0
            z_formula = "Z tidak terdefinisi karena SD = 0"
            probability_formula = (
                f"P(T≤{_number(path_target)}) = "
                f"{_number(probability * 100, 2)}% (SD = 0)"
            )
        else:
            z_score = (path_target - te_sum) / sd
            probability = normal_cdf(z_score)
            z_formula = (
                f"Z = ({_number(path_target)} - {_number(te_sum)}) / "
                f"{_number(sd)} = {_number(z_score)}"
            )
            probability_formula = (
                f"P(T≤{_number(path_target)}) = Φ({_number(z_score)}) "
                f"= {_number(probability * 100, 2)}%"
            )
        path_audits.append({
            "index": index,
            "activities": path["activities"],
            "te_expression": te_expression,
            "te": te_sum,
            "variance_expression": variance_expression,
            "variance": variance_sum,
            "sd": sd,
            "sd_formula": f"SD = √{_number(variance_sum)} = {_number(sd)}",
            "target": path_target,
            "z": z_score,
            "z_formula": z_formula,
            "probability": probability,
            "probability_formula": probability_formula,
        })

    selected = min(selected_path, len(path_audits) - 1) if path_audits else None
    return {
        "activity_rows": rows,
        "paths": path_audits,
        "selected_path": selected,
        "selected": path_audits[selected] if selected is not None else None,
        "multiple_critical_paths": len(path_audits) > 1,
        "target": target,
        "raw": pert,
    }
