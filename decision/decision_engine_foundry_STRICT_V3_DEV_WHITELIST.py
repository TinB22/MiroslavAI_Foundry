from pathlib import Path
from datetime import datetime
import json
import sys


BASE_DIR = Path(__file__).resolve().parent.parent

DRAFTS_FILE = BASE_DIR / "data" / "span_drafts.json"
HISTORICAL_MAP_FILE = BASE_DIR / "config" / "service_category_map.json"
LIVE_MAP_FILE = BASE_DIR / "config" / "span_live_category_map.json"
DEV_ALLOWED_DRAFTS_FILE = BASE_DIR / "config" / "dev_allowed_drafts.json"

OUTPUT_FILE = BASE_DIR / "data" / "ai_decision_latest.json"

AUDIT_DIR = (
    BASE_DIR
    / "results"
    / "foundry_decisions"
)

AUDIT_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

sys.path.insert(
    0,
    str(BASE_DIR),
)

from schemas.ticket_decision import TicketDecision

from decision.foundry_client_STRICT import (
    ask_foundry_structured,
    get_usage_state,
)


# ============================================================
# DEVELOPMENT SAFETY
# ============================================================

MAX_DRAFTS_PER_RUN = 1
MAX_RAW_TEXT_CHARS = 7_000

ALLOWED_ASSIGNEES = [
    "L1: AG IT Poreč",
    "Ella Jurković Fabris",
    "Sara Pinezić",
]


# ============================================================
# LOADERS
# ============================================================

def load_json(
    path: Path,
    *,
    required=True,
):
    if not path.exists():

        if required:
            raise RuntimeError(
                f"Nema datoteke: {path}"
            )

        return {}

    with path.open(
        "r",
        encoding="utf-8",
    ) as f:
        return json.load(f)


def load_allowed_draft_ids():
    data = load_json(
        DEV_ALLOWED_DRAFTS_FILE
    )

    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "dev_allowed_drafts.json mora biti JSON object."
        )

    ids = data.get(
        "allowed_draft_ids",
        []
    )

    allowed = {
        str(x).strip()
        for x in ids
        if str(x).strip()
    }

    if not allowed:
        raise RuntimeError(
            "DEV SAFETY STOP: allowed_draft_ids je prazan."
        )

    return allowed


def load_drafts():
    data = load_json(
        DRAFTS_FILE
    )

    if (
        not isinstance(data, list)
        or not data
    ):
        raise RuntimeError(
            "span_drafts.json mora biti neprazna lista."
        )

    return data


def load_historical_map():
    data = load_json(
        HISTORICAL_MAP_FILE
    )

    if (
        not isinstance(data, dict)
        or not data
    ):
        raise RuntimeError(
            "Historical service/category mapa nije validna."
        )

    normalized = {}

    for service, items in data.items():
        categories = []

        if isinstance(
            items,
            list,
        ):
            for item in items:

                if isinstance(
                    item,
                    dict,
                ):
                    category = str(
                        item.get(
                            "category"
                        )
                        or ""
                    ).strip()

                    count = item.get(
                        "count",
                        0,
                    )

                elif isinstance(
                    item,
                    str,
                ):
                    category = (
                        item.strip()
                    )

                    count = 0

                else:
                    continue

                if category:
                    categories.append(
                        {
                            "category":
                                category,
                            "count":
                                count,
                        }
                    )

        if categories:
            normalized[
                str(service).strip()
            ] = categories

    if not normalized:
        raise RuntimeError(
            "Historical mapa nema usable Service -> Category zapise."
        )

    return normalized


def load_live_map():
    data = load_json(
        LIVE_MAP_FILE,
        required=False,
    )

    return (
        data
        if isinstance(
            data,
            dict,
        )
        else {}
    )


# ============================================================
# DEV DRAFT FILTER
# ============================================================

def filter_allowed_drafts(
    drafts,
    allowed_ids,
):
    filtered = []

    print()
    print("=" * 70)
    print("DEV DRAFT WHITELIST")
    print("=" * 70)

    for draft in drafts:
        draft_id = str(
            draft.get(
                "draft_id",
                ""
            )
        ).strip()

        title = str(
            draft.get(
                "title",
                ""
            )
            or ""
        )

        if draft_id in allowed_ids:

            filtered.append(
                draft
            )

            print(
                f"[DOZVOLJEN] "
                f"{draft_id} - {title}"
            )

        else:

            print(
                f"[IGNORIRAM] "
                f"{draft_id} - {title}"
            )

    if not filtered:
        raise RuntimeError(
            "Nema nijednog DEV dozvoljenog drafta "
            "u span_drafts.json."
        )

    return filtered


def choose_draft(
    drafts,
):
    selected = drafts[
        :MAX_DRAFTS_PER_RUN
    ]

    if len(selected) != 1:
        raise RuntimeError(
            "Development safety očekuje točno 1 draft."
        )

    chosen = selected[0]

    print()
    print(
        "ODABRANI DEV DRAFT:",
        chosen.get(
            "draft_id"
        ),
        "-",
        chosen.get(
            "title"
        ),
    )

    return chosen


