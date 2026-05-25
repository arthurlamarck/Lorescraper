#!/usr/bin/env python3

import os
import re
import json
import time
from urllib.parse import urljoin, urlparse, unquote

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

# =========================================================
# CONFIG
# =========================================================

BASE_URL = "https://wiki.leagueoflegends.com"

SEED_PAGES = [
    "/en-us/Universe:Darkin",
    "/en-us/Universe:Aatrox",
    "/en-us/Universe:Varus",
    "/en-us/Universe:Kayn",
    "/en-us/Universe:Naafiri",
    "/en-us/Universe:Xolaani",
    "/en-us/Universe:Zaahen",
    "/en-us/Universe:The_Great_Darkin_War",
    "/en-us/Universe:Twilight_of_the_Gods",
    "/en-us/Universe:Where_Icathia_Once_Stood",
]

MAX_PAGES = 100

DELAY = 2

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
    "blood magic",
    "void war",
    "great darkin war",
    "sunborn",
]

BAD_SECTIONS = {
    "references",
    "external links",
    "see also",
    "media",
    "gallery",
}

# =========================================================
# OUTPUT
# =========================================================

os.makedirs("darkin_data/pages", exist_ok=True)
os.makedirs("darkin_data/raw_html", exist_ok=True)

# =========================================================
# HELPERS
# =========================================================

def clean_text(text):
    return re.sub(r"\s+", " ", text).strip()


def slugify(path):

    parsed = urlparse(path)

    slug = parsed.path.strip("/")

    slug = slug.replace("/", "_")
    slug = slug.replace(":", "_")

    return unquote(slug).lower()


def relevance_score(text):

    text = text.lower()

    score = 0

    for term in DARKIN_TERMS:

        if term in text:
            score += 1

    return score


# =========================================================
# FETCH PAGE
# =========================================================

def fetch_page(page, path):

    url = urljoin(BASE_URL, path)

    print(f"Fetching: {url}")

    try:

        page.goto(
            url,
            wait_until="networkidle",
            timeout=60000
        )

        html = page.content()

        if "Access Denied" in html:
            print("Blocked.")
            return None

        return html

    except Exception as e:

        print(f"FETCH ERROR: {e}")

        return None


# =========================================================
# PARSER
# =========================================================

def parse_page(html, source_url):

    soup = BeautifulSoup(html, "html.parser")

    title = ""

    h1 = soup.find("h1")

    if h1:
        title = clean_text(h1.get_text())

    main = (
        soup.select_one(".mw-parser-output")
        or soup.select_one("main")
        or soup.body
    )

    if not main:
        return None

    # -----------------------------------------------------
    # SUMMARY
    # -----------------------------------------------------

    summary_parts = []

    for p in main.find_all("p"):

        txt = clean_text(p.get_text())

        if len(txt) > 80:
            summary_parts.append(txt)

        if len(summary_parts) >= 3:
            break

    summary = "\n\n".join(summary_parts)

    # -----------------------------------------------------
    # SECTIONS
    # -----------------------------------------------------

    sections = []

    current_section = {
        "title": "Introduction",
        "content": []
    }

    sections.append(current_section)

    for element in main.find_all(["h2", "h3", "p", "ul"]):

        # HEADERS
        if element.name in ["h2", "h3"]:

            headline = clean_text(
                element.get_text()
            ).replace("[edit]", "")

            if headline.lower() in BAD_SECTIONS:
                current_section = None
                continue

            current_section = {
                "title": headline,
                "content": []
            }

            sections.append(current_section)

            continue

        if current_section is None:
            continue

        # PARAGRAPHS
        if element.name == "p":

            txt = clean_text(element.get_text())

            if len(txt) > 20:

                current_section["content"].append({
                    "type": "paragraph",
                    "text": txt
                })

        # LISTS
        elif element.name == "ul":

            items = []

            for li in element.find_all("li", recursive=False):

                li_text = clean_text(li.get_text())

                if li_text:
                    items.append(li_text)

            if items:

                current_section["content"].append({
                    "type": "list",
                    "items": items
                })

    # -----------------------------------------------------
    # IMAGES
    # -----------------------------------------------------

    images = []

    for img in main.select("img"):

        src = img.get("src")

        if not src:
            continue

        if src.startswith("//"):
            src = "https:" + src

        if src not in images:
            images.append(src)

    # -----------------------------------------------------
    # RELATED LINKS
    # -----------------------------------------------------

    related_links = []

    for a in main.select("a[href]"):

        href = a.get("href")

        if not href:
            continue

        if not href.startswith("/en-us/Universe:"):
            continue

        if href not in related_links:
            related_links.append(href)

    # -----------------------------------------------------
    # FULL TEXT
    # -----------------------------------------------------

    full_text = title + "\n" + summary

    for section in sections:

        full_text += "\n" + section["title"]

        for item in section["content"]:

            if item["type"] == "paragraph":
                full_text += "\n" + item["text"]

            elif item["type"] == "list":
                full_text += "\n" + " ".join(item["items"])

    score = relevance_score(full_text)

    return {
        "title": title,
        "url": source_url,
        "summary": summary,
        "relevance_score": score,
        "sections": sections,
        "images": images,
        "related_links": related_links,
    }


# =========================================================
# SAVE
# =========================================================

def save_json(data, slug):

    path = f"darkin_data/pages/{slug}.json"

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

    print(f"Saved JSON: {path}")


def save_raw_html(html, slug):

    path = f"darkin_data/raw_html/{slug}.html"

    with open(path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"Saved HTML: {path}")


# =========================================================
# CRAWLER
# =========================================================

def crawl():

    visited = set()

    queue = list(SEED_PAGES)

    saved = 0

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=False
        )

        context = browser.new_context(
            viewport={
                "width": 1400,
                "height": 900
            },
            user_agent=(
                "Mozilla/5.0 "
                "(Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 "
                "(KHTML, like Gecko) "
                "Chrome/124.0 Safari/537.36"
            )
        )

        page = context.new_page()

        while queue and saved < MAX_PAGES:

            path = queue.pop(0)

            slug = slugify(path)

            if slug in visited:
                continue

            visited.add(slug)

            print("\n===================================")
            print(f"CRAWLING: {slug}")
            print("===================================")

            html = fetch_page(page, path)

            if not html:
                continue

            save_raw_html(html, slug)

            data = parse_page(
                html,
                urljoin(BASE_URL, path)
            )

            if not data:
                continue

            if data["relevance_score"] < 2:

                print(
                    f"Skipped low relevance "
                    f"({data['relevance_score']})"
                )

                continue

            save_json(data, slug)

            saved += 1

            # DISCOVER NEW PAGES
            for link in data["related_links"]:

                if link not in queue:
                    queue.append(link)

            print(
                f"Saved pages: {saved} | "
                f"Queue: {len(queue)}"
            )

            time.sleep(DELAY)

        browser.close()

    print("\n===================================")
    print("CRAWL COMPLETE")
    print(f"Pages saved: {saved}")
    print("===================================")


# =========================================================
# MAIN
# =========================================================

if __name__ == "__main__":

    crawl()