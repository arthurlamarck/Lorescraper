#!/usr/bin/env python3

import os
import json
import re
from collections import defaultdict
from rapidfuzz import fuzz

# =========================================================
# CONFIG
# =========================================================

INPUT_DIR = "darkin_data/pages"
OUTPUT_DIR = "darkin_compacted"

SIMILARITY_THRESHOLD = 92

MIN_PARAGRAPH_SIZE = 80

KEEP_SECTION_KEYWORDS = [
    "lore",
    "biography",
    "history",
    "story",
    "background",
    "corruption",
    "ascended",
    "darkin",
    "war",
    "origin",
    "twilight",
    "void",
]

IGNORE_SECTION_KEYWORDS = [
    "media",
    "gallery",
    "trivia",
    "references",
    "skins",
    "abilities",
    "patch",
    "quotes",
]

DARKIN_TERMS = [
    "darkin",
    "aatrox",
    "varus",
    "rhaast",
    "kayn",
    "naafiri",
    "xolaani",
    "zaahen",
    "ascended",
    "shurima",
    "icathia",
    "void",
    "blood magic",
    "sunborn",
    "myisha",
    "aspect",
]

CHARACTERS = [
    "Aatrox",
    "Varus",
    "Rhaast",
    "Kayn",
    "Naafiri",
    "Xolaani",
    "Zaahen",
    "Nasus",
    "Renekton",
    "Azir",
    "Pantheon",
    "Myisha",
    "Vladimir",
]

EVENTS = [
    "Void War",
    "Great Darkin War",
    "Fall of Shurima",
    "Twilight of the Gods",
]

PLACES = [
    "Shurima",
    "Icathia",
    "Ionia",
    "Targon",
    "Freljord",
]

# =========================================================
# OUTPUT
# =========================================================

os.makedirs(OUTPUT_DIR, exist_ok=True)

# =========================================================
# HELPERS
# =========================================================

def clean_text(text):

    text = re.sub(r"\[[0-9]+\]", "", text)

    text = re.sub(r"\s+", " ", text)

    return text.strip()


def relevance_score(text):

    text = text.lower()

    score = 0

    for term in DARKIN_TERMS:

        if term.lower() in text:
            score += 1

    return score


def should_keep_section(title):

    title = title.lower()

    for bad in IGNORE_SECTION_KEYWORDS:

        if bad in title:
            return False

    for good in KEEP_SECTION_KEYWORDS:

        if good in title:
            return True

    return False


def paragraph_exists(paragraph, existing):

    for old in existing:

        similarity = fuzz.ratio(
            paragraph,
            old
        )

        if similarity >= SIMILARITY_THRESHOLD:
            return True

    return False


def extract_entities(text):

    found = {
        "characters": [],
        "events": [],
        "places": [],
    }

    lower = text.lower()

    for c in CHARACTERS:

        if c.lower() in lower:
            found["characters"].append(c)

    for e in EVENTS:

        if e.lower() in lower:
            found["events"].append(e)

    for p in PLACES:

        if p.lower() in lower:
            found["places"].append(p)

    return found

# =========================================================
# LOAD PAGES
# =========================================================

all_paragraphs = []

timeline_entries = []

entity_database = defaultdict(list)

processed_pages = 0

for filename in os.listdir(INPUT_DIR):

    if not filename.endswith(".json"):
        continue

    path = os.path.join(INPUT_DIR, filename)

    with open(path, "r", encoding="utf-8") as f:

        try:
            data = json.load(f)

        except Exception:
            continue

    processed_pages += 1

    title = data.get("title", "")

    sections = data.get("sections", [])

    print(f"Processing: {title}")

    # =====================================================
    # SUMMARY
    # =====================================================

    summary = clean_text(
        data.get("summary", "")
    )

    if (
        len(summary) >= MIN_PARAGRAPH_SIZE
        and relevance_score(summary) >= 2
    ):

        if not paragraph_exists(summary, all_paragraphs):

            all_paragraphs.append(summary)

            entities = extract_entities(summary)

            timeline_entries.append({
                "source": title,
                "text": summary,
                "entities": entities
            })

    # =====================================================
    # SECTIONS
    # =====================================================

    for section in sections:

        section_title = section.get(
            "title",
            ""
        )

        if not should_keep_section(section_title):
            continue

        for item in section.get("content", []):

            # -------------------------------------------------
            # PARAGRAPHS
            # -------------------------------------------------

            if item.get("type") == "paragraph":

                text = clean_text(
                    item.get("text", "")
                )

                if len(text) < MIN_PARAGRAPH_SIZE:
                    continue

                if relevance_score(text) < 2:
                    continue

                if paragraph_exists(text, all_paragraphs):
                    continue

                all_paragraphs.append(text)

                entities = extract_entities(text)

                timeline_entries.append({
                    "source": title,
                    "section": section_title,
                    "text": text,
                    "entities": entities
                })

                # ENTITY DATABASE
                for char in entities["characters"]:

                    entity_database[char].append(text)

            # -------------------------------------------------
            # LISTS
            # -------------------------------------------------

            elif item.get("type") == "list":

                for li in item.get("items", []):

                    li = clean_text(li)

                    if len(li) < 40:
                        continue

                    if relevance_score(li) < 2:
                        continue

                    if paragraph_exists(li, all_paragraphs):
                        continue

                    all_paragraphs.append(li)

                    entities = extract_entities(li)

                    timeline_entries.append({
                        "source": title,
                        "section": section_title,
                        "text": li,
                        "entities": entities
                    })

# =========================================================
# SORT TIMELINE
# =========================================================

TIMELINE_ORDER = [
    "Ascended",
    "Void War",
    "Fall of Shurima",
    "Great Darkin War",
    "Twilight of the Gods",
]

def timeline_priority(entry):

    text = entry["text"].lower()

    for idx, keyword in enumerate(TIMELINE_ORDER):

        if keyword.lower() in text:
            return idx

    return 999

timeline_entries.sort(
    key=timeline_priority
)

# =========================================================
# BUILD FINAL DATASET
# =========================================================

final_dataset = {
    "stats": {
        "pages_processed": processed_pages,
        "unique_lore_entries": len(timeline_entries),
    },

    "timeline": timeline_entries,

    "characters": {},

    "all_lore_text": "\n\n".join(
        entry["text"]
        for entry in timeline_entries
    )
}

# =========================================================
# CHARACTER DATABASE
# =========================================================

for character, texts in entity_database.items():

    unique = []

    for t in texts:

        if not paragraph_exists(t, unique):
            unique.append(t)

    final_dataset["characters"][character] = {
        "lore_entries": unique
    }

# =========================================================
# SAVE
# =========================================================

output_path = os.path.join(
    OUTPUT_DIR,
    "darkin_corpus.json"
)

with open(output_path, "w", encoding="utf-8") as f:

    json.dump(
        final_dataset,
        f,
        indent=4,
        ensure_ascii=False
    )

# =========================================================
# SAVE TXT VERSION
# =========================================================

txt_path = os.path.join(
    OUTPUT_DIR,
    "darkin_corpus.txt"
)

with open(txt_path, "w", encoding="utf-8") as f:

    for entry in timeline_entries:

        f.write(entry["text"])
        f.write("\n\n")

# =========================================================
# DONE
# =========================================================

print("\n===================================")
print("COMPACTION COMPLETE")
print("===================================")

print(f"Pages processed: {processed_pages}")
print(f"Unique lore entries: {len(timeline_entries)}")

print(f"\nSaved:")
print(output_path)
print(txt_path)