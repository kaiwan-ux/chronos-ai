# ✅ Monitoring Services Successfully Running!

## 🎉 **SUCCESS! Prometheus & Grafana are now running!**

---

## 📊 **Access Your Dashboards:**

### **1. Prometheus**
- **URL:** http://localhost:9090
- **No login required**
- **Purpose:** Query and explore metrics

### **2. Grafana**
- **URL:** http://localhost:3001
- **Username:** `admin`
- **Password:** `chronos_grafana_secret`
- **Purpose:** Create beautiful dashboards

### **3. Backend Metrics**
- **URL:** http://localhost:8000/metrics
- **No login required**
- **Purpose:** View raw Prometheus metrics

---

## 🚀 **Quick Start Guide:**

### **Step 1: Configure Grafana (First Time Only)**

1. Open http://localhost:3001
2. Login with: `admin` / `chronos_grafana_secret`
3. Go to **☰ Menu** → **Connections** → **Data Sources**
4. Click **Add data source**
5. Select **Prometheus**
6. Set **URL:** `http://prometheus:9090`
7. Click **Save & Test**
8. You should see: ✅ **"Successfully queried the Prometheus API"**

---

### **Step 2: Create Your First Dashboard**

1. Click **☰ Menu** → **Dashboards** → **New** → **New Dashboard**
2. Click **Add visualization**
3. Select **Prometheus** as data source
4. Enter this query:
   ```promql
   rate(chronos_http_requests_total[5m])
   ```
5. Click **Run query** (top right)
6. You should see a graph!
7. Click **Apply** to save the panel

---

### **Step 3: Add More Panels**

Click **Add** → **Visualization** and try these queries:

**LLM Request Rate:**
```promql
sum(rate(chronos_llm_requests_total[5m]))
```

**Average LLM Latency:**
```promql
avg(chronos_llm_request_latency_seconds)
```

**Total Documents Processed:**
```promql
sum(chronos_documents_ingested_total)
```

**Tokens Generated:**
```promql
sum(chronos_llm_tokens_generated_total)
```

**HTTP Request Rate by Endpoint:**
```promql
sum by (endpoint) (rate(chronos_http_requests_total[5m]))
```

---

## 📈 **Using Prometheus Web UI**

### **Option 1: Query Metrics**

1. Open http://localhost:9090
2. Go to **Graph** tab
3. Enter a query (examples below)
4. Click **Execute**

### **Useful Queries:**

**Total HTTP Requests:**
```promql
sum(chronos_http_requests_total)
```

**Request Rate (per second):**
```promql
rate(chronos_http_requests_total[1m])
```

**LLM Success Rate:**
```promql
sum(rate(chronos_llm_requests_total{status="success"}[5m])) 
/ 
sum(rate(chronos_llm_requests_total[5m])) * 100
```

**P95 LLM Latency:**
```promql
histogram_quantile(0.95, 
  sum(rate(chronos_llm_request_latency_seconds_bucket[5m])) by (le)
)
```

**Average Retrieval Time:**
```promql
rate(chronos_retrieval_latency_seconds_sum[5m]) 
/ 
rate(chronos_retrieval_latency_seconds_count[5m])
```

### **Option 2: Check Targets**

1. Go to http://localhost:9090/targets
2. You should see:
   - ✅ **chronos-api** - UP
   - ✅ **prometheus** - UP

If "chronos-api" shows **DOWN**, make sure your backend is running:
```bash
python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

---

## 🎨 **Dashboard Ideas**

### **System Health Dashboard:**
- HTTP request rate
- Error rate (4xx, 5xx)
- Active requests
- Service uptime

### **LLM Performance Dashboard:**
- Request latency (avg, p50, p95, p99)
- Tokens generated per minute
- Success vs error rate
- Streaming chunks rate

### **RAG Pipeline Dashboard:**
- Retrieval latency
- Number of chunks retrieved
- Embedding generation time
- Reranker performance
- BM25 search time

### **Usage Dashboard:**
- Documents uploaded
- Total conversations
- Active users
- Token usage over time

### **Agent Workflow Dashboard:**
- Workflow execution time
- Per-node latency
- Reflection retry count
- Graph fallback rate

---

## 🛠️ **Managing Services**

### **Check Status:**
```bash
cd deployment
docker-compose ps
```

### **View Logs:**
```bash
# Prometheus logs
docker-compose logs -f prometheus

# Grafana logs
docker-compose logs -f grafana
```

### **Restart Services:**
```bash
docker-compose restart prometheus grafana
```

### **Stop Services:**
```bash
docker-compose stop prometheus grafana
```

### **Start Services Again:**
```bash
docker-compose start prometheus grafana

# Or if stopped with "down":
docker-compose up -d prometheus grafana
```

---

## 📊 **What Metrics Are Available?**

Your Chronos AI application tracks:

### **HTTP/API:**
- Request count, rate, latency
- Status codes (200, 400, 500, etc.)
- Requests in flight

### **LLM:**
- Request latency (time to first token)
- Tokens generated
- Success/error counts
- Streaming performance

### **Retrieval:**
- Search latency
- Results count
- Embedding generation time
- Reranker performance
- BM25 performance

### **Vector Store (Qdrant):**
- Search latency
- Upsert operations
- Operation counts

### **Knowledge Graph (Neo4j):**
- Query latency
- Operation counts
- Graph search performance

### **Agent/LangGraph:**
- Workflow execution time
- Per-node latency
- Reflection retries
- Fallback triggers

### **Document Ingestion:**
- Documents processed
- Ingestion latency
- Chunks generated

### **Evaluation:**
- RAGAS scores
- DeepEval scores
- Evaluation run counts

---

## 🎯 **Next Steps:**

1. ✅ **Grafana is running** - Configure data source
2. ✅ **Prometheus is running** - Check targets
3. ✅ **Create dashboards** - Visualize your metrics
4. ✅ **Generate activity** - Use your app to create data
5. ✅ **Monitor performance** - Watch your metrics in real-time!

---

## 📚 **Additional Resources:**

- **Quick Start Guide:** `MONITORING_QUICKSTART.md`
- **Full Setup Guide:** `MONITORING_SETUP_GUIDE.md`
- **Prometheus Docs:** https://prometheus.io/docs/
- **Grafana Docs:** https://grafana.com/docs/
- **Your Metrics:** `src/core/metrics.py`

---

## ⚠️ **Note About Docker Compose Warning**

You may see this warning:
```
level=warning msg="...the attribute `version` is obsolete..."
```

**This is safe to ignore!** It's just a deprecation warning. Your services are running fine.

---

## ✅ **Summary:**

- ✅ Prometheus running on port 9090
- ✅ Grafana running on port 3001
- ✅ Both services healthy and ready
- ✅ Metrics being collected from your backend
- ✅ Ready to create dashboards!

**Happy monitoring!** 📊🎉
