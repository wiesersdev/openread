"""Configurable logs for books and movies. Templates choose what is shown. Values stay on the field."""

from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from bookshelf.models import (
    LogField,
    LogTemplate,
    LogTemplateField,
    LogValue,
    ReaderLog,
    ReaderLogField,
    Reading,
    Watch,
)
from catalogue.models import Movie, Work
from tracks.models import TrackRating
from tracks.selectors import rating_label

SHELF_KEYS = {"started_on", "finished_on", "progress"}

BUILTIN_FIELDS = (
    {"key": "started_on", "scope": "both", "field_type": "date", "label": "Started"},
    {"key": "finished_on", "scope": "both", "field_type": "date", "label": "Finished"},
    {"key": "rating", "scope": "both", "field_type": "rating", "label": "Rating"},
    {"key": "note", "scope": "both", "field_type": "note", "label": "Note"},
    {"key": "progress", "scope": "book", "field_type": "number", "label": "Progress", "unit": "%"},
    {"key": "pages", "scope": "book", "field_type": "number", "label": "Pages", "unit": "pages"},
    {
        "key": "format_book",
        "scope": "book",
        "field_type": "choice",
        "label": "Format",
        "choices": ["Paper", "Ebook", "Audio"],
    },
    {
        "key": "format_movie",
        "scope": "movie",
        "field_type": "choice",
        "label": "Format",
        "choices": ["Cinema", "Stream", "Disc", "Other"],
    },
    {"key": "minutes", "scope": "both", "field_type": "number", "label": "Time spent", "unit": "minutes"},
    {"key": "reread", "scope": "book", "field_type": "flag", "label": "Reread"},
    {"key": "rewatch", "scope": "movie", "field_type": "flag", "label": "Rewatch"},
    {
        "key": "mood",
        "scope": "both",
        "field_type": "choice",
        "label": "Mood",
        "choices": ["Absorbed", "Moved", "Amused", "Uneasy", "Bored", "Inspired"],
    },
    {"key": "themes", "scope": "both", "field_type": "text", "label": "Themes"},
    {"key": "passage", "scope": "both", "field_type": "note", "label": "Favourite passage"},
    {"key": "company", "scope": "movie", "field_type": "text", "label": "Watched with"},
)

TEMPLATES = (
    {
        "key": "shelf",
        "name": "Basic",
        "book_blurb": "Dates and a rating.",
        "movie_blurb": "Dates and a rating.",
        "position": 1,
        "book": ("started_on", "finished_on", "rating"),
        "movie": ("started_on", "finished_on", "rating"),
    },
    {
        "key": "reader",
        "name": "Modest",
        "book_blurb": "Dates, rating, progress, format, time, and a note.",
        "movie_blurb": "Dates, rating, format, time, and a note.",
        "position": 2,
        "book": ("started_on", "finished_on", "rating", "progress", "pages", "format_book", "minutes", "note"),
        "movie": ("started_on", "finished_on", "rating", "format_movie", "minutes", "note"),
    },
    {
        "key": "study",
        "name": "Advanced",
        "book_blurb": "The modest fields, plus mood, themes, and a favourite passage.",
        "movie_blurb": "The modest fields, plus rewatch, mood, themes, a favourite scene, and who you watched with.",
        "position": 3,
        "book": (
            "started_on",
            "finished_on",
            "rating",
            "progress",
            "pages",
            "format_book",
            "minutes",
            "note",
            "reread",
            "mood",
            "themes",
            "passage",
        ),
        "movie": (
            "started_on",
            "finished_on",
            "rating",
            "format_movie",
            "minutes",
            "note",
            "rewatch",
            "mood",
            "themes",
            "passage",
            "company",
        ),
    },
)


