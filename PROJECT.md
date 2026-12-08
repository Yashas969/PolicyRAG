# PROJECT.md — PolicyRAG (EduRAG)

> **MANDATORY PROJECT DOCUMENTATION MAINTENANCE RULE**
>
> **PROJECT DOCUMENTATION MUST BE UPDATED AFTER EVERY PROJECT CHANGE.**
>
> Whenever any AI assistant or developer makes a change to PolicyRAG, it must:
> 1. Update the relevant sections of `PROJECT.md` immediately after implementing the change.
> 2. Update the technology stack if a technology, model, provider, or dependency changes.
> 3. Update the architecture and RAG pipeline if the data flow changes.
> 4. Update project structure if files or folders are added, removed, or renamed.
> 5. Update configuration and setup instructions if environment variables or commands change.
> 6. Update the implementation-status table.
> 7. Update known issues and pending work when bugs are fixed or new ones are discovered.
> 8. Update evaluation results only after actually running the relevant tests.
> 9. Remove outdated documentation and instructions.
> 10. Ensure that `PROJECT.md` accurately reflects the current codebase before considering the task complete.
>
> **A code change is not considered fully documented until `PROJECT.md` has been updated.**

---

## 1. Project Overview

**PolicyRAG** (workspace directory: `EduRAG`) is an enterprise Retrieval-Augmented Generation (RAG) system designed for querying multi-department corporate policy documents.

### Problem Solved
Organizations maintain policies across multiple departments (HR, Finance, IT, Security, Engineering, Management, Legal) with overlapping topics, historical revisions, and role-based sensitivity. Standard keyword search or unguarded LLM chatbots risk:
- Mixing rules from superseded policy versions with active ones.
- Leaking restricted policies (e.g., Admin root-key procedures or Manager compensation guidelines) to unauthorized roles.
- Hallucinating policy rules without verifiable citations.

### Target Users & Use Cases
- **Employees (`employee`)**: Querying remote work limits, leave entitlements, travel reimbursement caps, password/MFA rules, and data protection policies.
- **Public Users (`public`)**: Querying public-facing legal/privacy notices.
- **Managers (`manager`)**: Accessing performance evaluation and compensation/PIP policies in addition to employee policies.
- **Engineers (`engineering`)**: Accessing production deployment, CI/CD, and architecture policies.
- **Security Personnel (`security`)**: Accessing security-restricted policies.
- **Administrators (`admin`)**: Accessing all policies, including executive P1 incident escalation and cryptographic root key revocation procedures.

### Key Features & Differentiators
- **Pre-Context RBAC Enforcement**: Role-Based Access Control (`filter_by_access`) runs *before* any retrieved chunk enters the LLM prompt.
- **Version-Aware Resolution**: Distinguishes active/current policies from superseded versions, preventing rule mixing on standard queries while allowing explicit historical queries (`v1`, `v2`, `historical`, etc.).
- **Safe Out-of-Scope Abstention**: Uses a cosine similarity threshold (`SIMILARITY_THRESHOLD = 0.45`) and zero-chunk abstention rather than guessing.
- **Transparent Generation Modes**: Reports whether an answer came from a real LLM (`llm`), offline keyword-overlap sentence extraction (`heuristic_fallback`), or safe refusal (`abstention`).
- **Verifiable Citations**: Returns structured source metadata (`policy_id`, `title`, `department`, `version`, `status`, `access_level`, `similarity_score`, `text_preview`).

---

## 2. Technology Stack

