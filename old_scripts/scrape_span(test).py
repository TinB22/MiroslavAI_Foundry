import json
import re
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright


# ============================================================
# POSTAVKE
# ============================================================

SERVICE_DESK_URL = (
    "https://servicedesk.valamar.com/#/ticket/list/active"
)

DATA_DIR = Path("data")

OUTPUT_FILE = DATA_DIR / "tickets_phase2.jsonl"

HTML_DIR = DATA_DIR / "ticket_html"

PROFILE_DIR = Path("playwright-profile")


# ------------------------------------------------------------
# Za test obrađujemo samo prva 3 ticketa.
#
# Kasnije:
#
# TEST_LIMIT = 50
#
# ili:
#
# TEST_LIMIT = None
#
# za sve pronađene tickete.
# ------------------------------------------------------------

TEST_LIMIT = 3


DATA_DIR.mkdir(exist_ok=True)

HTML_DIR.mkdir(exist_ok=True)


# ============================================================
# POMOĆNE FUNKCIJE
# ============================================================


def clean(text):
    """
    Čisti višak whitespacea iz teksta.
    """

    if text is None:
        return None

    text = " ".join(text.split())

    if not text:
        return None

    return text


# ============================================================
# DISCLAIMER CLEANER
# ============================================================


DISCLAIMER_MARKERS = [

    "IZJAVA O ODRICANJU OD ODGOVORNOSTI:",

    "DISCLAIMER: This message and its attachments",

]


def remove_disclaimer(text):
    """
    Uklanja veliki Valamar disclaimer iz e-mail poruka.

    Ako disclaimer ne postoji, vraća originalni tekst.
    """

    if not text:
        return text

    positions = []

    for marker in DISCLAIMER_MARKERS:

        position = text.find(marker)

        if position != -1:

            positions.append(position)

    if positions:

        text = text[:min(positions)]

    return clean(text)


# ============================================================
# JSONL
# ============================================================


def save_jsonl(data):
    """
    Dodaje jedan ticket kao jedan JSON redak.
    """

    with OUTPUT_FILE.open(
        "a",
        encoding="utf-8"
    ) as file:

        file.write(

            json.dumps(
                data,
                ensure_ascii=False
            )

            + "\n"
        )


# ============================================================
# PRONALAŽENJE TICKETA
# ============================================================


def collect_ticket_links(page):
    """
    Na Active Tickets stranici pronalazi linkove poput:

    INC044472
    REQ093746

    i njihove href vrijednosti:

    #/ticket/139208
    """

    ticket_pattern = re.compile(
        r"^(INC|REQ)\d+$",
        re.IGNORECASE
    )

    tickets = []

    links = page.locator("a")

    print(
        f"Ukupno linkova na stranici: "
        f"{links.count()}"
    )

    for i in range(links.count()):

        link = links.nth(i)

        try:

            text = clean(
                link.inner_text()
            )

        except Exception:

            continue

        if not text:

            continue

        if not ticket_pattern.match(text):

            continue

        try:

            href = link.get_attribute(
                "href"
            )

        except Exception:

            href = None

        # --------------------------------------------
        # Ne želimo duplikate
        # --------------------------------------------

        if any(
            ticket["number"] == text
            for ticket in tickets
        ):

            continue

        tickets.append({

            "number": text,

            "href": href

        })

    return tickets


# ============================================================
# PRAVI TICKET CONTAINER
# ============================================================


def get_ticket_container(page):
    """
    Čeka pravi SPAN Conversation container.

    Iz spremljenog HTML-a utvrdili smo da SPAN koristi:

    data-view="ticket/editor/conversation/conversation"
    """

    selector = (
        '[data-view='
        '"ticket/editor/conversation/conversation"]'
    )

    try:

        page.locator(
            selector
        ).wait_for(

            state="visible",

            timeout=20000

        )

        container = page.locator(
            selector
        ).first

        return container

    except Exception:

        print(
            "UPOZORENJE: "
            "conversation container nije pronađen."
        )

        return None


