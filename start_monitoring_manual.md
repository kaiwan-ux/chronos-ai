# 📊 Manual Monitoring Setup (Without Docker)

If you don't want to use Docker, you can run Prometheus and Grafana natively on Windows.

---

## **Option 1: Install Prometheus Manually**

### **Step 1: Download Prometheus**
1. Go to: https://prometheus.io/download/
2. Download the Windows version (e.g., `prometheus-2.x.x.windows-amd64.zip`)
3. Extract to a folder (e.g., `C:\prometheus`)

### **Step 2: Configure Prometheus**
1. Copy your config file:
   ```bash
   copy deployment\prometheus\prometheus.yml C:\prometheus\prometheus.yml
   ```

2. Edit `C:\prometheus\prometheus.yml` and change:
   ```yaml
   # Change this line:
   - targets: ["api:8000"]
   
   # To this:
   - targets: ["localhost:8000"]
   ```

### **Step 3: Start Prometheus**
```bash
cd C:\prometheus
.\prometheus.exe --config.file=prometheus.yml
```

### **Step 4: Access Prometheus**
Open: http://localhost:9090

---

## **Option 2: Install Grafana Manually**

### **Step 1: Download Grafana**
1. Go to: https://grafana.com/grafana/download?platform=windows
2. Download the Windows installer
3. Run the installer (follow the wizard)

### **Step 2: Start Grafana**
- Grafana will start automatically as a Windows service
- Or manually start from: Start Menu → Grafana

### **Step 3: Access Grafana**
1. Open: http://localhost:3000 (default port)
2. Login: admin / admin
3. You'll be asked to change the password

### **Step 4: Add Prometheus Data Source**
1. Go to **Configuration** → **Data Sources**
2. Click **Add data source**
3. Select **Prometheus**
4. URL: `http://localhost:9090`
5. Click **Save & Test**

---

## **Option 3: Use Only Prometheus Web UI (Simplest)**

You don't actually need Grafana to view metrics. Prometheus has its own web UI:

1. Make sure your backend is running
2. Access metrics directly: http://localhost:8000/metrics
3. Or use Prometheus: http://localhost:9090

### **Useful Queries in Prometheus:**

**Total HTTP Requests:**
```promql
sum(chronos_http_requests_total)
```

**Request Rate (per second):**
```promql
rate(chronos_http_requests_total[5m])
```

**LLM Requests:**
```promql
chronos_llm_requests_total
```

**Average Retrieval Time:**
```promql
avg(chronos_retrieval_latency_seconds)
```

---

## **Quick Test Without Any Installation**

You can view your metrics right now without Prometheus or Grafana:

### **Method 1: Browser**
Just open: http://localhost:8000/metrics

You'll see all your metrics in Prometheus format.

### **Method 2: Python Script**
```python
import httpx

response = httpx.get("http://localhost:8000/metrics")
print(response.text)
```

### **Method 3: PowerShell**
```powershell
Invoke-WebRequest -Uri "http://localhost:8000/metrics" | Select-Object -ExpandProperty Content
```

---

## **Recommendation**

For the best experience, I recommend using Docker Desktop:
- It's easier to manage
- Everything works out of the box
- Services are isolated
- Easy to start/stop

But if you prefer not to use Docker, the manual installation works fine too!