| Category | Technology | Role in PolicyRAG |
|---|---|---|
| **Programming Language** | Python 3.10+ (tested on Windows) | Core application, ingestion, retrieval, evaluation, and UI |
| **Web / Frontend Framework** | React 18 + Vite (`frontend/`) | Responsive enterprise chat UI (off-white & dark forest green) with RBAC role selector, 10 suggested questions, on-demand LLM verification button, sanitized Markdown rendering, and citation cards |
| **Backend API Framework** | `fastapi` + `uvicorn` (`api.py`) | REST API (`/api/health`, `/api/examples`, `/api/chat`, `/api/llm-verify`) and static serving for built `frontend/dist` |
| **Markdown Rendering** | `react-markdown`, `remark-gfm`, `rehype-sanitize` | Safely parses and renders LLM Markdown output (headings, lists, bold, code) while preventing XSS |
| **RAG Framework** | Custom Python pipeline (`src/`) | Direct implementation without LangChain/LlamaIndex |
| **Embedding Model** | `sentence-transformers/all-MiniLM-L6-v2` (`sentence-transformers`) | Generates 384-dimensional dense embeddings for policy chunks and user queries |
| **Vector Database / Search** | `faiss-cpu` (`faiss.IndexFlatIP`) | Exact inner-product search over L2-normalized vectors (cosine similarity) |
| **LLM Client & Providers** | `openai` SDK | Calls OpenAI-compatible chat completions APIs for OpenRouter (primary), NVIDIA NIM (fallback), or OpenAI |
| **Anthropic SDK (Optional)** | `anthropic` (imported lazily in `src/llm_utils.py`, **not** in `requirements.txt`) | Optional support if `LLM_PRIMARY_PROVIDER=anthropic` is configured |
| **Configuration** | `python-dotenv` | Loads `.env` configuration into environment variables |
| **Data & Numerics** | `numpy`, `pandas` | Vector normalization (`numpy`) and evaluation/CSV utilities (`pandas` in `requirements.txt`) |
| **Document Processing** | Python stdlib (`re`, `os`) | Parses Markdown + YAML-like frontmatter (`src/build_index.py`). Note: `pypdf` is listed in `requirements.txt` but **not** currently used in code |
| **Persistence** | Local filesystem (`faiss.index`, `metadata.pkl`) | Stores serialized FAISS index and pickled chunk metadata list |

---

## 3. System Architecture

PolicyRAG consists of an offline **Ingestion & Indexing** pipeline (`src/build_index.py`), an online **Query, Filtering, & Generation** pipeline (`src/retriever_improved.py`), a **FastAPI REST API** (`api.py`), and a **React + Vite Web Frontend** (`frontend/`). A simpler legacy/baseline retriever (`src/retriever.py` + `src/query_baseline.py`) also exists for baseline comparison.

### Actual Data Flow

```text
Policy Markdown Files (policies/current/*.md, policies/versioned/*.md)
  → Frontmatter Metadata Extraction (src/build_index.py: parse_policy_file)
  → Word-Based Sliding-Window Chunking (src/chunking.py: chunk_text)
  → Dense Embedding Generation (sentence-transformers/all-MiniLM-L6-v2)
  → L2 Normalization & FAISS IndexFlatIP + Pickle Metadata (src/vector_store.py)
  → React Web UI (frontend/src/App.jsx) → POST /api/chat (api.py)
  → Query Embedding & Top-K*4 Candidate Search (src/retriever_improved.py: retrieve_improved)
  → Similarity Threshold Filtering (>= 0.45)
  → RBAC Access Control Filtering (filter_by_access — BEFORE LLM context)
  → Version Resolution (resolve_policy_versions — Active vs. Superseded)
  → Context Construction & Prompt Formatting (generate_answer)
  → LLM Generation with Primary/Fallback Provider (src/llm_utils.py) OR Heuristic Fallback
  → Basic Output Validation (rejects responses starting with '---' or '# ')
  → JSON Response (answer, sources, generation_method, sanitized provider_info)
  → Sanitized Markdown Rendering (react-markdown + remark-gfm + rehype-sanitize) & Citation Cards
```

### Architecture Diagram

```mermaid
flowchart TD
    subgraph Ingestion["Offline Ingestion & Indexing (src/build_index.py)"]
        A["Markdown Policies (policies/current & policies/versioned)"] --> B["parse_policy_file(): Frontmatter & is_current"]
        B --> C["chunk_text(): 500 words, 100-word overlap"]
        C --> D["SentenceTransformer (all-MiniLM-L6-v2)"]
        D --> E["L2 Normalization & FAISS IndexFlatIP"]
        E --> F["data/vector_store/faiss.index & metadata.pkl"]
    end

    subgraph WebFrontend["Web Frontend (frontend/src/App.jsx)"]
        UI["React Chat UI + Role Selector + 10 Suggested Questions"] --> MD["react-markdown + remark-gfm + rehype-sanitize"]
    end

    subgraph BackendAPI["FastAPI Backend (api.py)"]
        API["GET /api/health | GET /api/examples | POST /api/chat"]
    end

    subgraph Query["Online Query Pipeline (src/retriever_improved.py)"]
        G["Validated Query + Role"] --> H["VectorStore.search(top_k = max(top_k*4, 15))"]
        F -.-> H
        H --> I["Similarity Filter (score >= 0.45)"]
        I --> J["filter_by_access(user_role) [Pre-LLM RBAC]"]
        J --> K["resolve_policy_versions(query)"]
        K --> L{"Chunks Remaining?"}
        L -- No --> M["Safe Abstention"]
        L -- Yes --> N["Prompt Construction + Strict Grounding Rules"]
        N --> O{"LLM Available?"}
        O -- Yes --> P["call_llm_api_with_fallback(): OpenRouter -> NVIDIA NIM"]
        P --> Q{"Valid Non-Raw Output?"}
        Q -- Yes --> R["Answer (mode: llm) + Citations"]
        Q -- No --> S["_generate_heuristic_answer()"]
        O -- No --> S
        S --> T["Answer (mode: heuristic_fallback) + Citations"]
    end

    UI <--> API
    API <--> G
```