# ============================================================
# DRAFT CONTEXT
# ============================================================

def get_context(
    draft,
):
    return {
        "draft_id": str(
            draft.get(
                "draft_id",
                ""
            )
        ).strip(),

        "title": str(
            draft.get(
                "title",
                ""
            )
            or ""
        ).strip(),

        "raw_text": str(
            draft.get(
                "raw_text",
                ""
            )
            or ""
        )[:MAX_RAW_TEXT_CHARS],

        "fields": (
            draft.get(
                "fields"
            )
            or
            draft.get(
                "form_fields"
            )
            or
            {}
        ),
    }


# ============================================================
# STAGE 1
# ============================================================

def build_stage1_schema(
    services,
):
    return {
        "type": "object",

        "properties": {

            "draft_id": {
                "type": "string"
            },

            "ticket_type": {
                "type": "string",
                "enum": [
                    "Incident",
                    "Request",
                    "Change",
                ],
            },

            "service": {
                "type": "string",
                "enum": services,
            },

            "security_ticket": {
                "type": "boolean"
            },

            "priority": {
                "type": "integer",
                "enum": [
                    1,
                    2,
                    3,
                    4,
                    5,
                ],
            },

            "assignee": {
                "type": "string",
                "enum": ALLOWED_ASSIGNEES,
            },
        },

        "required": [
            "draft_id",
            "ticket_type",
            "service",
            "security_ticket",
            "priority",
            "assignee",
        ],

        "additionalProperties":
            False,
    }


def build_stage1_prompt(
    context,
    services,
):
    services_text = "\n".join(
        f"- {service}"
        for service in services
    )

    fields_text = json.dumps(
        context["fields"],
        ensure_ascii=False,
        indent=2,
    )

    return f"""
Ti si klasifikator za Valamar SPAN Service Desk.

Odaberi canonical vrijednosti iz zadanih enum vrijednosti.

PRAVILA:
- SERVICE mora biti TOČNO jedan ALLOWED SERVICE.
- Incident = kvar/problem/nešto ne radi.
- Request = zahtjev za kreiranje, dodjelu, promjenu, pristup ili administraciju.
- Change samo za stvarni formalni change.
- security_ticket=true samo za SOC/CrowdStrike/malicious/detection/security slučaj.
- priority: 1 najviši, 5 najniži.
- draft_id mora ostati točno "{context['draft_id']}".

ASSIGNEE PILOT:
- EBA ili Opera Gastro razlike -> Ella Jurković Fabris
- Operativna Virga / Gastro / kase / misH Gastro -> Sara Pinezić
- ostalo -> L1: AG IT Poreč

ALLOWED SERVICES:
{services_text}

TITLE:
{context['title']}

FIELDS:
{fields_text}

DRAFT:
{context['raw_text']}
""".strip()


# ============================================================
# STAGE 2
# ============================================================

def get_stage2_categories(
    *,
    live_map,
    historical_map,
    ticket_type,
    service,
):
    live_categories = (
        live_map
        .get(
            ticket_type,
            {}
        )
        .get(
            service,
            []
        )
    )

    if (
        isinstance(
            live_categories,
            list,
        )
        and live_categories
    ):
        return (
            list(
                dict.fromkeys(
                    str(x).strip()
                    for x
                    in live_categories
                    if str(x).strip()
                )
            ),
            "LIVE_SPAN",
        )

    historical_rows = (
        historical_map.get(
            service,
            []
        )
    )

    categories = [
        row["category"]
        for row in historical_rows
        if row.get(
            "category"
        )
    ]

    return (
        categories,
        "HISTORICAL_FALLBACK",
    )


def build_stage2_schema(
    categories,
):
    return {
        "type": "object",

        "properties": {

            "category": {
                "type": "string",
                "enum": categories,
            }
        },

        "required": [
            "category"
        ],

        "additionalProperties":
            False,
    }


def build_stage2_prompt(
    *,
    context,
    ticket_type,
    service,
    categories,
    category_source,
):
    categories_text = "\n".join(
        f"- {category}"
        for category in categories
    )

    fields_text = json.dumps(
        context["fields"],
        ensure_ascii=False,
        indent=2,
    )

    return f"""
Odaberi TOČNU SPAN kategoriju.

TICKET TYPE:
{ticket_type}

SERVICE:
{service}

CATEGORY SOURCE:
{category_source}

Smiješ vratiti SAMO jednu vrijednost iz ALLOWED CATEGORIES.
Nemoj izmišljati kategoriju.

ALLOWED CATEGORIES:
{categories_text}

TITLE:
{context['title']}

FIELDS:
{fields_text}

DRAFT:
{context['raw_text']}
""".strip()


# ============================================================
# AUDIT
# ============================================================

