---
name: lint-fix
description: Run linters and formatters across the entire project, auto-fixing issues
user-invocable: true
allowed-tools: "Bash, Read"
---

# Lint and Format

Run all linters and formatters across the remixX monorepo.

## Frontend (apps/web/)

```bash
cd /Users/tomp/Development/remixX/apps/web
npx next lint --fix 2>&1
npx prettier --write "src/**/*.{ts,tsx,js,json,css}" 2>&1
npx tsc --noEmit 2>&1
```

## Backend (apps/api/)

```bash
cd /Users/tomp/Development/remixX/apps/api
python -m ruff check --fix src/ 2>&1
python -m ruff format src/ 2>&1
python -m mypy src/ 2>&1
```

Report any remaining errors that couldn't be auto-fixed.
