# Lost & Found AI Platform — System Architecture & Integration Blueprint (Part 1)

> **Status**: Architecture & Verification Phase (Part 1)  
> **Workspace**: `c:\projects\Lost-and-Found` (greenfield; no prior application source files present)  
> **Hardware & Runtime Verified**: Windows 11, Python `3.14.4`, Node.js `v22.16.0` / npm `11.4.2`, NVIDIA GeForce RTX 3050 (`4096 MiB` VRAM, Driver `610.91`, CUDA UMD `13.3`), Docker `29.1.3` / `docker-compose`.

---

## 1. Architecture Summary

This platform is a multi-tenant (multi-organization), AI-assisted Lost & Found system built for universities, corporate offices, airports, railway stations, shopping malls, and public event venues.

Key architectural principles:
1. **Strict Multi-Organization Isolation**: Every tenant-owned record (`users`, `reports`, `report_images`, `matches`, `claims`, `notifications`, `recoveries`, `agent_runs`) carries `organization_id` and is filtered server-side via JWT claims and SQLAlchemy repository guards.
2. **Real Pretrained AI Inference (No Simulated Scores)**:
   - **Visual Embeddings**: `openai/clip-vit-base-patch32` (`transformers` + `torch` + `PIL`) producing 512-d L2-normalized embeddings stored in `pgvector`.
   - **Object Detection**: `ultralytics` (`yolo11n.pt`) extracting supported COCO classes and bounding-box metadata. Unrecognized personal items do **not** fail matching; workflows seamlessly proceed with CLIP and text embeddings.
   - **Semantic Text Embeddings**: `sentence-transformers/all-MiniLM-L6-v2` producing 384-d L2-normalized embeddings over public-safe report fields stored in `pgvector`.
   - **Optional Image Captioning**: `Salesforce/blip-image-captioning-base`, disabled by default (`ENABLE_IMAGE_CAPTIONING=false`) for 4 GB VRAM safety and strictly non-blocking.
3. **Workflow Orchestration with LangGraph**: A centralized `StateGraph` coordinates report intake, vision analysis, text analysis, candidate retrieval, deterministic weighted scoring, notification dispatch, and audit logging. A clean service-runner fallback uses the same node contracts if LangGraph is bypassed.
4. **Human-in-the-Loop Ownership Decisions**: AI produces explainable ranking signals (`0–100`), never ownership rulings. Found reports separate `description` (public-safe) from `private_verification_description` (admin-only), and claims store private ownership evidence separately from public report media.
5. **Asynchronous Reliability**: FastAPI handles validation, persistence, and storage uploads immediately, then enqueues idempotent Celery tasks backed by Redis. AI models load once at worker startup (`worker_process_init`), never per HTTP request.

---

