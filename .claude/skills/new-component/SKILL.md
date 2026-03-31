---
name: new-component
description: Scaffold a new React component following project conventions (TypeScript, Tailwind, dark theme)
user-invocable: true
allowed-tools: "Read, Write, Glob"
argument-hint: "<ComponentName> [subdirectory]"
---

# Create New React Component

Create a new React component at `apps/web/src/components/$ARGUMENTS[1]/$ARGUMENTS[0].tsx`.

If no subdirectory is given, infer from the component name:
- Upload/Prompt related → `upload/`
- DAW/Track/Mixer/Timeline/Transport/Effects/Meter related → `daw/`
- Progress/Pipeline/Iteration related → `progress/`
- Otherwise → `shared/`

## Template

```tsx
"use client";

import { type FC } from "react";

interface ${ARGUMENTS[0]}Props {
  // TODO: define props
}

export const ${ARGUMENTS[0]}: FC<${ARGUMENTS[0]}Props> = ({}) => {
  return (
    <div className="bg-zinc-900 text-zinc-100">
      {/* TODO: implement */}
    </div>
  );
};
```

## Conventions

- Use `"use client"` directive for interactive components
- Export as named export (not default)
- Use Tailwind with dark theme colors (zinc-900 bg, zinc-100 text, zinc-800 borders)
- Define Props interface in the same file
- Use `FC` type from React
