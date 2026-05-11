## ⚡ QuickStart — Run everything right now

### 1. Start the Backend (FastAPI + MongoDB)
```powershell
# From the project folder (files/)
.\.venv312\Scripts\uvicorn.exe main:app --reload --port 8000
```

### 2. Start the Frontend (React + Vite)
```powershell
cd frontend
npm run dev -- --port 3000
```
Then open **http://localhost:3000** in your browser.

---

## 🏗️ Architecture Status

| Component | Status | Port |
|---|---|---|
| **Backend** | ✅ MongoDB Connected | 8000 |
| **Frontend Dashboard (Primary Input UI)** | ✅ React (Vite) | 3000 |
| **Legacy HTML Dashboard** | ✅ Templates/Static | 8000 |

---

## Which venv to use?

| venv | Python | Status |
|---|---|---|
| `.venv312` ✅ | Python 3.12 | **Use this one** — all deps pre-installed |
| `.venv` ⚠️ | Python 3.14 | Broken — `pydantic-core` has no wheel for Py3.14 yet |

---

## Step-by-Step Setup (first time)

### 1. Activate the virtual environment

**PowerShell** (recommended on Windows):
```powershell
.\.venv312\Scripts\Activate.ps1
```

**CMD**:
```cmd
.venv312\Scripts\activate.bat
```

> You'll see `(.venv312)` in your prompt when active.

### 2. Install / verify dependencies

```powershell
.\.venv312\Scripts\pip.exe install -r requirements.txt
```

> All core deps (fastapi, uvicorn, pydantic, scapy, pymongo) are already installed in `.venv312`.

### 3. Run the server

```powershell
.\.venv312\Scripts\uvicorn.exe main:app --reload --port 8000
```

You should see:
```
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000
```

### 4. Open the Dashboard

Go to **http://localhost:3000** in your browser.

- Use this as the main dashboard for user input and controls.
- Legacy dashboard remains at **http://localhost:8000/dashboard**.

The interactive dashboard shows:
- 📊 **Live Stats**: Processed, Kept, Cleaned (Real-time)
- 📡 **Live Stream**: Direct feed from the backend via WebSockets
- 🗄️ **Storage Status**: Green "MONGO" indicator means it's using MongoDB Atlas/Local
- 📝 **Inspector**: Clicking any packet shows the raw record details

---

## 🛠️ Verifying MongoDB Connection

To be 100% sure the system is using MongoDB:

1. Open your browser and go to: [http://localhost:8000/health](http://localhost:8000/health)
2. Look for the `storage` section:
   ```json
   "storage": {
     "storage_mode": "mongodb",      // <-- MUST SAY MONGODB
     "mongodb_connected": true,      // <-- MUST BE TRUE
     ...
   }
   ```
3. If it says `json_fallback`, check your `.env` file for correct URI spelling.

---

## Optional: Enable MongoDB (Primary Storage)

By default the system saves to `storage.json`. To use MongoDB:

```powershell
# PowerShell — set before running uvicorn
$env:MONGO_URI = "mongodb://localhost:27017"
$env:MONGO_DB  = "ldhs"      # optional, default is "ldhs"

.\.venv312\Scripts\uvicorn.exe main:app --reload --port 8000
```

Check that Mongo is active:
```
curl http://localhost:8000/health
# "storage_mode": "mongodb" confirms it
```

---

## Optional: Enable ML Classification

Install the ML stack (requires C++ build tools on Windows):
```powershell
.\.venv312\Scripts\pip.exe install pandas scikit-learn joblib
# Optional XGBoost:
.\.venv312\Scripts\pip.exe install xgboost
```

Then train the model after generating some data:
```powershell
# 1. Generate training data
curl http://localhost:8000/simulate?count=100

# 2. Train
curl -X POST "http://localhost:8000/ml/train?algorithm=random_forest"

# 3. Check
curl http://localhost:8000/ml/status
```

---

## Quick API Test (copy-paste these)

```powershell
# Run a simulation (20 packets)
curl "http://localhost:8000/simulate?count=20"

# Process one packet manually
curl -X POST http://localhost:8000/packet `
  -H "Content-Type: application/json" `
  -d '{"layer":"transport","session_id":"sess_X1","session_ttl":0}'

# View stats
curl http://localhost:8000/stats

# Health check (DB + ML status)
curl http://localhost:8000/health

# Application layer logs
curl http://localhost:8000/storage/logs

# Reset everything
curl -X DELETE http://localhost:8000/reset
```

---

## Common Mistakes

| ❌ Wrong | ✅ Correct |
|---|---|
| `unicorn main:app` | `.\.venv312\Scripts\uvicorn.exe main:app` |
| `source .venv/activate` | `.\.venv312\Scripts\Activate.ps1` |
| `python main.py` | `uvicorn main:app --reload --port 8000` |
| Using `.venv` (Py3.14) | Use `.venv312` (Py3.12) |

---

## Stopping the Server

Press **Ctrl + C** in the terminal where uvicorn is running.

---

## Where Things Live

```
files/
├── main.py              ← FastAPI app (start here)
├── requirements.txt     ← Dependencies
├── storage.json         ← Auto-created, JSON data store
├── .venv312/            ← ✅ Use this virtual environment
├── templates/
│   └── dashboard.html   ← Web dashboard (served at /)
└── docs/
    ├── idea.md          ← Project concept & architecture
    ├── todo.md          ← Task backlog
    ├── currentstatus.md ← What's working / broken
    └── issues.md        ← Bug tracker
```
