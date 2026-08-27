from pathlib import Path
from datetime import datetime
import json
import sys


BASE_DIR = Path(__file__).resolve().parent.parent

DRAFTS_FILE = (
    BASE_DIR
    / "data"
    / "span_drafts.json"
)

SERVICE_CATEGORY_MAP_FILE = (
    BASE_DIR
    / "config"
    / "service_category_map.json"
)

OUTPUT_FILE = (
    BASE_DIR
    / "data"
    / "ai_decision_latest.json"
)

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

from decision.foundry_client import (
    ask_foundry_structured,
    get_usage_state,
)


# ============================================================
# DEVELOPMENT SAFETY
# ============================================================

# SAMO 1 draft po runu dok ne završimo evaluaciju.
MAX_DRAFTS_PER_RUN = 1

# Raw SPAN body često sadrži mail signature/thread.
# Za development ograničavamo količinu teksta.
MAX_RAW_TEXT_CHARS = 7_000


# ============================================================
# PRIVREMENO DOZVOLJENI ASSIGNEE TARGETI
# ============================================================
#
# Ovo nije "assignment rules engine".
# GPT odlučuje koji target želi.
#
# Ovaj enum samo sprječava haluciniranje osobe/grupe koja ne postoji
# u našem trenutno testiranom SPAN writeru.
#
# Kasnije samo proširi listu canonical SPAN vrijednostima.
# ============================================================

ALLOWED_ASSIGNEES = [
    "L1: AG IT Poreč",
    "Ella Jurković Fabris",
    "Sara Pinezić",
]


# ============================================================
# LOAD
# ============================================================

def load_json(
    path: Path,
):
    if not path.exists():
        raise RuntimeError(
            f"Nema datoteke: {path}"
        )

    with path.open(
        "r",
        encoding="utf-8",
    ) as f:
        return json.load(f)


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


def load_service_category_map():
    data = load_json(
        SERVICE_CATEGORY_MAP_FILE
    )

    if (
        not isinstance(data, dict)
        or not data
    ):
        raise RuntimeError(
            "service_category_map.json mora biti neprazan object."
        )

    normalized = {}

    for service, items in data.items():
        if not isinstance(
            service,
            str,
        ):
            continue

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
                    category = (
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
                            "category": category,
                            "count": count,
                        }
                    )

        if categories:
            normalized[
                service.strip()
            ] = categories

    if not normalized:
        raise RuntimeError(
            "Nisam pronašao nijedan validan "
            "Service -> Category zapis."
        )

    return normalized


# ============================================================
# DRAFT HELPERS
# ============================================================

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

    return selected[0]


def get_draft_context(
    draft,
):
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
    ).strip()

    raw_text = str(
        draft.get(
            "raw_text",
            ""
        )
        or ""
    ).strip()

    raw_text = raw_text[
        :MAX_RAW_TEXT_CHARS
    ]

    fields = (
        draft.get(
            "fields"
        )
        or
        draft.get(
            "form_fields"
        )
        or
        {}
    )

    return {
        "draft_id": draft_id,
        "title": title,
        "raw_text": raw_text,
        "fields": fields,
    }


# ============================================================
# SCHEMA 1:
# SERVICE + OPĆA POLJA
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
        "additionalProperties": False,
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

Analiziraj jedan draft i odaberi točne canonical vrijednosti.

VAŽNO:
- SERVICE mora biti TOČNO jedna vrijednost iz popisa ALLOWED SERVICES.
- Nemoj izmišljati novi service.
- ticket_type mora biti Incident, Request ili Change.
- Incident = kvar/problem/nešto ne radi.
- Request = zahtjev za kreiranje, dodjelu, promjenu, pristup ili administraciju.
- Change koristi samo kada je stvarno riječ o formalnoj change aktivnosti.
- security_ticket=true samo za stvarni SOC/CrowdStrike/malicious/detection/security slučaj.
- priority je 1-5 prema smislu ticketa; 1 je najviši, 5 najniži.
- assignee mora biti jedna od ponuđenih canonical vrijednosti.
- draft_id mora ostati točno "{context['draft_id']}".

ASSIGNEE SMJERNICE ZA TRENUTNI PILOT:
- EBA problemi -> Ella Jurković Fabris
- Opera Gastro razlike -> Ella Jurković Fabris
- Operativna Virga / Gastro / kase / misH Gastro -> Sara Pinezić
- ostali infrastrukturni/default slučajevi -> L1: AG IT Poreč

ALLOWED SERVICES:
{services_text}

DRAFT ID:
{context['draft_id']}

TITLE:
{context['title']}

STRUKTURIRANA POLJA:
{fields_text}

SADRŽAJ DRAFTA:
{context['raw_text']}
""".strip()


# ============================================================
# SCHEMA 2:
# CATEGORY SAMO ZA IZABRANI SERVICE
# ============================================================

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
        "additionalProperties": False,
    }


def build_stage2_prompt(
    context,
    service,
    category_rows,
):
    category_lines = []

    for row in category_rows:
        category_lines.append(
            "- "
            + row["category"]
            + f" (historical_count={row.get('count', 0)})"
        )

    categories_text = "\n".join(
        category_lines
    )

    fields_text = json.dumps(
        context["fields"],
        ensure_ascii=False,
        indent=2,
    )

    return f"""
