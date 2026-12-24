# Mangos Web

The repository root contains the React/Vite frontend. The FastAPI service is in `api/`.

## Local development

**Run everything with one command** (needs Node and Python; Docker Desktop for the default local database):

```
npm install
npm run local
```

Then open http://localhost:5173. The first run creates `.env` from `.env.example`; add the Pixabay key from the team for picture search. Details and the no-Docker option: [api/README.md](api/README.md#run-locally).

More detail:

- Frontend only: `npm run dev`.
- API: follow [api/README.md](api/README.md). The local frontend uses `VITE_API_BASE_URL` from the root `.env` for the Vite `/api` proxy.
- Database, two ways (details in [api/README.md](api/README.md#run-locally)):
  - **Quick start, no Docker:** put the team's shared Supabase and Upstash links in `.env`. This is the live data, so be careful.
  - **Your own local copy:** PostgreSQL and Redis in Docker (`docker-compose.local.yml`), with every table and word built by `python api/db/setup_local.py`. No Supabase access needed.
- Words, definitions, suggested searches and hand-picked pictures: edit `api/db/words.json` (see [api/README.md](api/README.md#drawable-vocabulary)).
- API tests: with the local database running (Option B), `python -m pytest api/tests -q`. They refuse to run against the shared Supabase or Upstash data.

## Technical reference

Mangos is a drawing flashcard app that helps English language learners ages 10
to 18 learn 300 everyday words. It was built by Grace Shevchuk, Aswanth Jeyaram
Kumar, Shubhan Bhat, Mathew Mesfin and Noel Christopher in SENG 645 at UMBC
(Fall 2026). The tables below describe the release candidate of Dec 1, 2026,
and are the technical companion to the team's experience paper. Steps to
rebuild and deploy the site are in [api/README.md](api/README.md#rebuild-it-from-this-repository).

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

### Class diagram (Beta checkpoint)

![Class diagram from the Beta checkpoint](docs/class-diagram-beta.png)

Each user holds flashcard sets and pets; each flashcard links one word and
keeps the learner's drawing.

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
