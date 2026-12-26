# Project Management Dashboard

A full-stack project management application: a Django REST API with WebSocket updates, and a React + TypeScript single-page app.

## Features

### Projects
- Create, read, update and soft-delete projects, with restore
- Pagination, sorting and filtering (status, health, owner, tags)
- Status (active, on hold, completed, archived) and health (healthy, at risk, critical)
- Optimistic concurrency control with ETags (a stale update gets 409)
- Bulk status and tag updates in one transaction
- Changelog and activity history for every project

### Teams and milestones
- Team roster with roles and capacity
- Milestones with due dates and progress
- Access rules: the owner and team members see a project; other users get 404, so a project's existence is not revealed. Members without the needed permission get 403.

### Tasks and comments
- Tasks with status, priority, assignee, milestone and subtasks
- Threaded comments on projects; only the author can edit, the author or an admin can delete

### Search
- Search and autocomplete over project titles, descriptions, owner and tags, through django-haystack
- Status, health and owner filters, facet counts and pagination; access rules are applied in the database, so users only find projects they can see
- The default configuration uses haystack's simple backend, which matches text with database queries. The Elasticsearch settings do not work yet (see [Known limitations](#known-limitations))

### Real-time updates
- WebSocket endpoint `ws/notifications/` (Django Channels, JWT in the query string)
- Clients subscribe to a project and receive project, milestone, task and team changes; the server checks project access before subscribing

## Technology

| Area | Used |
|------|------|
| Backend | Python 3.12, Django 5.2, Django REST Framework 3.16, Simple JWT, Channels 4.3 with Redis, Daphne |
| Frontend | React 19, TypeScript 5.7, Vite 7, TanStack Query 5, Zustand 5, Axios, Tailwind CSS 4 |
| Data | PostgreSQL (SQLite for quick local tests), Redis (cache and channel layer) |
| Tests | pytest, pytest-django, pytest-asyncio; Vitest and Testing Library |
| Delivery | Docker (multi-stage, non-root images), Docker Compose, Kubernetes manifests, GitHub Actions |

Exact versions are pinned in `backend/requirements.txt` and `frontend/package.json`.

## Project structure

```
backend/              Django project
  config/             settings, URLs, ASGI
  projects/           projects, teams, milestones, tasks, comments, search
  core/               auth views, health check, notifications WebSocket consumer
  websocket_service/  broadcast helpers (its own consumers are not routed yet)
frontend/             React SPA
deployment/
  docker/             Dockerfiles (production and development)
  k8s/                Kubernetes manifests (secret.yaml is a template)
packages/             reusable packages: search-components, ui-components (npm), search-utils (PyPI)
ci-cd/jenkins/        Jenkins pipeline (GitHub Actions is the main CI)
docs/                 guides and API notes
future-architecture/  ideas only, not implemented (see below)
```

## Quick start

### Docker Compose (development, hot reload)

```bash
docker compose -f docker-compose.dev.yml up
# Frontend: http://localhost:5173
# Backend:  http://localhost:8000/api/
```

### Docker Compose (production images)

```bash
cp .env.production.example .env      # then set a real SECRET_KEY and passwords
docker compose up --build
# Frontend: http://localhost:3000
# Backend:  http://localhost:8000/api/   (health: /api/health/)
```

The backend refuses to start with `DEBUG=False` unless `SECRET_KEY` is set to a real value. Generate one with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

### Manual setup

```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
DEBUG=True python manage.py migrate
DEBUG=True python manage.py runserver 0.0.0.0:8000
```

```bash
cd frontend
npm ci
npm run dev
```

### Kubernetes

See [docs/DOCKER_DESKTOP_DEPLOYMENT.md](docs/DOCKER_DESKTOP_DEPLOYMENT.md). Create the secrets with `kubectl create secret` as shown in `deployment/k8s/secret.yaml`; do not apply that file with real values in it.

## Running the tests

```bash
# Backend, against SQLite
cd backend && TESTING=true DEBUG=True pytest

# Frontend
cd frontend && npm test -- --run
```

CI runs the backend suite on PostgreSQL with `DEBUG=False`, and the frontend tests, lint and build. A failing test fails the build.

Current counts: 245 backend tests and 579 frontend tests, all passing.

## Known limitations

- **Elasticsearch:** `HAYSTACK_BACKEND=elasticsearch` selects haystack's Elasticsearch 1.x engine, which does not load with the pinned `elasticsearch` 9.x client. Search therefore runs on the simple backend.
- **Comment WebSocket:** the frontend hook `useCommentWebSocket` connects to `ws/comments/<id>/`, but no such route exists yet; comments update when the list is refetched.
- **Type check:** `tsc --noEmit` reports 19 errors in the frontend (the Vite build does not type-check, so the build succeeds).
- No API documentation endpoint is served (the `/api/docs/` route is disabled).
- Celery is configured but no background tasks are defined.

## Future architecture (not implemented)

`future-architecture/` holds design notes and ideas for a larger system (microservices, AWS, Terraform). None of it is implemented or used by this application.

## Documentation

- [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md), [docs/DEVELOPMENT_GUIDE.md](docs/DEVELOPMENT_GUIDE.md)
- [docs/API_GUIDE.md](docs/API_GUIDE.md), [docs/COMMENTS_API.md](docs/COMMENTS_API.md), [docs/WEBSOCKET_GUIDE.md](docs/WEBSOCKET_GUIDE.md)
- [docs/SEARCH_GUIDE.md](docs/SEARCH_GUIDE.md), [docs/PACKAGES.md](docs/PACKAGES.md)
- [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md)
- [SECURITY.md](SECURITY.md)

## License

MIT
