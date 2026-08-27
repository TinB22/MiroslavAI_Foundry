import argparse
import json
from datetime import datetime
from pathlib import Path

from service_desk_engine import process_ticket


# ============================================================
# CONFIG
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

OUTPUT_DIR = (
    BASE_DIR
    / "data"
    / "processed_drafts"
)

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# ============================================================
# HELPERS
# ============================================================

def clean(value):

    if value is None:
        return ""

    return str(value).strip()


def first_existing(data, names):

    for name in names:

        if name in data:

            value = clean(
                data.get(name)
            )

            if value:
                return value

    return ""


# ============================================================
# NORMALIZE DRAFT
# ============================================================

def normalize_draft(draft):

    """
    Pokušava pronaći podatke čak i ako scraper
    koristi malo drugačija imena polja.
    """

    title = first_existing(
        draft,
        [
            "title",
            "Title",
            "naslov",
            "subject",
            "Subject",
        ]
    )

    description = first_existing(
        draft,
        [
            "description",
            "Description",
            "description_text",
            "DescriptionText",
            "opis",
            "body",
            "Body",
            "text",
        ]
    )

    organization = first_existing(
        draft,
        [
            "organization",
            "Organization",
            "organization_name",
            "OrganizationName",
            "company",
            "CompanyName",
        ]
    )

    location = first_existing(
        draft,
        [
            "location",
            "Location",
            "city",
            "City",
            "ReportedForCity",
            "reported_for_city",
        ]
    )

    draft_id = first_existing(
        draft,
        [
            "id",
            "ID",
            "draft_id",
            "DraftID",
            "number",
            "Number",
        ]
    )


    return {
        "draft_id": draft_id,
        "title": title,
        "description": description,
        "organization": organization,
        "location": location,
    }


# ============================================================
# PROCESS ONE DRAFT
# ============================================================

def process_single_draft(draft):

    normalized = normalize_draft(
        draft
    )

    title = normalized["title"]
    description = normalized["description"]


    if not title and not description:

        return {
            "status": "ERROR",
            "error": (
                "Draft nema ni naslov ni opis."
            ),
            "original_draft": draft,
        }


    print()
    print("=" * 70)

    print(
        "DRAFT:",
        normalized["draft_id"]
        or "bez ID-a"
    )

    print(
        "NASLOV:",
        title
    )

    print("=" * 70)


    try:

        ai_result = process_ticket(

            title=title,

            description=description,

            organization=(
                normalized[
                    "organization"
                ]
            ),

            location=(
                normalized[
                    "location"
                ]
            ),
        )


        final = ai_result[
            "final"
        ]


        result = {

            "status":
                "SUCCESS",

            "processed_at":
                datetime.now()
                .isoformat(),

            # ----------------------------
            # ORIGINAL
            # ----------------------------

            "draft_id":
                normalized[
                    "draft_id"
                ],

            "title":
                title,

            "description":
                description,

            "organization":
                normalized[
                    "organization"
                ],

            "location":
                normalized[
                    "location"
                ],


            # ----------------------------
            # AI FINAL
            # ----------------------------

            "ai_ticket_type":
                final.get(
                    "ticket_type",
                    ""
                ),

            "ai_service":
                final.get(
                    "service",
                    ""
                ),

            "ai_category":
                final.get(
                    "category",
                    ""
                ),

            "ai_priority":
                final.get(
                    "priority",
                    ""
                ),

            "ai_assignment_group":
                final.get(
                    "assignment_group",
                    ""
                ),

            "ai_confidence":
                final.get(
                    "confidence",
                    0
                ),

            "ai_needs_review":
                final.get(
                    "needs_review",
                    True
                ),

            "ai_reason":
                final.get(
                    "reason",
                    ""
                ),

            "ai_suggested_response":
                final.get(
                    "suggested_response",
                    ""
                ),


            # ----------------------------
            # DEBUG / AUDIT
            # ----------------------------

            "category_top5":
                ai_result.get(
                    "category_top5",
                    []
                ),

            "similar_tickets":
                ai_result.get(
                    "similar_tickets",
                    []
                ),

            "original_draft":
                draft,
        }


        print()
        print(
            "AI:",
            result[
                "ai_ticket_type"
            ],
            "|",
            result[
                "ai_service"
            ],
            "|",
            result[
                "ai_category"
            ],
            "| P",
            result[
                "ai_priority"
            ],
        )

        print(
            "Confidence:",
            result[
                "ai_confidence"
            ]
        )

        print(
            "Review:",
            result[
                "ai_needs_review"
            ]
        )


        return result


    except Exception as e:

        print()
        print(
            "GREŠKA:",
            e
        )

        return {

            "status":
                "ERROR",

            "processed_at":
                datetime.now()
                .isoformat(),

            "draft_id":
                normalized[
                    "draft_id"
                ],

            "title":
                title,

            "description":
                description,

            "error":
                str(e),

            "original_draft":
                draft,
        }


