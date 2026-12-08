# `devops-app` – Python Flask Service, Containerization & Jenkins CI

Containerized Flask + Prometheus observability application based on the course `hello-newapp`, enhanced with environment configuration, health/version endpoints, structured logging, unit tests, Postman/Newman API tests, multi-stage Docker build, and a 12-stage declarative Jenkins CI pipeline.

## Endpoints
| Route | Method | Description |
|---|---|---|
| `/` | `GET` | HTML overview showing current environment, metadata (`appname`, `department`, `username`, `version`), HTTP Request & Error counter tables, and App Info |
| `/health` (`/healthz`) | `GET` | JSON liveness/readiness payload (`status`, `appname`, `environment`, `version`, `git_sha`, `uptime_seconds`) |
| `/version` | `GET` | JSON release metadata (`appname`, `department`, `username`, `environment`, `version`, `git_sha`) |
| `/metrics` | `GET` | Prometheus exposition endpoint (all 10 original metric patterns + real Flask HTTP response counters) |

## Configuration (Environment Variables)
See [`.env.example`](.env.example):
- `APP_NAME` (`hello-newapp`)
- `DEPARTMENT` (`devops`)
- `APP_USERNAME` (`devops-user`)
- `APP_ENV` (`local`, `dev`, `qa`, `prd`)
- `APP_VERSION` (`1.0.0`)
- `GIT_SHA` (short Git commit SHA)
- `LOG_LEVEL` (`INFO`)
- `ENABLE_TRAFFIC_SIMULATION` (`true` / `false`)
- `PORT` (`8000`)

## Local Development & Verification

```powershell
# Create virtual environment and install dev dependencies
py -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt

# Code quality & SAST
.\.venv\Scripts\ruff check .
.\.venv\Scripts\bandit -r app.py -ll

# Unit tests with coverage
.\.venv\Scripts\pytest --cov=app

# Run locally
.\.venv\Scripts\python app.py

# Run Postman API tests via Newman (in a second terminal)
npx newman run postman/devops-app.postman_collection.json -e postman/local.postman_environment.json
```

## Docker Build & Test

```powershell
$sha = git rev-parse --short=7 HEAD
docker build --build-arg APP_VERSION="1.0.0-$sha" --build-arg GIT_SHA="$sha" -t "your-dockerhub-user/hello-newapp:$sha" .
docker run --rm -p 8000:8000 -e APP_ENV=dev "your-dockerhub-user/hello-newapp:$sha"
```

## CI Pipeline (`Jenkinsfile`)
Runs 12 stages in Jenkins: Checkout -> Install Dependencies -> Ruff Lint -> Bandit & Trivy FS SAST -> Pytest -> Docker Build -> Trivy Image Scan -> Smoke Tests -> Newman Postman API Tests -> Docker Hub Push (with immutable digest extraction) -> GitOps Update (`devops-gitops/overlays/dev/kustomization.yaml`) -> Post-Build Cleanup & Report Archiving.

Jenkins **never** deploys directly to Kubernetes.