## 2. System Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Frontend (React + TypeScript + Vite + Tailwind + shadcn/ui)"]
        UI_Auth["Auth & Org Selection"]
        UI_Report["Lost / Found Report Intake"]
        UI_Match["Match Explorer & Explanations"]
        UI_Claim["Private Claim & Recovery Tracker"]
        UI_Admin["Org Admin & Staff Console"]
    end

    subgraph Edge["API Layer (FastAPI + Pydantic v2)"]
        AuthMW["JWT Auth + RBAC + Org Scope Guard"]
        API_Reports["Reports & Media Endpoints"]
        API_Matches["Matches Endpoint"]
        API_Claims["Claims & Recovery Endpoints"]
        API_Admin["Admin & Audit Endpoints"]
        API_Health["Health & Worker Status"]
    end

    subgraph Storage["Object Storage (Pluggable Adapter)"]
        S3_Public["Public-Safe Report Images\n(Signed URL / Auth Proxy)"]
        S3_Private["Private Claim Evidence\n(Strict Admin/Claimant Signed URL)"]
    end

    subgraph Async["Background Processing"]
        Redis["Redis\n(Celery Broker + Result Backend + Idempotency Locks)"]
        Celery["Celery Worker\n(Singleton Models Loaded at Startup)"]
        LangGraph["LangGraph StateGraph Orchestrator"]
    end

    subgraph AI["Pretrained AI Services (PyTorch CUDA / CPU Fallback)"]
        CLIP["CLIP ViT-B/32\n(512-d Image Embeddings)"]
        YOLO["Ultralytics YOLO11n\n(Object Metadata)"]
        MiniLM["MiniLM-L6-v2\n(384-d Text Embeddings)"]
        BLIP["Optional BLIP Captioner\n(Off by default)"]
    end

    subgraph Data["PostgreSQL 16 + pgvector"]
        PG_Core["Relational Tables\n(Orgs, Users, Reports, Matches, Claims, Recoveries)"]
        PG_Vec["pgvector Indexes\n(image_embedding, text_embedding)"]
        PG_Audit["Audit Tables\n(AgentRuns, AgentEvents)"]
    end

    Client -->|HTTPS + Bearer JWT| AuthMW
    AuthMW --> API_Reports & API_Matches & API_Claims & API_Admin
    API_Reports -->|Validated MIME/Magic Bytes| S3_Public
    API_Claims -->|Private Evidence Upload| S3_Private
    API_Reports -->|Persist Report + Enqueue Task| PG_Core
    API_Reports -->|Enqueue workflow_id| Redis
    Redis --> Celery
    Celery --> LangGraph
    LangGraph --> CLIP & YOLO & MiniLM & BLIP
    LangGraph -->|Read/Write Vectors & Matches| PG_Vec
    LangGraph -->|Save Matches & Notifications| PG_Core
    LangGraph -->|Log Node Events| PG_Audit
    LangGraph -->|Fetch Image Bytes| S3_Public
```

---

## 3. Agent Workflow Diagram (LangGraph)

The LangGraph `StateGraph` orchestrates two deterministic-plus-AI workflows sharing common audit and notification nodes.

```mermaid
stateDiagram-v2
    [*] --> Intake: Celery triggers workflow_id

    state "Workflow A/B: Report Matching Graph" as ReportGraph {
        Intake --> ImageAnalysis: Has uploaded images
        Intake --> TextAnalysis: No images (text-only fallback)
        ImageAnalysis --> TextAnalysis: CLIP embeddings + YOLO metadata (+ optional caption)
        TextAnalysis --> CandidateRetrieval: MiniLM-L6-v2 embedding saved to pgvector
        CandidateRetrieval --> MatchEvaluation: Opposite report_type + same org + filters + top-K ANN
        MatchEvaluation --> NotificationDispatch: Weighted 0-100 scoring + tiering + explanations
        NotificationDispatch --> AuditFinalize: Notify reporter on matches >= threshold
        AuditFinalize --> [*]
    }

    state "Workflow D: Claim Verification & Recovery Graph" as ClaimGraph {
        ClaimIntake --> EvidenceValidation: Verify private evidence keys & org scope
        EvidenceValidation --> AdminAssignment: Route to Org Admin / Staff queue
        AdminAssignment --> HumanDecision: Wait for human review (Approve / Reject / More Info)
        HumanDecision --> ClaimNotify: Notify claimant
        ClaimNotify --> RecoveryUpdate: If Approved -> create/update Recovery record
        RecoveryUpdate --> ClaimAudit: Persist AgentEvent audit trail
        ClaimAudit --> [*]
    }
