"""Add public reading tracks for subjects the first catalogue does not cover.

python manage.py add_topic_tracks
python manage.py add_topic_tracks --covers
uv run python scripts/add_topic_tracks.py --covers --env-file envs/.env.prod
"""

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from catalogue.models import Edition, Work, WorkAuthor
from catalogue.services import author_get_or_create, work_create
from tracks.models import Track, TrackStop

TRACKS = [
    {
        "slug": "dating",
        "title": "Dating and love",
        "tagline": "How people choose each other, and what love asks",
        "description": (
            "Start with novels about first impressions, matchmaking and second chances. "
            "Then two books that look at love and dating as they actually happen now."
        ),
        "tags": ["dating", "love", "relationships", "novels"],
        "books": [
            {
                "slug": "pride-and-prejudice",
                "title": "Pride and Prejudice",
                "author": "Jane Austen",
                "year": 1813,
                "difficulty": "approachable",
                "categories": ["classics", "fiction", "romance"],
                "note": "Elizabeth and Darcy misread each other, then have to see clearly before they can choose.",
            },
            {
                "slug": "emma",
                "title": "Emma",
                "author": "Jane Austen",
                "year": 1815,
                "difficulty": "approachable",
                "categories": ["classics", "fiction", "romance"],
                "note": "A clever matchmaker gets everyone else's love life wrong, including her own.",
            },
            {
                "slug": "jane-eyre",
                "title": "Jane Eyre",
                "author": "Charlotte Brontë",
                "year": 1847,
                "difficulty": "approachable",
                "categories": ["classics", "fiction", "romance"],
                "note": "A governess wants love without giving up her independence.",
            },
            {
                "slug": "persuasion",
                "title": "Persuasion",
                "author": "Jane Austen",
                "year": 1817,
                "difficulty": "approachable",
                "categories": ["classics", "fiction", "romance"],
                "note": "A second chance, years after Anne Elliot was persuaded to refuse the man she loved.",
            },
            {
                "slug": "all-about-love",
                "title": "All About Love",
                "author": "bell hooks",
                "year": 2000,
                "difficulty": "approachable",
                "categories": ["love", "relationships", "philosophy"],
                "note": "bell hooks on love as more than a feeling, and why so many people never learned it.",
            },
            {
                "slug": "attached",
                "title": "Attached",
                "author": "Amir Levine",
                "year": 2010,
                "difficulty": "approachable",
                "categories": ["dating", "relationships", "psychology"],
                "note": "A practical look at attachment styles, and why some dating patterns keep repeating.",
            },
        ],
    },
    {
        "slug": "politics",
        "title": "Politics",
        "tagline": "Power, liberty and who gets to rule",
        "description": (
            "A fable about power first, then the books that argued about princes, the state, "
            "freedom and tyranny. Read them in order and the later arguments answer the earlier ones."
        ),
        "tags": ["politics", "power", "liberty", "philosophy"],
        "books": [
            {
                "slug": "animal-farm",
                "title": "Animal Farm",
                "author": "George Orwell",
                "year": 1945,
                "difficulty": "approachable",
                "categories": ["politics", "fiction", "classics"],
                "note": "A farm revolt that turns into the same tyranny it overthrew, told as a short fable.",
            },
            {
                "slug": "the-prince",
                "title": "The Prince",
                "author": "Niccolò Machiavelli",
                "year": 1532,
                "difficulty": "challenging",
                "categories": ["politics", "philosophy"],
                "note": "Machiavelli's handbook for holding power, written for a ruler and still argued over.",
            },
            {
                "slug": "leviathan",
                "title": "Leviathan",
                "author": "Thomas Hobbes",
                "year": 1651,
                "difficulty": "demanding",
                "categories": ["politics", "philosophy"],
                "note": "Hobbes's case for a strong state: without it, life is nasty, brutish and short.",
            },
            {
                "slug": "the-social-contract",
                "title": "The Social Contract",
                "author": "Jean-Jacques Rousseau",
                "year": 1762,
                "difficulty": "challenging",
                "categories": ["politics", "philosophy"],
                "note": "Rousseau's answer: legitimate rule comes from the people, not from force.",
            },
            {
                "slug": "on-liberty",
                "title": "On Liberty",
                "author": "John Stuart Mill",
                "year": 1859,
                "difficulty": "challenging",
                "categories": ["politics", "philosophy"],
                "note": "Mill on why a free society should leave people alone, even when the majority dislikes them.",
            },
            {
                "slug": "the-origins-of-totalitarianism",
                "title": "The Origins of Totalitarianism",
                "author": "Hannah Arendt",
                "year": 1951,
                "difficulty": "demanding",
                "categories": ["politics", "history", "philosophy"],
                "note": "Arendt on how modern tyranny isolates people until they will believe almost anything.",
            },
        ],
    },
    {
        "slug": "greek-mythology",
        "title": "Greek mythology",
        "tagline": "Gods, heroes and the stories that still travel",
        "description": (
            "A friendly way in, then the old handbooks and epics, and two modern novels that "
            "retell the myths from the side of the people Homer left in the background."
        ),
        "tags": ["greek mythology", "myth", "classics", "greece"],
        "books": [
            {
                "slug": "mythos",
                "title": "Mythos",
                "author": "Stephen Fry",
                "year": 2017,
                "difficulty": "approachable",
                "categories": ["greek mythology", "myth"],
                "note": "Stephen Fry retells the Greek myths from Chaos to the first humans, lightly and clearly.",
            },
            {
                "slug": "mythology",
                "title": "Mythology",
                "author": "Edith Hamilton",
                "year": 1942,
                "difficulty": "approachable",
                "categories": ["greek mythology", "myth", "classics"],
                "note": "The classic short handbook: gods, heroes, and the stories behind so many later books.",
            },
            {
                "slug": "the-iliad",
                "title": "The Iliad",
                "author": "Homer",
                "year": -750,
                "approximate": True,
                "difficulty": "challenging",
                "categories": ["greek mythology", "classics", "poetry"],
                "note": "The anger of Achilles, and the last weeks of the Trojan War.",
            },
            {
                "slug": "the-odyssey",
                "title": "The Odyssey",
                "author": "Homer",
                "year": -725,
                "approximate": True,
                "difficulty": "challenging",
                "categories": ["greek mythology", "classics", "poetry"],
                "note": "Odysseus tries to get home after Troy, past monsters, gods and his own pride.",
            },
            {
                "slug": "circe",
                "title": "Circe",
                "author": "Madeline Miller",
                "year": 2018,
                "difficulty": "approachable",
                "categories": ["greek mythology", "fiction", "myth"],
                "note": "The witch of the Odyssey tells her own story, from exile to the heroes on her island.",
            },
            {
                "slug": "metamorphoses",
                "title": "Metamorphoses",
                "author": "Ovid",
                "year": 8,
                "difficulty": "challenging",
                "categories": ["greek mythology", "classics", "poetry"],
                "note": "Ovid's long poem of people changed into animals, trees and stars, from creation to Rome.",
            },
        ],
    },
    {
        "slug": "mathematics",
        "title": "Mathematics",
        "tagline": "Numbers, proof and why maths is more than school",
        "description": (
            "Start with a short fantasy about dimensions, then books that show how mathematicians "
            "think. The last one is long and playful, about minds, music and machines."
        ),
        "tags": ["maths", "mathematics", "science"],
        "books": [
            {
                "slug": "flatland",
                "title": "Flatland",
                "author": "Edwin Abbott",
                "year": 1884,
                "difficulty": "approachable",
                "categories": ["maths", "fiction"],
                "note": "A square living in two dimensions meets a sphere, and suddenly sees another world.",
            },
            {
                "slug": "how-not-to-be-wrong",
                "title": "How Not to Be Wrong",
                "author": "Jordan Ellenberg",
                "year": 2014,
                "difficulty": "approachable",
                "categories": ["maths", "science"],
                "note": "Everyday mistakes, from lotteries to news stories, explained with the maths underneath.",
            },
            {
                "slug": "fermats-enigma",
                "title": "Fermat's Enigma",
                "author": "Simon Singh",
                "year": 1997,
                "difficulty": "approachable",
                "categories": ["maths", "science", "history"],
                "note": "The long hunt for a proof of Fermat's Last Theorem, and the people who would not let it go.",
            },
            {
                "slug": "a-mathematicians-apology",
                "title": "A Mathematician's Apology",
                "author": "G. H. Hardy",
                "year": 1940,
                "difficulty": "challenging",
                "categories": ["maths", "philosophy"],
                "note": "Hardy's short defence of pure mathematics as a beautiful thing, useful or not.",
            },
            {
                "slug": "the-music-of-the-primes",
                "title": "The Music of the Primes",
                "author": "Marcus du Sautoy",
                "year": 2003,
                "difficulty": "challenging",
                "categories": ["maths", "science"],
                "note": "Prime numbers, the Riemann hypothesis, and why the full pattern is still unheard.",
            },
            {
                "slug": "godel-escher-bach",
                "title": "Gödel, Escher, Bach",
                "author": "Douglas Hofstadter",
                "year": 1979,
                "difficulty": "demanding",
                "categories": ["maths", "philosophy", "science"],
                "note": "A playful book about self-reference, from Bach and Escher to Gödel and thinking machines.",
            },
        ],
    },
    {
        "slug": "biology",
        "title": "Biology",
        "tagline": "Life, from one stolen cell to forests of fungi",
        "description": (
            "Begin with a human story, then the books that changed how we see living things: "
            "pollution, evolution, genes, and the hidden life of fungi."
        ),
        "tags": ["biology", "science", "nature", "evolution"],
        "books": [
            {
                "slug": "the-immortal-life-of-henrietta-lacks",
                "title": "The Immortal Life of Henrietta Lacks",
                "author": "Rebecca Skloot",
                "year": 2010,
                "difficulty": "approachable",
                "categories": ["biology", "science", "history"],
                "note": "The woman whose cells were taken without consent, and the family who found out decades later.",
            },
            {
                "slug": "silent-spring",
                "title": "Silent Spring",
                "author": "Rachel Carson",
                "year": 1962,
                "difficulty": "challenging",
                "categories": ["biology", "science", "environment"],
                "note": "Carson's warning that pesticides were silencing the birds.",
            },
            {
                "slug": "on-the-origin-of-species",
                "title": "On the Origin of Species",
                "author": "Charles Darwin",
                "year": 1859,
                "difficulty": "demanding",
                "categories": ["biology", "science", "evolution"],
                "note": "Darwin's own argument for evolution by natural selection, still the centre of the subject.",
            },
            {
                "slug": "the-selfish-gene",
                "title": "The Selfish Gene",
                "author": "Richard Dawkins",
                "year": 1976,
                "difficulty": "challenging",
                "categories": ["biology", "science", "evolution"],
                "note": "A gene's-eye view of evolution, and the idea that bodies are vehicles for replicators.",
            },
            {
                "slug": "the-gene",
                "title": "The Gene",
                "author": "Siddhartha Mukherjee",
                "year": 2016,
                "difficulty": "challenging",
                "categories": ["biology", "science"],
                "note": "A history of genetics, from Mendel's peas to editing human DNA.",
            },
            {
                "slug": "entangled-life",
                "title": "Entangled Life",
                "author": "Merlin Sheldrake",
                "year": 2020,
                "difficulty": "approachable",
                "categories": ["biology", "science", "nature"],
                "note": "Fungi as networks that feed forests, change minds, and quietly run much of the living world.",
            },
        ],
    },
    {
        "slug": "philosophy",
        "title": "Philosophy",
        "tagline": "How to ask the old questions without getting lost",
        "description": (
            "A novel that walks through the history of philosophy, then short classics on death, "
            "the self, knowledge and justice, ending with Nietzsche's attack on easy morals."
        ),
        "tags": ["philosophy", "ethics", "big ideas"],
        "books": [
            {
                "slug": "sophies-world",
                "title": "Sophie's World",
                "author": "Jostein Gaarder",
                "year": 1991,
                "difficulty": "approachable",
                "categories": ["philosophy", "fiction"],
                "note": "A girl is drawn into a mystery that is also a tour of Western philosophy.",
            },
            {
                "slug": "the-last-days-of-socrates",
                "title": "The Last Days of Socrates",
                "author": "Plato",
                "year": -399,
                "approximate": True,
                "difficulty": "challenging",
                "categories": ["philosophy", "classics"],
                "note": "Socrates on trial, in prison, and drinking the hemlock, still asking what a good life is.",
            },
            {
                "slug": "meditations",
                "title": "Meditations",
                "author": "Marcus Aurelius",
                "year": 180,
                "approximate": True,
                "difficulty": "approachable",
                "categories": ["philosophy", "classics"],
                "note": "A Roman emperor's private notes on duty, anger, and keeping a clear mind.",
            },
            {
                "slug": "the-problems-of-philosophy",
                "title": "The Problems of Philosophy",
                "author": "Bertrand Russell",
                "year": 1912,
                "difficulty": "challenging",
                "categories": ["philosophy"],
                "note": "Russell's short introduction: appearance, matter, induction, and what we can know.",
            },
            {
                "slug": "justice",
                "title": "Justice",
                "author": "Michael Sandel",
                "year": 2009,
                "difficulty": "approachable",
                "categories": ["philosophy", "ethics", "politics"],
                "note": "Sandel on markets, rights and fairness, and the moral ideas underneath.",
            },
            {
                "slug": "beyond-good-and-evil",
                "title": "Beyond Good and Evil",
                "author": "Friedrich Nietzsche",
                "year": 1886,
                "difficulty": "demanding",
                "categories": ["philosophy"],
                "note": "Nietzsche attacks the idea that good and evil are fixed, and asks who gets to decide.",
            },
        ],
    },
]


