from pathlib import Path
import os

from dotenv import load_dotenv
from openai import OpenAI


BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(
    BASE_DIR / ".env"
)

endpoint = os.environ[
    "AZURE_OPENAI_ENDPOINT"
].rstrip("/")

api_key = os.environ[
    "AZURE_OPENAI_API_KEY"
]

deployment = os.environ[
    "AZURE_OPENAI_DEPLOYMENT"
]


client = OpenAI(
    base_url=(
        endpoint
        + "/openai/v1/"
    ),
    api_key=api_key,
)


print("=" * 70)
print("FOUNDRY CONNECTION TEST")
print("=" * 70)

response = client.responses.create(
    model=deployment,
    input=(
        "Odgovori točno ovom rečenicom "
        "i ničim drugim: FOUNDRY RADI"
    ),
)

print()
print(
    "MODEL:",
    deployment
)

print(
    "ODGOVOR:",
    response.output_text
)