from playwright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError
)

from pathlib import Path
from datetime import datetime

import json
import re
import time

SPAN_URL = "https://servicedesk.valamar.com/#/ticket/draft/list?filter=new"

# ============================================================
# WINDOWS / LOCAL PROJECT PATHS
# ============================================================
#
# Ova skripta se nalazi u:
#   C:\MiroslavAI_Foundry\span\scrape_drafts.py
#
# BASE_DIR zato pokazuje na:
#   C:\MiroslavAI_Foundry
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

DEV_ALLOWED_DRAFTS_FILE = (
    BASE_DIR
    / "config"
    / "dev_allowed_drafts.json"
)

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(
    parents=True,
    exist_ok=True
)

OUTPUT_FILE = DATA_DIR / "span_drafts.json"

PROFILE_DIR = BASE_DIR / "span_browser_profile"
PROFILE_DIR.mkdir(
    parents=True,
    exist_ok=True
)

DEBUG_DIR = BASE_DIR / "results" / "span_debug"
DEBUG_DIR.mkdir(
    parents=True,
    exist_ok=True
)

# Na Windowsu želimo VIDJETI Chromium dok razvijamo.
HEADLESS = False

# Maksimalno čekanje pojedinog elementa.
PAGE_TIMEOUT = 30_000

# Maksimalno čekanje SPAN logina / učitavanja draft liste.
LOGIN_TIMEOUT = 300_000


# POMOĆNE FUNKCIJE

def load_dev_allowed_draft_ids():
    if not DEV_ALLOWED_DRAFTS_FILE.exists():
        return None

    with DEV_ALLOWED_DRAFTS_FILE.open(
        "r",
        encoding="utf-8",
    ) as f:
        data = json.load(f)

    ids = data.get(
        "allowed_draft_ids",
        []
    )

    return {
        str(x).strip()
        for x in ids
        if str(x).strip()
    }

def clean_text(text):
    """
    Čisti nepotrebne razmake i prazne linije.
    """

    if not text:
        return ""

    text = text.replace("\xa0", " ")

    text = re.sub(
        r"[ \t]+",
        " ",
        text
    )

    text = re.sub(
        r"\n\s*\n+",
        "\n",
        text
    )

    return text.strip()


def safe_text(locator):
    """
    Dohvati tekst bez rušenja programa ako element ne postoji.
    """

    try:

        if locator.count() > 0:

            return clean_text(
                locator.first.inner_text()
            )

    except Exception:
        pass

    return ""


def save_json(records):
    """
    Sprema draftove kao pravi JSON array.
    """

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            records,
            f,
            ensure_ascii=False,
            indent=4,
            default=str
        )


# ============================================================
# ČEKANJE DA SE SPAN UČITA
# ============================================================

def wait_for_span_drafts(page):
    """
    Automatski čeka da korisnik bude prijavljen
    i da SPAN učita New ticket drafts listu.

    Nema potrebe za ENTER-om.
    """

    print()
    print("=" * 70)
    print("ČEKAM DA SE SPAN UČITA")
    print("=" * 70)
    print()

    print("Ako SPAN zatraži login, prijavi se u otvorenom browseru.")
    print("Nakon logina skripta će sama nastaviti.")
    print()

    selector = '[data-rpa="ticket-drafts-grid"]'

    try:

        page.wait_for_selector(
            selector,
            timeout=LOGIN_TIMEOUT
        )

    except PlaywrightTimeoutError:

        print()
        print("=" * 70)
        print("GREŠKA")
        print("=" * 70)

        print()
        print(
            "SPAN se nije učitao unutar "
            f"{LOGIN_TIMEOUT // 1000} sekundi."
        )

        print(
            f"Trenutni URL: {page.url}"
        )

        try:
            debug_path = DEBUG_DIR / "span_load_timeout.png"
            page.screenshot(
                path=str(debug_path),
                full_page=True
            )
            print(f"Screenshot: {debug_path}")
        except Exception:
            pass

        return False

    print("SPAN je učitan.")
    print("Lista draftova pronađena.")
    print(f"URL: {page.url}")
    print(f"TITLE: {page.title()}")

    return True


# ============================================================
# ČITANJE LISTE DRAFTOVA
# ============================================================

