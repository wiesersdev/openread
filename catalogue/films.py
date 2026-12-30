"""Films Wikidata has that OpenRead does not, so a search can offer them."""

import re
import urllib.parse

from catalogue.clients.openlibrary import Unavailable, get_json
from catalogue.clients.wikidata import query
from catalogue.models import Movie
from catalogue.services import movie_create

SEARCH = "https://www.wikidata.org/w/api.php"
ITEM = re.compile(r"Q\d+")
FILM = "wd:Q11424"


def _poster(filename: str) -> str:
    name = urllib.parse.unquote(filename.rsplit("/", 1)[-1])
    return f"https://commons.wikimedia.org/wiki/Special:FilePath/{urllib.parse.quote(name)}?width=500"


def search_films(term: str) -> list[dict] | None:
    """Films for this search that are not stored yet. None when Wikidata doesn't answer."""
    term = term.strip()
    if len(term) < 3:
        return []
    try:
        payload = get_json(
            SEARCH,
            {
                "action": "wbsearchentities",
                "search": term,
                "language": "en",
                "uselang": "en",
                "type": "item",
                "limit": 12,
                "format": "json",
            },
            timeout=8,
        )
    except Unavailable:
        return None
    ids = [row.get("id") for row in payload.get("search") or [] if ITEM.fullmatch(str(row.get("id") or ""))]
    if not ids:
        return []
    values = " ".join(f"wd:{item}" for item in ids)
    try:
        rows = query(
            "SELECT ?item ?itemLabel ?itemDescription ?year ?directorLabel ?image WHERE { "
            f"VALUES ?item {{ {values} }} "
            f"?item wdt:P31/wdt:P279* {FILM} . "
            "OPTIONAL { ?item wdt:P577 ?date . BIND(YEAR(?date) AS ?year) } "
            "OPTIONAL { ?item wdt:P57 ?director } "
            "OPTIONAL { ?item wdt:P18 ?image } "
            'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } '
            "}"
        )
    except Unavailable:
        return None
    found = []
    seen = set()
    stored = set(Movie.objects.filter(wikidata__in=ids).values_list("wikidata", flat=True))
    for row in rows:
        item = row["item"]["value"].rsplit("/", 1)[-1]
        if item in seen or item in stored:
            continue
        seen.add(item)
        year_raw = row.get("year", {}).get("value")
        year = int(year_raw) if year_raw and year_raw.lstrip("-").isdigit() else None
        image = row.get("image", {}).get("value", "")
        found.append(
            {
                "wikidata": item,
                "title": (row.get("itemLabel", {}).get("value") or item)[:500],
                "director": (row.get("directorLabel", {}).get("value") or "")[:300],
                "year": year,
                "poster": _poster(image) if image else "",
                "blurb": (row.get("itemDescription", {}).get("value") or "")[:240],
            }
        )
    order = {item: index for index, item in enumerate(ids)}
    found.sort(key=lambda row: order.get(row["wikidata"], 99))
    return found


def adopt_film(
    *,
    wikidata: str,
    title: str,
    director: str,
    year: int | None,
    poster: str,
    overview: str = "",
) -> Movie:
    if not ITEM.fullmatch(wikidata):
        raise ValueError(wikidata)
    return movie_create(
        title=title.strip() or "Untitled",
        director=director.strip(),
        year=year,
        overview=overview,
        wikidata=wikidata,
        poster_source=poster,
    )
