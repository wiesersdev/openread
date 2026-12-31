from django import forms, template
from django.contrib.staticfiles.storage import staticfiles_storage

from common.languages import language_name
from tracks.backdrops import fallback_for, for_track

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


def _fan(track, width: int, fit: int = 88):
    """Covers for a shelf: the same width on every track, overlapping enough to fit."""
    stops = list(track.stops.all())
    shown = stops[:10]
    count = len(shown) or 1
    overlap = max(0.05, (1 - fit / (count * width)) / 2)
    spread = max(0.02, min(overlap - 0.04, (1 - (fit + 6) / (count * width)) / 2))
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
    width_sm = 28 if large else 24
    covers, overlap, spread, total = _fan(track, width)
    _, overlap_sm, spread_sm, _ = _fan(track, width_sm, fit=74 if large else 88)
    return {
        "track": track,
        "covers": covers,
        "overlap": f"{overlap:.3f}",
        "spread": f"{spread:.3f}",
        "cover_width": width,
        "overlap_sm": f"{overlap_sm:.3f}",
        "spread_sm": f"{spread_sm:.3f}",
        "cover_width_sm": width_sm,
        "total": total,
        "more": max(total - 10, 0),
        "backdrop": for_track(track),
        "fallback": fallback_for(track),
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
        "fallback": fallback_for(track),
    }


def _track_card_media(track):
    stops = list(track.stops.all())
    book_count = sum(1 for stop in stops if stop.work_id)
    movie_count = sum(1 for stop in stops if stop.movie_id)
    total = len(stops)
    years = []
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
    if movie_count and book_count:
        count = f"{total} items"
    elif movie_count:
        count = f"{movie_count} movie{'s' if movie_count != 1 else ''}"
    else:
        count = f"{total} book{'s' if total != 1 else ''}"
    return {
        "covers": [_stop_cover(stop) for stop in stops[:3]],
        "more": max(total - 3, 0),
        "book_count": book_count,
        "movie_count": movie_count,
        "count": count,
        "span": span,
        "tagline": track.tagline or "",
        "backdrop": for_track(track),
        "fallback": fallback_for(track),
    }


@register.inclusion_tag("includes/track_card.html")
def track_card(track, showcase=False, status="", progress=""):
    """A poster card: three covers, then title, tagline, and media on the card."""
    done = getattr(track, "card_done", 0)
    total = getattr(track, "card_total", 0)
    show_progress = getattr(track, "card_show_progress", False)
    if not progress and show_progress and total:
        progress = f"{done} of {total}"
    return {
        "track": track,
        "showcase": showcase,
        "status": status or getattr(track, "card_status", ""),
        "progress": progress,
        "show_progress": show_progress and bool(total),
        "done": done,
        "total": total,
        "rating_label": getattr(track, "rating_label", ""),
        "rating_count": getattr(track, "rating_count", 0),
        **_track_card_media(track),
    }


@register.simple_tag
def track_preview_covers(track):
    """The first few cover URLs, for the background preview on the track form."""
    if track is None:
        return []
    return [url for stop in list(track.stops.all())[:3] if (url := _stop_cover(stop))]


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
    if isinstance(widget, forms.FileInput):
        return field.as_widget()
    css = "check" if isinstance(widget, forms.CheckboxInput) else "form-control"
    attrs = {**widget.attrs, "class": css}
    if css == "form-control" and "placeholder" not in attrs:
        attrs["placeholder"] = " "
    return field.as_widget(attrs=attrs)
