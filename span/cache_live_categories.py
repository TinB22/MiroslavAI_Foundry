from pathlib import Path
import argparse
import json
import re

from playwright.sync_api import sync_playwright


BASE_DIR = Path(__file__).resolve().parent.parent
PROFILE_DIR = BASE_DIR / "span_browser_profile"
OUTPUT_FILE = BASE_DIR / "config" / "span_live_category_map.json"

SPAN_BASE = "https://servicedesk.valamar.com"
PAGE_TIMEOUT = 30_000


def norm(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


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


def choose_ticket_type(page, target):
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
        txt = norm(options.nth(i).inner_text(timeout=2000))
        if txt.casefold() == target.casefold():
            options.nth(i).click()
            page.wait_for_timeout(300)
            print("Ticket type:", txt)
            return

    raise RuntimeError(f"Ticket type '{target}' nije pronađen.")


def choose_service(page, target):
    field = page.locator('select[data-rpa="service"]').first

    field.wait_for(state="attached", timeout=30_000)

    for _ in range(40):
        if not field.is_disabled():
            break
        page.wait_for_timeout(250)

    container = get_select2_container(field)

    if container is None:
        raise RuntimeError("Service Select2 nije pronađen.")

    container.locator(".select2-selection").first.click()
    page.wait_for_timeout(250)

    search = page.locator(".select2-search__field:visible")
    if search.count() > 0:
        search.last.fill(target)
        page.wait_for_timeout(700)

    options = page.locator(
        ".select2-results__option:visible:not([aria-disabled='true'])"
    )

    exact = options.filter(
        has_text=re.compile(
            rf"^\s*{re.escape(target)}\s*$",
            re.I,
        )
    )

    if exact.count() == 0:
        raise RuntimeError(f"Service '{target}' nije pronađen.")

    exact.first.click()
    page.wait_for_timeout(900)
    print("Service:", target)


def read_categories(page):
    field = page.locator('select[data-rpa="category"]').first

    for _ in range(40):
        if not field.is_disabled():
            break
        page.wait_for_timeout(250)

    if field.is_disabled():
        raise RuntimeError("Category je i dalje disabled.")

    container = get_select2_container(field)

    if container is None:
        raise RuntimeError("Category Select2 nije pronađen.")

    container.locator(".select2-selection").first.click()
    page.wait_for_timeout(500)

    options = page.locator(
        ".select2-results__option:visible:not([aria-disabled='true'])"
    )

    categories = []

    for i in range(min(options.count(), 200)):
        try:
            txt = norm(options.nth(i).inner_text(timeout=1000))
        except Exception:
            continue

        if not txt:
            continue

        if txt.casefold() == "no records available.":
            continue

        if txt not in categories:
            categories.append(txt)

    page.keyboard.press("Escape")
    return categories


def load_existing():
    if not OUTPUT_FILE.exists():
        return {}

    with OUTPUT_FILE.open("r", encoding="utf-8") as f:
        data = json.load(f)

    return data if isinstance(data, dict) else {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--draft", required=True)
    parser.add_argument("--ticket-type", required=True, choices=["Incident", "Request", "Change"])
    parser.add_argument("--service", required=True)
    args = parser.parse_args()

    draft_url = f"{SPAN_BASE}/#/ticket/draft/edit/{args.draft}"

    print("=" * 70)
    print("SPAN LIVE CATEGORY CACHE")
    print("=" * 70)
    print("Draft:", args.draft)
    print("Ticket type:", args.ticket_type)
    print("Service:", args.service)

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

            page.locator(
                'button[data-rpa="create-ticket"]:visible'
            ).first.click()

            page.wait_for_timeout(500)

            choose_ticket_type(page, args.ticket_type)

            page.locator(
                'button[data-rpa="promote-confirm"]'
            ).first.click()

            page.wait_for_url(
                re.compile(r"/#/ticket/-1/editor"),
                timeout=30_000,
            )

            choose_service(page, args.service)

            categories = read_categories(page)

            print()
            print("LIVE CATEGORIES:")
            for category in categories:
                print("-", category)

            if not categories:
                raise RuntimeError("Nije pronađena nijedna live kategorija.")

            data = load_existing()

            ticket_type_map = data.setdefault(args.ticket_type, {})
            ticket_type_map[args.service] = categories

            OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

            with OUTPUT_FILE.open("w", encoding="utf-8") as f:
                json.dump(
                    data,
                    f,
                    ensure_ascii=False,
                    indent=2,
                )

            print()
            print("Spremljeno:")
            print(OUTPUT_FILE)

            print()
            print("SAVE NIJE KLIKNUT.")
            input("Klikni Cancel u SPAN-u, zatim ENTER ovdje...")

        finally:
            try:
                context.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
