from pathlib import Path
import json
import sys


BASE_DIR = Path(__file__).resolve().parent.parent

DATA_FILE = (
    BASE_DIR
    / "data"
    / "span_drafts.json"
)

OUTPUT_FILE = (
    BASE_DIR
    / "data"
    / "ai_decision_latest.json"
)

sys.path.insert(
    0,
    str(BASE_DIR),
)

from schemas.ticket_decision import (
    TicketDecision,
)


def load_drafts():
    if not DATA_FILE.exists():
        raise RuntimeError(
            f"Nema draft datoteke: {DATA_FILE}"
        )

    with DATA_FILE.open(
        "r",
        encoding="utf-8",
    ) as f:
        data = json.load(f)

    if not isinstance(
        data,
        list,
    ):
        raise RuntimeError(
            "span_drafts.json nije lista."
        )

    if not data:
        raise RuntimeError(
            "Nema draftova."
        )

    return data


def choose_draft(
    drafts,
):
    # Za sada uzimamo prvi draft.
    # Kasnije ćemo ovdje imati queue / AI pipeline.
    return drafts[0]


def build_test_decision(
    draft,
):
    """
    PRIVREMENO:
    samo generira testni decision bez GPT-a.

    Cilj je dokazati:
    draft -> validated JSON -> span_writer
    """

    draft_id = str(
        draft.get(
            "draft_id",
            "",
        )
    )

    decision = {
        "draft_id": draft_id,

        "ticket_type": "Incident",

        "service":
            "AD (Active Directory)",

        "category":
            "Problem sa prijavom na računalo",

        "asset":
            "ASSET NOT ADMINISTERED",

        "security_ticket":
            False,

        "priority":
            3,

        "type":
            "Not applicable",

        "assignee":
            "L1: AG IT Poreč",
    }

    return decision


def main():

    print("=" * 70)
    print("DECISION ENGINE - LOCAL TEST")
    print("=" * 70)

    drafts = load_drafts()

    print()
    print(
        "Učitano draftova:",
        len(drafts)
    )

    draft = choose_draft(
        drafts
    )

    print()
    print(
        "Odabrani draft:",
        draft.get("draft_id")
    )

    print(
        "Naslov:",
        draft.get("title")
    )

    raw_decision = (
        build_test_decision(
            draft
        )
    )

    # KLJUČNI DIO:
    # sve mora proći validator.
    validated = (
        TicketDecision.from_dict(
            raw_decision
        )
    )

    final_data = (
        validated.to_dict()
    )

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8",
    ) as f:
        json.dump(
            final_data,
            f,
            ensure_ascii=False,
            indent=2,
        )

    print()
    print("=" * 70)
    print("VALIDATED DECISION")
    print("=" * 70)

    print(
        json.dumps(
            final_data,
            ensure_ascii=False,
            indent=2,
        )
    )

    print()
    print(
        "Spremljeno:"
    )

    print(
        OUTPUT_FILE
    )


if __name__ == "__main__":
    main()