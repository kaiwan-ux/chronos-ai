# 📊 Prometheus & Grafana - Quick Start Guide

## 🎯 **Simplest Way to See Monitoring Working**

Follow these steps in order:

---

## **Step 1: Start Your Backend** ✅

Open a terminal and run:

```bash
python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

**Wait until you see:**
```
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     Started reloader process
```

---

## **Step 2: Verify Metrics Are Working** ✅

Open in your browser: **http://localhost:8000/metrics**

You should see output like:
```
# HELP chronos_http_requests_total Total HTTP requests handled by the API
# TYPE chronos_http_requests_total counter
chronos_http_requests_total{endpoint="/health",method="GET",status_code="200"} 5.0

# HELP chronos_llm_requests_total Total LLM API requests made
# TYPE chronos_llm_requests_total counter
chronos_llm_requests_total{model="llama-3.1-8b-instant",status="success"} 12.0
```

✅ **If you see this, metrics are working!**

❌ **If you see "Page not found":**
- Check your `.env` file has: `PROMETHEUS_ENABLED=true`
- Restart your backend

---

## **Step 3: Start Prometheus & Grafana** ✅

### **Option A: Using Docker (Easiest)**

Open a **new terminal** and run:

```bash
cd deployment
docker-compose up -d prometheus grafana
```

**Wait 10-20 seconds for services to start.**

### **Option B: Using Python Script**

```bash
python start_monitoring.py
```

This will automatically start services and open Grafana in your browser.

---

## **Step 4: Access Prometheus** ✅

1. Open: **http://localhost:9090**
2. Click **Status** → **Targets** (top menu)
3. You should see:
   - `chronos-api (1/1 up)` ✅
   - `prometheus (1/1 up)` ✅

4. Go back to **Graph** tab
5. Try this query:
   ```
   chronos_http_requests_total
   ```
6. Click **Execute**
7. You should see a table with your metrics! 📊

### **Useful Prometheus Queries to Try:**

```promql
# Total HTTP requests
sum(chronos_http_requests_total)

# Requests per second
rate(chronos_http_requests_total[1m])

# LLM requests
sum(chronos_llm_requests_total)

# Average retrieval time
avg(chronos_retrieval_latency_seconds)
```

---

## **Step 5: Access Grafana** ✅

1. Open: **http://localhost:3001**
2. Login:
   - **Username:** `admin`
   - **Password:** `chronos_grafana_secret`

3. **First-time Setup:**
   - Click **☰** (menu) → **Connections** → **Data Sources**
   - Click **Add data source**
   - Select **Prometheus**
   - In **URL** field, enter: `http://prometheus:9090`
   - Scroll down and click **Save & Test**
   - You should see: ✅ **"Successfully queried the Prometheus API"**

---

## **Step 6: Create Your First Dashboard** 📊

1. Click **☰** → **Dashboards** → **New** → **New Dashboard**
2. Click **Add visualization**
3. Select **Prometheus** data source
4. In the query field at the bottom, enter:
   ```promql
   rate(chronos_http_requests_total[5m])
   ```
5. Click **Run queries** button (top right)
6. You should see a graph! 📈
7. Click **Apply** (top right)

### **Add More Panels:**

Click **Add** → **Visualization** and try these:

**Panel: LLM Request Rate**
```promql
sum(rate(chronos_llm_requests_total[5m]))
```

**Panel: Total Documents**
```promql
sum(chronos_documents_ingested_total)
```

**Panel: Average Retrieval Time**
```promql
avg(chronos_retrieval_latency_seconds)
```

**Panel: Tokens Generated**
```promql
sum(chronos_llm_tokens_generated_total)
```

---

## **Step 7: Generate Activity** 🎬

To see real metrics, use your application:

1. Go to your frontend: **http://localhost:3000**
2. Ask some questions in the chat
3. Upload a document
4. Search for information
5. Go back to Grafana and refresh
6. **Watch your metrics update in real-time!** 📊

---

## **📊 What Each Service Does**

| Service | URL | Purpose |
|---------|-----|---------|
| **Backend** | http://localhost:8000 | Your main application |
| **Metrics Endpoint** | http://localhost:8000/metrics | Raw metrics in Prometheus format |
| **Prometheus** | http://localhost:9090 | Collects and stores metrics, runs queries |
| **Grafana** | http://localhost:3001 | Beautiful dashboards and visualizations |
| **Frontend** | http://localhost:3000 | User interface for your app |

---

## **🛠️ Troubleshooting**

### **Problem: /metrics shows 404**
```bash
# Check .env file
grep PROMETHEUS .env

# Should show:
# PROMETHEUS_ENABLED=true

# If false, change it to true and restart backend
```

### **Problem: Prometheus shows "DOWN" for chronos-api**
```bash
# Make sure backend is running on port 8000
curl http://localhost:8000/health

# If error, start backend:
python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

### **Problem: Can't access Grafana**
```bash
# Check if container is running
cd deployment
docker-compose ps

# If not running, start it:
docker-compose up -d grafana

# Check logs:
docker-compose logs grafana
```

### **Problem: Grafana can't connect to Prometheus**
- In Grafana data source settings, use:
  - **URL:** `http://prometheus:9090` (if using Docker)
  - **URL:** `http://localhost:9090` (if Prometheus is not in Docker)

---

## **🎯 Quick Command Reference**

### **Start Everything:**
```bash
# Terminal 1: Backend
python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2: Monitoring (in deployment folder)
cd deployment
docker-compose up -d prometheus grafana
```

### **Check Status:**
```bash
# View metrics
curl http://localhost:8000/metrics

# Check Docker services
cd deployment
docker-compose ps

# View logs
docker-compose logs -f prometheus
docker-compose logs -f grafana
```

### **Stop Services:**
```bash
cd deployment
docker-compose stop prometheus grafana

# Or stop everything:
docker-compose down
```

### **Restart Services:**
```bash
cd deployment
docker-compose restart prometheus grafana
```

---

## **✅ Success Checklist**

- [ ] Backend is running on http://localhost:8000
- [ ] Metrics endpoint works: http://localhost:8000/metrics
- [ ] Prometheus is running: http://localhost:9090
- [ ] Prometheus shows "chronos-api" as UP in Targets
- [ ] Grafana is accessible: http://localhost:3001
- [ ] Grafana has Prometheus data source configured
- [ ] Created at least one dashboard
- [ ] Generated some activity and saw metrics update

---

## **🎉 You're Done!**

You now have:
- ✅ Real-time metrics collection
- ✅ Prometheus for querying metrics
- ✅ Grafana for beautiful visualizations
- ✅ Complete observability into your AI application

**Next:** Create custom dashboards to monitor:
- Response times
- Error rates
- Token usage
- Document processing
- User activity

---

## **📚 More Resources**

- Full setup guide: `MONITORING_SETUP_GUIDE.md`
- Prometheus queries: https://prometheus.io/docs/prometheus/latest/querying/basics/
- Grafana dashboards: https://grafana.com/docs/grafana/latest/dashboards/
- Your metrics definitions: `src/core/metrics.py`

---

**Need help?** Check the full guide in `MONITORING_SETUP_GUIDE.md` or the troubleshooting section above.
