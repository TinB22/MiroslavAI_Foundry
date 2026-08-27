from pathlib import Path
from playwright.sync_api import sync_playwright
import re

BASE_DIR = Path(__file__).resolve().parent.parent
PROFILE_DIR = BASE_DIR / "span_browser_profile"
DEBUG_DIR = BASE_DIR / "results" / "span_debug"
DEBUG_DIR.mkdir(parents=True, exist_ok=True)

SPAN_BASE = "https://servicedesk.valamar.com"
DRAFT_ID = "179295"

TICKET_TYPE = "Incident"
SERVICE = "AD (Active Directory)"
CATEGORY = "Problem sa prijavom na računalo"
ASSET = "ASSET NOT ADMINISTERED"
PRIORITY = 3
TYPE_VALUE = "Not applicable"

PAGE_TIMEOUT = 30_000


def norm(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def shot(page, name):
    path = DEBUG_DIR / name
    page.screenshot(path=str(path), full_page=True)
    print(f"Screenshot: {path}")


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
    print()
    print("=" * 70)
    print(f"POSTAVLJAM {data_rpa}: {target}")
    print("=" * 70)

    field = page.locator(f'select[data-rpa="{data_rpa}"]').first

    if field.count() == 0:
        raise RuntimeError(f"Nema polja {data_rpa}")

    for _ in range(40):
        if not field.is_disabled():
            break
        page.wait_for_timeout(250)

    if field.is_disabled():
        raise RuntimeError(f"Polje {data_rpa} je disabled")

    container = get_select2_container(field)
    if container is None:
        raise RuntimeError(f"Nema Select2 containera za {data_rpa}")

    container.locator(".select2-selection").first.click()
    page.wait_for_timeout(250)

    search = page.locator(".select2-search__field:visible")
    if search.count() > 0:
        search.last.fill(target)
        page.wait_for_timeout(600)

    options = page.locator(
        ".select2-results__option:visible:not([aria-disabled='true'])"
    )

    texts = []
    for i in range(options.count()):
        txt = norm(options.nth(i).inner_text())
        texts.append(txt)
        print(f"[{i}] {txt}")

    chosen = None

    for i, txt in enumerate(texts):
        if txt.casefold() == target.casefold():
            chosen = options.nth(i)
            break

    if chosen is None:
        contains = [(i, t) for i, t in enumerate(texts)
                    if target.casefold() in t.casefold()]
        if len(contains) == 1:
            chosen = options.nth(contains[0][0])

    if chosen is None:
        page.keyboard.press("Escape")
        raise RuntimeError(
            f"Nema matcha za {data_rpa}='{target}'. Opcije={texts[:25]}"
        )

    chosen.click()
    page.wait_for_timeout(wait_ms)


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
    print()
    print("=" * 70)
    print(f"POSTAVLJAM PRIORITY: {value}")
    print("=" * 70)

    priority_input = page.locator(
        'input[data-role="prioritymatrix"]'
    ).first

    if priority_input.count() == 0:
        raise RuntimeError(
            "Priority matrix input nije pronađen."
        )

    # Priority buttoni se nalaze u istom priority matrix bloku.
    container = priority_input.locator(
        "xpath=parent::*"
    )

    # SPAN koristi atribut display-value, NE data-display-value.
    button = container.locator(
        f'button[display-value="{value}"]'
    ).first

    # Ako je struktura malo dublja, proširi search na ancestor.
    if button.count() == 0:

        container = priority_input.locator(
            "xpath=ancestor::*"
            "[contains(@class,'form-group')][1]"
        )

        button = container.locator(
            f'button[display-value="{value}"]'
        ).first

    # Zadnji fallback preko cijele stranice.
    if button.count() == 0:

        button = page.locator(
            f'button[display-value="{value}"]:visible'
        ).first

    print(
        "Priority button found:",
        button.count()
    )

    if button.count() == 0:
        raise RuntimeError(
            f"Priority {value} nije pronađen."
        )

    print(
        "Button text:",
        button.inner_text()
    )

    button.click()

    page.wait_for_timeout(
        300
    )

    print(
        "Priority postavljen:",
        value
    )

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


def set_type_not_applicable(page):
    print()
    print("=" * 70)
    print("POSTAVLJAM TYPE: Not applicable")
    print("=" * 70)

    label = page.locator("label:visible").filter(
        has_text=re.compile(r"^\s*Type\s*$", re.I)
    ).first

    if label.count() == 0:
        raise RuntimeError("Type label nije pronađen")

    group = label.locator(
        "xpath=ancestor::*[contains(@class,'form-group')][1]"
    )
    if group.count() == 0:
        group = label.locator("xpath=parent::*")

    combo = group.locator(
        ".select2-selection[role='combobox']"
    ).first

    if combo.count() == 0:
        raise RuntimeError("Type combobox nije pronađen")

    combo.click()
    page.wait_for_timeout(250)

    search = page.locator(".select2-search__field:visible")
    if search.count() > 0:
        search.last.fill(TYPE_VALUE)
        page.wait_for_timeout(400)

    options = page.locator(
        ".select2-results__option:visible:not([aria-disabled='true'])"
    )

    for i in range(options.count()):
        txt = norm(options.nth(i).inner_text())
        print(f"[{i}] {txt}")
        if txt.casefold() == TYPE_VALUE.casefold():
            options.nth(i).click()
            page.wait_for_timeout(300)
            return

    page.keyboard.press("Escape")
    raise RuntimeError("Type 'Not applicable' nije pronađen")


def get_description(page):

    # Glavni Froala editor.
    editors = page.locator(
        '.fr-element[contenteditable="true"]:visible'
    )

    print(
        "Visible description editora:",
        editors.count()
    )

    for i in range(
        editors.count()
    ):

        try:

            text = norm(
                editors.nth(i).inner_text()
            )

            if text:

                print(
                    "Description pronađen:",
                    text[:150]
                )

                return text

        except Exception:
            pass

    # Fallback - SPAN textarea.
    textareas = page.locator(
        'textarea[data-rpa="description"]'
    )

    for i in range(
        textareas.count()
    ):

        try:

            text = norm(
                textareas.nth(i).input_value()
            )

            if text:
                return text

        except Exception:
            pass

    return ""


def is_security_ticket(title, description):
    text = f"{title}\n{description}".casefold()

    keys = (
        "crowdstrike",
        "soc",
        "malicious activity",
        "malicious",
        "detected",
        "detection",
        "hostile ip",
        "security alert",
    )

    return any(k in text for k in keys)


def choose_assignee(title, description):
    text = f"{title}\n{description}".casefold()

    if (
        "eba" in text
        or ("opera gastro" in text and "razlik" in text)
    ):
        return "Ella Jurković Fabris"

    if (
        "operativna virga" in text
        or "mish-gastro" in text
        or "mish gastro" in text
        or "gastro" in text
        or "kasa" in text
        or "kase" in text
    ):
        return "Sara Pinezić"

    return "L1: AG IT Poreč"


def set_assignee(page, target):
    print()
    print("=" * 70)
    print(f"POSTAVLJAM ASSIGNEE: {target}")
    print("=" * 70)

    label = page.locator("label:visible").filter(
        has_text=re.compile(
            r"^\s*Assignee\s*$",
            re.I
        )
    ).first

    if label.count() == 0:
        raise RuntimeError(
            "Assignee label nije pronađen"
        )

    # ========================================================
    # PRONAĐI ASSIGNEE SELECT2
    # ========================================================

    root = label.locator(
        "xpath=parent::*"
    )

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

            parent = parent.locator(
                "xpath=parent::*"
            )

    if combo.count() == 0:
        raise RuntimeError(
            "Assignee combobox nije pronađen"
        )

    # ========================================================
    # PROČITAJ TRENUTNO POSTAVLJENOG ASSIGNEEA
    # ========================================================

    current_text = ""

    rendered = combo.locator(
        ".select2-selection__rendered"
    ).first

    if rendered.count() > 0:

        # 1. probaj normalni tekst
        try:

            current_text = norm(
                rendered.text_content()
            )

        except Exception:
            pass

        # 2. SPAN često stvarnu vrijednost drži
        #    u child elementu kroz title=""
        if not current_text:

            titled = rendered.locator(
                "[title]"
            )

            for i in range(
                titled.count()
            ):

                try:

                    title_value = (
                        titled.nth(i)
                        .get_attribute("title")
                        or ""
                    )

                    title_value = norm(
                        title_value
                    )

                    if title_value:

                        current_text = (
                            title_value
                        )

                        break

                except Exception:
                    pass

    # još jedan fallback
    if not current_text:

        try:

            current_text = norm(
                combo.text_content()
            )

        except Exception:
            pass

    print(
        "Trenutni Assignee:",
        repr(current_text)
    )

    # ========================================================
    # AKO JE VEĆ DOBAR -> NE DIRAJ
    # ========================================================

    if current_text:

        if (
            target.casefold()
            in current_text.casefold()
            or
            current_text.casefold()
            in target.casefold()
        ):

            print(
                "Assignee je već ispravno "
                "postavljen - ne diram dropdown."
            )

            return current_text

    # ========================================================
    # SEARCH TARGET
    # ========================================================

    search_target = target

    # Za L1 grupu tražimo samo naziv grupe.
    # SPAN search često ne voli "L1:" prefix.
    if target.casefold().startswith(
        "l1:"
    ):

        search_target = (
            target.split(
                ":",
                1
            )[1]
            .strip()
        )

    print(
        "Search target:",
        search_target
    )

    # ========================================================
    # OTVORI DROPDOWN
    # ========================================================

    combo.click()

    page.wait_for_timeout(
        300
    )

    search = page.locator(
        ".select2-search__field:visible"
    )

    if search.count() > 0:

        search.last.fill(
            search_target
        )

        page.wait_for_timeout(
            1000
        )

    options = page.locator(
        ".select2-results__option:visible"
        ":not([aria-disabled='true'])"
    )

    texts = []

    for i in range(
        options.count()
    ):

        txt = norm(
            options.nth(i).inner_text()
        )

        texts.append(
            txt
        )

        print(
            f"[{i}] {txt}"
        )

    # ========================================================
    # TOČAN MATCH
    # ========================================================

    for i, txt in enumerate(
        texts
    ):

        if (
            txt.casefold()
            ==
            target.casefold()
        ):

            options.nth(i).click()

            page.wait_for_timeout(
                400
            )

            print(
                "Assignee postavljen:",
                txt
            )

            return txt

    # ========================================================
    # PARTIAL MATCH
    # npr.
    # L1: AG IT Poreč
    # L1: AG IT Poreč Random
    # ========================================================

    for i, txt in enumerate(
        texts
    ):

        if (
            search_target.casefold()
            in txt.casefold()
        ):

            options.nth(i).click()

            page.wait_for_timeout(
                400
            )

            print(
                "Assignee postavljen:",
                txt
            )

            return txt

    # ========================================================
    # AKO SEARCH NIŠTA NE VRATI
    # pokušaj dropdown bez filtera
    # ========================================================

    no_records = (
        len(texts) == 1
        and
        "no records available"
        in texts[0].casefold()
    )

    if no_records:

        print(
            "Search nije vratio rezultat."
        )

        print(
            "Pokušavam bez search filtera..."
        )

        if search.count() > 0:

            search.last.fill(
                ""
            )

            page.wait_for_timeout(
                700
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
                f"[fallback {i}] {txt}"
            )

            if (
                search_target.casefold()
                in txt.casefold()
            ):

                options.nth(i).click()

                page.wait_for_timeout(
                    400
                )

                print(
                    "Assignee postavljen:",
                    txt
                )

                return txt

    page.keyboard.press(
        "Escape"
    )

    raise RuntimeError(
        f"Assignee '{target}' "
        "nije pronađen."
    )

def main():
    print("=" * 70)
    print("SPAN FULL TICKET FILL TEST")
    print("=" * 70)
    print("SAVE SE NEĆE KLIKNUTI.")
    print()

    url = f"{SPAN_BASE}/#/ticket/draft/edit/{DRAFT_ID}"

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            no_viewport=True,
            args=["--start-maximized"],
        )

        page = (
            context.pages[0]
            if context.pages
            else context.new_page()
        )

        page.set_default_timeout(PAGE_TIMEOUT)

        error = None

        try:
            # ====================================================
            # 1. OTVORI DRAFT
            # ====================================================

            page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=60_000,
            )

            title_field = page.locator(
                'input[data-rpa="title"]:visible'
            ).first

            title_field.wait_for(
                state="visible",
                timeout=60_000,
            )

            title = title_field.input_value()
            description = get_description(page)

            print("Draft:", DRAFT_ID)
            print("Naslov:", title)
            print("Opis:", description[:250])

            shot(page, "fill_01_draft.png")

            # ====================================================
            # 2. CREATE TICKET + TYPE
            # ====================================================

            page.locator(
                'button[data-rpa="create-ticket"]:visible'
            ).first.click()

            page.wait_for_timeout(600)

            select_ticket_type(
                page,
                TICKET_TYPE
            )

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

            # ====================================================
            # 3. CLASSIFICATION
            # ====================================================

            select_span_value(
                page,
                "service",
                SERVICE
            )

            select_span_value(
                page,
                "category",
                CATEGORY
            )

            select_span_value(
                page,
                "asset",
                ASSET
            )

            # ====================================================
            # 4. SECURITY TICKET
            # ====================================================

            security = is_security_ticket(
                title,
                description
            )

            print(
                "Security ticket rule:",
                security
            )

            try:
                set_checkbox_by_label(
                    page,
                    "Security ticket",
                    security
                )

            except Exception as e:
                # Security checkbox ne smije srušiti cijeli
                # development test.
                print(
                    "UPOZORENJE Security ticket:",
                    e
                )

            # ====================================================
            # 5. PRIORITY
            # ====================================================

            set_priority(
                page,
                PRIORITY
            )

            # ====================================================
            # 6. TYPE
            # ====================================================

            set_type_not_applicable(
                page
            )

            # Responsibility -> namjerno ništa
            # Start          -> ostaje kako jest
            # End            -> namjerno ništa
            # Time           -> namjerno ništa
            # Invoice        -> namjerno ništa

            # ====================================================
            # 7. ASSIGNEE
            # ====================================================

            assignee = choose_assignee(
                title,
                description
            )

            print(
                "Assignee rule:",
                assignee
            )

            final_assignee = set_assignee(
                page,
                assignee
            )

            # ====================================================
            # 8. FINALNI SCREENSHOT
            # ====================================================

            shot(
                page,
                "fill_02_ticket_ready.png"
            )

            print()
            print("=" * 70)
            print("FINAL")
            print("=" * 70)

            print(
                "Ticket type:",
                TICKET_TYPE
            )

            print(
                "Service:",
                SERVICE
            )

            print(
                "Category:",
                CATEGORY
            )

            print(
                "Asset:",
                ASSET
            )

            print(
                "Security ticket:",
                security
            )

            print(
                "Priority:",
                PRIORITY
            )

            print(
                "Type:",
                TYPE_VALUE
            )

            print(
                "Assignee:",
                final_assignee
            )

            save = page.locator(
                'button[data-rpa="save"]'
            ).first

            print()
            print(
                "Save found:",
                save.count()
            )

            if save.count() > 0:
                print(
                    "Save disabled:",
                    save.is_disabled()
                )

            print()
            print("=" * 70)
            print("TICKET JE POPUNJEN - SAVE NIJE KLIKNUT")
            print("=" * 70)

        except Exception as e:
            error = e

            print()
            print("=" * 70)
            print("TEST JE STAO NA GREŠCI")
            print("=" * 70)
            print(type(e).__name__ + ":", e)

            try:
                shot(
                    page,
                    "fill_ERROR_browser_left_open.png"
                )
            except Exception:
                pass

        # ========================================================
        # KLJUČNO:
        # Browser se NE zatvara automatski ni nakon uspjeha
        # ni nakon greške.
        #
        # Korisnik ručno pregleda formu i klikne Cancel.
        # Tek onda ENTER u terminalu zatvara Chromium.
        # ========================================================

        print()
        print("=" * 70)
        print("CHROMIUM OSTAVLJAM OTVOREN")
        print("=" * 70)

        if error is None:
            print(
                "Pregledaj sva popunjena polja."
            )
        else:
            print(
                "Pregledaj gdje je skripta stala."
            )

        print()
        print(
            "SAVE NEMOJ KLIKATI."
        )

        print(
            "U SPAN-u ručno klikni CANCEL."
        )

        print(
            "Kad završiš pregled i klikneš Cancel, "
            "vrati se u terminal."
        )

        try:
            input(
                "\nPritisni ENTER za zatvaranje Chromiuma..."
            )
        finally:
            context.close()

        if error is not None:
            print()
            print(
                "Browser je zatvoren. "
                "Greška je bila:"
            )
            print(
                type(error).__name__ + ":",
                error
            )


if __name__ == "__main__":
    main()
