# Skill: Deploy to Surge

## Purpose
Deploy a static site project inside `work/` to Surge after verification and explicit user approval.

## When to Use
- Project is a static site (HTML/CSS/JS)
- User explicitly requests Surge deployment
- Verification checklist (`checks.md`) is complete

## Prerequisites
- Surge CLI installed (`npm i -g surge`) and authenticated (`surge login`)
- Project build directory contains `index.html` (e.g., `.` or `./dist`)

## Algorithm

### 1. Pre-flight Check (Before Archiving `checks.md`)
- [ ] Run and verify all items in `checks.md` are `pass` (or `skipped` with explicit approved reason). Keep `checks.md` available until deployment finishes, or reference the archived copy under `./archive/<owner>/...` if already archived.
- [ ] Confirm no secrets or credentials are hardcoded in the output directory.
- [ ] Confirm the project is static (no required server-side runtime).
- [ ] Obtain **separate explicit user approval** for production deployment, showing the exact build directory and target domain.

### 2. Domain Setup
- [ ] Check whether a custom domain is configured in `CNAME` inside the project.
- [ ] If not, confirm the target Surge domain with the user before deploying.

### 3. Deploy
- [ ] From inside the project directory (`./<owner>/`), deploy the exact build output folder (for example, `surge . <domain>` or `surge ./dist <domain>`).
- [ ] Capture the live deployment URL from command output.

### 4. Post-deploy Verification
- [ ] Open the live URL and verify pages, assets (CSS, JS, images), and responsive layout.

### 5. Documentation & Handoff
- [ ] Update the project's `README.md` with the deployment URL (inside `./<owner>/`).
- [ ] Save a handoff `checkpoint` for `<owner>` recording the deployment URL and checks.
- [ ] Optional: to also append a human log under `./individual/logs/Active_Projects/<owner-slug>.md` (replace `/` with `__`, e.g. `work__client-a__site.md` to avoid name collisions), re-route to `individual/logs` from the root with explicit approval.

## Guardrails
- Never deploy without explicit user approval.
- Keep a rollback plan (previous build or redeploy commit).
