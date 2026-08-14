# 🤖 Chronos AI - Enterprise RAG System with Agentic Workflows

<div align="center">

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-green.svg)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-16.2-black.svg)](https://nextjs.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

**Enterprise-grade Retrieval-Augmented Generation (RAG) system with LangGraph agentic reasoning, advanced hybrid search, and knowledge graph integration.**

[Features](#-key-features) • [Quick Start](#-quick-start) • [Architecture](#-architecture) • [Documentation](#-documentation) • [Contributing](#-contributing)

</div>

---

## 🎯 Overview

Chronos AI is a **production-ready, full-stack RAG platform** that combines advanced AI/ML techniques to provide accurate, grounded responses from your documents. Built with **Clean Architecture** principles, it features:

- 🔍 **3-Stage Hybrid Retrieval** (Dense + Sparse + Reranking)
- 🤖 **LangGraph Agentic Workflows** with intelligent self-reflection
- 🕸️ **Knowledge Graph Integration** via Neo4j
- 📊 **Real-time Monitoring** with Prometheus & Grafana
- 🔐 **Enterprise Security** (JWT, RBAC, audit logging)
- ⚡ **High Performance** (<1s retrieval latency)

---

## ✨ Key Features

### 🧠 **Advanced AI/ML**
- **Hybrid Search**: Combines semantic (BGE embeddings) and lexical (BM25) search with cross-encoder reranking
- **Agentic Reasoning**: Multi-step workflows with reflection, intelligent retry logic, and dynamic strategy selection
- **Knowledge Graphs**: Entity extraction and graph-augmented retrieval for complex queries
- **Streaming Responses**: Real-time token generation with Server-Sent Events (SSE)

### 🏗️ **Enterprise Architecture**
- **Clean Architecture**: 4-layer separation (Presentation → Application → Domain → Infrastructure)
- **Async/Await**: Non-blocking I/O for high concurrency
- **Type Safety**: Pydantic V2 models with complete type checking
- **Observability**: Structured logging, distributed tracing, Prometheus metrics

### 🗄️ **Multi-Database Stack**
- **SQLite**: User data and conversation history storage
- **Qdrant**: Vector embeddings with HNSW indexing
- **Neo4j**: Knowledge graph for entity relationships

### 📈 **Monitoring & Evaluation**
- **40+ Prometheus Metrics** across 8 categories
- **Grafana Dashboards** for real-time system health and performance
- **MLflow Integration** for experiment tracking
- **RAGAS & DeepEval** for RAG quality assessment

---

## 🚀 Quick Start

### Prerequisites
- Python 3.12+
- Node.js 18+
- Docker (optional, for services)

### 1️⃣ Clone & Configure
```bash
git clone https://github.com/kaiwan-ux/chronos-ai.git
cd chronos-ai

# Configure environment
cp .env.example .env
# Edit .env with your LLM API key (Groq, OpenAI, or Ollama)
```

### 2️⃣ Start Backend
```bash
# Install dependencies
pip install -r requirements.txt

# Run server
python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```
🌐 API Docs: http://localhost:8000/docs

### 3️⃣ Start Frontend
```bash
cd frontend
npm install
npm run dev
```
🌐 App: http://localhost:3000

### 4️⃣ Optional: Start Services
```bash
# Vector database
docker run -d --name qdrant -p 6333:6333 qdrant/qdrant:latest

# Knowledge graph
docker run -d --name neo4j -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/chronos_secret neo4j:latest
```

---

## 🏛️ Architecture

### Technology Stack

| Layer | Technologies |
|-------|-------------|
| **Frontend** | Next.js 16, React 19, Tailwind CSS, TanStack Query |
| **Backend** | FastAPI, Python 3.12, SQLAlchemy, Pydantic V2 |
| **AI/ML** | LangChain, LangGraph, Sentence Transformers, BM25 |
| **Databases** | SQLite, Qdrant (vector), Neo4j (graph) |
| **LLM** | Groq API (Llama 3.1), OpenAI-compatible |
| **Monitoring** | Prometheus, Grafana, MLflow |
| **DevOps** | Docker, GitHub Actions, Pre-commit |

### System Flow

```
User Query → Router → Retrieval (Hybrid Search) → Reranking
    ↓
Reflection (Quality Check) → Generation (LLM) → Response
    ↓
Optional: Knowledge Graph Augmentation
```

### Directory Structure
```
chronos-ai/
├── src/                    # Backend source code
│   ├── presentation/       # API endpoints & schemas
│   ├── application/        # Business logic & services
│   ├── domain/            # Core entities & interfaces
│   └── infrastructure/    # Database & external services
├── frontend/              # Next.js application
├── tests/                 # Unit & integration tests
├── deployment/            # Docker & compose configs
└── docs/                  # Architecture & API docs
```

---

## 📊 Performance Metrics

- ⚡ **Retrieval Latency**: <1 second (hybrid search + reranking)
- 🎯 **Context Window**: 131K tokens (Llama 3.1)
- 📦 **Chunk Size**: 1200 characters with 200 overlap
- 🔍 **Search Strategy**: 12-chunk context from hybrid fusion
- 📈 **Concurrent Requests**: Handles 100+ with async I/O

---

## 📚 Documentation

| Document | Description |
|----------|-------------|
| [Architecture Guide](docs/architecture.md) | System design & data flow |
| [API Documentation](docs/api.md) | Endpoint specifications |
| [Setup Guide](SETUP_GUIDE.md) | Detailed installation |
| [Troubleshooting](TROUBLESHOOTING.md) | Common issues & solutions |
| [Monitoring Guide](MONITORING_SETUP_GUIDE.md) | Prometheus & Grafana setup |

---

## 🧪 Testing

```bash
# Run all tests
pytest

# With coverage
pytest --cov=src --cov-report=html

# Specific test categories
pytest tests/unit/
pytest tests/integration/
```

---

## 🐳 Docker Deployment

```bash
# Start full stack (API, Qdrant, Neo4j, Prometheus, Grafana)
cd deployment
docker-compose up -d

# Check status
docker-compose ps

# View logs
docker-compose logs -f
```

**Access Points:**
- Frontend: http://localhost:3000
- API: http://localhost:8000
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3001 (admin/chronos_grafana_secret)

---

## 🛠️ Development

### Pre-commit Hooks
```bash
pip install pre-commit
pre-commit install
```

### Code Quality
```bash
# Format code
black src/ tests/
isort src/ tests/

# Lint
ruff check src/ tests/

# Type checking
mypy src/
```

---

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## 🙏 Acknowledgments

- **LangChain** & **LangGraph** for agentic orchestration
- **FastAPI** for the amazing web framework
- **Qdrant** for vector search capabilities
- **Neo4j** for graph database technology
- **Groq** for lightning-fast LLM inference

---

## 📧 Contact

**Project Maintainer**: [@kaiwan-ux](https://github.com/kaiwan-ux)

**Repository**: [https://github.com/kaiwan-ux/chronos-ai](https://github.com/kaiwan-ux/chronos-ai)

---

<div align="center">

**⭐ If you find this project useful, please consider giving it a star! ⭐**

Made with ❤️ for the AI community

</div>
