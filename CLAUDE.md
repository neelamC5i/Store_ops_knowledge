# Store Operations Knowledge Assistant - Project Guide

## Project Overview

**Store Operations Knowledge Assistant** is a RAG (Retrieval-Augmented Generation) system that helps store employees find answers about procedures, promotions, and safety rules. It uses FastAPI for the backend and React for the frontend, with a vector database (Chroma) for semantic search.

**Current Status:** ✅ Production-ready with enhancements

---

## Architecture

### Tech Stack
- **Backend:** FastAPI (Python) + SQLite + Chroma vector DB
- **Frontend:** React + Vite + Axios
- **LLM:** Groq API (with Ollama fallback)
- **Embeddings:** Sentence-Transformers (all-MiniLM-L6-v2)
- **Search:** Hybrid (vector + BM25 keyword search)

### Directory Structure
```
project-root/
├── backend/              # FastAPI backend
│   ├── app/
│   │   ├── api/         # REST endpoints (auth, admin, chat)
│   │   ├── core/        # Config, logging
│   │   ├── generation/  # RAG response generation
│   │   ├── ingestion/   # Document upload pipeline
│   │   ├── retrieval/   # Search & ranking
│   │   ├── llm/         # LLM provider abstraction
│   │   ├── models/      # Data schemas
│   │   └── storage/     # Database & vector store
│   └── requirements.txt
│
├── frontend/            # React SPA
│   ├── src/
│   │   ├── pages/      # Login, Admin, Employee layouts
│   │   ├── components/ # Reusable UI components
│   │   ├── services/   # API client
│   │   ├── context/    # Auth state
│   │   └── styles/     # CSS styling
│   └── package.json
│
├── data/               # Shared data (SQLite, Chroma, documents)
├── scripts/            # Utilities (seed data, etc.)
├── evaluation/         # Golden dataset & evaluation
├── tests/              # Pytest suite
└── docs/              # Documentation
```

---

## Core Conventions

### Backend (Python)
1. **No External Changes to Business Logic**
   - Chunking, embedding, retrieval algorithms: unchanged
   - RAG confidence formula: unchanged
   - LLM provider abstraction: unchanged
   - All existing tests must pass

2. **Path Resolution**
   - All paths resolve from project root (via `BASE_DIR` in config)
   - Supports running from any directory: `backend/`, project root, etc.
   - Use `_resolve_path()` helper for relative paths in `.env`

3. **Database**
   - SQLite: `data/sqlite/store_ops.db`
   - Vector Store (Chroma): `data/vector_index/`
   - Original files: `data/originals/`

4. **Configuration**
   - Load from `.env` file (project root)
   - All config goes through `app.core.config.settings`
   - Environment variables override defaults

5. **API Endpoints**
   - Auth: `/auth/login`, `/auth/logout`
   - Admin: `/admin/*` (upload, approve, delete, kb-stats, documents)
   - Chat: `/chat/ask` (question answering)
   - Health: `/health`

6. **Error Handling**
   - Log all exceptions with context
   - Return user-friendly HTTP errors
   - Never expose internal paths/details in error messages

### Frontend (React)
1. **Architecture**
   - Component-based, React Router for navigation
   - AuthContext for global state
   - Axios for API calls with auto-token injection
   - localStorage for session persistence

2. **File Organization**
   - Components: reusable UI elements
   - Pages: full-page layouts (Login, Admin, Employee)
   - Services: API client wrappers
   - Styles: CSS modules per component

3. **State Management**
   - Global: AuthContext (user, token)
   - Local: component state for UI
   - Persistent: conversation_id in localStorage

4. **API Integration**
   - Base URL: `http://localhost:8000`
   - All requests include authorization token
   - Error responses trigger auto-logout on 401

5. **UI/UX Guidelines**
   - Show loading states during operations
   - Display error messages clearly
   - Use emojis for visual indicators (only where semantic)
   - Responsive design (works at phone width)

---

## Running the Application

