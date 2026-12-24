# Mangos Web

The repository root contains the React/Vite frontend. The FastAPI service is in `api/`.

## Contents

- [Quick start](#quick-start)
- [Rebuild it from this repository](#rebuild-it-from-this-repository)
- [Run locally](#run-locally)
  - [Option A: quick start, the shared live database (no Docker)](#option-a-quick-start-the-shared-live-database-no-docker)
  - [Option B: your own local copy (Docker)](#option-b-your-own-local-copy-docker)
  - [Start the app (both options)](#start-the-app-both-options)
- [Email verification](#email-verification)
- [Drawable vocabulary](#drawable-vocabulary)
- [Reference picture search](#reference-picture-search)
- [Technical reference](#technical-reference)

## Quick start

**Run everything with one command** (needs Node and Python; Docker Desktop for the default local database):

```
npm install
npm run local
```

Then open http://localhost:5173. The first run creates `.env` from `.env.example`; add the Pixabay key from the team for picture search.

- Frontend only: `npm run dev`. The local frontend uses `VITE_API_BASE_URL` from the root `.env` for the Vite `/api` proxy.
- Database, two ways: [Option A](#option-a-quick-start-the-shared-live-database-no-docker) uses the team's shared Supabase and Upstash links (the live data, so be careful); [Option B](#option-b-your-own-local-copy-docker) is your own copy in Docker, built by `python api/db/setup_local.py`.
- Words, definitions, suggested searches and hand-picked pictures: edit `api/db/words.json` (see [Drawable vocabulary](#drawable-vocabulary)).
- API tests: with the local database running (Option B), `python -m pytest api/tests -q`. They refuse to run against the shared Supabase or Upstash data.
- Every step in full: [Rebuild it from this repository](#rebuild-it-from-this-repository) and [Run locally](#run-locally).

## Rebuild it from this repository

1. Start PostgreSQL and Redis: locally with
   `docker compose -f docker-compose.local.yml up -d`, or in production with
   Supabase and Upstash.
2. Create the tables from `api/db/schema.sql` and load the 300 words from
   `api/db/words.json`. Locally, `python api/db/setup_local.py` does both.
3. Copy `.env.example` (repository root) to `.env` and fill in `DATABASE_URL`,
   `REDIS_URL` and `PIXABAY_API_KEY`. The email settings are optional (see
   [Email verification](#email-verification) below).
4. Run `npm install`, then `npm run local`. This starts the FastAPI service and
   the Vite site; Vite forwards `/api` requests to the service.
5. To deploy, import the repository into Vercel and add the same settings as
   environment variables. `vercel.json` sends `/api/*` to `api/main.py` and
   every other path to `index.html`.

More detail on each step is in [Run locally](#run-locally) below.

## Run locally

**The easy way:** from the repository root, run

```
npm install
npm run local
```

and open http://localhost:5173. The first time, it creates `.env` (your own
local copy of the data, which needs Docker Desktop running) and sets up Python.
Put the Pixabay key from the team in `.env` for picture search. To use the
shared live database instead of Docker, see Option A in `.env`. Ctrl+C stops it.

The steps below are what `npm run local` does, if you prefer to run them yourself.

Needs Node and Python 3.10 or newer. First, once:

1. From the repository root, run `npm install`.
2. From the `api/` directory, create and activate a virtual environment: `python3 -m venv .venv`, then `source .venv/bin/activate` (on Windows, use `.venv\Scripts\activate`).
3. Install the project and its dependencies with `pip install -e .`. Rerun this after dependencies change in `pyproject.toml`.

Then copy `.env.example` (repository root) to `.env` and fill it in: the
Pixabay key for picture search (ask the team), and one of the two options below.
`.env` holds passwords and is never committed.

### Option A: quick start, the shared live database (no Docker)

Ask the team for the Supabase `DATABASE_URL` and Upstash `REDIS_URL` and put them in `.env`:
```
DATABASE_URL=postgresql://...supabase.com:5432/postgres
REDIS_URL=rediss://...upstash.io:6379
PIXABAY_API_KEY=...
```
Nothing else to install. Your live account works, and the words are already there.

**Careful: this is the real data of the live site.** Accounts, flash cards and
coins you create are seen by everyone, so use one clearly named test account
and delete what you make. Never run `sync_words.py --apply --shared` or change
tables here unless that is the task. Never commit `.env`.

### Option B: your own local copy (Docker)

A database on your computer with the same tables and every word. Nothing you do
reaches real users, and you do not need the Supabase password. Needs Docker
Desktop, running.

1. Put the local services in `.env`:
   ```
   DATABASE_URL=postgresql://mangos:mangos_local_only@127.0.0.1:15432/mangos
   REDIS_URL=redis://127.0.0.1:16379/0
   PIXABAY_API_KEY=...
   ```
2. From the repository root, start PostgreSQL and Redis and build the database (tables and words):
   ```
   docker compose -f docker-compose.local.yml up -d
   python api/db/setup_local.py
   ```
   Run `setup_local.py` again after pulling word changes; it only adds what is new.
3. Local accounts are separate from the live site, so create a new one.

`docker compose -f docker-compose.local.yml down -v` deletes the local data.

You can switch between A and B at any time by changing those two lines in `.env`.

### Start the app (both options)

1. Start the API with `python main.py` (from the `api/` directory).
2. In a second terminal, start the website with `npm run dev` (from the repository root).
3. Open http://localhost:5173 (use `localhost`, not `127.0.0.1`).

## Email verification
When it is on, a new account must give an email (the learner's own, or a
parent's, guardian's or teacher's; one address may be shared by several
learners) and enter the 6-digit code sent to it before it can draw, quiz or use
the store. Existing accounts with no email are asked for one at their next
login. Code rules are in `api/email_service.py`: 15 minutes, one use, 5 tries, a
60-second wait between codes and at most 3 codes an hour. Only a hash of each
code is stored; codes and full addresses are never logged.

It is **off** unless `EMAIL_VERIFICATION_ENABLED=true` **and** `SMTP_HOST` and
`SMTP_FROM` are set. Otherwise sign-up has no email field and nothing changes.

| Variable | Meaning |
| --- | --- |
| `EMAIL_VERIFICATION_ENABLED` | `true` to turn it on (default `false`) |
| `SMTP_HOST`, `SMTP_PORT` | The provider's SMTP server; port `587` (default) |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | SMTP login, if the provider needs one |
| `SMTP_FROM` | Sender, such as `Mangos <no-reply@example.com>` |
| `SMTP_STARTTLS` | `true` (default) for port 587. Port 465 (implicit TLS) is not supported |

**Before turning it on in Vercel:** run
`api/migrations/003_email_verification.sql` once in the Supabase SQL editor,
then set the variables above in Vercel and redeploy.

**Local testing** (Option B; nothing is really sent): start a test inbox with
```
docker run -d --name mangos-mailpit -p 127.0.0.1:11025:1025 -p 127.0.0.1:18025:8025 axllent/mailpit
```
then add to `.env`:
```
EMAIL_VERIFICATION_ENABLED=true
SMTP_HOST=127.0.0.1
SMTP_PORT=11025
SMTP_STARTTLS=false
SMTP_FROM="Mangos Local <no-reply@mangos.test>"
```
Run `python api/db/setup_local.py` (it adds the two new tables), restart the
API, and sign up. The code arrives at http://127.0.0.1:18025.

## Drawable vocabulary
The Draw page reads its prompt, part of speech, definitions, suggested search
phrases, and hand-picked Pixabay image IDs from the PostgreSQL `word` table
(the `senses` JSONB column). Records with a part of speech and non-empty
`senses` are selectable.

**`api/db/words.json` is the master copy of the words.** To change a word,
its suggested searches, or its pictures:

1. Edit `api/db/words.json` in a branch. Check every new picture by eye: tags
   alone miss weapons (a guard's rifle) and misspellings ("riffles").
2. Run `python api/db/setup_local.py` and check the word on the local Draw page.
3. Open a pull request. Bump the `picked:vNN` cache version in `api/main.py` when
   pictures change, so learners do not see the old ones for 24 hours.
4. After the pull request is merged, someone with the Supabase `DATABASE_URL`
   updates the live database from the file:
   ```
   python api/db/sync_words.py                    # shows what will change
   python api/db/sync_words.py --apply --shared   # makes the change
   ```
   Run it as soon as the merge is deployed. A search made in between saves the
   old pictures in the new cache for 24 hours; if that happens, bump the cache
   version again.

Do not edit words directly in Supabase: the next sync would undo the edit, and
edits made outside a pull request are how reviewed pictures got lost before.
`sync_words.py` matches rows by `word_id` and never deletes a word (that would
delete the flash cards made with it).

The table layout is in `api/db/schema.sql`. When you change a table in
Supabase, change that file in the same pull request.

## Reference picture search
The Draw page submits searches to GET /api/images/search?q=clock. It preserves the
existing next-word and save-flashcard workflow; reference images are not saved
as student drawings.

Set PIXABAY_API_KEY in the repository-root .env for local runs and in Vercel's
Production environment for the live app (Preview too when testing preview URLs).
A deployment must be created after saving the value. Never use a VITE_ prefix
for this credential. Existing login and REDIS_URL settings are required.
Successful searches are cached for 24 hours; uncached searches are limited to
10 per account per minute.

Test: sign in, open /draw, search clock, and verify a gallery of reference
pictures. Search also submits with Enter. Then draw and save a flashcard to
verify the current saving workflow.

Provider failures remain failures, rather than falling back to fake images.
Pixabay HTTP status and a bounded response body are returned to the caller and
logged, with the API key redacted and the request URL/query omitted. A
User-Agent identifies Mangos; it does not bypass provider restrictions.

Run provider unit tests (from the `api/` directory): python -m unittest discover -s tests -v

## Technical reference

Mangos is a drawing flashcard app that helps English language learners ages 10
to 18 learn 300 everyday words. It was built by Grace Shevchuk, Aswanth Jeyaram
Kumar, Shubhan Bhat, Mathew Mesfin and Noel Christopher in SENG 645 at UMBC
(Fall 2026). The tables below describe the release candidate of Dec 1, 2026,
and are the technical companion to the team's experience paper. Steps to
rebuild and deploy the site are in [Rebuild it from this repository](#rebuild-it-from-this-repository).

### Technology stack

| Layer | Technology | Role |
| --- | --- | --- |
| Client | React 19, React Router 7, Vite 8 | One-page app for web and phone |
| App install | vite-plugin-pwa (manifest and service worker) | Installs from Chrome or Safari; caches app files only |
| API | Python 3.10+, FastAPI | One app serving every `/api` route |
| Hosting | Vercel | Static site plus one serverless Python function |
| Data | PostgreSQL 17 (Supabase), psycopg2 | Accounts, words, cards, drawings, coins |
| Cache | Redis (Upstash) | Sessions, search cache, rate limits |
| Outside | Pixabay, SMTP, MyMemory | Pictures, email codes, translations |

### Class diagram (Beta checkpoint)

![Class diagram from the Beta checkpoint](docs/class-diagram-beta.png)

Each user holds flashcard sets and pets; each flashcard links one word and keeps the learner's drawing.

### Key flows

Login stores the SHA-256 hash of a random token in Redis for one hour and sends the token in an HttpOnly cookie that every request checks. Saving a card is one database transaction that rejects blank drawings and moves a full set into review. A quiz reward is a coin transaction whose unique index stops a retry from paying twice. A picture search passes the content filter, the Redis cache, and a limit of ten searches a minute before reaching Pixabay with safe search on.

### Design decisions

Four changes were made due to time constraints. One React codebase became a progressive web app instead of a separate Kotlin app. One FastAPI monolith replaced separate services. Pixabay replaced Google Image Search because it allows images for educational use. For Alpha, sessions were stored in a PostgreSQL table shaped like the planned Redis store, so the later move changed only the session code.

### Main database tables

The full layout is in [`api/db/schema.sql`](api/db/schema.sql).

| Table | Purpose and key rules |
| --- | --- |
| `users`, `profiles` | Unique username, bcrypt hash, coin balance (never below zero) |
| `word` | The 300 words with senses: definition, suggested searches, picture IDs |
| `user_flashcard_sets` | Named sets; only one in progress per learner |
| `flashcard`, `user_flashcard_progress` | One card per learner per word, with the drawing and review counts |
| `coin_transactions` | Every reward; one quiz reward per card |
| `user_store_purchases` | Pets bought and the price paid |
| `user_emails`, `email_verification_codes` | Verified address; hashed six-digit codes with expiry |

### API endpoints

All routes are in [`api/main.py`](api/main.py). At the release candidate:

| Area | Endpoints |
| --- | --- |
| Accounts | GET /api/auth/config, /api/auth/me; POST /api/auth/register, /login, /logout |
| Email | GET /api/account; POST /api/account/email, /api/account/email/verify |
| Words | GET /api/words/next, /api/images/search, /api/images/word |
| Cards | GET /api/flashcard-sets, /api/flashcards; POST /api/flashcards; PUT /api/flashcards/{id} |
| Quiz, store | POST /api/quiz/answer; GET, POST /api/store/purchases |

Added after the release candidate: `PUT /api/account/password`,
`DELETE /api/account`, `GET /api/flashcards/{id}` and `POST /api/review/card`.

### Data label at the release candidate

What Mangos collects, sends out and lets the learner control, in the form of
the Digital Nutrition Label.

| Item | Mangos |
| --- | --- |
| Collects | Name, username, password (stored only as a bcrypt hash), drawings, cards, coins and pets; an email address only when verification is on |
| Does not collect | Location, contacts, advertising or tracking data |
| Sends out | Search words to Pixabay from our server, without the learner's identity; words and definitions to MyMemory only when Spanish or French is chosen; email addresses to the email provider to send codes |
| Keeps | A one-hour session in Redis and a language choice in the browser |
| Protects | Content filter, safe search and hand-picked pictures |
| Learner controls | Language, whose email to use, which pictures to draw from |
| Not yet | Deleting an account or downloading one's data |

### Planned at Checkpoint 1 and delivered at the release candidate

| Item | Planned (Oct 10) | Delivered (Dec 1) |
| --- | --- | --- |
| Mobile app | Native Kotlin app | Progressive web app |
| Pictures | Google Image Search | Pixabay, 1,231 hand-picked |
| Card sets | 20 to create, 30 to review | 50; a full set unlocks the quiz |
| Coins | For new cards and correct reviews | For correct quiz answers only |
| Review | Card returns after 2n weeks | Quiz over a whole set |
| Sessions | Redis | PostgreSQL at Alpha, Redis at RC |
| Accounts | Name, username, password | Plus a verified email |

### Development activity

![Commits per week on the main branch](docs/commits-per-week.png)

Number of commits on the main branch each week. Dashed lines mark the
checkpoints; blue bars represent the three weeks before the RC.

![Pull requests merged by the RC, by area](docs/pull-requests-by-area.png)

The 58 pull requests merged by the RC, grouped by area of the app.
