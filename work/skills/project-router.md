# Skill: Project Router

## Purpose
Select the appropriate project within the work environment based on user input and the project registry.

## When to Use
- User request contains project-specific keywords
- After environment routing selects "work" as the target environment
- When multiple projects exist in work/registry.md

## Algorithm

### 1. Load Project Registry
- Read `./work/registry.md`
- Extract the list of registered projects and their triggers from the project entries

### 2. Classify User Input
Compare the user input against the extracted project triggers:
```
Analyze the user input and select the most appropriate project from the registered list: [Insert list of projects extracted from work/registry.md].
First explain your reasoning, then provide your selection in this XML format:

<reasoning>
Brief explanation: why the input belongs to this project based on triggers and context.
</reasoning>

<selection>
Name of the selected project folder (or "default" if no specific project matches).
</selection>
```

### 3. Priority Gating
If the input matches multiple projects, select the one with the highest priority as defined in the "Project Priority" list in `./work/registry.md`.

### 4. Ambiguity Resolution
If the input does not match any registered project triggers, list the available projects and ask the user to clarify.

### 5. Context Loading
Once a project is selected:
- Set the working directory to `./work/<project-name>/`
- Load any project-specific configuration if present
- Proceed with the task in the context of the selected project

## ACI (Poka-yoke)
- All paths must be relative to the workspace root: `./work/<project-name>/`
- Never assume the user's project without verification when ambiguous
- Use the registry as the single source of truth for project triggers

## Compliance
After routing to a project, output:
```xml
<skills_loaded>
project-router.md
</skills_loaded>

<compliance>
project-router.md: routed to project '<project-name>' based on triggers
</compliance>
```