---

## 4. RAG Pipeline: Step-by-Step

1. **Document Ingestion (`src/build_index.py`: `load_policy_documents`)**:
   - Recursively walks `policies/` using `os.walk` and loads all `.md` files.
   - Other formats (e.g., `.pdf`, `.docx`, `.txt`) are **not** ingested.
2. **Metadata Extraction & Preprocessing (`src/build_index.py`: `parse_policy_file`)**:
   - Reads UTF-8 Markdown files and parses key-value pairs between leading `---` and `\n---\n` delimiters (simple `key: value` line splitting, not a full YAML parser).
   - Computes `is_current = ("policies/current" in normalized_path) and (raw_status.lower() != "superseded")`.
   - Defaults missing metadata fields (e.g., `policy_id: "UNKNOWN"`, `effective_date: "1970-01-01"`).
3. **Chunking (`src/chunking.py`: `chunk_text`, called by `create_chunks_from_documents`)**:
   - Splits text on whitespace (`text.split()`).
   - Default parameters in `build_index.py`: `chunk_size=500` words, `overlap=100` words.
   - Each chunk receives a copy of its parent document's metadata plus `"text": chunk`.
4. **Embedding Generation & Vector Indexing (`src/vector_store.py`: `VectorStore`, `src/build_index.py`: `build_and_save_index`)**:
   - Loads `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions).
   - Encodes chunks to NumPy arrays, L2-normalizes vectors (`_normalize_embeddings`), and adds them to `faiss.IndexFlatIP` (inner product on unit vectors = cosine similarity).
   - Persists index to `data/vector_store/faiss.index` and metadata list to `data/vector_store/metadata.pkl`.
5. **Query Processing & Candidate Retrieval (`src/retriever_improved.py`: `retrieve_improved`)**:
   - Uses a module-level singleton `_CACHED_VECTOR_STORE` (`get_vector_store()`) to keep the model and index in memory.
   - Encodes and L2-normalizes the query, then searches `search_top_k = max(top_k * 4, 15)` candidates (default `top_k=3` in `retrieve_and_answer` and `api.py`, so 15 candidates are fetched).
6. **Similarity Thresholding (`src/retriever_improved.py`)**:
   - Drops any chunk with `score < SIMILARITY_THRESHOLD` (`0.45`).
   - Sorts remaining chunks descending by `similarity_score`.
7. **Metadata & Access Filtering (`src/retriever_improved.py`: `filter_by_access`)**:
   - Filters chunks by `access_level` against `ACCESS_RULES[user_role]` **before** any chunk text is passed to the LLM.
   - Note: `src/retriever_improved.py` does not expose arbitrary metadata filters (such as department or effective_date) as query parameters.
8. **Version Resolution (`src/retriever_improved.py`: `resolve_policy_versions`)**:
   - Checks the query against regex `r'\b(v1|v2|version\s*1|version\s*2|historical|previous|earlier|old|past|prior|originally)\b'`.
   - If matched: retains all accessible versions and sorts non-current / `Superseded` chunks first.
   - If not matched: groups chunks by `policy_id` and discards superseded chunks whenever any `is_current` or `status == "active"` chunk exists for that `policy_id`.
   - Slices final results to `[:top_k]`.
9. **Context & Prompt Construction (`src/retriever_improved.py`: `generate_answer`)**:
   - If `chunks` is empty, immediately returns abstention: `"I don't have sufficient evidence in the company policies to answer that question."` (`generation_method="abstention"`).
   - Otherwise formats each chunk as:
     `--- POLICY EXCERPT {i}: [{policy_id}] {title} (v{version}, Department: {department}, Status: {status}) ---\n{text}`
   - Injects 5 strict compliance rules into the prompt (grounding, abstention on missing facts, active vs. historical distinction, `[policy_id vversion]` citation format, no raw markdown headings).
10. **Answer Generation & Output Validation (`src/retriever_improved.py` + `src/llm_utils.py`)**:
    - Calls `call_llm_api_with_fallback(prompt, max_tokens=600, temperature=0.1)`.
    - Performs basic output validation: checks that the response is non-empty and does not start with `"---"` or `"# "`.
    - If LLM is unconfigured, fails, returns empty, or fails validation, falls back to `_generate_heuristic_answer(query, chunks)`, which strips `#` headings, scores sentences by non-stopword query overlap, selects up to 3 sentences, and appends `(Extracted from {primary_policy} v{version})`.