def save_audit(
    payload,
):
    draft_id = str(
        payload.get(
            "draft_id",
            "unknown"
        )
    )

    path = (
        AUDIT_DIR
        /
        (
            f"{draft_id}_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            "_foundry_v3.json"
        )
    )

    with path.open(
        "w",
        encoding="utf-8",
    ) as f:
        json.dump(
            payload,
            f,
            ensure_ascii=False,
            indent=2,
        )

    print(
        "Audit:",
        path
    )


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 70)
    print("DECISION ENGINE - FOUNDRY STRICT V3 LIVE-AWARE")
    print("=" * 70)

    allowed_ids = (
        load_allowed_draft_ids()
    )

    drafts = load_drafts()

    drafts = (
        filter_allowed_drafts(
            drafts,
            allowed_ids,
        )
    )

    historical_map = (
        load_historical_map()
    )

    live_map = (
        load_live_map()
    )

    services = sorted(
        historical_map.keys()
    )

    print()
    print(
        "Dozvoljenih draftova:",
        len(drafts)
    )

    print(
        "Canonical services:",
        len(services)
    )

    print(
        "Live map exists:",
        LIVE_MAP_FILE.exists()
    )

    draft = choose_draft(
        drafts
    )

    context = get_context(
        draft
    )

    # Zadnji safety guard prije Foundry poziva.
    if (
        context["draft_id"]
        not in allowed_ids
    ):
        raise RuntimeError(
            "DEV SAFETY STOP: Foundry je pokušao "
            f"obraditi nedozvoljeni draft {context['draft_id']}."
        )

    print()
    print(
        "Draft:",
        context["draft_id"]
    )

    print(
        "Title:",
        context["title"]
    )

    # --------------------------------------------------------
    # STAGE 1
    # --------------------------------------------------------

    stage1, _, _ = (
        ask_foundry_structured(
            build_stage1_prompt(
                context,
                services,
            ),
            schema=(
                build_stage1_schema(
                    services
                )
            ),
            schema_name=(
                "SpanTicketStage1V3"
            ),
            max_output_tokens=700,
        )
    )

    if (
        stage1[
            "draft_id"
        ]
        !=
        context[
            "draft_id"
        ]
    ):
        raise RuntimeError(
            "Foundry je promijenio draft_id."
        )

    service = (
        stage1[
            "service"
        ]
    )

    ticket_type = (
        stage1[
            "ticket_type"
        ]
    )

    print()
    print("=" * 70)
    print("STAGE 1")
    print("=" * 70)

    print(
        json.dumps(
            stage1,
            ensure_ascii=False,
            indent=2,
        )
    )

    # --------------------------------------------------------
    # STAGE 2
    # --------------------------------------------------------

    categories, category_source = (
        get_stage2_categories(
            live_map=live_map,
            historical_map=historical_map,
            ticket_type=ticket_type,
            service=service,
        )
    )

    if not categories:
        raise RuntimeError(
            "Nema kategorija za "
            f"{ticket_type} + {service}."
        )

    print()
    print(
        "Category source:",
        category_source
    )

    print(
        "Allowed categories:",
        len(categories)
    )

    stage2, _, _ = (
        ask_foundry_structured(
            build_stage2_prompt(
                context=context,
                ticket_type=ticket_type,
                service=service,
                categories=categories,
                category_source=category_source,
            ),
            schema=(
                build_stage2_schema(
                    categories
                )
            ),
            schema_name=(
                "SpanTicketCategoryV3"
            ),
            max_output_tokens=500,
        )
    )

    category = (
        stage2[
            "category"
        ]
    )

    if category not in set(
        categories
    ):
        raise RuntimeError(
            "Category nije u dopuštenom skupu: "
            f"{category!r}"
        )

    print()
    print("=" * 70)
    print("STAGE 2")
    print("=" * 70)

    print(
        json.dumps(
            stage2,
            ensure_ascii=False,
            indent=2,
        )
    )

    # --------------------------------------------------------
    # FINAL
    # --------------------------------------------------------

    raw_final = {

        "draft_id":
            context[
                "draft_id"
            ],

        "ticket_type":
            ticket_type,

        "service":
            service,

        "category":
            category,

        "asset":
            "ASSET NOT ADMINISTERED",

        "security_ticket":
            stage1[
                "security_ticket"
            ],

        "priority":
            stage1[
                "priority"
            ],

        "type":
            "Not applicable",

        "assignee":
            stage1[
                "assignee"
            ],
    }

    final_data = (
        TicketDecision
        .from_dict(
            raw_final
        )
        .to_dict()
    )

    # Zadnji safety guard prije pisanja decision JSON-a.
    if (
        str(
            final_data[
                "draft_id"
            ]
        )
        not in allowed_ids
    ):
        raise RuntimeError(
            "DEV SAFETY STOP: final decision sadrži "
            "nedozvoljeni draft."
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

    audit = {

        "draft_id":
            context[
                "draft_id"
            ],

        "stage1":
            stage1,

        "stage2":
            stage2,

        "category_source":
            category_source,

        "allowed_categories":
            categories,

        "final":
            final_data,

        "usage_guardrail_state":
            get_usage_state(),
    }

    save_audit(
        audit
    )

    print()
    print("=" * 70)
    print("FINAL VALIDATED DECISION")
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

    print()
    print(
        "SPAN WRITER NIJE AUTOMATSKI POKRENUT."
    )


if __name__ == "__main__":
    main()
