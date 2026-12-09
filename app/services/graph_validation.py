class GraphValidationError(ValueError):
    pass


def topological_order(activities):
    """Validate predecessor references and return a deterministic DAG ordering."""
    by_id = {str(a["id"]): a for a in activities}
    if len(by_id) != len(activities):
        raise GraphValidationError("ID aktivitas harus unik.")
    indegree = {key: 0 for key in by_id}
    successors = {key: [] for key in by_id}
    for activity in activities:
        code = str(activity["id"])
        for predecessor in activity.get("predecessors", []):
            predecessor = str(predecessor)
            if predecessor == code:
                raise GraphValidationError(f"Aktivitas {code} tidak boleh menjadi predecessor dirinya sendiri.")
            if predecessor not in by_id:
                raise GraphValidationError(f"Predecessor {predecessor} pada aktivitas {code} tidak ditemukan.")
            indegree[code] += 1
            successors[predecessor].append(code)

    ready = sorted((key for key, degree in indegree.items() if degree == 0),
                   key=lambda key: (by_id[key].get("sort_order", 0), key))
    order = []
    while ready:
        node = ready.pop(0)
        order.append(node)
        for successor in sorted(successors[node]):
            indegree[successor] -= 1
            if indegree[successor] == 0:
                ready.append(successor)
                ready.sort(key=lambda key: (by_id[key].get("sort_order", 0), key))
    if len(order) != len(by_id):
        cyclic = sorted(key for key, degree in indegree.items() if degree > 0)
        raise GraphValidationError("Dependensi membentuk siklus pada aktivitas: " + ", ".join(cyclic))
    return order


def validate_pert_values(a, m, b):
    if min(a, m, b) < 0:
        raise GraphValidationError("Estimasi durasi tidak boleh negatif.")
    if not a <= m <= b:
        raise GraphValidationError("Estimasi PERT harus memenuhi a ≤ m ≤ b.")
