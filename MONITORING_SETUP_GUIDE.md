# 📊 Chronos AI - Prometheus & Grafana Monitoring Guide

Your application already has comprehensive metrics instrumented! This guide will help you set up and access the monitoring dashboards.

---

## 🎯 **Option 1: Quick Start with Docker (Recommended)**

### **Step 1: Start Prometheus & Grafana Services**

```bash
cd deployment
docker-compose up -d prometheus grafana
```

This will start:
- **Prometheus** on http://localhost:9090
- **Grafana** on http://localhost:3001

### **Step 2: Access the Dashboards**

#### **Prometheus:**
- URL: http://localhost:9090
- No login required
- Use to view raw metrics and test queries

#### **Grafana:**
- URL: http://localhost:3001
- Username: `admin`
- Password: `chronos_grafana_secret`
- Use for beautiful dashboards and visualizations

### **Step 3: Start Your Backend (if not already running)**

```bash
# In the project root (not deployment folder)
cd ..
python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

⚠️ **Important:** Make sure `PROMETHEUS_ENABLED=true` in your `.env` file (already set)

---

## 🎯 **Option 2: Without Docker (Manual Setup)**

If you don't want to use Docker, you can run Prometheus and Grafana manually.

### **Step 1: Install Prometheus**

**Windows:**
1. Download from: https://prometheus.io/download/
2. Extract to a folder (e.g., `C:\prometheus`)
3. Copy `deployment/prometheus/prometheus.yml` to the prometheus folder
4. Edit `prometheus.yml` and change:
   ```yaml
   - targets: ["api:8000"]  # Change to:
   - targets: ["localhost:8000"]
   ```
5. Run: `prometheus.exe --config.file=prometheus.yml`
6. Access: http://localhost:9090

### **Step 2: Install Grafana**

**Windows:**
1. Download from: https://grafana.com/grafana/download
2. Install and start the service
3. Access: http://localhost:3000 (default port)
4. Default login: admin/admin

### **Step 3: Configure Grafana Data Source**

1. Login to Grafana
2. Go to **Configuration** → **Data Sources**
3. Click **Add data source**
4. Select **Prometheus**
5. Set URL: `http://localhost:9090`
6. Click **Save & Test**

---

## 📊 **Available Metrics**

Your Chronos AI application exposes these metrics categories:

### **1. HTTP API Metrics**
- `chronos_http_requests_total` - Total requests by method, endpoint, status
- `chronos_http_request_duration_seconds` - Request latency histogram
- `chronos_http_requests_in_flight` - Current active requests

### **2. Retrieval Pipeline Metrics**
- `chronos_retrieval_latency_seconds` - Retrieval pipeline latency
- `chronos_retrieval_results_count` - Number of chunks retrieved
- `chronos_embedding_latency_seconds` - Embedding generation time
- `chronos_reranker_latency_seconds` - Reranker processing time
- `chronos_bm25_latency_seconds` - BM25 search time

### **3. LLM / Generation Metrics**
- `chronos_llm_request_latency_seconds` - LLM API latency
- `chronos_llm_tokens_generated_total` - Total tokens generated
- `chronos_llm_requests_total` - Total LLM requests (success/error)
- `chronos_llm_stream_chunks_total` - Streaming chunks received

### **4. Agent / LangGraph Metrics**
- `chronos_agent_workflow_latency_seconds` - Full workflow execution time
- `chronos_agent_node_latency_seconds` - Per-node execution time
- `chronos_agent_reflection_retries_total` - Reflection retries
- `chronos_agent_requests_total` - Total agent requests

### **5. Vector Store (Qdrant) Metrics**
- `chronos_qdrant_search_latency_seconds` - Vector search time
- `chronos_qdrant_upsert_latency_seconds` - Vector upsert time
- `chronos_qdrant_operations_total` - Total Qdrant operations

### **6. Neo4j Graph Metrics**
- `chronos_neo4j_query_latency_seconds` - Cypher query time
- `chronos_neo4j_operations_total` - Total Neo4j operations

