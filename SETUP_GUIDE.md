# Chronos AI - Complete Setup Guide

This guide will walk you through setting up Chronos AI from scratch, including all dependencies and services.

## Table of Contents
1. [Prerequisites](#prerequisites)
2. [Backend Setup](#backend-setup)
3. [Frontend Setup](#frontend-setup)
4. [LLM Configuration](#llm-configuration)
5. [Optional Services](#optional-services)
6. [First Run](#first-run)
7. [Verification](#verification)

---

## Prerequisites

### Required Software

- **Python 3.11+**
- **Node.js 18+** and npm
- **Git**

### Optional (for enhanced features)

- **Docker** (for Qdrant, Neo4j, etc.)
- **Neo4j Desktop** (alternative to Docker)
- **Ollama** (for local LLM)

---

## Backend Setup

### 1. Clone and Navigate to Project

```bash
git clone <repository-url>
cd chronos-ai
```

### 2. Create Python Virtual Environment

```bash
# Create virtual environment
python -m venv .venv

# Activate it
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
# Core dependencies
pip install -r requirements.txt

# Development dependencies (optional)
pip install -r requirements-dev.txt

# Evaluation dependencies (optional, for analytics)
pip install ragas deepeval datasets langchain-openai
```

### 4. Configure Environment Variables

```bash
# Copy example configuration
cp .env.example .env

# Edit .env with your preferred editor
# Key settings to configure:
```

**Minimum Configuration (`.env`):**
```bash
# Application
APP_NAME="Chronos AI"
APP_ENV="development"
DEBUG=true

# Server
HOST="0.0.0.0"
PORT=8000

# Security - CHANGE THIS IN PRODUCTION!
JWT_SECRET_KEY="your-secure-random-string-here"

# LLM Configuration
# Option 1: Using Groq (recommended for quick start)
LLM_API_URL="https://api.groq.com/openai/v1"
LLM_API_KEY="your-groq-api-key-here"
LLM_MODEL="llama-3.1-8b-instant"

# Option 2: Using Ollama (local)
# LLM_API_URL="http://localhost:11434/v1"
# LLM_API_KEY="mock-key"
# LLM_MODEL="llama3.1"

# Database
DATABASE_URL="sqlite+aiosqlite:///./chronos_dev.db"

# Optional services (set to false if not using)
QDRANT_URL="http://localhost:6333"
NEO4J_URI="bolt://localhost:7687"
NEO4J_PASSWORD="chronos_secret"
MLFLOW_ENABLED=false
EVAL_ENABLED=true
```

### 5. Generate Secure JWT Secret

```bash
# Generate a secure random key
python -c "import secrets; print(secrets.token_hex(32))"

# Copy the output and paste it as JWT_SECRET_KEY in .env
```

### 6. Initialize Database

```bash
# Database will be created automatically on first run
# Verify it works:
python -c "from src.infrastructure.database import db; print('Database config OK')"
```

---

## Frontend Setup

### 1. Navigate to Frontend Directory

```bash
cd frontend
```

### 2. Install Dependencies

```bash
npm install
```

### 3. Configure Environment (Optional)

The frontend uses `http://localhost:8000` by default. To change this:

```bash
# Create .env.local
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
```

### 4. Return to Project Root

```bash
cd ..
```

---

## LLM Configuration

You have three main options for LLM:

### Option 1: Groq Cloud API (Recommended for Quick Start)

**Pros:** Fast, free tier available, no local setup
**Cons:** Requires internet, rate limits

```bash
# 1. Get API key from https://console.groq.com/
# 2. Update .env:
LLM_API_URL="https://api.groq.com/openai/v1"
LLM_API_KEY="gsk_YOUR_API_KEY_HERE"
LLM_MODEL="llama-3.1-8b-instant"
```

### Option 2: Ollama (Local, Privacy-First)

**Pros:** Runs locally, private, free
**Cons:** Requires good hardware, slower than cloud

```bash
# 1. Install Ollama
# Windows/Mac: Download from https://ollama.ai/download
# Linux: curl -fsSL https://ollama.ai/install.sh | sh

# 2. Pull model
ollama pull llama3.1

# 3. Verify it's running
curl http://localhost:11434/api/tags

# 4. Update .env:
LLM_API_URL="http://localhost:11434/v1"
LLM_API_KEY="mock-key"
LLM_MODEL="llama3.1"
```

### Option 3: vLLM (High Performance Server)

**Pros:** Fastest inference, production-ready
**Cons:** Complex setup, requires GPU

```bash
# 1. Install vLLM
pip install vllm

# 2. Start server
python -m vllm.entrypoints.openai.api_server \
  --model meta-llama/Meta-Llama-3.1-8B-Instruct \
  --port 8001

# 3. Update .env:
LLM_API_URL="http://localhost:8001/v1"
LLM_API_KEY="mock-key"
LLM_MODEL="meta-llama/Meta-Llama-3.1-8B-Instruct"
```

---

## Optional Services

These services enhance Chronos AI but are not required for basic functionality.

### Qdrant (Vector Database)

**Provides:** Faster vector search, production-ready storage

```bash
# Using Docker (recommended)
docker run -d \
  --name qdrant \
  -p 6333:6333 \
  -v qdrant_storage:/qdrant/storage \
  qdrant/qdrant:latest

# Verify it's running
curl http://localhost:6333/collections
```

**Update `.env`:**
```bash
QDRANT_URL="http://localhost:6333"
QDRANT_COLLECTION="chronos_chunks"
```

### Neo4j (Knowledge Graph)

**Provides:** Entity relationships, graph-based retrieval

```bash
# Using Docker
docker run -d \
  --name neo4j \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/chronos_secret \
  -v neo4j_data:/data \
  neo4j:latest

# Access Neo4j Browser at http://localhost:7474
# Login: neo4j / chronos_secret
```

**Update `.env`:**
```bash
NEO4J_URI="bolt://localhost:7687"
NEO4J_USER="neo4j"
NEO4J_PASSWORD="chronos_secret"
NEO4J_DATABASE="neo4j"
```

### MLflow (Experiment Tracking)

**Provides:** Evaluation history, metrics tracking

```bash
# Install MLflow
pip install mlflow

# Start server (in a separate terminal)
mlflow server --host 0.0.0.0 --port 5001

# Access UI at http://localhost:5001
```

**Update `.env`:**
```bash
MLFLOW_ENABLED=true
MLFLOW_TRACKING_URI="http://localhost:5001"
```

### Prometheus + Grafana (Monitoring)

**Provides:** Real-time metrics, dashboards

```bash
# Using docker-compose (provided in deployment/)
cd deployment
docker-compose up -d prometheus grafana

# Access:
# Prometheus: http://localhost:9090
# Grafana: http://localhost:3001 (admin/admin)
```

---

## First Run

### 1. Start Backend

```bash
# In project root, with virtual environment activated
python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

**You should see:**
```
INFO:     Uvicorn running on http://0.0.0.0:8000
INFO:     Starting Chronos AI v0.7.0...
INFO:     SQLite database initialized.
INFO:     Qdrant vector store initialized.  # or warning if not running
INFO:     Neo4j Knowledge Graph client initialized.  # or warning if not running
```

### 2. Start Frontend (New Terminal)

```bash
cd frontend
npm run dev
```

**You should see:**
```
▲ Next.js 14.x
- Local:        http://localhost:3000
- Network:      http://192.168.x.x:3000
```

### 3. Access Application

Open your browser and navigate to:
```
http://localhost:3000
```

---

## Verification

### Step 1: Register Account

1. Click "Sign Up" on the login page
2. Enter email and password
3. You should be automatically logged in

### Step 2: Upload a Document

1. Navigate to "Documents" page
2. Click "Upload" button
3. Select a PDF, DOCX, TXT, or MD file
4. Wait for upload to complete
5. Document should show status "ready"

### Step 3: Test Chat

1. Navigate to "Chat" page
2. Type a question: "What is in my documents?"
3. You should see a streaming response
4. Citations should appear below the answer

### Step 4: Test Graph (if Neo4j running)

1. Navigate to "Graph Explorer"
2. Upload a document first (if not done)
3. Click "Index Graph" on the document
4. Wait for indexing to complete
5. Search for entities in Graph Explorer

### Step 5: Test Analytics (optional)

1. Navigate to "Analytics" page
2. Click "Run Evaluation"
3. Wait for evaluation to complete
4. Scores should appear

---

## Troubleshooting Common Setup Issues

### Backend won't start

**Check:**
- Python version: `python --version` (should be 3.11+)
- Dependencies installed: `pip list | grep fastapi`
- Port 8000 not in use: `lsof -i :8000` (Mac/Linux) or `netstat -ano | findstr :8000` (Windows)

**Solution:**
```bash
# Kill process using port 8000 and restart
```

### Frontend won't start

**Check:**
- Node version: `node --version` (should be 18+)
- Dependencies installed: `ls node_modules`
- Port 3000 not in use

**Solution:**
```bash
# Delete node_modules and reinstall
rm -rf node_modules package-lock.json
npm install
```

### Chat not responding

**Check:**
1. Backend running and accessible
2. LLM API key is valid (if using Groq)
3. LLM service is running (if using Ollama)

**Test LLM:**
```bash
# For Groq
curl -H "Authorization: Bearer YOUR_API_KEY" \
  https://api.groq.com/openai/v1/models

# For Ollama
curl http://localhost:11434/api/tags
```

### Upload fails

**Check:**
1. Upload directory exists: `mkdir -p uploads`
2. Directory is writable: `chmod 755 uploads`
3. File size within limit (default 50MB)

### Graph shows nothing

**Check:**
1. Neo4j is running: `docker ps | grep neo4j`
2. Documents are indexed (click "Index Graph" button)
3. Wait for indexing to complete (check backend logs)

---

## Production Deployment

For production deployment, see:
- `deployment/` directory for Docker Compose setup
- Update `.env` with production values:
  - Set `APP_ENV="production"`
  - Set `DEBUG=false`
  - Use strong JWT_SECRET_KEY
  - Use production database URLs
  - Enable HTTPS

---

## Next Steps

After successful setup:

1. **Upload documents:** Start with a few test documents
2. **Test retrieval:** Ask questions about your documents
3. **Explore graph:** If using Neo4j, index documents and explore relationships
4. **Configure settings:** Adjust retrieval strategy, temperature, etc.
5. **Set up monitoring:** Configure Prometheus/Grafana for production
6. **Run evaluations:** Test RAG quality with evaluation pipeline

---

## Getting Help

- **Troubleshooting Guide:** See `TROUBLESHOOTING.md`
- **API Documentation:** http://localhost:8000/docs (when backend is running)
- **Architecture:** See `docs/architecture.md`
- **Backend logs:** Check uvicorn console output
- **Frontend logs:** Check browser console (F12)

---

**Last Updated:** 2026-07-03
**Version:** 0.7.0