11. **Citation & Markdown Rendering (`src/retriever_improved.py`, `api.py`, `frontend/src/App.jsx`)**:
    - Builds a `sources` list with `policy_id`, `title`, `department`, `version`, `status`, `access_level`, `similarity_score`, and `text_preview` (first 150 chars).
    - `api.py` exposes `GET /api/health`, `GET /api/examples` (exact 10 suggested questions), and `POST /api/chat`.
    - `frontend/src/App.jsx` normalizes line endings/whitespace and renders LLM Markdown safely using `react-markdown` + `remark-gfm` + `rehype-sanitize`, alongside a generation mode badge (`llm`, `heuristic_fallback`, or `abstention`) and structured citation cards.

---

## 5. Policy Management

### Organization
Policies are stored as Markdown files with frontmatter under `policies/`:
- `policies/current/` (11 files): Active authoritative policies.
- `policies/versioned/` (6 files): Historical/superseded policy versions.

### Current Policy Inventory (17 Files Verified via `parse_policy_file`)

| Policy ID | Title | Dept / Category | Active Version (`policies/current/`) | Historical Versions (`policies/versioned/`) | Access Level |
|---|---|---|---|---|---|
| `POL-HR-001` | Remote Work Policy | HR | `3.0` (`2026-01-15`, Active) | `1.0` (`2024-01-15`), `2.0` (`2025-01-15`) | `Employee` |
| `POL-HR-002` | Employee Leave Policy | HR | `2.0` (`2026-01-01`, Active) | `1.0` (`2024-06-01`) | `Employee` |
| `POL-FIN-001` | Travel Reimbursement Policy | Finance | `1.0` (`2026-02-01`, Active) | — | `Employee` |
| `POL-IT-001` | Password and Device Security Policy | IT | `1.0` (`2026-03-01`, Active) | — | `Employee` |
| `POL-SEC-001` | Data Protection Policy | Security | `2.0` (`2026-01-15`, Active) | `1.0` (`2024-03-01`) | `Employee` |
| `POL-SEC-002` | Executive Incident Escalation and Root Key Management Policy | Security | `1.0` (`2026-01-20`, Active) | — | `Admin` |
| `POL-ENG-001` | Production Deployment and Architecture Policy | Engineering | `1.0` (`2026-02-15`, Active) | — | `Engineering` |
| `POL-MGT-001` | Management Performance Evaluation and Compensation Policy | Management | `1.0` (`2026-01-10`, Active) | — | `Manager` |
| `POL-PUB-001` | Public Website Privacy and Cookie Notice | Legal | `1.0` (`2026-01-01`, Active) | — | `Public` |
| `POL001` | Data Privacy Policy | Security / Privacy | `2.0` (`2026-01-15`, Active) | `1.0` (`2025-01-15`), `2.0` (`2026-01-15`, `policy1_v2.md`*) | `Employee` |
| `POL002` | Acceptable Use Policy | IT / Security | `2.1` (`2026-03-22`, Active) | — | `Employee` |

*\*Note: `policies/versioned/policy1_v2.md` has `status: Active` in its frontmatter, but `parse_policy_file` sets `is_current: False` because it resides in `policies/versioned/` rather than `policies/current/`.*

### Metadata Fields & Lifecycle Handling
- **Extracted Fields**: `policy_id` (from `id`), `title`, `department`, `version`, `effective_date` (from `effective_date` or `date`), `status`, `access_level` (falls back to `category` or `"Employee"`), `category`, and `is_current`.
- **Effective-Date Handling**: `effective_date` is parsed and stored in `metadata.pkl`, and returned by the baseline `src/retriever.py`, **but** `src/retriever_improved.py` does not use `effective_date` for filtering, sorting, or citation display.
- **Adding New Policies**: Place a `.md` file with frontmatter in `policies/current/` (or `policies/versioned/` for historical versions) and run `python -m src.build_index` to rebuild `faiss.index` and `metadata.pkl`.

---

## 6. Access Control and Security

### Role-Based Access Control (RBAC)
Defined in `src/retriever_improved.py` (`ACCESS_RULES`):
- `public` → `["public"]`
- `employee` → `["public", "employee"]`
- `manager` → `["public", "employee", "manager"]`
- `engineering` → `["public", "employee", "engineering"]`
- `security` → `["public", "employee", "security"]`
- `admin` → `["public", "employee", "manager", "engineering", "security", "admin"]`