### **7. Document Ingestion Metrics**
- `chronos_documents_ingested_total` - Documents processed
- `chronos_document_ingestion_latency_seconds` - Ingestion time
- `chronos_document_chunks_produced_total` - Total chunks created

### **8. Evaluation Metrics**
- `chronos_eval_ragas_score` - RAGAS evaluation scores
- `chronos_eval_deepeval_score` - DeepEval scores
- `chronos_eval_runs_total` - Total evaluation runs

---

## 🔍 **Testing Your Metrics**

### **Step 1: View Metrics Endpoint**

Open in browser: http://localhost:8000/metrics

You should see output like:
```
# HELP chronos_http_requests_total Total HTTP requests handled by the API
# TYPE chronos_http_requests_total counter
chronos_http_requests_total{endpoint="/health",method="GET",status_code="200"} 5.0

# HELP chronos_llm_requests_total Total LLM API requests made
# TYPE chronos_llm_requests_total counter
chronos_llm_requests_total{model="llama-3.1-8b-instant",status="success"} 12.0
...
```

### **Step 2: Generate Some Activity**

Use your application to generate metrics:
1. Ask some questions in the chat
2. Upload a document
3. Search for information
4. Check the `/health` endpoint

### **Step 3: Query in Prometheus**

Go to http://localhost:9090 and try these queries:

**LLM Request Rate:**
```promql
rate(chronos_llm_requests_total[5m])
```

**Average Retrieval Latency:**
```promql
rate(chronos_retrieval_latency_seconds_sum[5m]) / rate(chronos_retrieval_latency_seconds_count[5m])
```

**HTTP Request Rate by Endpoint:**
```promql
sum by (endpoint) (rate(chronos_http_requests_total[5m]))
```

**LLM Tokens per Minute:**
```promql
rate(chronos_llm_tokens_generated_total[1m]) * 60
```

---

## 📈 **Creating Grafana Dashboards**

### **Quick Start Dashboard**

