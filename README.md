# OnionCare AI – Python Backend

Backend API for **OnionCare AI – Onion Disease Detection & Spray Recommendation System**, built with FastAPI, SQLAlchemy 2.x, PostgreSQL, Alembic, and Pytest.

## Tech Stack

- **Python**: 3.11+
- **Framework**: FastAPI
- **Database**: PostgreSQL + SQLAlchemy 2.x + Alembic
- **Validation**: Pydantic v2 + `pydantic-settings`
- **Auth**: JWT (`PyJWT`) + `bcrypt`
- **Image Processing & PDF**: Pillow, OpenCV (`opencv-python-headless`), ReportLab
- **Testing**: Pytest + HTTPX

## Phase 1: Project Setup

### 1. Create and Activate Virtual Environment (Windows PowerShell)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 2. Install Dependencies

```powershell
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` and update values as needed:

```powershell
Copy-Item .env.example .env
```

### 4. Run the Development Server

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 5. Verify Endpoints

- Swagger UI: http://127.0.0.1:8000/docs
- Root: `GET http://127.0.0.1:8000/`
- Health Check: `GET http://127.0.0.1:8000/api/v1/health`

## Database Migrations (Alembic)

Apply all schema migrations to PostgreSQL (`onioncare_db`):

```cmd
venv\Scripts\activate
alembic upgrade head
alembic current
```

## Phase 6: Treatments, Spray & Fertilizer Recommendations

### Database Models
- `DiseaseTreatment` (`disease_treatments`): Cultural, sanitation, preventive, organic, and verified-only chemical treatment guidance.
- `SprayRecommendation` (`spray_recommendations`): Product, active ingredient, dosage, timing, repeat interval, PHI, crop/region restrictions, `source_reference`, and `is_verified`.
- `Fertilizer` & `FertilizerRecommendation` (`fertilizers`, `fertilizer_recommendations`): N/P/K composition, crop stage, soil/irrigation context, and verified-source tracking.
- `OrganicTreatment` (`organic_treatments`): Field sanitation, crop rotation, cultural, and verified biological options.
- `CropTip` (`crop_tips`): Multilingual (`English`, `Marathi`, `Hindi`) tips with verification metadata.
- `RecommendationHistory` (`recommendation_histories`): Deduplicated recommendation log per `(user_id, scan_id)`.
- `User.role`: `'farmer'` (default) or `'admin'`.

### Key Phase 6 Endpoints
- **Treatments**: `GET /api/v1/treatments/diseases`, `GET /api/v1/treatments/diseases/{disease_id}`
- **Organic**: `GET /api/v1/treatments/organic`, `GET /api/v1/treatments/organic/{disease_id}`
- **Sprays**: `GET /api/v1/recommendations/sprays`, `GET /api/v1/recommendations/sprays/{disease_id}`
- **Fertilizers**: `GET /api/v1/fertilizers`, `GET /api/v1/fertilizers/{fertilizer_id}`, `GET /api/v1/recommendations/fertilizers` (JWT)
- **Crop Tips**: `GET /api/v1/crop-tips`, `GET /api/v1/crop-tips/categories`, `GET /api/v1/crop-tips/{tip_id}`
- **Scan Recommendations & History (JWT)**: `GET /api/v1/scans/{scan_id}/recommendations`, `GET /api/v1/recommendations/history`
- **Admin Management (JWT + `role='admin'`)**: `/api/v1/admin/treatments/diseases*`, `/api/v1/admin/recommendations/sprays*`, `/api/v1/admin/fertilizers*`, `/api/v1/admin/recommendations/fertilizers*`, `/api/v1/admin/treatments/organic*`, `/api/v1/admin/crop-tips*`

### Agricultural Safety & Verification Rules
- Records cannot be marked `is_verified=true` without a valid `source_reference` (e.g., ICAR-DOGR, MPKV, CIBRC label).
- Unverified chemical spray recommendations are excluded from public spray recommendations (`recommendation_status: "not_verified"` when unavailable).
- Uncertain/low-confidence scans never receive definitive disease-specific chemical recommendations.
- Healthy scans receive preventive guidance only.