def get_drafts_from_list(page):
    """
    Čita draft listu, ali u DEV modu vraća SAMO draftove
    dopuštene u config/dev_allowed_drafts.json.

    Važno:
    - ostale draftove samo vidi na listi
    - ne otvara ih
    - ne sprema ih u span_drafts.json
    - ne šalje ih AI pipelineu
    """

    selector = (
        '[data-rpa="ticket-drafts-grid"] '
        '.list-group-item[data-id]'
    )

    try:
        page.wait_for_selector(
            selector,
            timeout=PAGE_TIMEOUT
        )

    except PlaywrightTimeoutError:
        print()
        print("Lista postoji, ali nisam pronašao niti jedan draft.")
        return []

    rows = page.locator(selector)
    count = rows.count()

    print()
    print("=" * 70)
    print(f"PRONAĐENO DRAFTOVA U SPAN-U: {count}")
    print("=" * 70)
    print()

    allowed_ids = load_dev_allowed_draft_ids()

    if allowed_ids is None:
        raise RuntimeError(
            "DEV SAFETY STOP: config/dev_allowed_drafts.json ne postoji. "
            "U development modu scraper se neće pokrenuti bez whiteliste."
        )

    if not allowed_ids:
        raise RuntimeError(
            "DEV SAFETY STOP: allowed_draft_ids je prazan."
        )

    print("DEV whitelist:")
    for draft_id in sorted(allowed_ids):
        print("-", draft_id)

    drafts = []
    ignored = []

    for i in range(count):
        row = rows.nth(i)

        try:
            draft_id = (
                row.get_attribute("data-id")
                or ""
            ).strip()

            link = row.locator(
                'a[href*="/ticket/draft/edit/"]'
            ).first

            href = ""

            if link.count() > 0:
                href = (
                    link.get_attribute("href")
                    or ""
                )

            title = safe_text(
                row.locator(
                    'strong[data-rpa="grid-draft-open"]'
                )
            )

            if not title and link.count() > 0:
                title = safe_text(
                    link.locator("strong")
                )

            try:
                row_text = clean_text(
                    row.inner_text()
                )
            except Exception:
                row_text = ""

            # ------------------------------------------------
            # DEV WHITELIST FILTER
            # ------------------------------------------------
            if draft_id not in allowed_ids:
                ignored.append(
                    {
                        "draft_id": draft_id,
                        "title": title,
                    }
                )

                print(
                    f"[IGNORIRAM] "
                    f"{draft_id} - {title}"
                )

                continue

            draft = {
                "draft_id": draft_id,
                "title": title,
                "href": href,
                "list_text": row_text,
            }

            drafts.append(draft)

            print(
                f"[DOZVOLJEN] "
                f"{draft_id} - {title}"
            )

        except Exception as e:
            print(
                f"[{i + 1}/{count}] "
                f"Greška kod čitanja reda: {e}"
            )

    print()
    print("=" * 70)
    print("DEV DRAFT WHITELIST REZULTAT")
    print("=" * 70)
    print("Ukupno u SPAN-u:", count)
    print("Dozvoljeno:", len(drafts))
    print("Ignorirano:", len(ignored))

    if not drafts:
        print()
        print(
            "Nijedan whitelistani DEV draft trenutno nije na listi."
        )

    return drafts


# ============================================================
# GENERIČKO ČITANJE FORM POLJA
# ============================================================