# ============================================================
# ČITANJE FORM FIELDOVA
# ============================================================


def extract_form_fields(page):
    """
    Čita input, textarea i select polja.

    Rezultat je RAW lista svih pronađenih polja.

    Ovo zadržavamo jer SPAN ima jako puno korisnih
    strukturiranih podataka.
    """

    fields = []

    elements = page.locator(
        "input, textarea, select"
    )

    for i in range(elements.count()):

        element = elements.nth(i)

        try:

            data = element.evaluate(
                """
                el => {

                    let value = null;


                    // ===============================
                    // VALUE
                    // ===============================

                    if (el.tagName === "SELECT") {

                        if (
                            el.selectedIndex >= 0
                            &&
                            el.options[
                                el.selectedIndex
                            ]
                        ) {

                            value =
                                el.options[
                                    el.selectedIndex
                                ].text;

                        }
                        else {

                            value = el.value;

                        }

                    }

                    else if (
                        el.type === "checkbox"
                        ||
                        el.type === "radio"
                    ) {

                        if (el.checked) {

                            value = el.value || "true";

                        }
                        else {

                            value = null;

                        }

                    }

                    else {

                        value = el.value;

                    }


                    // ===============================
                    // LABEL
                    // ===============================

                    let label = null;


                    if (el.id) {

                        const directLabel =
                            document.querySelector(
                                `label[for="${el.id}"]`
                            );

                        if (directLabel) {

                            label =
                                directLabel
                                .innerText
                                .trim();

                        }

                    }


                    // ===============================
                    // Ako label nije pronađen,
                    // pokušaj pronaći najbliži label
                    // ===============================

                    if (!label) {

                        let parent =
                            el.parentElement;

                        for (
                            let level = 0;
                            level < 4 && parent;
                            level++
                        ) {

                            const possibleLabel =
                                parent.querySelector(
                                    "label"
                                );

                            if (possibleLabel) {

                                label =
                                    possibleLabel
                                    .innerText
                                    .trim();

                                break;

                            }

                            parent =
                                parent.parentElement;

                        }

                    }


                    return {

                        tag:
                            el.tagName || null,

                        type:
                            el.type || null,

                        id:
                            el.id || null,

                        name:
                            el.name || null,

                        placeholder:
                            el.placeholder || null,

                        label:
                            label || null,

                        value:
                            value || null

                    };

                }
                """
            )

            # ----------------------------------------
            # Potpuno beskorisna prazna polja preskačemo
            # ----------------------------------------

            if not any([

                data.get("label"),

                data.get("value"),

                data.get("name"),

                data.get("placeholder")

            ]):

                continue

            fields.append(data)

        except Exception:

            continue

    return fields


# ============================================================
# PRETVARANJE FORM FIELDOVA U JEDNOSTAVAN DICTIONARY
# ============================================================


def fields_to_dictionary(fields):
    """
    Iz RAW fields liste pokušava napraviti jednostavniji:

    {
        "Status": "Open",
        "Company": "...",
        "Service": "...",
        ...
    }

    Ako više polja ima isti label, uzima prvu
    nepraznu vrijednost.
    """

    result = {}

    for field in fields:

        label = clean(
            field.get("label")
        )

        value = clean(
            field.get("value")
        )

        if not label:

            continue

        if not value:

            continue

        if label not in result:

            result[label] = value

    return result


# ============================================================
# CONVERSATION
# ============================================================