1. Login to Grafana (http://localhost:3001)
2. Click **+** → **Dashboard** → **Add visualization**
3. Select your Prometheus data source
4. Try these panel queries:

**Panel 1: Request Rate**
- Query: `sum(rate(chronos_http_requests_total[5m]))`
- Visualization: Graph
- Title: "HTTP Requests per Second"

**Panel 2: LLM Latency**
- Query: `histogram_quantile(0.95, sum(rate(chronos_llm_request_latency_seconds_bucket[5m])) by (le))`
- Visualization: Graph
- Title: "LLM P95 Latency"

**Panel 3: Retrieval Performance**
- Query: `avg(chronos_retrieval_latency_seconds)`
- Visualization: Stat
- Title: "Avg Retrieval Time"

**Panel 4: Total Documents**
- Query: `sum(chronos_documents_ingested_total)`
- Visualization: Stat
- Title: "Documents Ingested"

---

## 🎨 **Pre-built Dashboard (Advanced)**

Create a file `deployment/grafana/provisioning/dashboards/chronos_overview.json`:

```json
{
  "dashboard": {
    "title": "Chronos AI Overview",
    "panels": [
      {
        "title": "HTTP Request Rate",
        "targets": [
          {
            "expr": "sum(rate(chronos_http_requests_total[5m]))"
          }
        ],
        "type": "graph"
      },
      {
        "title": "LLM Latency (P95)",
        "targets": [
          {
            "expr": "histogram_quantile(0.95, sum(rate(chronos_llm_request_latency_seconds_bucket[5m])) by (le))"
          }
        ],
        "type": "graph"
      },
      {
        "title": "Retrieval Latency",
        "targets": [
          {
            "expr": "rate(chronos_retrieval_latency_seconds_sum[5m]) / rate(chronos_retrieval_latency_seconds_count[5m])"
          }
        ],
        "type": "graph"
      }
    ]
  }
}
```

---

## 🛠️ **Troubleshooting**

### **Problem: /metrics endpoint returns 404**
**Solution:** 
- Check that `PROMETHEUS_ENABLED=true` in `.env`
- Restart your backend
- Visit http://localhost:8000/metrics

### **Problem: Prometheus can't scrape targets**
**Solution:**
If using Docker:
- Make sure backend is running
- Check `docker-compose.yml` has correct target names

If using manual setup:
- Edit `deployment/prometheus/prometheus.yml`
- Change `api:8000` to `localhost:8000`
- Restart Prometheus

### **Problem: No data in Grafana**
**Solution:**
1. Check Prometheus is scraping: http://localhost:9090/targets
2. All targets should show "UP" status
3. If "DOWN", check if services are running
4. Test query in Prometheus first

### **Problem: Can't access Grafana**
**Solution:**
- Default Docker port is 3001 (not 3000) to avoid conflicts
- Try http://localhost:3001
- Username: `admin`, Password: `chronos_grafana_secret`

---

## 📊 **Useful Prometheus Queries**

### **Performance Monitoring**

**Average Response Time:**
```promql
rate(chronos_http_request_duration_seconds_sum[5m]) / rate(chronos_http_request_duration_seconds_count[5m])
```

**LLM Success Rate:**
```promql
sum(rate(chronos_llm_requests_total{status="success"}[5m])) / sum(rate(chronos_llm_requests_total[5m])) * 100
```

**Retrieval Results Distribution:**
```promql
histogram_quantile(0.5, sum(rate(chronos_retrieval_results_count_bucket[5m])) by (le))
```

### **Error Tracking**

**HTTP 5xx Errors:**
```promql
sum(rate(chronos_http_requests_total{status_code=~"5.."}[5m]))
```

**LLM Failures:**
```promql
sum(rate(chronos_llm_requests_total{status="error"}[5m]))
```

### **Usage Tracking**

**Documents Processed:**
```promql
sum(chronos_documents_ingested_total)
```

**Total Tokens Generated:**
```promql
sum(chronos_llm_tokens_generated_total)
```

**Chunks Retrieved per Query:**
```promql
avg(rate(chronos_retrieval_results_count_sum[5m]) / rate(chronos_retrieval_results_count_count[5m]))
```

---

## 🚀 **Quick Start Commands**

### **Start Everything with Docker:**
```bash
cd deployment
docker-compose up -d
```

### **Start Only Monitoring:**
```bash
cd deployment
docker-compose up -d prometheus grafana
```

### **Check Status:**
```bash
docker-compose ps
```

### **View Logs:**
```bash
docker-compose logs -f prometheus
docker-compose logs -f grafana
```

### **Stop Monitoring:**
```bash
docker-compose stop prometheus grafana
```

---

## 📝 **Summary**

| Service | URL | Credentials | Purpose |
|---------|-----|-------------|---------|
| **Backend Metrics** | http://localhost:8000/metrics | None | Raw Prometheus metrics |
| **Prometheus** | http://localhost:9090 | None | Metrics storage & queries |
| **Grafana** | http://localhost:3001 | admin / chronos_grafana_secret | Dashboards & visualization |
| **Backend API** | http://localhost:8000 | None | Main application |
| **Frontend** | http://localhost:3000 | None | User interface |

---

## ✅ **Next Steps**

1. ✅ Start Prometheus & Grafana: `cd deployment && docker-compose up -d prometheus grafana`
2. ✅ Verify metrics endpoint: http://localhost:8000/metrics
3. ✅ Access Prometheus: http://localhost:9090
4. ✅ Login to Grafana: http://localhost:3001 (admin/chronos_grafana_secret)
5. ✅ Add Prometheus data source in Grafana
6. ✅ Create your first dashboard
7. ✅ Generate some activity (chat, upload docs)
8. ✅ Watch your metrics in real-time!

---

**🎉 You're ready to monitor Chronos AI!**