```

### Node Responsibilities & Pydantic Boundaries

| Node | Input / Output Schema | Deterministic vs AI | Failure Behavior |
| :--- | :--- | :--- | :--- |
| `intake.py` | `IntakeResult` | Deterministic (DB load, idempotency check, `AgentRun` start) | Aborts if report deleted or org invalid |
| `image_analysis.py` | `ImageAnalysisResult` | **AI**: CLIP (`512-d`), YOLO (`object_metadata`), optional BLIP | Per-image error isolation; invalid/empty image marked `FAILED`, others continue |
| `text_analysis.py` | `TextAnalysisResult` | **AI**: `all-MiniLM-L6-v2` (`384-d` over public-safe fields) | Marks `AgentRun` failed & sets `report.status = FAILED_AI` without faking vectors |
| `candidate_retrieval.py` | `CandidateBatch` | Deterministic SQL + `pgvector` cosine distance (`<=>`) | Returns empty list if no opposite-type candidates exist |
| `match_evaluation.py` | `ScoredMatchList` | Deterministic weighted math + reason builder | Never saves scores `< 50` (`THRESHOLD_WEAK_MATCH`) as primary matches |
| `notification.py` | `NotificationDispatchResult` | Deterministic DB notifications | Logs failure in `AgentEvents` without rolling back saved matches |
| `audit.py` | `AuditSummary` | Deterministic `AgentRun` / `AgentEvents` persistence | Scrubs PII, embeddings, and private attributes from `safe_metadata` |

---

## 4. Database Relationship Diagram (PostgreSQL + pgvector)

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ USERS : "employs / scopes"
    ORGANIZATIONS ||--o{ REPORTS : "owns"
    ORGANIZATIONS ||--o{ MATCHES : "scopes"
    ORGANIZATIONS ||--o{ CLAIMS : "scopes"
    ORGANIZATIONS ||--o{ NOTIFICATIONS : "scopes"
    ORGANIZATIONS ||--o{ RECOVERIES : "scopes"
    ORGANIZATIONS ||--o{ AGENT_RUNS : "scopes"

    USERS ||--o{ REPORTS : "submits"
    USERS ||--o{ CLAIMS : "claims"
    USERS ||--o{ CLAIMS : "reviews"
    USERS ||--o{ NOTIFICATIONS : "receives"
    USERS ||--o{ RECOVERIES : "confirms"

    REPORTS ||--o{ REPORT_IMAGES : "has"
    REPORTS ||--o| REPORT_TEXT_EMBEDDINGS : "has"
    REPORTS ||--o{ MATCHES : "lost_report"
    REPORTS ||--o{ MATCHES : "found_report"
    REPORTS ||--o{ RECOVERIES : "recovered_via"
    REPORTS ||--o{ AGENT_RUNS : "processed_by"

    MATCHES ||--o{ CLAIMS : "generates"
    CLAIMS ||--o| RECOVERIES : "fulfills"
    AGENT_RUNS ||--o{ AGENT_EVENTS : "logs"

    ORGANIZATIONS {
        uuid id PK
        string name
        string slug UK
        string organization_type
        string contact_email
        string status
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    USERS {
        uuid id PK
        uuid organization_id FK "NULL allowed only for SUPER_ADMIN"
        string name
        string email UK
        string password_hash
        string role "SUPER_ADMIN|ORGANIZATION_ADMIN|STAFF|USER"
        string status
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    REPORTS {
        uuid id PK
        string report_number UK
        uuid organization_id FK
        uuid user_id FK
        string report_type "LOST|FOUND"
        string item_name
        string category
        text description "Public-safe description"
        text private_verification_description "Found-report admin-only secret"
        string brand
        string color
        string location
        float latitude
        float longitude
        timestamptz event_datetime
        string status
        text processing_error
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    REPORT_IMAGES {
        uuid id PK
        uuid report_id FK
        uuid organization_id FK
        string storage_key
        string original_filename
        string mime_type
        bigint size_bytes
        string sha256_hash
        vector_512 image_embedding "pgvector(512)"
        string embedding_model_name
        string embedding_model_version
        jsonb object_metadata
        string processing_status
        timestamptz created_at
    }

    REPORT_TEXT_EMBEDDINGS {
        uuid id PK
        uuid report_id FK "UK"
        vector_384 embedding "pgvector(384)"
        string model_name
        string model_version
        timestamptz created_at
    }

    MATCHES {
        uuid id PK
        uuid organization_id FK
        uuid lost_report_id FK
        uuid found_report_id FK
        float image_score
        float text_score
        float location_score
        float category_score
        float date_score
        float final_score
        string confidence_tier "STRONG|POSSIBLE|WEAK"
        string match_status
        jsonb explanation
        timestamptz created_at
        timestamptz updated_at
    }

    CLAIMS {
        uuid id PK
        uuid organization_id FK
        uuid match_id FK
        uuid claimant_id FK
        jsonb private_evidence_reference
        text explanation
        string status
        uuid reviewed_by FK
        text reviewer_notes
        timestamptz reviewed_at
        timestamptz created_at
        timestamptz updated_at
    }

    NOTIFICATIONS {
        uuid id PK
        uuid user_id FK
        uuid organization_id FK
        string title
        text message
        string notification_type
        string related_entity_type
        uuid related_entity_id
        timestamptz read_at
        timestamptz created_at
    }

    RECOVERIES {
        uuid id PK
        uuid organization_id FK
        uuid report_id FK
        uuid claim_id FK "UK"
        string handover_status
        string handover_location
        timestamptz handover_datetime
        uuid confirmed_by FK
        timestamptz created_at
        timestamptz updated_at
    }

    AGENT_RUNS {
        uuid id PK
        string workflow_id UK
        uuid organization_id FK
        uuid report_id FK
        string workflow_status
        timestamptz started_at
        timestamptz completed_at
        text error_message
    }

    AGENT_EVENTS {
        uuid id PK
        uuid agent_run_id FK
        string node_name
        string event_type
        string execution_status
        int duration_ms
        jsonb safe_metadata
        timestamptz created_at
    }
```

