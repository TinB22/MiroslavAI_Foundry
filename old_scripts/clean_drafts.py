import json
import re
from pathlib import Path

# POSTAVKE

INPUT_FILE = Path("data/span_drafts.json")
OUTPUT_FILE = Path("data/span_drafts_clean.json")

# POMOĆNE FUNKCIJE

def clean_text(text):
    if not text:
        return ""

    text = text.replace("\xa0", " ")
    text = text.replace("\u200b", "")
    text = text.replace("\u200c", "")
    text = text.replace("\u200d", "")
    text = text.replace("\ufeff", "")

    # Očisti razmake, ali sačuvaj nove redove.
    lines = []
    for line in text.splitlines():
        line = re.sub(r"[ \t]+", " ", line).strip()
        lines.append(line)

    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def load_json_or_jsonl(path):
    """
    Učita:
    - pravi JSON array [...]
    - jedan JSON objekt {...}
    - ili JSONL (jedan JSON objekt po retku)
    """
    raw = path.read_text(encoding="utf-8-sig").strip()

    if not raw:
        return []

    try:
        data = json.loads(raw)

        if isinstance(data, list):
            return data

        if isinstance(data, dict):
            return [data]

    except json.JSONDecodeError:
        pass

    records = []

    for line_number, line in enumerate(raw.splitlines(), start=1):
        line = line.strip()

        if not line:
            continue

        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise ValueError(
                f"Ne mogu pročitati JSON/JSONL. Greška u retku {line_number}: {e}"
            )

    return records


def first_nonempty(*values):
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()

    return ""


# ============================================================
# ČIŠĆENJE DESCRIPTION POLJA
# ============================================================

EDITOR_TOOLBAR_END = "Insert Link"

EXTERNAL_WARNING_PATTERNS = [
    r"VANJSKI POŠILJATELJ:\s*Nemojte koristiti poveznice ili otvarati priložene dokumente osim ako niste sigurni u vjerodostojnost pošiljatelja i sigurnost sadržaja\.?",
    r"EXTERNAL SENDER:\s*Do not click any links or open any attachments unless you trust the sender and know the content is safe\.?",
]

FOOTER_CUT_MARKERS = [
    "IZJAVA O ODRICANJU OD ODGOVORNOSTI:",
    "DISCLAIMER: This message and its attachments may contain",
    "Privacy Statement\nThis email is generated through Valamar Riviera",
]

SPAN_TAIL_MARKERS = [
    "\nView description",
    "\nSelect files...",
    "\nor drop your files here",
    "\nCategory type",
]


def remove_editor_toolbar(text):
    """
    SPAN editor ubacuje:
    Fullscreen, Bold, Italic, Heading..., Insert Link...
    Sve prije i uključujući 'Insert Link' nije sadržaj ticketa.
    """
    if EDITOR_TOOLBAR_END in text:
        text = text.split(EDITOR_TOOLBAR_END, 1)[1]

    return text.strip()


def remove_external_sender_warnings(text):
    for pattern in EXTERNAL_WARNING_PATTERNS:
        text = re.sub(
            pattern,
            "",
            text,
            flags=re.IGNORECASE | re.DOTALL
        )

    return text.strip()


def cut_long_disclaimer(text):
    """
    Reže dugački korporativni disclaimer/footer.
    Ne reže kratke From/To/Subject dijelove jer oni mogu biti korisni AI-u.
    """
    positions = []

    for marker in FOOTER_CUT_MARKERS:
        pos = text.find(marker)

        if pos != -1:
            positions.append(pos)

    if positions:
        text = text[:min(positions)]

    return text.strip()


def cut_span_tail(text):
    positions = []

    for marker in SPAN_TAIL_MARKERS:
        pos = text.find(marker)

        if pos != -1:
            positions.append(pos)

    if positions:
        text = text[:min(positions)]

    return text.strip()


def clean_description(text):
    text = clean_text(text)

    if not text:
        return ""

    text = remove_editor_toolbar(text)
    text = remove_external_sender_warnings(text)
    text = cut_long_disclaimer(text)
    text = cut_span_tail(text)

    # Ukloni reference na inline slike koje same po sebi ne daju tekstualnu informaciju.
    text = re.sub(
        r"<image\d+\.(?:png|jpg|jpeg|gif)>",
        "[slika u privitku]",
        text,
        flags=re.IGNORECASE
    )

    # Očisti prazne retke nakon uklanjanja.
    text = clean_text(text)

    return text


