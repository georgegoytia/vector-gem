# vector-gem — Repo Setup Operations Guide

## Overview

vector-gem uses a **GitLab-primary, GitHub-mirror** model:

| Repo | Visibility | Role |
|---|---|---|
| `gitlab.com/eos1410350/vector-gem` | Private | Canonical source of truth, CI/CD |
| `github.com/manifold-vector/vector-gem` | Public | Mirror for community discovery, PyPI links |

All commits go to GitLab first. GitHub is a push mirror — it receives every push automatically via a GitLab CI job.

---

## Tokens Needed

### GitLab Personal Access Token
- **Scope:** `api` (full API access)
- **Create at:** https://gitlab.com/-/user_settings/personal_access_tokens
- **Name it:** `vector-gem-setup`
- **Set env:** `export GITLAB_TOKEN=glpat-xxxxxxxxxx`

### GitHub Personal Access Token (Classic)
- **Scope:** `repo` (full control of private/public repos)
- **Create at:** https://github.com/settings/tokens/new
- **Name it:** `vector-gem-mirror`
- **Set env:** `export GITHUB_TOKEN=ghp_xxxxxxxxxx`

### PyPI API Token (for publish)
- **Create at:** https://pypi.org/manage/account/token/
- **Scope:** "Entire account" for first upload; then scope to `vector-gem`
- **Store in:** GitLab CI/CD Variables (see below) as `PYPI_TOKEN`

---

## One-Time Setup

```bash
# From vector-gate/packages/vector-gem/
export GITLAB_TOKEN=glpat-xxxxx
export GITHUB_TOKEN=ghp_xxxxx

bash scripts/setup_vectorgem_repos.sh
```

This script:
1. Creates the private GitLab repo via API
2. Sets git `origin` → GitLab
3. Pushes `main` branch and all tags
4. Creates the public GitHub repo via API
5. Adds `github-mirror` remote and pushes
6. Sets `GITHUB_MIRROR_URL` as a masked CI/CD variable on GitLab (used by `.gitlab-ci.yml` mirror job)

---

## Mirror: How GitLab → GitHub Works

### Free-tier approach (what we use)

GitLab's built-in push-mirror UI requires **GitLab Premium**. We implement mirroring via a CI/CD job in `.gitlab-ci.yml`:

```yaml
mirror:github:
  stage: mirror
  script:
    - git push "$GITHUB_MIRROR_URL" HEAD:main --force
    - git push "$GITHUB_MIRROR_URL" --tags
  rules:
    - if: $CI_COMMIT_BRANCH == "main"
```

`GITHUB_MIRROR_URL` is stored as a **masked** GitLab CI variable (set by the setup script). It contains the GitHub token embedded in the URL.

**Result:** Every push to GitLab `main` automatically mirrors to GitHub within ~1 minute.

### If you upgrade to GitLab Premium later

Go to **Settings > Repository > Mirroring repositories** and add:
- URL: `https://github.com/manifold-vector/vector-gem.git`
- Mirror direction: Push
- Authentication: token (GitHub PAT)
- Check "Only protected branches"

Then remove the CI mirror job to avoid double pushes.

---

## CI/CD Pipeline

### GitLab CI (`.gitlab-ci.yml`)

Stages: `lint → test → publish → mirror`

| Stage | Trigger | What it does |
|---|---|---|
| `lint` | Every push | `ruff check` + `ruff format --check` |
| `test` | Every push | pytest on Python 3.10, 3.11, 3.12 |
| `publish:pypi` | Tag `v*.*.*` | `python -m build` + `twine upload` to PyPI |
| `mirror:github` | Push to `main` | Force-pushes to GitHub mirror |

### GitHub Actions (`.github/workflows/publish.yml`)

Triggers: push to `main`, PRs, and GitHub Releases.

| Job | Trigger | What it does |
|---|---|---|
| `lint` | Push/PR | ruff |
| `test` | Push/PR | pytest matrix (3.10–3.12) |
| `publish` | GitHub Release published | Build + PyPI OIDC trusted publish |

**Note:** GitHub receives code via the GitLab CI mirror job. CI on GitHub also runs, providing a second green check for community trust. PyPI publishing is handled by GitLab CI on tags — the GitHub publish only fires if you create a GitHub Release manually (useful for public visibility).

---

## Adding CI/CD Variables (Manual)

If the setup script fails to set variables, add them manually:

**GitLab:** Settings > CI/CD > Variables
| Key | Value | Options |
|---|---|---|
| `PYPI_TOKEN` | `pypi-xxxxxxxxxx` | Masked, Protected |
| `GITHUB_MIRROR_URL` | `https://<token>@github.com/manifold-vector/vector-gem.git` | Masked |

**GitHub:** Settings > Environments > `pypi`
- Enable PyPI trusted publishing (no token needed — uses OIDC)
- Go to https://pypi.org/manage/project/vector-gem/settings/publishing/
- Add GitHub publisher: owner=`manifold-vector`, repo=`vector-gem`, workflow=`publish.yml`, env=`pypi`

---

## Releasing a New Version

```bash
# 1. Update version in pyproject.toml
# 2. Update CHANGELOG.md
# 3. Commit and push to GitLab
git add pyproject.toml CHANGELOG.md
git commit -m "chore: bump version to v0.2.0"
git push origin main

# 4. Tag — this triggers GitLab CI publish:pypi
git tag v0.2.0
git push origin v0.2.0
```

GitLab CI will:
1. Run lint + tests
2. Build wheel + sdist
3. Upload to PyPI
4. Mirror to GitHub (including the tag)

---

## Remote Layout Reference

```
origin          → https://gitlab.com/eos1410350/vector-gem.git   (canonical)
github-mirror   → https://github.com/manifold-vector/vector-gem.git (mirror)
```

Verify with: `git remote -v`
