#!/usr/bin/env bash
# setup_vectorgem_repos.sh — One-shot setup for vector-gem GitLab + GitHub mirror
#
# Required env vars:
#   GITLAB_TOKEN   — GitLab personal access token (api scope)
#   GITHUB_TOKEN   — GitHub personal access token (repo scope)
#   GITLAB_USER    — GitLab username or group (default: eos1410350)
#   GITHUB_ORG     — GitHub org or user (default: manifold-vector)
#
# Usage:
#   export GITLAB_TOKEN=glpat-xxxxx
#   export GITHUB_TOKEN=ghp_xxxxx
#   bash scripts/setup_vectorgem_repos.sh

set -euo pipefail

GITLAB_USER="${GITLAB_USER:-eos1410350}"
GITHUB_ORG="${GITHUB_ORG:-manifold-vector}"
REPO_NAME="vector-gem"
GITLAB_HOST="https://gitlab.com"
GITHUB_HOST="https://github.com"

# ── Validate prerequisites ────────────────────────────────────────────────────

if [[ -z "${GITLAB_TOKEN:-}" ]]; then
  echo "ERROR: GITLAB_TOKEN is not set. Export it and re-run." >&2
  exit 1
fi
if [[ -z "${GITHUB_TOKEN:-}" ]]; then
  echo "ERROR: GITHUB_TOKEN is not set. Export it and re-run." >&2
  exit 1
fi

command -v git  >/dev/null || { echo "ERROR: git not found"; exit 1; }
command -v curl >/dev/null || { echo "ERROR: curl not found"; exit 1; }

echo "==> Creating private GitLab repo: ${GITLAB_USER}/${REPO_NAME}"

# ── 1. Create GitLab repo ─────────────────────────────────────────────────────

GITLAB_RESPONSE=$(curl -s -w "\n%{http_code}" \
  --request POST "${GITLAB_HOST}/api/v4/projects" \
  --header "PRIVATE-TOKEN: ${GITLAB_TOKEN}" \
  --header "Content-Type: application/json" \
  --data "{
    \"name\": \"${REPO_NAME}\",
    \"path\": \"${REPO_NAME}\",
    \"visibility\": \"private\",
    \"description\": \"AI Governance Scanner — vector-gem standalone package\",
    \"initialize_with_readme\": false,
    \"default_branch\": \"main\"
  }")

HTTP_CODE=$(echo "$GITLAB_RESPONSE" | tail -1)
BODY=$(echo "$GITLAB_RESPONSE" | head -n -1)

if [[ "$HTTP_CODE" != "201" ]]; then
  echo "ERROR: GitLab repo creation failed (HTTP $HTTP_CODE):" >&2
  echo "$BODY" >&2
  # If 400 — repo may already exist; continue
  if [[ "$HTTP_CODE" != "400" ]]; then
    exit 1
  fi
  echo "  (repo may already exist — continuing)"
fi

# ── 2. Set git origin to GitLab ───────────────────────────────────────────────

GITLAB_URL="https://oauth2:${GITLAB_TOKEN}@gitlab.com/${GITLAB_USER}/${REPO_NAME}.git"
GITLAB_URL_DISPLAY="${GITLAB_HOST}/${GITLAB_USER}/${REPO_NAME}"

echo "==> Setting origin → ${GITLAB_URL_DISPLAY}"
git remote remove origin 2>/dev/null || true
git remote add origin "${GITLAB_URL}"

# ── 3. Push to GitLab ─────────────────────────────────────────────────────────

echo "==> Pushing main branch to GitLab"
git push --set-upstream origin main

# ── 4. Push tags to GitLab ────────────────────────────────────────────────────

echo "==> Pushing tags to GitLab"
git push origin --tags 2>/dev/null || true

# ── 5. Create GitHub repo (public mirror) ────────────────────────────────────

echo "==> Creating public GitHub repo: ${GITHUB_ORG}/${REPO_NAME}"

GH_RESPONSE=$(curl -s -w "\n%{http_code}" \
  --request POST "https://api.github.com/orgs/${GITHUB_ORG}/repos" \
  --header "Authorization: Bearer ${GITHUB_TOKEN}" \
  --header "Accept: application/vnd.github+json" \
  --header "X-GitHub-Api-Version: 2022-11-28" \
  --data "{
    \"name\": \"${REPO_NAME}\",
    \"description\": \"AI Governance Scanner — Detect sycophancy, hallucination, and behavioral deviation in AI outputs\",
    \"private\": false,
    \"auto_init\": false,
    \"has_issues\": true,
    \"has_projects\": false,
    \"has_wiki\": false
  }")

GH_CODE=$(echo "$GH_RESPONSE" | tail -1)
GH_BODY=$(echo "$GH_RESPONSE" | head -n -1)

if [[ "$GH_CODE" != "201" ]]; then
  echo "WARNING: GitHub repo creation returned HTTP $GH_CODE" >&2
  echo "$GH_BODY" >&2
  echo "  (repo may already exist — continuing)"
fi

# ── 6. Add GitHub as push mirror remote ───────────────────────────────────────

GITHUB_URL="https://${GITHUB_TOKEN}@github.com/${GITHUB_ORG}/${REPO_NAME}.git"
GITHUB_URL_DISPLAY="${GITHUB_HOST}/${GITHUB_ORG}/${REPO_NAME}"

echo "==> Adding github-mirror remote → ${GITHUB_URL_DISPLAY}"
git remote remove github-mirror 2>/dev/null || true
git remote add github-mirror "${GITHUB_URL}"

echo "==> Pushing main to GitHub mirror"
git push github-mirror main

echo "==> Pushing tags to GitHub mirror"
git push github-mirror --tags 2>/dev/null || true

# ── 7. Configure GitLab push mirror (if API supports it) ─────────────────────
# GitLab's push-mirror API requires GitLab Premium for project-level mirrors.
# For GitLab Free, we use a CI/CD job in .gitlab-ci.yml that mirrors on push.
# See docs/operations/VECTORGEM_REPO_SETUP.md — "Mirror: Free-tier approach".

echo ""
echo "==> Setting CI/CD variables on GitLab for mirror push"

set_gitlab_var() {
  local KEY="$1"
  local VALUE="$2"
  local MASKED="${3:-true}"

  curl -s -o /dev/null -w "  %{http_code}" \
    --request POST "${GITLAB_HOST}/api/v4/projects/${GITLAB_USER}%2F${REPO_NAME}/variables" \
    --header "PRIVATE-TOKEN: ${GITLAB_TOKEN}" \
    --header "Content-Type: application/json" \
    --data "{\"key\": \"${KEY}\", \"value\": \"${VALUE}\", \"masked\": ${MASKED}, \"protected\": false}"
  echo "  ${KEY}"
}

set_gitlab_var "GITHUB_MIRROR_URL" "https://${GITHUB_TOKEN}@github.com/${GITHUB_ORG}/${REPO_NAME}.git" "true"

echo ""
echo "================================================================"
echo " SETUP COMPLETE"
echo "================================================================"
echo " GitLab (private, canonical): ${GITLAB_URL_DISPLAY}"
echo " GitHub  (public mirror):     ${GITHUB_URL_DISPLAY}"
echo ""
echo " Next steps:"
echo "   1. Add PYPI_TOKEN secret to GitLab CI:  Settings > CI/CD > Variables"
echo "   2. Set up GitHub PyPI trusted publishing: see VECTORGEM_REPO_SETUP.md"
echo "   3. Push a version tag to trigger publish: git tag v0.1.0 && git push origin v0.1.0"
echo "================================================================"