### Key Constraints & Indexes
- **Vector Indexes**: HNSW indexes (`vector_cosine_ops`) on `report_images.image_embedding` (`512-d`) and `report_text_embeddings.embedding` (`384-d`).
- **Composite Org Indexes**: `(organization_id, report_type, status, event_datetime)` on `reports`; `(organization_id, final_score DESC)` on `matches`; `(organization_id, status)` on `claims`.
- **Integrity Guards**:
  - `UNIQUE (lost_report_id, found_report_id)` and `CHECK (lost_report_id <> found_report_id)` on `matches`.
  - `CHECK (role = 'SUPER_ADMIN' OR organization_id IS NOT NULL)` on `users`.
  - Embeddings are **never** serialized in Pydantic response schemas.

---

## 5. API Integration Diagram

```mermaid
sequenceDiagram
    participant FE as React Frontend (TanStack Query)
    participant API as FastAPI Router + Auth Guard
    participant Svc as Report / Claim Service
    participant Store as Storage Adapter (Local / S3)
    participant DB as PostgreSQL + pgvector
    participant Q as Redis / Celery

    FE->>API: POST /api/v1/auth/login
    API-->>FE: JWT Access Token (sub, role, organization_id)

    FE->>API: POST /api/v1/reports (multipart: fields + photos)
    API->>API: Validate JWT, Org Scope, MIME/Magic Bytes, Size
    API->>Store: Put photos under org/{org_id}/reports/{report_id}/
    API->>Svc: Create Report + ReportImages (status=PROCESSING)
    Svc->>DB: INSERT reports, report_images
    Svc->>Q: Enqueue process_report_workflow(report_id, workflow_id)
    API-->>FE: 201 Created {report_id, status: "PROCESSING"}

    loop Background Polling / Refresh
        FE->>API: GET /api/v1/reports/{id}/matches
        API->>DB: Query matches scoped by user.organization_id
        API-->>FE: Ranked matches (public-safe fields + reasons only)
    end
```

