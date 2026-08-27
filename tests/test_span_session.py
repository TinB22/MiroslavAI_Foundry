from pathlib import Path
from playwright.sync_api import sync_playwright


BASE_DIR = Path(__file__).resolve().parent.parent

PROFILE_DIR = (
    BASE_DIR
    / "span_browser_profile"
)

URL = (
    "https://servicedesk.valamar.com/"
    "#/ticket/draft/list?filter=new"
)


def main():

    with sync_playwright() as p:

        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            no_viewport=True
        )

        page = (
            context.pages[0]
            if context.pages
            else context.new_page()
        )

        page.goto(
            URL,
            wait_until="domcontentloaded",
            timeout=60_000
        )

        page.wait_for_timeout(
            3000
        )

        print("=" * 70)
        print("SPAN SESSION TEST")
        print("=" * 70)

        print(
            "URL:",
            page.url
        )

        print(
            "TITLE:",
            page.title()
        )

        print(
            "DRAFT GRID:",
            page.locator(
                '[data-rpa="ticket-drafts-grid"]'
            ).count()
        )

        print(
            "LOGIN PAGE:",
            "login" in page.url.lower()
        )

        input(
            "\nENTER za zatvaranje..."
        )

        context.close()


if __name__ == "__main__":
    main()