def ensure_catalogue() -> None:
    """Create the built-in fields and starter templates if they are missing."""
    fields = {}
    for spec in BUILTIN_FIELDS:
        field, _created = LogField.objects.get_or_create(
            user=None,
            key=spec["key"],
            defaults={
                "scope": spec["scope"],
                "field_type": spec["field_type"],
                "label": spec["label"],
                "unit": spec.get("unit", ""),
                "choices": spec.get("choices", []),
            },
        )
        if field.label != spec["label"]:
            field.label = spec["label"]
            field.save(update_fields=["label", "updated_at"])
        fields[field.key] = field
    for spec in TEMPLATES:
        template, _created = LogTemplate.objects.get_or_create(
            user=None,
            key=spec["key"],
            defaults={"name": spec["name"], "blurb": spec["book_blurb"], "position": spec["position"]},
        )
        if template.blurb != spec["book_blurb"] or template.name != spec["name"]:
            template.name = spec["name"]
            template.blurb = spec["book_blurb"]
            template.position = spec["position"]
            template.save(update_fields=["name", "blurb", "position", "updated_at"])
        for scope in ("book", "movie"):
            for position, key in enumerate(spec[scope], start=1):
                LogTemplateField.objects.get_or_create(
                    template=template,
                    field=fields[key],
                    scope=scope,
                    defaults={"position": position},
                )


def reader_setup(user) -> ReaderLog:
    """Give a reader the Basic template the first time they open a log."""
    ensure_catalogue()
    setup, created = ReaderLog.objects.get_or_create(user=user)
    if created or not ReaderLogField.objects.filter(user=user, scope="book").exists():
        apply_template(user=user, scope="book", template=_starter("shelf"))
    if created or not ReaderLogField.objects.filter(user=user, scope="movie").exists():
        apply_template(user=user, scope="movie", template=_starter("shelf"))
    setup.refresh_from_db()
    return setup


def apply_template(*, user, scope: str, template: LogTemplate) -> None:
    """Show the template's fields. Values already stored stay where they are."""
    _check_scope(scope)
    if template.user_id not in {None, user.id}:
        raise ValidationError("That template is not yours.")
    ReaderLogField.objects.filter(user=user, scope=scope).delete()
    rows = template.fields.filter(scope=scope).select_related("field").order_by("position", "id")
    ReaderLogField.objects.bulk_create(
        [
            ReaderLogField(user=user, field=row.field, scope=scope, position=row.position)
            for row in rows
            if row.field.archived_at is None and row.field.fits(scope)
        ]
    )
    setup, _created = ReaderLog.objects.get_or_create(user=user)
    if scope == "book":
        setup.book_template = template
    else:
        setup.movie_template = template
    setup.save(update_fields=["book_template", "movie_template", "updated_at"])


def set_field_shown(*, user, scope: str, field: LogField, shown: bool) -> None:
    _check_scope(scope)
    _owned_field(user, field, scope)
    if shown:
        if field.archived_at is not None:
            field.archived_at = None
            field.save(update_fields=["archived_at", "updated_at"])
        position = ReaderLogField.objects.filter(user=user, scope=scope).count() + 1
        ReaderLogField.objects.get_or_create(user=user, field=field, scope=scope, defaults={"position": position})
        return
    ReaderLogField.objects.filter(user=user, field=field, scope=scope).delete()


def add_custom_field(
    *, user, scope: str, label: str, field_type: str, unit: str = "", choices: list[str] | None = None
):
    _check_scope(scope)
    label = label.strip()
    if not label:
        raise ValidationError("Give the field a name.")
    if field_type not in LogField.Type.values:
        raise ValidationError("Choose a field type.")
    choices = [choice.strip() for choice in (choices or []) if choice.strip()]
    if field_type in {LogField.Type.CHOICE, LogField.Type.CHOICES} and not choices:
        raise ValidationError("Add at least one choice.")
    key = _unique_key(user, label)
    field = LogField.objects.create(
        user=user,
        key=key,
        scope=scope,
        field_type=field_type,
        label=label[:80],
        unit=unit.strip()[:20],
        choices=choices,
    )
    set_field_shown(user=user, scope=scope, field=field, shown=True)
    return field


