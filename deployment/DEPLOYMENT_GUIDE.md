# TREE GUARD — Production Deployment, External Credentials & Operations Guide

Office of the Sub-Collector, Padmanabhapuram (Kanniyakumari District)  
Architecture: **React + Vite PWA (Frontend) -> Python FastAPI (Backend) -> PostgreSQL + PostGIS (Database)**

---

## 1. Architecture Overview

TREE GUARD runs as two strictly decoupled services plus a spatial PostgreSQL database:

1. **Frontend (`/`):** React 19 + Vite + Tailwind CSS v4 + Leaflet + Recharts + Workbox PWA. Communicates with FastAPI using `VITE_API_URL` (or same-origin `/api` reverse proxy in Docker/Nginx).
2. **Backend (`/backend`):** Python 3.11+ FastAPI + SQLAlchemy 2.0 + GeoAlchemy2 + Alembic + OpenCV + Rasterio + Shapely. Exposes REST JSON, WebSocket (`/ws/notifications`), and RBAC-protected `/api/files/*` endpoints.
3. **Database:** PostgreSQL 15+ with `postgis` extension enabled (`30` relational + spatial tables with GIST indexes).

---

## 2. Database Deployment (Supabase PostgreSQL + PostGIS)

1. Create a Supabase project (PostgreSQL 15+).
2. Open the **SQL Editor** in Supabase and enable PostGIS:
   ```sql
   CREATE EXTENSION IF NOT EXISTS postgis;
   SELECT PostGIS_Version();
   ```
3. Copy the direct/transaction-pooler PostgreSQL connection URI and convert the prefix to `postgresql+psycopg://`:
   ```
   DATABASE_URL="postgresql+psycopg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require"
   ```
4. Apply Alembic migrations and seed baseline roles, jurisdictions, and workflow rules:
   ```bash
   cd backend
   PYTHONPATH=.. alembic upgrade head
   PYTHONPATH=.. python -m app.database.seed
   ```

---

## 3. Private Evidence Storage (Supabase Storage)

By default, private tree/inspection/removal/plantation files are stored locally under `UPLOAD_DIR` and served exclusively through FastAPI RBAC-checked routes (`/api/files/{kind}/{id}`).

To use **Supabase Storage** in production:
1. Create a **private** bucket named `treeguard-evidence` in Supabase Storage (never make it public).
2. Set environment variables on the backend host (never in frontend `.env`):
   - `SUPABASE_URL=https://<project-ref>.supabase.co`
   - `SUPABASE_SERVICE_ROLE_KEY=<service-role-key>` (or `SUPABASE_SERVICE_KEY`)
   - `SUPABASE_BUCKET=treeguard-evidence`
3. Verify connectivity from **Admin -> Integration Health** (`/admin/integrations`). Downloads are streamed exclusively through FastAPI RBAC endpoints (`/api/files/{kind}/{id}`).

---

## 4. Backend Deployment (Render or Railway)

### Option A: Render Web Service (Docker)
1. Connect the repository to Render -> **New Web Service** -> select **Docker**.
2. Set **Docker Build Context** to `.` (repository root) and **Dockerfile Path** to `backend/Dockerfile`.
3. Configure environment variables:
   - `DATABASE_URL` (PostgreSQL + PostGIS URL)
   - `JWT_SECRET` (generate with `openssl rand -hex 32`)
   - `CORS_ORIGINS=https://your-frontend.vercel.app`
   - `COOKIE_SECURE=true`
   - `SEED_DEFAULT_PASSWORD=<strong-initial-password>`
4. Set **Pre-Deploy Command** (or startup command):
   ```bash
   alembic upgrade head && python -m app.database.seed
   ```
5. Health check path: `/api/health`.

### Option B: Railway
1. Deploy from root repo using `backend/Dockerfile` (`RAILWAY_DOCKERFILE_PATH=backend/Dockerfile`).
2. Attach a PostGIS-enabled PostgreSQL database plugin or Supabase URI.
3. Add the same environment variables above and verify `https://<railway-domain>/api/docs`.

---

## 5. Frontend Deployment (Vercel)

1. Import the repository into Vercel with **Framework Preset: Vite**.
2. Set **Build Command**: `npm run build` and **Output Directory**: `dist`.
3. Add Environment Variables:
   - `VITE_API_URL=https://your-backend-service.onrender.com`
   - Optional FCM Web Push public keys: `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, `VITE_FIREBASE_MESSAGING_SENDER_ID`, `VITE_FIREBASE_APP_ID`, `VITE_FIREBASE_VAPID_KEY`.
4. Add SPA rewrite rule (`vercel.json` or Vercel UI rewrite `/(.*) -> /index.html`) so deep links like `/track` and `/dashboard/forest` resolve cleanly.
5. Ensure the backend `CORS_ORIGINS` includes the exact Vercel production URL (`https://...vercel.app`).