def extract_conversation(page):
    """
    Čita Conversation dio ticketa.

    Za svaku poruku pokušava dobiti:

    - type
    - author
    - created_at
    - status
    - text
    """

    messages = []

    selector = (
        '[data-view='
        '"ticket/editor/conversation/conversation"]'
    )

    container = page.locator(
        selector
    )

    if container.count() == 0:

        print(
            "Conversation container nije pronađen."
        )

        return messages

    # --------------------------------------------------------
    # Ovo su stvarne message instance.
    #
    # U spremljenom HTML-u smo vidjeli:
    #
    # .fn-message-container
    # --------------------------------------------------------

    items = container.locator(
        ".fn-lazy-load-content "
        ".fn-lazy-load-item "
        ".fn-message-container"
    )

    print(
        f"Conversation poruka pronađeno: "
        f"{items.count()}"
    )

    for i in range(items.count()):

        item = items.nth(i)

        try:

            # ==================================================
            # MESSAGE BODY
            # ==================================================

            body = item.locator(
                '[data-bind*='
                '"item.message.descriptionHTML"]'
            )

            if body.count() == 0:

                continue

            text = clean(
                body.first.inner_text()
            )

            text = remove_disclaimer(
                text
            )

            if not text:

                continue


            # ==================================================
            # AUTHOR
            # ==================================================

            author = None

            author_element = item.locator(
                '[data-bind='
                '"text: item.authorName"]'
            )

            if author_element.count() > 0:

                author = clean(
                    author_element
                    .first
                    .inner_text()
                )


            # ==================================================
            # DATE
            # ==================================================

            created_at = None

            date_element = item.locator(
                '[data-bind='
                '"text: item.createdOn"]'
            )

            if date_element.count() > 0:

                created_at = clean(
                    date_element
                    .first
                    .inner_text()
                )


            # ==================================================
            # STATUS
            # ==================================================

            status = None

            status_element = item.locator(
                '[data-bind='
                '"text: item.ticketStatusName"]'
            )

            if status_element.count() > 0:

                status = clean(
                    status_element
                    .first
                    .inner_text()
                )


            # ==================================================
            # MESSAGE TYPE
            # ==================================================

            classes = (
                item.get_attribute(
                    "class"
                )
                or ""
            )

            message_type = "unknown"


            if (
                "s-chat-container--description"
                in classes
            ):

                message_type = "description"


            elif (
                "s-chat-container--right"
                in classes
            ):

                message_type = "internal"


            elif (
                "s-chat-container--left"
                in classes
            ):

                message_type = "external"


            # ==================================================
            # SAVE MESSAGE
            # ==================================================

            messages.append({

                "index": len(messages),

                "type": message_type,

                "author": author,

                "created_at": created_at,

                "status": status,

                "text": text

            })

        except Exception as error:

            print(
                f"Greška kod conversation poruke "
                f"{i}: {error}"
            )

    return messages


# ============================================================
# DESCRIPTION
# ============================================================


def extract_description(conversation):
    """
    Description je najčešće prva posebna poruka
    tipa 'description'.

    Ako je pronađemo, koristimo njezin tekst.
    """

    for message in conversation:

        if message.get("type") == "description":

            return message.get("text")

    return None


# ============================================================
# RELEVANTNA STRUKTURIRANA POLJA
# ============================================================


def extract_relevant_fields(
    field_dictionary
):
    """
    Iz ogromnog broja SPAN fieldova biramo
    one koji su najkorisniji za budući chatbot.
    """

    wanted_fields = [

        "Status",

        "Resolution type",

        "Reported by",

        "Reported for",

        "Company",

        "Organization",

        "Title",

        "Service",

        "Category",

        "Asset",

        "Priority",

        "Type",

        "Responsibility",

        "SLA start",

        "Start",

        "End",

        "Diagnosis",

        "Problem status",

        "Workaround",

        "Problem resolution",

        "Time consumption [hours]",

        "Invoice",

    ]

    result = {}

    for field_name in wanted_fields:

        value = field_dictionary.get(
            field_name
        )

        if value:

            result[field_name] = value

    return result


# ============================================================
# RESOLUTION PODACI
# ============================================================


def extract_resolution(
    field_dictionary
):
    """
    Posebno odvaja podatke korisne za učenje rješenja.
    """

    resolution = {

        "resolution_type":
            field_dictionary.get(
                "Resolution type"
            ),

        "problem_status":
            field_dictionary.get(
                "Problem status"
            ),

        "diagnosis":
            field_dictionary.get(
                "Diagnosis"
            ),

        "workaround":
            field_dictionary.get(
                "Workaround"
            ),

        "problem_resolution":
            field_dictionary.get(
                "Problem resolution"
            ),

    }

    # --------------------------------------------------------
    # Makni None vrijednosti
    # --------------------------------------------------------

    resolution = {

        key: value

        for key, value
        in resolution.items()

        if value

    }

    return resolution


