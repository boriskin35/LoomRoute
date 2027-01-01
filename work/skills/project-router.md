# Skill: Project Router

## Purpose
Select the active project inside the `work` environment using `./skills/loomroute.py` and `./work/registry.md`.

## Algorithm
1. Keep your current working directory in the active project folder and run `python -B -X utf8 "<root>/skills/loomroute.py" route "<short summary>"` using the path to the LoomRoute root.
2. If the router returns `selected`, verify `owner` and `target`, read all guides listed in `read`, and run `resume` when continuing prior work.
3. If the router returns `clarify`, list the candidate projects and ask one short clarifying question before editing anything.
4. When adding a new project folder under `./work/<slug>/`, register it in `./work/registry.md` and run `lint` to confirm zero alias conflicts.

## ACI (Poka-yoke)
- Keep paths relative to the LoomRoute root: `./work/<project-name>/`.
- Treat `./work/registry.md` as the single source of truth for project aliases and guides.