### Run Automated Tests

```cmd
venv\Scripts\pytest.exe -v
```

## Phase 7: Reports & Analytics + PDF Generation

### Analytics Endpoints (JWT Required)
- `GET /api/v1/analytics/dashboard` (supports `start_date`, `end_date`, `farm_id`)
- `GET /api/v1/analytics/diseases`
- `GET /api/v1/analytics/farms/{farm_id}`
- `GET /api/v1/analytics/monthly` (supports `year`, `farm_id`)
- `GET /api/v1/analytics/weekly` (ISO weeks starting Monday 00:00 UTC)
- `GET /api/v1/analytics/health-distribution` (excludes failed scans; zero-division safe)
- `GET /api/v1/analytics/confidence` (strictly uses `is_model_prediction=true`)

### Reports & PDF Download Endpoints (JWT Required)
- `GET /api/v1/reports/scans` (paginated date-wise scan report)
- `GET /api/v1/reports/recommendations` (verified recommendation history report)
- `GET /api/v1/reports/scans/{scan_id}/pdf` (individual scan diagnostic PDF)
- `GET /api/v1/reports/summary/pdf` (complete user analytics summary PDF)

### Admin Analytics Endpoints (JWT + `role='admin'`)
- `GET /api/v1/admin/analytics/dashboard`
- `GET /api/v1/admin/analytics/diseases`
- `GET /api/v1/admin/analytics/users`

### PDF Font Configuration (Marathi & English)
- ReportLab uses `PDF_FONT_PATH` from `.env` if set, or automatically detects `C:\Windows\Fonts\Nirmala.ttf` on Windows and Noto Sans Devanagari on Linux. For Render/Linux deployments, set `PDF_FONT_PATH` to a bundled Devanagari `.ttf` font.

## Phase 8: Notifications & Reminders System

### Models & Migrations
- `Notification` (`notifications`), `NotificationPreference` (`notification_preferences`), `DeviceToken` (`device_tokens`), `Reminder` (`reminders`), and `NotificationDeliveryLog` (`notification_delivery_logs`).

### Endpoints
- **Device Tokens (JWT)**: `POST /api/v1/notifications/device-tokens`, `GET /api/v1/notifications/device-tokens`, `DELETE /api/v1/notifications/device-tokens/{token_id}`
- **Notifications (JWT)**: `GET /api/v1/notifications`, `GET /api/v1/notifications/unread-count`, `GET /api/v1/notifications/{notification_id}`, `PATCH /api/v1/notifications/{notification_id}/read`, `PATCH /api/v1/notifications/read-all`, `DELETE /api/v1/notifications/{notification_id}`
- **Preferences (JWT)**: `GET /api/v1/notifications/preferences`, `PUT /api/v1/notifications/preferences`
- **Reminders (JWT)**: `POST /api/v1/reminders`, `GET /api/v1/reminders`, `GET /api/v1/reminders/{reminder_id}`, `PUT /api/v1/reminders/{reminder_id}`, `PATCH /api/v1/reminders/{reminder_id}/complete`, `PATCH /api/v1/reminders/{reminder_id}/cancel`, `DELETE /api/v1/reminders/{reminder_id}`
- **Admin Notifications (JWT + `role='admin'`)**: `POST /api/v1/admin/notifications`, `GET /api/v1/admin/notifications`, `GET /api/v1/admin/notifications/delivery-logs`

### Firebase FCM & Scheduler Setup
- Set `FCM_ENABLED=true` and `FIREBASE_CREDENTIALS_PATH=/secure/path/service-account.json` to enable live FCM push delivery (never commit service-account JSON files). When disabled, notifications and history remain functional and delivery logs explicitly record `not_configured`.
- For single-instance deployments, set `NOTIFICATION_SCHEDULER_ENABLED=true`. For multi-worker production deployments (e.g., Gunicorn with multiple workers), keep `NOTIFICATION_SCHEDULER_ENABLED=false` on web workers and run one dedicated worker:
  ```cmd
  venv\Scripts\python.exe -m app.tasks.notification_scheduler
  ```
