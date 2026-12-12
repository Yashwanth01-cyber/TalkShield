# Development workflow

- Work on `development`; never push directly to `main`.
- Before editing, record `git status --short --branch`. Preserve pre-existing and unrelated changes; stage only files belonging to the current task.
- After editing, inspect `git diff`, `git diff --check`, and the complete changed-file list. Stop and ask if unrelated changes or an unclear baseline make task ownership uncertain.
- Run backend tests for backend changes (`python -m pytest` from `backend/`). For mobile changes, run `npm test` and `npm run typecheck` from `mobile/`; run a web export for web/runtime changes.
- Before publication, scan changed, non-ignored files with Gitleaks (`gitleaks dir --redact <changed-path>`) and scan the current branch history (`gitleaks git --log-opts=HEAD --redact .`). Verify no `.env`, private key, local database, or generated output is staged. Use GitHub secret scanning and push protection as additional gates. Never scan, read, or print `.env` contents.
- If all relevant tests and secret checks pass, create a meaningful commit containing only current-task files and push it to `origin development`. If any check fails, do not commit or push. Use `scripts/Complete-DevelopmentTask.ps1` to enforce the task-scoped checks and publishing safeguards.
- After publication, report the commit ID, branch, checks run, and any failures.
- Never force-push, push to `main`, run `git reset --hard`, use destructive cleanup, or overwrite unrelated user changes.
- For the initial repository migration, wait for the user's explicit review approval before committing or pushing migration content.