def extract_form_fields(page):
    """
    Brzo čita sva input / textarea / select polja
    jednim JavaScript pozivom.

    Bitno:
    ne radimo više stotine Playwright locator poziva
    prema dinamičkom SPAN DOM-u.
    """

    try:

        fields = page.evaluate(
            """
            () => {

                const result = {};

                const controls = Array.from(
                    document.querySelectorAll(
                        'input:not([type="hidden"]), textarea, select'
                    )
                );

                function clean(value) {

                    if (
                        value === null ||
                        value === undefined
                    ) {
                        return '';
                    }

                    return String(value)
                        .replace(/\\u00a0/g, ' ')
                        .replace(/[ \\t]+/g, ' ')
                        .trim();
                }


                function getLabel(el) {

                    // 1. normalni label[for]
                    if (el.id) {

                        const explicit = document.querySelector(
                            `label[for="${CSS.escape(el.id)}"]`
                        );

                        if (explicit) {

                            const text = clean(
                                explicit.innerText
                            );

                            if (text) {
                                return text;
                            }
                        }
                    }


                    // 2. SPAN data-rpa label
                    const dataRpa = el.getAttribute(
                        'data-rpa'
                    );

                    if (dataRpa) {

                        const rpaLabel =
                            document.querySelector(
                                `[data-rpa="label-${dataRpa}"]`
                            );

                        if (rpaLabel) {

                            const text = clean(
                                rpaLabel.innerText
                            );

                            if (text) {
                                return text;
                            }
                        }
                    }


                    // 3. traži label unutar nekoliko parenta
                    let parent = el.parentElement;

                    for (
                        let depth = 0;
                        depth < 5 && parent;
                        depth++
                    ) {

                        const label =
                            parent.querySelector(
                                ':scope > label, ' +
                                ':scope > .control-label'
                            );

                        if (label) {

                            const text = clean(
                                label.innerText
                            );

                            if (text) {
                                return text;
                            }
                        }

                        parent = parent.parentElement;
                    }

                    return '';
                }


                controls.forEach(
                    (el, index) => {

                        try {

                            const tag =
                                el.tagName.toLowerCase();

                            const type =
                                (
                                    el.getAttribute('type')
                                    || ''
                                ).toLowerCase();

                            const dataRpa =
                                el.getAttribute(
                                    'data-rpa'
                                ) || '';

                            const name =
                                el.getAttribute(
                                    'name'
                                ) || '';

                            const id =
                                el.id || '';

                            const placeholder =
                                el.getAttribute(
                                    'placeholder'
                                ) || '';

                            let value = '';


                            if (tag === 'select') {

                                if (
                                    el.selectedIndex >= 0 &&
                                    el.options[
                                        el.selectedIndex
                                    ]
                                ) {

                                    value =
                                        el.options[
                                            el.selectedIndex
                                        ].text || '';

                                } else {

                                    value =
                                        el.value || '';
                                }

                            } else if (
                                type === 'checkbox' ||
                                type === 'radio'
                            ) {

                                value =
                                    el.checked
                                    ? true
                                    : '';

                            } else {

                                value =
                                    el.value || '';
                            }


                            if (
                                typeof value === 'string'
                            ) {
                                value = clean(value);
                            }


                            if (
                                value === '' ||
                                value === null ||
                                value === false
                            ) {
                                return;
                            }


                            let key =
                                getLabel(el)
                                || dataRpa
                                || name
                                || placeholder
                                || id
                                || `field_${index}`;

                            key = clean(key);

                            let finalKey = key;
                            let counter = 2;

                            while (
                                Object.prototype
                                    .hasOwnProperty.call(
                                        result,
                                        finalKey
                                    )
                            ) {

                                finalKey =
                                    `${key}_${counter}`;

                                counter++;
                            }


                            result[finalKey] =
                                value;

                        } catch (error) {

                            // jedno loše polje ne smije
                            // srušiti cijeli draft
                        }
                    }
                );


                return result;
            }
            """
        )

        if isinstance(
            fields,
            dict
        ):
            return fields

    except Exception as e:

        print(
            "UPOZORENJE: "
            f"extract_form_fields: {e}"
        )

    return {}


# ============================================================
# ČITANJE LABEL -> VALUE BLOKOVA
# ============================================================

#def extract_visible_label_value_pairs(page):
    """
    Dodatni fallback za SPAN/Kendo/Knockout
    elemente koji nisu klasični inputi.
    """

    pairs = {}

    candidates = page.locator(
        "label, .control-label, dt"
    )

    count = candidates.count()

    for i in range(count):

        label_el = candidates.nth(i)

        try:

            label = clean_text(
                label_el.inner_text()
            )

            if not label:
                continue

            if len(label) > 100:
                continue

            value = label_el.evaluate("""
                el => {

                    function text(node) {

                        return node
                            ? (
                                node.innerText
                                || ''
                            ).trim()
                            : '';
                    }

                    // dt -> dd
                    if (
                        el.tagName
                            .toLowerCase()
                            === 'dt'
                        &&
                        el.nextElementSibling
                    ) {

                        return text(
                            el.nextElementSibling
                        );
                    }

                    const parent =
                        el.parentElement;

                    if (!parent) {
                        return '';
                    }

                    // INPUT / TEXTAREA
                    const input =
                        parent.querySelector(
                            'input:not(' +
                            '[type="hidden"]), ' +
                            'textarea'
                        );

                    if (
                        input &&
                        input.value
                    ) {

                        return input.value;
                    }

                    // SELECT
                    const select =
                        parent.querySelector(
                            'select'
                        );

                    if (
                        select &&
                        select.selectedIndex >= 0
                    ) {

                        return (
                            select.options[
                                select.selectedIndex
                            ].text
                            || ''
                        );
                    }

                    // SIBLING
                    if (
                        el.nextElementSibling
                    ) {

                        const t = text(
                            el.nextElementSibling
                        );

                        if (
                            t &&
                            t !== text(el)
                        ) {

                            return t;
                        }
                    }

                    return '';
                }
            """)

            value = clean_text(value)

            if (
                label
                and value
                and (
                    label.lower()
                    != value.lower()
                )
                and len(value) < 10_000
            ):

                pairs[label] = value

        except Exception:
            continue

    return pairs


