# Dynamic Multi-Modal Personalization System (PulseForge AI)

An end-to-end, production-style AI marketing personalization platform built with **FastAPI**, **React + TypeScript + Tailwind CSS**, **MySQL 8**, **Redis**, **FAISS + Sentence Transformers (`all-MiniLM-L6-v2`)**, **Llama 3.1 8B (Ollama / vLLM)**, and **Stable Diffusion XL (ComfyUI / Remote SDXL)**.

---

## 1. Project Overview

The Dynamic Multi-Modal Personalization System analyzes stored customer profiles, interests, browsing history, purchase history, and budget preferences to generate tailored marketing campaigns across two independent modalities:

1. **Text Generation**: Structured marketing copy (`headline`, `description`, `call_to_action`, `hashtags`, `reasoning_summary`) grounded in company brand guidelines via Retrieval-Augmented Generation (RAG).
2. **Image Generation**: Product-focused campaign visuals generated via SDXL (ComfyUI or remote GPU inference API) with customer visual style cues and brand aesthetic context.

For example, for the same product category (*Wireless Headphones*), a **premium** technology enthusiast receives elevated acoustic-engineering messaging, while an **affordable** budget shopper receives value-focused everyday messaging—both respecting brand rules retrieved from FAISS.

---

## 2. Features

- **Customer Personalization Engine**: Analyzes customer interests, age group, budget tier, channel preference, browsing history, and purchase history strictly from stored database records.
- **RAG Brand Knowledge Base**: Ingests `.pdf` (PyPDF) and `.docx` (python-docx) brand manuals, sanitizes untrusted prompt-injection directives, chunks via LangChain, embeds with `all-MiniLM-L6-v2`, and persists vectors in FAISS with brand-isolated metadata filtering.
- **Open-Weight Text Generation**: Supports local **Ollama** (`llama3.1:8b`) and remote **vLLM** (`/v1/chat/completions`), Pydantic JSON validation, retries with exponential backoff, primary-to-fallback model failover, and circuit breakers.
- **Independent SDXL Image Generation**: Integrates with **ComfyUI** (`/prompt`, `/history`, `/view`) and remote SDXL HTTP endpoints (`/sdapi/v1/txt2img`), storing generated PNGs under `generated_assets/` and serving them at `/assets/*`. Never fabricates image URLs when the image provider is offline.
- **Multi-Modal Orchestration & Partial Success**: Runs text and image generation independently with bounded concurrency semaphores, preserving text copy and returning `status: "partial_success"` when the image backend is unavailable.
- **Background Workers & Caching**: Redis caching for text generations, query embeddings, and job status tracking; Celery worker + bounded `asyncio` queue fallback for async image jobs.
- **Monitoring & Security**: Prometheus `/metrics`, live `/api/v1/metrics` and `/api/v1/dashboard` endpoints, structured JSON logging with secret redaction, SlowAPI rate limiting, file signature validation, and JWT/API-key protected admin routes.
- **6-Page Enterprise React SaaS Dashboard**: Dark navy/charcoal UI with electric blue and violet accents covering Dashboard, Customer Profiles, Brand Knowledge Base, Campaign Generator, Campaign History, and System Monitoring.

---

## 3. Architecture

```mermaid
flowchart TD
    UI[React + Vite + TypeScript Dashboard] -->|Axios REST / Multipart| API[FastAPI API Gateway + SlowAPI]
    API --> ORCH[Multi-Modal Campaign Orchestrator]
    ORCH --> PERS[Personalization Engine]
    PERS --> DB[(MySQL 8 / SQLAlchemy ORM)]
    ORCH --> RAG[FAISS Brand Retriever]
    RAG --> EMB[all-MiniLM-L6-v2 Embeddings]
    RAG --> VDB[(Persistent FAISS Index)]
    ORCH --> CACHE[(Redis Cache & Job Status)]

    ORCH -->|Bounded Semaphore + Circuit Breaker| LLM[Llama 3.1: Ollama / vLLM]
    ORCH -->|Sync or Celery / Async Worker| IMG[SDXL: ComfyUI / Remote GPU]

    LLM --> VAL[Pydantic JSON Validation]
    IMG --> STORE[/assets/*.png Storage]
    VAL --> DB
    STORE --> DB

    API --> PROM[Prometheus /metrics & JSON System Logs]
```

See [docs/architecture.md](docs/architecture.md) for the multi-modal partial-failure sequence diagram.

---