def _ensure_work(spec: dict) -> Work:
    work = Work.objects.filter(slug=spec["slug"]).first()
    if work is None:
        work = work_create(
            title=spec["title"],
            author_name=spec["author"],
            year=spec.get("year"),
            language="en",
            difficulty=spec.get("difficulty") or "",
            categories=list(spec.get("categories") or []),
            is_curated=True,
            is_year_approximate=bool(spec.get("approximate")),
        )
        if work.slug != spec["slug"] and not Work.objects.filter(slug=spec["slug"]).exists():
            work.slug = spec["slug"]
            work.save(update_fields=["slug", "updated_at"])
    changed = []
    if spec.get("year") and work.year != spec["year"]:
        work.year = spec["year"]
        changed.append("year")
    if spec.get("approximate") and not work.is_year_approximate:
        work.is_year_approximate = True
        changed.append("is_year_approximate")
    if spec.get("difficulty") and work.difficulty != spec["difficulty"]:
        work.difficulty = spec["difficulty"]
        changed.append("difficulty")
    if spec.get("categories") and list(work.categories or []) != list(spec["categories"]):
        work.categories = list(spec["categories"])
        changed.append("categories")
    if not work.is_curated:
        work.is_curated = True
        changed.append("is_curated")
    if changed:
        work.save()
    author = author_get_or_create(name=spec["author"])
    current = list(work.work_authors.select_related("author"))
    if not current or current[0].author_id != author.id:
        work.work_authors.all().delete()
        WorkAuthor.objects.create(work=work, author=author, position=0)
    original = work.expressions.filter(is_original=True).first() or work.expressions.first()
    if original is not None and original.title != spec["title"]:
        original.title = spec["title"]
        original.save(update_fields=["title", "updated_at"])
    if original is not None and not original.editions.exists():
        Edition.objects.create(expression=original, year=spec.get("year"))
    elif original is not None:
        edition = original.editions.order_by("id").first()
        if edition is not None and edition.year is None and spec.get("year"):
            edition.year = spec["year"]
            edition.save(update_fields=["year", "updated_at"])
    return work


