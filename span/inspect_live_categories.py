from pathlib import Path
import re

from playwright.sync_api import sync_playwright


BASE_DIR = Path(__file__).resolve().parent.parent
PROFILE_DIR = BASE_DIR / "span_browser_profile"

SPAN_BASE = "https://servicedesk.valamar.com"

DRAFT_ID = "179296"
TICKET_TYPE = "Request"
SERVICE = "Email"

PAGE_TIMEOUT = 30_000


def norm(text):
    return re.sub(
        r"\s+",
        " ",
        (text or "")
    ).strip()


def get_select2_container(select_locator):

    for xpath in [
        "following-sibling::span"
        "[contains(@class,'select2-container')][1]",

        "preceding-sibling::span"
        "[contains(@class,'select2-container')][1]",
    ]:

        loc = select_locator.locator(
            f"xpath={xpath}"
        )

        if loc.count() > 0:
            return loc.first

    parent = select_locator.locator(
        "xpath=parent::*"
    ).first

    loc = parent.locator(
        ".select2-container"
    ).first

    if loc.count() > 0:
        return loc

    return None


def choose_ticket_type(
    page,
    target,
):

    page.locator(
        'button[data-rpa="promote-confirm"]'
    ).first.wait_for(
        state="visible",
        timeout=10_000
    )

    combo = page.locator(
        '.select2-selection'
        '[role="combobox"]:visible'
    ).last

    combo.click()

    page.wait_for_timeout(
        300
    )

    options = page.locator(
        ".select2-results__option:visible"
        ":not([aria-disabled='true'])"
    )

    for i in range(
        options.count()
    ):

        txt = norm(
            options.nth(i).inner_text()
        )

        print(
            f"Ticket type [{i}] {txt}"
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

            return

    raise RuntimeError(
        f"Nema Ticket Type: {target}"
    )


def choose_service(
    page,
    target,
):

    field = page.locator(
        'select[data-rpa="service"]'
    ).first

    field.wait_for(
        state="attached",
        timeout=30_000
    )

    container = get_select2_container(
        field
    )

    if container is None:
        raise RuntimeError(
            "Service Select2 nije pronađen."
        )

    container.locator(
        ".select2-selection"
    ).first.click()

    page.wait_for_timeout(
        300
    )

    search = page.locator(
        ".select2-search__field:visible"
    )

    if search.count() > 0:

        search.last.fill(
            target
        )

        page.wait_for_timeout(
            700
        )

    exact = page.locator(
        ".select2-results__option:visible"
        ":not([aria-disabled='true'])"
    ).filter(
        has_text=re.compile(
            rf"^\s*{re.escape(target)}\s*$",
            re.I
        )
    )

    if exact.count() == 0:
        raise RuntimeError(
            f"Service '{target}' nije pronađen."
        )

    exact.first.click()

    page.wait_for_timeout(
        1000
    )

    print(
        "Service postavljen:",
        target
    )


def dump_options(
    page,
    label,
):

    options = page.locator(
        ".select2-results__option:visible"
    )

    print()
    print("-" * 70)
    print(label)
    print("-" * 70)

    print(
        "Broj opcija:",
        options.count()
    )

    for i in range(
        min(options.count(), 100)
    ):

        try:

            txt = norm(
                options.nth(i).inner_text(
                    timeout=1000
                )
            )

            print(
                f"[{i}] {txt}"
            )

        except Exception:
            pass


def test_category_search(
    page,
    category_field,
    query,
):

    container = get_select2_container(
        category_field
    )

    if container is None:
        raise RuntimeError(
            "Category Select2 nije pronađen."
        )

    container.locator(
        ".select2-selection"
    ).first.click()

    page.wait_for_timeout(
        400
    )

    search = page.locator(
        ".select2-search__field:visible"
    )

    if search.count() > 0:

        search.last.fill(
            query
        )

        page.wait_for_timeout(
            800
        )

    dump_options(
        page,
        f"CATEGORY SEARCH = {query!r}"
    )

    page.keyboard.press(
        "Escape"
    )

    page.wait_for_timeout(
        250
    )


def main():

    print("=" * 70)
    print("LIVE SPAN CATEGORY INSPECTOR")
    print("=" * 70)

    url = (
        f"{SPAN_BASE}/#/ticket/"
        f"draft/edit/{DRAFT_ID}"
    )

    with sync_playwright() as p:

        context = (
            p.chromium
            .launch_persistent_context(
                user_data_dir=str(
                    PROFILE_DIR
                ),
                headless=False,
                no_viewport=True,
                args=[
                    "--start-maximized"
                ]
            )
        )

        page = (
            context.pages[0]
            if context.pages
            else context.new_page()
        )

        page.set_default_timeout(
            PAGE_TIMEOUT
        )

        try:

            page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=60_000
            )

            page.locator(
                'input[data-rpa="title"]:visible'
            ).first.wait_for(
                state="visible",
                timeout=60_000
            )

            print(
                "Draft otvoren."
            )

            page.locator(
                'button[data-rpa="create-ticket"]:visible'
            ).first.click()

            page.wait_for_timeout(
                500
            )

            choose_ticket_type(
                page,
                TICKET_TYPE
            )

            page.locator(
                'button[data-rpa="promote-confirm"]'
            ).first.click()

            page.wait_for_url(
                re.compile(
                    r"/#/ticket/-1/editor"
                ),
                timeout=30_000
            )

            choose_service(
                page,
                SERVICE
            )

            category = page.locator(
                'select[data-rpa="category"]'
            ).first

            for _ in range(40):

                if not category.is_disabled():
                    break

                page.wait_for_timeout(
                    250
                )

            print()
            print(
                "Category disabled:",
                category.is_disabled()
            )

            # ------------------------------------------------
            # TESTIRAMO RAZLIČITE SEARCH VARIJANTE
            # ------------------------------------------------

            for query in [
                "",
                "Mailbox",
                "Create",
                "Modify",
                "Delete",
                "mail",
            ]:

                test_category_search(
                    page,
                    category,
                    query
                )

            print()
            print("=" * 70)
            print("INSPECTION GOTOV")
            print("=" * 70)

            print()
            print(
                "SAVE NIJE KLIKNUT."
            )

            input(
                "\nKlikni Cancel u SPAN-u, "
                "zatim ENTER ovdje..."
            )

        finally:

            try:
                context.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()