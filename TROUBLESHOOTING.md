# Chronos AI - Troubleshooting Guide

This guide addresses the common issues you may encounter when running Chronos AI and provides step-by-step solutions.

## Table of Contents
1. [Authentication Issues](#authentication-issues)
2. [Document Upload Issues](#document-upload-issues)
3. [Chat/Query Not Working](#chatquery-not-working)
4. [Graph Explorer Empty](#graph-explorer-empty)
5. [Analytics/Evaluation Not Working](#analyticsevaluation-not-working)
6. [Service Dependencies](#service-dependencies)

---

## Authentication Issues

### Issue: Page redirects from main page to signup/login automatically

**Root Cause:** Authentication state initialization race condition or missing token.

**Solution:**
1. Clear your browser's local storage:
   ```javascript
   // Open browser console (F12) and run:
   localStorage.clear();
   ```

2. Refresh the page and register a new account or login

3. If issue persists, check that the backend is running:
   ```bash
   # In the backend directory
   python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
   ```

4. Verify JWT configuration in `.env`:
   ```bash
   JWT_SECRET_KEY="your-secret-key-here"
   JWT_ALGORITHM="HS256"
   ACCESS_TOKEN_EXPIRE_MINUTES=60
   ```

---

## Document Upload Issues

### Issue: Document upload takes too long or gets cancelled when navigating

**Root Causes:**
- Sequential uploads (one at a time)
- No progress tracking
- Uploads cancelled on page navigation

**Solutions Implemented:**
✅ **Parallel uploads**: Now uploads up to 5 files concurrently
✅ **Real progress tracking**: Uses XMLHttpRequest for accurate upload progress
✅ **Abort support**: Uploads are properly cancelled when navigating away

**What to Check:**
1. Ensure backend is running at `http://localhost:8000`
2. Check file size limits in `.env`:
   ```bash
   MAX_FILE_SIZE_MB=50
   ```
3. Verify upload directory exists and is writable:
   ```bash
   mkdir -p uploads
   chmod 755 uploads
   ```

4. Monitor backend logs for upload errors:
   ```bash
   # Look for errors in the console where uvicorn is running
   ```

**Performance Tips:**
- Upload files in batches of 5-10 at a time for optimal performance
- Large files (>10MB) will take longer to process
- Processing happens in background - you can navigate away after upload starts

---

## Chat/Query Not Working

### Issue: Chat shows "hello" but no response is generated

**Root Cause:** LLM API not properly configured or not running.

**Solution Steps:**

1. **Check your `.env` configuration:**
   ```bash
   # Your current config uses Groq API
   LLM_API_URL="https://api.groq.com/openai/v1"
   LLM_API_KEY="your_groq_api_key_here"
   LLM_MODEL="llama-3.1-8b-instant"
   ```

2. **Verify API key is valid:**
   ```bash
   curl -H "Authorization: Bearer $LLM_API_KEY" \
        https://api.groq.com/openai/v1/models
   ```

3. **Test the LLM endpoint:**
   ```bash
   curl -X POST https://api.groq.com/openai/v1/chat/completions \
     -H "Content-Type: application/json" \
     -H "Authorization: Bearer YOUR_API_KEY" \
     -d '{
       "model": "llama-3.1-8b-instant",
       "messages": [{"role": "user", "content": "Hello"}]
     }'
   ```

4. **Alternative: Use local vLLM/Ollama:**
   ```bash
   # Install Ollama (recommended for local development)
   # Visit: https://ollama.ai/download
   
   # Pull a model
   ollama pull llama3.1
   
   # Update .env
   LLM_API_URL="http://localhost:11434/v1"
   LLM_API_KEY="mock-key"
   LLM_MODEL="llama3.1"
   ```

5. **Check backend logs for LLM errors:**
   Look for messages like:
   - "Connection refused"
   - "API key invalid"
   - "Model not found"

**Error Messages and Solutions:**

| Error Message | Solution |
|--------------|----------|
| "Unable to connect to the backend server" | Start the backend: `uvicorn src.main:app --reload` |
| "The AI model is not responding" | Check LLM_API_URL and LLM_API_KEY in `.env` |
| "Connection refused" | LLM service is not running |

---

## Graph Explorer Empty

### Issue: Graph explorer shows "Querying Neo4j..." but no nodes appear

**Root Cause:** Neo4j database not running or not connected.

**Solution Steps:**

1. **Install and start Neo4j:**
   ```bash
   # Using Docker (recommended)
   docker run -d \
     --name neo4j \
     -p 7474:7474 -p 7687:7687 \
     -e NEO4J_AUTH=neo4j/chronos_secret \
     neo4j:latest
   ```

   **OR using Neo4j Desktop:**
   - Download from: https://neo4j.com/download/
   - Create a new database
   - Set password to `chronos_secret` (or update `.env`)
   - Start the database

2. **Verify connection:**
   ```bash
   # Test Neo4j connection
   curl -u neo4j:chronos_secret http://localhost:7474/db/neo4j/tx/commit
   ```

3. **Check `.env` configuration:**
   ```bash
   NEO4J_URI="bolt://localhost:7687"
   NEO4J_USER="neo4j"
   NEO4J_PASSWORD="chronos_secret"
   NEO4J_DATABASE="neo4j"
   ```

4. **Index documents to populate graph:**
   - Upload a document via the Documents page
   - Click "Index Graph" button next to the document
   - Wait for indexing to complete (check backend logs)

5. **Verify graph data exists:**
   ```cypher
   // Open Neo4j Browser at http://localhost:7474
   // Run this query:
   MATCH (n:Entity) RETURN count(n) as node_count;
   MATCH ()-[r]->() RETURN count(r) as edge_count;
   ```

**Common Issues:**

- **Port conflict:** Ensure ports 7474 and 7687 are not in use
- **Authentication failed:** Double-check password matches `.env`
- **No graph data:** You need to upload and index documents first

---

## Analytics/Evaluation Not Working

### Issue: Analytics page shows no data or evaluation fails

**Root Causes:**
- Evaluation packages not installed
- MLflow not running
- EVAL_ENABLED=false in `.env`

**Solution Steps:**

1. **Install evaluation dependencies:**
   ```bash
   # These packages are optional but required for evaluation
   pip install ragas deepeval datasets langchain-openai
   ```

2. **Enable evaluation in `.env`:**
   ```bash
   EVAL_ENABLED=true
   EVAL_MIN_SAMPLES=1
   ```

3. **Optional: Set up MLflow (for tracking):**
   ```bash
   # Enable MLflow
   MLFLOW_ENABLED=true
   MLFLOW_TRACKING_URI="http://localhost:5001"
   
   # Start MLflow server in separate terminal
   mlflow server --host 0.0.0.0 --port 5001
   ```

4. **Test evaluation endpoint:**
   ```bash
   curl -X POST http://localhost:8000/evaluation/run \
     -H "Authorization: Bearer YOUR_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{
       "samples": [{
         "question": "What is RAG?",
         "answer": "Retrieval Augmented Generation",
         "contexts": ["RAG combines retrieval with generation"],
         "ground_truth": "RAG is Retrieval Augmented Generation"
       }],
       "eval_type": "both",
       "synchronous": true
     }'
   ```

5. **Check for package installation errors:**
   ```bash
   python -c "import ragas; import deepeval; print('OK')"
   ```

**Note on Evaluation:**
- RAGAS and DeepEval require LLM access for scoring
- Evaluation is CPU-intensive and may take time
- Results are saved to Prometheus metrics and MLflow (if enabled)

---

## Service Dependencies

Chronos AI depends on several services. Here's a quick check of all required services:

### Required Services (Core Functionality)
- ✅ **Backend API**: `http://localhost:8000` - Must be running
- ✅ **Frontend**: `http://localhost:3000` - Must be running
- ✅ **LLM API**: Groq/Ollama/vLLM - Required for chat

### Optional Services (Enhanced Features)
- ⚠️ **Qdrant**: `http://localhost:6333` - For vector search (falls back to in-memory)
- ⚠️ **Neo4j**: `bolt://localhost:7687` - For knowledge graph (graceful degradation)
- ⚠️ **Prometheus**: For metrics collection
- ⚠️ **MLflow**: `http://localhost:5001` - For experiment tracking
- ⚠️ **Grafana**: For metrics visualization

### Quick Service Health Check

**Backend API:**
```bash
curl http://localhost:8000/health
```

**Frontend:**
```bash
# Should show Next.js running
curl http://localhost:3000
```

**Qdrant:**
```bash
curl http://localhost:6333/collections
```

**Neo4j:**
```bash
curl -u neo4j:chronos_secret http://localhost:7474
```

**MLflow:**
```bash
curl http://localhost:5001/health
```

---

## Quick Start Checklist

Before reporting issues, verify:

- [ ] Backend is running: `uvicorn src.main:app --reload`
- [ ] Frontend is running: `npm run dev` (in frontend directory)
- [ ] `.env` file exists and is properly configured
- [ ] LLM API is accessible (Groq API key is valid)
- [ ] You have registered and logged in with a user account
- [ ] For uploads: Upload directory exists and is writable
- [ ] For graph: Neo4j is running and documents are indexed
- [ ] For evaluation: ragas/deepeval packages are installed

---

## Getting Help

If issues persist:

1. **Check backend logs** - Most errors are visible in the uvicorn console
2. **Check browser console** - Frontend errors appear in DevTools (F12)
3. **Review `.env` configuration** - Compare with `.env.example`
4. **Test individual services** - Use curl commands above to isolate issues
5. **Check service logs**:
   ```bash
   # Backend logs
   tail -f uvicorn.log
   
   # Neo4j logs
   docker logs neo4j
   ```

---

## Performance Optimization Tips

1. **Document Upload:**
   - Upload files during off-peak times
   - Use smaller batch sizes (5-10 files at once)
   - Monitor backend CPU/memory usage

2. **Chat Performance:**
   - Use Groq for fast inference (8B model)
   - Adjust `limit` parameter (default: 5 chunks)
   - Consider caching frequently asked questions

3. **Graph Queries:**
   - Index documents incrementally
   - Use specific entity names for faster searches
   - Monitor Neo4j memory usage

4. **Evaluation:**
   - Run evaluations asynchronously (synchronous=false)
   - Use smaller sample sizes for quick tests
   - Schedule evaluations during low-traffic periods

---

**Last Updated:** 2026-07-03
**Version:** 0.7.0