- Reminder processing uses PostgreSQL `FOR UPDATE SKIP LOCKED` and `(related_reminder_id, scheduled_at)` uniqueness to guarantee duplicate-send prevention across restarts and workers.

## Phase 5: AI Disease Detection, Scan Upload & Scan History

Phase 5 adds secure onion leaf image validation, AI disease analysis via Google Gemini Vision (with model fallback and optional PyTorch local CNN training/inference scaffold), prediction persistence, automatic localized notifications, and user-isolated scan history.

### Target Disease Classes
1. `Healthy`
2. `Purple Blotch`
3. `Downy Mildew`
4. `Stemphylium Blight`
5. `Botrytis Blight`

### Endpoints
- **Scans & AI Detection (JWT)**:
  - `POST /api/v1/scans/upload`: Validates extension (`jpg`, `jpeg`, `png`, `webp`), MIME type, size limit, Pillow binary integrity, dimensions, and blur/blank heuristics; saves re-encoded sanitized JPEG under UUID paths.
  - `POST /api/v1/scans/{scan_id}/analyze`: Runs AI classification (`AI_PROVIDER=gemini` with `GEMINI_MODEL=gemini-3.8-flash` and fallbacks `gemini-3.5-flash`, `gemini-3.1-flash-lite`; or `AI_PROVIDER=local_model`), enforces confidence threshold (`AI_CONFIDENCE_THRESHOLD=0.60`), links matching `Disease` records, stores `ScanResult`, and triggers localized scan notifications.
  - `GET /api/v1/scans/{scan_id}/result`: Returns stored AI prediction, confidence score, uncertainty flag, disclaimer, and model metadata.
  - `GET /api/v1/scans/{scan_id}/image`: Streams the stored scan image strictly to its authenticated owner.
- **Scan History (JWT)**:
  - `GET /api/v1/history`: Paginated user-owned scan history supporting `farm_id`, `status`, `disease_id`, `start_date`, `end_date` filters.
  - `GET /api/v1/history/{scan_id}`: Single scan history detail.
  - `DELETE /api/v1/history/{scan_id}`: Deletes owned scan record and local image file.

### Local Model Pipeline Status
- `app/ml_models/onion_disease_model/` contains a complete, reproducible PyTorch `MobileNetV2` training, dataset auditing (corrupted check + SHA-256 deduplication across splits), evaluation, and inference pipeline.
- Local `.pt` weights are currently **untrained** because no verified local onion leaf dataset exists in this workspace; `AI_PROVIDER=gemini` is active by default, and switching to `local_model` without trained weights safely returns HTTP `503 MODEL_NOT_AVAILABLE`.

## Phase 9: Security Hardening, Performance & Production Readiness

Phase 9 audits and hardens all backend modules across authentication, authorization, error handling, query efficiency, and HTTP transport security:

- **HTTP Security & Observability Middleware (`app/middleware/security.py`)**:
  - Injects OWASP security response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `X-XSS-Protection: 0`, `Strict-Transport-Security` in `production`, and `Cache-Control: no-store` on `/api/v1/auth/*`).
  - Attaches sanitized `X-Request-ID` correlation headers and `X-Process-Time-Ms` latency timing headers.
  - Provides sliding-window IP rate limiting (`RATE_LIMIT_ENABLED`, `RATE_LIMIT_AUTH`, `RATE_LIMIT_DEFAULT`) returning standardized `HTTP 429 TOO_MANY_REQUESTS` with `Retry-After`.
- **Query & SQLAlchemy 2.x Optimization**:
  - Replaced deprecated `.distinct(col)` usage in `app/services/analytics_service.py` with `.ext(distinct_on(...))` for zero SQLAlchemy deprecation warnings.
  - Verified PostgreSQL connection pooling (`pool_pre_ping=True`), row-level `FOR UPDATE` locking on scan analysis and reminder dispatching, and `selectinload`/`joinedload` eager loading.
- **Verification**:
  - Comprehensive security, RBAC, rate-limiting, SQL-injection resilience, secret-leak prevention, and concurrent burst latency tests live in `tests/test_security_and_performance.py`.