def rename_field(*, user, field: LogField, label: str) -> LogField:
    _owned_custom(user, field)
    label = label.strip()
    if not label:
        raise ValidationError("Give the field a name.")
    field.label = label[:80]
    field.save(update_fields=["label", "updated_at"])
    return field


def archive_field(*, user, field: LogField) -> None:
    """Hide a custom field and keep its values."""
    _owned_custom(user, field)
    field.archived_at = timezone.now()
    field.save(update_fields=["archived_at", "updated_at"])
    ReaderLogField.objects.filter(user=user, field=field).delete()


def restore_field(*, user, field: LogField) -> None:
    _owned_custom(user, field)
    field.archived_at = None
    field.save(update_fields=["archived_at", "updated_at"])
    scope = "book" if field.scope != LogField.Scope.MOVIE else "movie"
    set_field_shown(user=user, scope=scope, field=field, shown=True)
    if field.scope == LogField.Scope.BOTH:
        set_field_shown(user=user, scope="movie", field=field, shown=True)


def delete_field(*, user, field: LogField) -> int:
    """Remove a custom field and its values. Built-in fields can only be hidden."""
    _owned_custom(user, field)
    count = field.values.count()
    field.delete()
    return count


def visible_fields(*, user, scope: str) -> list[LogField]:
    reader_setup(user)
    rows = (
        ReaderLogField.objects.filter(user=user, scope=scope, field__archived_at__isnull=True)
        .select_related("field")
        .order_by("position", "id")
    )
    return [row.field for row in rows]


def available_fields(*, user, scope: str) -> list[LogField]:
    ensure_catalogue()
    fields = (
        LogField.objects.filter(archived_at__isnull=True)
        .filter(Q(scope=scope) | Q(scope=LogField.Scope.BOTH))
        .order_by("user_id", "label")
    )
    return [field for field in fields if field.user_id in {None, user.id}]


def log_context(*, user, work: Work | None = None, movie: Movie | None = None) -> dict:
    if not getattr(user, "is_authenticated", False):
        return {"log_ready": False, "log_fields": [], "log_kept": []}
    scope = "book" if work is not None else "movie"
    on_shelf = (
        Reading.objects.filter(user=user, work=work).exists()
        if work is not None
        else Watch.objects.filter(user=user, movie=movie).exists()
    )
    if not on_shelf:
        return {"log_ready": False, "log_fields": [], "log_kept": [], "log_scope": scope}
    fields = visible_fields(user=user, scope=scope)
    values = _values_for(user=user, work=work, movie=movie)
    shown = [_present(field, values.get(field.id), user=user, work=work, movie=movie) for field in fields]
    visible_ids = {field.id for field in fields}
    kept = []
    for field_id, value in values.items():
        if field_id in visible_ids:
            continue
        field = value.field
        kept.append(_present(field, value, user=user, work=work, movie=movie))
    for key in SHELF_KEYS:
        field = LogField.objects.filter(user=None, key=key).first()
        if field is None or field.id in visible_ids or not field.fits(scope):
            continue
        presented = _present(field, None, user=user, work=work, movie=movie)
        if presented["filled"]:
            kept.append(presented)
    return {
        "log_ready": True,
        "log_fields": shown,
        "log_kept": kept,
        "log_scope": scope,
    }


@transaction.atomic
def save_log(*, user, data, work: Work | None = None, movie: Movie | None = None) -> None:
    scope = "book" if work is not None else "movie"
    _shelf_row(user=user, work=work, movie=movie)
    for field in visible_fields(user=user, scope=scope):
        _save_field(user=user, field=field, data=data, work=work, movie=movie)


