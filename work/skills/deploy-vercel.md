# Skill: Deploy to Vercel

## Purpose
Deploy the current project to Vercel for production hosting.

## When to Use
- Project is ready for production deployment
- User explicitly requests Vercel deployment
- All checks in `checks.md` pass

## Prerequisites
- Vercel CLI installed (`npm i -g vercel`)
- Vercel account authenticated (`vercel login`)
- Project configured for Vercel (vercel.json or framework detection)

## Algorithm

### 1. Pre-flight Check
- [ ] Verify all items in `checks.md` are marked as `pass`
- [ ] Ensure no secrets/credentials are hardcoded in the codebase
- [ ] Verify `.env` file exists and contains required variables
- [ ] Confirm user approval for production deployment

### 2. Environment Setup
- [ ] Check if `vercel.json` exists in project root
- [ ] If not, create basic configuration or use framework detection
- [ ] Verify environment variables are configured in Vercel dashboard

### 3. Deploy
- [ ] Run `vercel --prod` in the project directory
- [ ] Wait for deployment to complete
- [ ] Capture the deployment URL from output

### 4. Post-deploy Verification
- [ ] Open the deployment URL in browser
- [ ] Verify all pages/routes work correctly
- [ ] Check that environment variables are accessible
- [ ] Test critical functionality (forms, API calls, etc.)

### 5. Documentation
- [ ] Update project README with deployment URL
- [ ] Log deployment in `./individual/logs/Active_Projects/<project-name>.md`

## ACI (Poka-yoke)
- Never deploy without explicit user confirmation
- Always verify no secrets are in the codebase before deployment
- Use `--prod` flag only for production deployments
- Keep deployment URLs in project documentation

## Guardrails
- Never force push to production
- Always have a rollback plan
- Test in preview mode first if uncertain

## Compliance
After successful deployment, output:
```xml
<skills_loaded>
deploy-vercel.md
</skills_loaded>

<compliance>
deploy-vercel.md: deployed to <url>, environment: production
</compliance>
```