Unknown roles receive `[]` (all chunks denied). Default role is `"employee"`.

### Document-Level & Retrieval-Time Filtering
- Every chunk inherits `access_level` from its policy frontmatter (lowercased at check time).
- `filter_by_access(chunks, user_role)` executes in `retrieve_improved()` **before** chunks are returned or passed to `generate_answer()`.
- Unauthorized chunks never enter the LLM prompt or `sources` list.

### API Key & Secret Management
- Secrets are loaded via `python-dotenv` (`load_dotenv()`) from `.env` (which is gitignored in `.gitignore`).
- `.env.example` provides the template without real credentials.

### Security Limitations
1. **Simulated Authentication**: `frontend/src/App.jsx` exposes `user_role` as an unauthenticated UI dropdown (`Role`), and `api.py` accepts `user_role` directly in `/api/chat`. There is no login, SSO, JWT, or session-bound identity verification.
2. **Baseline Retriever Has No RBAC**: `src/retriever.py` (`retrieve()`) and `src/query_baseline.py` perform no access control filtering.
3. **Top-K Candidate Pool Exhaustion**: `retrieve_improved` fetches `max(top_k * 4, 15)` vectors globally before RBAC filtering. If a restricted role's query matches 15+ higher-scoring chunks from unauthorized roles, authorized lower-scoring chunks could be crowded out.
4. **Prompt Injection Surface**: Policy documents are injected directly into the user prompt without delimiters escaping adversarial instructions if untrusted documents were ever indexed.

---

## 7. LLM Configuration

### Active Configuration (Verified via `.env` / `src/llm_utils.py`)
- **Primary Provider**: `openrouter` (`LLM_PRIMARY_PROVIDER=openrouter`)
  - **Model**: `nvidia/nemotron-3-ultra-550b-a55b:free` (`OPENROUTER_MODEL`)
  - **Base URL**: `https://openrouter.ai/api/v1` (`OPENROUTER_BASE_URL`)
  - **API Key Env Var**: `OPENROUTER_API_KEY` (configured in `.env`)
- **Fallback Provider**: `nvidia` (`LLM_FALLBACK_PROVIDER=nvidia`, `LLM_ENABLE_FALLBACK=true`)
  - **Model**: `nemotron-3-super-120b-a12b` (`NVIDIA_NIM_MODEL_NAME`)
  - **Base URL**: `https://integrate.api.nvidia.com/v1` (`NVIDIA_NIM_API_BASE_URL`)
  - **API Key Env Var**: `NVIDIA_NIM_API_KEY` (configured in `.env`)
- **Other Supported Providers in `src/llm_utils.py`**:
  - `openai`: `OPENAI_API_KEY`, `OPENAI_API_BASE_URL` (default `https://api.openai.com/v1`), `OPENAI_MODEL_NAME` (default `gpt-4`)
  - `anthropic`: `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL_NAME` (default `claude-3-5-sonnet-20241022`) — requires installing `anthropic` package separately.

### Initialization, Prompting, Validation, & Fallback
- **Initialization**: `_call_provider_api()` instantiates `openai.OpenAI(api_key=..., base_url=...)` per call for OpenRouter, NVIDIA NIM, and OpenAI.
- **Prompt & Parameters**: `generate_answer()` sends a single `user` message with `max_tokens=600` and `temperature=0.1`.
- **Validation**: Checks that the stripped response is non-empty and does not start with `"---"` or `"# "`.
- **Fallback Behavior**:
  1. If primary provider fails or returns empty, `call_llm_api_with_fallback()` tries the fallback provider (when `LLM_ENABLE_FALLBACK=true`).
  2. If both fail, or no API key is configured, or output validation fails, `generate_answer()` falls back to `_generate_heuristic_answer()` (`generation_method="heuristic_fallback"`), which extracts up to 3 keyword-overlapping sentences from the retrieved chunks.

---

## 8. Evaluation and Testing

### Evaluation Datasets & Scripts
- `data/evaluation/test_questions.json`: 3 questions (`Q001`–`Q003`) referencing `POL001` and `POL002` with categories (`answerable`, `version_sensitive`, `cross_document`). Used by `experiments/baseline_retrieval.py`.
- `evaluations/questions.jsonl`: Same 3 questions in JSONL format. Used by `evaluate_improved.py` and `compare_models.py`.
- `test_enterprise_e2e.py`: 13-scenario end-to-end test suite (11 query scenarios covering HR, Finance, IT, Security, historical vs. current versions, RBAC denial/grant, out-of-scope abstention, cross-policy synthesis + 2 system tests for FAISS reload and invalid-key heuristic fallback).
- `src/test_llm_connection.py`: Diagnostic test for primary and fallback LLM API connectivity.
- Other test/comparison scripts in root: `compare_retrievers.py`, `compare_models.py`, `test_acceptable_use.py`, `test_answer_generation.py`, `test_before_after.py`, `test_comprehensive.py`, `test_current.py`, `test_custom.py`, `test_custom_public.py`, `test_diagnostic.py`, `test_improved.py`, `test_improved_comprehensive.py`, `test_mock_llm.py`, `test_oot.py`, `test_phase_g.py`.

