# Translated Tafsirs: server backend

The Django backend and website for **Translated Tafsirs**. It serves the Quran text and classical Tafsir (Quranic commentary), AI-translated Tafsir passages, and the human review workflow in which volunteer reviewers and maintainers verify those translations.

It has two parts:
- **The API:** JSON under `/api/v1/`.
- **The website:** HTML, CSS and JS served by Django from the same origin, at `/`.

- **Stack:** Python 3.12+, Django 5.2 LTS, Django Ninja, PostgreSQL (Psycopg 3) and Pydantic
- **Sign-in:** Quran ID (OAuth 2.0 / OpenID Connect via Authlib), stored in a Django session cookie
- **API:** JSON under `/api/v1/`, with interactive docs at `/api/v1/docs`
- **Website:** plain HTML, CSS and JS in `frontend/`, served by Django (no build step)
- **Quran text and ayah translations:** the Quran Foundation Content API, called by the server
- **Tafsir:** imported from the Quranic Universal Library (QUL)

---

## Contents

1. [Quick start](#quick-start)
2. [Configuration](#configuration)
3. [Loading data](#loading-data)
4. [API overview](#api-overview)
5. [Authentication and roles](#authentication-and-roles)
6. [Website](#website)
7. [Project layout](#project-layout)
8. [Testing](#testing)
9. [Known gaps](#known-gaps)
10. [Contributing](#contributing)
11. [Deployment](#deployment)

---

## Quick start

### 1. Prerequisites

- Python 3.12 or newer
- PostgreSQL 14 or newer (step 3 shows how to install and start it)

### 2. Install

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

### 3. Start PostgreSQL and create the database

#### 3a. Install and start PostgreSQL

Pick the option for your machine. Each one installs PostgreSQL 16 and starts it on port `5432`.

**macOS (Homebrew):**

```bash
brew install postgresql@16
brew services start postgresql@16
```

**Ubuntu / Debian:**

```bash
sudo apt install postgresql
sudo systemctl enable --now postgresql
```

**Windows:** install PostgreSQL 16 with the installer from <https://www.postgresql.org/download/windows/>, and note the password you choose for the `postgres` user. The installer runs PostgreSQL as a Windows service that starts automatically. To start it by hand:

```powershell
Start-Service postgresql-x64-16
```

**Docker (any system):** this also creates the database and user from step 3b, so you can skip that step.

```bash
docker run --name tafsir-db -d -p 5432:5432 \
  -e POSTGRES_USER=tafsir -e POSTGRES_PASSWORD=change-me -e POSTGRES_DB=tafsir \
  -v tafsir-db:/var/lib/postgresql/data postgres:16
```

After a restart, start the database again with the same tool:

- **macOS:** `brew services start postgresql@16`
- **Ubuntu / Debian:** `sudo systemctl start postgresql`
- **Docker:** `docker start tafsir-db`

#### 3b. Create the database and user

Open a PostgreSQL shell as an administrator:

- **macOS:** `psql postgres`
- **Ubuntu / Debian:** `sudo -u postgres psql`
- **Windows:** `psql -U postgres`

Then run the following. The user needs `CREATEDB` so that the tests can create a temporary test database:

```sql
CREATE USER tafsir WITH PASSWORD 'change-me' CREATEDB;
CREATE DATABASE tafsir OWNER tafsir;
\q
```

#### 3c. Point the project at it

Edit `.env` (see [Configuration](#configuration)). Set `SECRET_KEY`, and set the database values to match the user and database you created:

```
DB_NAME=tafsir
DB_USER=tafsir
DB_PASSWORD=change-me
DB_HOST=localhost
DB_PORT=5432
```

Check that the connection works:

```bash
psql -h localhost -U tafsir -d tafsir -c "SELECT 1;"
```

Once the server is running (step 4), <http://localhost:8000/api/v1/ready> should report `"database": "connected"`.

### 4. Migrate, load data and run

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py import_qul --quran imlaei-script-ayah-by-ayah.json \
  --tafsir tafsirs/tafsir-ibn-kathir.json --source ibn-kathir \
  --name "Tafsir Ibn Kathir" --author "Ibn Kathir"
python manage.py runserver
```

Open:
- <http://localhost:8000/> for the website
- <http://localhost:8000/api/v1/docs> to explore the API
- <http://localhost:8000/admin/> for the admin site, including **Content › Languages**

### Temporary: judge sign-in

For judging only; remove it afterwards.

1. In the Django admin, create an account for each judge (**Users → Add user**) with a strong password. Give it a reviewer profile and languages there, or maintainer rights, if the judge should see those parts.
2. Set `JUDGE_LOGIN=true` on Railway. The page `/judge-login/` then accepts a username and password; it is linked from nowhere. Without the variable it is a 404.
3. After 5 failed attempts for a username, or from one address, it waits 15 minutes. Staff and superuser accounts can't sign in there (they use `/admin/`), and Quran ID accounts have no password. Judges' accounts must therefore not be marked staff.

To remove it: unset `JUDGE_LOGIN`, deactivate the judges' accounts, and delete `apps/accounts/judge.py`, `apps/accounts/templates/accounts/judge_login.html`, `apps/accounts/test_judge_login.py`, the `judge-login/` line in `config/urls.py`, `JUDGE_LOGIN` in `config/settings.py` and this section.

### Deleting in the admin

- **Translations.** Deleting a translation also deletes its revisions, reviewer reports and maintainer decisions. To remove a whole import, filter **Reviews › Translations** by language and tafsir, tick the box at the top, choose "Select all", then pick "Delete selected translations". The confirmation page lists how many of each kind of record will go.
- **Tafsir sources and entries.** Deleting one also deletes its entries, segments and their translations, with the same confirmation. Surahs and ayahs stay.
- **Versions.** Any version after the AI draft (version 2 on) can be deleted under **Reviews › Translation revisions**, singly or by selecting several. It goes with its maintainer decision, the reports about it, and the suggested fix that proposed it. The versions after it move down a number (the review pages need versions to run 1, 2, 3…); the confirmation page says which. A suggestion on the deleted version that proposed a later, kept version moves to the version before. Version 1 goes only with its translation.
- **Single records.**
  - A reviewer report can be deleted on its own. A suggested fix (a report with a proposed version) goes with the version it proposed, as above.
  - Deleting a maintainer decision undoes it: that version goes back to waiting for review.
  - Deleting a reviewer profile removes the person's reviewer role and languages, but keeps their account.
  - A translation release can be deleted: that tafsir in that language is hidden again, except for approved passages.
- **Read-only.** Revisions and segments can be viewed but not edited, and segments can't be deleted on their own. Review history otherwise changes only through the review pages.

---

## Configuration

Settings are read from environment variables, loaded from `.env` at the repository root. `.env.example` lists them all.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `SECRET_KEY` | yes | none | Django secret key. Use a long random value |
| `DEBUG` | no | `false` | `true` only for local development. When `false`, cookies are HTTPS-only |
| `DB_NAME` | yes | none | PostgreSQL database name |
| `DB_USER` | yes | none | PostgreSQL user |
| `DB_PASSWORD` | yes | none | PostgreSQL password |
| `DB_HOST` | yes | none | PostgreSQL host |
| `DB_PORT` | yes | none | PostgreSQL port, usually `5432` |
| `QURAN_ID_CLIENT_ID` | for sign-in | empty | Quran ID OAuth client ID |
| `QURAN_ID_CLIENT_SECRET` | for sign-in | empty | Quran ID OAuth client secret |
| `QURAN_ID_ISSUER` | no | `https://prelive-oauth2.quran.foundation` | OpenID Connect issuer |
| `QURAN_ID_REDIRECT_URI` | no | `http://localhost:8000/auth/quran/callback/` | Must match the URL registered with Quran ID. Sign-in started on another host (for example `127.0.0.1` instead of `localhost`) is first sent to this host, so the session cookie survives the round trip |
| `QURAN_ID_SCOPE` | no | automatic | Scopes asked for at sign-in. Empty means `openid profile` when Quran ID lists `profile` in its discovery document, otherwise `openid` |
| `QF_CLIENT_ID` | for ayah text | empty | Quran Foundation Content API client ID (confidential client) |
| `QF_CLIENT_SECRET` | for ayah text | empty | Quran Foundation Content API client secret. Server-side only |
| `QF_AUTH_URL` | no | `https://oauth2.quran.foundation` | Token host. Use the pre-production host if your client is pre-production |
| `QF_API_URL` | no | `https://apis.quran.foundation` | Content API host |
| `QF_CONTENT_SCOPE` | no | empty | Empty tries `content`, then the granular scopes `content.quran.read content.translations.read content.audio.read`, then the same without audio. If you set it, include `content.audio.read`, or recitations get no word timings |
| `QF_CACHE_SECONDS` | no | `86400` | How long Content API responses and resource lists are cached |
| `ABOUT_VIDEO_URL` | no | empty | The About page's video: a YouTube link (`watch?v=`, `youtu.be/`, `/embed/`, `/shorts/`, `/live/`) or the bare video ID. Embedded from `youtube-nocookie.com`, captions on, no autoplay. Empty or not a YouTube video: the page shows its placeholder |

`ALLOWED_HOSTS` is a comma-separated list of extra hosts. `localhost` and `127.0.0.1` are always allowed.

`CSRF_TRUSTED_ORIGINS` is a comma-separated list of extra origins allowed to send POST requests, with their scheme, for example `https://translatedtafsirs.org`.

`BEHIND_PROXY=true` tells Django to trust the proxy's `X-Forwarded-Proto` header, so it knows a request arrived over HTTPS. Set it only behind a proxy that always sets that header. It is on automatically on Railway.

Without Quran ID credentials the server still runs: public endpoints work, and `/auth/quran/login/` returns `503`.

Without Content API credentials, `/api/v1/content/...` returns `503`. The reader then falls back to the QUL Arabic stored in the database, and shows no ayah translation.

The Content API secret must never reach the browser. Quran Foundation gives browser clients no Content scopes, which is why the server calls the API and passes the results on.

---

## Loading data

Quran and Tafsir data come from [QUL](https://qul.tarteel.ai/) JSON exports. The Quran file is `imlaei-script-ayah-by-ayah.json`, and there are 8 Tafsir sources in `tafsirs/`. Import one source at a time:

```bash
# Validate without writing anything
python manage.py import_qul --quran imlaei-script-ayah-by-ayah.json \
  --tafsir tafsirs/tafsir-al-baghawi.json --source al-baghawi \
  --name "Tafsir Al-Baghawi" --author "Al-Baghawi" --dry-run

# Then run again without --dry-run
```

To load a **translation** of an imported source, use the same command and file format with `--language`. Each Tafsir passage becomes a pending translation in the review queue:

```bash
python manage.py import_qul --tafsir path/to/english-ibn-kathir.json \
  --source ibn-kathir --language en --dry-run
```

Imports are idempotent: re-running one creates no duplicates. See **[INGESTION.md](INGESTION.md)** for every option, the full list of source files and notes on the data.

---

## API overview

All API paths are under `/api/v1/`. The full schema is at `/api/v1/openapi.json`, and a snapshot is committed as `openapi.json`.

### System

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health` | none | Application is up |
| GET | `/ready` | none | Database is reachable (`503` if not) |

### Quran

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/quran/surahs` | none | All 114 surahs |
| GET | `/quran/surahs/{number}` | none | One surah |
| GET | `/quran/surahs/{number}/ayahs` | none | Ayahs of a surah (Arabic text) |
| GET | `/quran/ayah/{surah}/{ayah}` | none | One ayah |

### Ayah recitation

The reader has one player above the ayat of a passage (`frontend/static/frontend/recitation.js`), with a browser player's controls: play/pause, stop, previous/next ayah, a seek bar across the whole passage (each ayah's start marked) with elapsed and total time, volume with mute, speed (0.75× to 1.5×) and the reciter. Volume, mute, speed and reciter are remembered. The ayah being recited is highlighted, each ayah's number plays from that ayah, and where there are word timings the words light up as they're recited (the player says when a recitation has none).

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/quran/reciters` | none | Reciters for the player (`id` as a string, `name`, `style`): Quran Foundation's ayah-by-ayah recitations (`"7"`), then its surah-file reciters (`"c<id>"`, the list quran.com offers) not already listed by name and style. A reading other than Hafs is named in `style`. Only Mishary Rashid Alafasy without Quran Foundation |
| GET | `/quran/surahs/{n}/recitation?from_ayah=&to_ayah=&reciter=` | none | Each ayah's recording, in order: `url`, `segments` (word timings, `[word, start ms, end ms]` from the ayah's start, or empty), `source`, and for surah-file reciters `start_ms`/`end_ms`, where the ayah is in the surah file at `url` (null for a file of its own), plus the `reciter`, `reciter_id`, `fallback` (the chosen reciter wasn't available, so the default plays) and a credit for each source used. Defaults to the whole surah and Alafasy; `400` outside the surah or for a reciter not in the list, `404` for no such surah |

The audio is streamed by the browser (not proxied by Django). Word timings belong to one recording, so a file and its timings always come from the same source. `apps/quran/recitation.py`, for the default reciter (Mishary Rashid Alafasy, `QF_RECITATION_ID`, default 7):
- With QUL's ayah-by-ayah export installed (`apps/quran/data/alafasy_recitation.json`, or the path in `QUL_RECITATION_JSON`; git-ignored, review QUL's licence before redistributing), each ayah uses QUL's file and word timings. Check an export with `python apps/quran/recitation.py path/to/export.json`.
- Otherwise **Quran Foundation**: `GET /recitations/{id}/by_chapter/{surah}?fields=segments` gives each ayah's file (on `QF_AUDIO_BASE`, default `https://verses.quran.foundation/`) and its word timings, cached per surah. The Quran Foundation client needs the `content.audio.read` scope for this (or the older all-content `content` scope); without it the server falls back to text-only scopes and the CDN below.
- If Quran Foundation isn't configured or refuses, the [Al Quran Cloud audio CDN](https://alquran.cloud/cdn) (128 kbps), with no word timings.

Other reciters come only from Quran Foundation: ayah-by-ayah recitations as above, and surah-file reciters from `GET /chapter_recitations/{id}/{surah}?segments=true`, one file per surah (on `download.quranicaudio.com`) with each ayah's start and end and its word timings, cached per surah. If one isn't available, or its file lacks an ayah of the passage, the default plays and the player says so. Check what the player gets with `python manage.py check_recitation <surah> [--reciter <id>]`: it lists the reciters, the files and timings Quran Foundation returns, and what the player is served.

The seek bar needs each file's length, so when a passage opens the browser reads each file's header (not the audio). Verse responses (`/quran/…/ayahs`, `/content/…/verses`) don't carry audio.

The player's order, timeline and word logic have node tests (`node --test frontend/test_recitation.js`), which the Django suite also runs when node is installed.

### Tafsir

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/tafsir/sources` | none | Tafsir catalogue. Each source's `languages` are those the person asking can read it in: released or approved passages, plus a reviewer's own languages |
| GET | `/tafsir/sources/{slug}` | none | One source |
| GET | `/tafsir/sources/{slug}/surahs/{n}/entries?language=` | none | A surah's passages for one source, in reading order, without text. `blank` marks passages where the author wrote nothing. With `language`, `available` says whether each can be read in it |
| GET | `/tafsir/sources/{slug}/passage-counts` | none | For each surah, the number of passages with commentary in one source |
| GET | `/tafsir/sources/{slug}/available-counts?language=` | none | For each surah, the number of those passages that can be read in `language` |
| GET | `/tafsir/ayah/{surah}/{ayah}?source=` | none | Tafsir entry covering an ayah |
| GET | `/tafsir/entries/{entry_id}` | none | One Tafsir entry |

### Languages and Quran text (Content API)

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/languages` | none | Active languages (managed in admin) with the number of tafsir entries translated into each |
| GET | `/content/chapters/{n}/verses?language=&from_ayah=&to_ayah=` | none | Uthmani ayah text and the ayah translation for a language, from the Quran Foundation Content API. `503` if not configured, `502` if the API is unavailable |
| GET | `/content/chapters/{n}/first-verse?language=` | none | Just the first ayah and its translation, in the same shape. One Content API call, used for the surah list |

Each language's ayah translation is the Quran Foundation translation ID set on it in admin. If none is set, the first Content API translation whose language name matches is used. English is seeded with ID 20 (Saheeh International).

### Public translations

Readers only get passages that are **released** (a maintainer released that tafsir in that language) or **approved** (a maintainer approved the passage). Imported translations start hidden. Reviewers and maintainers signed in for a language also get its hidden passages, marked `"public": false`, so they can preview them. A hidden passage is a `404` to everyone else.

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/translations/by-entry/{entry_id}?language=` | none | Public translations of a Tafsir entry, with verification status and `public` |
| GET | `/translations/{translation_id}` | none | One public translation |

`/languages` counts only public passages in `translated_entries`. The site's language menus list languages with at least one, plus the signed-in reviewer's own languages.

### Accounts

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/accounts/me` | session | Current user, `display_name`, role and reviewer languages |
| GET | `/accounts/csrf` | session | Sets the CSRF cookie for `POST` requests |
| POST | `/accounts/reviewer/apply` | session | Apply to become a reviewer for given languages |
| GET | `/accounts/reviewers` | maintainer | Applications and reviewers sharing a language the maintainer maintains, waiting ones first: `status` (`pending`, `approved`, `rejected` = declined, `suspended` = removed), `languages`, `maintainer`, who decided and when, and the `actions` this maintainer may take |
| POST | `/accounts/reviewers/{id}` | maintainer | `{"action": "approve" \| "decline" \| "remove"}` on one person (see below) |
| POST | `/accounts/logout` | session | Sign out |

### Reviews

All require a signed-in reviewer or maintainer for the translation's language, except two. Any signed-in reader can **suggest a fix** (`POST …/report` with `kind: "issue"` and `new_text`), and anyone signed in can read **`/reviews/my-suggestions`**.

A reader's fix goes into the review queue like a reviewer's, as the newest proposed version. Readers can only suggest new wording, on passages readers can see, up to 30 a day. If a fix for the passage is already waiting for review, they get a `409` until a reviewer has checked it (the public translation's `has_pending_amendment` says so beforehand). If the newest version was sent back, their fix is based on it.

| Method | Path | Description |
|---|---|---|
| GET | `/reviews/pending?language=&view=&status=&sort=` | Review queue. `view`: `drafts` (AI version not yet edited) or `changes` (a reviewer proposed a new version). `status`: `open` (default), `reported`, `approved`, `sent_back`, `all`. `sort`: `passage` (surah and ayah, default) or `recent` (latest activity first). Items carry the tafsir name, surah name, ayah range, open report count and `created_at`/`updated_at` |
| GET | `/reviews/reports?language=&status=` | Reviewer reports |
| GET | `/reviews/translations/{id}` | Translation with its latest revision |
| GET | `/reviews/translations/{id}/history` | All revisions |
| GET | `/reviews/translations/{id}/compare?old_version=&new_version=` | Diff between two revisions |
| GET | `/reviews/translations/{id}/reports` | Reports on a translation |
| POST | `/reviews/translations/{id}/report` | Report an issue, propose new text or recommend verification. Readers: propose new text only |
| GET | `/reviews/my-suggestions` | The signed-in person's suggested fixes, newest first, each with `state`: `waiting`, `approved`, `sent_back` or `not_used` (any signed-in user) |
| POST | `/reviews/translations/{id}/approve` | Approve a revision (maintainer) |
| POST | `/reviews/translations/{id}/reject` | Reject a revision (maintainer) |
| POST | `/reviews/translations/{id}/reports/{report_id}/resolve` | Resolve or dismiss a report (maintainer). Resolving just closes the report. A report whose proposed fix is still waiting closes when that fix is merged |
| GET | `/reviews/releases` | Each tafsir and language in the maintainer's languages: passages, approved, open reports and whether it is released (maintainer) |
| POST | `/reviews/releases` | `{"source": slug, "language", "released": true\|false, "note"}`: release a whole translation to readers, or withdraw it (maintainer of that language) |

### Browser routes (outside `/api/v1/`)

| Path | Description |
|---|---|
| `/admin/` | Django admin |
| `/` and `/<page>.html` | The website |
| `/auth/quran/login/?next=` | Starts Quran ID sign-in, then returns to a same-site `next` page |
| `/auth/quran/callback/` | Quran ID redirect target. Creates the session |

---

## Authentication and roles

1. **Sign-in.** The browser goes to `/auth/quran/login/` and is redirected to Quran ID. On return, `/auth/quran/callback/` creates or links a local user, matched by issuer and subject, never by email. It then starts a Django session. The user's name is taken from the ID token (`given_name`, `family_name` or `name`), or from `/userinfo` when the `profile` scope was granted, and is returned as `display_name`. If sign-in fails (state mismatch, denied, not configured), the browser returns to `/sign-in.html?error=failed|denied|unavailable`, which shows a readable message.
2. **API calls.** Protected endpoints use that session cookie, so a frontend served from the same origin needs no extra setup.
3. **POST requests.** These need a CSRF token. Call `GET /accounts/csrf` first, then send the `csrftoken` cookie value in the `X-CSRFToken` header.

`/accounts/me` reports one of three roles:

| Role | Meaning |
|---|---|
| `user` | Signed in. Can read, suggest fixes and apply to become a reviewer |
| `reviewer` | Approved reviewer for one or more languages. Can see the queue and file reports |
| `maintainer` | Reviewer with decision rights (`can_decide`) for a language. Can approve, reject, resolve, release a whole translation to readers, and approve reviewers |

Permissions are enforced per language on the server (`apps/reviews/permissions.py`). The frontend uses the role only to decide what to show.

**Approving reviewers.** Maintainers do this on `reviewers.html`, the Reviewers tab of the review queue (with a count of waiting applications); the rules are in `apps/accounts/approvals.py`:
- A maintainer sees the applications and reviewers that share a language they maintain.
- **Approve** approves the whole application, every language asked for. It also brings back someone declined or removed.
- **Decline** refuses an application; **Remove** takes an approved reviewer's access away straight away. Both ask first, and both can be undone by approving.
- Nobody can remove themselves or a maintainer. Making or removing maintainers (`can_decide`) stays in the admin under **Accounts › Reviewer profiles**, which also shows who made the last decision on the site.

---

## Website

The website started as the static design from the `translated-tafsirs/ui` repository (desktop and mobile Figma designs, merged into one responsive site with a breakpoint at 820px). It now lives in `frontend/` and is served by Django:

- `frontend/templates/frontend/base.html` holds the shared header, footer and icon sprite.
- `frontend/templates/frontend/pages/*.html` holds one body per page.
- `frontend/pages.py` lists each page's title, active nav item and extra CSS and JS. Add a page by adding a body and a line here.
- `frontend/static/frontend/` holds the CSS, JS and fonts.
- `api.js` is the API client, which sends the CSRF token on `POST`. `site.js` drives the signed-in header from `/api/v1/accounts/me`.
- **Language.** The header on the Read pages (Choose a surah, a surah's page and the reader) has a language menu (a globe button on phones); other pages don't show it. The choice is remembered in the browser, and the reading pages follow it. It lists languages readers can read, then **Arabic**: the scholar's original as the main text, in every tafsir.
- **Tafsir menu.** The reader lists only tafsirs that can be read in the chosen language. If none can, the reader and the surah page say "No tafsir is available in … yet" with a "Read in Arabic" button. The surah list and surah page say how many passages can be read in the language, and mark the others "Not available in … yet".
- **Arabic switch.** On the reader, it shows the scholar's Arabic beside a translation. Its setting is remembered across pages; in Arabic mode it rests.
- **Not found.** Any unknown address shows the designed 404 page with a 404 status (`frontend.views.not_found`, Django's `handler404`, so only with `DEBUG` off). Unknown `/api/…` addresses get a JSON 404.
- **Tafsir text is markdown.** `TT.markdown()` in `api.js` renders it safely: all HTML is escaped first. It is used on the reader and on the review, check and fix pages.
  - Every line is its own paragraph; the importer keeps one line break between paragraphs.
  - It handles `#` headings, `-` and `1.` lists, `>` quotes, `**bold**` and `*italic*`.
  - `[[note text]]` becomes a numbered footnote, listed under the passage and linked both ways. A note that runs over several lines keeps them as its own paragraphs.
- **The scholar's Arabic** is formatted from QUL's original HTML, which is saved at import and sent as `source_html` with each entry and translation. `TT.arabic()` keeps only safe tags: paragraphs, headings, bold, line breaks, and Quran quotes in the Quran font. Every attribute is dropped. `[[…]]` becomes numbered footnotes, even when a note runs over several paragraphs. Without HTML it falls back to the stored text.
- **Fonts** are served from `frontend/static/frontend/fonts/` (all SIL Open Font License, from Google Fonts), declared in `fonts.css`:
  - **Scheherazade New** for the ayat and for Quran quotes inside passages (`--font-quran`): it has every Quranic mark and places the pause marks correctly. **Amiri** stays for the scholar's commentary.
  - **Noto Serif SC / JP** come complete, in slices: a browser downloads only the slices for the characters a page shows.
  - The Arabic faces are declared last, with the space in their range, because Quranic pause marks are written on a space; a space from a Latin file can't carry a mark from an Arabic file.
- **Releases.** Readers only see a passage once a maintainer approves it, or releases its whole translation (one tafsir in one language) on `releases.html`, a tab on the review queue for maintainers. Staff can do the same in the admin under **Reviews › Translation releases** (actions "Release to readers" and "Withdraw from readers"). Releasing doesn't mark anything reviewed: unchecked passages still say "Not reviewed yet". Withdrawing hides all but the approved passages.
- **App icon.** `frontend/static/frontend/icons/app-icon.svg` is the square icon (the header's gold arches on the site's cream), with PNG exports `app-icon-1024.png` and `app-icon-512.png`. Quran Foundation's app listing takes it by URL (a square icon, at least 512 x 512): `https://<your-app>.up.railway.app/static/frontend/icons/app-icon-1024.png`, with the alt text "Translated Tafsirs: three gold arches on cream". Keep these file names: the URL is registered with Quran Foundation. To change the design, edit the SVG and export both PNGs at their exact sizes.
- **Blank passages** (the scholar wrote nothing on those ayahs) are listed on the surah page, and the pager stops on them. The reader shows the ayahs with a note that there is no commentary to translate.

| Page | Data |
|---|---|
| `surahs.html` | All surahs from `/quran/surahs` |
| `surah.html?n=` | The surah's passages, blank ones included, with the first ayah of each from the Content API |
| `read.html?s=&a=` | The passage covering an ayah. Ayahs and translation from the Content API; tafsir, its translation and review status from the database. Language and tafsir menus come from the server |
| `become-a-reviewer.html` | Languages from `/languages`; applies through `/accounts/reviewer/apply` |
| `ai-review.html`, `review-queue.html`, `change.html?id=`, `verify-passage.html?id=`, `raise-a-change.html` | The review workflow under `/reviews` |
| `suggest-a-fix.html` | Reviewers submit a fix as a report with new text. Other readers' suggestions are kept on their device (see [Known gaps](#known-gaps)) |
| `my-notes.html` | Notes, kept on the device by design |

---

## Project layout

```
config/                Settings, root URLs, API router, health and readiness
apps/
  accounts/            User model, Quran ID sign-in, reviewer profiles and languages
  quran/               Surah and Ayah models, QUL importer (import_qul command)
  tafsir/              Tafsir sources, entries and segments
  reviews/             Translations, revisions, decisions, reports, review workflow
                       and the public translations API
  content/             Languages (admin-managed) and the Quran Foundation Content API
                       client for ayah text and translations
frontend/              The website: page templates, CSS, JS and fonts
verification/          Framework-independent verification domain logic
                       (registry, verifier, tokenizer, storage, service)
qul_tafsir.py          Standalone QUL JSON parser, used by the importer
tafsirs/               QUL Tafsir source files
imlaei-script-ayah-by-ayah.json   QUL Quran source file
tests/                 Tests for the verification package
openapi.json           Snapshot of the API schema
```

Each Django app owns its models, API schemas (`schemas.py`), routers (`api.py`), admin, business logic (`services.py` / `workflow.py`) and tests.

The root scripts `main.py`, `demo_persistence.py`, `verification_demo.py` and `test_persistence_demo.py` are standalone demos of the verification package. They are not part of the web application.

---

## Testing

```bash
python manage.py check
python manage.py test
```

Tests run against a temporary PostgreSQL database that is created and destroyed automatically, so the database user needs `CREATEDB`. One test simulates a database outage, so a logged `OperationalError: Simulated database failure` traceback is expected.

---

## Known gaps

- **Reader suggestions and comments.**
  - Only reviewers can submit fixes, because the API has no endpoint for suggestions from ordinary readers. Readers' suggestions and "My suggestions" are kept in their browser.
  - Reviewer comments on a change are not supported. The change page shows reviewer reports instead.
- **Reviewer applications** send only the chosen languages. The wizard's Arabic question and short check are not stored.
- **User names** depend on Quran ID sharing them. If it grants only `openid`, or the profile has no name, the header shows "My account".
- **Translation segments.** Translations imported with `import_qul --language` use one segment per Tafsir passage. Splitting passages into smaller segments (`register_segments`) has no command or endpoint yet.
- **Not production-ready.** `ALLOWED_HOSTS` must be set per deployment, and HSTS and HTTPS redirect are not configured (see [Deployment](#deployment)).

---

## Contributing

- **Branches.** Develop each feature on its own branch.
- **Separation.**
  - Keep API schemas separate from database models.
  - Keep business logic out of HTTP endpoints.
- **Migrations.** Commit them together with the model changes.
- **Tests.** Add tests for new functionality, and make sure `python manage.py test` passes.
- **Secrets.** Never commit credentials or `.env` files.
- **Source content.** Never modify the original Quran and Tafsir source text.
- **Dependencies.** When you add one, pin it in `requirements.txt`.

---

## Deployment

### Railway

`railway.json` runs `collectstatic` and starts gunicorn. Railway itself sets `RAILWAY_PUBLIC_DOMAIN` and `RAILWAY_ENVIRONMENT`. From these, the settings:

- **Allow the address.** The Railway address is added to `ALLOWED_HOSTS`.
- **Trust it for POST requests.** `https://<that address>` is added to `CSRF_TRUSTED_ORIGINS`, so the website's POST requests pass the CSRF check.
- **Trust the proxy.** Railway's proxy handles HTTPS and passes each request on as plain HTTP. Its `X-Forwarded-Proto` header tells Django the request was HTTPS.

Without these settings, every POST from the site fails with `403 CSRF check Failed`.

Set on the Railway service:

- `SECRET_KEY` and the `DB_*` variables. `DEBUG` stays unset or `false`.
- `QURAN_ID_REDIRECT_URI=https://<your-app>.up.railway.app/auth/quran/callback/`, registered with Quran ID.
- The `QURAN_ID_*` and `QF_*` credentials.
- For a custom domain: add it to `ALLOWED_HOSTS`, and add `https://<domain>` to `CSRF_TRUSTED_ORIGINS`.

### Checklist

The current configuration is for local development. Before deploying:

- **Settings.**
  - Set `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` for your production domain. On Railway its own address is added automatically.
  - Set `DEBUG=false` and a strong `SECRET_KEY`.
- **Server and HTTPS.**
  - Run behind a production WSGI/ASGI server, such as gunicorn or uvicorn, with HTTPS.
  - Configure `SECURE_HSTS_SECONDS` and `SECURE_SSL_REDIRECT`.
  - Check with `python manage.py check --deploy`.
- **Quran ID.** Register the production redirect URI with Quran ID and set the `QURAN_ID_*` variables.
- **Static files.** Run `python manage.py collectstatic` and serve `STATIC_ROOT` from the web server, or add WhiteNoise. Django serves static files itself only when `DEBUG=true`.
- **Caching.** Content API responses use Django's cache, which is in-memory per process by default. Configure a shared cache, such as Redis or the database cache, for several workers.
- **Operations.** Set up database backups and restrict admin access.
