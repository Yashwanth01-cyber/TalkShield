[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string[]]$ChangedPath,

    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$CommitMessage
)

$ErrorActionPreference = "Stop"

function Invoke-CheckedCommand {
    param(
        [Parameter(Mandatory = $true)][string]$Label,
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [Parameter(Mandatory = $true)][string]$WorkingDirectory
    )

    Push-Location $WorkingDirectory
    try {
        & $Executable @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "$Label failed with exit code $LASTEXITCODE."
        }
    }
    finally {
        Pop-Location
    }
}

function Get-ChangedPaths {
    $paths = @()
    $paths += @(git diff --name-only)
    if ($LASTEXITCODE -ne 0) { throw "Unable to inspect unstaged changes." }
    $paths += @(git diff --cached --name-only)
    if ($LASTEXITCODE -ne 0) { throw "Unable to inspect staged changes." }
    $paths += @(git ls-files --others --exclude-standard)
    if ($LASTEXITCODE -ne 0) { throw "Unable to inspect untracked files." }
    return @($paths | Where-Object { $_ } | ForEach-Object { $_ -replace '/', '\' } | Sort-Object -Unique)
}

$repoRoot = (& git rev-parse --show-toplevel)
if ($LASTEXITCODE -ne 0 -or -not $repoRoot) {
    throw "Run this script from inside the TalkShield Git repository."
}
$repoRoot = $repoRoot.Trim()

$branch = (& git branch --show-current)
if ($LASTEXITCODE -ne 0 -or $branch.Trim() -ne "development") {
    throw "Publishing is allowed only from the development branch."
}

$origin = (& git remote get-url origin)
if ($LASTEXITCODE -ne 0 -or $origin.Trim() -notmatch 'github\.com[:/]Yashwanth01-cyber/TalkShield(?:\.git)?$') {
    throw "The origin remote is not the expected TalkShield GitHub repository."
}

$approvedPaths = @($ChangedPath | ForEach-Object {
    $path = $_ -replace '/', '\'
    if ($path.StartsWith(".\")) { $path = $path.Substring(2) }
    $path
} | Sort-Object -Unique)
if ($approvedPaths.Count -eq 0) {
    throw "Provide at least one repository-relative changed path."
}
if ($approvedPaths | Where-Object { [System.IO.Path]::IsPathRooted($_) -or $_ -match '(^|\\)\.\.(\\|$)' }) {
    throw "Changed paths must stay inside the repository."
}

$actualPaths = @(Get-ChangedPaths)
$unapproved = @(Compare-Object -ReferenceObject $approvedPaths -DifferenceObject $actualPaths -PassThru)
if ($unapproved.Count -gt 0) {
    throw "The working tree contains paths outside the explicit task scope. Review git status and pass the exact complete changed-file list."
}
if ($actualPaths.Count -eq 0) {
    throw "There are no changes to publish."
}

$blockedPathPattern = '(^|\\)(node_modules|\.venv|venv|ENV|\.expo|\.cache|__pycache__|\.gradle|web-build|dist|build|android|ios)(\\|$)'
foreach ($path in $actualPaths) {
    $leaf = [System.IO.Path]::GetFileName($path)
    if ($leaf -eq ".env" -or ($leaf -like ".env.*" -and $leaf -ne ".env.example")) {
        throw "Environment files are not allowed in a task change."
    }
    if ($path -match '\.(pem|key|crt|p12|pfx|jks|keystore|db|sqlite|sqlite3)$' -or $path -match $blockedPathPattern) {
        throw "Sensitive, local-data, dependency, or generated paths are not allowed: $path"
    }
}

$initialStagedPaths = @(& git diff --cached --name-only)
if ($LASTEXITCODE -ne 0) { throw "Unable to inspect the index." }
if ($initialStagedPaths.Count -gt 0) {
    throw "The index already contains staged changes. Unstage or review them before running this script."
}

if (-not (Get-Command gitleaks -ErrorAction SilentlyContinue)) {
    throw "Gitleaks is required but was not found on PATH."
}

Invoke-CheckedCommand -Label "Whitespace validation" -Executable "git" -Arguments @("diff", "--check") -WorkingDirectory $repoRoot

$hasBackendChanges = @($actualPaths | Where-Object { $_ -like "backend\*" }).Count -gt 0
$hasMobileChanges = @($actualPaths | Where-Object { $_ -like "mobile\*" }).Count -gt 0

if ($hasBackendChanges) {
    $venvPython = Join-Path $repoRoot "backend\.venv\Scripts\python.exe"
    $pythonExecutable = if (Test-Path -LiteralPath $venvPython -PathType Leaf) { $venvPython } else { "python" }
    Invoke-CheckedCommand -Label "Backend tests" -Executable $pythonExecutable -Arguments @("-m", "pytest") -WorkingDirectory (Join-Path $repoRoot "backend")
}
if ($hasMobileChanges) {
    Invoke-CheckedCommand -Label "Mobile tests" -Executable "npm" -Arguments @("test") -WorkingDirectory (Join-Path $repoRoot "mobile")
    Invoke-CheckedCommand -Label "Mobile TypeScript check" -Executable "npm" -Arguments @("run", "typecheck") -WorkingDirectory (Join-Path $repoRoot "mobile")
    Invoke-CheckedCommand -Label "Mobile web export" -Executable "npx" -Arguments @("expo", "export", "--platform", "web", "--output-dir", "web-build") -WorkingDirectory (Join-Path $repoRoot "mobile")
}

foreach ($path in $actualPaths) {
    $fullPath = Join-Path $repoRoot $path
    if (Test-Path -LiteralPath $fullPath -PathType Leaf) {
        Invoke-CheckedCommand -Label "Gitleaks file scan ($path)" -Executable "gitleaks" -Arguments @("dir", "--redact", "--no-banner", $fullPath) -WorkingDirectory $repoRoot
    }
}
Invoke-CheckedCommand -Label "Gitleaks history scan" -Executable "gitleaks" -Arguments @("git", "--log-opts=HEAD", "--redact", "--no-banner", ".") -WorkingDirectory $repoRoot

Invoke-CheckedCommand -Label "Stage approved task files" -Executable "git" -Arguments (@("add", "--") + $approvedPaths) -WorkingDirectory $repoRoot
$stagedPaths = @(& git diff --cached --name-only | ForEach-Object { $_ -replace '/', '\' })
if ($LASTEXITCODE -ne 0) { throw "Unable to verify staged files." }
$unexpectedStaged = @(Compare-Object -ReferenceObject $approvedPaths -DifferenceObject $stagedPaths -PassThru)
if ($unexpectedStaged.Count -gt 0) {
    throw "The staged file list differs from the explicitly approved task paths; no commit or push was made."
}

Invoke-CheckedCommand -Label "Fetch origin" -Executable "git" -Arguments @("fetch", "--no-tags", "origin") -WorkingDirectory $repoRoot
Invoke-CheckedCommand -Label "Verify origin/main is an ancestor" -Executable "git" -Arguments @("merge-base", "--is-ancestor", "origin/main", "HEAD") -WorkingDirectory $repoRoot
$developmentRef = @(& git ls-remote --heads origin refs/heads/development)
if ($LASTEXITCODE -ne 0) { throw "Unable to check the remote development branch." }
if ($developmentRef.Count -gt 0) {
    Invoke-CheckedCommand -Label "Fetch origin/development" -Executable "git" -Arguments @("fetch", "origin", "development") -WorkingDirectory $repoRoot
    Invoke-CheckedCommand -Label "Verify remote development is an ancestor" -Executable "git" -Arguments @("merge-base", "--is-ancestor", "FETCH_HEAD", "HEAD") -WorkingDirectory $repoRoot
}

Invoke-CheckedCommand -Label "Create task commit" -Executable "git" -Arguments @("commit", "-m", $CommitMessage) -WorkingDirectory $repoRoot
Invoke-CheckedCommand -Label "Push development" -Executable "git" -Arguments @("push", "origin", "HEAD:refs/heads/development") -WorkingDirectory $repoRoot

$commit = (& git rev-parse HEAD)
if ($LASTEXITCODE -ne 0) { throw "The push completed, but the commit ID could not be read." }
Write-Output "Published $($commit.Trim()) to origin/development."