# ============================================================
# SPREMANJE HTML-a
# ============================================================


def save_ticket_html(
    page,
    ticket_number
):
    """
    Sprema kompletan renderirani HTML.

    Ovo nam služi kao backup/debug dok razvijamo scraper.
    """

    html_file = (
        HTML_DIR
        /
        f"{ticket_number}.html"
    )

    try:

        html_file.write_text(

            page.content(),

            encoding="utf-8"

        )

        return str(
            html_file
        )

    except Exception as error:

        print(
            f"HTML nije spremljen: "
            f"{error}"
        )

        return None


# ============================================================
# EKSTRAKCIJA JEDNOG TICKETA
# ============================================================


def extract_ticket(
    page,
    ticket_number
):

    print()

    print("=" * 70)

    print(
        f"ČITAM: {ticket_number}"
    )

    print("=" * 70)


    # ========================================================
    # 1. ČEKAJ PRAVI TICKET CONTAINER
    # ========================================================

    ticket_container = (
        get_ticket_container(
            page
        )
    )


    if ticket_container is None:

        print(
            "Ticket container nije pronađen."
        )

        print(
            "Koristim BODY samo kao fallback."
        )

        ticket_container = (
            page.locator("body")
        )


    # ========================================================
    # 2. RAW VIDLJIVI TEKST TICKETA
    # ========================================================

    try:

        raw_text = clean(
            ticket_container.inner_text()
        )

    except Exception:

        raw_text = None


    # ========================================================
    # 3. FORM FIELDOVI
    # ========================================================

    fields = extract_form_fields(
        page
    )


    field_dictionary = (
        fields_to_dictionary(
            fields
        )
    )


    relevant_fields = (
        extract_relevant_fields(
            field_dictionary
        )
    )


    # ========================================================
    # 4. CONVERSATION
    # ========================================================

    conversation = (
        extract_conversation(
            page
        )
    )


    # ========================================================
    # 5. DESCRIPTION
    # ========================================================

    description = (
        extract_description(
            conversation
        )
    )


    # ========================================================
    # 6. RESOLUTION
    # ========================================================

    resolution = (
        extract_resolution(
            field_dictionary
        )
    )


    # ========================================================
    # 7. HTML BACKUP
    # ========================================================

    html_file = save_ticket_html(

        page,

        ticket_number

    )


    # ========================================================
    # 8. FINALNI JSON
    # ========================================================

    ticket_data = {

        "ticket_number":
            ticket_number,

        "source":
            "Span Resolution Service Management",

        "url":
            page.url,


        # ----------------------------------------------------
        # Važna strukturirana polja
        # ----------------------------------------------------

        "metadata":
            relevant_fields,


        # ----------------------------------------------------
        # Glavni opis problema
        # ----------------------------------------------------

        "description":
            description,


        # ----------------------------------------------------
        # Cijela komunikacija
        # ----------------------------------------------------

        "conversation":
            conversation,


        # ----------------------------------------------------
        # Rješenje / dijagnoza
        # ----------------------------------------------------

        "resolution":
            resolution,


        # ----------------------------------------------------
        # RAW podaci za debugging / buduća poboljšanja
        # ----------------------------------------------------

        "raw": {

            "visible_text":
                raw_text,

            "fields":
                fields,

            "html_file":
                html_file,

        }

    }


    # ========================================================
    # TERMINAL STATUS
    # ========================================================

    print()

    print(
        f"Vidljivi tekst: "
        f"{len(raw_text or '')} znakova"
    )

    print(
        f"Form fields: "
        f"{len(fields)}"
    )

    print(
        f"Conversation poruka: "
        f"{len(conversation)}"
    )

    print(
        f"Description: "
        f"{'DA' if description else 'NE'}"
    )

    print(
        f"Resolution fields: "
        f"{len(resolution)}"
    )

    return ticket_data

