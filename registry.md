# LoomRoute Environment Registry

Each environment maintains its own `registry.md` with paths relative to that environment's root. Folder names and explicit aliases participate in routing. Row order does not define priority.

| Environment | Purpose | Triggers |
|---|---|---|
| work | Active projects, software engineering, web apps, and deployments | work, project, projects, app, site, website, bot, code, deploy |
| individual | Personal knowledge base, Second Brain, notes, and logs | individual, personal, second brain, notes, diary, journal, ideas |

Global commands are documented in `skills/commands.md`. Workspace infrastructure runs from the root. Routing logic is defined by `skills/routing-classifier.md` and `skills/loomroute.py`. When multiple owners match, ask the user to clarify first.
