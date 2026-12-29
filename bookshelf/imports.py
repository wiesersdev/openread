"""Goodreads, The StoryGraph and Letterboxd exports."""

import csv
import io
import re
import zipfile
from dataclasses import dataclass

from django.core.exceptions import ValidationError

from bookshelf.models import Reading, Watch
from catalogue.models import Expression, Movie
from catalogue.selectors import edition_by_isbn

SOURCES = {
    "goodreads": {
        "name": "Goodreads",
        "kind": "book",
        "group": "Books",
        "site": "https://www.goodreads.com/review/import",
        "accept": ".csv,text/csv",
        "steps": [
            "On Goodreads, go to My Books, then Import and export.",
            "Click Export Library. Goodreads prepares the file, which can take a minute.",
            "Download goodreads_library_export.csv and choose it here.",
        ],
        "title": "title",
        "author": "author",
        "status": "exclusive shelf",
        "isbn": "isbn13",
        "first_author": False,
    },
    "storygraph": {
        "name": "The StoryGraph",
        "kind": "book",
        "group": "Books",
        "site": "https://app.thestorygraph.com/",
        "accept": ".csv,text/csv",
        "steps": [
            "On The StoryGraph, open the menu under your profile picture and go to Manage Account.",
            "Choose Export StoryGraph Library and generate the export, which can take a minute.",
            "Download the CSV file and choose it here.",
        ],
        "title": "title",
        "author": "authors",
        "status": "read status",
        "isbn": "isbn/uid",
        "first_author": True,
    },
    "letterboxd": {
        "name": "Letterboxd",
        "kind": "movie",
        "group": "Movies",
        "site": "https://letterboxd.com/data/export/",
        "accept": ".csv,.zip,text/csv,application/zip",
        "steps": [
            "On Letterboxd, open Settings, then Import & Export, or go to letterboxd.com/data/export.",
            "Export your data. Letterboxd prepares a zip, which can take a minute.",
            "Choose the zip here, or a CSV from it such as watched.csv or watchlist.csv.",
        ],
    },
}

SHELVES = {
    "read": Reading.Status.FINISHED,
    "currently-reading": Reading.Status.READING,
    "to-read": Reading.Status.WANT,
}


@dataclass(frozen=True)
class MatchedRow:
    title: str
    author: str
    status: str
    work: object | None = None
    movie: object | None = None
    kind: str = "book"


def status_for(shelf: str) -> str | None:
    shelf = shelf.strip().lower()
    if shelf in SHELVES:
        return SHELVES[shelf]
    if re.search(r"dnf|did-not-finish|not-finished|unfinished|abandon|gave-up", shelf):
        return Reading.Status.STOPPED
    if re.search(r"paus|on-hold", shelf):
        return Reading.Status.PAUSED
    return None


def parse_upload(upload, source: str) -> list[MatchedRow]:
    spec = SOURCES.get(source)
    if spec is None:
        raise ValidationError("Choose Goodreads, The StoryGraph or Letterboxd.")
    payload = upload.read()
    limit = 8_000_000 if spec["kind"] == "movie" else 2_000_000
    if len(payload) > limit:
        raise ValidationError("That file is too large.")
    if spec["kind"] == "movie":
        return parse_letterboxd(payload, upload.name or "")
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("Save the export as UTF-8 CSV.") from exc
    return parse_export(text, source)


def parse_export(payload: str, source: str) -> list[MatchedRow]:
    """Read one site's export and match each row to a work, when we have it."""
    spec = SOURCES.get(source)
    if spec is None or spec.get("kind") != "book":
        raise ValidationError("Choose Goodreads or The StoryGraph.")
    if len(payload) > 2_000_000:
        raise ValidationError("That file is too large.")
    sample = payload[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(payload), dialect=dialect)
    if not reader.fieldnames:
        raise ValidationError("That file has no header row.")
    fields = {name.strip().lower(): name for name in reader.fieldnames if name}
    missing = [spec[key] for key in ("title", "author", "status") if spec[key] not in fields]
    if missing:
        raise ValidationError(
            f"That doesn't look like an export from {spec['name']}. Choose the CSV file {spec['name']} gives you."
        )
    title_key = fields[spec["title"]]
    author_key = fields[spec["author"]]
    status_key = fields[spec["status"]]
    isbn_key = fields.get(spec["isbn"])

    rows: list[MatchedRow] = []
    for record in reader:
        if len(rows) >= 5000:
            break
        title = (record.get(title_key) or "").strip()
        if not title:
            continue
        status = status_for(record.get(status_key) or "")
        if status is None:
            continue
        author = (record.get(author_key) or "").strip()
        if spec["first_author"]:
            author = author.split(",")[0].strip()
        isbn = (record.get(isbn_key) or "").strip() if isbn_key else ""
        isbn = isbn.replace("=", "").replace('"', "")
        rows.append(MatchedRow(title=title, author=author, status=status, work=_match(title, isbn), kind="book"))
    if not rows:
        raise ValidationError("No books with a known status were found in that file.")
    return rows


