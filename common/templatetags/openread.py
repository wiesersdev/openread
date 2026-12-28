from django import forms, template
from django.contrib.staticfiles.storage import staticfiles_storage

from common.languages import language_name
from tracks.backdrops import for_track

register = template.Library()


@register.simple_tag
def app_static(path: str) -> str:
    """A root-relative static URL, served by the app rather than blob storage.

    {% static %} in production can point at Azure Blob Storage. Our site JS is
    loaded as ES modules, so it must come from the app origin (WhiteNoise still
    has the collected files). Bootstrap itself is imported from those modules
    via a relative path — never also as its own hashed <script>, or the browser
    loads two copies and every menu/drawer click toggles twice.
    """
    name = path
    stored = getattr(staticfiles_storage, "stored_name", None)
    if stored is not None:
        try:
            name = stored(path)
        except ValueError:
            name = path
    return f"/static/{str(name).lstrip('/')}"


@register.filter
def language(code: str) -> str:
    return language_name(code or "")


@register.filter
def first_paragraph(text: str) -> str:
    return (text or "").split("\n\n", 1)[0].strip()


@register.filter
def after_first_paragraph(text: str) -> str:
    parts = (text or "").split("\n\n", 1)
    return parts[1].strip() if len(parts) > 1 else ""


@register.filter
def surname(authors: str) -> str:
    """The last word of the first author: "Jane Austen, ..." becomes "Austen"."""
    first = (authors or "").split(",", 1)[0].strip()
    parts = first.split()
    return parts[-1] if parts else ""


def _cover_url(work) -> str:
    if work is None:
        return ""
    source = ""
    for expression in work.expressions.all():
        for edition in expression.editions.all():
            if edition.cover:
                return edition.cover.url
            if edition.cover_source and not source:
                source = edition.cover_source
    return source


def _stop_cover(stop) -> str:
    if stop.movie_id:
        return stop.movie.cover_url
    return _cover_url(stop.work)


def _excerpt(text: str, length: int = 280) -> str:
    words = (text or "").strip()
    if len(words) <= length:
        return words
    cut = words.rfind(" ", 0, length)
    return f"{words[: cut if cut > 0 else length]}…"


def _fan(track, width: int):
    """Covers for a shelf: the same width on every track, overlapping enough to fit."""
    stops = list(track.stops.all())
    shown = stops[:10]
    count = len(shown) or 1
    overlap = max(0.05, (1 - 88 / (count * width)) / 2)
    spread = max(0.02, min(overlap - 0.04, (1 - 94 / (count * width)) / 2))
    tilt = min(5, 24 / count)
    middle = (len(shown) - 1) / 2 if shown else 0
    covers = []
    for index, stop in enumerate(shown):
        offset = index - middle
        covers.append(
            {
                "src": _stop_cover(stop),
                "rotate": f"{offset * tilt:.2f}",
                "z": 10 - round(abs(offset)),
            }
        )
    return covers, overlap, spread, len(stops)


@register.inclusion_tag("includes/track_shelf.html")
def track_shelf(track, large=False):
    """The fanned covers. large is the banner at the top of a track's page."""
    width = 12 if large else 24
    covers, overlap, spread, total = _fan(track, width)
    return {
        "track": track,
        "covers": covers,
        "overlap": f"{overlap:.3f}",
        "spread": f"{spread:.3f}",
        "cover_width": width,
        "total": total,
        "more": max(total - 10, 0),
        "backdrop": for_track(track),
        "large": large,
    }


def _card_year(year: int | None) -> str:
    if year is None:
        return ""
    return f"{-year} BC" if year < 0 else str(year)


@register.inclusion_tag("includes/track_row.html")
def track_row(track):
    """A compact track link for a book or movie page: small shelf, title, count."""
    stops = list(track.stops.all())
    book_count = sum(1 for stop in stops if stop.work_id)
    movie_count = sum(1 for stop in stops if stop.movie_id)
    return {
        "track": track,
        "covers": [_stop_cover(stop) for stop in stops[:3]],
        "total": len(stops),
        "book_count": book_count,
        "movie_count": movie_count,
        "tagline": track.tagline or "",
        "backdrop": for_track(track),
    }


@register.inclusion_tag("includes/track_card.html")
def track_card(track, showcase=False, status="", progress=""):
    """The track card from openread.cloud: covers on a shelf, then why the track exists."""
    covers, overlap, spread, total = _fan(track, 26)
    stops = list(track.stops.all())
    years = []
    book_count = sum(1 for stop in stops if stop.work_id)
    movie_count = sum(1 for stop in stops if stop.movie_id)
    for stop in stops:
        year = stop.movie.year if stop.movie_id else (stop.work.year if stop.work_id else None)
        if year is not None:
            years.append(year)
    year_from = min(years) if years else None
    year_to = max(years) if years else None
    span = (
        f"{_card_year(year_from)} – {_card_year(year_to)}"
        if year_from is not None and year_to is not None and total > 1
        else ""
    )
    description = track.description or ""
    tagline = track.tagline or ""
    return {
        "track": track,
        "covers": covers,
        "more": max(total - 10, 0),
        "overlap": f"{overlap:.3f}",
        "spread": f"{spread:.3f}",
        "cover_width": 26,
        "total": total,
        "book_count": book_count,
        "movie_count": movie_count,
        "span": span,
        "showcase": showcase,
        "status": status,
        "progress": progress,
        "tags": list(track.tags or [])[:3],
        "backdrop": for_track(track),
        "tagline": tagline,
        "why": _excerpt(description) if description and description != tagline else "",
    }


@register.filter
def of_kind(cards, kind: str):
    """Books or movies from a mixed shelf of cards."""
    if not cards:
        return []
    if kind == "movie":
        return [card for card in cards if getattr(card, "kind", "book") == "movie"]
    return [card for card in cards if getattr(card, "kind", "book") != "movie"]


@register.filter
def bootstrap(field):
    """Render a bound field with Bootstrap's form classes."""
    widget = field.field.widget
    css = "check" if isinstance(widget, forms.CheckboxInput) else "form-control"
    attrs = {**widget.attrs, "class": css}
    if css == "form-control" and "placeholder" not in attrs:
        attrs["placeholder"] = " "
    return field.as_widget(attrs=attrs)
