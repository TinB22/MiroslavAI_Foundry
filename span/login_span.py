from pathlib import Path
from playwright.sync_api import sync_playwright


BASE_DIR = Path(__file__).resolve().parent.parent

PROFILE_DIR = (
    BASE_DIR
    / "span_browser_profile"
)

SPAN_URL = (
    "https://servicedesk.valamar.com/"
    "#/ticket/draft/list?filter=new"
)


def main():

    print("=" * 70)
    print("SPAN LOGIN - WINDOWS")
    print("=" * 70)

    PROFILE_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    with sync_playwright() as p:

        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            no_viewport=True,
            args=[
                "--start-maximized",
            ]
        )

        page = (
            context.pages[0]
            if context.pages
            else context.new_page()
        )

        print()
        print("Otvaram SPAN...")

        page.goto(
            SPAN_URL,
            wait_until="domcontentloaded",
            timeout=60_000
        )

        print()
        print(
            "Prijavi se ručno ako SPAN/Microsoft "
            "zatraži login."
        )

        print(
            "Kad vidiš New ticket drafts, "
            "vrati se u terminal."
        )

        input(
            "\nPritisni ENTER tek kad je login gotov..."
        )

        page.wait_for_timeout(
            2000
        )

        print()
        print("=" * 70)
        print("SESSION CHECK")
        print("=" * 70)

        print(
            "URL:",
            page.url
        )

        print(
            "TITLE:",
            page.title()
        )

        draft_grid = page.locator(
            '[data-rpa="ticket-drafts-grid"]'
        )

        print(
            "DRAFT GRID:",
            draft_grid.count()
        )

        print()
        print(
            "Session ostaje spremljen u:"
        )

        print(
            PROFILE_DIR
        )

        input(
            "\nENTER za zatvaranje Chromiuma..."
        )

        context.close()


if __name__ == "__main__":
    main()