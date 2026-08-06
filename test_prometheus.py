#!/usr/bin/env python3
"""
Test Prometheus setup and generate some metrics
"""
import httpx
import time

def test_prometheus_targets():
    """Check if Prometheus can see your backend"""
    print("=" * 70)
    print("🔍 Checking Prometheus Targets")
    print("=" * 70)
    print()
    
    try:
        response = httpx.get("http://localhost:9090/api/v1/targets", timeout=5.0)
        if response.status_code == 200:
            data = response.json()
            targets = data.get("data", {}).get("activeTargets", [])
            
            chronos_api = None
            for target in targets:
                if "chronos-api" in target.get("labels", {}).get("job", ""):
                    chronos_api = target
                    break
            
            if chronos_api:
                health = chronos_api.get("health", "unknown")
                last_scrape = chronos_api.get("lastScrape", "unknown")
                scrape_url = chronos_api.get("scrapeUrl", "unknown")
                
                if health == "up":
                    print("✅ Prometheus CAN see your backend!")
                    print(f"   URL: {scrape_url}")
                    print(f"   Status: {health.upper()}")
                    print(f"   Last scraped: {last_scrape}")
                    return True
                else:
                    print("❌ Prometheus sees your backend but it's DOWN")
                    print(f"   URL: {scrape_url}")
                    print(f"   Status: {health.upper()}")
                    print()
                    print("Solution: Make sure your backend is running:")
                    print("  python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000")
                    return False
            else:
                print("⚠️ Prometheus is running but 'chronos-api' target not found")
                print()
                print("Found targets:")
                for target in targets:
                    print(f"  - {target.get('labels', {}).get('job', 'unknown')}")
                return False
        else:
            print(f"❌ Prometheus API returned: {response.status_code}")
            return False
    except httpx.ConnectError:
        print("❌ Cannot connect to Prometheus at http://localhost:9090")
        print()
        print("Solution: Start Prometheus:")
        print("  cd deployment && docker-compose up -d prometheus")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

def generate_metrics():
    """Generate some metrics by hitting your backend"""
    print()
    print("=" * 70)
    print("🎬 Generating Metrics")
    print("=" * 70)
    print()
    
    print("Hitting your backend to generate metrics...")
    print()
    
    endpoints = [
        "http://localhost:8000/health",
        "http://localhost:8000/metrics",
        "http://localhost:8000/docs",
    ]
    
    for endpoint in endpoints:
        try:
            response = httpx.get(endpoint, timeout=5.0)
            if response.status_code < 400:
                print(f"✅ {endpoint} - OK")
            else:
                print(f"⚠️ {endpoint} - HTTP {response.status_code}")
        except httpx.ConnectError:
            print(f"❌ {endpoint} - Cannot connect")
            print()
            print("Your backend is not running!")
            print("Start it with:")
            print("  python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000")
            return False
        except Exception as e:
            print(f"❌ {endpoint} - Error: {e}")
    
    print()
    print("✅ Metrics generated! Waiting for Prometheus to scrape...")
    time.sleep(3)
    return True

def test_prometheus_query():
    """Test a simple Prometheus query"""
    print()
    print("=" * 70)
    print("📊 Testing Prometheus Query")
    print("=" * 70)
    print()
    
    query = "chronos_http_requests_total"
    print(f"Query: {query}")
    print()
    
    try:
        response = httpx.get(
            "http://localhost:9090/api/v1/query",
            params={"query": query},
            timeout=5.0
        )
        
        if response.status_code == 200:
            data = response.json()
            result = data.get("data", {}).get("result", [])
            
            if result:
                print(f"✅ Found {len(result)} metrics!")
                print()
                print("Sample metrics:")
                for metric in result[:5]:
                    labels = metric.get("metric", {})
                    value = metric.get("value", [None, "0"])[1]
                    endpoint = labels.get("endpoint", "unknown")
                    method = labels.get("method", "unknown")
                    status = labels.get("status_code", "unknown")
                    print(f"  {method} {endpoint} [{status}] = {value}")
                
                if len(result) > 5:
                    print(f"  ... and {len(result) - 5} more")
                
                return True
            else:
                print("⚠️ Query successful but no data found")
                print()
                print("This means:")
                print("  1. Prometheus is working")
                print("  2. But no metrics have been collected yet")
                print()
                print("Solution:")
                print("  - Wait 10-15 seconds for Prometheus to scrape")
                print("  - Or generate more activity by using your app")
                return False
        else:
            print(f"❌ Query failed: HTTP {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Error querying Prometheus: {e}")
        return False

def provide_next_steps():
    """Provide guidance based on test results"""
    print()
    print("=" * 70)
    print("📝 Next Steps")
    print("=" * 70)
    print()
    print("1. Open Prometheus: http://localhost:9090")
    print()
    print("2. Try these queries:")
    print("   chronos_http_requests_total")
    print("   rate(chronos_http_requests_total[1m])")
    print("   sum(chronos_llm_requests_total)")
    print()
    print("3. Check targets: http://localhost:9090/targets")
    print()
    print("4. Open Grafana: http://localhost:3001")
    print("   Login: admin / chronos_grafana_secret")
    print()
    print("5. Use your app to generate more metrics!")
    print("   http://localhost:3000")
    print()

def main():
    print()
    print("🔧 Prometheus Setup Tester")
    print()
    
    # Test 1: Check if Prometheus can see backend
    targets_ok = test_prometheus_targets()
    
    if not targets_ok:
        print()
        print("=" * 70)
        print("❌ Fix the issues above first, then run this script again")
        print("=" * 70)
        return 1
    
    # Test 2: Generate metrics
    metrics_ok = generate_metrics()
    
    if not metrics_ok:
        return 1
    
    # Test 3: Query metrics
    query_ok = test_prometheus_query()
    
    # Provide guidance
    provide_next_steps()
    
    if targets_ok and metrics_ok:
        print("=" * 70)
        print("✅ SUCCESS! Everything is working!")
        print("=" * 70)
        print()
        return 0
    else:
        return 1

if __name__ == "__main__":
    exit(main())