### Core REST API Surface (`/api/v1`)
- **Auth & Organizations**: `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `GET /organizations` (public active directory for signup), `POST /organizations` (`SUPER_ADMIN`), `PATCH /organizations/{id}` (`SUPER_ADMIN`).
- **Reports & Media**: `POST /reports`, `GET /reports`, `GET /reports/{id}`, `PATCH /reports/{id}`, `DELETE /reports/{id}`, `GET /reports/{id}/images/{image_id}/url` (expiring signed URL / org-verified stream).
- **Matches**: `GET /reports/{id}/matches`, `GET /matches`, `POST /matches/{id}/dismiss`, `POST /reports/{id}/reprocess` (`ORGANIZATION_ADMIN` / `STAFF`).
- **Claims & Recoveries**: `POST /claims` (with private evidence upload), `GET /claims`, `GET /claims/{id}`, `POST /claims/{id}/review` (`ORGANIZATION_ADMIN` / `STAFF`), `POST /claims/{id}/evidence`, `POST /recoveries` (`ORGANIZATION_ADMIN` / `STAFF`).
- **Notifications & Admin**: `GET /notifications`, `PATCH /notifications/{id}/read`, `GET /admin/users`, `PATCH /admin/users/{id}/role`, `GET /admin/agent-runs`, `GET /health`.

---

## 6. Data Flow: Report Submission to Match Generation

```mermaid
flowchart LR
    A["1. User submits Lost or Found report + images"] --> B["2. FastAPI validates JWT, org_id, Pydantic fields, magic-byte MIME & size"]
    B --> C["3. Store images in Storage (public-safe prefix); save Report & ReportImages in PostgreSQL"]
    C --> D["4. Enqueue Celery task with deterministic idempotency key"]
    D --> E["5. LangGraph Intake creates AgentRun record"]
    E --> F["6. ImageAnalysis: CLIP 512-d vectors + YOLO metadata (per-image resilient)"]
    F --> G["7. TextAnalysis: MiniLM-L6-v2 384-d vector on public-safe text"]
    G --> H["8. Save normalized vectors to pgvector"]
    H --> I["9. CandidateRetrieval: Opposite type + same org + compatible category + time window + ANN top-K"]
    I --> J["10. MatchEvaluation: Weighted score = 0.40*img + 0.25*txt + 0.15*loc + 0.10*cat + 0.10*date"]
    J --> K{"final_score >= 50?"}
    K -- Yes --> L["11. Upsert Match + human-readable reasons + tier (Strong/Possible/Weak)"]
    K -- No --> M["Discard as primary match"]
    L --> N["12. Notification node alerts affected user(s) + Audit node finishes AgentRun"]
```

### Deterministic Scoring Formula
Each component is normalized to `[0.0, 100.0]`:
- **Image Similarity (`40%`)**: Maximum pairwise cosine similarity across `(lost_image_i, found_image_j)` mapped from `[0, 1]` to `[0, 100]`. If either report has no valid image embeddings, weights re-normalize cleanly across available signals (or image score = `0` with explicit reason `"No comparable visual data"`—configurable, and explicitly surfaced in `explanation`).
- **Text Similarity (`25%`)**: Cosine similarity between `all-MiniLM-L6-v2` embeddings of public-safe text (`item_name`, `category`, `brand`, `color`, `description`), scaled `[0, 100]`.
- **Location Compatibility (`15%`)**: Haversine distance score if both `latitude`/`longitude` exist (100 within 100m, decaying smoothly over configurable radius), else normalized token/fuzzy location-string similarity.
- **Category Compatibility (`10%`)**: `100` for exact category match, `50` for compatible parent group (e.g., `Wallet` / `Purse` / `Accessories`), `0` otherwise.
- **Date Compatibility (`10%`)**: Chronological plausibility (`found.event_datetime >= lost.event_datetime - tolerance`) + proximity decay within `CANDIDATE_TIME_WINDOW_DAYS`.

Confidence tiers: `85–100` (`STRONG`), `70–84.99` (`POSSIBLE`), `50–69.99` (`WEAK`), `< 50` (not stored as primary match).

---

## 7. Claim Verification Flow

```mermaid
flowchart TD
    U1["1. Claimant reviews public-safe Match Card"] --> U2["2. Submits Claim + Private Evidence Files + Ownership Explanation"]
    U2 --> S1["3. Backend validates org match & stores evidence in PRIVATE storage prefix"]
    S1 --> S2["4. Claim saved (status=SUBMITTED) & Org Admins notified"]
    S2 --> A1["5. Org Admin / Staff opens Claim Review Queue"]
    A1 --> A2["6. Compares Claimant Private Evidence vs Found Report Private Verification Description"]
    A2 --> D{"7. Human Admin Decision"}
    D -- "Request More Info" --> R1["Status = MORE_INFO_REQUESTED; Claimant notified"]
    R1 --> U2
    D -- "Reject" --> R2["Status = REJECTED; Reviewer notes + Audit Event logged; Claimant notified"]
    D -- "Approve" --> R3["Status = APPROVED; Match = RESOLVED; Claimant notified; Audit Event logged"]
    R3 --> H1["8. Handover scheduled & confirmed -> Recovery record (HANDED_OVER) + Report = RECOVERED"]
