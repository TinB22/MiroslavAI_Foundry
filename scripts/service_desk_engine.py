import json
from pathlib import Path

import requests
import torch

from sentence_transformers import SentenceTransformer
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
)
from qdrant_client import QdrantClient


# ============================================================
# CONFIG
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

CATEGORY_MODEL_DIR = (
    BASE_DIR
    / "models"
    / "category_classifier_v4_robust"
)

QDRANT_URL = "http://localhost:6333"
COLLECTION_NAME = "service_desk_tickets"

EMBEDDING_MODEL = "intfloat/multilingual-e5-base"

LLM_URL = "http://localhost:8001/v1/chat/completions"
LLM_MODEL = "servicedesk-qwen36"

TOP_K_CATEGORY = 5
TOP_K_RAG = 5

MAX_LENGTH = 512


# ============================================================
# DEVICE
# ============================================================

# Qwen nam već koristi GPU.
# Za ovaj prvi production prototype classifier i embedding
# držimo na CPU-u da se modeli ne bore za GPU memoriju.

CLASSIFIER_DEVICE = torch.device("cpu")

print()
print("=" * 70)
print("SERVICE DESK AI ENGINE")
print("=" * 70)
print("Classifier device:", CLASSIFIER_DEVICE)


# ============================================================
# LOAD CATEGORY MODEL
# ============================================================

print()
print("Učitavam Category V4...")

category_tokenizer = AutoTokenizer.from_pretrained(
    CATEGORY_MODEL_DIR
)

category_model = (
    AutoModelForSequenceClassification
    .from_pretrained(
        CATEGORY_MODEL_DIR
    )
)

category_model.to(
    CLASSIFIER_DEVICE
)

category_model.eval()

print("Category V4 spreman.")


# ============================================================
# LOAD EMBEDDING MODEL
# ============================================================

print()
print("Učitavam embedding model...")

embedding_model = SentenceTransformer(
    EMBEDDING_MODEL,
    device="cpu"
)

print("Embedding model spreman.")


# ============================================================
# QDRANT
# ============================================================

qdrant = QdrantClient(
    url=QDRANT_URL
)

print("Qdrant spojen.")


# ============================================================
# HELPERS
# ============================================================

def clean(value):

    if value is None:
        return ""

    return str(value).strip()


# ============================================================
# CATEGORY CLASSIFIER
# ============================================================

def predict_category(
    title,
    description,
    service="",
    ticket_type="",
    organization="",
    location=""
):

    text = (
        f"TIP TICKETA: {ticket_type}\n"
        f"SERVICE: {service}\n"
        f"NASLOV: {title}\n"
        f"OPIS: {description}\n"
        f"ORGANIZACIJA: {organization}\n"
        f"LOKACIJA: {location}"
    )

    inputs = category_tokenizer(
        text,
        return_tensors="pt",
        truncation=True,
        max_length=MAX_LENGTH,
        padding=True
    )

    inputs = {
        key: value.to(CLASSIFIER_DEVICE)
        for key, value in inputs.items()
    }

    with torch.no_grad():

        output = category_model(
            **inputs
        )

        probabilities = torch.softmax(
            output.logits,
            dim=-1
        )[0]


    k = min(
        TOP_K_CATEGORY,
        len(probabilities)
    )

    top_probs, top_ids = torch.topk(
        probabilities,
        k=k
    )


    results = []

    for prob, class_id in zip(
        top_probs,
        top_ids
    ):

        class_id = int(
            class_id.item()
        )

        label = (
            category_model
            .config
            .id2label[
                class_id
            ]
        )

        results.append({
            "category": label,
            "confidence": float(
                prob.item()
            )
        })


    return results


# ============================================================
# RAG
# ============================================================

def create_query_embedding(
    title,
    description
):

    text = f"""
query: IT Service Desk ticket

Naslov:
{title}

Opis:
{description}
""".strip()

    vector = embedding_model.encode(
        text,
        normalize_embeddings=True
    )

    return vector.tolist()


