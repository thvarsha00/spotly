# AI Prompts & Engineering Log

This log records prompts and architectural instructions used during the development of Spotly for the Snovasys Fresher Hiring Challenge 2026.

---

### Date: 2026-11-27

#### Phase 0: Project Foundation
- **Objective:** Establish the foundational directory structure, configuration templates, version control, and a minimal verifiable FastAPI application.
- **Prompt Summary:** Initialized repository skeleton with standard `.gitignore`, `.env.example`, `docker-compose.yml`, empty `seed_data.json`, minimal `requirements.txt`, and verified `/health` endpoint.
- **Decisions & Notes:**
  - Standardized on PostgreSQL as the sole database.
  - Setup virtual environment in `backend/.venv`.
  - Used `httpx` for API client testing and pinned minimal required dependencies.