```

---

## 8. Organization-Level Access Control & Privacy Design

### RBAC Matrix

| Capability | `SUPER_ADMIN` | `ORGANIZATION_ADMIN` | `STAFF` | `USER` |
| :--- | :---: | :---: | :---: | :---: |
| Create / suspend organizations | Yes | No | No | No |
| Manage users & assign `STAFF` / `USER` in own org | Yes (any org) | Yes (own org only) | No | No |
| Submit Lost / Found reports | Yes (scoped) | Yes (own org) | Yes (own org) | Yes (own org) |
| View public-safe reports & matches in own org | Yes | Yes | Yes | Yes (own reports/matches + public found feed) |
| View `private_verification_description` (Found) | Yes | Yes | Yes | No (owner/reporter & admins only) |
| Review & approve/reject Claims | Yes | Yes (own org) | Yes (own org) | No |
| View private claim evidence | Yes | Yes (own org) | Yes (own org) | Own claims only |
| Confirm Recovery handover | Yes | Yes (own org) | Yes (own org) | No |
| View `AgentRuns` / `AgentEvents` | Yes | Yes (own org) | Read-only (own org) | No |

### Isolation & Media Privacy Controls
1. **Mandatory Org Context Dependency**: `get_current_org_context` extracts `organization_id` from the signed JWT and verifies the user and organization are `ACTIVE`. Every SQLAlchemy query for tenant resources appends `.where(Model.organization_id == org_id)` unless `role == SUPER_ADMIN` explicitly targeting an org parameter.
2. **File Security**:
   - Magic-byte verification (`filetype`) + Pillow `Image.verify()` re-encoding/EXIF stripping to prevent polyglot uploads and leak of GPS EXIF metadata from user photos.
   - Safe UUID storage keys (`org/{org_id}/reports/{report_id}/{uuid}.{ext}` and `org/{org_id}/claims/{claim_id}/private/{uuid}.{ext}`); original filenames stored only as metadata, never used on disk.
   - Private evidence requires short-lived signed URLs (S3) or authenticated HMAC-signed proxy tokens (local dev) validated against user role + org membership.

---

## 9. Folder Structure

```text
Lost-and-Found/
├── .env.example
├── docker-compose.yml
├── docs/
│   └── ARCHITECTURE.md
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── security.py
│   │   │   ├── logging.py
│   │   │   └── deps.py
│   │   ├── db/
│   │   │   ├── base.py
│   │   │   └── session.py
│   │   ├── models/
│   │   │   ├── organization.py
│   │   │   ├── user.py
│   │   │   ├── report.py
│   │   │   ├── match.py
│   │   │   ├── claim.py
│   │   │   ├── notification.py
│   │   │   ├── recovery.py
│   │   │   └── agent_audit.py
│   │   ├── schemas/
│   │   │   ├── auth.py
│   │   │   ├── organization.py
│   │   │   ├── report.py
│   │   │   ├── match.py
│   │   │   ├── claim.py
│   │   │   ├── recovery.py
│   │   │   └── workflow.py
│   │   ├── ai/
│   │   │   ├── runtime.py          # Device detection (CUDA verify / CPU fallback) + model registry
│   │   │   ├── vision/
│   │   │   │   ├── clip_service.py
│   │   │   │   ├── yolo_service.py
│   │   │   │   └── caption_service.py
│   │   │   ├── text/
│   │   │   │   └── embedding_service.py
│   │   │   └── matching/
│   │   │       ├── similarity.py
│   │   │       └── scoring.py
│   │   ├── agents/
│   │   │   ├── state.py
│   │   │   ├── graph.py
│   │   │   └── nodes/
│   │   │       ├── intake.py
│   │   │       ├── image_analysis.py
│   │   │       ├── text_analysis.py
│   │   │       ├── candidate_retrieval.py
│   │   │       ├── match_evaluation.py
│   │   │       ├── notification.py
│   │   │       └── audit.py
│   │   ├── services/
│   │   │   ├── storage_service.py
│   │   │   ├── report_service.py
│   │   │   ├── claim_service.py
│   │   │   ├── recovery_service.py
│   │   │   └── notification_service.py
│   │   ├── workers/
│   │   │   ├── celery_app.py
│   │   │   └── tasks.py
│   │   └── api/
│   │       └── v1/
│   │           ├── router.py
│   │           ├── auth.py
│   │           ├── organizations.py
│   │           ├── reports.py
│   │           ├── matches.py
│   │           ├── claims.py
│   │           ├── recoveries.py
│   │           ├── notifications.py
│   │           ├── admin.py
│   │           └── health.py
│   └── tests/
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── index.html
    └── src/
        ├── app/
        ├── components/
        │   └── ui/                 # shadcn/ui components
        ├── features/
        │   ├── auth/
        │   ├── reports/
        │   ├── matches/
        │   ├── claims/
        │   ├── notifications/
        │   └── admin/
        ├── lib/
        │   ├── api.ts
        │   └── schemas.ts
        └── pages/