# ============================================================
# OTVARANJE DRAFTA
# ============================================================

def open_draft(page, draft):
    """
    Otvara pojedinačni draft direktno preko
    hash routea.
    """

    href = draft["href"]

    if not href:

        return False

    current_base = (
        page.url.split("#")[0]
    )

    detail_url = (
        current_base + href
    )

    page.goto(
        detail_url,
        wait_until="domcontentloaded",
        timeout=PAGE_TIMEOUT
    )

    # SPAN je SPA: nakon navigacije čekamo da se stvarno
    # pojavi editor, a ne samo da URL bude promijenjen.
    try:
        page.locator(
            'input[data-rpa="title"]'
        ).first.wait_for(
            state="visible",
            timeout=PAGE_TIMEOUT
        )

    except PlaywrightTimeoutError:

        debug_path = (
            DEBUG_DIR
            / f"draft_{draft.get('draft_id', 'unknown')}_not_loaded.png"
        )

        try:
            page.screenshot(
                path=str(debug_path),
                full_page=True
            )
        except Exception:
            pass

        raise RuntimeError(
            "Draft editor se nije učitao. "
            f"URL={page.url}; screenshot={debug_path}"
        )

    return True


# ============================================================
# ČITANJE JEDNOG DRAFTA
# ============================================================

def scrape_draft_detail(page, draft):
    """
    Otvara jedan draft i čita njegov sadržaj.
    """

    draft_id = draft["draft_id"]

    print()
    print("=" * 70)
    print(
        f"OTVARAM DRAFT {draft_id}"
    )
    print(
        f"Naslov: {draft['title']}"
    )
    print("=" * 70)

    try:

        opened = open_draft(
            page,
            draft
        )

    except Exception as e:

        return {

            **draft,

            "record_type": "ticket_draft",

            "scrape_status": "open_error",

            "error": str(e),

            "scraped_at":
                datetime.now().isoformat(
                    timespec="seconds"
                )
        }

    if not opened:

        print(
            "Nema href-a, preskačem detail."
        )

        return {

            **draft,

            "record_type": "ticket_draft",

            "scrape_status": "no_href",

            "scraped_at":
                datetime.now().isoformat(
                    timespec="seconds"
                )
        }

    # SPAN često nastavlja raditi API pozive u pozadini,
    # zato networkidle nije obavezan.
    try:

        page.wait_for_load_state(
            "networkidle",
            timeout=5000
        )

    except Exception:
        pass

    # ========================================================
    # BODY TEXT
    # ========================================================

    try:

        body_text = clean_text(
            page.locator(
                "body"
            ).inner_text()
        )

    except Exception:

        body_text = ""

    # ========================================================
    # STRUKTURIRANA POLJA
    # ========================================================

    form_fields = (
        extract_form_fields(page)
    )

    visible_fields = {}

    # ========================================================
    # NASLOV S DETAIL STRANICE
    # ========================================================

    detail_title = ""

    title_selectors = [

        '[data-rpa*="title"]',

        'input[name*="title" i]',

        'textarea[name*="title" i]',

        "h1",

        "h2"
    ]

    for selector in title_selectors:

        try:

            loc = page.locator(
                selector
            )

            if loc.count() == 0:
                continue

            element = loc.first

            tag = element.evaluate(
                "el => "
                "el.tagName.toLowerCase()"
            )

            if tag in (
                "input",
                "textarea"
            ):

                value = (
                    element.input_value()
                )

            else:

                value = (
                    element.inner_text()
                )

            value = clean_text(value)

            if value:

                detail_title = value
                break

        except Exception:
            continue

    # ========================================================
    # RECORD
    # ========================================================

    record = {

        "record_type":
            "ticket_draft",

        "draft_id":
            draft_id,

        "title":
            (
                detail_title
                or draft["title"]
            ),

        "source": {

            "system":
                "SPAN Resolution Service Management",

            "type":
                "new_ticket_draft",

            "href":
                draft["href"],

            "url":
                page.url
        },

        "list": {

            "text":
                draft["list_text"]
        },

        "fields": {

            **visible_fields,

            **form_fields
        },

        "raw_text":
            body_text,

        "scraped_at":
            datetime.now().isoformat(
                timespec="seconds"
            ),

        "scrape_status":
            "ok"
    }

    print(
        f"Pročitano strukturiranih polja: "
        f"{len(record['fields'])}"
    )

    print(
        f"Raw text: "
        f"{len(body_text)} znakova"
    )

    return record


# ============================================================
# GLAVNI PROGRAM
# ============================================================

