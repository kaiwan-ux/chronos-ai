#!/usr/bin/env python3
"""
Check the status of all monitoring services
"""
import httpx

def check_service(name, url, expected_status=200):
    """Check if a service is accessible"""
    try:
        response = httpx.get(url, timeout=2.0, follow_redirects=True)
        if response.status_code == expected_status or response.status_code < 400:
            return "✅ UP", response.status_code
        else:
            return f"⚠️ ISSUE (HTTP {response.status_code})", response.status_code
    except httpx.ConnectError:
        return "❌ DOWN (Connection refused)", None
    except httpx.TimeoutException:
        return "❌ DOWN (Timeout)", None
    except Exception as e:
        return f"❌ ERROR: {str(e)[:30]}", None

def main():
    print("=" * 70)
    print("📊 Chronos AI - Monitoring Status Check")
    print("=" * 70)
    print()
    
    services = [
        ("Backend API", "http://localhost:8000/health"),
        ("Metrics Endpoint", "http://localhost:8000/metrics"),
        ("Prometheus", "http://localhost:9090/-/ready"),
        ("Grafana", "http://localhost:3001/api/health"),
        ("Frontend", "http://localhost:3000"),
    ]
    
    results = []
    max_name_len = max(len(name) for name, _ in services)
    
    for name, url in services:
        status, code = check_service(name, url)
        results.append((name, url, status, code))
        
        # Print immediately
        status_str = status.split()[0]  # Get just the emoji and status
        code_str = f"(HTTP {code})" if code else ""
        print(f"{name:{max_name_len}} : {status_str:15} {code_str}")
    
    print()
    print("=" * 70)
    
    # Count statuses
    up_count = sum(1 for _, _, status, _ in results if "✅" in status)
    total_count = len(results)
    
    if up_count == total_count:
        print("✅ ALL SERVICES ARE RUNNING!")
    elif up_count > 0:
        print(f"⚠️ PARTIAL: {up_count}/{total_count} services are running")
    else:
        print("❌ NO SERVICES ARE RUNNING")
    
    print("=" * 70)
    print()
    
    # Provide guidance based on status
    if up_count == 0:
        print("🚀 To start services:")
        print()
        print("1. Start backend:")
        print("   python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000")
        print()
        print("2. Start monitoring (in new terminal):")
        print("   cd deployment && docker-compose up -d prometheus grafana")
        print()
        print("3. Start frontend (in new terminal):")
        print("   cd frontend && npm run dev")
        print()
    elif "❌" in str(results[0][2]):  # Backend down
        print("⚠️ Backend is not running. Start it with:")
        print("   python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000")
        print()
    elif "❌" in str(results[2][2]) or "❌" in str(results[3][2]):  # Prometheus or Grafana down
        print("⚠️ Monitoring services not running. Start them with:")
        print("   cd deployment && docker-compose up -d prometheus grafana")
        print()
    else:
        print("✅ Services are ready!")
        print()
        print("Access your dashboards:")
        print("  • Metrics: http://localhost:8000/metrics")
        print("  • Prometheus: http://localhost:9090")
        print("  • Grafana: http://localhost:3001 (admin/chronos_grafana_secret)")
        print("  • Frontend: http://localhost:3000")
        print()
        print("📖 Full guide: MONITORING_QUICKSTART.md")
        print()

if __name__ == "__main__":
    main()
