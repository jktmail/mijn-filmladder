import json
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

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
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "nl-NL,nl;q=0.9,en;q=0.8",
}

KIDS_KEYWORDS = [
    "disney", "pixar", "dikkie dik", "paddington", "angry birds",
    "cat in the hat", "asterix", "wilde robot", "buurman", "peppa",
    "juf braaksel", "ernest", "magische jungle", "muizenjacht", "muppet",
    "grinch", "kinderen", "familie",
]

DUTCH_WEEKDAYS = [
    "maandag", "dinsdag", "woensdag", "donderdag",
    "vrijdag", "zaterdag", "zondag"
]

DAY_NAMES = ["vandaag", "morgen"] + DUTCH_WEEKDAYS


def build_label_to_date_map():
    """Maps Dutch day labels (vandaag, morgen, zondag, etc.) to YYYY-MM-DD in Amsterdam time."""
    today = datetime.now(ZoneInfo("Europe/Amsterdam")).date()
    mapping = {
        "vandaag": today.isoformat(),
        "morgen": (today + timedelta(days=1)).isoformat(),
    }
    for offset in range(7):
        d = today + timedelta(days=offset)
        nl_name = DUTCH_WEEKDAYS[d.weekday()]
        if nl_name not in mapping:
            mapping[nl_name] = d.isoformat()
    return mapping


LABEL_TO_DATE = build_label_to_date_map()


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def parse_rating(text):
    m = re.search(r"(\d\.\d)\s*★", text)
    return float(m.group(1)) if m else None


def parse_showtimes(text):
    return list(dict.fromkeys(re.findall(r"\b([012]\d:\d{2})\b", text)))


def parse_times_by_date(block_text):
    """Splits a movie row's text by Dutch day headers and maps each to YYYY-MM-DD."""
    pattern = r"\b(" + "|".join(DAY_NAMES) + r")\b"
    matches = list(re.finditer(pattern, block_text.lower()))
    if not matches:
        today_iso = LABEL_TO_DATE["vandaag"]
        return {today_iso: parse_showtimes(block_text)}

    by_date = {}
    for i, m in enumerate(matches):
        day_label = m.group(1)
        date_iso = LABEL_TO_DATE.get(day_label)
        if not date_iso:
            continue
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(block_text)
        times = parse_showtimes(block_text[start:end])
        if times:
            existing = by_date.get(date_iso, [])
            by_date[date_iso] = list(dict.fromkeys(existing + times))

    return by_date


def scrape_theater(theater, movies_map):
    print(f"Fetching {theater['name']}...")
    try:
        resp = requests.get(theater["url"], headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except Exception as e:
        print(f"Warning: could not fetch {theater['name']}: {e}")
        return

    soup = BeautifulSoup(resp.text, "html.parser")
    links = soup.select("a.movie-link")
    print(f"  Found {len(links)} movie links at {theater['name']}")

    seen_movie_ids = set()

    for link in links:
        title = link.get("title") or link.get_text(" ", strip=True)
        if not title:
            continue

        movie_id = slugify(title)
        if movie_id in seen_movie_ids:
            continue
        seen_movie_ids.add(movie_id)

        container = link.find_parent(["li", "tr", "article", "div"], class_=True) or link.parent
        block_text = container.get_text(" ", strip=True) if container else ""

        rating = parse_rating(block_text)
        is_nl = "(NL)" in title or " NL " in f" {block_text} "
        is_ov = "(OV)" in title or " OV " in f" {block_text} "
        is_kids = is_nl or any(k in title.lower() for k in KIDS_KEYWORDS)

        date_times = parse_times_by_date(block_text)

        if movie_id not in movies_map:
            movies_map[movie_id] = {
                "id": movie_id,
                "title": title,
                "genres": ["Family / Kids"] if is_kids else ["Feature"],
                "ageRating": "AL" if is_kids else "12",
                "isKids": is_kids,
                "language": "NL" if is_nl else ("OV" if is_ov else "OV"),
                "duration": "",
                "ratings": {
                    "imdb": rating,
                    "rt": None,
                    "metacritic": None,
                    "moviemeter": None,
                },
                "showtimes": [],
            }

        if rating and not movies_map[movie_id]["ratings"]["imdb"]:
            movies_map[movie_id]["ratings"]["imdb"] = rating

        for date_iso, times in date_times.items():
            if times:
                movies_map[movie_id]["showtimes"].append({
                    "theaterId": theater["id"],
                    "times": times[:12],
                    "day": date_iso,
                })


def main():
    movies_map = {}
    for theater in THEATERS:
        scrape_theater(theater, movies_map)

    movies = list(movies_map.values())
    output = {
        "updatedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "theaters": THEATERS,
        "movies": movies,
    }

    with open("schedule.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"Done! Saved {len(movies)} movies to schedule.json.")


if __name__ == "__main__":
    main()