def main():

    with sync_playwright() as p:

        print()
        print("=" * 70)
        print("SPAN DRAFT SCRAPER")
        print("=" * 70)

        print()
        print("Pokrećem Chromium...")

        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=HEADLESS,
            no_viewport=True,
            args=[
                "--start-maximized"
            ]
        )

        # ====================================================
        # PAGE
        # ====================================================

        pages = context.pages

        if pages:

            page = pages[0]

        else:

            page = context.new_page()

        page.set_default_timeout(
            PAGE_TIMEOUT
        )

        # ====================================================
        # AUTOMATSKI OTVORI SPAN
        # ====================================================

        print()
        print(
            "Otvaram New ticket drafts..."
        )

        try:

            page.goto(
                SPAN_URL,
                wait_until="domcontentloaded",
                timeout=PAGE_TIMEOUT
            )

        except PlaywrightTimeoutError:

            # SPAN kao SPA ponekad nastavi učitavanje
            # i nakon timeouta.
            print(
                "Početno učitavanje traje duže, "
                "nastavljam čekati SPAN..."
            )

        except Exception as e:
            print()
            print(
                f"Greška prilikom otvaranja SPAN-a: {e}"
            )
            context.close()
            return

        # AUTOMATSKI ČEKA LOGIN + DRAFT LISTU

        ready = wait_for_span_drafts(
            page
        )
        if not ready:
            print()
            print(
                "Scraper se zaustavlja."
            )
            print(
                "Browser ostaje otvoren "
                "da možeš vidjeti što se dogodilo."
            )
            input(
                "\nPritisni ENTER za zatvaranje browsera..."
            )

            context.close()
            return

        # Malo dodatnog vremena da se lista popuni
        page.wait_for_timeout(1500)

        # ČITANJE LISTE

        drafts = get_drafts_from_list(
            page
        )

        if not drafts:

            print()
            print(
                "Nema pronađenih draftova."
            )

            input(
                "\nPritisni ENTER za zatvaranje browsera..."
            )

            context.close()
            return

        print()
        print("=" * 70)
        print(
            f"KREĆEM ČITATI "
            f"{len(drafts)} DRAFTOVA"
        )
        print("=" * 70)

        # ČITANJE SVAKOG DRAFTA

        results = []

        for index, draft in enumerate(
            drafts,
            start=1
        ):

            print()
            print(
                f"[{index}/{len(drafts)}] "
                f"Draft ID: "
                f"{draft['draft_id']}"
            )

            try:

                result = (
                    scrape_draft_detail(
                        page,
                        draft
                    )
                )

                results.append(
                    result
                )

            except Exception as e:

                print(
                    f"GREŠKA kod drafta "
                    f"{draft['draft_id']}: "
                    f"{e}"
                )

                results.append({

                    **draft,

                    "record_type":
                        "ticket_draft",

                    "scrape_status":
                        "error",

                    "error":
                        str(e),

                    "scraped_at":
                        datetime.now().isoformat(
                            timespec="seconds"
                        )
                })

            # SPREMI ODMAH NAKON SVAKOG DRAFTA

            save_json(
                results
            )

            print(
                "Napredak spremljen."
            )

            time.sleep(0.5)

        # GOTOVO

        successful = sum(

            1

            for r in results

            if r.get(
                "scrape_status"
            ) == "ok"
        )

        failed = (
            len(results)
            - successful
        )

        print()
        print("=" * 70)
        print("GOTOVO")
        print("=" * 70)

        print()
        print(
            f"Ukupno draftova: "
            f"{len(results)}"
        )

        print(
            f"Uspješno: "
            f"{successful}"
        )

        print(
            f"Greške: "
            f"{failed}"
        )

        print()
        print(
            "Podaci spremljeni u:"
        )

        print(
            OUTPUT_FILE.resolve()
        )

        # ====================================================
        # JEDINI ENTER KOJI OSTAVLJAMO
        # ====================================================

        print()
        print(
            "Scraping je završen."
        )

        # ====================================================
        # SCRAPER-ONLY DEVELOPMENT MODE
        # ====================================================
        #
        # Za sada NE pokrećemo AI pipeline i NE pišemo ništa u SPAN.
        # Ova skripta samo čita draftove i sprema span_drafts.json.
        # ====================================================

        print()
        print("=" * 70)
        print("SCRAPER-ONLY MODE")
        print("=" * 70)
        print("AI pipeline NIJE pokrenut.")
        print("Ništa nije mijenjano niti spremljeno u SPAN-u.")
        print()

        print("Browser će se zatvoriti za 2 sekunde.")
        page.wait_for_timeout(2000)

        context.close()


# ============================================================
# START
# ============================================================

if __name__ == "__main__":
    main()