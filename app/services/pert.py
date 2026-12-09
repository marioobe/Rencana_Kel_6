import math

from .cpm import analyze_cpm


def activity_estimate(a, m, b):
    a, m, b = float(a), float(m), float(b)
    if not all(math.isfinite(value) for value in (a, m, b)) or not 0 <= a <= m <= b:
        raise ValueError("Estimasi PERT harus memenuhi 0 ≤ a ≤ m ≤ b.")
    te = (a + 4 * m + b) / 6
    variance = ((b - a) / 6) ** 2
    return {"te": te, "variance": variance, "sd": math.sqrt(variance)}


def normal_cdf(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def _path_probability(te, sd, target):
    """Normal approximation for one path; never combined across paths."""
    if target is None:
        return {"target": None, "z": None, "probability": None}
    target = float(target)
    if sd == 0:
        return {
            "target": target,
            "z": None,
            "probability": 1.0 if target >= te else 0.0,
        }
    z = (target - te) / sd
    return {"target": target, "z": z, "probability": normal_cdf(z)}


def _path_summaries(paths, estimates):
    summaries = []
    for path in paths:
        te = sum(estimates[key]["te"] for key in path)
        variance = sum(estimates[key]["variance"] for key in path)
        summaries.append({
            "activities": path,
            "te": te,
            "variance": variance,
            "sd": math.sqrt(variance),
        })
    return summaries


def analyze_pert(activities, cpm_result, target=None, selected_path=0):
    """Analyze PERT with critical paths recomputed from expected times (TE).

    CPM uses deterministic durations; PERT uses TE. The two schedules can
    therefore have different critical paths. Both are returned so the UI can
    show the difference instead of silently assuming they are identical.
    """
    estimates = {}
    by_code = {}
    for activity in activities:
        key = str(activity.get("activity_code", activity["id"]))
        by_code[key] = activity
        estimates[key] = activity_estimate(
            activity["optimistic_a"], activity["most_likely_m"], activity["pessimistic_b"]
        )

    cpm_paths = _path_summaries(cpm_result["critical_paths"], estimates)
    for path in cpm_paths:
        path["duration"] = sum(
            float(by_code[key]["cpm_duration"]) for key in path["activities"]
        )

    te_activities = [
        {**activity, "id": key, "cpm_duration": estimates[key]["te"]}
        for key, activity in by_code.items()
    ]
    te_cpm = analyze_cpm(te_activities)
    pert_paths = _path_summaries(te_cpm["critical_paths"], estimates)

    chosen = None
    index = 0
    if pert_paths:
        index = selected_path if 0 <= selected_path < len(pert_paths) else 0
        chosen = {
            **pert_paths[index],
            **_path_probability(
                pert_paths[index]["te"], pert_paths[index]["sd"], target
            ),
        }

    path_probabilities = [
        {**path, **_path_probability(path["te"], path["sd"], target)}
        for path in pert_paths
    ]

    if not pert_paths:
        probability_mode = "none"
        probability_note = "Belum ada jalur kritis PERT untuk dihitung."
    elif len(pert_paths) == 1:
        probability_mode = "single_path"
        probability_note = (
            "Hanya ada satu jalur kritis PERT. Nilai ini adalah peluang "
            "satu-satunya jalur kritis PERT pada jaringan proyek."
        )
    else:
        probability_mode = "per_path"
        probability_note = (
            "Jalur-jalur ini berbagi aktivitas sehingga tidak saling bebas. "
            "Nilai di bawah adalah peluang masing-masing jalur, bukan peluang "
            "penyelesaian seluruh jaringan proyek."
        )

    cpm_set = {tuple(path["activities"]) for path in cpm_paths}
    pert_set = {tuple(path["activities"]) for path in pert_paths}
    return {
        "estimates": estimates,
        "paths": pert_paths,
        "cpm_paths": cpm_paths,
        "chosen": chosen,
        "path_probabilities": path_probabilities,
        "probability_mode": probability_mode,
        "probability_note": probability_note,
        "selected_path": index,
        "multiple_critical_paths": len(pert_paths) > 1,
        "project_te": te_cpm["duration"],
        "te_timings": te_cpm["timings"],
        "critical_paths_match": cpm_set == pert_set,
        "cpm_only_paths": [list(path) for path in cpm_set - pert_set],
        "pert_only_paths": [list(path) for path in pert_set - cpm_set],
        "duration_difference": te_cpm["duration"] - cpm_result["duration"],
    }
