"""Validated dataset signatures and the reference scenarios that belong to them.

Scenario presets are only offered when the stored project matches a known
dataset exactly: same number of activities, same activity codes, and the same
Finish-to-Start dependency edges.  Matching on a single activity code would
silently apply the wrong preset after a user edits a project.
"""

DATASETS = [
    {
        "key": "pompa-surya-21",
        "label": "Pompa surya 21 aktivitas (A–U)",
        "short_label": "21 aktivitas",
        "count": 21,
        "codes": tuple("ABCDEFGHIJKLMNOPQRSTU"),
        "edges": frozenset({
            ("A", "B"), ("A", "C"), ("A", "D"), ("A", "E"),
            ("C", "F"), ("D", "F"), ("B", "G"), ("F", "H"), ("G", "H"),
            ("H", "I"), ("E", "J"), ("H", "J"), ("I", "K"), ("J", "K"),
            ("A", "L"), ("K", "M"), ("L", "M"), ("L", "N"), ("N", "O"),
            ("M", "P"), ("P", "Q"), ("K", "R"), ("O", "R"), ("Q", "S"),
            ("R", "S"), ("S", "T"), ("T", "U"),
        }),
        "presets": [
            {
                "key": "S1",
                "name": "S1 · Nonkritis: B 2→4",
                "code": "B",
                "duration": 4.0,
                "estimates": None,
                "focus": "Durasi proyek naik; B dan G menjadi kritis.",
                "description": (
                    "Perpanjang aktivitas nonkritis B dari 2 menjadi 4 hari; "
                    "a/m/b B tetap 1/2/4."
                ),
            },
            {
                "key": "S2",
                "name": "S2 · Kritis: M 6→8",
                "code": "M",
                "duration": 8.0,
                "estimates": (5.0, 8.0, 11.0),
                "focus": "Aktivitas kritis diperpanjang; TE dan peluang PERT berubah.",
                "description": (
                    "Perpanjang aktivitas kritis M dari 6 menjadi 8 hari; "
                    "a/m/b M menjadi 5/8/11."
                ),
            },
            {
                "key": "S3",
                "name": "S3 · Percepatan: C 2→1",
                "code": "C",
                "duration": 1.0,
                "estimates": (1.0, 1.0, 2.0),
                "focus": "Percepatan; jalur B–G dan D–F ikut menjadi kritis.",
                "description": (
                    "Percepat aktivitas kritis C dari 2 menjadi 1 hari; "
                    "a/m/b C menjadi 1/1/2."
                ),
            },
        ],
    },
    {
        "key": "pompa-surya-19",
        "label": "Pompa surya 19 aktivitas (A–S)",
        "short_label": "19 aktivitas",
        "count": 19,
        "codes": tuple("ABCDEFGHIJKLMNOPQRS"),
        "edges": frozenset({
            ("A", "B"), ("A", "C"), ("A", "D"), ("C", "E"), ("B", "F"),
            ("E", "G"), ("F", "G"), ("G", "H"), ("D", "I"), ("G", "I"),
            ("H", "J"), ("I", "J"), ("J", "K"), ("J", "L"), ("K", "M"),
            ("L", "M"), ("L", "N"), ("M", "O"), ("K", "P"), ("N", "P"),
            ("O", "Q"), ("P", "Q"), ("Q", "R"), ("R", "S"),
        }),
        "presets": [
            {
                "key": "S1",
                "name": "S1 · Nonkritis: L 3→4",
                "code": "L",
                "duration": 4.0,
                "estimates": None,
                "focus": "Durasi proyek tetap; slack L berkurang menjadi 1.",
                "description": (
                    "Perpanjang aktivitas nonkritis L satu satuan waktu; "
                    "durasi proyek tetap, slack L berkurang."
                ),
            },
            {
                "key": "S2",
                "name": "S2 · Kritis: K 5→8",
                "code": "K",
                "duration": 8.0,
                "estimates": None,
                "focus": "Durasi proyek dan jalur kritis berubah.",
                "description": (
                    "Perpanjang aktivitas kritis K; durasi proyek dan jalur "
                    "kritis berubah."
                ),
            },
            {
                "key": "S3",
                "name": "S3 · Percepatan: M 4→2",
                "code": "M",
                "duration": 2.0,
                "estimates": None,
                "focus": "Percepatan; beberapa jalur dapat menjadi kritis.",
                "description": (
                    "Percepat aktivitas kritis M; durasi proyek turun dan "
                    "beberapa jalur dapat menjadi kritis."
                ),
            },
        ],
    },
]


def dataset_signature(activities):
    """Return (sorted codes, dependency edge set) for a project's activities."""
    codes = tuple(sorted(activity["activity_code"] for activity in activities))
    edges = frozenset(
        (predecessor, activity["activity_code"])
        for activity in activities
        for predecessor in activity.get("predecessors", [])
    )
    return codes, edges


def identify_dataset(activities):
    """Identify a validated dataset without guessing from a single code.

    Returns a dict with ``dataset`` (or ``None``) and an informative ``message``
    that explains why a preset can or cannot be applied.
    """
    codes, edges = dataset_signature(activities)
    count = len(activities)
    if count == 0:
        return {
            "dataset": None,
            "codes": codes,
            "edges": edges,
            "message": "Proyek belum memiliki aktivitas, sehingga preset belum dapat diterapkan.",
        }
    for dataset in DATASETS:
        if (
            count == dataset["count"]
            and codes == dataset["codes"]
            and edges == dataset["edges"]
        ):
            return {
                "dataset": dataset,
                "codes": codes,
                "edges": edges,
                "message": (
                    f"Dataset dikenali: {dataset['label']} · "
                    f"{count} aktivitas · {len(edges)} dependensi."
                ),
            }
    hints = []
    same_count = [item for item in DATASETS if item["count"] == count]
    if same_count:
        hints.append(
            "jumlah aktivitas sama dengan "
            + ", ".join(item["short_label"] for item in same_count)
            + " tetapi kode atau dependensinya berbeda"
        )
    else:
        hints.append(f"jumlah aktivitas ({count}) tidak cocok dengan dataset acuan")
    return {
        "dataset": None,
        "codes": codes,
        "edges": edges,
        "message": (
            "Dataset tidak dikenali sehingga preset tidak diterapkan otomatis: "
            + "; ".join(hints)
            + ". Anda tetap dapat mengisi perubahan secara manual."
        ),
    }


def preset_changes(dataset, preset):
    """Build the concrete override payload for one preset."""
    return {
        "key": preset["key"],
        "name": preset["name"],
        "description": preset["description"],
        "focus": preset["focus"],
        "code": preset["code"],
        "duration": preset["duration"],
        "estimates": list(preset["estimates"]) if preset["estimates"] else None,
    }


def preset_payloads(dataset):
    if not dataset:
        return []
    return [preset_changes(dataset, preset) for preset in dataset["presets"]]
