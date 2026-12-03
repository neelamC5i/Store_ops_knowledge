# Store Operations Knowledge Assistant - Backend (FastAPI)

This is the FastAPI backend for the Store Operations Knowledge Assistant, a RAG system for store operations knowledge management.

## Setup

### Install Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### Configuration

Copy the `.env` file from the project root or create one with required variables:

```bash
# In backend/ directory
cp ../.env .env
# Or copy from project root and ensure it's in the same location when running
```

Environment variables:
- `LLM_PROVIDER`: "groq" or "ollama"
- `GROQ_API_KEY`: Your Groq API key
- `OLLAMA_BASE_URL`: Ollama server URL (if using Ollama)
- `SQLITE_DB_PATH`: Path to SQLite database (relative to project root)
- `EMBEDDING_MODEL_NAME`: Sentence transformer model
- `VECTOR_DB_BACKEND`: "chroma" (default)
- And others (see `.env.example` in project root)

## Running the Backend

### Development

```bash
# From backend directory, with PYTHONPATH set to include project root
cd backend
export PYTHONPATH=..
uvicorn app.main:app --reload
```

On Windows PowerShell:
```powershell
cd backend
$env:PYTHONPATH = ".."
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`
Swagger docs at `http://localhost:8000/docs`

### Production

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## API Endpoints

### Authentication
- `POST /auth/login` - Login with credentials
- `POST /auth/logout` - Logout (invalidate token)

### Admin Operations
- `POST /admin/upload` - Upload document file
- `POST /admin/documents/{pending_id}/approve` - Approve upload
- `POST /admin/documents/{pending_id}/reject` - Reject upload
- `GET /admin/kb-stats` - Get KB statistics
- `GET /admin/documents` - List documents with filters

### Chat
- `POST /chat/ask` - Ask a question
- `POST /chat/ask-stream` - Ask with streaming response
- `GET /chat/conversations/{id}/messages` - Get conversation history
- `POST /chat/conversations/{message_id}/feedback` - Submit feedback

### Health
- `GET /health` - Health check
- `GET /` - Root info endpoint

## Project Structure

```
backend/
├── app/
│   ├── main.py                  # FastAPI app initialization
│   ├── api/                     # API route handlers
│   │   ├── auth.py
│   │   ├── admin.py
│   │   ├── chat.py
│   │   └── health.py
│   ├── core/                    # Configuration & logging
│   ├── generation/              # Response generation logic
│   ├── ingestion/               # Document ingestion pipeline
│   ├── llm/                     # LLM provider abstraction
│   ├── models/                  # Data models & schemas
│   ├── retrieval/               # Search & retrieval logic
│   └── storage/                 # Database & file storage
├── requirements.txt
└── README.md
```

## Notes

- All business logic from the original Streamlit application is preserved
- Database and vector store remain in `../data/` (project root)
- Configuration paths are relative to project root
- In-memory token storage is used for simplicity (upgrade to JWT/Redis in production)
- Pending uploads are stored in-memory (upgrade to database in production)
