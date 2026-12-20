# Local presentation

Run in PowerShell from the Aarogyam clone, with Python 3.12, uv and Tesseract on PATH. Use a fresh checkout without private JSON.

```powershell
uv venv --python 3.12
uv pip install -r requirements.txt scikit-learn==1.6.1 numpy==2.2.6 scipy==1.15.3
$env:Path = "C:\Program Files\Tesseract-OCR;$env:Path"
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8133 --no-access-log
```

Open http://127.0.0.1:8133/ for both frontend and API. No frontend process is needed. The pins avoid a Windows application control error observed with scikit-learn 1.10. The existing Dockerfile installs Tesseract for Linux.

No API key required. Set environment variables in the server process before startup. The app does not load .env automatically. See .env.example for OPENROUTER_API_KEY, OPENROUTER_BASE_URL, OPENROUTER_MODEL, OPENROUTER_FALLBACK_MODEL, OPENROUTER_TEMPERATURE and OPENROUTER_MAX_TOKENS. Leave model names blank for free discovery. ADMIN_USERNAME and ADMIN_PASSWORD enable admin access. SQLITE_DB_PATH optionally controls the disposable catalog path. PORT applies to Docker.

In a second terminal with the same Tesseract PATH, Edge installed and Node 22+ available:

```powershell
uv pip install playwright
.\.venv\Scripts\python -m pytest -q
node validate_i18n.mjs
.\.venv\Scripts\python qa/journey.py http://127.0.0.1:8133
```
