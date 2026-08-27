from pathlib import Path
import json
import os

from dotenv import load_dotenv
from openai import OpenAI


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


# ============================================================
# DEVELOPMENT COST GUARDRAILS
# ============================================================

# Na jednom pokretanju decision enginea očekujemo 2 LLM poziva:
#   1) service + opća polja
#   2) category za već odabrani service
MAX_CALLS_PER_RUN = 3

# Zaustavlja slučajno slanje ogromnog prompta.
MAX_INPUT_CHARS_PER_CALL = 14_000

# Gornja granica jednog odgovora.
MAX_OUTPUT_TOKENS_PER_CALL = 900

# Dodatna zaštita za CIJELI Python run.
# Provjerava se nakon svakog API odgovora i prije idućeg poziva.
MAX_TOTAL_TOKENS_PER_RUN = 6_000

# Za klasifikaciju ne želimo skupo duboko reasoning ponašanje.
REASONING_EFFORT = "low"


_calls_this_run = 0
_total_tokens_this_run = 0


def _get_client():
    endpoint = os.environ[
        "AZURE_OPENAI_ENDPOINT"
    ].rstrip("/")

    api_key = os.environ[
        "AZURE_OPENAI_API_KEY"
    ]

    return OpenAI(
        base_url=endpoint + "/openai/v1/",
        api_key=api_key,
    )


def get_deployment():
    return os.environ[
        "AZURE_OPENAI_DEPLOYMENT"
    ]


def get_usage_state():
    return {
        "calls": _calls_this_run,
        "total_tokens": _total_tokens_this_run,
        "max_calls": MAX_CALLS_PER_RUN,
        "max_total_tokens": MAX_TOTAL_TOKENS_PER_RUN,
    }


def _read_total_tokens(response):
    usage = getattr(
        response,
        "usage",
        None,
    )

    if usage is None:
        return 0

    value = getattr(
        usage,
        "total_tokens",
        0,
    )

    try:
        return int(value or 0)
    except Exception:
        return 0


def ask_foundry_structured(
    prompt: str,
    *,
    schema: dict,
    schema_name: str,
    max_output_tokens: int = 700,
):
    """
    Jedan kontrolirani GPT-5-mini poziv sa STRICT Structured Outputom.

    Vraća:
        parsed_dict, raw_text, response
    """

    global _calls_this_run
    global _total_tokens_this_run

    if _calls_this_run >= MAX_CALLS_PER_RUN:
        raise RuntimeError(
            "FOUNDRY LIMITER: "
            f"max {MAX_CALLS_PER_RUN} API poziva po runu."
        )

    if _total_tokens_this_run >= MAX_TOTAL_TOKENS_PER_RUN:
        raise RuntimeError(
            "FOUNDRY LIMITER: "
            "dosegnut je maksimalni ukupni token budget "
            f"({MAX_TOTAL_TOKENS_PER_RUN}) za ovaj run."
        )

    if not isinstance(
        prompt,
        str,
    ):
        raise TypeError(
            "Prompt mora biti string."
        )

    prompt = prompt.strip()

    if not prompt:
        raise ValueError(
            "Prompt je prazan."
        )

    if len(prompt) > MAX_INPUT_CHARS_PER_CALL:
        raise RuntimeError(
            "FOUNDRY LIMITER: "
            f"prompt ima {len(prompt)} znakova; "
            f"max je {MAX_INPUT_CHARS_PER_CALL}."
        )

    if max_output_tokens > MAX_OUTPUT_TOKENS_PER_CALL:
        raise RuntimeError(
            "FOUNDRY LIMITER: "
            f"traženo {max_output_tokens} output tokena; "
            f"max je {MAX_OUTPUT_TOKENS_PER_CALL}."
        )

    _calls_this_run += 1

    print()
    print("=" * 70)
    print("FOUNDRY STRUCTURED CALL")
    print("=" * 70)
    print(
        f"Call: {_calls_this_run}/{MAX_CALLS_PER_RUN}"
    )
    print(
        "Schema:",
        schema_name
    )
    print(
        "Input chars:",
        len(prompt)
    )
    print(
        "Max output tokens:",
        max_output_tokens
    )
    print(
        "Tokens used earlier this run:",
        _total_tokens_this_run
    )

    response = _get_client().responses.create(
        model=get_deployment(),
        input=prompt,
        max_output_tokens=max_output_tokens,
        reasoning={
            "effort": REASONING_EFFORT
        },
        text={
            "format": {
                "type": "json_schema",
                "name": schema_name,
                "schema": schema,
                "strict": True,
            }
        },
    )

    raw_text = (
        response.output_text
        or ""
    ).strip()

    used_tokens = _read_total_tokens(
        response
    )

    _total_tokens_this_run += (
        used_tokens
    )

    print(
        "Output chars:",
        len(raw_text)
    )

    usage = getattr(
        response,
        "usage",
        None,
    )

    if usage is not None:
        print(
            "Usage:",
            usage
        )

    print(
        "Run total tokens:",
        _total_tokens_this_run,
        "/",
        MAX_TOTAL_TOKENS_PER_RUN,
    )

    if (
        _total_tokens_this_run
        >
        MAX_TOTAL_TOKENS_PER_RUN
    ):
        print(
            "UPOZORENJE: token budget je prekoračen "
            "ovim pozivom; DALJNJI pozivi su blokirani."
        )

    if not raw_text:
        raise RuntimeError(
            "Foundry je vratio prazan structured output."
        )

    try:
        parsed = json.loads(
            raw_text
        )

    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "Structured output nije valjani JSON: "
            f"{exc}; raw={raw_text!r}"
        ) from exc

    return (
        parsed,
        raw_text,
        response,
    )
