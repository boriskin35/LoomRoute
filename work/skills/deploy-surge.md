# Skill: Deploy to Surge

## Purpose
Deploy the current project to Surge for static site hosting.

## When to Use
- Project is a static site (HTML/CSS/JS)
- User explicitly requests Surge deployment
- All checks in `checks.md` pass

## Prerequisites
- Surge CLI installed (`npm i -g surge`)
- Surge account authenticated (`surge login`)
- Project directory contains index.html or is configured for Surge

## Algorithm

### 1. Pre-flight Check
- [ ] Verify all items in `checks.md` are marked as `pass`
- [ ] Ensure no secrets/credentials are hardcoded in the codebase
- [ ] Verify project is static (no server-side logic)
- [ ] Confirm user approval for production deployment

### 2. Domain Setup
- [ ] Check if custom domain is configured in `CNAME` file
- [ ] If not, suggest default surge domain or custom domain setup
- [ ] Verify DNS settings if using custom domain

### 3. Deploy
- [ ] Run `surge ./<project-directory> <domain>` in the project directory
- [ ] Wait for deployment to complete
- [ ] Capture the deployment URL from output

### 4. Post-deploy Verification
- [ ] Open the deployment URL in browser
- [ ] Verify all pages/routes work correctly
- [ ] Check that assets (CSS, JS, images) load properly
- [ ] Test responsive design on different screen sizes

### 5. Documentation
- [ ] Update project README with deployment URL
- [ ] Log deployment in `./individual/logs/Active_Projects/<project-name>.md`

## ACI (Poka-yoke)
- Never deploy without explicit user confirmation
- Always verify no secrets are in the codebase before deployment
- Use custom domain only if DNS is properly configured
- Keep deployment URLs in project documentation

## Guardrails
- Never deploy without user approval
- Always test locally before deployment
- Have a rollback plan (redeploy previous version)

## Compliance
After successful deployment, output:
```xml
<skills_loaded>
deploy-surge.md
</skills_loaded>

<compliance>
deploy-surge.md: deployed to <url>, environment: production
</compliance>
```
