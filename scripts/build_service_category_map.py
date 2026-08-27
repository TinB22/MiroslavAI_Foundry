import json
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent

DATA_FILE = (
    BASE_DIR
    / "data"
    / "clean"
    / "tickets_training_v1.csv"
)

OUTPUT_FILE = (
    BASE_DIR
    / "config"
    / "service_category_map.json"
)

OUTPUT_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)


print("Učitavam canonical dataset...")

df = pd.read_csv(
    DATA_FILE,
    low_memory=False
)

df["ServiceName_final"] = (
    df["ServiceName_final"]
    .fillna("")
    .astype(str)
    .str.strip()
)

df["CategoryName_final"] = (
    df["CategoryName_final"]
    .fillna("")
    .astype(str)
    .str.strip()
)

df = df[
    (df["ServiceName_final"] != "")
    &
    (df["CategoryName_final"] != "")
].copy()


mapping = {}


for service, group in df.groupby(
    "ServiceName_final"
):

    counts = (
        group["CategoryName_final"]
        .value_counts()
    )

    mapping[service] = [
        {
            "category": category,
            "count": int(count)
        }
        for category, count
        in counts.items()
    ]


with open(
    OUTPUT_FILE,
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        mapping,
        f,
        ensure_ascii=False,
        indent=2
    )


print()
print("=" * 70)
print("SERVICE → CATEGORY MAP GOTOV")
print("=" * 70)

print(
    "Services:",
    len(mapping)
)

print(
    "Spremljeno:",
    OUTPUT_FILE
)

print()
print("SharePoint:")

for item in mapping.get(
    "SharePoint",
    []
):
    print(
        f"- {item['category']} "
        f"({item['count']})"
    )