def tracking_context(*, user, scope: str = "") -> dict:
    setup = reader_setup(user)
    context = {"setup": setup, "scope": scope, "field_types": LogField.Type.choices}
    if scope not in {"book", "movie"}:
        return context
    context.update(
        {
            "title": "Books" if scope == "book" else "Movies",
            "templates": _templates_for(scope),
            "fields": _tracking_fields(user, scope),
            "hidden": _hidden_fields(user, scope),
            "archived": list(LogField.objects.filter(user=user, archived_at__isnull=False, scope=scope)),
            "current": setup.book_template if scope == "book" else setup.movie_template,
        }
    )
    return context


def _tracking_fields(user, scope: str) -> list[dict]:
    shown = {field.id for field in visible_fields(user=user, scope=scope)}
    rows = []
    for field in available_fields(user=user, scope=scope):
        saved = field.values.filter(user=user)
        saved = saved.filter(work__isnull=False) if scope == "book" else saved.filter(movie__isnull=False)
        rows.append(
            {
                "field": field,
                "label": field_label(field, scope),
                "shown": field.id in shown,
                "values": saved.count(),
            }
        )
    return rows


def _hidden_fields(user, scope: str) -> list[LogField]:
    shown = {field.id for field in visible_fields(user=user, scope=scope)}
    return [field for field in available_fields(user=user, scope=scope) if field.id not in shown]


def field_label(field: LogField, scope: str) -> str:
    if field.key == "passage":
        return "Favourite scene" if scope == "movie" else "Favourite passage"
    return field.label


FIELD_PLACEHOLDERS = {
    "started_on": "When you started",
    "finished_on": "When you finished",
    "note": "What stayed with you",
    "progress": "How far you have read, 0–100",
    "pages": "Pages in this edition",
    "format_book": "Paper, ebook, or audio",
    "format_movie": "Cinema, stream, disc, or other",
    "minutes": "Minutes spent",
    "themes": "Ideas or subjects, separated by commas",
    "passage": "A line you want to keep",
    "company": "Who was there",
}

TYPE_PLACEHOLDERS = {
    LogField.Type.TEXT: "A short note",
    LogField.Type.NOTE: "Write a note",
    LogField.Type.NUMBER: "A number",
    LogField.Type.DATE: "A date",
    LogField.Type.CHOICE: "Choose one",
}


def field_placeholder(field: LogField, scope: str) -> str:
    if field.key == "passage" and scope == "movie":
        return "A scene you want to keep"
    if field.key in FIELD_PLACEHOLDERS:
        return FIELD_PLACEHOLDERS[field.key]
    if field.unit:
        return field.unit
    return TYPE_PLACEHOLDERS.get(field.field_type, "")


def _templates_for(scope: str) -> list[LogTemplate]:
    blurbs = {spec["key"]: spec[f"{scope}_blurb"] for spec in TEMPLATES}
    templates = []
    for template in LogTemplate.objects.filter(user=None):
        template.blurb = blurbs.get(template.key, template.blurb)
        templates.append(template)
    return templates


def _starter(key: str) -> LogTemplate:
    ensure_catalogue()
    return LogTemplate.objects.get(user=None, key=key)


def _check_scope(scope: str) -> None:
    if scope not in {"book", "movie"}:
        raise ValidationError("Choose books or movies.")


def _owned_field(user, field: LogField, scope: str) -> None:
    if field.user_id not in {None, user.id} or not field.fits(scope):
        raise ValidationError("That field is not available.")


def _owned_custom(user, field: LogField) -> None:
    if field.user_id != user.id:
        raise ValidationError("Built-in fields can be hidden. They stay available.")


def _unique_key(user, label: str) -> str:
    base = slugify(label)[:50] or "field"
    key = base
    number = 2
    while LogField.objects.filter(user=user, key=key).exists() or LogField.objects.filter(user=None, key=key).exists():
        key = f"{base}-{number}"
        number += 1
    return key


