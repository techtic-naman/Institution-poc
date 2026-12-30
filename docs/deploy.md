# Deploying a POC

- On the server set `APP_ENV=production`, `DATABASE_URL`, `OPENAI_API_KEY`, `DEMO_PASSWORD`, `SESSION_SECRET`, `CORS_ORIGINS` and any other secrets as
  environment variables (for example a systemd `EnvironmentFile` or the hosting panel). Never in git.
  Write `CORS_ORIGINS` as a JSON list, for example `["https://demo.example.com"]`. The app does not start otherwise.
  With `APP_ENV` staging or production, the app refuses to start if `DATABASE_URL` is missing or SQLite.
- The server database is created once by whoever owns the server. `make db-create` and `make db-reset` are
  local-only and refuse to run elsewhere.
- Backend: `uvicorn` (or `gunicorn` with uvicorn workers) behind a reverse proxy.
  Frontend: serve the `npm run build` output (`frontend/dist`) and set `VITE_API_URL` at build time.
- The app creates or updates its tables when it starts, using the migrations in `backend/migrations/versions`. To do this
  as a separate step, run `make db-migrate` first. Back up the database before an update.
