#!/bin/bash
# Block edits to files that should not be modified by Claude

INPUT=$(cat)
FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty')

if [ -z "$FILE_PATH" ]; then
  exit 0
fi

# Protected file patterns
PROTECTED=(
  ".env"
  "package-lock.json"
  "pnpm-lock.yaml"
  "poetry.lock"
  ".git/"
  "storage/"
)

for pattern in "${PROTECTED[@]}"; do
  if [[ "$FILE_PATH" == *"$pattern"* ]]; then
    echo "Blocked: Cannot edit $FILE_PATH (matches protected pattern '$pattern')" >&2
    exit 2
  fi
done

exit 0