### Verified Results (Executed After Migration to FastAPI + React)
- **FastAPI + RAG Integration (`verify_api.py` via `TestClient`)**:
  - `GET /`: Served built React app (`frontend/dist/index.html`, HTTP 200).
  - `GET /api/health`: `{"status": "ok", "index_vectors": 17, "llm_configured": true, "available_roles": ["public", "employee", "manager", "engineering", "security", "admin"]}`.
  - `GET /api/examples`: Returned exactly 10 unique suggested questions.
  - `POST /api/chat` validation: Empty question and invalid `user_role` rejected with HTTP 400.
  - `POST /api/chat` (`employee`, remote work): Returned `generation_method: "llm"` via `openrouter` (`nvidia/nemotron-3-ultra-550b-a55b:free`) with 2 sources.
  - `POST /api/chat` RBAC (`employee` vs. `admin` on `POL-SEC-002`): `employee` received `abstention` with 0 sources; `admin` received `llm` answer with `POL-SEC-002` in sources.
  - `POST /api/chat` historical v1 query: Returned `llm` answer prioritizing historical versions (`POL-HR-001` v2.0, v1.0, v3.0).
  - `POST /api/chat` out-of-scope query: Returned `abstention` with 0 sources.
- **Improved Retriever Evaluation (`python evaluate_improved.py`)**: On the 3-question `evaluations/questions.jsonl` set, Recall@1 = `0.3333` (`1/3`), Recall@3 = `1.0000` (`3/3`).
- **Frontend Production Build (`npm run build` in `frontend/`)**: Succeeded cleanly (`dist/index.html`, `dist/assets/*.css`, `dist/assets/*.js`).
- **Historical Baseline (`evidence/baseline/baseline_summary.txt`)**: On `test_questions.json` (3 questions), Recall@1 = `1.0000`, Recall@3 = `1.0000`.
- **Note**: `test_enterprise_e2e.py` was not re-run in this session.

---

## 9. Project Structure

```text
EduRAG/
├── PROJECT.md                        # Primary project documentation & AI assistant guide
├── README.md                         # Project overview, setup, and architecture summary
├── requirements.txt                  # Python dependencies (includes fastapi, uvicorn[standard])
├── .env.example                      # Environment variable template (no secrets)
├── .env                              # Local environment configuration (gitignored; contains secrets)
├── .gitignore                        # Git ignore rules (ignores .env, data/, test_*.py, etc.)
├── api.py                            # FastAPI REST API + static serving for frontend/dist (port 8000)
├── demo.py                           # Interactive CLI demo using retrieve_and_answer()
├── evaluate_improved.py              # Recall@1 / Recall@3 evaluator for retrieve_improved()
├── compare_models.py                 # Compares heuristic fallback vs. configured LLM
├── compare_retrievers.py             # Compares baseline vs. improved retriever
├── test_enterprise_e2e.py            # 13-scenario E2E test suite (RBAC, versions, abstention, fallback)
├── frontend/                         # React + Vite web application
│   ├── package.json                  # Frontend dependencies (react, react-markdown, remark-gfm, rehype-sanitize, lucide-react)
│   ├── vite.config.js                # Vite config with /api proxy to http://localhost:8000
│   ├── index.html                    # HTML entry point
│   └── src/
│       ├── main.jsx                  # React root mount
│       ├── App.jsx                   # Chat UI, 10 suggested questions, RBAC role selector, Markdown & citation rendering
│       └── index.css                 # Responsive enterprise styles & Markdown typography
├── src/
│   ├── __init__.py                   # Package marker
│   ├── build_index.py                # Markdown + frontmatter ingestion, chunking, and FAISS indexing
│   ├── chunking.py                   # Word-based sliding-window text chunker
│   ├── vector_store.py               # SentenceTransformer + FAISS IndexFlatIP wrapper
│   ├── retriever.py                  # Baseline semantic retriever (no RBAC, no version resolution)
│   ├── retriever_improved.py         # Production retriever: threshold, RBAC, version resolution, LLM/heuristic answer
│   ├── llm_utils.py                  # Multi-provider LLM client with primary/fallback support
│   ├── query_baseline.py             # Interactive CLI for baseline retriever
│   └── test_llm_connection.py        # CLI diagnostic for LLM provider connectivity
├── policies/
│   ├── current/                      # 11 active policy Markdown files
│   └── versioned/                    # 6 historical/superseded policy Markdown files
├── data/
│   ├── evaluation/test_questions.json # 3-question baseline evaluation dataset
│   └── vector_store/                 # Generated faiss.index and metadata.pkl
├── evaluations/
│   └── questions.jsonl               # 3-question JSONL evaluation dataset
├── experiments/
│   └── baseline_retrieval.py         # Baseline Recall@1 and Recall@3 evaluation script
└── evidence/                         # Saved evaluation CSVs, summaries, and historical reports
```

