# Semantic Photo Library Search

[![CI](https://github.com/KalobTaulien/Semantic-Photo-Library-Search/actions/workflows/ci.yml/badge.svg)](https://github.com/KalobTaulien/Semantic-Photo-Library-Search/actions/workflows/ci.yml)

A Django app for searching your own photo library in plain English instead of tags or filenames — "the dog running on the beach", "receipts from last October", "birthday photos from this year". Every uploaded photo is described and transcribed by a vision model, checked to be PG-13 friendly, embedded into a vector index, and matched against natural-language queries (with any date phrases parsed out and applied as a separate filter).

## Screenshots

<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/library.png" alt="Library page with a search bar at the top and photos laid out in even rows, grouped by month">
      <p align="center"><em>The library, with search always at the top</em></p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/search.png" alt="Search results for the query &quot;a church at the end of a road&quot;, matching a photo of a church">
      <p align="center"><em>Searching <code>a church at the end of a road</code>, matched by meaning</em></p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/checking.png" alt="Newly uploaded photos shown as blurred blue cyanotype prints labelled Checking photo">
      <p align="center"><em>New uploads stay blurred until they pass the content check</em></p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/rejected.png" alt="Error message reading: Inappropriate images are not allowed">
      <p align="center"><em>An image that isn't PG-13 friendly is deleted, and the uploader is told</em></p>
    </td>
  </tr>
</table>

## How to install

The app is designed to run via Docker Compose: a Postgres database with the `pgvector` extension, Redis as the Celery broker, the Django app itself, and a Celery worker for background photo processing.

**Prerequisites**

- Docker and Docker Compose
- Node.js 18+ (only needed to build the frontend assets)
- An OpenAI API key with access to a vision-capable chat model and an embeddings model

**Steps**

1. Clone the repo and copy the environment template:

   ```bash
   git clone git@github.com:KalobTaulien/Semantic-Photo-Library-Search.git
   cd Semantic-Photo-Library-Search
   cp .env.example .env
   ```

2. Edit `.env` and fill in:
   - `DJANGO_SECRET_KEY` — any long random string
   - `OPENAI_API_KEY` — your OpenAI key
   - `OPENAI_VISION_MODEL` — a current vision-capable chat model from your OpenAI account/docs
   - `OPENAI_EMBEDDING_MODEL` / `OPENAI_EMBEDDING_DIMENSIONS` — defaults (`text-embedding-3-small`, 1536) work out of the box

3. Build and start everything:

   ```bash
   docker compose up -d --build
   ```

   This brings up `db` (Postgres + pgvector), `redis`, `web` (runs migrations, then idles), and `celery_worker`.

4. Build the frontend (Tailwind CSS, htmx, Alpine.js, bundled by Vite into `frontend/dist`, which Django serves directly — there's no Node dev server at runtime):

   ```bash
   cd frontend
   npm install
   npm run build   # or `npm run dev` to rebuild on change while you work
   cd ..
   ```

5. Open a shell in the `web` container and start the dev server:

   ```bash
   make enter
   python manage.py createsuperuser   # optional, for /admin/
   python manage.py runserver 0.0.0.0:8000
   ```

6. Visit `http://localhost:8000` and create an account.

<details>
<summary>Running without Docker</summary>

You'll need a local Postgres instance with the `pgvector` extension enabled and a local Redis instance, with `DATABASE_URL` / `REDIS_URL` in `.env` pointed at them instead of the Docker service names. Then:

```bash
pip install -r requirements-dev.txt   # or requirements.txt without ruff
python manage.py migrate
python manage.py runserver
celery -A config worker -l info       # in a second terminal
```

</details>

## Deploying

`deploy/` holds the production setup: Docker Compose on a server you can reach over SSH, behind a Caddy that's already running there. It's built to share a small server with other apps: it publishes one port (8091, on localhost only), and every container has a memory cap and a low CPU share.

The first time:

1. On the server, create `/opt/image-search/.env` from [`deploy/.env.example`](deploy/.env.example) and `chmod 600` it.
2. Run `deploy/deploy.sh <ssh-host>`.
3. Add [`deploy/Caddyfile`](deploy/Caddyfile) to the server's `/etc/caddy/Caddyfile`, check it with `caddy validate`, and `systemctl reload caddy`.

Create the first account with `docker compose exec web python manage.py createsuperuser` in `/opt/image-search`.

Everyone else needs an invitation, because sign-up without one is off in production unless `ALLOW_SIGNUP=True` is set. When someone emails to request access, add an invitation for their address under Invitations in `/admin/` and reply with the link it gives you. Each link creates one account. Deleting an unused invitation cancels its link.

After that, `deploy/deploy.sh` is all it takes. It builds the image on your machine and copies it over SSH, so there's no registry. The version it replaces stays on the server as `image-search:previous`.

Uploaded photos live on the server's own disk, in the `image-search_media` Docker volume. Django serves each one only to the user who uploaded it.

## How to use

1. **Sign up / log in** at `/accounts/signup/`, or through your invitation link in production.
2. **Upload photos** with the "Add photos" button, or drag and drop them anywhere on the page. Multiple files can be uploaded at once; if one can't be used, the rest still go through.
3. Each photo appears immediately, blurred and tinted blue, while a Celery task describes it, checks that it's PG-13 friendly, and adds it to the search index. The card updates by itself once that's done.
   - **If the photo isn't appropriate**, its file is deleted and an "Inappropriate images are not allowed" error appears. If you've left the page by then, the error is waiting next time you open your library.
   - **If the check can't run** (say, OpenAI is down), the photo stays blurred and out of search, with "Try again" and "Remove" buttons.
4. **Search** from the bar at the top of every page using plain language:
   - By content: `a dog running on the beach`
   - By text visible in the photo: `the parking receipt from the garage`
   - By date: `photos from last month`, `July 2024`, `this week`, `2023`
   - Combined: `birthday cake photos from last year`
5. Click any photo to view the full image alongside its description and any extracted text. The left and right arrow keys move between photos.
6. If you change the vision prompt, the vision model, or the embedding model, reprocess your existing library. This re-runs the content check too, so **any existing photo that doesn't pass is deleted**:

   ```bash
   python manage.py reprocess_photos                 # every photo
   python manage.py reprocess_photos --photo-id 42    # just one
   ```

## Process overview

```mermaid
flowchart TD
    subgraph Upload_and_Processing [Upload & processing]
        A[User uploads a photo] --> B["Photo row created\nstatus = pending"]
        B --> C["Celery task:\nprocess_photo"]
        C --> D["Vision tool\nanalyze_image"]
        D --> E["description +\nextracted_text"]
        E --> P{"Content check\nevaluate_content"}
        P -- not PG-13 friendly --> R["Image deleted\nstatus = rejected\nerror shown to user"]
        P -- appropriate --> F["Embedding tool\nembed_text"]
        F --> G[("Embedding stored\non Photo (pgvector)")]
        G --> H["status = done"]
    end

    subgraph Semantic_Search [Semantic search]
        I[User types a query] --> J["Date-range tool\nextract_date_range"]
        J --> K{"Semantic words\nleft in query?"}
        K -- no --> L["Date-filtered browse,\nnewest first"]
        K -- yes --> M["Embedding tool\nembed_text"]
        M --> N["pgvector cosine search\nover indexed photos"]
        N --> O[Ranked results]
    end

    H -. makes searchable .-> N
```

## Tooling

### Pipeline tools

These are the building blocks that turn an uploaded photo into something searchable, and a typed query into a ranked result set:

- **Vision analysis tool** — [`photos/services.py::analyze_image`](photos/services.py). Wraps `ChatOpenAI` (LangChain) with structured output against the `ImageAnalysis` schema, pointed at `OPENAI_VISION_MODEL`. From raw image bytes it returns, in one model call, a 2–4 sentence description (subjects, setting, objects, colors, mood) and a verbatim transcription of any visible text — signs, labels, screens, documents, handwriting.
- **Content evaluation tool** — [`photos/services.py::evaluate_content`](photos/services.py). A second call to the same model that judges the description and transcribed text, alongside the image itself, against a PG-13 standard. It returns a yes/no and a reason, which is visible in `/admin/` until the user dismisses the error. If the model refuses to process an image at all because of its content, that counts as a no.
- **Text embedding tool** — [`photos/services.py::embed_text`](photos/services.py). Wraps `OpenAIEmbeddings` against `OPENAI_EMBEDDING_MODEL` (default: `text-embedding-3-small`, 1536 dimensions). Used both when indexing a photo's description/extracted text and when embedding the semantic part of a search query, so both land in the same vector space.
- **Date-range extraction tool** — [`search/dates.py::extract_date_range`](search/dates.py). A regex-based natural-language date parser: relative windows ("last 3 days", "past 2 weeks"), fixed periods ("today", "this month", "last year"), and explicit months/years ("March 2025", "2024"). Strips the matched phrase and filler words (like "photos of") out of the query so whatever's left can be judged on its own.
- **Async processing task** — [`photos/tasks.py::process_photo`](photos/tasks.py). Runs the vision, evaluation, and embedding tools off the request/response cycle, with automatic retry (3 attempts, exponential backoff with jitter) on transient OpenAI errors, and records a terminal failure on the `Photo` row rather than raising.
- **Retrieval tool** — [`search/retrieval.py::retrieve_photos`](search/retrieval.py). Orchestrates the above: pulls a date range out of the query and filters by it, then either returns a plain date-ordered browse (if nothing semantic is left to search for) or ranks the remaining photos by cosine distance against the query embedding, capped at a distance threshold so loosely related photos don't crowd out genuine matches.

### Developer tooling

- **Makefile** — `make enter` opens a shell in the running `web` container.
- **`manage.py reprocess_photos`** — re-runs the vision, evaluation, and embedding tools for existing photos (optionally scoped with `--photo-id`); use it after changing the analysis prompt or either model.
- **Tests** — `python manage.py test` inside the `web` container (`make enter`). OpenAI calls are mocked, so no API key is needed.
- **Ruff** — formatter and linter for the Python codebase, configured in `pyproject.toml`. A Claude Code `PostToolUse` hook (`.claude/settings.json`) auto-formats any `.py` file on write/edit, and CI (`.github/workflows/ci.yml`) re-checks formatting with `ruff format --check --diff` on every push and pull request to `main`.
- **Docker Compose** — four services: `db` (Postgres 16 + pgvector), `redis` (Celery broker/result backend), `web` (the Django app), and `celery_worker` (runs `process_photo` tasks).
- **Vite** (`frontend/`) — bundles Tailwind CSS, htmx, and Alpine.js into `frontend/dist`; Django serves the built assets directly via `django-vite`, so no Node process is needed at runtime.
