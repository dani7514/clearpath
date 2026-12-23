# Deploying ClearPath

ClearPath is three pieces:

| Piece | Image | Port | Notes |
|---|---|---|---|
| Database | any PostgreSQL 15+ | 5432 | pgvector is optional (not used yet) |
| API | `backend/Dockerfile`, build context = repository root | `$PORT` or 8000 | loads the tariff on first start |
| Web app | `frontend/Dockerfile`, build context = `frontend/` | 3000 | the API URL is built in |

## Render (the public demo)

[render.yaml](../render.yaml) describes everything: a free PostgreSQL database and two free web services in
Frankfurt, the API in demo mode with Gemini.

1. Sign in at [render.com](https://render.com) with GitHub and allow access to the `clearpath` repository.
2. **New → Blueprint**, pick the repository; Render reads `render.yaml`.
3. When asked for `GEMINI_API_KEY`, paste the key (it is stored by Render, never in the repo). Apply.
4. Wait for the three resources to go live (the first build takes several minutes), then check
   `https://clearpath-et-api.onrender.com/health` and open `https://clearpath-et-web.onrender.com`.
5. If Render had to rename a service because its name was taken, set `NEXT_PUBLIC_API_URL` on the web service
   and `CORS_ORIGINS` on the API to the real URLs, then redeploy the web service.

Every push to `main` redeploys. Limits of the free plan: services sleep after 15 minutes idle (about a minute to
wake), uploaded files are lost when a service restarts (no disk on free services; the results stay in the
database), and the free database expires 30 days after creation unless upgraded.

## API settings (environment variables)

| Variable | Example | Notes |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://user:pass@host:5432/clearpath` | note the `+psycopg` driver part |
| `EXTRACTION_PROVIDER` | `gemini` or `claude` | |
| `GEMINI_API_KEY` | secret | for `gemini` |
| `ANTHROPIC_API_KEY` | secret | for `claude` |
| `DEMO_MODE` | `true` | **required with the Gemini free tier**: only the fictional samples are accepted |
| `CORS_ORIGINS` | `["https://clearpath-web.example.com"]` | the web app's public URL, as a JSON list |
| `UPLOAD_DIR` | `/app/uploads` | put a persistent disk here, or uploads are lost on restart |

Set secrets in the host's secret settings, never in the repository.

**Why demo mode:** Google may use data sent to the Gemini free tier to improve its products, so a public
deployment on the free tier must not receive real invoices. With `DEMO_MODE=true` the API accepts only files that
are byte-identical to `data/samples/*.pdf`, and replays the saved AI results when a sample is uploaded again
(fast, and no rate limits during a demo). For real invoices, use `EXTRACTION_PROVIDER=claude` with
`DEMO_MODE=false` and put a login in front of the app first.

## Web app build argument

| Argument | Example |
|---|---|
| `NEXT_PUBLIC_API_URL` | `https://clearpath-api.example.com` |

It is compiled into the browser code, so rebuild the web app when the API URL changes.

## Exchange rates

The image ships the rates fetched last (`data/reference/exchange_rates/`). Refresh them before a demo:

```bash
cd backend && python scripts/fetch_reference_data.py && cd .. && git commit -am "Refresh exchange rates"
```

then redeploy; the API reloads reference data only into an empty database, so on an existing one run
`python scripts/load_reference_data.py` inside the API container.

## Check a deployment

```bash
curl https://<api>/health            # {"status":"ok","demo_mode":true}
curl "https://<api>/tariff/search?q=coffee&limit=1"
```

Then open the web app, click the Electronics sample and follow [demo.md](demo.md).
