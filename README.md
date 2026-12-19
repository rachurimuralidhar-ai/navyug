# Merge Empire

A browser-based Idle Tycoon + Merge + Multiplayer game built with:
- **Frontend**: Phaser 3, HTML5, CSS3, JavaScript
- **Backend**: FastAPI, PostgreSQL, Redis, WebSockets
- **Database**: SQLAlchemy 2.x migrations (Alembic)
- **Container**: Docker + docker-compose

## Quick Start (Local Development)

1. **Clone & install**
   ```bash
   git clone https://github.com/yourusername/merge-empire.git
   cd merge-empire
   ```

2. **Backend**
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env   # fill in real values
   # Start PostgreSQL + Redis (docker-compose up -d)
   alembic upgrade head    # run migrations
   uvicorn app:create_app --factory --host 0.0.0.0 --port 8000
   ```

3. **Frontend**
   ```bash
   cd ../frontend
   # Serve static files (e.g. npx serve . or python -m http.server 3000)
   # Open http://localhost:3000
   ```

4. **First login**
   Register a new account via `POST /auth/register` or use the UI registration screen.
   Then play! Buildings produce gold over time; merge same-type+level buildings to level up.

## Development

See `docs/` for detailed architecture, schema, gameplay rules, milestones, and API reference.

```
docs/
├─ architecture.md
├─ database-schema.md
├─ gameplay-rules.md
├─ milestones.md
└─ api-docs.md  (generated during review)
```

## Scripts

- `make backend-test` — run pytest suite
- `make frontend-lint` — basic lint check
- `make docker-up` — start PostgreSQL + Redis
- `make docker-down` — stop containers

## Roadmap

See `docs/milestones.md` for the 10 small, testable milestones.

## Security

- All secrets in `.env` (gitignored)
- Rate limiting on auth routes
- Server-authoritative economy (client never sends balances/scores)
- HTTPS enforced in production (Caddy/Nginx reverse proxy)
- Database backups daily + WAL archiving

## License

MIT (or your preferred license)