# GUAPISH Discord Bot

A bot for the GUAPISH podcast Discord server. Used for general informaation as well as the movie requesting system.

To join the Discord server, subscribe to the [GUAPISH Patreon](https://www.patreon.com/GUAPISH).

## Commands

### Movies

- `/roll`: Rolls the current Patreon requests and picks the next movie to be watched. Only usable if the roller's discord uid is in `ALLOWED_ROLLERS`.
- `/request <title> <year>`: Requests a given movie for the current month. Only allowed 1 request per month. Only usable by users with the Patreon role.
- `/requests`: Prints all the current movie requests.
- `/myrequests`: Prints all of the users requested movies and their % chance of being picked with the roll command.

### Music

- `/play <query>`: Play a YouTube song by title or URL. Joins your voice channel.
- `/pause`: Pause the current track.
- `/resume`: Resume the current track.
- `/skip`: Skip the current track.
- `/clear`: Clear the queue. The current track keeps playing.
- `/stop`: Stop playback, clear the queue, and leave voice.
- `/queue`: Show the current queue.
- `/nowplaying`: Show the track that is currently playing.

## Setup

- Install FFmpeg and make sure `ffmpeg` is on your `PATH`.
- Install [Deno](https://deno.land) and make sure `deno` is on your `PATH`. yt-dlp needs a JS runtime to solve YouTube's playback challenges (via the `yt-dlp-ejs` package); without one most tracks fail to download with `HTTP Error 403`.
- Install the dependencies with poetry using ```poetry install```.
- Fill out the needed fields referenced in ```.env-example.txt``` in a new ```.env``` file.
- Run with ```./run``` (prefers a project-local `.venv`, otherwise falls back to the poetry env).

`DEV_MODE` selects which set of `*_DEV` / `*_PROD` variables is used. It accepts
`true/false`, `1/0`, `yes/no`, `on/off` in any case, and **fails fast on anything
else** rather than silently falling back to production.

### The API

The movie commands keep their requests in `guapish-api`, the shared GUAPISH API, and
the API owns their rules: the monthly limit, the year check, the odds and the roll.
The bot only checks what Discord knows (the Patreon role and `ALLOWED_ROLLERS`) and
shows what the API answers. Music doesn't use the API.

- `API_URL_*` is the API's base URL, and `API_TOKEN_*` the bot token it's configured
  with (its `Bot:Token`), sent as `Authorization: Bearer <token>`.
- On startup the bot logs whether the API is reachable and accepts its token. It
  starts either way; the movie commands tell users the request list isn't reachable
  until it is.
- To run against a local API, start `guapish-api` in its `Development` environment,
  which listens on `http://localhost:5072` and takes the bot token
  `local-dev-bot-token`, and use those as `API_URL_DEV` and `API_TOKEN_DEV`.

## Exporting movie requests

`export_requests.py` writes every movie request in Firestore, and the last winner, to one JSON file, for the API to import when the bot moves its requests from Firestore to the API. It reads the collections `DEV_MODE` selects (`REQUESTS_COLLECTION_*` and `METADATA_COLLECTION_*` in `.env`), with a `firebase.json` service account file from the Firebase app, and changes nothing in Firestore. It's the only thing here that uses Firestore, so its dependencies are a group of their own.

```bash
poetry install --with firestore-export
poetry run python export_requests.py requests.json
```

Stop the bot first, so nothing is requested or rolled after the export. Each request keeps its Firestore document id, user id and name, title, year, whether it's been picked, and its date as Firestore returns it. `requests.json` is git-ignored, since it holds Discord user ids and names.

## Tests

An offline test suite covers the feature cogs and shared core. Discord and downloads
are faked, and the API is faked with [respx](https://lundberg.github.io/respx/), so
no Discord connection, running API, credentials, ffmpeg or network access is required.

```bash
poetry install --with dev
./test                    # everything
./test -m 'not slow'      # skip the timing sweeps (~3s instead of ~15s)
./test -k skip            # one area
```

- `tests/test_player.py` — queue driver: nothing is ever stranded
- `tests/test_skip.py` — `/skip` reporting, including a timing sweep that
  regression-tests skip-spam
- `tests/test_extractor.py` — YouTube-only guard, duration/live limits, temp files
- `tests/test_extractor_live.py` — opt-in smoke test against real YouTube:
  `MUSIC_LIVE=1 ./test tests/test_extractor_live.py`
- `tests/test_cog.py` — queue caps, alone detection, error reporting
- `tests/test_roll.py` — `/roll` never leaves a pick unannounced (a failed
  announcement undoes it), its API errors, and the pick card's copy
- `tests/test_requests.py` — `/request`, `/requests` and `/myrequests` against the
  API, including its errors and an unreachable API
- `tests/test_api.py` — the API client's error handling and the startup check
- `tests/test_config.py` — environment parsing
- `tests/test_export_requests.py` — the movie request export's file

### When `/play` starts failing

YouTube regularly breaks older yt-dlp releases. Extraction keeps working, but the
download step gets `HTTP Error 403`, so every track shows "Could not play". Run the
live test; if it fails, update yt-dlp (`poetry update yt-dlp && poetry install`) and
run it again.

## Project structure

- `bot.py` — process entry; loads shared events and feature cogs
- `export_requests.py` — one-off export of the movie requests from Firestore
- `src/core/` — shared bot, config, API client, pagination
- `src/features/` — one package per feature; register new cogs in `FEATURES`
- `tests/` — offline suite (`./test`)
