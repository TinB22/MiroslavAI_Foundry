import json
import glob
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent

DATASET_FILE = (
    BASE_DIR
    / "data"
    / "clean"
    / "tickets_training_v1.csv"
)

PROCESSED_DIR = (
    BASE_DIR
    / "data"
    / "processed_drafts"
)

OUTPUT_FILE = (
    PROCESSED_DIR
    / "ai_validated_latest.json"
)


# ============================================================
# LOAD CANONICAL VALUES
# ============================================================

print("Učitavam canonical dataset...")

df = pd.read_csv(
    DATASET_FILE,
    low_memory=False
)


def values(column):

    if column not in df.columns:
        return set()

    return set(
        df[column]
        .dropna()
        .astype(str)
        .str.strip()
        .loc[lambda x: x != ""]
        .unique()
    )


VALID_TYPES = values(
    "TicketTypeName_Eng_final"
)

VALID_SERVICES = values(
    "ServiceName_final"
)

VALID_CATEGORIES = values(
    "CategoryName_final"
)

VALID_GROUPS = values(
    "AssignmentGroupName_clean"
)


print("Ticket Types:", len(VALID_TYPES))
print("Services:", len(VALID_SERVICES))
print("Categories:", len(VALID_CATEGORIES))
print("Assignment Groups:", len(VALID_GROUPS))


# ============================================================
# FIND LATEST AI FILE
# ============================================================

files = sorted(
    glob.glob(
        str(
            PROCESSED_DIR
            / "ai_processed_*.json"
        )
    )
)

if not files:
    raise FileNotFoundError(
        "Nema ai_processed_*.json fileova."
    )


latest_file = Path(
    files[-1]
)

print()
print(
    "Validiram:",
    latest_file
)


with open(
    latest_file,
    "r",
    encoding="utf-8"
) as f:

    data = json.load(f)


# ============================================================
# VALIDATE
# ============================================================

validated = []


for draft in data["drafts"]:

    warnings = []


    ticket_type = str(
        draft.get(
            "ai_ticket_type",
            ""
        )
    ).strip()

    service = str(
        draft.get(
            "ai_service",
            ""
        )
    ).strip()

    category = str(
        draft.get(
            "ai_category",
            ""
        )
    ).strip()

    assignment_group = str(
        draft.get(
            "ai_assignment_group",
            ""
        )
    ).strip()


    # --------------------------------------------------------
    # TICKET TYPE
    # --------------------------------------------------------

    if (
        VALID_TYPES
        and
        ticket_type not in VALID_TYPES
    ):

        warnings.append(
            f"INVALID_TICKET_TYPE: {ticket_type}"
        )


    # --------------------------------------------------------
    # SERVICE
    # --------------------------------------------------------

    if (
        VALID_SERVICES
        and
        service not in VALID_SERVICES
    ):

        warnings.append(
            f"INVALID_SERVICE: {service}"
        )


    # --------------------------------------------------------
    # CATEGORY
    # --------------------------------------------------------

    if (
        VALID_CATEGORIES
        and
        category not in VALID_CATEGORIES
    ):

        warnings.append(
            f"INVALID_CATEGORY: {category}"
        )


    # --------------------------------------------------------
    # ASSIGNMENT GROUP
    # --------------------------------------------------------

    if (
        assignment_group
        and
        VALID_GROUPS
        and
        assignment_group not in VALID_GROUPS
    ):

        warnings.append(
            f"INVALID_ASSIGNMENT_GROUP: "
            f"{assignment_group}"
        )


    # --------------------------------------------------------
    # PRIORITY
    # --------------------------------------------------------

    try:

        priority = int(
            draft.get(
                "ai_priority"
            )
        )

        if priority < 1 or priority > 5:

            warnings.append(
                f"INVALID_PRIORITY: {priority}"
            )

    except Exception:

        warnings.append(
            "INVALID_PRIORITY_FORMAT"
        )


    # --------------------------------------------------------
    # CONFIDENCE
    # --------------------------------------------------------

    try:

        confidence = float(
            draft.get(
                "ai_confidence",
                0
            )
        )

    except Exception:

        confidence = 0


    if confidence < 0.90:

        warnings.append(
            "LOW_CONFIDENCE"
        )


    # --------------------------------------------------------
    # FINAL STATUS
    # --------------------------------------------------------

    if warnings:

        production_status = (
            "MANUAL_REVIEW"
        )

    elif draft.get(
        "ai_needs_review",
        True
    ):

        production_status = (
            "MANUAL_REVIEW"
        )

    else:

        production_status = (
            "READY_FOR_DRAFT_WRITE"
        )


    draft[
        "validation_warnings"
    ] = warnings

    draft[
        "production_status"
    ] = production_status


    validated.append(
        draft
    )


# ============================================================
# SUMMARY
# ============================================================

ready = sum(
    1
    for d in validated
    if d["production_status"]
    == "READY_FOR_DRAFT_WRITE"
)

review = (
    len(validated)
    - ready
)


output = {
    "source_file": str(
        latest_file
    ),

    "total": len(
        validated
    ),

    "ready_for_draft_write":
        ready,

    "manual_review":
        review,

    "drafts":
        validated,
}


with open(
    OUTPUT_FILE,
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        output,
        f,
        ensure_ascii=False,
        indent=2
    )


print()
print("=" * 70)
print("AI OUTPUT VALIDATION")
print("=" * 70)

print(
    "Ukupno:",
    len(validated)
)

print(
    "READY_FOR_DRAFT_WRITE:",
    ready
)

print(
    "MANUAL_REVIEW:",
    review
)


print()
print("=" * 70)
print("PROBLEMATIČNI")
print("=" * 70)


for draft in validated:

    if (
        draft[
            "production_status"
        ]
        !=
        "MANUAL_REVIEW"
    ):
        continue

    print()
    print(
        draft.get(
            "draft_id"
        ),
        "|",
        draft.get(
            "title"
        )
    )

    for warning in draft[
        "validation_warnings"
    ]:

        print(
            "  -",
            warning
        )


print()
print(
    "Spremljeno:",
    OUTPUT_FILE
)