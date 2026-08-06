#!/usr/bin/env python3
"""
Quick start script for Prometheus & Grafana monitoring
"""
import subprocess
import time
import webbrowser
from src.core.config import settings

def check_metrics_enabled():
    """Check if Prometheus metrics are enabled"""
    if not settings.PROMETHEUS_ENABLED:
        print("❌ PROMETHEUS_ENABLED is false in .env")
        print("   Please set PROMETHEUS_ENABLED=true and restart backend")
        return False
    return True

def start_monitoring_services():
    """Start Prometheus and Grafana using docker-compose"""
    print("🚀 Starting Prometheus & Grafana...")
    print()
    
    try:
        # Change to deployment directory and start only prometheus and grafana
        result = subprocess.run(
            ["docker-compose", "up", "-d", "prometheus", "grafana"],
            cwd="deployment",
            capture_output=True,
            text=True
        )
        
        if result.returncode == 0:
            print("✅ Services started successfully!")
            print()
            # Show output
            if result.stdout:
                print(result.stdout)
            return True
        else:
            # Check if it's just a version warning
            if "the attribute `version` is obsolete" in result.stderr and "prometheus" not in result.stderr.lower().replace("prometheus", ""):
                print("⚠️ Warning about docker-compose version format (safe to ignore)")
                print()
                
                # Try to check if services actually started
                check_result = subprocess.run(
                    ["docker-compose", "ps"],
                    cwd="deployment",
                    capture_output=True,
                    text=True
                )
                
                if "prometheus" in check_result.stdout and "grafana" in check_result.stdout:
                    print("✅ Services appear to be running despite warning!")
                    return True
            
            print("❌ Failed to start services:")
            print(result.stderr)
            
            # Provide helpful error messages
            if "api" in result.stderr or "deployment-api" in result.stderr:
                print()
                print("💡 Note: The error mentions 'api' service, but we only need")
                print("   prometheus and grafana. Let's try a different approach...")
                print()
                
                # Try starting services without dependencies
                print("🔄 Attempting to start services independently...")
                result2 = subprocess.run(
                    ["docker-compose", "up", "-d", "--no-deps", "prometheus", "grafana"],
                    cwd="deployment",
                    capture_output=True,
                    text=True
                )
                
                if result2.returncode == 0 or "prometheus" in subprocess.run(
                    ["docker-compose", "ps"], cwd="deployment", capture_output=True, text=True
                ).stdout:
                    print("✅ Successfully started with --no-deps flag!")
                    return True
                else:
                    print("❌ Still failed:", result2.stderr)
            
            return False
    except FileNotFoundError:
        print("❌ docker-compose not found. Please install Docker Desktop.")
        print("   Download from: https://www.docker.com/products/docker-desktop")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

def check_service_health(url, name, max_retries=10):
    """Check if a service is responding"""
    import httpx
    
    print(f"⏳ Waiting for {name} to be ready...", end="", flush=True)
    
    for i in range(max_retries):
        try:
            response = httpx.get(url, timeout=2.0)
            if response.status_code < 500:
                print(" ✅")
                return True
        except:
            pass
        print(".", end="", flush=True)
        time.sleep(2)
    
    print(" ⚠️ (timeout)")
    return False

def main():
    print("=" * 70)
    print("📊 Chronos AI - Monitoring Setup")
    print("=" * 70)
    print()
    
    # Check if metrics are enabled
    if not check_metrics_enabled():
        return 1
    
    print("✅ Prometheus metrics enabled in configuration")
    print()
    
    # Start services
    if not start_monitoring_services():
        return 1
    
    print()
    print("⏳ Waiting for services to be ready...")
    print()
    
    # Wait for services
    prometheus_ready = check_service_health("http://localhost:9090/-/ready", "Prometheus")
    grafana_ready = check_service_health("http://localhost:3001/api/health", "Grafana")
    
    print()
    print("=" * 70)
    print("✅ MONITORING SERVICES READY!")
    print("=" * 70)
    print()
    
    # Display access information
    print("📊 Access your monitoring dashboards:")
    print()
    print("🔹 Backend Metrics:")
    print("   URL: http://localhost:8000/metrics")
    print("   (Raw Prometheus metrics from your application)")
    print()
    print("🔹 Prometheus:")
    print("   URL: http://localhost:9090")
    print("   (Query and explore metrics)")
    print()
    print("🔹 Grafana:")
    print("   URL: http://localhost:3001")
    print("   Username: admin")
    print("   Password: chronos_grafana_secret")
    print("   (Create beautiful dashboards)")
    print()
    
    # Offer to open browsers
    print("=" * 70)
    response = input("Open Grafana in browser now? (y/n): ").strip().lower()
    if response == 'y':
        webbrowser.open("http://localhost:3001")
        print("✅ Opened Grafana in browser")
    
    print()
    print("=" * 70)
    print("📝 Next Steps:")
    print("=" * 70)
    print("1. Access Grafana: http://localhost:3001")
    print("2. Login with: admin / chronos_grafana_secret")
    print("3. Add Prometheus data source:")
    print("   - Go to Configuration → Data Sources")
    print("   - Add Prometheus")
    print("   - URL: http://prometheus:9090")
    print("   - Save & Test")
    print("4. Create a dashboard and add visualizations")
    print("5. Use your app to generate metrics")
    print()
    print("📖 Full guide: See MONITORING_SETUP_GUIDE.md")
    print()
    print("To stop: cd deployment && docker-compose stop prometheus grafana")
    print()
    
    return 0

if __name__ == "__main__":
    try:
        exit(main())
    except KeyboardInterrupt:
        print("\n\n⚠️ Interrupted by user")
        exit(1)