def parse_letterboxd(payload: bytes, filename: str) -> list[MatchedRow]:
    if payload[:2] == b"PK":
        return _letterboxd_zip(payload)
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("Save the export as UTF-8 CSV, or choose the Letterboxd zip.") from exc
    status = Watch.Status.WANT if "watchlist" in filename.lower() else Watch.Status.WATCHED
    rows = _letterboxd_csv(text, status)
    if not rows:
        raise ValidationError("No films were found in that file.")
    return rows


def _letterboxd_zip(payload: bytes) -> list[MatchedRow]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile as exc:
        raise ValidationError("That zip could not be read.") from exc
    names = {name.rsplit("/", 1)[-1].lower(): name for name in archive.namelist() if not name.endswith("/")}
    rows: list[MatchedRow] = []
    if "watchlist.csv" in names:
        rows.extend(_letterboxd_csv(_zip_text(archive, names["watchlist.csv"]), Watch.Status.WANT))
    watched_name = next((name for name in ("watched.csv", "diary.csv") if name in names), None)
    if watched_name:
        rows.extend(_letterboxd_csv(_zip_text(archive, names[watched_name]), Watch.Status.WATCHED))
    if not rows:
        raise ValidationError("That zip has no watchlist.csv or watched.csv.")
    return _prefer_watched(rows)


def _zip_text(archive: zipfile.ZipFile, name: str) -> str:
    try:
        return archive.read(name).decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("Save the export as UTF-8 CSV.") from exc


def _letterboxd_csv(payload: str, status: str) -> list[MatchedRow]:
    sample = payload[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(payload), dialect=dialect)
    if not reader.fieldnames:
        raise ValidationError("That file has no header row.")
    fields = {name.strip().lower(): name for name in reader.fieldnames if name}
    title_key = fields.get("name") or fields.get("title")
    if title_key is None:
        raise ValidationError(
            "That doesn't look like a Letterboxd export. Choose the zip or a CSV Letterboxd gives you."
        )
    year_key = fields.get("year")
    rows: list[MatchedRow] = []
    for record in reader:
        if len(rows) >= 5000:
            break
        title = (record.get(title_key) or "").strip()
        if not title:
            continue
        year = _year(record.get(year_key) if year_key else "")
        rows.append(
            MatchedRow(
                title=title,
                author=str(year) if year else "",
                status=status,
                movie=_match_movie(title, year),
                kind="movie",
            )
        )
    return rows


def _prefer_watched(rows: list[MatchedRow]) -> list[MatchedRow]:
    chosen: dict[tuple[str, str], MatchedRow] = {}
    for row in rows:
        key = (row.title.casefold(), row.author)
        current = chosen.get(key)
        if current is None or row.status == Watch.Status.WATCHED:
            chosen[key] = row
    return list(chosen.values())


def _year(value: str | None) -> int | None:
    digits = re.sub(r"[^0-9]", "", value or "")
    if len(digits) != 4:
        return None
    return int(digits)


def _match(title: str, isbn: str):
    digits = re.sub(r"[^0-9Xx]", "", isbn)
    if len(digits) == 10:
        digits = _isbn13(digits)
    if len(digits) == 13:
        edition = edition_by_isbn(digits)
        if edition is not None:
            return edition.expression.work
    expression = Expression.objects.select_related("work").filter(title__iexact=title).order_by("-is_original").first()
    return expression.work if expression is not None else None


def _match_movie(title: str, year: int | None):
    found = Movie.objects.filter(title__iexact=title)
    if year:
        same_year = found.filter(year=year).first()
        if same_year is not None:
            return same_year
    return found.first()


def _isbn13(isbn10: str) -> str:
    core = "978" + isbn10[:9]
    total = sum((1 if index % 2 == 0 else 3) * int(digit) for index, digit in enumerate(core))
    check = (10 - (total % 10)) % 10
    return core + str(check)
