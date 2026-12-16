# TREE GUARD — Digital Tree-Cutting Permission & Monitoring Platform

**Office of the Sub-Collector, Padmanabhapuram**  
Revenue Administration, Kanniyakumari District, Tamil Nadu

TREE GUARD is an end-to-end digital governance platform managing tree-felling applications, multi-tier revenue and forest verification, GPS-geotagged field inspections, OpenCV/ONNX visual assessment, Sentinel-2 satellite vegetation change monitoring, compensatory plantation survival tracking, and real-time citizen notifications.

---

## Architecture Overview

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, React Router, Axios, Leaflet / React Leaflet (with MarkerCluster), Recharts, Workbox PWA, and IndexedDB offline field inspection queue.
- **Backend (Primary FastAPI + PostGIS Stack)**: Python FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0, GeoAlchemy2, Alembic, JWT + Refresh Cookie Authentication, PBKDF2/Argon2 password hashing, WebSocket push, OpenCV/ONNX Runtime, Rasterio/NumPy Sentinel-2 NDVI processing, Firebase Cloud Messaging, SMTP, and Supabase Storage.
- **Integrated Node/Express Gateway (`server.ts`)**: Serves the built SPA / Vite dev server on port `3000`, handles WebSocket `/ws/notifications`, and either proxies `/api/*` directly to `TREEGUARD_FASTAPI_URL` when configured or runs the live TypeScript API runtime.

---

## Initial Administrator Setup (No Hardcoded Passwords)

TREE GUARD does not ship with hardcoded passwords or pre-seeded demo accounts in production.

1. Start the application and open `/setup-admin` (or sign-in will prompt when no administrator exists yet).
2. Create the initial System Administrator account with a strong password. Once created, `/api/auth/bootstrap-admin` locks permanently (`403`).
3. Alternatively, set environment variables before boot:
   - `BOOTSTRAP_ADMIN_EMAIL`
   - `BOOTSTRAP_ADMIN_PASSWORD`
   - `BOOTSTRAP_ADMIN_NAME`
   - `BOOTSTRAP_ADMIN_MOBILE`
4. Sign in as Admin to provision jurisdictional VAO, Tahsildar, Forest Officer, and Sub-Collector accounts from **Users & Roles**.

---

## Development & Verification

```bash
# Typecheck
npx tsc --noEmit

# Build production frontend bundle
npm run build

# Start development runtime on port 3000
npm run dev
```

For Python FastAPI backend tests (isolated test database):

```bash
cd backend
pytest
```