def _shelf_row(*, user, work, movie):
    if work is not None:
        row = Reading.objects.filter(user=user, work=work).first()
        if row is None:
            raise ValidationError("Add this book to your shelf before keeping a log.")
        return row
    row = Watch.objects.filter(user=user, movie=movie).first()
    if row is None:
        raise ValidationError("Add this movie to your shelf before keeping a log.")
    return row


def _values_for(*, user, work, movie) -> dict[int, LogValue]:
    rows = LogValue.objects.filter(user=user).select_related("field")
    if work is not None:
        rows = rows.filter(work=work)
    else:
        rows = rows.filter(movie=movie)
    return {row.field_id: row for row in rows}


def _present(field: LogField, value: LogValue | None, *, user, work, movie) -> dict:
    raw = _raw_value(field, value, user=user, work=work, movie=movie)
    scope = "book" if work is not None else "movie"
    label = field_label(field, scope)
    return {
        "field": field,
        "label": label,
        "placeholder": field_placeholder(field, scope),
        "show_unit": bool(field.unit) and field.unit.lower() != label.lower(),
        "name": f"field_{field.id}",
        "value": _input_value(field, raw),
        "display": _display(field, raw),
        "filled": _filled(field, raw),
        "stars": _stars(raw) if field.field_type == LogField.Type.RATING else [],
    }


def _raw_value(field: LogField, value: LogValue | None, *, user, work, movie):
    if field.key in SHELF_KEYS and field.is_builtin:
        row = _shelf_row(user=user, work=work, movie=movie)
        if field.key == "progress":
            return row.progress if work is not None else None
        return getattr(row, field.key)
    if value is None:
        return None
    if field.field_type in {LogField.Type.TEXT, LogField.Type.NOTE, LogField.Type.CHOICE}:
        return value.text_value
    if field.field_type in {LogField.Type.NUMBER, LogField.Type.RATING}:
        return value.number_value
    if field.field_type == LogField.Type.DATE:
        return value.date_value
    if field.field_type == LogField.Type.FLAG:
        return value.flag_value
    if field.field_type == LogField.Type.CHOICES:
        return value.choices_value
    return value.text_value


def _input_value(field: LogField, raw):
    if raw in {None, ""}:
        return ""
    if field.field_type == LogField.Type.DATE and hasattr(raw, "isoformat"):
        return raw.isoformat()
    if field.field_type == LogField.Type.RATING:
        return f"{Decimal(str(raw)):.2f}"
    if field.field_type == LogField.Type.NUMBER and isinstance(raw, Decimal):
        return str(raw).rstrip("0").rstrip(".")
    if field.field_type == LogField.Type.FLAG:
        return raw
    return raw


def _filled(field: LogField, raw) -> bool:
    if field.field_type == LogField.Type.FLAG:
        return raw is not None
    return raw not in (None, "", [])


def _display(field: LogField, raw) -> str:
    if not _filled(field, raw) and field.field_type != LogField.Type.FLAG:
        return ""
    if field.field_type == LogField.Type.FLAG and raw is None:
        return ""
    if field.field_type == LogField.Type.RATING:
        return rating_label(raw)
    if field.field_type == LogField.Type.FLAG:
        return "Yes" if raw else "No"
    if field.field_type == LogField.Type.DATE:
        return raw.isoformat() if hasattr(raw, "isoformat") else str(raw)
    if field.field_type == LogField.Type.CHOICES:
        return ", ".join(raw)
    if field.field_type == LogField.Type.NUMBER and field.unit:
        text = str(raw).rstrip("0").rstrip(".") if isinstance(raw, Decimal) else str(raw)
        return f"{text} {field.unit}"
    if isinstance(raw, Decimal):
        return str(raw).rstrip("0").rstrip(".")
    return str(raw)


def _stars(raw) -> list[dict]:
    from tracks.selectors import rating_stars

    return rating_stars(raw or 0)