def wait_for_active_tickets(page):
    """
    Čeka da SPAN stvarno završi povratak
    na Active Tickets stranicu.
    """

    print("Čekam da se Active Tickets potpuno učita...")

    # URL mora biti Active Tickets
    try:
        page.wait_for_url(
            re.compile(r".*/#/ticket/list/active.*"),
            timeout=20000
        )
    except Exception:
        print(
            "UPOZORENJE: Active Tickets URL "
            "nije potvrđen na vrijeme."
        )

    # Čekamo da se na stranici pojave ticket linkovi.
    # Ovo je puno važnije od samog DOMContentLoaded.
    try:

        page.locator(
            'a[href^="#/ticket/"]'
        ).first.wait_for(
            state="visible",
            timeout=30000
        )

        print("Active Tickets učitan.")

    except Exception:

        print(
            "UPOZORENJE: lista ticketa "
            "nije pronađena na vrijeme."
        )

    # Damo Kendo/SPAN-u još malo vremena
    # da završi binding i ostale operacije.
    page.wait_for_timeout(1000)

def wait_for_ticket_to_load(
    page,
    ticket_number,
    expected_href=None
):
    """
    Čeka da se KONKRETNI ticket stvarno učita.

    Vraća True ako je conversation container pronađen.
    Vraća False ako nije, bez rušenja cijelog programa.
    """

    print(
        f"Čekam da se {ticket_number} "
        f"potpuno učita..."
    )

    # 1. ČEKAJ ISPRAVAN TICKET URL

    try:

        if expected_href:

            ticket_id_match = re.search(
                r"#/ticket/(\d+)",
                expected_href
            )

            if ticket_id_match:

                ticket_id = (
                    ticket_id_match.group(1)
                )

                page.wait_for_url(
                    re.compile(
                        rf".*/#/ticket/"
                        rf"{ticket_id}(/.*)?$"
                    ),
                    timeout=20000
                )

        else:

            page.wait_for_url(
                re.compile(
                    r".*/#/ticket/\d+.*"
                ),
                timeout=20000
            )

    except Exception:

        print(
            f"UPOZORENJE: URL za "
            f"{ticket_number} nije potvrđen."
        )


    # 2. ČEKAJ DA SE BROJ TICKETA POJAVI

    try:

        page.get_by_text(
            ticket_number,
            exact=False
        ).first.wait_for(
            state="visible",
            timeout=20000
        )

    except Exception:

        print(
            f"UPOZORENJE: broj "
            f"{ticket_number} nije pronađen."
        )


    # 3. CONVERSATION CONTAINER

    selector = (
        '[data-view="ticket/editor/'
        'conversation/conversation"]'
    )

    try:

        page.locator(
            selector
        ).wait_for(
            state="attached",
            timeout=30000
        )

        # SPAN/Kendo neka dovrši binding
        page.wait_for_timeout(1000)

        print(
            "Conversation container učitan."
        )

        return True

    except Exception:

        print(
            "UPOZORENJE: Conversation container "
            "nije pronađen u prvom pokušaju."
        )


    # ========================================================
    # 4. RETRY
    # ========================================================

    print(
        "Čekam još 3 sekunde i pokušavam ponovno..."
    )

    page.wait_for_timeout(
        3000
    )

    if page.locator(selector).count() > 0:

        print(
            "Conversation container "
            "naknadno pronađen."
        )

        return True


    print(
        "Conversation container "
        "nije pronađen ni nakon retryja."
    )

    return False

# ============================================================
# MAIN
# ============================================================


