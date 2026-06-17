# DOMIQ Platform Deployment Guide

## Local Development Setup

### Prerequisites
Python 3.11 or higher, Redis, pip

### Steps

**1. Clone and install dependencies**

```bash
git clone <repository-url> domiq
cd domiq
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

**2. Generate JWT RS256 keys**

```bash
openssl genrsa -out private.pem 2048
openssl rsa -in private.pem -pubout -out public.pem

# Copy the keys into your .env file replacing newlines with \n
cat private.pem | awk 'NF {sub(/\r/, ""); printf "%s\\n",$0;}' 
cat public.pem | awk 'NF {sub(/\r/, ""); printf "%s\\n",$0;}'
```

**3. Configure environment**

```bash
cp .env.example .env
# Edit .env and fill in:
#   SECRET_KEY (random 64+ char string)
#   JWT_PRIVATE_KEY (PEM string from above)
#   JWT_PUBLIC_KEY (PEM string from above)
#   ADMIN_EMAIL, ADMIN_PASSWORD (Super Admin credentials)
```

**4. Start Redis**

```bash
redis-server
```

**5. Start the development server**

```bash
python run.py
```

On first run, DOMIQ automatically:
- Creates the SQLite database
- Runs Alembic migrations
- Seeds all package tiers, material categories, materials, pricing rules, fallback images, and Super Admin

**6. Start the Celery worker (separate terminal)**

```bash
celery -A celery_worker worker --loglevel=info -Q default,ai,exports,cleanup
```

**7. Start Celery Beat scheduler (separate terminal)**

```bash
celery -A celery_worker beat --loglevel=info
```

**8. Start Flower monitoring UI (optional)**

```bash
celery -A celery_worker flower --conf=flower_config.py
# Access at http://localhost:5555 (auth: admin:domiq_flower_2026)
```

### API Documentation

Once running, visit http://localhost:5000/api/v1/docs for Swagger UI.

---

## Production Deployment (AWS ECS)

### Architecture Overview

DOMIQ runs behind an AWS ALB that handles SSL termination. HTTP to HTTPS redirection is configured at the load balancer level. The Flask application sets HSTS headers in production but does not perform HTTP redirects itself.

### Required AWS Resources

- ECS Fargate cluster
- RDS PostgreSQL 15 instance
- ElastiCache Redis 7 cluster
- S3 bucket for file storage
- ECR registry for Docker images
- AWS Secrets Manager for environment variables

### Docker Build

```bash
docker build -t domiq-api:latest .
docker tag domiq-api:latest <ecr-registry>/domiq-api:latest
docker push <ecr-registry>/domiq-api:latest
```

### Gunicorn Command

```bash
gunicorn wsgi:application \
  --workers=9 \
  --worker-class=gevent \
  --timeout=30 \
  --bind=0.0.0.0:8000 \
  --access-logfile=- \
  --error-logfile=-
```

### Environment Variables (AWS Secrets Manager)

Set all variables from `.env.example` via ECS task definition environment or Secrets Manager references:

```
FLASK_ENV=production
SECRET_KEY=<strong-random-key>
DATABASE_URL=postgresql://user:pass@rds-host:5432/domiq_prod
REDIS_URL=redis://elasticache-host:6379/0
STORAGE_PROVIDER=s3
S3_BUCKET_NAME=domiq-storage-prod
AI_PROVIDER=openai  # or stability, or mock
FORCE_HTTPS=True
BCRYPT_ROUNDS=12
```

### Database Migrations

Alembic migrations run automatically on each Gunicorn startup via `wsgi.py`. This is safe because Alembic is idempotent.

To run manually:
```bash
flask db upgrade
```

### Worker ECS Task Definitions

Create separate ECS task definitions for each Celery queue:

```bash
# Default queue (emails, notifications)
celery -A celery_worker worker --loglevel=info -Q default

# AI queue (image generation)
celery -A celery_worker worker --loglevel=info -Q ai --concurrency=2