```

---

## 10. Verified Dependency List

### Backend (Verified against PyPI & PyTorch CUDA 13.0 Index for Windows `cp314`)
- **Web & Validation**: `fastapi==0.165.2`, `uvicorn==0.56.0`, `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `python-multipart==0.0.34`
- **Database & Migrations**: `SQLAlchemy==2.1.10`, `alembic==1.20.1`, `psycopg[binary]==3.3.9`, `pgvector==0.5.1`
- **Async Queue**: `celery==5.7.0`, `redis==8.2.0`
- **Auth & Security**: `PyJWT[crypto]==2.15.1`, `pwdlib[argon2]==0.4.2`, `filetype==1.2.0`
- **Storage**: `boto3==1.44.20`
- **AI & Orchestration**:
  - `torch==2.14.1+cu130`, `torchvision==0.29.1+cu130` (from `https://download.pytorch.org/whl/cu130` for RTX 3050 CUDA, or standard CPU wheel if deploying without GPU)
  - `transformers==5.27.0`, `sentence-transformers==6.3.0`, `ultralytics==8.4.230`, `pillow==12.3.0`, `langgraph==1.2.25`
- **Testing**: `pytest==9.2.0`, `httpx==0.29.0`

### Frontend (Node.js `v22.16.0` / npm `11.4.2`)
- `react`, `react-dom`, `react-router-dom`
- `typescript`, `vite`, `@vitejs/plugin-react`
- `tailwindcss`, `@tailwindcss/vite` (or PostCSS setup), `lucide-react`, `class-variance-authority`, `clsx`, `tailwind-merge` (shadcn/ui primitives)
- `@tanstack/react-query`
- `react-hook-form`, `@hookform/resolvers`, `zod`

---