def retrieve_similar_tickets(
    title,
    description,
    limit=TOP_K_RAG
):

    vector = create_query_embedding(
        title,
        description
    )

    results = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=vector,
        limit=limit,
        with_payload=True
    ).points


    similar = []

    for point in results:

        payload = (
            point.payload
            or {}
        )

        similar.append({

            "score":
                float(point.score),

            "number":
                clean(
                    payload.get(
                        "number"
                    )
                ),

            "title":
                clean(
                    payload.get(
                        "title"
                    )
                ),

            "description":
                clean(
                    payload.get(
                        "description"
                    )
                ),

            "ticket_type":
                clean(
                    payload.get(
                        "ticket_type"
                    )
                ),

            "service":
                clean(
                    payload.get(
                        "service"
                    )
                ),

            "category":
                clean(
                    payload.get(
                        "category"
                    )
                ),

            "priority":
                clean(
                    payload.get(
                        "priority"
                    )
                ),

            "assignment_group":
                clean(
                    payload.get(
                        "assignment_group"
                    )
                ),

            "resolution":
                clean(
                    payload.get(
                        "resolution"
                    )
                ),
        })


    return similar


# ============================================================
# BUILD LLM CONTEXT
# ============================================================

def build_category_candidates_text(
    predictions
):

    lines = []

    for i, candidate in enumerate(
        predictions,
        start=1
    ):

        lines.append(
            f"{i}. "
            f"{candidate['category']} "
            f"({candidate['confidence'] * 100:.2f}%)"
        )

    return "\n".join(
        lines
    )


def build_rag_text(
    similar_tickets
):

    blocks = []

    for i, ticket in enumerate(
        similar_tickets,
        start=1
    ):

        description = (
            ticket["description"][:1200]
        )

        resolution = (
            ticket["resolution"][:800]
        )

        block = f"""
PRIMJER {i}
Similarity: {ticket["score"]:.4f}
Broj: {ticket["number"]}
Naslov: {ticket["title"]}
Opis: {description}
Ticket Type: {ticket["ticket_type"]}
Service: {ticket["service"]}
Category: {ticket["category"]}
Priority: {ticket["priority"]}
Assignment Group: {ticket["assignment_group"]}
Resolution: {resolution}
""".strip()

        blocks.append(
            block
        )

    return "\n\n".join(
        blocks
    )


# ============================================================
# QWEN FINAL DECISION
# ============================================================

