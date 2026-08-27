from pathlib import Path
import json
import subprocess
import sys


BASE_DIR = Path(__file__).resolve().parent.parent
PYTHON = sys.executable

DECISION_FILE = (
    BASE_DIR
    / "data"
    / "ai_decision_latest.json"
)

ALLOWED_DRAFT_IDS = {
    "179295",
    "179296",
}


def run_script(relative_path):
    script = BASE_DIR / relative_path

    print()
    print("=" * 70)
    print(f"POKREĆEM: {relative_path}")
    print("=" * 70)

    if not script.exists():
        raise RuntimeError(
            f"Skripta ne postoji: {script}"
        )

    result = subprocess.run(
        [
            PYTHON,
            str(script),
        ],
        cwd=str(BASE_DIR),
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"{relative_path} završio s kodom "
            f"{result.returncode}"
        )


def load_decision():
    if not DECISION_FILE.exists():
        raise RuntimeError(
            f"Nema AI decision filea: {DECISION_FILE}"
        )

    with DECISION_FILE.open(
        "r",
        encoding="utf-8",
    ) as f:
        decision = json.load(f)

    draft_id = str(
        decision.get(
            "draft_id",
            ""
        )
    )

    if draft_id not in ALLOWED_DRAFT_IDS:
        raise RuntimeError(
            f"DEV SAFETY STOP: AI decision sadrži "
            f"nedozvoljeni draft {draft_id}."
        )

    return decision


def print_decision(decision):
    print()
    print("=" * 70)
    print("AI DECISION")
    print("=" * 70)

    print(
        json.dumps(
            decision,
            ensure_ascii=False,
            indent=2,
        )
    )


def main():
    print("=" * 70)
    print("MIROSLAV AI - DEV PIPELINE")
    print("=" * 70)

    print()
    print("DEV DOZVOLJENI DRAFTOVI:")
    print("- 179296")
    print("- 179295")

    # ========================================================
    # 1. SPAN READ
    # ========================================================

    run_script(
        Path("span")
        / "scrape_drafts_DEV_WHITELIST.py"
    )

    # ========================================================
    # 2. FOUNDRY GPT-5 MINI
    # ========================================================

    run_script(
        Path("decision")
        / "decision_engine_foundry_STRICT_V3_DEV_WHITELIST.py"
    )

    # ========================================================
    # 3. PROVJERI AI OUTPUT
    # ========================================================

    decision = load_decision()

    print_decision(
        decision
    )

    print()
    print("=" * 70)
    print("SAFETY CHECK")
    print("=" * 70)

    print(
        "Draft je dozvoljen:",
        decision["draft_id"]
    )

    print()
    print(
        "Još NIŠTA nije upisano u SPAN ticket."
    )

    # ========================================================
    # 4. HUMAN APPROVAL
    # ========================================================

    answer = input(
        "\nAko želiš da writer popuni ovaj ticket, "
        "upiši točno DA: "
    )

    if (
        answer.strip().casefold()
        != "da"
    ):
        print()
        print("=" * 70)
        print("PIPELINE ZAUSTAVLJEN")
        print("=" * 70)

        print(
            "SPAN writer NIJE pokrenut."
        )

        return

    # ========================================================
    # 5. SPAN WRITE
    # ========================================================

    run_script(
        Path("span")
        / "span_writer.py"
    )

    print()
    print("=" * 70)
    print("DEV PIPELINE GOTOV")
    print("=" * 70)

    print()
    print(
        "Writer je popunio formu."
    )

    print(
        "SAVE i dalje NIJE automatiziran."
    )


if __name__ == "__main__":
    main()