#!/bin/bash
# Auto-format files after Edit/Write tool use
# Reads tool input from stdin, extracts file_path, runs appropriate formatter

INPUT=$(cat)
FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty')

if [ -z "$FILE_PATH" ]; then
  exit 0
fi

case "$FILE_PATH" in
  *.ts|*.tsx|*.js|*.jsx|*.json|*.css)
    if command -v npx &> /dev/null && [ -f "$(dirname "$FILE_PATH")/../../node_modules/.bin/prettier" ] 2>/dev/null; then
      npx prettier --write "$FILE_PATH" 2>/dev/null
    fi
    ;;
  *.py)
    if command -v ruff &> /dev/null; then
      ruff format "$FILE_PATH" 2>/dev/null
      ruff check --fix "$FILE_PATH" 2>/dev/null
    fi
    ;;
esac

exit 0