# Exports queue (PDF generation)
celery -A celery_worker worker --loglevel=info -Q exports --concurrency=4

# Cleanup queue (scheduled tasks)
celery -A celery_worker worker --loglevel=info -Q cleanup
```

### Celery Beat Scheduler

Run as a separate ECS task (only one instance):
```bash
celery -A celery_worker beat --loglevel=info
```

### Scheduled Task Schedule (all times SGT = UTC+8)

| Task | Schedule |
|------|----------|
| Cleanup unconfirmed uploads | Every 60 minutes |
| Archive closed project files | Daily at 02:00 SGT (18:00 UTC) |
| Refresh pricing cache | Every 30 minutes |
| Daily AI generation budget reset | Daily at midnight SGT (16:00 UTC) |

### Security Checklist for Production

- Set `FORCE_HTTPS=True` (enables HSTS headers)
- Configure `ADMIN_IP_WHITELIST` with your office/VPN IPs
- Use `BCRYPT_ROUNDS=12` minimum
- Set strong `SECRET_KEY` (64+ random characters)
- Configure `SENTRY_DSN` for error tracking
- Ensure S3 bucket has private ACL (no public access)
- Enable RDS encryption at rest
- Enable ElastiCache encryption in transit

### Health Checks

Configure AWS ALB health check:
- Path: `/healthz`
- Protocol: HTTP
- Port: 8000
- Healthy threshold: 2
- Unhealthy threshold: 3
- Timeout: 5s
- Interval: 10s

### Storage Configuration

For production with S3:
```
STORAGE_PROVIDER=s3
AWS_REGION=ap-southeast-1
S3_BUCKET_NAME=domiq-storage-prod
# IAM role authentication (no keys needed in ECS with IAM role)
# OR explicit keys for local development:
AWS_ACCESS_KEY_ID=your-key
AWS_SECRET_ACCESS_KEY=your-secret
```

### AI Provider Configuration

For OpenAI DALL-E:
```
AI_PROVIDER=openai
OPENAI_API_KEY=sk-...
AI_DAILY_GENERATION_LIMIT_PER_USER=5
```

For Stability AI:
```
AI_PROVIDER=stability
STABILITY_API_KEY=sk-...
```

For testing/development (no API key needed):
```
AI_PROVIDER=mock
```

---

## Admin Account Management

### Create Admin via CLI

```bash
python scripts/create_admin.py create-admin \
  --email admin@domiq.sg \
  --password "SecurePass@2026" \
  --full_name "Platform Administrator"
```

### Admin API Access

Admin accounts require:
1. Valid JWT Bearer token (role must be `admin`)
2. Active admin session (Redis key `admin:session:{user_id}`)
3. Admin session expires after 30 minutes of inactivity
4. Optional IP whitelist enforcement via `ADMIN_IP_WHITELIST`

---

## Monitoring

### Prometheus Metrics

Access at `/metrics`. Key metrics:
- `http_requests_total` — request counts by method, endpoint, status
- `http_request_duration_seconds` — request duration histograms
- `ai_generation_total` — AI generation counts by provider and status
- `ai_generation_cost_sgd_total` — cumulative AI costs in SGD
- `quotations_generated_total` — quotation counts by package tier
- `redis_queue_depth` — Celery queue depths

### Flower Celery Monitoring

```bash
celery -A celery_worker flower --conf=flower_config.py
```

Access at http://localhost:5555 with credentials from `FLOWER_BASIC_AUTH`.

### Sentry Error Tracking

Set `SENTRY_DSN` in your environment. All unhandled exceptions are automatically reported with:
- Full stack trace
- Correlation ID
- Anonymised user ID
- Request context

---

## Running Tests

```bash
# All tests
pytest tests/ -v --tb=short

# Unit tests only
pytest tests/unit/ -v

# API tests only  
pytest tests/api/ -v

# Integration tests
pytest tests/integration/ -v

# With coverage
pytest tests/ --cov=app --cov-report=html
```
