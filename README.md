# RecoverGrid — Enterprise AI-Assisted Lost & Found Platform

## 1. Project Overview
RecoverGrid is a multi-organization, AI-assisted Lost & Found platform built for universities, colleges, corporate offices, airports, railway stations, shopping malls, public venues, and event organizers. It combines pretrained multimodal AI inference (CLIP, YOLO, Sentence Transformers) orchestrated through LangGraph and Celery with strict multi-tenant organization isolation and human-verified claim & recovery workflows.

## 2. Features
- **Multi-Organization Isolation**: Strict tenant scoping for reports, images, vectors, matches, claims, users, recoveries, and audit logs.
- **Role-Based Access Control**: `SUPER_ADMIN`, `ORGANIZATION_ADMIN`, `STAFF`, and `USER` roles enforced server-side.
- **Lost & Found Intake**: Multi-image uploads with EXIF stripping, magic-byte validation, public-safe descriptions, and Found-report private verification attributes.
- **Multimodal AI Matching**:
  - Visual similarity via `openai/clip-vit-base-patch32` (`512-d` normalized vectors in `pgvector`)
  - Broad object detection metadata via Ultralytics YOLO (`yolo11n.pt`)
  - Semantic text understanding via `sentence-transformers/all-MiniLM-L6-v2` (`384-d` normalized vectors in `pgvector`)
  - Explainable `0–100` weighted scoring (Image 40%, Text 25%, Location 15%, Category 10%, Date 10%)
- **Human-Verified Claims & Handovers**: Private ownership proof uploads, admin review (`Approve`, `Reject` with mandatory reason, `Request More Info`), handover tracking, and immutable audit logs.
- **Real-Time AI Workflow Monitoring**: Live view of LangGraph/Celery execution runs, node durations, model versions, and errors.

## 3. Technology Stack
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, shadcn/ui primitives, Lucide React, React Router, TanStack Query, React Hook Form, Zod.
- **Backend**: Python 3.12+ (verified on 3.14.4 locally and 3.12 in Docker), FastAPI, Pydantic v2, SQLAlchemy 2, Alembic.
- **Database**: PostgreSQL 16 + `pgvector`.
- **Queue & Workers**: Redis 7 + Celery 5.
- **Storage**: S3-compatible object storage (`boto3`) for production + Local filesystem adapter with expiring HMAC signed URLs for development.
- **AI & Orchestration**: PyTorch (CUDA/CPU), Hugging Face Transformers, Sentence Transformers, Ultralytics YOLO, LangGraph.

## 4. Architecture
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for full Mermaid system, ERD, API, data-flow, claim-verification, RBAC, and deployment diagrams.

## 5. Imported AI Models & Their Purposes
- **CLIP (`openai/clip-vit-base-patch32`)**: Generates normalized 512-d visual embeddings from uploaded item photos; handles multiple photos per report and rejects blank/unusable images cleanly.
- **YOLO (`yolo11n.pt`)**: Extracts supported COCO object class labels and confidence scores to enrich visual metadata. Unrecognized items gracefully continue via CLIP and text matching.
- **Sentence Transformers (`sentence-transformers/all-MiniLM-L6-v2`)**: Generates normalized 384-d semantic text embeddings over public-safe item fields so paraphrased descriptions match accurately.
- **Optional Captioning (`Salesforce/blip-image-captioning-base`)**: Disabled by default (`ENABLE_IMAGE_CAPTIONING=false`) to preserve GPU VRAM headroom (`4 GB` GPUs).

## 6. Agent Workflow
LangGraph (`app/agents/graph.py`) orchestrates:
`intake` -> (`image_analysis` if photos exist) -> `text_analysis` -> `candidate_retrieval` -> `match_evaluation` -> `notification` -> `audit`.
Every node writes structured `AgentEvent` telemetry to PostgreSQL. A deterministic service fallback runs automatically if LangGraph invocation fails.

## 7. Folder Structure
- `backend/app/ai/` — Runtime device check, CLIP, YOLO, SentenceTransformer, optional BLIP, similarity & scoring.
- `backend/app/agents/` — LangGraph state, graph definition, and workflow nodes.
- `backend/app/api/v1/` — Versioned FastAPI REST routers.
- `backend/app/models/` & `backend/alembic/` — SQLAlchemy 2 models and database migrations.
- `backend/app/services/` — Storage, reports, location, notifications, and audit logging.
- `backend/app/workers/` — Celery application and idempotent background tasks.
- `frontend/src/` — React + TypeScript SaaS application.

## 8. Prerequisites
- Python `3.12+` (verified locally on `3.14.4`, Docker `3.12-slim`)
- Node.js `22+` and `npm`
- Docker & Docker Compose (for PostgreSQL + `pgvector` and Redis)
- Optional: NVIDIA GPU + compatible CUDA driver for accelerated PyTorch inference

