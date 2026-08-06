# Chronos AI - Enterprise Backend Foundation

Chronos AI is an enterprise-grade AI platform. This repository contains the production-ready **Backend Foundation**, designed using **Clean Architecture** principles to separate core business rules from infrastructure delivery frameworks.

This phase establishes a robust foundation for configurations, structured logging, JWT authentication skeletons, repository patterns, dependency injections, testing suites, CI workflows, and container virtualization, preparing the platform for future AI scale.

---

## Key Features & Technologies

- **Architectural Separation**: Implements Clean Architecture with distinct Presentation, Application, Domain, and Infrastructure layers.
- **API Framework**: Built using **FastAPI** with **Pydantic V2** validation and **Pydantic Settings** environment controls.
- **Traceability**: Injects a custom `X-Correlation-ID` header into every request, matched into structured **JSON Console logs** for cloud analytics (e.g. Datadog, ELK, CloudWatch).
- **Security Skeleton**: Implements JWT Bearer authentication validation using **PyJWT** and safe password verification via **passlib[bcrypt]**.
- **Local Sandbox Database**: Employs Repository patterns with an async **In-Memory User Repository** seeded with admin credentials on startup for instant validation.
- **Tooling & Quality**: Integrates **Ruff**, **Black**, **isort**, and **pre-commit** configurations. Runs unit and endpoint integration testing via **pytest**.
- **Deployment-Ready**: Configured with multi-stage **Dockerfiles**, **Docker Compose** support for local hot-reloading development, and pre-packaged **GitHub Actions** CI workflows.

---

## Directory Blueprint

```
chronos-ai/
├── .github/workflows/ci.yml    # GitHub Actions Continuous Integration pipeline
├── deployment/                 # Dockerfile configurations
│   ├── Dockerfile
│   └── docker-compose.yml
├── docs/                       # Comprehensive documentation
│   ├── architecture.md         # Layer specifications and diagrams
│   ├── setup.md                # Developer onboarding instructions
│   └── api.md                  # Detailed API endpoint definitions
├── tests/                      # Pytest automation suite
│   ├── unit/                   # Business rules logic validations
│   ├── integration/            # FastAPI endpoint routing validations
│   ├── conftest.py             # Shared pytest fixtures
│   └── __init__.py
├── src/                        # Main application package source
│   ├── main.py                 # FastAPI application factory and hook configuration
│   ├── core/                   # Shared logging, config, security, and exceptions
│   ├── domain/                 # Pure domain business rules and repository interfaces
│   ├── application/            # Orchestration logic, services, and use cases
│   ├── infrastructure/         # DB interfaces, repositories, and custom middleware
│   └── presentation/           # FastAPI routers, endpoints, and validation schemas
├── .env.example                # Local configuration variable templates
├── .gitignore
├── .dockerignore
├── .pre-commit-config.yaml     # Git hook checkers
├── pyproject.toml              # Unified package formatting configs
├── requirements.txt            # Production dependencies
└── requirements-dev.txt        # Development/test dependencies
```

---

## Quickstart Setup

For complete setup instructions, see the **[Setup Guide](SETUP_GUIDE.md)**.

For troubleshooting common issues, see the **[Troubleshooting Guide](TROUBLESHOOTING.md)**.

Below is a quick execution summary:

### 1. Configure the Environment
```bash
# Copy example configuration
cp .env.example .env

# Edit .env and configure:
# - LLM_API_URL and LLM_API_KEY (required for chat)
# - JWT_SECRET_KEY (generate with: python -c "import secrets; print(secrets.token_hex(32))")
# - Optional: Neo4j, Qdrant, MLflow URLs
```

### 2. Start Backend
```bash
# Install dependencies
pip install -r requirements.txt

# Optional: Install evaluation packages
pip install ragas deepeval datasets langchain-openai

# Run server
python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```
Interactive docs will load at [http://localhost:8000/docs](http://localhost:8000/docs).

### 3. Start Frontend
```bash
cd frontend
npm install
npm run dev
```
Application will load at [http://localhost:3000](http://localhost:3000).

### 4. Optional Services

**Neo4j (for Knowledge Graph):**
```bash
docker run -d --name neo4j -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/chronos_secret neo4j:latest
```

**Qdrant (for Vector Search):**
```bash
docker run -d --name qdrant -p 6333:6333 qdrant/qdrant:latest
```

**Ollama (for Local LLM):**
```bash
# Install from https://ollama.ai
ollama pull llama3.1
# Update .env: LLM_API_URL="http://localhost:11434/v1"
```

### 5. Docker Compose (All Services)
```bash
cd deployment
docker-compose up -d
```

### 6. Running Tests
```bash
pytest
```

---

## Common Issues & Solutions

### ❌ Chat not responding
**Solution:** Check LLM configuration in `.env`. Verify API key is valid or LLM service is running.
```bash
# Test Groq API
curl -H "Authorization: Bearer YOUR_API_KEY" https://api.groq.com/openai/v1/models

# Test Ollama
curl http://localhost:11434/api/tags
```

### ❌ Document upload fails
**Solution:** Ensure upload directory exists and is writable.
```bash
mkdir -p uploads
chmod 755 uploads
```

### ❌ Graph Explorer empty
**Solution:** Start Neo4j and index documents.
```bash
# Start Neo4j
docker run -d --name neo4j -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/chronos_secret neo4j:latest

# Upload a document via UI, then click "Index Graph"
```

### ❌ Authentication redirects constantly
**Solution:** Clear browser local storage and re-login.
```javascript
// In browser console (F12):
localStorage.clear();
```

**For more issues, see [TROUBLESHOOTING.md](TROUBLESHOOTING.md)**

---

## Architecture Details

To understand the core design principles, data flow, and Mermaid control sequencing diagrams, review the **[System Architecture Guide](file:///c:/Users/Tech%20Mehal/Desktop/chronos%20ai/docs/architecture.md)**.

## Endpoint Specifications

To view the parameters, JSON request payloads, and standardized error formats, review the **[API Endpoint Specifications](file:///c:/Users/Tech%20Mehal/Desktop/chronos%20ai/docs/api.md)**.
