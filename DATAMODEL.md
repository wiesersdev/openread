# Data model

The words come from the library standard IFLA LRM and mean the same in the code and the database.

- **work**: a book as its author made it, in any language or print. Readers read works, follow them on tracks, and write reflections about them. The site calls them books.
- **expression**: one text of a work in one language, with its own title.
- **edition**: one publication of an expression, with its year, publisher, cover, and ISBN. A work's cover is an edition picture, not one image per language.
- **movie**: a film. Readers watch movies, and a track stop is either a book or a movie.

A reader's status is for the work, whatever language or edition they read. Titles are chosen from `reading_languages`. A movie has its own watch status: want, watching, paused, watched, or stopped.

Django apps own the tables:

| App | Tables |
| --- | --- |
| accounts | `users` (email login, public `handle`, profile) |
| catalogue | `authors`, `author_names`, `works`, `work_authors`, `expressions`, `editions`, `movies` |
| tracks | `tracks`, `track_stops`, `track_translations`, `track_stop_translations`, `track_follows`, `track_skips`, `track_posts` |
| bookshelf | `readings`, `watches`, `owned_works` |
| reflections | `reflections` |
| messaging | `messages` (no sender means the note is from OpenRead) |
| suggestions | `suggestions` |

How far someone is on a track is not stored. A stop is done when its book is finished, its movie is watched, or it is skipped on that track, and the first stop that isn't done is next. Following a track puts that next item on Want, and finishes the track when every stop is done. A track can be all books, all movies, or a mix.

Auth tokens, sessions, and email confirmation live in Django and django-allauth's tables.