def _store_track(spec: dict, position: int) -> Track:
    track, _created = Track.objects.get_or_create(
        slug=spec["slug"],
        defaults={
            "title": spec["title"],
            "tagline": spec["tagline"],
            "description": spec["description"],
            "tags": spec["tags"],
            "position": position,
        },
    )
    track.title = spec["title"]
    track.tagline = spec["tagline"]
    track.description = spec["description"]
    track.tags = spec["tags"]
    track.owner = None
    track.retired_at = None
    track.position = position
    track.save()
    track.stops.all().delete()
    stops = []
    for index, book in enumerate(spec["books"], start=1):
        stops.append(
            TrackStop(
                track=track,
                work=_ensure_work(book),
                position=index,
                note=book["note"],
            )
        )
    TrackStop.objects.bulk_create(stops)
    return track


class Command(BaseCommand):
    help = "Add public tracks on dating, politics, Greek mythology, maths, biology and philosophy."

    def add_arguments(self, parser):
        parser.add_argument(
            "--covers",
            action="store_true",
            help="Download a cover for each book that still needs one.",
        )

    def handle(self, *args, **options):
        saved = _store_all()
        if options["covers"]:
            slugs = [book["slug"] for spec in TRACKS for book in spec["books"]]
            for slug in slugs:
                call_command("fetch_covers", slug=slug)
        titles = ", ".join(track.title for track in saved)
        self.stdout.write(self.style.SUCCESS(f"Stored {len(saved)} tracks: {titles}."))


@transaction.atomic
def _store_all() -> list[Track]:
    existing = {
        slug: position
        for slug, position in Track.objects.filter(slug__in=[spec["slug"] for spec in TRACKS]).values_list(
            "slug", "position"
        )
    }
    next_position = (
        Track.objects.filter(owner=None).order_by("-position").values_list("position", flat=True).first() or 0
    ) + 1
    saved = []
    for spec in TRACKS:
        position = existing.get(spec["slug"])
        if not position:
            position = next_position
            next_position += 1
        saved.append(_store_track(spec, position))
    return saved