### Backend API Endpoints (`api.py`)
- `GET /api/health` — Returns `{ status, index_vectors, llm_configured, available_roles }`.
- `GET /api/examples` — Returns `{ examples }` containing the **exact 10 predefined suggested questions**:
  1. `What is the company's remote work policy?`
  2. `How many paid annual leave days are employees entitled to?`
  3. `What are the company's travel reimbursement limits?`
  4. `What are the password security requirements?`
  5. `What should an employee do in case of a security incident?`
  6. `What are the rules for accessing production systems?`
  7. `What is the company's data protection policy?`
  8. `What are the employee code of conduct requirements?`
  9. `What is the company's working hours policy?`
  10. `What are the latest changes in the company's policies?`
- `POST /api/llm-verify` — Runs a live connectivity check against the configured primary/fallback LLM provider (`call_llm_api_with_fallback`) and returns `{ verified, status, provider, model, latency_ms, fallback_used }` (or error details).
- `POST /api/chat` — Accepts `{ question, user_role="employee", top_k=3 }`, enforces RBAC and version resolution via `retrieve_and_answer()`, and returns `{ answer, sources, generation_method, provider_info }`.

---

## 10. Setup and Execution

1. **Install Python dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
2. **Install & build the React frontend**:
   ```bash
   cd frontend
   npm install
   npm run build
   ```
3. **Configure environment variables**:
   Copy `.env.example` to `.env` and set your API keys (`OPENROUTER_API_KEY`, `NVIDIA_NIM_API_KEY`, etc.).
4. **Verify LLM connectivity (optional)**:
   ```bash
   python -m src.test_llm_connection
   ```
5. **Build / rebuild the FAISS vector index** (required after adding or editing files in `policies/`):
   ```bash
   python -m src.build_index
   ```
6. **Start the web application (Production mode — serves API + built React UI)**:
   ```bash
   python api.py
   ```
   Opens on `http://localhost:8000` (configurable via `PORT`).
7. **Or run Frontend Dev Server + Backend API separately (Development mode)**:
   - Terminal 1: `python api.py` (port `8000`)
   - Terminal 2 (in `frontend/`): `npm run dev` (port `5173`, proxies `/api` to `http://localhost:8000`)
8. **Run CLI demo**:
   ```bash
   python demo.py
   ```
9. **Run tests & evaluations**:
   ```bash
   python test_enterprise_e2e.py
   python evaluate_improved.py
   python experiments/baseline_retrieval.py
   ```

---

## 11. Current Implementation Status

| Component | Status | Details |
|---|---|---|
| Document ingestion | Partially Implemented | Ingests `.md` files with `---` frontmatter (`src/build_index.py`). `pypdf` is in `requirements.txt` but PDF/DOCX ingestion is not implemented. |
| Chunking | Implemented | Word-based sliding window (`chunk_size=500`, `overlap=100`) in `src/chunking.py`. |
| Embeddings | Implemented | `sentence-transformers/all-MiniLM-L6-v2` (384-dim) with L2 normalization in `src/vector_store.py`. |
| Vector search | Implemented | `faiss.IndexFlatIP` cosine similarity search with in-memory singleton caching in `src/retriever_improved.py`. |
| Metadata filtering | Partially Implemented | `access_level` filtering and `is_current`/`status` version resolution are implemented; general metadata filtering (department, effective_date) is not exposed. |
| Version handling | Implemented | `resolve_policy_versions()` prefers active versions by default and prioritizes historical/superseded versions when historical keywords appear in the query. |
| Access control | Partially Implemented | Pre-LLM RBAC (`filter_by_access`) is implemented for 6 roles, but UI role selection (`frontend/src/App.jsx`) is an unauthenticated dropdown simulation. |
| LLM integration | Implemented | `src/llm_utils.py` supports OpenRouter (primary), NVIDIA NIM (fallback), OpenAI, and Anthropic, with `heuristic_fallback` on failure. |
| Output validation | Partially Implemented | Basic checks for non-empty response and rejection of leading `---` or `# `; frontend renders sanitized Markdown via `react-markdown` + `remark-gfm` + `rehype-sanitize`. |
| Citations | Implemented | Returns `policy_id`, `title`, `department`, `version`, `status`, `access_level`, `similarity_score`, and `text_preview` in `sources`, rendered as citation cards in the React UI. |
| Evaluation | Partially Implemented | Retrieval scripts (`experiments/baseline_retrieval.py`, `evaluate_improved.py`) use only a 3-question legacy dataset (`POL001`/`POL002`); `evaluate_improved.py` verified (`Recall@1=0.3333`, `Recall@3=1.0000`). `test_enterprise_e2e.py` covers 13 E2E scenarios. |
| Frontend | Implemented | React + Vite web UI (`frontend/`) connected to FastAPI (`api.py`), featuring chat history, clear chat, 10 suggested questions, RBAC role selector, loading/error states, sanitized Markdown rendering, and citation cards. |

