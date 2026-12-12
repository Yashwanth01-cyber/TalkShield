# Contributing to TalkShield

## Branch and change safety

Develop on `development` and submit changes to `main` through a pull request. Do not push directly to `main`; protect it in GitHub with required pull requests and required validation checks. Record the worktree status before starting, preserve existing user changes, and stage only files for the current task.

Do not use force-push, `git reset --hard`, or destructive cleanup. Do not commit `.env` files, credentials, private keys, local databases, dependency directories, or generated build output. Keep only placeholder configuration in `.env.example`; do not include real secrets there.

## Validation before publication

Run checks relevant to the changed areas:

- Backend: from `backend/`, run `python -m pytest`.
- Mobile: from `mobile/`, run `npm test` and `npm run typecheck`. For web/runtime changes, also run `npx expo export --platform web --output-dir web-build`.
- Inspect `git status --short`, `git diff --check`, and the staged diff. Scan changed, non-ignored files with `gitleaks dir --redact <changed-path>` and the current branch history with `gitleaks git --log-opts=HEAD --redact .`; never scan, read, or print `.env` contents. GitHub secret scanning and push protection should be enabled and treated as additional gates.

If a relevant check or security check fails, do not commit or push. Once checks pass, create a concise, meaningful commit containing only current-task files and push it to `development`. Report the commit ID, branch, checks run, and any failures. The project agent instructions in `AGENTS.md` describe the per-task workflow.

The initial migration is an exception: do not commit or push migration content until the user has reviewed and explicitly approved it.

## Automation

GitHub Actions runs backend tests, mobile tests, type checking, a web export, and a Gitleaks history scan on every push and pull request. Enable GitHub secret scanning and push protection as well.

After a coding task, publish only its explicitly listed files from `development`:

```powershell
.\scripts\Complete-DevelopmentTask.ps1 `
  -ChangedPath @("mobile/src/example.ts", "mobile/src/example.test.ts") `
  -CommitMessage "fix: describe the completed task"
```

The script verifies the branch and `origin`, rejects unrelated or sensitive/generated changes, runs relevant tests and Gitleaks, stages only the listed paths, and pushes without force. If validation fails, it stops without committing or pushing. Never put credentials in the repository; the script uses the existing Git authentication configuration.

The initial migration was separately approved. Future migration content must not be committed or pushed without explicit user approval.