def ask_qwen(
    title,
    description,
    organization,
    location,
    category_predictions,
    similar_tickets
):

    category_text = (
        build_category_candidates_text(
            category_predictions
        )
    )

    rag_text = build_rag_text(
        similar_tickets
    )


    prompt = f"""
Analiziraš novi interni IT Service Desk ticket.

Cilj je predložiti klasifikaciju, ali NE izmišljati podatke.

PRAVILA ZA TICKET TYPE:

Incident:
postojeća usluga, sustav ili oprema ne radi,
radi pogrešno ili je došlo do prekida/kvara.

Request:
korisnik traži novu uslugu, pristup, opremu,
instalaciju, konfiguraciju, kreiranje računa
ili standardnu promjenu.

Change:
planirana kontrolirana promjena IT sustava.


PRIORITY:

1 = Critical
Velik dio kompanije ili kritični sustav potpuno ne radi.

2 = High
Velik poslovni utjecaj ili više korisnika ne može raditi.

3 = Medium
Standardni incident s umjerenim poslovnim utjecajem.

4 = Low
Manji problem ili standardni zahtjev bez velike hitnosti.

5 = Very Low
Planirani zahtjev ili gotovo nikakav poslovni utjecaj.


NOVI TICKET:

Naslov:
{title}

Opis:
{description}

Organizacija:
{organization}

Lokacija:
{location}


CATEGORY CLASSIFIER TOP-5:

{category_text}


SLIČNI POVIJESNI TICKETI:

{rag_text}


VAŽNO:

- Category mora biti jedna od kategorija iz CATEGORY CLASSIFIER TOP-5.
- Nemoj izmišljati Category.
- Service odredi koristeći sadržaj i slične povijesne tickete.
- Assignment Group predloži koristeći povijesne primjere.
- Ako nema dovoljno podataka za Priority, budi konzervativan.
- Ako postoje ozbiljne kontradikcije, needs_review mora biti true.
- Confidence je procjena ukupne sigurnosti od 0 do 1.


Vrati ISKLJUČIVO validan JSON:

{{
  "ticket_type": "Incident",
  "service": "Email",
  "category": "Problem sa pristupom na mail",
  "priority": 3,
  "assignment_group": "AG IT Service Desk",
  "confidence": 0.92,
  "needs_review": false,
  "reason": "kratko obrazloženje",
  "suggested_response": "kratki prijedlog što napraviti ili odgovor agentu"
}}
""".strip()


    payload = {
        "model": LLM_MODEL,

        "messages": [
            {
                "role": "system",
                "content": (
                    "Ti si strogi AI sustav za "
                    "interni IT Service Desk. "
                    "Koristi dostupne podatke i "
                    "ne izmišljaj klasifikacijske vrijednosti."
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],

        "temperature": 0,

        "max_tokens": 500
    }


    response = requests.post(
        LLM_URL,
        json=payload,
        timeout=180
    )

    response.raise_for_status()


    answer = (
        response
        .json()["choices"][0]
        ["message"]["content"]
        .strip()
    )


    answer = (
        answer
        .replace(
            "```json",
            ""
        )
        .replace(
            "```",
            ""
        )
        .strip()
    )


    return json.loads(
        answer
    )


# ============================================================
# VALIDATE FINAL ANSWER
# ============================================================

def validate_final_result(
    result,
    category_predictions
):

    allowed_categories = {
        item["category"]
        for item in category_predictions
    }


    category = clean(
        result.get(
            "category"
        )
    )


    # Ako Qwen halucinira Category
    if category not in allowed_categories:

        result["category"] = (
            category_predictions[0][
                "category"
            ]
        )

        result[
            "needs_review"
        ] = True

        result[
            "validation_warning"
        ] = (
            "LLM je pokušao vratiti "
            "Category izvan TOP-5."
        )


    try:

        priority = int(
            result.get(
                "priority",
                3
            )
        )

    except Exception:

        priority = 3

        result[
            "needs_review"
        ] = True


    priority = max(
        1,
        min(
            5,
            priority
        )
    )

    result[
        "priority"
    ] = priority


    try:

        confidence = float(
            result.get(
                "confidence",
                0
            )
        )

    except Exception:

        confidence = 0


    confidence = max(
        0,
        min(
            1,
            confidence
        )
    )

    result[
        "confidence"
    ] = confidence


    # Za početak smo namjerno konzervativni
    if confidence < 0.90:

        result[
            "needs_review"
        ] = True


    return result


# ============================================================
# MAIN ENGINE
# ============================================================

def process_ticket(
    title,
    description,
    organization="",
    location=""
):

    print()
    print("1/3 Category classifier...")

    category_predictions = (
        predict_category(
            title=title,
            description=description,
            organization=organization,
            location=location
        )
    )


    print("2/3 RAG retrieval...")

    similar_tickets = (
        retrieve_similar_tickets(
            title=title,
            description=description
        )
    )


    print("3/3 Qwen final decision...")

    final_result = ask_qwen(
        title=title,
        description=description,
        organization=organization,
        location=location,
        category_predictions=category_predictions,
        similar_tickets=similar_tickets
    )


    final_result = (
        validate_final_result(
            final_result,
            category_predictions
        )
    )


    return {
        "input": {
            "title": title,
            "description": description,
            "organization": organization,
            "location": location
        },

        "category_top5":
            category_predictions,

        "similar_tickets":
            similar_tickets,

        "final":
            final_result
    }


# ============================================================
# TERMINAL TEST
# ============================================================

if __name__ == "__main__":

    print()
    print("=" * 70)
    print("NOVI TICKET")
    print("=" * 70)

    title = input(
        "Naslov: "
    ).strip()

    description = input(
        "Opis: "
    ).strip()

    organization = input(
        "Organizacija (ENTER ako nema): "
    ).strip()

    location = input(
        "Lokacija (ENTER ako nema): "
    ).strip()


    result = process_ticket(
        title=title,
        description=description,
        organization=organization,
        location=location
    )


    print()
    print("=" * 70)
    print("FINALNI AI REZULTAT")
    print("=" * 70)

    print(
        json.dumps(
            result["final"],
            ensure_ascii=False,
            indent=2
        )
    )


    print()
    print("=" * 70)
    print("CATEGORY TOP-5")
    print("=" * 70)

    for i, candidate in enumerate(
        result["category_top5"],
        start=1
    ):

        print(
            f"{i}. "
            f"{candidate['category']} "
            f"({candidate['confidence'] * 100:.2f}%)"
        )


    print()
    print("=" * 70)
    print("TOP RAG TICKETI")
    print("=" * 70)

    for ticket in result[
        "similar_tickets"
    ]:

        print(
            f"{ticket['number']} | "
            f"{ticket['score']:.4f} | "
            f"{ticket['ticket_type']} | "
            f"{ticket['service']} | "
            f"{ticket['category']} | "
            f"{ticket['title']}"
        )