import json
import subprocess
import sys
from pathlib import Path


# ============================================================
# CONFIG
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

RAW_DRAFTS = (
    BASE_DIR
    / "data"
    / "span_drafts.json"
)

CLEAN_DRAFTS = (
    BASE_DIR
    / "data"
    / "span_drafts_clean.json"
)

VALIDATED_FILE = (
    BASE_DIR
    / "data"
    / "processed_drafts"
    / "ai_validated_latest.json"
)


# ============================================================
# RUN COMMAND
# ============================================================

def preflight():

    print()
    print("=" * 70)
    print("PREFLIGHT")
    print("=" * 70)

    checks = {
        "RAW drafts": RAW_DRAFTS,
        "Clean script": BASE_DIR.parent / "clean_drafts.py",
        "AI processor": BASE_DIR / "scripts" / "process_drafts_with_ai.py",
        "Validator": BASE_DIR / "scripts" / "validate_ai_output.py",
    }

    failed = False

    for name, path in checks.items():

        exists = path.exists()

        print(
            f"{name:20} "
            f"{'OK' if exists else 'MISSING'} "
            f"| {path}"
        )

        if not exists:
            failed = True

    if failed:
        raise RuntimeError(
            "Preflight nije prošao. Pipeline se NE pokreće."
        )

    print()
    print("PREFLIGHT OK")

def run_command(command):

    print()
    print("=" * 70)
    print("POKREĆEM:")
    print(" ".join(command))
    print("=" * 70)

    result = subprocess.run(
        command,
        cwd=BASE_DIR
    )

    if result.returncode != 0:

        raise RuntimeError(
            f"Naredba nije uspjela: "
            f"{' '.join(command)}"
        )


# ============================================================
# CLEAN + AI + VALIDATION
# ============================================================

def run_ai_pipeline():

    preflight()

    print()
    print("=" * 70)
    print("AI PIPELINE")
    print("=" * 70)

    if not RAW_DRAFTS.exists():

        raise FileNotFoundError(
            f"Nema raw draftova: "
            f"{RAW_DRAFTS}"
        )


    # --------------------------------------------------------
    # 1. CLEAN
    # --------------------------------------------------------

    run_command([
        sys.executable,
        str(
            BASE_DIR.parent
            / "clean_drafts.py"
        )
    ])


    if not CLEAN_DRAFTS.exists():

        raise FileNotFoundError(
            f"Cleaner nije napravio: "
            f"{CLEAN_DRAFTS}"
        )


    # --------------------------------------------------------
    # 2. AI
    # --------------------------------------------------------

    run_command([
        sys.executable,
        str(
            BASE_DIR
            / "scripts"
            / "process_drafts_with_ai.py"
        ),
        str(
            CLEAN_DRAFTS
        )
    ])


    # --------------------------------------------------------
    # 3. VALIDATE
    # --------------------------------------------------------

    run_command([
        sys.executable,
        str(
            BASE_DIR
            / "scripts"
            / "validate_ai_output.py"
        )
    ])


    if not VALIDATED_FILE.exists():

        raise FileNotFoundError(
            f"Validator nije napravio: "
            f"{VALIDATED_FILE}"
        )


    print()
    print(
        "AI pipeline uspješno završen."
    )


# ============================================================
# LOAD READY DRAFT
# ============================================================

def get_first_ready_draft():

    with open(
        VALIDATED_FILE,
        "r",
        encoding="utf-8"
    ) as f:

        data = json.load(f)


    ready = [

        draft

        for draft in data.get(
            "drafts",
            []
        )

        if draft.get(
            "production_status"
        )
        ==
        "READY_FOR_DRAFT_WRITE"
    ]


    print()
    print(
        "READY_FOR_DRAFT_WRITE:",
        len(ready)
    )


    if not ready:
        return None


    return ready[0]


# ============================================================
# SPAN FIELD DEBUG
# ============================================================

def dump_span_fields(page):

    print()
    print("=" * 70)
    print("SPAN POLJA")
    print("=" * 70)


    # Obični input/select/textarea elementi
    elements = page.locator(
        "input, textarea, select"
    )


    print(
        "input/textarea/select:",
        elements.count()
    )


    for i in range(
        elements.count()
    ):

        el = elements.nth(i)

        try:

            data = el.evaluate(
                """
                el => ({
                    tag: el.tagName,
                    type: el.type || "",
                    id: el.id || "",
                    name: el.name || "",
                    value: el.value || "",
                    placeholder: el.placeholder || "",
                    ariaLabel:
                        el.getAttribute("aria-label") || "",
                    dataRpa:
                        el.getAttribute("data-rpa") || "",
                    dataView:
                        el.getAttribute("data-view") || "",
                    className:
                        typeof el.className === "string"
                        ? el.className
                        : ""
                })
                """
            )

            print()
            print(
                f"[{i}] {data}"
            )

        except Exception as e:

            print(
                f"[{i}] GREŠKA: {e}"
            )


    # --------------------------------------------------------
    # BONUS:
    # clickable dropdown elementi koje SPAN možda koristi
    # --------------------------------------------------------

    print()
    print("=" * 70)
    print("POTENCIJALNI DROPDOWN / BUTTON ELEMENTI")
    print("=" * 70)


    candidates = page.locator(
        """
        button,
        [role="combobox"],
        [role="listbox"],
        [data-rpa],
        .select2-selection,
        .dropdown-toggle
        """
    )


    count = min(
        candidates.count(),
        150
    )


    print(
        "Kandidata:",
        candidates.count()
    )


    for i in range(count):

        el = candidates.nth(i)

        try:

            data = el.evaluate(
                """
                el => ({
                    tag: el.tagName,
                    text:
                        (el.innerText || "")
                        .trim()
                        .slice(0, 200),
                    id: el.id || "",
                    role:
                        el.getAttribute("role") || "",
                    ariaLabel:
                        el.getAttribute("aria-label") || "",
                    dataRpa:
                        el.getAttribute("data-rpa") || "",
                    className:
                        typeof el.className === "string"
                        ? el.className
                        : ""
                })
                """
            )

            if (
                data["text"]
                or data["dataRpa"]
                or data["ariaLabel"]
            ):

                print()
                print(
                    f"[{i}] {data}"
                )

        except Exception:
            pass


