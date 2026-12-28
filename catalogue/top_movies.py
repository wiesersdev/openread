"""The IMDb Top 100, stored as films in the catalogue.

The list is a snapshot of the IMDb Top 250 chart on 28 December 2026, first 100
places. Each film is identified by its Wikidata item. Titles, directors, years,
posters and the Wikipedia introduction are filled from Wikidata and English Wikipedia.
"""

from __future__ import annotations

import re
import time
import urllib.parse
from collections.abc import Callable

from catalogue.clients.openlibrary import Unavailable, get_json
from catalogue.films import _poster
from catalogue.models import Movie
from catalogue.services import movie_create

WIKIDATA = "https://www.wikidata.org/w/api.php"
WIKIPEDIA = "https://en.wikipedia.org/w/api.php"
BATCH = 40
# Wikipedia returns extracts for at most 20 pages in one request.
WIKI_BATCH = 20
PAUSE = 0.2
YEAR = re.compile(r"([+-]?\d{1,4})")
ITEM = re.compile(r"Q\d+")

# Ranked as on the IMDb Top 250 chart, 28 December 2026.
TOP_MOVIES = [
    {"wikidata": "Q172241", "title": "The Shawshank Redemption", "year": 1994},
    {"wikidata": "Q47703", "title": "The Godfather", "year": 1972},
    {"wikidata": "Q163872", "title": "The Dark Knight", "year": 2008},
    {"wikidata": "Q184768", "title": "The Godfather Part II", "year": 1974},
    {"wikidata": "Q131074", "title": "The Lord of the Rings: The Return of the King", "year": 2003},
    {"wikidata": "Q2345", "title": "12 Angry Men", "year": 1957},
    {"wikidata": "Q483941", "title": "Schindler's List", "year": 1993},
    {"wikidata": "Q127367", "title": "The Lord of the Rings: The Fellowship of the Ring", "year": 2001},
    {"wikidata": "Q104123", "title": "Pulp Fiction", "year": 1994},
    {"wikidata": "Q164963", "title": "The Lord of the Rings: The Two Towers", "year": 2002},
    {"wikidata": "Q41483", "title": "The Good, the Bad and the Ugly", "year": 1966},
    {"wikidata": "Q134773", "title": "Forrest Gump", "year": 1994},
    {"wikidata": "Q25188", "title": "Inception", "year": 2010},
    {"wikidata": "Q190050", "title": "Fight Club", "year": 1999},
    {"wikidata": "Q181795", "title": "Star Wars: Episode V - The Empire Strikes Back", "year": 1980},
    {"wikidata": "Q83495", "title": "The Matrix", "year": 1999},
    {"wikidata": "Q13417189", "title": "Interstellar", "year": 2014},
    {"wikidata": "Q42047", "title": "GoodFellas", "year": 1990},
    {"wikidata": "Q171669", "title": "One Flew Over the Cuckoo's Nest", "year": 1975},
    {"wikidata": "Q190908", "title": "Seven", "year": 1995},
    {"wikidata": "Q204191", "title": "It's a Wonderful Life", "year": 1946},
    {"wikidata": "Q133654", "title": "The Silence of the Lambs", "year": 1991},
    {"wikidata": "Q165817", "title": "Saving Private Ryan", "year": 1998},
    {"wikidata": "Q189540", "title": "Seven Samurai", "year": 1954},
    {"wikidata": "Q208263", "title": "The Green Mile", "year": 1999},
    {"wikidata": "Q220741", "title": "City of God", "year": 2002},
    {"wikidata": "Q19355", "title": "Life Is Beautiful", "year": 1997},
    {"wikidata": "Q170564", "title": "Terminator 2: Judgment Day", "year": 1991},
    {"wikidata": "Q91540", "title": "Back to the Future", "year": 1985},
    {"wikidata": "Q17738", "title": "Star Wars: Episode IV - A New Hope", "year": 1977},
    {"wikidata": "Q128518", "title": "Gladiator", "year": 2000},
    {"wikidata": "Q155653", "title": "Spirited Away", "year": 2001},
    {"wikidata": "Q150804", "title": "The Pianist", "year": 2002},
    {"wikidata": "Q18126825", "title": "Kill Bill: The Whole Bloody Affair", "year": 2004},
    {"wikidata": "Q61448040", "title": "Parasite", "year": 2019},
    {"wikidata": "Q274520", "title": "Grave of the Fireflies", "year": 1988},
    {"wikidata": "Q1584406", "title": "Harakiri", "year": 1962},
    {"wikidata": "Q36479", "title": "The Lion King", "year": 1994},
    {"wikidata": "Q163038", "title": "Psycho", "year": 1960},
    {"wikidata": "Q172975", "title": "The Departed", "year": 2006},
    {"wikidata": "Q15648198", "title": "Whiplash", "year": 2014},
    {"wikidata": "Q46551", "title": "The Prestige", "year": 2006},
    {"wikidata": "Q208572", "title": "American History X", "year": 1998},
    {"wikidata": "Q76448600", "title": "Spider-Man: Across the Spider-Verse", "year": 2023},
    {"wikidata": "Q464032", "title": "Cinema Paradiso", "year": 1988},
    {"wikidata": "Q484675", "title": "Léon: The Professional", "year": 1994},
    {"wikidata": "Q132689", "title": "Casablanca", "year": 1942},
    {"wikidata": "Q595", "title": "The Intouchables", "year": 2011},
    {"wikidata": "Q132351", "title": "The Usual Suspects", "year": 1995},
    {"wikidata": "Q571032", "title": "Django Unchained", "year": 2012},
    {"wikidata": "Q103569", "title": "Alien", "year": 1979},
    {"wikidata": "Q34414", "title": "Rear Window", "year": 1954},
    {"wikidata": "Q45602", "title": "Modern Times", "year": 1936},
    {"wikidata": "Q168154", "title": "Once Upon a Time in the West", "year": 1968},
    {"wikidata": "Q104905", "title": "WALL·E", "year": 2008},
    {"wikidata": "Q182692", "title": "Apocalypse Now", "year": 1979},
    {"wikidata": "Q238211", "title": "City Lights", "year": 1931},
    {"wikidata": "Q23780914", "title": "Avengers: Infinity War", "year": 2018},
    {"wikidata": "Q190525", "title": "Memento", "year": 2000},
    {"wikidata": "Q109228991", "title": "Dune: Part Two", "year": 2024},
    {"wikidata": "Q174284", "title": "Raiders of the Lost Ark", "year": 1981},
    {"wikidata": "Q29588607", "title": "Spider-Man: Into the Spider-Verse", "year": 2018},
    {"wikidata": "Q153882", "title": "The Lives of Others", "year": 2006},
    {"wikidata": "Q196977", "title": "Witness for the Prosecution", "year": 1957},
    {"wikidata": "Q193570", "title": "Sunset Boulevard", "year": 1950},
    {"wikidata": "Q747936", "title": "Paths of Glory", "year": 1957},
    {"wikidata": "Q153723", "title": "Inglourious Basterds", "year": 2009},
    {"wikidata": "Q109116", "title": "The Great Dictator", "year": 1940},
    {"wikidata": "Q186341", "title": "The Shining", "year": 1980},
    {"wikidata": "Q104814", "title": "Aliens", "year": 1986},
    {"wikidata": "Q244878", "title": "High and Low", "year": 1963},
    {"wikidata": "Q23781155", "title": "Avengers: Endgame", "year": 2019},
    {"wikidata": "Q193835", "title": "Good Will Hunting", "year": 1997},
    {"wikidata": "Q122921105", "title": "12th Fail", "year": 2023},
    {"wikidata": "Q5815826", "title": "Coco", "year": 2017},
    {"wikidata": "Q171048", "title": "Toy Story", "year": 1995},
    {"wikidata": "Q189330", "title": "The Dark Knight Rises", "year": 2012},
    {"wikidata": "Q190956", "title": "Amadeus", "year": 1984},
    {"wikidata": "Q21697406", "title": "Your Name.", "year": 2016},
    {"wikidata": "Q130598228", "title": "Attack on Titan: The Last Attack", "year": 2024},
    {"wikidata": "Q229633", "title": "3 Idiots", "year": 2009},
    {"wikidata": "Q162729", "title": "Braveheart", "year": 1995},
    {"wikidata": "Q62730", "title": "Das Boot", "year": 1981},
    {"wikidata": "Q186572", "title": "Princess Mononoke", "year": 1997},
    {"wikidata": "Q475693", "title": "Oldboy", "year": 2003},
    {
        "wikidata": "Q105702",
        "title": "Dr. Strangelove or: How I Learned to Stop Worrying and Love the Bomb",
        "year": 1964,
    },
    {"wikidata": "Q25139", "title": "American Beauty", "year": 1999},
    {"wikidata": "Q51803319", "title": "Capernaum", "year": 2018},
    {"wikidata": "Q309153", "title": "Singin' in the Rain", "year": 1952},
    {"wikidata": "Q206388", "title": "Once Upon a Time in America", "year": 1984},
    {"wikidata": "Q42759035", "title": "Joker", "year": 2019},
    {"wikidata": "Q187278", "title": "Toy Story 3", "year": 2010},
    {"wikidata": "Q131547207", "title": "The Odyssey", "year": 2026},
    {"wikidata": "Q181803", "title": "Star Wars: Episode VI - Return of the Jedi", "year": 1983},
    {"wikidata": "Q1212650", "title": "Incendies", "year": 2010},
    {"wikidata": "Q1130395", "title": "Come and See", "year": 1985},
    {"wikidata": "Q487181", "title": "Requiem for a Dream", "year": 2000},
    {"wikidata": "Q152105", "title": "Ikiru", "year": 1952},
    {"wikidata": "Q32303", "title": "The Hunt", "year": 2012},
    {"wikidata": "Q208269", "title": "Eternal Sunshine of the Spotless Mind", "year": 2004},
]