# ============================================================
# FALLBACK DESCRIPTION IZ raw_text
# ============================================================

def description_from_raw_text(raw_text):
    """
    Neki draftovi nemaju Description u fields.
    Tada pokušamo uzeti samo dio raw_text-a između
    editor sadržaja i donjih SPAN polja.
    """
    text = clean_text(raw_text)

    if not text:
        return ""

    if EDITOR_TOOLBAR_END in text:
        text = text.split(EDITOR_TOOLBAR_END, 1)[1]
    else:
        # Ako nema toolbar markera, pokušaj krenuti iza riječi Description.
        marker = "\nDescription\n"
        if marker in text:
            text = text.split(marker, 1)[1]

    text = cut_span_tail(text)
    text = remove_external_sender_warnings(text)
    text = cut_long_disclaimer(text)

    return clean_text(text)


# ============================================================
# PODACI O REPORTERU / KORISNIKU
# ============================================================

def extract_reporter_email(list_text, reporter_name=""):
    text = clean_text(list_text)

    if not text:
        return ""

    # Najpouzdanije: e-mail odmah nakon "Reported by ..."
    match = re.search(
        r"Reported by[^\n]*\n([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})",
        text,
        flags=re.IGNORECASE
    )

    if match:
        return match.group(1).strip()

    emails = re.findall(
        r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}",
        text
    )

    if not emails:
        return ""

    # Ako imamo ime, pokušaj pronaći mail koji najviše sliči imenu.
    if reporter_name:
        normalized_name = re.sub(
            r"[^a-zčćžšđ]",
            "",
            reporter_name.lower()
        )

        name_parts = [
            re.sub(r"[^a-zčćžšđ]", "", part.lower())
            for part in reporter_name.split()
            if len(part) >= 2
        ]

        for email in emails:
            local = email.split("@", 1)[0].lower()

            if any(part and part in local for part in name_parts):
                return email

    return emails[0]


def extract_job_position(list_text):
    text = clean_text(list_text)

    match = re.search(
        r"Reported by\s+.+?\s+\((.*?)\)",
        text,
        flags=re.IGNORECASE
    )

    if match:
        return clean_text(match.group(1))

    return ""


def extract_location(list_text, org_unit):
    text = clean_text(list_text)

    if not text or not org_unit:
        return ""

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    for i, line in enumerate(lines):
        if org_unit.lower() in line.lower():

            for next_line in lines[i + 1:]:
                lower = next_line.lower()

                if lower.startswith("reported by"):
                    continue

                if lower == "show more":
                    continue

                if "@" in next_line:
                    continue

                if next_line == org_unit:
                    continue

                if next_line.startswith("VG –"):
                    continue

                return next_line

    return ""


def extract_external_list_sender(list_text):
    """
    Kod automatiziranih / vanjskih draftova SPAN ponekad nema
    Reported by polje. Nakon 'Show more' često ostane:
        email
        ime / naziv servisa
    """
    text = clean_text(list_text)

    if not text:
        return {"name": "", "email": ""}

    after = text.split("Show more", 1)[-1] if "Show more" in text else text

    emails = re.findall(
        r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}",
        after
    )

    email = emails[0] if emails else ""

    name = ""

    if email:
        lines = [x.strip() for x in after.splitlines() if x.strip()]

        try:
            idx = lines.index(email)

            if idx + 1 < len(lines):
                name = lines[idx + 1]
        except ValueError:
            pass

    return {
        "name": name,
        "email": email
    }


def build_reporter(draft, fields):
    list_text = draft.get("list", {}).get("text", "")

    name = first_nonempty(
        fields.get("Reported by", ""),
        ""
    )

    fallback = extract_external_list_sender(list_text)

    if not name:
        name = fallback["name"]

    email = extract_reporter_email(
        list_text,
        reporter_name=name
    )

    if not email:
        email = fallback["email"]

    company = clean_text(fields.get("Company", ""))
    org_unit = clean_text(fields.get("Org. unit", ""))

    reporter = {
        "name": clean_text(name),
        "email": clean_text(email),
        "job_position": extract_job_position(list_text),
        "company": company,
        "org_unit": org_unit,
        "location": extract_location(list_text, org_unit),
    }

    return reporter