def main():

    # --------------------------------------------------------
    # Svaki test kreće s novom JSONL datotekom.
    # --------------------------------------------------------

    OUTPUT_FILE.unlink(
        missing_ok=True
    )


    with sync_playwright() as playwright:


        # ====================================================
        # BROWSER
        # ====================================================

        context = (
            playwright
            .chromium
            .launch_persistent_context(

                user_data_dir=
                    str(PROFILE_DIR),

                headless=False,

                viewport={

                    "width": 1920,

                    "height": 1080

                }

            )
        )


        page = context.pages[0]


        # ====================================================
        # ACTIVE TICKETS
        # ====================================================

        print(
            "Otvaram SPAN Service Desk..."
        )


        page.goto(

            SERVICE_DESK_URL,

            wait_until=
                "domcontentloaded"

        )


        print()

        print(
            "Ako traži login -> prijavi se."
        )


        input(

            "Kad vidiš Active Tickets, "
            "pritisni ENTER..."

        )


        # ====================================================
        # PRONAĐI TICKET LINKOVE
        # ====================================================

        tickets = (
            collect_ticket_links(
                page
            )
        )


        print()

        print(
            f"Pronađeno ticket linkova: "
            f"{len(tickets)}"
        )


        # ----------------------------------------------------
        # Samo informativno ispisujemo prvih 10
        # ----------------------------------------------------

        for ticket in tickets[:10]:

            print(

                ticket["number"],

                "->",

                ticket["href"]

            )


        # ====================================================
        # TEST LIMIT
        # ====================================================

        if TEST_LIMIT is not None:

            tickets = (
                tickets[
                    :TEST_LIMIT
                ]
            )


        print()

        print(
            f"Obradit ću: "
            f"{len(tickets)} ticketa"
        )


        # ====================================================
        # OBRADA TICKET PO TICKET
        # ====================================================

        for index, ticket in enumerate(

            tickets,

            start=1

        ):


            number = (
                ticket["number"]
            )

            href = (
                ticket["href"]
            )


            print()

            print(
                f"[{index}/{len(tickets)}] "
                f"Otvaram {number}"
            )

            # OTVARANJE TICKETA

            try:
                if href:
                    full_url = urljoin(
                        SERVICE_DESK_URL,
                        href
                    )

                    page.goto(
                        full_url,
                        wait_until="domcontentloaded"
                    )

                    ticket_loaded = wait_for_ticket_to_load(
                        page,
                        number,
                        expected_href=href
                    )

                    if not ticket_loaded:

                        print(
                            f"{number} nije uspješno učitan."
                        )

                        print(
                            "Vraćam se na Active Tickets "
                            "i nastavljam dalje."
                        )

                        page.goto(
                            SERVICE_DESK_URL,
                            wait_until="domcontentloaded"
                        )

                        wait_for_active_tickets(
                            page
                        )

                        continue


                else:

                    page.get_by_text(

                        number,

                        exact=True

                    ).click()


            except Exception as error:

                print(

                    f"GREŠKA kod otvaranja "
                    f"{number}: "

                    f"{error}"

                )

                continue


            # ================================================
            # EKSTRAKCIJA
            # ================================================

            try:

                ticket_data = (
                    extract_ticket(

                        page,

                        number

                    )
                )


                save_jsonl(
                    ticket_data
                )


                print(
                    f"{number} spremljen."
                )


            except Exception as error:

                print()

                print(
                    f"GREŠKA pri čitanju "
                    f"{number}:"
                )

                print(
                    error
                )


            # ================================================
            # POVRATAK NA ACTIVE TICKETS
            # ================================================

            print(
                "Vraćam se na "
                "Active Tickets..."
            )


            try:

                page.goto(

                    SERVICE_DESK_URL,

                    wait_until=
                        "domcontentloaded"

                )

            except Exception as error:

                print(

                    "Problem pri povratku "
                    "na Active Tickets: "

                    f"{error}"

                )


        # ====================================================
        # GOTOVO
        # ====================================================

        print()

        print("=" * 70)

        print(
            "FAZA 2 GOTOVA"
        )

        print("=" * 70)


        print()

        print(
            f"JSONL:"
        )

        print(
            OUTPUT_FILE.resolve()
        )


        print()

        print(
            "HTML:"
        )

        print(
            HTML_DIR.resolve()
        )


        input(
            "\nENTER za zatvaranje..."
        )


        context.close()


# ============================================================
# START
# ============================================================


if __name__ == "__main__":

    main()