### Prerequisites
```bash
# Python 3.8+
# Node.js 16+
# GROQ_API_KEY in .env (or use Ollama for offline)
```

### Development Setup
```bash
# Backend
cd backend
pip install -r requirements.txt

# Frontend
cd frontend
npm install
```

### Starting Services
```bash
# Terminal 1: Backend
cd backend
PYTHONPATH=.. uvicorn app.main:app --reload

# Terminal 2: Frontend
cd frontend
npm run dev

# Terminal 3 (optional): Monitor logs
cd backend
tail -f app.log
```

### Demo Credentials
- **Admin:** `admin/admin123`
- **Employee:** `employee/employee123`
- Defined in `credentials.json` (SHA-256 hashed)

---

## Key Features

### Admin Panel
- **Dashboard:** KB statistics (document counts, version statuses)
- **Documents:** Upload, validate, extract, review metadata
- **Knowledge Base:** Browse, filter, search, delete documents
- All operations trigger ingestion pipeline (chunking, embedding, indexing)

### Employee Panel
- **Chat Interface:** Ask questions about procedures, promotions, safety
- **Hybrid Search:** Vector similarity + keyword search (BM25)
- **Citations:** Show which documents informed the answer
- **Confidence Scoring:** Display how confident the system is
- **Conversation History:** Full persistence across sessions
- **Feedback:** Rate answers as helpful/not helpful

---

## Important Implementation Details

### Confidence Threshold
- **Current:** 0.65 (in `.env`)
- **Purpose:** Refuse low-confidence answers
- **Weights:** Relevance (50%) > Coverage (25%) > Date Validity (15%) > Source Consistency (10%)
- **Minimum relevance score:** 0.5 required for top chunk

### Upload Processing
- **Validation:** File type, size, corruption checks
- **Extraction:** PDF/DOCX/TXT text + metadata
- **Metadata:** Category, version, effective date (LLM-proposed, admin-reviewed)
- **Chunking:** Section-aware chunking with page numbers
- **Embedding:** Local generation (Sentence-Transformers)
- **Indexing:** Vector store + SQLite chunks table

### Retrieval Pipeline
1. Intent classification (category: Procedures/Promotions/Safety/Unknown)
2. Sub-corpus routing (search relevant categories only)
3. Date filtering (current = active versions, past = which version was active then)
4. Hybrid search (vector + BM25, merged via RRF)
5. Evidence evaluation (relevance, coverage, date validity, source consistency)
6. Confidence calculation (weighted formula)
7. Answer/refuse decision (threshold-based)

---

## Testing

### Run Tests
```bash
cd backend
PYTHONPATH=.. pytest ../tests -v
```

### Test Coverage
- Phase 1: Document upload validation
- Phase 2: Chunking and embedding
- Phase 3: Retrieval and ranking
- Phase 4: Confidence and refusal
- Phase 5: Chat history and feedback
- Phase 6: Evaluation metrics
- Phase 7: Error handling

### Golden Dataset
```bash
cd backend
PYTHONPATH=.. python ../scripts/seed_sample_documents.py
PYTHONPATH=.. python ../evaluation/run_evaluation.py
```

---

## Common Tasks

### Adding a New Admin Feature
1. Create backend endpoint in `app/api/admin.py`
2. Add Pydantic schema in `app/models/api_schemas.py`
3. Create React component in `frontend/src/components/`
4. Add service method in `frontend/src/services/api.js`
5. Wire component into `frontend/src/pages/AdminLayout.jsx`
6. Test end-to-end

### Improving Response Relevance
1. Adjust `CONFIDENCE_THRESHOLD` in `.env`
2. Modify weights in `app/generation/confidence.py`
3. Adjust relevance evaluation in `app/generation/evidence_evaluator.py`
4. Test with golden dataset
5. Measure impact on refusal rate

