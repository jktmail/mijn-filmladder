"""
scrape_filmladder.py
Fetches cinema showtimes from filmladder.nl for the configured theaters
and outputs schedule.json in the exact format expected by mijn-filmladder.html.

Note: Requires `requests` and `beautifulsoup4`:
    pip install requests beautifulsoup4
"""

import json
import re
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup

# Theaters matching your mijn-filmladder.html list
THEATERS = [
    {"id": "pathe-arena", "name": "Pathé Arena", "city": "Amsterdam Zuidoost", "url": "https://www.filmladder.nl/bioscoop/pathe-arena-amsterdam"},
    {"id": "pathe-noord", "name": "Pathé Amsterdam Noord", "city": "Amsterdam Noord", "url": "https://www.filmladder.nl/bioscoop/pathe-amsterdam-noord-amsterdam"},
    {"id": "pathe-tuschinski", "name": "Pathé Tuschinski", "city": "Amsterdam Centrum", "url": "https://www.filmladder.nl/bioscoop/pathe-tuschinski-amsterdam"},
    {"id": "pathe-de-munt", "name": "Pathé de Munt", "city": "Amsterdam Centrum", "url": "https://www.filmladder.nl/bioscoop/pathe-de-munt-amsterdam"},
    {"id": "filmhallen", "name": "De FilmHallen", "city": "Amsterdam West", "url": "https://www.filmladder.nl/bioscoop/de-filmhallen-amsterdam"},
    {"id": "eye", "name": "Eye Filmmuseum", "city": "Amsterdam Noord", "url": "https://www.filmladder.nl/bioscoop/eye-amsterdam"},
    {"id": "rialto-de-pijp", "name": "Rialto De Pijp", "city": "Amsterdam Zuid", "url": "https://www.filmladder.nl/bioscoop/rialto-de-pijp-amsterdam"},
    {"id": "the-movies", "name": "The Movies", "city": "Amsterdam Centrum", "url": "https://www.filmladder.nl/bioscoop/the-movies-amsterdam"},
    {"id": "lab111", "name": "LAB111", "city": "Amsterdam West", "url": "https://www.filmladder.nl/bioscoop/lab111-amsterdam"},
    {"id": "kriterion", "name": "Kriterion", "city": "Amsterdam Oost", "url": "https://www.filmladder.nl/bioscoop/kriterion-amsterdam"},
    {"id": "filmhuis-bussum", "name": "Filmhuis Bussum", "city": "Bussum", "url": "https://www.filmladder.nl/bioscoop/filmhuis-bussum"},
    {"id": "vue-hilversum", "name": "Vue Hilversum", "city": "Hilversum", "url": "https://www.filmladder.nl/bioscoop/vue-hilversum-hilversum"},
    {"id": "filmtheater-hilversum", "name": "Filmtheater Hilversum", "city": "Hilversum", "url": "https://www.filmladder.nl/bioscoop/filmtheater-hilversum-hilversum"},
    {"id": "kinepolis-almere", "name": "Kinepolis Almere", "city": "Almere", "url": "https://www.filmladder.nl/bioscoop/kinepolis-almere-almere"},
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; MijnFilmLadderBot/1.0; +https://github.com)"
}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def detect_language(title: str) -> str:
    upper = title.upper()
    if "(NL)" in upper or "NEDERLANDS" in upper or "(N.G.)" in upper:
        return "NL"
    return "OV"


def detect_is_kids(title: str, genres: list, kijkwijzer: str) -> bool:
    if kijkwijzer in ("AL", "6"):
        return True
    lower_genres = [g.lower() for g in genres]
    if any(g in lower_genres for g in ("familie", "family", "kids", "animatie", "animation")):
        return True
    if any(k in title.lower() for k in ("(nl)", "dikkie dik", "buurman", "peppa", "paw patrol", "wilde robot", "paddington")):
        return True
    return False


def scrape_theater(theater: dict, movies_map: dict):
    """Fetches a single theater page from filmladder.nl and merges showtimes into movies_map."""
    try:
        resp = requests.get(theater["url"], headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except Exception as e:
        print(f"Warning: could not fetch {theater['name']}: {e}")
        return

    soup = BeautifulSoup(resp.text, "html.parser")

    # Filmladder lists movies inside sections/articles with time tags.
    # Because HTML structure can change, we look for movie links paired with HH:MM times.
    for block in soup.select(".movie-item, .film, article, .screening-group"):
        title_el = block.select_one("h2, h3, .title, a[href*='/film/']")
        if not title_el:
            continue

        title = title_el.get_text(" ", strip=True)
        if not title:
            continue

        times = []
        for time_el in block.select("time, .time, .showtime"):
            match = re.search(r"\b([0-2]?\d:[0-5]\d)\b", time_el.get_text(" ", strip=True))
            if match:
                t = match.group(1)
                if t not in times:
                    times.append(t)

        if not times:
            continue

        movie_id = slugify(title)
        if movie_id not in movies_map:
            lang = detect_language(title)
            kijkwijzer = "6" if lang == "NL" else "12"
            genres = ["Family", "Animation"] if lang == "NL" else ["Drama"]
            movies_map[movie_id] = {
                "id": movie_id,
                "title": title,
                "duration": 100,
                "kijkwijzer": kijkwijzer,
                "language": lang,
                "isKids": detect_is_kids(title, genres, kijkwijzer),
                "genres": genres,
                "synopsis": f"Now playing at {theater['name']}. Click a showtime to view details on filmladder.nl.",
                "ratings": {},
                "showtimes": {"today": {}, "tomorrow": {}, "weekend": {}},
            }

        # Add scraped times to today's bucket (can be extended per-day if filmladder URL date params are added)
        movies_map[movie_id]["showtimes"]["today"][theater["id"]] = sorted(times)


def main():
    movies_map = {}
    for theater in THEATERS:
        print(f"Fetching {theater['name']}...")
        scrape_theater(theater, movies_map)

    output = {
        "updatedAt": datetime.utcnow().isoformat() + "Z",
        "theaters": THEATERS,
        "movies": sorted(movies_map.values(), key=lambda m: m["title"]),
    }

    with open("schedule.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"Done! Saved {len(output['movies'])} movies to schedule.json.")


if __name__ == "__main__":
    main()
