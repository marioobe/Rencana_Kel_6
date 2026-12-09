from .graph_validation import topological_order


def analyze_cpm(activities):
    """Return CPM timings, all critical paths, graph links and topological order."""
    if not activities:
        return {
            "duration": 0, "timings": {}, "critical_activities": [],
            "critical_paths": [], "critical_path_details": [],
            "all_paths_match_project": False,
            "successors": {}, "order": [],
        }

    by_id = {str(a["id"]): a for a in activities}
    order = topological_order(activities)
    predecessors = {key: [str(p) for p in by_id[key].get("predecessors", [])] for key in by_id}
    successors = {key: [] for key in by_id}
    for key, preds in predecessors.items():
        for pred in preds:
            successors[pred].append(key)

    timings = {}
    for key in order:
        duration = float(by_id[key]["cpm_duration"])
        es = max((timings[p]["ef"] for p in predecessors[key]), default=0.0)
        timings[key] = {"es": es, "ef": es + duration}

    terminals = [key for key in order if not successors[key]]
    project_duration = max((timings[key]["ef"] for key in terminals), default=0.0)
    for key in reversed(order):
        duration = float(by_id[key]["cpm_duration"])
        lf = min((timings[s]["ls"] for s in successors[key]), default=project_duration)
        ls = lf - duration
        slack = ls - timings[key]["es"]
        timings[key].update({"ls": ls, "lf": lf, "slack": 0.0 if abs(slack) < 1e-9 else slack})

    critical = {key for key, values in timings.items() if abs(values["slack"]) < 1e-9}
    critical_paths = []

    def walk(node, path):
        following = [
            succ for succ in successors[node]
            if succ in critical and abs(timings[node]["ef"] - timings[succ]["es"]) < 1e-9
        ]
        if not following:
            if node in terminals and abs(timings[node]["ef"] - project_duration) < 1e-9:
                critical_paths.append(path)
            return
        for succ in following:
            walk(succ, path + [succ])

    starts = [
        key for key in order
        if key in critical and not any(
            pred in critical and abs(timings[pred]["ef"] - timings[key]["es"]) < 1e-9
            for pred in predecessors[key]
        )
    ]
    for start in starts:
        walk(start, [start])

    critical_path_details = []
    for path in critical_paths:
        path_duration = sum(float(by_id[key]["cpm_duration"]) for key in path)
        critical_path_details.append({
            "activities": path,
            "duration": path_duration,
            "matches_project": abs(path_duration - project_duration) < 1e-9,
        })

    return {
        "duration": project_duration,
        "timings": timings,
        "critical_activities": [key for key in order if key in critical],
        "critical_paths": critical_paths,
        "critical_path_details": critical_path_details,
        "all_paths_match_project": all(
            detail["matches_project"] for detail in critical_path_details
        ),
        "successors": successors,
        "order": order,
        "terminals": terminals,
    }