Odaberi TOČNU SPAN kategoriju za već odabrani service.

SERVICE JE VEĆ ZAKLJUČAN:
{service}

Smiješ vratiti SAMO jednu kategoriju iz ALLOWED CATEGORIES.
Nemoj mijenjati service.
Nemoj izmišljati kategoriju.

historical_count je samo pomoćni signal učestalosti.
Sadržaj ticketa ima prednost nad učestalošću.

ALLOWED CATEGORIES:
{categories_text}

TITLE:
{context['title']}

STRUKTURIRANA POLJA:
{fields_text}

SADRŽAJ DRAFTA:
{context['raw_text']}
""".strip()


# ============================================================
# LOCAL FINAL GUARDRAILS
# ============================================================

def validate_service_category_pair(
    service_map,
    service,
    category,
):
    if service not in service_map:
        raise RuntimeError(
            f"Foundry service nije canonical: {service!r}"
        )

    allowed = {
        row["category"]
        for row in service_map[
            service
        ]
    }

    if category not in allowed:
        raise RuntimeError(
            "NEVALIDNA SERVICE/CATEGORY KOMBINACIJA: "
            f"{service!r} + {category!r}"
        )


def validate_draft_id(
    expected,
    returned,
):
    if (
        str(expected).strip()
        !=
        str(returned).strip()
    ):
        raise RuntimeError(
            "Foundry je promijenio draft_id: "
            f"expected={expected!r}, returned={returned!r}"
        )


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

    filename = (
        f"{draft_id}_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        "_foundry.json"
    )

    path = (
        AUDIT_DIR
        / filename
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
    print("DECISION ENGINE - FOUNDRY STRICT V2")
    print("=" * 70)

    drafts = load_drafts()

    service_map = (
        load_service_category_map()
    )

    services = sorted(
        service_map.keys()
    )

    print()
    print(
        "Draftova:",
        len(drafts)
    )
    print(
        "Canonical services:",
        len(services)
    )

    draft = choose_draft(
        drafts
    )

    context = get_draft_context(
        draft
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

    stage1_schema = (
        build_stage1_schema(
            services
        )
    )

    stage1_prompt = (
        build_stage1_prompt(
            context,
            services,
        )
    )

    stage1, stage1_raw, _ = (
        ask_foundry_structured(
            stage1_prompt,
            schema=stage1_schema,
            schema_name=(
                "SpanTicketStage1"
            ),
            max_output_tokens=700,
        )
    )

    validate_draft_id(
        context["draft_id"],
        stage1["draft_id"],
    )

    service = stage1[
        "service"
    ]

    if service not in service_map:
        raise RuntimeError(
            "Structured output je vratio "
            f"nepoznat service: {service}"
        )

    print()
    print("=" * 70)
    print("STAGE 1 RESULT")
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

    category_rows = (
        service_map[
            service
        ]
    )

    categories = [
        row["category"]
        for row in category_rows
    ]

    stage2_schema = (
        build_stage2_schema(
            categories
        )
    )

    stage2_prompt = (
        build_stage2_prompt(
            context,
            service,
            category_rows,
        )
    )

    stage2, stage2_raw, _ = (
        ask_foundry_structured(
            stage2_prompt,
            schema=stage2_schema,
            schema_name=(
                "SpanTicketCategory"
            ),
            max_output_tokens=500,
        )
    )

    category = stage2[
        "category"
    ]

    validate_service_category_pair(
        service_map,
        service,
        category,
    )

    print()
    print("=" * 70)
    print("STAGE 2 RESULT")
    print("=" * 70)
    print(
        json.dumps(
            stage2,
            ensure_ascii=False,
            indent=2,
        )
    )

    # --------------------------------------------------------
    # FINAL DECISION
    # --------------------------------------------------------

    raw_final = {
        "draft_id": (
            context["draft_id"]
        ),
        "ticket_type": (
            stage1[
                "ticket_type"
            ]
        ),
        "service": service,
        "category": category,
        "asset": (
            "ASSET NOT ADMINISTERED"
        ),
        "security_ticket": (
            stage1[
                "security_ticket"
            ]
        ),
        "priority": (
            stage1[
                "priority"
            ]
        ),
        "type": (
            "Not applicable"
        ),
        "assignee": (
            stage1[
                "assignee"
            ]
        ),
    }

    # Još jedan lokalni schema/domain validator.
    validated = (
        TicketDecision
        .from_dict(
            raw_final
        )
    )

    final_data = (
        validated.to_dict()
    )

    validate_service_category_pair(
        service_map,
        final_data[
            "service"
        ],
        final_data[
            "category"
        ],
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

    usage_state = (
        get_usage_state()
    )

    audit_payload = {
        "draft_id": (
            context["draft_id"]
        ),
        "stage1": stage1,
        "stage2": stage2,
        "final": final_data,
        "usage_guardrail_state": (
            usage_state
        ),
    }

    save_audit(
        audit_payload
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
        "Foundry usage guardrail state:"
    )
    print(
        json.dumps(
            usage_state,
            indent=2,
        )
    )

    print()
    print(
        "SPAN WRITER NIJE AUTOMATSKI POKRENUT."
    )


if __name__ == "__main__":
    main()
