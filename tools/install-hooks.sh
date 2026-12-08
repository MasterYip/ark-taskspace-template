#!/bin/sh
# Enable the task-space hooks in this clone (run once per device).
cd "$(git rev-parse --show-toplevel)" && git config core.hooksPath tools/hooks && echo "hooks enabled: tools/hooks"
