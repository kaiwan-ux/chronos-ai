#!/usr/bin/env python3
"""
Test script to verify Prometheus metrics are working
"""
import httpx

def test_metrics_endpoint():
    """Test if /metrics endpoint is accessible"""
    print("=" * 70)
    print("🔍 Testing Prometheus Metrics Endpoint")
    print("=" * 70)
    print()
    
    url = "http://localhost:8000/metrics"
    print(f"Testing: {url}")
    print()
    
    try:
        response = httpx.get(url, timeout=5.0)
        
        if response.status_code == 200:
            content = response.text
            
            print("✅ Metrics endpoint is working!")
            print()
            print("=" * 70)
            print("📊 Sample Metrics (first 50 lines):")
            print("=" * 70)
            
            lines = content.split('\n')[:50]
            for line in lines:
                if line and not line.startswith('#'):
                    print(line)
            
            print()
            print("=" * 70)
            print("📈 Metric Categories Found:")
            print("=" * 70)
            
            # Count different metric types
            categories = {}
            for line in content.split('\n'):
                if line.startswith('chronos_'):
                    metric_name = line.split('{')[0].split(' ')[0]
                    category = metric_name.split('_')[1] if len(metric_name.split('_')) > 1 else 'other'
                    categories[category] = categories.get(category, 0) + 1
            
            for category, count in sorted(categories.items()):
                print(f"  - {category}: {count} metrics")
            
            print()
            print("=" * 70)
            print("✅ Success! Your metrics are working correctly.")
            print("=" * 70)
            print()
            print("Next steps:")
            print("1. Run: python start_monitoring.py")
            print("2. Access Prometheus: http://localhost:9090")
            print("3. Access Grafana: http://localhost:3001")
            print()
            
            return True
            
        elif response.status_code == 404:
            print("❌ Metrics endpoint not found (404)")
            print()
            print("Possible causes:")
            print("1. Backend is not running")
            print("2. PROMETHEUS_ENABLED is false in .env")
            print()
            print("Solutions:")
            print("1. Check your .env file: PROMETHEUS_ENABLED=true")
            print("2. Restart your backend server")
            print("3. Try: python -m uvicorn src.main:app --reload")
            return False
        else:
            print(f"❌ Unexpected status code: {response.status_code}")
            return False
            
    except httpx.ConnectError:
        print("❌ Cannot connect to backend at http://localhost:8000")
        print()
        print("Please start your backend server:")
        print("  python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000")
        print()
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

if __name__ == "__main__":
    success = test_metrics_endpoint()
    exit(0 if success else 1)
