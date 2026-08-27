from pathlib import Path
from datetime import datetime
import json
import re
from playwright.sync_api import sync_playwright

BASE_DIR = Path(__file__).resolve().parent.parent
PROFILE_DIR = BASE_DIR / "span_browser_profile"
DECISION_FILE = (
    BASE_DIR
    / "data"
    / "ai_decision_latest.json"
)
DEBUG_DIR = BASE_DIR / "results" / "span_debug"
RUN_LOG_DIR = BASE_DIR / "results" / "span_writer_runs"

DEBUG_DIR.mkdir(parents=True, exist_ok=True)
RUN_LOG_DIR.mkdir(parents=True, exist_ok=True)

SPAN_BASE = "https://servicedesk.valamar.com"
PAGE_TIMEOUT = 30_000


def norm(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def shot(page, name):
    path = DEBUG_DIR / name
    page.screenshot(path=str(path), full_page=True)
    print(f"Screenshot: {path}")


def load_decision():
    with DECISION_FILE.open("r", encoding="utf-8") as f:
        d = json.load(f)

    required = [
        "draft_id", "ticket_type", "service", "category",
        "asset", "security_ticket", "priority", "type", "assignee"
    ]

    missing = [k for k in required if k not in d]
    if missing:
        raise RuntimeError("Nedostaju polja: " + ", ".join(missing))

    d["priority"] = int(d["priority"])

    if d["ticket_type"] not in {"Incident", "Request", "Change"}:
        raise RuntimeError("Neispravan ticket_type")

    if d["priority"] not in {1, 2, 3, 4, 5}:
        raise RuntimeError("Priority mora biti 1-5")

    if not isinstance(d["security_ticket"], bool):
        raise RuntimeError("security_ticket mora biti true/false")

    return d


def save_run_log(decision, status, error=None):
    payload = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "draft_id": str(decision["draft_id"]),
        "status": status,
        "saved": False,
        "decision": decision,
    }

    if error:
        payload["error"] = str(error)

    path = RUN_LOG_DIR / (
        f"{decision['draft_id']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    )

    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print("Run log:", path)


def get_select2_container(select_locator):
    for xpath in [
        "following-sibling::span[contains(@class,'select2-container')][1]",
        "preceding-sibling::span[contains(@class,'select2-container')][1]",
    ]:
        loc = select_locator.locator(f"xpath={xpath}")
        if loc.count() > 0:
            return loc.first

    parent = select_locator.locator("xpath=parent::*").first
    loc = parent.locator(".select2-container").first
    return loc if loc.count() > 0 else None


def select_span_value(page, data_rpa, target, wait_ms=700):
    print("\n" + "=" * 70)
    print(f"POSTAVLJAM {data_rpa}: {target}")
    print("=" * 70)

    field = page.locator(
        f'select[data-rpa="{data_rpa}"]'
    ).first

    if field.count() == 0:
        raise RuntimeError(
            f"Nema polja {data_rpa}"
        )

    # Čekamo da SPAN omogući polje.
    # Ovo je bitno npr. za Category nakon odabira Servicea.
    for _ in range(40):
        if not field.is_disabled():
            break

        page.wait_for_timeout(250)

    if field.is_disabled():
        raise RuntimeError(
            f"Polje {data_rpa} je disabled"
        )

    container = get_select2_container(field)

    if container is None:
        raise RuntimeError(
            f"Nema Select2 containera za {data_rpa}"
        )

    # Otvori dropdown
    container.locator(
        ".select2-selection"
    ).first.click()

    page.wait_for_timeout(250)

    # Ako postoji Select2 search box, tražimo target.
    search = page.locator(
        ".select2-search__field:visible"
    )

    if search.count() > 0:
        search.last.fill(str(target))
        page.wait_for_timeout(700)

    options = page.locator(
        ".select2-results__option"
        ":visible"
        ":not([aria-disabled='true'])"
    )

    # --------------------------------------------------------
    # 1. EXACT MATCH
    #
    # Ne iteriramo kroz cijelu listu jer Select2 može
    # dinamički promijeniti DOM dok čitamo rezultate.
    # --------------------------------------------------------

    exact = options.filter(
        has_text=re.compile(
            rf"^\s*{re.escape(str(target))}\s*$",
            re.I,
        )
    )

    if exact.count() > 0:
        chosen = exact.first

        txt = norm(
            chosen.inner_text(timeout=3000)
        )

        print("Exact match:", txt)

        chosen.click()

        page.wait_for_timeout(wait_ms)

        print(
            f"{data_rpa} postavljen:",
            txt,
        )

        return txt

    # --------------------------------------------------------
    # 2. FALLBACK
    #
    # Ako exact nije pronađen, uzmemo samo mali snapshot
    # trenutno vidljivih rezultata.
    # --------------------------------------------------------

    texts = []

    count = min(
        options.count(),
        20,
    )

    for i in range(count):
        try:
            option = options.nth(i)

            txt = norm(
                option.inner_text(
                    timeout=1000
                )
            )

            if txt:
                texts.append(
                    (i, txt)
                )
                print(f"[{i}] {txt}")

        except Exception:
            # Select2 je možda upravo promijenio DOM.
            continue

    matches = [
        (i, txt)
        for i, txt in texts
        if str(target).casefold()
        in txt.casefold()
    ]

    if len(matches) == 1:
        index, txt = matches[0]

        try:
            options.nth(index).click(
                timeout=3000
            )
        except Exception:
            # DOM se možda ponovno promijenio.
            # Tražimo element još jednom po tekstu.
            refreshed = page.locator(
                ".select2-results__option"
                ":visible"
                ":not([aria-disabled='true'])"
            ).filter(
                has_text=re.compile(
                    re.escape(txt),
                    re.I,
                )
            )

            if refreshed.count() == 0:
                page.keyboard.press("Escape")

                raise RuntimeError(
                    f"Opcija '{txt}' nestala "
                    f"iz Select2 dropdowna"
                )

            refreshed.first.click()

        page.wait_for_timeout(wait_ms)

        print(
            f"{data_rpa} postavljen:",
            txt,
        )

        return txt

    page.keyboard.press("Escape")

    raise RuntimeError(
        f"Nema jednoznačnog matcha za "
        f"{data_rpa}='{target}'. "
        f"Vidljive opcije="
        f"{[txt for _, txt in texts]}"
    )


def select_ticket_type(page, target):
    page.locator(
        'button[data-rpa="promote-confirm"]'
    ).first.wait_for(state="visible", timeout=10_000)

    combo = page.locator(
        '.select2-selection[role="combobox"]:visible'
    ).last
    combo.click()
    page.wait_for_timeout(250)

    options = page.locator(
        ".select2-results__option:visible:not([aria-disabled='true'])"
    )

    for i in range(options.count()):
        txt = norm(options.nth(i).inner_text())
        print(f"[{i}] {txt}")

        if txt.casefold() == target.casefold():
            options.nth(i).click()
            page.wait_for_timeout(300)
            print("ODABRANO:", target)
            return

    raise RuntimeError(f"Ticket type '{target}' nije pronađen")


def set_priority(page, value):
    print("\n" + "=" * 70)
    print(f"POSTAVLJAM PRIORITY: {value}")
    print("=" * 70)

    priority_input = page.locator(
        'input[data-role="prioritymatrix"]'
    ).first

    if priority_input.count() == 0:
        raise RuntimeError("Priority matrix input nije pronađen")

    button = page.locator(
        f'button[display-value="{value}"]:visible'
    ).first

    if button.count() == 0:
        raise RuntimeError(f"Priority {value} nije pronađen")

    button.click()
    page.wait_for_timeout(300)
    print("Priority postavljen:", value)


def set_checkbox_by_label(page, text, checked):
    labels = page.locator("label:visible")

    for i in range(labels.count()):
        label = labels.nth(i)

        if norm(label.inner_text()).casefold() != text.casefold():
            continue

        for_attr = label.get_attribute("for")

        if for_attr:
            box = page.locator(f'#{for_attr}').first
        else:
            group = label.locator("xpath=parent::*")
            box = group.locator('input[type="checkbox"]').first

        if box.count() == 0:
            raise RuntimeError(f"Checkbox '{text}' nije pronađen")

        if box.is_checked() != checked:
            label.click()
            page.wait_for_timeout(200)

        print(f"{text}: {box.is_checked()}")
        return

    raise RuntimeError(f"Label '{text}' nije pronađen")


def set_type(page, target):
    print()
    print("=" * 70)
    print(f"POSTAVLJAM TYPE: {target}")
    print("=" * 70)

    label = page.locator(
        "label:visible"
    ).filter(
        has_text=re.compile(
            r"^\s*Type\s*$",
            re.I,
        )
    ).first

    # Request forma očito nema Type.
    if label.count() == 0:
        print(
            "Type polje ne postoji na ovoj ticket formi."
        )
        print(
            "SKIP - Type se neće postavljati."
        )
        return None

    group = label.locator(
        "xpath=ancestor::*"
        "[contains(@class,'form-group')][1]"
    )

    if group.count() == 0:
        group = label.locator(
            "xpath=parent::*"
        )

    combo = group.locator(
        ".select2-selection"
        "[role='combobox']"
    ).first

    if combo.count() == 0:
        print(
            "Type label postoji, "
            "ali combobox nije pronađen."
        )
        print(
            "SKIP - Type se neće postavljati."
        )
        return None

    combo.click()

    page.wait_for_timeout(
        250
    )

    search = page.locator(
        ".select2-search__field:visible"
    )

    if search.count() > 0:
        search.last.fill(
            target
        )

        page.wait_for_timeout(
            400
        )

    options = page.locator(
        ".select2-results__option:visible"
        ":not([aria-disabled='true'])"
    )

    for i in range(
        options.count()
    ):

        try:
            txt = norm(
                options.nth(i).inner_text(
                    timeout=1000
                )
            )
        except Exception:
            continue

        print(
            f"[{i}] {txt}"
        )

        if (
            txt.casefold()
            ==
            target.casefold()
        ):

            options.nth(i).click()

            page.wait_for_timeout(
                300
            )

            print(
                "Type postavljen:",
                txt
            )

            return txt

    page.keyboard.press(
        "Escape"
    )

    print(
        f"Type '{target}' nije ponuđen."
    )
    print(
        "SKIP - writer nastavlja dalje."
    )

    return None


def set_assignee(page, target):
    print("\n" + "=" * 70)
    print(f"POSTAVLJAM ASSIGNEE: {target}")
    print("=" * 70)

    label = page.locator("label:visible").filter(
        has_text=re.compile(r"^\s*Assignee\s*$", re.I)
    ).first

    if label.count() == 0:
        raise RuntimeError("Assignee label nije pronađen")

    root = label.locator("xpath=parent::*")
    combo = root.locator(
        ".select2-selection[role='combobox']"
    ).first

    if combo.count() == 0:
        parent = root
        for _ in range(6):
            combo = parent.locator(
                ".select2-selection[role='combobox']"
            ).first
            if combo.count() > 0:
                break
            parent = parent.locator("xpath=parent::*")

    if combo.count() == 0:
        raise RuntimeError("Assignee combobox nije pronađen")

    search_target = str(target)

    if search_target.casefold().startswith("l1:"):
        search_target = search_target.split(":", 1)[1].strip()

    combo.click()
    page.wait_for_timeout(300)

    search = page.locator(".select2-search__field:visible")
    if search.count() > 0:
        search.last.fill(search_target)
        page.wait_for_timeout(900)

    options = page.locator(
        ".select2-results__option:visible:not([aria-disabled='true'])"
    )

    texts = []
    for i in range(options.count()):
        txt = norm(options.nth(i).inner_text())
        texts.append(txt)
        print(f"[{i}] {txt}")

    for i, txt in enumerate(texts):
        if txt.casefold() == str(target).casefold():
            options.nth(i).click()
            page.wait_for_timeout(350)
            print("Assignee postavljen:", txt)
            return txt

    for i, txt in enumerate(texts):
        if search_target.casefold() in txt.casefold():
            options.nth(i).click()
            page.wait_for_timeout(350)
            print("Assignee postavljen:", txt)
            return txt

    page.keyboard.press("Escape")
    raise RuntimeError(f"Assignee '{target}' nije pronađen")


def fill_ticket(page, decision):
    draft_id = str(decision["draft_id"])
    draft_url = f"{SPAN_BASE}/#/ticket/draft/edit/{draft_id}"

    print("\n" + "=" * 70)
    print("OTVARAM DRAFT")
    print("=" * 70)
    print("Draft:", draft_id)

    page.goto(
        draft_url,
        wait_until="domcontentloaded",
        timeout=60_000,
    )

    page.locator(
        'input[data-rpa="title"]:visible'
    ).first.wait_for(
        state="visible",
        timeout=60_000,
    )

    shot(page, "writer_01_draft.png")

    page.locator(
        'button[data-rpa="create-ticket"]:visible'
    ).first.click()
    page.wait_for_timeout(600)

    select_ticket_type(page, decision["ticket_type"])

    page.locator(
        'button[data-rpa="promote-confirm"]'
    ).first.click()

    page.wait_for_url(
        re.compile(r"/#/ticket/-1/editor"),
        timeout=30_000,
    )

    page.locator(
        'select[data-rpa="service"]'
    ).first.wait_for(
        state="attached",
        timeout=30_000,
    )

    page.wait_for_timeout(700)

    select_span_value(page, "service", decision["service"])
    select_span_value(page, "category", decision["category"])
    select_span_value(page, "asset", decision["asset"])

    try:
        set_checkbox_by_label(
            page,
            "Security ticket",
            decision["security_ticket"],
        )
    except Exception as e:
        print("UPOZORENJE Security ticket:", e)

    set_priority(page, decision["priority"])
    set_type(page, decision["type"])
    final_assignee = set_assignee(page, decision["assignee"])

    shot(page, "writer_02_filled.png")

    save = page.locator(
        'button[data-rpa="save"]'
    ).first

    print("\n" + "=" * 70)
    print("WRITER FINAL")
    print("=" * 70)
    print("Save found:", save.count())

    if save.count() > 0:
        print("Save disabled:", save.is_disabled())

    print("SAVE NIJE KLIKNUT.")

    return final_assignee


def main():

    decision = load_decision()

    allowed_ids = {
        "179296",
        "179295",
    }

    if str(decision["draft_id"]) not in allowed_ids:
        raise RuntimeError(
            f"DEV SAFETY STOP: draft {decision['draft_id']} "
            "nije dozvoljen za DEV writer."
        )

    print("\nDecision file:")
    print(DECISION_FILE)

    print(
        json.dumps(
            decision,
            ensure_ascii=False,
            indent=2,
        )
    )

    error = None

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            no_viewport=True,
            args=["--start-maximized"],
        )

        page = context.pages[0] if context.pages else context.new_page()
        page.set_default_timeout(PAGE_TIMEOUT)

        try:
            final_assignee = fill_ticket(page, decision)

            print("Final assignee:", final_assignee)

            save_run_log(
                decision,
                "FORM_FILLED",
            )

        except Exception as e:
            error = e

            print("\n" + "=" * 70)
            print("WRITER GREŠKA")
            print("=" * 70)
            print(type(e).__name__ + ":", e)

            try:
                shot(page, "writer_ERROR.png")
            except Exception:
                pass

            save_run_log(
                decision,
                "ERROR",
                error=e,
            )

        print("\n" + "=" * 70)
        print("CHROMIUM OSTAVLJAM OTVOREN")
        print("=" * 70)

        if error is None:
            print("Pregledaj popunjeni ticket.")
        else:
            print("Pregledaj gdje je writer stao.")

        print("SAVE NEMOJ KLIKATI.")
        print("Ručno klikni CANCEL.")

        input(
            "\nNakon Cancela pritisni ENTER za zatvaranje Chromiuma..."
        )

        try:
            context.close()
        except Exception:
            # Browser je možda korisnik već ručno zatvorio.
            pass


if __name__ == "__main__":
    main()
