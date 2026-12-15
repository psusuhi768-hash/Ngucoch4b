param(
  [Parameter(Mandatory=$true)][string]$RepoPath
)
$ErrorActionPreference = 'Stop'
$SourceRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$TargetRoot = (Resolve-Path $RepoPath).Path

if (-not (Test-Path (Join-Path $TargetRoot '.git'))) { throw "Target is not a Git checkout: $TargetRoot" }
$branch = (& git -C $TargetRoot branch --show-current).Trim()
if ($branch -ne 'feature/ai-app') { throw "Expected branch feature/ai-app; found '$branch'. No files copied." }
$status = & git -C $TargetRoot status --porcelain
if ($status) { throw 'Target worktree is not clean. Commit/stash existing work before applying. No files copied.' }

$excludeDirs = @('.git','.venv','venv','__pycache__','.pytest_cache','.mypy_cache')
$excludeFiles = @('.env','*.db','*.sqlite','*.sqlite3','*.pyc')
$xd = @('/XD') + $excludeDirs
$xf = @('/XF') + $excludeFiles
& robocopy $SourceRoot $TargetRoot /E /COPY:DAT /DCOPY:DAT /R:1 /W:1 /NFL /NDL /NP @xd @xf
$rc = $LASTEXITCODE
if ($rc -ge 8) { throw "Robocopy failed with exit code $rc" }
Write-Host 'Files copied. No commit or push was performed.' -ForegroundColor Green
Write-Host 'Next: run pytest/compileall, inspect git diff, then commit and push feature/ai-app.'
& git -C $TargetRoot status --short