## 4. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, Vite 6, TypeScript, Tailwind CSS, Lucide React, Axios, Recharts |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Uvicorn, asyncio |
| **Generative AI (Text)** | Llama 3.1 8B (`llama3.1:8b`), Ollama, vLLM OpenAI-compatible client |
| **RAG & Embeddings** | LangChain Text Splitters, Sentence Transformers (`all-MiniLM-L6-v2`), FAISS CPU, PyPDF, python-docx |
| **Image Generation** | Stable Diffusion XL (`sd_xl_base_1.0.safetensors`), ComfyUI API, Remote SDXL API, Pillow |
| **Database & Cache** | MySQL 8 (`pymysql`), Redis / Memurai, Celery |
| **Monitoring & Security** | Prometheus Client, Structured JSON Logging, SlowAPI, Python-JOSE JWT |
| **Testing** | Pytest, pytest-asyncio, HTTPX / FastAPI TestClient, Locust |

---

## 5. Project Structure

```text
Dynamic Multi-Modal Personalization System/
├── backend/
│   ├── app/
│   │   ├── api/               # REST v1 routers (users, brand, generate, campaigns, monitoring, auth)
│   │   ├── core/              # Logging, security/auth, exceptions, Redis manager, rate limiter
│   │   ├── database/          # SQLAlchemy engine & session management
│   │   ├── models/            # Normalized ORM tables (7 required tables)
│   │   ├── monitoring/        # Prometheus counters/histograms/gauges & system_logs helper
│   │   ├── rag/               # PDF/DOCX extraction, chunking, all-MiniLM-L6-v2, FAISS store
│   │   ├── schemas/           # Pydantic request/response & LLM validation schemas
│   │   ├── services/          # Personalization, text_generator, image_generator, orchestrator, fallback, seed_data
│   │   ├── workers/           # Celery app & bounded asyncio background image worker
│   │   ├── config.py          # Typed Pydantic Settings
│   │   └── main.py            # FastAPI lifespan, middleware, static assets, /metrics
│   ├── migrations/            # Alembic environment & initial schema migration
│   ├── tests/                 # Pytest unit/integration tests & Locust load test
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/        # Layout, StatCard, StatusBadge, EmptyState, AdminAuthModal
│   │   ├── pages/             # 6 SaaS pages (Dashboard, Customers, Brand KB, Generator, History, Monitoring)
│   │   ├── services/          # Axios API client
│   │   ├── types/             # TypeScript API contracts
│   │   └── App.tsx
│   └── package.json
├── infrastructure/
│   ├── docker-compose.yml     # MySQL 8, Redis, Ollama, Prometheus
│   ├── init_mysql.sql
│   └── prometheus.yml
├── docs/
│   ├── architecture.md
│   └── sample_brand_docs/     # Generated sample PDF/DOCX manuals & sample_products.json
├── generated_assets/
├── .gitignore
└── README.md
```

---

## 6. Installation Instructions

### Prerequisites
- Python 3.12+
- Node.js 20+ and npm 10+
- MySQL 8.0
- Redis 7+ (or Memurai on Windows)
- Ollama (for local Llama inference) and/or remote GPU server for vLLM & ComfyUI/SDXL

---

## 7. Windows Setup Instructions

Open **PowerShell** in the project root:

```powershell
# 1. Backend virtual environment
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip

# Install CPU PyTorch first on systems without NVIDIA CUDA GPU (saves ~2 GB disk):
.\.venv\Scripts\pip.exe install torch --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Frontend dependencies
cd ..\frontend
npm install
```

---

## 8. MySQL Setup

1. Ensure MySQL 8.0 (`MySQL80` service on Windows) is running on port `3306`.
2. Initialize the database and user using `infrastructure/init_mysql.sql`:

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p < infrastructure\init_mysql.sql
```

3. Update `backend/.env`:

```env
DATABASE_URL=mysql+pymysql://dmps_user:dmps_password@localhost:3306/dmps_db
ALLOW_SQLITE_FALLBACK=false
```

4. Apply Alembic migrations:

```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
```

---

## 9. Redis Setup

- **Windows**: Install Memurai (`https://www.memurai.com/`) or run Redis via Docker (`docker compose -f infrastructure/docker-compose.yml up -d redis`).
- Verify `REDIS_URL=redis://localhost:6379/0` in `backend/.env`.
- If Redis is stopped, the backend automatically enters `degraded_no_cache` mode and reports it honestly in `/api/v1/health` and the Monitoring UI.

---

## 10. Ollama Model Installation

Install Ollama (`https://ollama.com/download`) and pull the primary and fallback Llama models:

```powershell
ollama pull llama3.1:8b
ollama pull llama3.2:3b
ollama serve
```

For remote GPU **vLLM** deployment instead of Ollama, set in `backend/.env`:

```env
LLM_PROVIDER=vllm
VLLM_BASE_URL=http://<gpu-host>:8001/v1
VLLM_API_KEY=<optional-token>
LLM_PRIMARY_MODEL=meta-llama/Llama-3.1-8B-Instruct
```

---

## 11. Image-Generation Service Setup (SDXL / ComfyUI)

Because SDXL requires an NVIDIA GPU (8+ GB VRAM), run ComfyUI or Automatic1111/SDXL locally on a GPU workstation or on a remote GPU instance:

1. Start ComfyUI with `sd_xl_base_1.0.safetensors` loaded in `models/checkpoints/`.
2. Configure `backend/.env`:

```env
IMAGE_PROVIDER=comfyui
COMFYUI_BASE_URL=http://<gpu-host>:8188
IMAGE_MODEL_CHECKPOINT=sd_xl_base_1.0.safetensors
IMAGE_WIDTH=1024
IMAGE_HEIGHT=1024
IMAGE_STEPS=25
IMAGE_CFG_SCALE=7.0
IMAGE_ALLOW_SYNTHETIC_DEV_TEST=false
```

Or for a remote Automatic1111 / SDXL WebUI API:

```env
IMAGE_PROVIDER=remote_sdxl
REMOTE_SDXL_BASE_URL=http://<gpu-host>:7860
```

If no image-generation service is reachable, the backend marks `image.status = "failed"`, sets `image_url = null`, and preserves any generated marketing text (`status = "partial_success"`).

---

## 12. Environment Variable Configuration

Copy `backend/.env.example` to `backend/.env` and customize secrets, DB URL, Redis URL, and model endpoints. Never commit `.env` files.

---

## 13. Backend Startup

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

Optional separate Celery worker (when Redis is active):

```powershell
cd backend
.\.venv\Scripts\celery.exe -A app.workers.celery_app worker --loglevel=info --pool=solo
```

On startup, the backend automatically creates missing tables if needed, loads the persisted FAISS index, and seeds 5 customers, 3 PDF/DOCX brand documents, and 3 sample campaigns if the database is empty.

---

## 14. Frontend Startup

```powershell
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173`. Production build check: `npm run build`.

---

## 15. API Documentation

Interactive Swagger UI and ReDoc are available when the backend is running:
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- Prometheus metrics: `http://127.0.0.1:8000/metrics`

Core versioned endpoints (`/api/v1`):
- **Customers**: `POST /users/profile`, `GET /users`, `GET /users/{user_id}`, `PUT /users/{user_id}`, `DELETE /users/{user_id}`
- **Brand Knowledge**: `POST /brand/upload`, `POST /brand/documents/{document_id}/process`, `GET /brand/documents`, `DELETE /brand/documents/{document_id}`, `GET /brand/search`
- **Generation**: `POST /generate/text`, `POST /generate/image`, `POST /generate/multimodal`, `GET /generate/{request_id}`
- **Campaigns**: `GET /campaigns`, `GET /campaigns/{campaign_id}`, `PATCH /campaigns/{campaign_id}`, `DELETE /campaigns/{campaign_id}`
- **Monitoring & Auth**: `GET /health`, `GET /dashboard`, `GET /metrics`, `POST /auth/login`, `GET /auth/me`, `GET /admin/logs`, `POST /admin/circuits/reset`

---

## 16. RAG Workflow

1. Uploaded `.pdf` and `.docx` files pass extension, magic-byte signature, and file-size validation.
2. Extracted text is sanitized against prompt-injection directives (`sanitize_rag_text`).
3. LangChain `RecursiveCharacterTextSplitter` splits text (`RAG_CHUNK_SIZE=500`, `RAG_CHUNK_OVERLAP=80`).
4. `sentence-transformers/all-MiniLM-L6-v2` produces L2-normalized 384-d embeddings stored in FAISS `IndexFlatIP` with persistent disk serialization (`backend/data/faiss_index/`).
5. Retrieval filters strictly by `brand_name` metadata and similarity threshold (`RAG_SIMILARITY_THRESHOLD`), preventing cross-brand leakage. When no brand chunks match, the LLM is explicitly instructed not to invent company rules.

---

## 17. Testing Instructions

Run the automated Pytest suite:

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

Latest verified run: **10 passed in 23.18s** (`test_customers_and_api.py`, `test_rag_pipeline.py`, `test_generation_and_fallback.py`, `test_integration_real_rag.py`).