## 11. Deployment Architecture

```mermaid
flowchart LR
    Users["Web Browsers / Mobile Web"] --> CDN["Reverse Proxy / TLS (Nginx / Caddy / ALB)"]
    CDN --> FE["Static Frontend Bundle (Vite Build)"]
    CDN --> API["FastAPI Containers (Uvicorn / Gunicorn)"]
    API --> PG["Managed PostgreSQL + pgvector"]
    API --> Redis["Managed Redis"]
    API --> S3["S3-Compatible Object Storage (AWS S3 / R2 / MinIO)"]
    Redis --> Worker["GPU/CPU Celery Workers\n(concurrency=1 per GPU to protect VRAM)"]
    Worker --> PG
    Worker --> S3
```

---

## 12. Compatibility Findings & Part 2 Implementation Plan

### Environment & Compatibility Risks Identified
1. **Python 3.14.4 vs Python 3.12**: Only `Python 3.14.4` is installed locally on Windows (`winget` is also absent). All specified backend/AI packages now resolve cleanly with prebuilt `cp314-win_amd64` wheels, and Docker containers can target `python:3.12-slim` while keeping `requires-python = ">=3.12"` so both local Python 3.14 and containerized Python 3.12 work seamlessly.
2. **4 GB VRAM Limit (`NVIDIA GeForce RTX 3050`)**:
   - Loading CLIP + YOLO11n + MiniLM-L6-v2 fits comfortably inside 4 GB VRAM if run inside a **single worker process** (`--concurrency=1` or thread-safe singleton). Running multiple prefork workers on GPU would cause CUDA OOM.
   - Optional BLIP image captioning (`~1 GB` FP32) is set `ENABLE_IMAGE_CAPTIONING=false` by default and uses `float16` when enabled on CUDA.
3. **Celery on Windows**: Native Windows Celery requires `--pool=solo` (or `--pool=threads`) since POSIX `fork` is unavailable on Windows. Production Docker Compose will run Linux Celery workers cleanly.
4. **PostgreSQL + Redis Local Availability**: Neither `psql` nor `redis-server` is installed natively on Windows, and Docker Desktop (`29.1.3`) daemon is currently stopped. Docker Compose (`pgvector/pgvector:pg16`, `redis:7-alpine`, optional `minio/minio`) is required when bringing up the stack in Part 2.
5. **PyTorch CUDA Index Precedence**: Installing `ultralytics` or `sentence-transformers` before CUDA `torch` can pull a CPU-only PyTorch wheel. Installation scripts must install `torch` + `torchvision` from `--index-url https://download.pytorch.org/whl/cu130` **first**.

### Part 2 Implementation Plan
1. **Infrastructure & Migrations**: Create `docker-compose.yml` (`pgvector`, `redis`, `minio`), `backend/pyproject.toml`, SQLAlchemy 2.x models, and Alembic initial migration with `CREATE EXTENSION IF NOT EXISTS vector` + HNSW indexes.
2. **Core Security & Storage**: Implement JWT auth, Argon2 password hashing (`pwdlib`), organization isolation dependencies, magic-byte validation, EXIF stripping, and Local + S3 storage adapters.
3. **AI Services & LangGraph Workflow**: Implement `ModelRegistry` (startup preload + CUDA check), `CLIPService`, `YOLOService`, `TextEmbeddingService`, optional `CaptionService`, deterministic `ScoringService`, and the 9-capability `LangGraph` workflow + Celery task with idempotency and audit logging.
4. **FastAPI REST API & Tests**: Implement all API routers, OpenAPI schemas, health/readiness probes, and pytest integration tests covering multi-org isolation, real model inference, scoring math, and claim verification.
5. **Frontend Application**: Scaffold Vite + React + TypeScript + Tailwind + shadcn/ui with auth/org selection, Lost/Found report submission, Match Explorer with explainable reasons, private Claim & Evidence flow, Notifications, and Admin/Staff verification & recovery console.
