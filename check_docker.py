#!/usr/bin/env python3
"""
Check if Docker is running and provide guidance
"""
import subprocess
import sys

def check_docker():
    """Check if Docker daemon is running"""
    print("=" * 70)
    print("🐳 Checking Docker Status")
    print("=" * 70)
    print()
    
    try:
        result = subprocess.run(
            ["docker", "ps"],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode == 0:
            print("✅ Docker is running!")
            print()
            print("Running containers:")
            print(result.stdout)
            print()
            print("=" * 70)
            print("✅ You can now start monitoring services:")
            print("=" * 70)
            print()
            print("Option 1 (Automated):")
            print("  python start_monitoring.py")
            print()
            print("Option 2 (Manual):")
            print("  cd deployment")
            print("  docker-compose up -d prometheus grafana")
            print()
            return True
        else:
            print("❌ Docker is installed but not responding")
            print()
            print(result.stderr)
            return False
            
    except FileNotFoundError:
        print("❌ Docker is not installed")
        print()
        print("=" * 70)
        print("📥 Installation Options:")
        print("=" * 70)
        print()
        print("Option 1: Install Docker Desktop (Recommended)")
        print("  Download from: https://www.docker.com/products/docker-desktop")
        print("  - Easiest setup")
        print("  - Everything works out of the box")
        print()
        print("Option 2: Use manual setup (No Docker)")
        print("  Read: start_monitoring_manual.md")
        print("  - Install Prometheus & Grafana directly on Windows")
        print("  - More steps but no Docker needed")
        print()
        return False
        
    except subprocess.TimeoutExpired:
        print("❌ Docker command timed out")
        print()
        print("Docker might be starting up. Please wait a moment and try again.")
        return False
        
    except Exception as e:
        print(f"❌ Error checking Docker: {e}")
        return False

def check_docker_desktop():
    """Check if Docker Desktop is running (Windows)"""
    print("=" * 70)
    print("🐳 Docker Desktop Status Check")
    print("=" * 70)
    print()
    
    try:
        # Check if Docker Desktop process is running
        result = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Docker Desktop.exe"],
            capture_output=True,
            text=True
        )
        
        if "Docker Desktop.exe" in result.stdout:
            print("✅ Docker Desktop process is running")
        else:
            print("❌ Docker Desktop is not running")
            print()
            print("To start Docker Desktop:")
            print("  1. Press Windows key")
            print("  2. Search for 'Docker Desktop'")
            print("  3. Click to open")
            print("  4. Wait for it to fully start (green icon in system tray)")
            print("  5. Run this script again")
            print()
            return False
    except Exception as e:
        print(f"Note: Could not check Docker Desktop status: {e}")
    
    return True

def main():
    # First check if Docker Desktop is running
    if sys.platform == "win32":
        check_docker_desktop()
        print()
    
    # Then check if Docker daemon is accessible
    docker_running = check_docker()
    
    if not docker_running:
        print()
        print("=" * 70)
        print("🔄 Alternative: View Metrics Without Monitoring Setup")
        print("=" * 70)
        print()
        print("You can still view your application metrics!")
        print()
        print("1. Make sure your backend is running:")
        print("   python -m uvicorn src.main:app --reload")
        print()
        print("2. View metrics in browser:")
        print("   http://localhost:8000/metrics")
        print()
        print("3. Or run:")
        print("   python test_metrics.py")
        print()
        return 1
    
    return 0

if __name__ == "__main__":
    exit(main())