def _label(entity: dict) -> str:
    labels = entity.get("labels") or {}
    for language in ("en", "mul"):
        value = (labels.get(language) or {}).get("value") or ""
        if value:
            return value
    return ""


def _claim_ids(entity: dict, prop: str) -> list[str]:
    found = []
    for claim in (entity.get("claims") or {}).get(prop) or []:
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
        item = value.get("id") if isinstance(value, dict) else ""
        if item and ITEM.fullmatch(item) and item not in found:
            found.append(item)
    return found


def _claim_text(entity: dict, prop: str) -> str:
    for claim in (entity.get("claims") or {}).get(prop) or []:
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(value, str) and value:
            return value
    return ""


def _year(entity: dict) -> int | None:
    years = []
    for claim in (entity.get("claims") or {}).get("P577") or []:
        stamp = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
        match = YEAR.search(str(stamp.get("time") or ""))
        if match:
            years.append(int(match.group(1)))
    return min(years) if years else None


def _clean_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _overview(text: str) -> str:
    paragraphs = [" ".join(part.split()) for part in (text or "").splitlines() if part.strip()]
    return "\n\n".join(paragraphs)


def _entities(ids: list[str], fetch: Callable) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for start in range(0, len(ids), BATCH):
        chunk = ids[start : start + BATCH]
        payload = fetch(
            WIKIDATA,
            {
                "action": "wbgetentities",
                "ids": "|".join(chunk),
                "props": "labels|claims|sitelinks",
                "languages": "en|mul",
                "sitefilter": "enwiki",
                "format": "json",
            },
            timeout=30,
        )
        found.update(payload.get("entities") or {})
        if start + BATCH < len(ids):
            time.sleep(PAUSE)
    return found