---

## 12. Known Issues and Pending Work

### Confirmed Issues (Observed in Code & Data)
1. **Unused `pypdf` Dependency**: `requirements.txt` includes `pypdf`, but `src/build_index.py` only processes `.md` files.
2. **Legacy 3-Question Evaluation Set**: `data/evaluation/test_questions.json` and `evaluations/questions.jsonl` only test 3 questions on `POL001`/`POL002` (with 0 `out_of_scope` and 0 `access_control` items), leaving the newer `POL-HR-*`, `POL-FIN-*`, `POL-IT-*`, `POL-SEC-*`, `POL-ENG-*`, `POL-MGT-*`, and `POL-PUB-*` policies uncovered by Recall@K evaluation.
3. **Placeholder CSV Output in `evaluate_improved.py`**: `evaluate_improved.py` writes only a header row to `evidence/improved/improved_retrieval_results.csv` and prints `(placeholder)`.
4. **Inconsistent Frontmatter in `policies/versioned/policy1_v2.md`**: Marked `status: Active` despite living in `policies/versioned/` (mitigated by `is_current: False` based on directory path).
5. **Unauthenticated RBAC Simulation**: `frontend/src/App.jsx` and `api.py` trust the user-selected role without authentication.
6. **`effective_date` Unused in Improved Retriever**: Extracted at index time but ignored during retrieval, sorting, and citation formatting in `src/retriever_improved.py`.
7. **`anthropic` Package Missing from `requirements.txt`**: `src/llm_utils.py` supports `provider_name == "anthropic"`, but `anthropic` is not listed in `requirements.txt`.
8. **Duplicate `logging.basicConfig` Calls**: Several modules in `src/` call `logging.basicConfig` at import time.

### Suspected / Historical Issues
- **NVIDIA NIM Fallback 404 / Availability**: `VERIFICATION_COMPLETE.md` notes that the NVIDIA NIM fallback provider previously returned 404 errors during testing (not re-tested in this session).
- **OpenRouter Free-Tier Latency**: `README.md` notes 5–15s cold-start latency on `nvidia/nemotron-3-ultra-550b-a55b:free` during peak hours.

### Recommended Next Steps
- Expand `data/evaluation/test_questions.json` / `evaluations/questions.jsonl` to cover all 11 active policies, RBAC boundaries, version conflicts, and out-of-scope queries, and complete the per-question CSV export in `evaluate_improved.py`.
- Replace the UI RBAC dropdown with authenticated session roles before any production deployment.
- Either implement PDF ingestion in `src/build_index.py` or remove unused `pypdf` from `requirements.txt`.

---

## 13. Instructions for Future AI Coding Assistants

- **ALWAYS read `PROJECT.md` before making changes to PolicyRAG.**
- Treat this file as the primary project context.
- Do not unnecessarily scan the entire repository when this file already answers the question.
- Inspect individual source files only when required to verify or modify implementation.
- Do not blindly rewrite existing working functionality.
- Preserve the existing architecture unless a change is justified.
- Do not introduce unnecessary dependencies or technologies.
- Never hardcode API keys or credentials.
- Do not claim that a feature works unless it has been verified.
- Do not replace real LLM functionality with hardcoded or heuristic responses without explicit approval.
- Maintain backward compatibility wherever practical.
- Run relevant tests after making changes.
- **Update `PROJECT.md` immediately after any code, configuration, dependency, or policy change.**