# ============================================================
# LOAD JSON
# ============================================================

def load_json(path):

    with open(
        path,
        "r",
        encoding="utf-8"
    ) as f:

        data = json.load(f)


    # Ako JSON sadrži:
    #
    # {"drafts": [...]}

    if (
        isinstance(data, dict)
        and
        "drafts" in data
        and
        isinstance(
            data["drafts"],
            list
        )
    ):

        return data["drafts"]


    # Ako je direktno lista

    if isinstance(
        data,
        list
    ):

        return data


    # Ako je samo jedan draft

    if isinstance(
        data,
        dict
    ):

        return [data]


    raise ValueError(
        "Nepoznat JSON format."
    )


# ============================================================
# MAIN
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Obradi SPAN draftove "
            "pomoću Service Desk AI enginea."
        )
    )

    parser.add_argument(
        "input_file",
        help=(
            "JSON file s jednim "
            "ili više draftova"
        )
    )

    args = parser.parse_args()


    input_path = Path(
        args.input_file
    )


    if not input_path.exists():

        raise FileNotFoundError(
            f"File ne postoji: "
            f"{input_path}"
        )


    print()
    print("=" * 70)
    print("AI DRAFT PROCESSOR")
    print("=" * 70)

    print(
        "Input:",
        input_path
    )


    drafts = load_json(
        input_path
    )


    print(
        "Broj draftova:",
        len(drafts)
    )


    results = []


    for index, draft in enumerate(
        drafts,
        start=1
    ):

        print()
        print(
            f"[{index}/{len(drafts)}]"
        )

        result = (
            process_single_draft(
                draft
            )
        )

        results.append(
            result
        )


    # ========================================================
    # SAVE
    # ========================================================

    timestamp = (
        datetime.now()
        .strftime(
            "%Y%m%d_%H%M%S"
        )
    )

    output_file = (
        OUTPUT_DIR
        / (
            f"ai_processed_"
            f"{timestamp}.json"
        )
    )


    output_data = {

        "generated_at":
            datetime.now()
            .isoformat(),

        "source_file":
            str(
                input_path
            ),

        "total":
            len(results),

        "success":
            sum(
                1
                for r in results
                if r["status"]
                == "SUCCESS"
            ),

        "errors":
            sum(
                1
                for r in results
                if r["status"]
                == "ERROR"
            ),

        "drafts":
            results,
    }


    with open(
        output_file,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            output_data,
            f,
            ensure_ascii=False,
            indent=2
        )


    print()
    print("=" * 70)
    print("GOTOVO")
    print("=" * 70)

    print(
        "Obrađeno:",
        len(results)
    )

    print(
        "Uspješno:",
        output_data[
            "success"
        ]
    )

    print(
        "Greške:",
        output_data[
            "errors"
        ]
    )

    print()
    print(
        "Spremljeno:"
    )

    print(
        output_file
    )


if __name__ == "__main__":
    main()