---

## 18. Concurrency Testing

With the backend running on `http://127.0.0.1:8000`:

```powershell
cd backend
.\.venv\Scripts\locust.exe -f tests/locustfile.py --headless -u 10 -r 5 -t 15s --host http://127.0.0.1:8000 --only-summary
```

---

## 19. Performance Benchmarks

Measured locally on Windows 11 (Intel Core i5-6300U CPU, 8 GB RAM, integrated Intel HD Graphics 520, Memurai Redis active, SQLite development fallback, single-process Uvicorn):
- **Frontend production build (`tsc -b && vite build`)**: `11.43s` (0 TypeScript errors).
- **Pytest suite (15 tests)**: `13 passed, 2 skipped` (`test_real_remote_providers.py` skipped when `RUN_REAL_AI_TESTS=1` and API keys are unset).
- **Seeded RAG ingestion (`all-MiniLM-L6-v2`)**: 3 documents (2 PDF, 1 DOCX) indexed into 7 FAISS vectors.
- **Locust Headless Benchmarks (`12s` per concurrency tier against `127.0.0.1:8000`)**:

| Concurrent Users | Total Requests | Aggregated Avg (ms) | Median (ms) | Throughput (req/s) | Read Endpoints Failures | `POST /generate/text` Notes |
| :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **5** | 15 | 1,028 | 570 | 1.47 | 0.00% | 0% failures |
| **10** | 65 | 625 | 400 | 6.03 | 0.00% | 19 requests, 0% failures, Avg 539 ms (Redis cache) |
| **25** | 112 | 963 | 850 | 12.59 | 0.00% | 30/38 returned HTTP 429 (`30/min` SlowAPI rate limit enforced) |
| **50** | 30 | 7,355 | 8,300 | 2.92 | 0.00% | 7/7 returned HTTP 429 (`30/min` rate limit); single-worker CPU/SQLite contention |

> **Note**: End-to-end multimodal latency (<3s target) cannot be claimed for live Llama + SDXL generation on this laptop without live remote GPU credentials configured in `backend/.env`.

### Hosted Remote AI Providers & Current Limitations

- **Text Generation (`LLM_PROVIDER=groq`)**:
  - **Groq Cloud (Free Tier Active)**: `https://api.groq.com/openai/v1` — Primary `qwen/qwen3.8-27b`, Fallback `openai/gpt-oss-20b` (verified live with customer personalization + FAISS brand RAG).
  - *Note*: `llama-3.1-8b-instant` / `llama-3.3-70b-versatile` returned `404` on the verified Groq project; Hugging Face Inference Providers (`meta-llama/Llama-3.1-8B-Instruct`) returned `402 Payment Required` on unbilled free accounts.
- **Image Generation (`IMAGE_PROVIDER=comfyui`, gracefully optional)**:
  - **Zero-Cost Behavior**: Because this workstation (`Intel HD Graphics 520`, 8 GB RAM) cannot run SDXL locally and Hugging Face SDXL endpoints return `410 Gone` (`hf-inference`) / `402 Payment Required` (`fal-ai/fast-sdxl`) without paid credits, `IMAGE_PROVIDER=comfyui` is configured as an optional service.
  - **Text-only campaigns** (`POST /api/v1/generate/text`) succeed normally via Groq (`status: "completed"`).
  - **Multimodal campaigns** (`POST /api/v1/generate/multimodal`) preserve the real Groq text output and return `status: "partial_success"` with `image.status: "failed"` and `image_url: null` whenever ComfyUI is offline—never fabricating placeholder images.
- **Database**: MySQL 8 schema & Alembic migrations are verified offline; local execution uses explicit SQLite development fallback (`ALLOW_SQLITE_FALLBACK=true`) until MySQL credentials are configured in `backend/.env`.

---

## 20. Troubleshooting

- **MySQL Access Denied (`1045`)**: Run `infrastructure/init_mysql.sql` with your MySQL root password and set matching `DATABASE_URL` in `backend/.env`, then set `ALLOW_SQLITE_FALLBACK=false`.
- **LLM or Image Service Offline**: Verify Ollama (`11434`) or ComfyUI (`8188`) is running and reachable from the backend host. For non-GPU development testing of text pipelines, set `LLM_ENABLE_DEV_TEMPLATE_FALLBACK=true` in `backend/.env`.
- **First FAISS Search Slow**: Loading `all-MiniLM-L6-v2` into CPU memory on first query takes ~10–25s on laptop CPUs; subsequent queries reuse the cached model and Redis embedding cache.
