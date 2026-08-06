# Chronos AI - API Documentation

This document describes the API endpoints exposed in **Phase 1** of the Chronos AI backend foundation.

---

## Response Headers (Global)

Every API request returns the following tracking headers:
- `X-Correlation-ID`: Unique UUID tracking string generated per request. Helpful for aggregating and searching system logs in cloud tracing tools.

---

## 1. System Diagnostics

### GET `/health`
Returns details on application runtime metrics and component statuses.

- **Request**:
  - Method: `GET`
  - Path: `/health` (also mounted at `/api/v1/health`)
  - Headers: None required.

- **Response (200 OK)**:
  - Content-Type: `application/json`
  - Body:
    ```json
    {
      "status": "healthy",
      "app_name": "Chronos AI",
      "environment": "development",
      "version": "0.1.0",
      "uptime_seconds": 128.45,
      "checks": {
        "database": "connected"
      }
    }
    ```

---

### GET `/version`
Retrieves static application versioning info.

- **Request**:
  - Method: `GET`
  - Path: `/version` (also mounted at `/api/v1/version`)

- **Response (200 OK)**:
  - Content-Type: `application/json`
  - Body:
    ```json
    {
      "app_name": "Chronos AI",
      "version": "0.1.0",
      "environment": "development"
    }
    ```

---

## 2. Authentication

### POST `/login`
Authenticates user login credentials and issues a JWT token.

- **Request**:
  - Method: `POST`
  - Path: `/login` (also mounted at `/api/v1/auth/login`)
  - Content-Type: `application/json`
  - Body:
    ```json
    {
      "email": "admin@chronos.ai",
      "password": "supersecureadminpassword123"
    }
    ```

- **Response (200 OK)**:
  - Content-Type: `application/json`
  - Body:
    ```json
    {
      "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
      "token_type": "bearer"
    }
    ```

- **Response (401 Unauthorized)**:
  - Body:
    ```json
    {
      "error": {
        "code": "AuthenticationException",
        "message": "Invalid email or password",
        "success": false
      }
    }
    ```

- **Response (422 Unprocessable Entity - Validation Error)**:
  - Body:
    ```json
    {
      "error": {
        "code": "ValidationError",
        "message": "Input validation failed",
        "details": [
          {
            "field": "body -> password",
            "message": "Field required",
            "type": "missing"
          }
        ],
        "success": false
      }
    }
    ```

---

### GET `/me` (Protected Demonstration Route)
Returns information about the current authenticated user context.

- **Request**:
  - Method: `GET`
  - Path: `/me` (also mounted at `/api/v1/auth/me`)
  - Headers:
    - `Authorization: Bearer <jwt_access_token>`

- **Response (200 OK)**:
  - Content-Type: `application/json`
  - Body:
    ```json
    {
      "id": "1a8f9b2d-1144-482a-bf3b-c2e64627d35a",
      "email": "admin@chronos.ai",
      "is_active": true
    }
    ```

- **Response (401 Unauthorized)**:
  - Body:
    ```json
    {
      "error": {
        "code": "AuthenticationException",
        "message": "Invalid or expired authentication token",
        "success": false
      }
    }
    ```

- **Response (403 Forbidden - Missing Token Header)**:
  - Body (FastAPI Default):
    ```json
    {
      "detail": "Not authenticated"
    }
    ```


---

## Phase 7: Evaluation, Observability & MLflow

### GET `/metrics`
Prometheus metrics scrape endpoint. Returns all Chronos AI metrics in Prometheus text exposition format.

- **Response (200 OK)**: `text/plain` — Prometheus metrics lines
- Used by: Prometheus server (configured at `deployment/prometheus/prometheus.yml`)

---

### GET `/observability/status`
Returns the health status of the Phase 7 observability stack.

- **Response (200 OK)**:
```json
{
  "prometheus_enabled": true,
  "mlflow_enabled": true,
  "mlflow_tracking_uri": "http://localhost:5001",
  "eval_enabled": true,
  "components": {
    "mlflow": "healthy",
    "prometheus": "enabled"
  }
}
```

---

### POST `/api/v1/evaluation/run`
Triggers a RAGAS and/or DeepEval evaluation pipeline over a batch of RAG samples.

- **Request Body**:
```json
{
  "samples": [
    {
      "question": "What is the hybrid retrieval architecture?",
      "answer": "It combines BGE dense vectors with BM25 lexical search...",
      "contexts": ["BGE embeddings generate 768-dim cosine vectors...", "BM25 scores..."],
      "ground_truth": "Hybrid retrieval combines dense vector search and BM25 keyword search."
    }
  ],
  "eval_type": "both",
  "experiment_name": "chronos-v0.7-eval",
  "synchronous": false
}
```

- **Response (202 Accepted)**:
```json
{
  "status": "submitted",
  "message": "Evaluation submitted for 1 samples.",
  "sample_count": 1,
  "experiment_name": "chronos-v0.7-eval",
  "ragas_scores": null,
  "deepeval_scores": null,
  "duration_seconds": null
}
```

If `synchronous: true`, returns completed scores inline:
```json
{
  "status": "completed",
  "ragas_scores": {
    "context_precision": 0.82,
    "context_recall": 0.79,
    "faithfulness": 0.91,
    "answer_relevancy": 0.88,
    "overall_score": 0.85
  },
  "deepeval_scores": {
    "retrieval_correctness": 0.80,
    "answer_correctness": 0.85,
    "faithfulness": 0.90,
    "overall_score": 0.85
  }
}
```

---

## Observability Stack Ports

| Service    | Port  | Description                        |
|------------|-------|------------------------------------|
| FastAPI    | 8000  | REST API + `/metrics` endpoint     |
| Qdrant     | 6333  | Vector store HTTP API              |
| Neo4j      | 7474  | Graph browser UI                   |
| Neo4j      | 7687  | Bolt protocol                      |
| vLLM       | 8001  | OpenAI-compatible inference        |
| Prometheus | 9090  | Metrics collection & query UI      |
| Grafana    | 3001  | Dashboards (admin/chronos_grafana_secret) |
| MLflow     | 5001  | Experiment tracking UI             |