## 9. Python Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
# Install CUDA PyTorch first if using an NVIDIA GPU (or omit --index-url for CPU):
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu130
pip install -e ".[dev]"
```

## 10. Node Setup
```powershell
cd frontend
npm install
```

## 11. Environment Configuration
Copy `.env.example` to `.env` at the repository root and set a secure `JWT_SECRET`, database credentials, storage provider (`local` or `s3`), and `AI_DEVICE` (`auto`, `cuda`, or `cpu`).

## 12. PostgreSQL Setup
Start PostgreSQL (`pgvector/pgvector:pg16`) and verify the `vector` extension:
```powershell
docker compose up -d postgres
```
Note: `docker-compose.yml` maps PostgreSQL to `127.0.0.1:5433` by default (`POSTGRES_HOST_PORT`) to avoid conflicting with any local Postgres on port `5432`.

## 13. Redis Setup
```powershell
docker compose up -d redis
```

## 14. Database Migration & Initial Seed
```powershell
cd backend
..\backend\.venv\Scripts\python.exe -m alembic upgrade head
..\backend\.venv\Scripts\python.exe -m app.scripts.seed
```

## 15. AI Model Download
Pretrained models (`openai/clip-vit-base-patch32`, `sentence-transformers/all-MiniLM-L6-v2`, `yolo11n.pt`) download automatically into `MODEL_CACHE_DIR` on first worker startup or can be pre-warmed via:
```powershell
cd backend
.\.venv\Scripts\python.exe -c "from app.ai.runtime import model_registry; model_registry.initialize(fail_fast=True); print(model_registry.get_status())"
```

## 16. Backend Startup
```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
```
API docs: `http://localhost:8000/api/v1/docs`

## 17. Celery Worker Startup
On Windows (native dev):
```powershell
cd backend
.\.venv\Scripts\celery.exe -A app.workers.celery_app:celery_app worker --loglevel=INFO --pool=solo
```
On Linux / Docker (GPU-safe single worker process):
```bash
celery -A app.workers.celery_app:celery_app worker --loglevel=INFO --concurrency=1
```

## 18. Frontend Startup
```powershell
cd frontend
npm run dev
```
Open `http://localhost:5173`.

## 19. Testing Instructions
```powershell
# Backend unit tests
cd backend
.\.venv\Scripts\pytest.exe tests/test_unit_scoring_and_security.py

# Backend real AI + PostgreSQL + pgvector end-to-end acceptance tests
.\.venv\Scripts\pytest.exe tests/test_ai_integration.py tests/test_e2e_workflows.py

# Frontend tests & build
cd ../frontend
npm test
npm run build
```

## 20. Docker Instructions
Build and launch the full containerized stack (Postgres + pgvector, Redis, FastAPI, Celery worker, Nginx frontend):
```powershell
docker compose --profile app up -d --build
```
Include MinIO S3-compatible local storage with `--profile s3`.

## 21. Deployment Instructions
1. Provision managed PostgreSQL 16+ with `pgvector` enabled and managed Redis (not exposed publicly).
2. Provision an S3-compatible bucket (`STORAGE_PROVIDER=s3`) and set `STORAGE_BUCKET`, `STORAGE_ENDPOINT`, `STORAGE_ACCESS_KEY`, `STORAGE_SECRET_KEY`.
3. Deploy the backend Docker image with `TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu` for CPU nodes, or CUDA wheel index on GPU worker nodes (`--concurrency=1` per GPU).
4. Run `alembic upgrade head` during deployment before rolling API/worker replicas.

## 22. Security Considerations
- Argon2 password hashing (`pwdlib`), rotating refresh tokens, JWT access tokens, and rate limiting on `/auth/*`.
- Strict backend `organization_id` scoping; `ORGANIZATION_ADMIN` cannot assign `SUPER_ADMIN`.
- Uploaded images validated by magic bytes (`filetype`), re-encoded via Pillow to strip EXIF GPS tags, and stored with UUID keys outside PostgreSQL.
- Claim evidence is stored under private prefixes and logged in `audit_logs` upon admin access.

## 23. Known Limitations
- Pretrained CLIP and YOLO models identify broad visual characteristics and COCO object classes; they cannot reliably read micro-serial numbers or internal engravings—human claim verification remains mandatory.
- On 4 GB VRAM GPUs, `ENABLE_IMAGE_CAPTIONING` defaults to `false` and Celery workers should run with `--concurrency=1` to avoid CUDA out-of-memory errors.
- Email notifications require explicit `SMTP_HOST` and `SMTP_FROM_EMAIL` configuration; without SMTP configured, notifications remain in-app/database-backed.
