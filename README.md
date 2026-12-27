# CloudWise — Service-Model & Cost Advisor

## 1. Project Overview
- **Project Name:** CloudWise
- **Student Name & Section:** Rewant Attray (`CSE-24`)
- **Roll Number:** `2500320100909`
- **Problem Number:** 2 — Service-Model & Cost Advisor
- **Summary:** Compare IaaS, PaaS, SaaS, and On-Prem costs with 24-hour elasticity simulation.

---

## 2. System Parameters
All tunable parameters and rate-card constants are stored in **[config.py](config.py)** so any live parameter change takes one edit.

| Parameter | Value | File Location |
|---|---|---|
| Target Utilisation | `70%` (`0.70`) | `config.py` (`TARGET_UTILISATION`) |
| Minimum Instances | `1` at every hour | `config.py` (`MIN_INSTANCES`) |
| Scale-Up Delay | `1` hour | `config.py` (`SCALE_UP_DELAY_HOURS`) |
| Billing Month | `30` days (`720` hours) | `config.py` (`DAYS_PER_MONTH`, `HOURS_PER_MONTH`) |
| IaaS Small / Medium / Large | `100` (₹4/hr) / `200` (₹8/hr) / `400` (₹16/hr) req/s | `config.py` (`IAAS_TIERS`) |
| Reserved IaaS Discount | `40%` off for `720` hrs/mo | `config.py` (`RESERVED_DISCOUNT`) |
| PaaS | `150` req/s, ₹6/hr (scales 1 at a time) | `config.py` (`PAAS_CONFIG`) |
| SaaS | ₹150/user/mo, Unlimited capacity | `config.py` (`SAAS_CONFIG`) |
| On-Premises | `400` req/s, ₹2,40,000 / 36 mo + ₹3,000/mo ops | `config.py` (`ON_PREM_CONFIG`) |
| Storage & Data Transfer Out | ₹2/GB-mo & ₹5/GB | `config.py` (`STORAGE_RATE_PER_GB_MONTH`, `TRANSFER_RATE_PER_GB`) |

---

## 3. Technical Architecture

![CloudWise Architecture Diagram](architecture.png)

```mermaid
flowchart LR
  User["User Browser\n(HTML / CSS / JS + Chart.js)"] -->|HTTPS / JSON| API["FastAPI Backend\n(Vercel Serverless Python - PaaS)"]
  API -->|Stateless Estimation| Engine["estimator.py + config.py"]
  API -->|Read / Write Scenarios| DB["PostgreSQL\n(Neon Free Tier - DBaaS)"]
```

- **Frontend:** Vanilla HTML/CSS/JavaScript + Chart.js (served via Vercel). Zero build step, easy to inspect and modify.
- **Backend (PaaS — Vercel Serverless Python):** Python FastAPI. Stateless REST API; no workload or scenario state is kept in server memory or local server disk in production.
- **Database (DBaaS — Neon PostgreSQL):** Stores saved scenarios (`id`, `name`, `workload_json`, `result_json`, `created_at`) via `DATABASE_URL`. Falls back to local SQLite (`cloudwise_local.db`) only when running offline without `DATABASE_URL`.
- **Why PaaS + DBaaS:** Instead of managing Linux VMs (IaaS), OS patches, and manual backups, PaaS lets us deploy directly from GitHub with auto-HTTPS, while managed Postgres persists scenarios across server restarts.

---

## 4. Proof of Zero Cost
| Service | Role | Free-Tier Limits | Cost |
|---|---|---|---|
| **Render** | FastAPI Web Service (PaaS) | 750 free instance hours/mo, 512 MB RAM, auto-sleep on idle | ₹0 |
| **Supabase / Neon** | Managed PostgreSQL (DBaaS) | 500 MB database storage, unlimited API/SQL requests within free quota | ₹0 |
| **GitHub** | Source Control & CI/CD trigger | Unlimited public/private repos | ₹0 |
| **Chart.js (CDN)** | Client-side charts | Open-source MIT library | ₹0 |

---

## 5. Scaling to 800 Users
If 800 concurrent users hit CloudWise simultaneously:
1. **What fails first:**
   - **Database connections:** Opening a new TCP/Postgres connection per request (`psycopg2.connect`) will hit Supabase/Neon's free-tier connection limit (~20–60 direct connections) before CPU saturates.
   - **Single-worker Uvicorn process:** Synchronous DB calls block the event loop under heavy concurrent writes.
2. **How to handle it cleanly:**
   - Add a **connection pool** (e.g. `psycopg2.pool.ThreadedConnectionPool` or Supabase's PgBouncer pooler URL) to reuse DB connections.
   - Run **multiple Uvicorn/Gunicorn workers** behind a load balancer and enable **horizontal auto-scaling** (elasticity), because our FastAPI backend is completely stateless.
   - Cache `/api/config` and read-heavy `/api/scenarios/{id}` responses using HTTP `Cache-Control` headers.

---

## 6. Setup and API

### Local Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn main:app --reload --port 8000
```
Open `http://localhost:8000` in your browser.

### Run Tests
```powershell
pytest -v
```

### Environment Variables (`.env.example`)
| Variable | Purpose |
|---|---|
| `ROLL_NO` | Student roll number returned by `GET /health` |
| `DATABASE_URL` | PostgreSQL connection string (leave blank for local SQLite fallback) |
| `PORT` | HTTP server port (default `8000`) |

### API Endpoints
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Returns `{"roll_no", "problem": 2, "commit"}` |
| `GET` | `/api/config` | Returns system parameters and rate card from `config.py` |
| `POST` | `/api/estimate` | Computes monthly costs, 24-hr elasticity simulation, break-even, and recommendation |
| `POST` | `/api/scenarios` | Estimates and saves a scenario to the database |
| `GET` | `/api/scenarios` | Lists all saved scenarios |
| `GET` | `/api/scenarios/{id}` | Fetches a saved scenario by ID |
| `DELETE` | `/api/scenarios/{id}` | Deletes a saved scenario by ID |
| `GET` | `/scenario/{id}` | Opens the web UI preloaded with the saved scenario |

---

## 7. Important Links
- **Live Deployed URL:** https://cloudwise-wheat-phi.vercel.app/
- **GitHub Repository:** https://github.com/RewantAttray/Cloudwise
- **Video Walkthrough:** https://drive.google.com/file/d/1YMD7x8ATM2B79x2YZayffbhRUz-CpZBW/view?usp=sharing

---

## 8. Declaration
This project is my own work for the Cloud Hackathon 2026 (`25VA302` Fundamental Cloud Computing). AI coding assistants were used to help structure the FastAPI boilerplate, frontend charts, and unit tests, and every formula and file has been reviewed and understood for demonstration.
