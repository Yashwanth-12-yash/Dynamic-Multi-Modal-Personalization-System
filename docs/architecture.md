# System Architecture & Data Flow

## High-Level Multi-Modal Architecture

```mermaid
flowchart TD
    UI[React + TypeScript + Tailwind SaaS Dashboard] -->|REST / JSON + Multipart| API[FastAPI API Gateway + SlowAPI Rate Limiter]
    API --> ORCH[Multi-Modal Campaign Orchestrator]
    ORCH --> PERS[Customer Personalization Engine]
    PERS --> DB[(MySQL 8 / SQLAlchemy ORM)]
    ORCH --> RAG[FAISS Brand Knowledge Retriever]
    RAG --> EMB[all-MiniLM-L6-v2 Sentence Transformers]
    RAG --> VDB[(Persistent FAISS Index)]
    ORCH --> CACHE[(Redis Cache & Job Status)]

    ORCH -->|Bounded Semaphore + Circuit Breaker| TEXT[Llama Text Service: Ollama / vLLM]
    ORCH -->|Sync or Celery/Asyncio Worker| IMG[SDXL Image Service: ComfyUI / Remote GPU]

    TEXT --> VAL[Pydantic Structured Output Validation]
    IMG --> ASSETS[Local Asset Store /assets/*.png]
    VAL --> DB
    ASSETS --> DB

    API --> MON[Prometheus /metrics & Structured JSON System Logs]
```

## Multi-Modal Resilience & Partial-Failure Flow

```mermaid
sequenceDiagram
    participant C as React Client
    participant F as FastAPI Gateway
    participant R as FAISS Retriever
    participant L as Llama (Ollama/vLLM)
    participant S as SDXL (ComfyUI)
    participant D as MySQL + Redis

    C->>F: POST /api/v1/generate/multimodal
    F->>D: Load Customer Profile & Behavior
    F->>R: Retrieve Brand Chunks (filtered by brand_name)
    F->>L: Generate Structured Copy (primary -> fallback model)
    alt Primary & Fallback LLM succeed
        L-->>F: Validated JSON (headline, description, CTA, hashtags)
        F->>D: Persist Text Asset
    else LLM unavailable
        L-->>F: 503 / Text Failed
    end
    F->>S: Generate Visual Asset (or Queue Background Job)
    alt SDXL Service Available
        S-->>F: PNG Bytes -> Save /assets/AST_*.png
        F-->>C: status="completed" (Text + Image)
    else SDXL Service Offline
        S-->>F: ServiceUnavailableError
        F-->>C: status="partial_success" (Text preserved, image.status="failed", image_url=null)
    end
```