def _save_field(*, user, field: LogField, data, work, movie) -> None:
    name = f"field_{field.id}"
    if field.key in SHELF_KEYS and field.is_builtin:
        _save_shelf_field(user=user, field=field, raw=data.get(name, ""), work=work, movie=movie)
        return
    if field.field_type == LogField.Type.CHOICES:
        raw = data.getlist(name) if hasattr(data, "getlist") else data.get(name, [])
    elif field.field_type == LogField.Type.FLAG:
        raw = data.get(name)
    else:
        raw = data.get(name, "")
    parsed = _parse(field, raw)
    lookup = {"user": user, "field": field, "work": work, "movie": movie}
    if parsed is None:
        LogValue.objects.filter(**lookup).delete()
        return
    value, _created = LogValue.objects.get_or_create(**lookup)
    value.text_value = ""
    value.number_value = None
    value.date_value = None
    value.flag_value = None
    value.choices_value = []
    if field.field_type in {LogField.Type.TEXT, LogField.Type.NOTE, LogField.Type.CHOICE}:
        value.text_value = parsed
    elif field.field_type in {LogField.Type.NUMBER, LogField.Type.RATING}:
        value.number_value = parsed
        value.text_value = str(parsed)
    elif field.field_type == LogField.Type.DATE:
        value.date_value = parsed
        value.text_value = parsed.isoformat()
    elif field.field_type == LogField.Type.FLAG:
        value.flag_value = parsed
        value.text_value = "Yes" if parsed else "No"
    elif field.field_type == LogField.Type.CHOICES:
        value.choices_value = parsed
        value.text_value = ", ".join(parsed)
    value.save()


def _save_shelf_field(*, user, field: LogField, raw, work, movie) -> None:
    row = _shelf_row(user=user, work=work, movie=movie)
    if field.key == "progress":
        if work is None:
            return
        if str(raw).strip() == "":
            row.progress = None
        else:
            try:
                progress = int(raw)
            except (TypeError, ValueError) as exc:
                raise ValidationError("Progress is a percentage from 0 to 100.") from exc
            if progress < 0 or progress > 100:
                raise ValidationError("Progress is a percentage from 0 to 100.")
            row.progress = progress
        row.save(update_fields=["progress", "updated_at"])
        return
    if str(raw).strip() == "":
        setattr(row, field.key, None)
    else:
        setattr(row, field.key, _parse_date(raw))
    row.save(update_fields=[field.key, "updated_at"])


def _parse(field: LogField, raw):
    if field.field_type == LogField.Type.FLAG:
        if raw in {None, ""}:
            return None
        return raw in {"1", "on", "true", "yes", True}
    if field.field_type == LogField.Type.CHOICES:
        chosen = [item for item in raw if item in field.choices]
        return chosen or None
    text = "" if raw is None else str(raw).strip()
    if text == "":
        return None
    if field.field_type in {LogField.Type.TEXT, LogField.Type.NOTE}:
        return text
    if field.field_type == LogField.Type.CHOICE:
        if text not in field.choices:
            raise ValidationError(f"Choose a value for {field.label}.")
        return text
    if field.field_type == LogField.Type.DATE:
        return _parse_date(text)
    if field.field_type == LogField.Type.RATING:
        try:
            score = Decimal(text)
        except (InvalidOperation, ValueError) as exc:
            raise ValidationError("Choose a rating from a quarter star to 5.") from exc
        if score not in TrackRating.SCORES:
            raise ValidationError("Choose a rating from a quarter star to 5.")
        return score
    if field.field_type == LogField.Type.NUMBER:
        try:
            number = Decimal(text)
        except (InvalidOperation, ValueError) as exc:
            raise ValidationError(f"{field.label} needs a number.") from exc
        return number
    return text


def _parse_date(raw) -> date:
    try:
        return date.fromisoformat(str(raw))
    except ValueError as exc:
        raise ValidationError("Use a date like 2026-12-31.") from exc