def _wikipedia(titles: list[str], fetch: Callable) -> dict[str, dict]:
    found: dict[str, dict] = {}
    unique = [title for title in dict.fromkeys(titles) if title]
    for start in range(0, len(unique), WIKI_BATCH):
        chunk = unique[start : start + WIKI_BATCH]
        payload = fetch(
            WIKIPEDIA,
            {
                "action": "query",
                "prop": "pageimages|extracts",
                "exintro": 1,
                "explaintext": 1,
                "piprop": "thumbnail",
                "pithumbsize": 500,
                "pilicense": "any",
                "titles": "|".join(chunk),
                "redirects": 1,
                "format": "json",
                "formatversion": 2,
            },
            timeout=30,
        )
        pages = ((payload.get("query") or {}).get("pages")) or []
        redirects = {
            row["from"]: row["to"] for row in ((payload.get("query") or {}).get("redirects") or []) if row.get("to")
        }
        by_title = {page.get("title"): page for page in pages if page.get("title")}
        for title in chunk:
            page = by_title.get(redirects.get(title, title)) or by_title.get(title)
            if page:
                found[title] = page
        if start + WIKI_BATCH < len(unique):
            time.sleep(PAUSE)
    return found


def film_records(fetch: Callable | None = None, rows: list[dict] | None = None) -> list[dict]:
    """Look up each listed film on Wikidata and Wikipedia."""
    fetch = fetch or get_json
    rows = TOP_MOVIES if rows is None else rows
    ids = [row["wikidata"] for row in rows]
    entities = _entities(ids, fetch)
    directors = []
    for entity in entities.values():
        directors.extend(_claim_ids(entity, "P57"))
    people = _entities(list(dict.fromkeys(directors)), fetch) if directors else {}
    wiki_titles = []
    for row in rows:
        entity = entities.get(row["wikidata"]) or {}
        wiki_titles.append(((entity.get("sitelinks") or {}).get("enwiki") or {}).get("title") or row["title"])
    pages = _wikipedia(wiki_titles, fetch)
    records = []
    for row, wiki_title in zip(rows, wiki_titles, strict=True):
        entity = entities.get(row["wikidata"]) or {}
        page = pages.get(wiki_title) or {}
        names = [_label(people.get(item) or {}) for item in _claim_ids(entity, "P57")]
        image = _claim_text(entity, "P18")
        wiki_poster = _clean_url(((page.get("thumbnail") or {}).get("source")) or "")
        commons = _poster(image) if image and not image.lower().endswith(".svg") else ""
        poster = wiki_poster or commons
        records.append(
            {
                "wikidata": row["wikidata"],
                "title": (_label(entity) or wiki_title or row["title"])[:500],
                "director": ", ".join(name for name in names if name)[:300],
                "year": _year(entity) or row["year"],
                "overview": _overview(page.get("extract") or ""),
                "poster": poster,
            }
        )
    return records