def dump_target_select_options(page):

    print()
    print("=" * 70)
    print("TARGET SPAN SELECT OPCIJE")
    print("=" * 70)

    targets = [
        "category-type",
        "service",
        "category",
        "priority-type",
        "assignment-group",
    ]

    for data_rpa in targets:

        print()
        print("-" * 70)
        print("FIELD:", data_rpa)
        print("-" * 70)

        select = page.locator(
            f'select[data-rpa="{data_rpa}"]'
        ).first

        if select.count() == 0:
            print("NIJE PRONAĐEN")
            continue

        try:

            options = select.locator(
                "option"
            )

            print(
                "Broj opcija:",
                options.count()
            )

            for i in range(
                options.count()
            ):

                option = options.nth(i)

                value = (
                    option.get_attribute(
                        "value"
                    )
                    or ""
                )

                text = (
                    option.inner_text()
                    or ""
                ).strip()

                selected = (
                    option.is_checked()
                    if option.get_attribute(
                        "type"
                    )
                    else False
                )

                print(
                    f"[{i}] "
                    f"value={value!r} "
                    f"text={text!r}"
                )

        except Exception as e:

            print(
                "GREŠKA:",
                e
            )

# ============================================================
# CONTINUE PIPELINE USING EXISTING BROWSER SESSION
# ============================================================

def continue_after_scrape(
    page,
    context
):

    print()
    print("=" * 70)
    print("NASTAVLJAM PIPELINE U ISTOJ SPAN SESIJI")
    print("=" * 70)


    # ========================================================
    # AI OBRADA
    # ========================================================

    run_ai_pipeline()


    # ========================================================
    # PRVI READY DRAFT
    # ========================================================

    draft = get_first_ready_draft()


    if draft is None:

        print(
            "Nema READY draftova."
        )

        return


    draft_id = str(
        draft.get(
            "draft_id",
            ""
        )
    ).strip()


    print()
    print("=" * 70)
    print("TESTIRAM POVRATAK U SPAN")
    print("=" * 70)

    print(
        "Draft ID:",
        draft_id
    )

    print(
        "Title:",
        draft.get(
            "title",
            ""
        )
    )

    print()

    print(
        "AI Ticket Type:",
        draft.get(
            "ai_ticket_type"
        )
    )

    print(
        "AI Service:",
        draft.get(
            "ai_service"
        )
    )

    print(
        "AI Category:",
        draft.get(
            "ai_category"
        )
    )

    print(
        "AI Priority:",
        draft.get(
            "ai_priority"
        )
    )

    print(
        "AI Assignment Group:",
        draft.get(
            "ai_assignment_group"
        )
    )


    # ========================================================
    # ISTI PAGE / ISTI CONTEXT
    # ========================================================

    url = (
        "https://servicedesk.valamar.com/"
        f"#/ticket/draft/edit/{draft_id}"
    )


    print()
    print(
        "Otvaram u ISTOJ browser sesiji:"
    )

    print(
        url
    )


    page.goto(
        url,
        wait_until="domcontentloaded",
        timeout=60_000
    )

    page.wait_for_timeout(
        5000
    )


    print()
    print(
        "FINAL URL:",
        page.url
    )


    # Ovo sada NE SMIJE završiti na Microsoft loginu.
    if "login.microsoftonline.com" in page.url:

        print()
        print(
            "GREŠKA: čak je i postojeća "
            "browser sesija izgubila login."
        )

        return


    if "/login" in page.url:

        print()
        print(
            "GREŠKA: SPAN je vratio login."
        )

        return


    print()
    print(
        "AUTH SESSION JE OSTALA ŽIVA ✅"
    )


    # ========================================================
    # SAMO DEBUG POLJA
    # ========================================================

    dump_span_fields(
        page
    )

    dump_target_select_options(
        page
    )


    print()
    print("=" * 70)
    print("DRY RUN ZAVRŠEN")
    print("=" * 70)

    print(
        "NIŠTA NIJE PROMIJENJENO U SPAN-U."
    )