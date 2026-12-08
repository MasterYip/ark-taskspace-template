# Enable the task-space hooks in this clone (run once per device).
Set-Location (git rev-parse --show-toplevel)
git config core.hooksPath tools/hooks
Write-Output "hooks enabled: tools/hooks"