def _store(record: dict) -> tuple[Movie, bool]:
    existed = Movie.objects.filter(wikidata=record["wikidata"]).exists()
    movie = movie_create(
        title=record["title"],
        director=record["director"],
        year=record["year"],
        overview=record["overview"],
        wikidata=record["wikidata"],
        poster_source=record["poster"],
    )
    changed = []
    if record["director"] and movie.director != record["director"]:
        movie.director = record["director"]
        changed.append("director")
    if record["year"] and movie.year != record["year"]:
        movie.year = record["year"]
        changed.append("year")
    if record["overview"] and movie.overview != record["overview"]:
        movie.overview = record["overview"]
        changed.append("overview")
    if record["poster"] and not movie.poster and movie.poster_source != record["poster"]:
        movie.poster_source = record["poster"]
        changed.append("poster_source")
    if changed:
        movie.save()
    return movie, not existed


def import_films(
    rows: list[dict], *, fetch: Callable | None = None, write: Callable[[str], None] | None = None
) -> list[Movie]:
    """Add the listed films, or fill in a film that is already stored."""
    say = write or (lambda _line: None)
    try:
        records = film_records(fetch, rows)
    except Unavailable as error:
        raise Unavailable(f"Wikidata or Wikipedia did not answer: {error}") from error
    saved = []
    added = 0
    for record in records:
        movie, created = _store(record)
        saved.append(movie)
        added += int(created)
        say(f"{'Added' if created else 'Kept'} {movie.title}")
    say(f"Stored {len(saved)} films, {added} new.")
    return saved


def import_top_movies(*, fetch: Callable | None = None, write: Callable[[str], None] | None = None) -> list[Movie]:
    """Add the Top 100 films, or fill in a film that is already stored."""
    return import_films(TOP_MOVIES, fetch=fetch, write=write)


def import_more_movies(*, fetch: Callable | None = None, write: Callable[[str], None] | None = None) -> list[Movie]:
    """Add the next 1,000 films, or fill in a film that is already stored."""
    from catalogue.more_movies import MORE_MOVIES

    return import_films(MORE_MOVIES, fetch=fetch, write=write)