### Debugging Chat Issues
1. Check backend logs: `PYTHONPATH=.. python -c "from app.llm.provider_interface import get_provider; print(get_provider())"`
2. Verify LLM connectivity: Test `/health` endpoint
3. Check vector store: Look for chunks in Chroma
4. Review confidence formula: Ensure threshold is reasonable
5. Check conversation history: Verify messages in SQLite

---

## Known Issues & Workarounds

### Issue: "LLM provider not responding"
- **Cause:** GROQ_API_KEY not set or network issue
- **Fix:** Set `GROQ_API_KEY` in `.env`, or switch to Ollama offline
- **Check:** `curl http://localhost:8000/health`

### Issue: "Vector store empty after upload"
- **Cause:** Chunking or embedding failed silently
- **Fix:** Check backend logs for errors during approval step
- **Check:** Verify embeddings generated: `python -c "from app.ingestion.embedding import embed_query; print(embed_query('test'))"`

### Issue: "Responses from wrong document"
- **Cause:** Confidence threshold too low, relevance scoring weak
- **Fix:** Increase `CONFIDENCE_THRESHOLD` in `.env` (from 0.65 to 0.7)
- **Check:** Verify relevance scores in top-3 retrieved chunks

### Issue: "Chat history not persisting"
- **Cause:** localStorage cleared, or conversation_id not saved
- **Fix:** Clear browser cache, check localhost:3000 in DevTools Storage
- **Check:** Verify conversation saved in SQLite: `SELECT * FROM conversations;`

---

## Before Committing

### Code Quality Checklist
- [ ] No commented-out code
- [ ] No debug print statements
- [ ] No hardcoded values (use config)
- [ ] Imports organized (stdlib, third-party, local)
- [ ] Functions have docstrings (what, not how)
- [ ] Error messages are user-friendly

### Testing Checklist
- [ ] Existing tests still pass
- [ ] New features tested end-to-end
- [ ] Edge cases considered (empty input, missing data, etc.)
- [ ] Performance acceptable (< 3s for most operations)

### Documentation Checklist
- [ ] README updated if needed
- [ ] API endpoint documented in code
- [ ] Complex logic explained in docstring
- [ ] Breaking changes noted in commit message

---

## Deployment

### Production Checklist
- [ ] GROQ_API_KEY set in environment
- [ ] CORS configured for frontend domain
- [ ] Database backups enabled
- [ ] Vector store snapshots taken
- [ ] SSL/HTTPS enabled
- [ ] Rate limiting configured
- [ ] Logging and monitoring set up
- [ ] Error tracking (Sentry/similar) enabled

### Database Migration
- [ ] Schema changes backwards-compatible
- [ ] Rollback plan documented
- [ ] Tested on staging environment
- [ ] Backup taken before migration

---

## Useful Commands

```bash
# Backend health check
curl http://localhost:8000/health

# View API docs
curl http://localhost:8000/docs

# Inspect database
sqlite3 data/sqlite/store_ops.db ".tables"
sqlite3 data/sqlite/store_ops.db "SELECT COUNT(*) FROM chunks;"

# Check vector store
python -c "from app.storage.vector_store import get_collection; c = get_collection(); print(c.count())"

# Seed sample data
cd backend && PYTHONPATH=.. python ../scripts/seed_sample_documents.py

# Run evaluation
cd backend && PYTHONPATH=.. python ../evaluation/run_evaluation.py

# View backend logs
tail -f app.log

# Check frontend build
cd frontend && npm run build
```

---

## Performance Targets

- Upload/approval: < 60 seconds for average document
- Q&A response: < 5 seconds for 99th percentile
- Chat history load: < 1 second
- Page refresh: < 2 seconds
- Search results: < 2 seconds

---

## Contact & Support

For questions or issues:
1. Check BUGFIXES_COMPLETED.md (known issues & fixes)
2. Check ENHANCEMENTS_COMPLETED.md (recent features)
3. Check tests/ for usage examples
4. Check app/ module docstrings for implementation details

---

**Last Updated:** 2026-10-07
**Version:** 1.0 (Production-ready)
