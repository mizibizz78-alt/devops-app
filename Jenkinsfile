// =============================================================================
// Declarative CI Pipeline – devops-app
// =============================================================================
// Strict CI/CD Separation:
//   Jenkins executes build, lint, SAST, unit tests, container scan, smoke tests,
//   Postman/Newman API tests, Docker Hub push, and GitOps manifest update ONLY.
//   Jenkins NEVER deploys directly to Kubernetes; Argo CD reconciles GitOps.
//
// Required Jenkins Credentials:
//   - docker-cred  : Username with password (Docker Hub username + access token)
//   - github-token : Username with password (GitHub username + fine-grained PAT)
// =============================================================================

pipeline {
    agent any

    options {
        buildDiscarder(logRotator(numToKeepStr: '20', artifactNumToKeepStr: '10'))
        timeout(time: 30, unit: 'MINUTES')
        disableConcurrentBuilds(abortPrevious: false)
    }

    parameters {
        string(name: 'APP_NAME', defaultValue: 'hello-newapp', description: 'Application name')
        string(name: 'DEPARTMENT', defaultValue: 'devops', description: 'Department label')
        string(name: 'APP_USERNAME', defaultValue: 'mizibizz78-alt', description: 'Owner username')
        string(name: 'DOCKERHUB_REPO', defaultValue: 'mizibizz/hello-newapp', description: 'Target Docker Hub repository (username/image)')
        string(name: 'GITOPS_REPO_URL', defaultValue: 'github.com/mizibizz78-alt/devops-gitops.git', description: 'GitOps repository URL without protocol')
        string(name: 'GITOPS_BRANCH', defaultValue: 'main', description: 'Target GitOps branch')
        string(name: 'TRIVY_SEVERITY', defaultValue: 'CRITICAL,HIGH', description: 'Trivy vulnerability severity policy')
        booleanParam(name: 'FAIL_ON_TRIVY', defaultValue: true, description: 'Fail build when Trivy detects policy-violating vulnerabilities')
        booleanParam(name: 'SKIP_PUSH_AND_GITOPS', defaultValue: false, description: 'Dry-run mode: execute tests & scans without pushing image or updating GitOps')
    }

    // Declarative SCM polling (H/5 * * * *) keeps Jenkins strictly private without
    // exposing port 8080 publicly for GitHub push webhooks.
    triggers {
        pollSCM('H/5 * * * *')
    }

    environment {
        PYTHON_BIN       = 'python3'
        VENV_DIR         = "${WORKSPACE}/.venv"
        REPORTS_DIR      = "${WORKSPACE}/reports"
        SMOKE_CONTAINER  = "devops-smoke-${BUILD_NUMBER}"
        APP_NAME         = "${params.APP_NAME ?: 'hello-newapp'}"
        DEPARTMENT       = "${params.DEPARTMENT ?: 'devops'}"
        APP_USERNAME     = "${params.APP_USERNAME ?: 'mizibizz78-alt'}"
        DOCKERHUB_REPO   = "${params.DOCKERHUB_REPO ?: 'mizibizz/hello-newapp'}"
        GITOPS_REPO_URL  = "${params.GITOPS_REPO_URL ?: 'github.com/mizibizz78-alt/devops-gitops.git'}"
        GITOPS_BRANCH    = "${params.GITOPS_BRANCH ?: 'main'}"
        TRIVY_SEVERITY   = "${params.TRIVY_SEVERITY ?: 'CRITICAL,HIGH'}"
        FAIL_ON_TRIVY    = "${params.FAIL_ON_TRIVY == null ? 'true' : params.FAIL_ON_TRIVY}"
    }

    stages {
        // ---------------------------------------------------------------------
        // Stage 1 – Checkout
        // ---------------------------------------------------------------------
        stage('1. Checkout') {
            steps {
                checkout scm
                script {
                    env.GIT_SHA_FULL  = sh(script: 'git rev-parse HEAD', returnStdout: true).trim()
                    env.GIT_SHA_SHORT = sh(script: 'git rev-parse --short=7 HEAD', returnStdout: true).trim()
                    env.GIT_BRANCH_NAME = sh(
                        script: 'git rev-parse --abbrev-ref HEAD',
                        returnStdout: true
                    ).trim()
                    env.BUILD_VERSION = "1.0.${BUILD_NUMBER}-${env.GIT_SHA_SHORT}"
                    env.BUILD_DATE    = sh(script: 'date -u +"%Y-%m-%dT%H:%M:%SZ"', returnStdout: true).trim()
                    env.IMAGE_TAG     = "${env.DOCKERHUB_REPO}:${env.GIT_SHA_SHORT}"
                }
                sh '''
                    mkdir -p "${REPORTS_DIR}"
                    echo "Branch        : ${GIT_BRANCH_NAME}"
                    echo "Commit SHA    : ${GIT_SHA_FULL} (${GIT_SHA_SHORT})"
                    echo "Build Version : ${BUILD_VERSION}"
                    echo "Image Tag     : ${IMAGE_TAG}"
                '''
            }
        }

        // ---------------------------------------------------------------------
        // Stage 2 – Install Dependencies
        // ---------------------------------------------------------------------
        stage('2. Install Dependencies') {
            steps {
                sh '''#!/usr/bin/env bash
                    set -euo pipefail
                    ${PYTHON_BIN} -m venv "${VENV_DIR}"
                    "${VENV_DIR}/bin/pip" install --upgrade pip --quiet
                    "${VENV_DIR}/bin/pip" install -r requirements-dev.txt --quiet
                    "${VENV_DIR}/bin/ruff" --version
                    "${VENV_DIR}/bin/bandit" --version
                    "${VENV_DIR}/bin/pytest" --version
                    trivy --version | head -n 1
                    newman --version
                '''
            }
        }

        // ---------------------------------------------------------------------
        // Stage 3 – Code Quality
        // ---------------------------------------------------------------------
        stage('3. Code Quality') {
            steps {
                sh '''#!/usr/bin/env bash
                    set -euo pipefail
                    "${VENV_DIR}/bin/ruff" check . --output-format=full | tee "${REPORTS_DIR}/ruff-report.txt"
                '''
            }
        }

        // ---------------------------------------------------------------------
        // Stage 4 – Static Application Security Testing (SAST)
        // ---------------------------------------------------------------------
        stage('4. Static Application Security Testing') {
            steps {
                sh '''#!/usr/bin/env bash
                    set -euo pipefail
                    echo "--- Running Bandit SAST ---"
                    "${VENV_DIR}/bin/bandit" -r app.py -ll -f json -o "${REPORTS_DIR}/bandit-report.json"
                    "${VENV_DIR}/bin/bandit" -r app.py -ll -f txt  -o "${REPORTS_DIR}/bandit-report.txt"
                    cat "${REPORTS_DIR}/bandit-report.txt"

                    echo "--- Running Trivy Filesystem & Secret Scan ---"
                    EXIT_CODE=0
                    if [ "${FAIL_ON_TRIVY}" = "true" ]; then
                        EXIT_CODE=1
                    fi
                    trivy fs \
                        --scanners vuln,secret,misconfig \
                        --severity "${TRIVY_SEVERITY}" \
                        --skip-dirs .venv,reports \
                        --format json \
                        --output "${REPORTS_DIR}/trivy-fs-report.json" \
                        --exit-code "${EXIT_CODE}" \
                        .
                '''
            }
        }

        // ---------------------------------------------------------------------
        // Stage 5 – Unit Tests
        // ---------------------------------------------------------------------
        stage('5. Unit Tests') {
            steps {
                sh '''#!/usr/bin/env bash
                    set -euo pipefail
                    ENABLE_TRAFFIC_SIMULATION=false "${VENV_DIR}/bin/pytest" \
                        --junitxml="${REPORTS_DIR}/junit-unit.xml" \
                        --cov=app \
                        --cov-report=term-missing \
                        --cov-report=xml:"${REPORTS_DIR}/coverage.xml"
                '''
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/junit-unit.xml'
                }
            }
        }

        // ---------------------------------------------------------------------
        // Stage 6 – Docker Build
        // ---------------------------------------------------------------------
        stage('6. Docker Build') {
            steps {
                sh '''#!/usr/bin/env bash
                    set -euo pipefail
                    docker build \
                        --build-arg APP_VERSION="${BUILD_VERSION}" \
                        --build-arg GIT_SHA="${GIT_SHA_SHORT}" \
                        --build-arg BUILD_DATE="${BUILD_DATE}" \
                        --label "org.opencontainers.image.revision=${GIT_SHA_FULL}" \
                        --label "org.opencontainers.image.version=${BUILD_VERSION}" \
                        -t "${IMAGE_TAG}" \
                        .
                '''
            }
        }

        // ---------------------------------------------------------------------
        // Stage 7 – Container Security Scan
        // ---------------------------------------------------------------------
        stage('7. Container Security Scan') {
            steps {
                sh '''#!/usr/bin/env bash
                    set -euo pipefail
                    EXIT_CODE=0
                    if [ "${FAIL_ON_TRIVY}" = "true" ]; then
                        EXIT_CODE=1
                    fi
                    trivy image \
                        --severity "${TRIVY_SEVERITY}" \
                        --ignore-unfixed \
                        --format json \
                        --output "${REPORTS_DIR}/trivy-image-report.json" \
                        "${IMAGE_TAG}" || true
                    trivy image \
                        --severity "${TRIVY_SEVERITY}" \
                        --ignore-unfixed \
                        --format table \
                        --exit-code "${EXIT_CODE}" \
                        "${IMAGE_TAG}" | tee "${REPORTS_DIR}/trivy-image-report.txt"
                '''
            }
        }

        // ---------------------------------------------------------------------
        // Stage 8 – Smoke Tests
        // ---------------------------------------------------------------------
        stage('8. Smoke Tests') {
            steps {
                script {
                    env.SMOKE_PORT = sh(
                        script: '''#!/usr/bin/env bash
                            set -euo pipefail
                            docker rm -f "${SMOKE_CONTAINER}" >/dev/null 2>&1 || true
                            docker run -d \
                                --name "${SMOKE_CONTAINER}" \
                                -p 127.0.0.1::8000 \
                                -e APP_NAME="${APP_NAME}" \
                                -e DEPARTMENT="${DEPARTMENT}" \
                                -e APP_USERNAME="${APP_USERNAME}" \
                                -e APP_ENV="ci-smoke" \
                                -e APP_VERSION="${BUILD_VERSION}" \
                                -e GIT_SHA="${GIT_SHA_SHORT}" \
                                "${IMAGE_TAG}" >/dev/null
                            docker port "${SMOKE_CONTAINER}" 8000/tcp | head -n 1 | awk -F: '{print $NF}'
                        ''',
                        returnStdout: true
                    ).trim()
                }
                sh '''#!/usr/bin/env bash
                    set -euo pipefail
                    echo "Smoke container listening on 127.0.0.1:${SMOKE_PORT}"
                    READY=false
                    for i in $(seq 1 20); do
                        if curl -fsS "http://127.0.0.1:${SMOKE_PORT}/health" >/dev/null 2>&1; then
                            READY=true
                            break
                        fi
                        sleep 1
                    done
                    if [ "${READY}" != "true" ]; then
                        echo "ERROR: Application did not become ready within timeout"
                        docker logs "${SMOKE_CONTAINER}" || true
                        exit 1
                    fi

                    curl -fsS "http://127.0.0.1:${SMOKE_PORT}/health" | tee "${REPORTS_DIR}/smoke-health.json"
                    curl -fsS "http://127.0.0.1:${SMOKE_PORT}/version" | tee "${REPORTS_DIR}/smoke-version.json"
                    curl -fsS "http://127.0.0.1:${SMOKE_PORT}/" | grep -q "Environment: ci-smoke"
                    curl -fsS "http://127.0.0.1:${SMOKE_PORT}/metrics" | grep -q "http_requests_total"
                '''
            }
        }

        // ---------------------------------------------------------------------
        // Stage 9 – Postman API Tests (Newman)
        // ---------------------------------------------------------------------
        stage('9. Postman API Tests') {
            steps {
                sh '''#!/usr/bin/env bash
                    set -euo pipefail
                    newman run postman/devops-app.postman_collection.json \
                        -e postman/local.postman_environment.json \
                        --env-var "baseUrl=http://127.0.0.1:${SMOKE_PORT}" \
                        --env-var "expectedEnv=ci-smoke" \
                        --reporters cli,junit,htmlextra \
                        --reporter-junit-export "${REPORTS_DIR}/newman-junit.xml" \
                        --reporter-htmlextra-export "${REPORTS_DIR}/newman-report.html"
                '''
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/newman-junit.xml'
                }
            }
        }

        // ---------------------------------------------------------------------
        // Stage 10 – Docker Push
        // ---------------------------------------------------------------------
        stage('10. Docker Push') {
            when {
                expression { return !params.SKIP_PUSH_AND_GITOPS }
            }
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'docker-cred',
                    usernameVariable: 'DOCKER_USER',
                    passwordVariable: 'DOCKER_TOKEN'
                )]) {
                    script {
                        env.IMAGE_DIGEST = sh(
                            script: '''#!/usr/bin/env bash
                                set -euo pipefail
                                echo "${DOCKER_TOKEN}" | docker login -u "${DOCKER_USER}" --password-stdin >/dev/null
                                docker push "${IMAGE_TAG}" >&2
                                REPO_DIGEST=$(docker inspect --format='{{index .RepoDigests 0}}' "${IMAGE_TAG}")
                                docker logout >/dev/null || true
                                echo "${REPO_DIGEST#*@}"
                            ''',
                            returnStdout: true
                        ).trim()
                    }
                }
                sh '''
                    echo "Published image : ${IMAGE_TAG}"
                    echo "Immutable digest: ${IMAGE_DIGEST}"
                    test -n "${IMAGE_DIGEST}"
                '''
            }
        }

        // ---------------------------------------------------------------------
        // Stage 11 – GitOps Update (DEV environment only)
        // ---------------------------------------------------------------------
        stage('11. GitOps Update') {
            when {
                expression { return !params.SKIP_PUSH_AND_GITOPS }
            }
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'github-token',
                    usernameVariable: 'GIT_USER',
                    passwordVariable: 'GIT_TOKEN'
                )]) {
                    sh '''#!/usr/bin/env bash
                        set -euo pipefail

                        # Use ephemeral GIT_ASKPASS so credentials never appear in logs or .git/config
                        ASKPASS_SCRIPT=$(mktemp)
                        chmod 700 "${ASKPASS_SCRIPT}"
                        trap 'rm -f "${ASKPASS_SCRIPT}"' EXIT
                        cat <<'EOF' > "${ASKPASS_SCRIPT}"
#!/bin/sh
case "$1" in
  *Username*) printf '%s\\n' "${GIT_USER}" ;;
  *Password*) printf '%s\\n' "${GIT_TOKEN}" ;;
esac
EOF
                        export GIT_ASKPASS="${ASKPASS_SCRIPT}"
                        export GIT_TERMINAL_PROMPT=0

                        rm -rf gitops-work
                        git clone --branch "${GITOPS_BRANCH}" "https://${GITOPS_REPO_URL}" gitops-work
                        cd gitops-work

                        git config user.name  "Jenkins CI Bot"
                        git config user.email "jenkins-ci@users.noreply.github.com"

                        # Retry loop handles concurrent pushes cleanly
                        for attempt in 1 2 3; do
                            git fetch origin "${GITOPS_BRANCH}"
                            git reset --hard "origin/${GITOPS_BRANCH}"

                            "${VENV_DIR}/bin/python" - <<'PYEOF'
import os
import re
from pathlib import Path

kfile = Path("overlays/dev/kustomization.yaml")
content = kfile.read_text(encoding="utf-8")

dockerhub_repo = os.environ["DOCKERHUB_REPO"]
git_sha_short = os.environ["GIT_SHA_SHORT"]
image_digest = os.environ["IMAGE_DIGEST"]
build_version = os.environ["BUILD_VERSION"]

content = re.sub(r'(?m)^(\\s*newName:\\s*).*$', rf'\\g<1>{dockerhub_repo}', content)
content = re.sub(r'(?m)^(\\s*newTag:\\s*).*$', rf'\\g<1>"{git_sha_short}"', content)
content = re.sub(r'(?m)^(\\s*)(?:#\\s*)?digest:\\s*.*$', rf'\\g<1>digest: {image_digest}', content)
content = re.sub(r'(?m)^(\\s*-\\s*APP_VERSION=).*$', rf'\\g<1>{build_version}', content)
content = re.sub(r'(?m)^(\\s*-\\s*GIT_SHA=).*$', rf'\\g<1>{git_sha_short}', content)

kfile.write_text(content, encoding="utf-8")
PYEOF

                            git add overlays/dev/kustomization.yaml
                            if git diff --cached --quiet; then
                                echo "No GitOps changes required for DEV."
                                exit 0
                            fi

                            git commit -m "ci(dev): deploy ${APP_NAME} ${GIT_SHA_SHORT} (${IMAGE_DIGEST}) [build #${BUILD_NUMBER}]"
                            if git push origin "HEAD:${GITOPS_BRANCH}"; then
                                echo "Successfully pushed DEV GitOps update on attempt ${attempt}."
                                exit 0
                            fi

                            echo "Push conflict on attempt ${attempt}; retrying after rebase..."
                            sleep 2
                        done

                        echo "ERROR: Failed to push GitOps update after 3 attempts."
                        exit 1
                    '''
                }
            }
        }
    }

    // -------------------------------------------------------------------------
    // Stage 12 – Post-Build Actions
    // -------------------------------------------------------------------------
    post {
        always {
            sh '''
                docker rm -f "${SMOKE_CONTAINER}" >/dev/null 2>&1 || true
                docker logout >/dev/null 2>&1 || true
                rm -rf gitops-work "${VENV_DIR}"
            '''
            archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true
        }
        success {
            echo "CI Pipeline SUCCEEDED for ${env.BUILD_VERSION} (${env.GIT_SHA_SHORT})."
        }
        failure {
            echo "CI Pipeline FAILED for build #${BUILD_NUMBER}. Untested image was NOT published."
        }
    }
}
