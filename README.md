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
