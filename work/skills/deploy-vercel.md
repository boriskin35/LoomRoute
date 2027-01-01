# Skill: Deploy to Vercel

## Purpose
Deploy a web project inside `work/` to Vercel after verification and explicit user approval.

## When to Use
- Project is ready for production deployment
- User explicitly requests Vercel deployment
- Verification checklist (`checks.md`) is complete

## Prerequisites
- Vercel CLI installed (`npm i -g vercel`) and authenticated (`vercel login`)
- Project configured for Vercel (`vercel.json` or supported framework)

## Algorithm

### 1. Pre-flight Check (Before Archiving `checks.md`)
- [ ] Run and verify all items in `checks.md` are `pass` (or `skipped` with explicit approved reason). Keep `checks.md` available until deployment finishes, or reference the archived copy under `./archive/<owner>/...` if already archived.
- [ ] Confirm no secrets or credentials are hardcoded in tracked files.
- [ ] **If the project requires environment variables**, confirm the needed variables are configured in Vercel (do not require a local `.env` file when the project does not use environment variables).
- [ ] Obtain **separate explicit user approval** for production deployment (`--prod`), showing the project folder and target environment.

### 2. Build & Preview
- [ ] Run local build checks in `./<owner>/` (and optionally a preview deploy via `vercel` before production).

### 3. Deploy
- [ ] From inside `./<owner>/`, run `vercel --prod`.
- [ ] Capture the live deployment URL from command output.

### 4. Post-deploy Verification
- [ ] Verify live pages, assets, and critical flows (forms, API endpoints if any).

### 5. Documentation & Handoff
- [ ] Update the project's `README.md` with the deployment URL (inside `./<owner>/`).
- [ ] Save a handoff `checkpoint` for `<owner>` recording the deployment URL and checks.
- [ ] Optional: to also append a human log under `./individual/logs/Active_Projects/<owner-slug>.md` (replace `/` with `__`, e.g. `work__client-a__site.md` to avoid name collisions), re-route to `individual/logs` from the root with explicit approval.

## Guardrails
- Never deploy to production without explicit user approval.
- Keep a rollback plan via Vercel deployments history.
