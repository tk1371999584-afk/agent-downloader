# Agent Downloader - one-line installer (Windows PowerShell)
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/tk1371999584-afk/agent-downloader/main/install.ps1 | iex"
#
# What it does:
#   1. Download this repo and copy it to %LOCALAPPDATA%\AgentDownloader
#   2. Find your Python, generate the MCP config, run a download self-test
#   3. Add the folder to your user PATH so the "dl" command works

$ErrorActionPreference = "Stop"
$Repo   = "tk1371999584-afk/agent-downloader"
$Branch = "main"
$Dest   = Join-Path $env:LOCALAPPDATA "AgentDownloader"

Write-Host "== Agent Downloader installer ==" -ForegroundColor Cyan
Write-Host "Install to: $Dest"

# --- 1. download + extract ---
$tmp = Join-Path $env:TEMP ("ad_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp -Force | Out-Null
try {
    $tarUrls = @(
        "https://github.com/$Repo/archive/refs/heads/$Branch.tar.gz",
        "https://codeload.github.com/$Repo/tar.gz/$Branch"
    )
    $tarPath = Join-Path $tmp "src.tar.gz"
    $downloaded = $false
    foreach ($u in $tarUrls) {
        Write-Host "Downloading source from $u ..."
        try {
            Invoke-WebRequest -Uri $u -OutFile $tarPath -UseBasicParsing -Headers @{ "User-Agent" = "AgentDownloader" }
            if ((Get-Item $tarPath).Length -gt 10000) { $downloaded = $true; break }
        } catch {
            Write-Host "  ...failed ($($_.Exception.Message)), trying next mirror"
        }
    }
    if (-not $downloaded) { throw "All download URLs failed." }

    Write-Host "Extracting..."
    $ex = Join-Path $tmp "ex"
    New-Item -ItemType Directory -Path $ex -Force | Out-Null
    tar -xzf $tarPath -C $ex

    $inner = Get-ChildItem -Path $ex -Directory | Select-Object -First 1
    if (-not $inner) { throw "Extraction failed: no folder found." }

    if (Test-Path $Dest) { Remove-Item $Dest -Recurse -Force }
    New-Item -ItemType Directory -Path $Dest -Force | Out-Null
    Copy-Item -Path (Join-Path $inner.FullName "*") -Destination $Dest -Recurse -Force
    Write-Host "Files copied." -ForegroundColor Green
}
catch {
    Write-Host "ERROR while downloading/extracting: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Tip: if GitHub is slow/unreachable, download the ZIP from the repo page instead."
    exit 1
}
finally {
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}

# --- 2. find python + run installer ---
# Prefer resolving the REAL python.exe (avoids the 'py' shim mis-handling args).
$py = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    try {
        $real = & py -3 -c "import sys;print(sys.executable)" 2>$null
        if ($real -and (Test-Path $real.Trim())) { $py = $real.Trim() }
    } catch {}
}
if (-not $py) {
    foreach ($cand in @("python", "python3")) {
        $cmd = Get-Command $cand -ErrorAction SilentlyContinue
        if ($cmd) { $py = $cmd.Source; break }
    }
}
if (-not $py) {
    Write-Host "ERROR: Python not found." -ForegroundColor Red
    Write-Host "Please install Python 3.9+ from https://www.python.org/downloads/"
    Write-Host "and check 'Add Python to PATH', then run this installer again."
    exit 1
}
Write-Host "Python: $py"

$installer = Join-Path $Dest "install_agent.py"
Write-Host "Running installer..."
& $py $installer --yes
$rc = $LASTEXITCODE

# --- 3. add to user PATH (for the 'dl' command) ---
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($userPath -notlike "*$Dest*") {
    [Environment]::SetEnvironmentVariable("Path", ($userPath.TrimEnd(';') + ";" + $Dest), "User")
    Write-Host "Added to PATH: $Dest  (open a NEW terminal for 'dl' to work)" -ForegroundColor Green
}

Write-Host ""
Write-Host "== Done. ==" -ForegroundColor Cyan
Write-Host "Installed at: $Dest"
Write-Host "MCP config:   $(Join-Path $Dest 'mcp_config.json')"
Write-Host "Command line: open a new terminal and run:  dl <url>"
if ($rc -ne 0) {
    Write-Host "Note: the self-test printed a warning above; the tool should still work." -ForegroundColor Yellow
}
