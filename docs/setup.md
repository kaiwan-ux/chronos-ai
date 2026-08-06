# Chronos AI - Developer Setup Instructions

This document guides developers through setting up the local development environment for **Chronos AI**.

## Prerequisites

- **Python 3.12** or higher.
- **Docker** and **Docker Compose** (for containerized setup).
- **uv** (Optional but highly recommended package manager).

---

## 1. Local Native Setup (Recommended)

### Option A: Setup using standard pip

1. **Clone the repository and enter the directory**:
   ```bash
   cd "c:/Users/Tech Mehal/Desktop/chronos ai"
   ```

2. **Create a virtual environment**:
   ```bash
   python -m venv .venv
   ```

3. **Activate the virtual environment**:
   - **Windows (PowerShell)**:
     ```powershell
     .venv\Scripts\Activate.ps1
     ```
   - **Windows (CMD)**:
     ```cmd
     .venv\Scripts\activate.bat
     ```
   - **macOS / Linux**:
     ```bash
     source .venv/bin/activate
     ```

4. **Install development dependencies**:
   ```bash
   pip install --upgrade pip
   pip install -r requirements-dev.txt
   ```

---

### Option B: Setup using `uv` (Fastest)

1. **Install uv (if not already installed)**:
   - **Windows (PowerShell)**:
     ```powershell
     powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
     ```
   - **macOS / Linux**:
     ```bash
     curl -LsSf https://astral.sh/uv/install.sh | sh
     ```

2. **Create and sync environment**:
   ```bash
   uv venv
   # Activate virtualenv (using appropriate OS command from Option A)
   uv pip install -r requirements-dev.txt
   ```

---

## 2. Environment Configuration

1. **Copy the example configuration to a local `.env` file**:
   ```bash
   copy .env.example .env
   ```

2. **Adjust configuration variables** inside `.env` as required (CORS origins, JWT secrets, etc.).

---

## 3. Launching the Application

1. **Native local start (FastAPI dev mode)**:
   Make sure your virtual environment is active, then execute:
   ```bash
   uvicorn src.main:app --reload --host 127.0.0.1 --port 8000
   ```
2. **Access local instances**:
   - Interactive Swagger API documentation: [http://localhost:8000/docs](http://localhost:8000/docs)
   - Alternative Redoc documentation: [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## 4. Docker Containerized Setup

To build and run the services in local development mode using Docker Compose:

1. **Build and start services**:
   ```bash
   docker-compose -f deployment/docker-compose.yml up --build
   ```
2. **Stopping services**:
   ```bash
   docker-compose -f deployment/docker-compose.yml down
   ```

---

## 5. Testing & Code Quality

### Running Tests
Execute unit and integration tests using pytest:
```bash
pytest
```

### Formatting and Linting Checks
To run formatters and linters manually before committing:
```bash
# Run Ruff linting
ruff check .

# Fix auto-fixable Ruff lint errors
ruff check . --fix

# Run Black formatting check
black --check .

# Run Black formatting directly
black .

# Run Isort import ordering check
isort --check-only .

# Order imports directly
isort .
```

### Pre-commit hooks
To install and register pre-commit hooks to automate checks on git commits:
```bash
pre-commit install
```
To run the pre-commit checks on all files manually:
```bash
pre-commit run --all-files
```