---

## 6. External Credentials Setup & Admin Health Verification

All external integrations report honest statuses (`NOT CONFIGURED`, `MODEL MISSING`, `CONNECTED`, `CONNECTION FAILED`, `PERMISSION REQUIRED`, `DISABLED`) in **Admin -> Integration Health** (`/admin/integrations`) until credentials or trained weights are supplied.

### A. Google Earth Engine (Preferred Sentinel-2 Provider)
1. Register a Google Cloud project at `https://code.earthengine.google.com/register` and enable the **Earth Engine API** (`earthengine.googleapis.com`).
2. Create a Service Account with Earth Engine Resource Admin / Earth Engine User access, register that service account email in Earth Engine, and download the JSON key file.
3. Set `GEE_PROJECT_ID=<your-gcp-project-id>` and `GEE_SERVICE_ACCOUNT_JSON=/secure/path/gee-sa.json` (or JSON string) in `backend/.env`.
4. Test via **Admin -> Integration Health -> Google Earth Engine -> Test Connection**. Queries use `COPERNICUS/S2_SR_HARMONIZED` with `SCL` cloud masking.

### B. Copernicus Data Space Ecosystem (Sentinel-2 Secondary Provider)
1. Register at `https://dataspace.copernicus.eu/`.
2. Create an OAuth2 client in **User Settings -> OAuth Clients**.
3. Set `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET` in `backend/.env`.

### C. Trained AI Species Classifier (ONNX Runtime)
1. Prepare an openly licensed tree species dataset (see `ai/models/README.md` for Pl@ntNet-300K, iNaturalist, LeafSnap instructions) as `dataset/<species>/*.jpg`.
2. Train and export to ONNX (`(1, 3, 224, 224)` RGB NCHW input):
   ```bash
   python ai/training/train_mobilenet.py --data-dir ./dataset --epochs 20 --out-dir ./ai/models
   python ai/training/validate_onnx.py --model ./ai/models/treeguard_mobilenetv3.onnx --labels ./ai/models/labels.json --image ./sample.jpg
   ```
3. Configure `AI_MODEL_PATH=./ai/models/treeguard_mobilenetv3.onnx` and `AI_LABELS_PATH=./ai/models/labels.json` in `backend/.env`.
4. Verify via `/api/ai/health` or **Admin -> Integration Health**.

### D. SMTP Email Notifications
- Configure `SMTP_HOST`, `SMTP_PORT` (default `587` STARTTLS), `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL` in `backend/.env`.
- Verify from **Admin -> Integration Health** using **Test Connection** and **Send Test Email**. Delivery attempts are recorded in `email_delivery_logs`.

### E. Firebase Cloud Messaging (FCM Web Push)
1. In Firebase Console, create a project and generate a **Service Account JSON** under *Project Settings -> Service Accounts*.
2. Place the downloaded JSON file inside `backend/secrets/firebase-adminsdk.json` (gitignored, never exposed to frontend) and set:
   ```env
   FCM_SERVICE_ACCOUNT_FILE=./secrets/firebase-adminsdk.json
   ```
   *(On Windows, you may use a relative path `./secrets/firebase-adminsdk.json` or an escaped/forward-slash absolute path like `C:/treeguard/backend/secrets/firebase-adminsdk.json`.)*
3. Under *Project Settings -> Cloud Messaging -> Web Push certificates*, generate a **VAPID Key**, and copy the public Firebase Web SDK config into root `.env`:
   - `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, `VITE_FIREBASE_MESSAGING_SENDER_ID`, `VITE_FIREBASE_APP_ID`, `VITE_FIREBASE_VAPID_KEY`.
4. Users opt in from their **Notifications** tab via **Enable Push Notifications** (never auto-prompted on page load).

---

## 7. PWA Installation & Offline Inspection Sync

- **Android / Desktop Chrome / Edge:** Click the **Install App** button in the navigation header or browser address bar icon.
- **iOS Safari:** Tap **Share -> Add to Home Screen**.
- **Offline Inspections:** Forest Officers can capture inspection notes offline; records queue safely in IndexedDB (`treeguard-offline-v1`) and sync automatically to FastAPI once connectivity returns.

---

## 8. Database Backup & Recovery

### Automated Backup (`pg_dump`)
```bash
pg_dump "$DATABASE_URL" --format=custom --no-owner --no-privileges \
  -f "treeguard_backup_$(date +%Y%m%d_%H%M%S).dump"
```

### Restore (`pg_restore`)
```bash
psql "$DATABASE_URL" -c "CREATE EXTENSION IF NOT EXISTS postgis;"
pg_restore --dbname="$DATABASE_URL" --clean --if-exists --no-owner treeguard_backup_YYYYMMDD_HHMMSS.dump
```
