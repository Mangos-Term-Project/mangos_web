# Mangos Python API

This file explains how to run, rebuild and deploy Mangos, and lists its stack,
database tables and API endpoints. The paper about Mangos points here for these
details.

## Stack

| Layer | Technology | Role |
| --- | --- | --- |
| Client | React 19, React Router 7, Vite 8 | One-page app for web and phone |
| App install | vite-plugin-pwa (manifest and service worker) | Installs from Chrome or Safari; caches app files only |
| API | Python 3.10+, FastAPI (`api/main.py`) | One app serving every `/api` route |
| Hosting | Vercel | Static site plus one serverless Python function |
| Data | PostgreSQL 17 (Supabase), psycopg2 | Accounts, words, cards, drawings, coins |
| Cache | Redis (Upstash) | Sessions, search cache, rate limits |
| Outside services | Pixabay, SMTP, MyMemory | Pictures, email codes, translations (MyMemory is called from the browser) |

## Rebuild it from this repository

1. Start PostgreSQL and Redis: locally with
   `docker compose -f docker-compose.local.yml up -d`, or in production with
   Supabase and Upstash.
2. Create the tables from `api/db/schema.sql` and load the 300 words from
   `api/db/words.json`. Locally, `python api/db/setup_local.py` does both.
3. Copy `.env.example` (repository root) to `.env` and fill in `DATABASE_URL`,
   `REDIS_URL` and `PIXABAY_API_KEY`. The email settings are optional (see
   Email verification below).
4. Run `npm install`, then `npm run local`. This starts the FastAPI service and
   the Vite site; Vite forwards `/api` requests to the service.
5. To deploy, import the repository into Vercel and add the same settings as
   environment variables. `vercel.json` sends `/api/*` to `api/main.py` and
   every other path to `index.html`.

More detail on each step is in Run locally below.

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
2. From this directory, create and activate a virtual environment: `python3 -m venv .venv`, then `source .venv/bin/activate` (on Windows, use `.venv\Scripts\activate`).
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

1. Start the API with `python main.py` (from this directory).
2. In a second terminal, start the website with `npm run dev` (from the repository root).
3. Open http://localhost:5173 (use `localhost`, not `127.0.0.1`).

## Email verification
When it is on, a new account must give an email (the learner's own, or a
parent's, guardian's or teacher's; one address may be shared by several
learners) and enter the 6-digit code sent to it before it can draw, quiz or use
the store. Existing accounts with no email are asked for one at their next
login. Code rules are in `email_service.py`: 15 minutes, one use, 5 tries, a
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
3. Open a pull request. Bump the `picked:vNN` cache version in `main.py` when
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

Run provider unit tests: python -m unittest discover -s tests -v

## Database tables

The full layout is in `api/db/schema.sql`.

| Table | Purpose and key rules |
| --- | --- |
| `users`, `profiles` | Unique username, bcrypt hash, coin balance (never below zero) |
| `sessions` | Session table used at Alpha; sessions now live in Redis |
| `word` | The 300 words with senses: definition, suggested searches, picture IDs |
| `user_flashcard_sets` | Named sets; only one in progress per learner |
| `flashcard`, `user_flashcard_progress` | One card per learner per word, with the drawing and review counts |
| `coin_transactions` | Every reward; one quiz reward per card (unique index) |
| `user_store_purchases` | Pets bought and the price paid |
| `pets`, `user_pets` | Pet catalogue and the pets each learner owns |
| `user_emails`, `email_verification_codes` | Verified address; hashed six digit codes with expiry |

## API endpoints

All routes are in `api/main.py`.

| Area | Endpoints |
| --- | --- |
| Accounts | `GET /api/auth/config`, `GET /api/auth/me`; `POST /api/auth/register`, `/api/auth/login`, `/api/auth/logout`; `PUT /api/account/password`; `DELETE /api/account` |
| Email | `GET /api/account`; `POST /api/account/email`, `/api/account/email/verify` |
| Words and pictures | `GET /api/words/next`, `/api/images/search`, `/api/images/word` |
| Cards | `GET /api/flashcard-sets`, `/api/flashcards`, `/api/flashcards/{id}`; `POST /api/flashcards`; `PUT /api/flashcards/{id}` |
| Quiz, review and store | `POST /api/quiz/answer`, `/api/review/card`; `GET`, `POST /api/store/purchases` |