def build_reported_for(fields):
    name = clean_text(fields.get("Reported for", ""))

    if not name:
        return None

    return {
        "name": name
    }


# ============================================================
# ORIGINALNI POŠILJATELJ IZ MAILA
# ============================================================

def extract_original_sender(description):
    """
    Pokušava prepoznati originalnog pošiljatelja iz:
      Šalje: Ime <mail>
      From: Ime <mail>
      Requested by: Ime(mail)
    Ovo je korisno kad je draft forwardan preko druge osobe.
    """
    if not description:
        return None

    patterns = [
        r"Šalje:\s*([^\n<]+?)\s*<([^>]+)>",
        r"From:\s*([^\n<]+?)\s*<([^>]+)>",
        r"Requested by:\s*([^(]+?)\s*\(([^)]+@[^)]+)\)",
    ]

    for pattern in patterns:
        match = re.search(
            pattern,
            description,
            flags=re.IGNORECASE
        )

        if match:
            return {
                "name": clean_text(match.group(1)),
                "email": clean_text(match.group(2))
            }

    return None


# ============================================================
# ČIŠĆENJE JEDNOG DRAFTA
# ============================================================

def clean_draft(draft):
    fields = draft.get("fields", {}) or {}

    draft_id = str(draft.get("draft_id", "")).strip()

    draft_number = first_nonempty(
        fields.get("Draft number", ""),
        f"DRF-{draft_id}" if draft_id else ""
    )

    # "title" na vrhu često bude samo "Edit draft".
    title = first_nonempty(
        fields.get("Title", ""),
        draft.get("title", "")
    )

    raw_description = fields.get("Description", "")

    if raw_description:
        description = clean_description(raw_description)
    else:
        # Fallback za draftove kod kojih Description nije završio u fields.
        description = description_from_raw_text(
            draft.get("raw_text", "")
        )

    reporter = build_reporter(
        draft,
        fields
    )

    original_sender = extract_original_sender(
        description
    )

    reported_for = build_reported_for(fields)

    source_url = first_nonempty(
        draft.get("source", {}).get("url", ""),
        ""
    )

    result = {
        "draft_id": draft_id,
        "draft_number": draft_number,
        "title": title,
        "description": description,
        "reporter": reporter,
    }

    # Reported for nije uvijek različit od reportera,
    # ali ga čuvamo ako postoji jer kasnije može biti bitan.
    if reported_for:
        result["reported_for"] = reported_for

    # Ako je mail forwardan, originalni pošiljatelj može biti
    # važniji AI-u od osobe koja je napravila SPAN draft.
    if original_sender:
        result["original_sender"] = original_sender

    if source_url:
        result["source_url"] = source_url

    if draft.get("scraped_at"):
        result["scraped_at"] = draft["scraped_at"]

    return result


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 70)
    print("SPAN DRAFT JSON CLEANER")
    print("=" * 70)

    if not INPUT_FILE.exists():
        print()
        print(f"GREŠKA: Ne postoji ulazna datoteka:")
        print(INPUT_FILE.resolve())
        print()
        print("Provjeri INPUT_FILE na vrhu skripte.")
        return

    try:
        drafts = load_json_or_jsonl(INPUT_FILE)
    except Exception as e:
        print()
        print(f"GREŠKA pri čitanju JSON-a: {e}")
        return

    print()
    print(f"Učitano draftova: {len(drafts)}")

    cleaned = []

    for i, draft in enumerate(drafts, start=1):
        try:
            item = clean_draft(draft)
            cleaned.append(item)

            print(
                f"[{i}/{len(drafts)}] "
                f"{item.get('draft_number', '')} | "
                f"{item.get('title', '')}"
            )

        except Exception as e:
            print(
                f"[{i}/{len(drafts)}] GREŠKA "
                f"kod drafta {draft.get('draft_id', '?')}: {e}"
            )

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8"
    ) as f:
        json.dump(
            cleaned,
            f,
            ensure_ascii=False,
            indent=4
        )

    print()
    print("=" * 70)
    print("GOTOVO")
    print("=" * 70)
    print(f"Ulaz:  {INPUT_FILE.resolve()}")
    print(f"Izlaz: {OUTPUT_FILE.resolve()}")
    print(f"Očišćeno draftova: {len(cleaned)}")


if __name__ == "__main__":
    main()