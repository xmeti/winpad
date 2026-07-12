# WinPad -- one-time GitHub publish script.
#
# See publish-to-github.bat for how to run this (don't run the .ps1 directly).
# Safe to re-run: steps that are already done are skipped/retried automatically.
# Full output is also written to publish-log.txt next to this script.

$Root = $PSScriptRoot
Set-Location $Root
$LogFile = Join-Path $Root "publish-log.txt"
Start-Transcript -Path $LogFile -Append | Out-Null

$ErrorActionPreference = "Continue"
trap {
    Write-Host "`nERROR: $_" -ForegroundColor Red
    Write-Host $_.ScriptStackTrace -ForegroundColor Red
    Stop-Transcript | Out-Null
    Read-Host "`n(Press Enter to close this window.)"
    exit 1
}

Write-Host "== WinPad GitHub publish -- $(Get-Date) ==" -ForegroundColor Cyan

# --- 1. Git present? ---
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "Git is not on PATH. Install Git for Windows first: https://git-scm.com/download/win" -ForegroundColor Red
    Stop-Transcript | Out-Null
    Read-Host "Press Enter to close"
    exit 1
}

# --- 2. GitHub CLI present? Install via winget if not. ---
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Write-Host "GitHub CLI (gh) not found -- installing via winget..." -ForegroundColor Yellow
    winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements
    Write-Host "`nInstalled gh. Close this window and run publish-to-github.bat again to continue." -ForegroundColor Yellow
    Stop-Transcript | Out-Null
    Read-Host "Press Enter to close"
    exit 0
}

# --- 3. Auth check ---
gh auth status 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Not logged in to GitHub CLI -- launching browser login (approve it in the browser tab that opens)..." -ForegroundColor Yellow
    gh auth login --web -h github.com -p https -s repo,read:org,workflow
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Login didn't complete. Run publish-to-github.bat again once you've logged in." -ForegroundColor Red
        Stop-Transcript | Out-Null
        Read-Host "Press Enter to close"
        exit 1
    }
}

# --- 4. git identity (commits fail with no author configured) ---
$gitName = git config --global user.name 2>$null
$gitEmail = git config --global user.email 2>$null
if (-not $gitName) {
    git config --global user.name "Mehdi Bazzi"
    Write-Host "Set git user.name = Mehdi Bazzi (global). Change with: git config --global user.name ""Your Name""" -ForegroundColor DarkGray
}
if (-not $gitEmail) {
    git config --global user.email "xmeti@users.noreply.github.com"
    Write-Host "Set git user.email = xmeti@users.noreply.github.com (global, GitHub's noreply format -- change with: git config --global user.email ""you@example.com""" -ForegroundColor DarkGray
}

# --- 5. git init + commit (if needed) ---
if (-not (Test-Path ".git")) {
    Write-Host "Initializing git repo..." -ForegroundColor Cyan
    git init
    git branch -M main
}

git rm --cached publish-log.txt --quiet 2>$null | Out-Null

git add -A
$pending = git status --porcelain
if ($pending) {
    $isFirstCommit = -not (git log -1 2>$null)
    if ($isFirstCommit) {
        git commit -m "WinPad: initial public release (installer + portable dist)"
    } else {
        git commit -m "WinPad: update docs/marketing (Android tablet support, v1.0.0 note)"
    }
} else {
    Write-Host "Nothing new to commit." -ForegroundColor DarkGray
}

# --- 6. Create the GitHub repo (skip if it already exists), then push ---
gh repo view xmeti/winpad 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Creating GitHub repo xmeti/winpad (public)..." -ForegroundColor Cyan
    gh repo create xmeti/winpad --public `
        --description "Free, open-source wireless second monitor for Windows using an iPad -- a self-hosted Duet Display / Astropad alternative over Wi-Fi."
    if (-not (git remote | Select-String "^origin$")) {
        git remote add origin https://github.com/xmeti/winpad.git
    }
}
if (-not (git remote | Select-String "^origin$")) {
    git remote add origin https://github.com/xmeti/winpad.git
}
Write-Host "Pushing to origin/main..." -ForegroundColor Cyan
git push -u origin main

# Topics -- retry once, non-fatal if it still fails (repo/push above matter more)
$topicsResult = gh repo edit xmeti/winpad --add-topic ipad,second-monitor,windows,wireless-display,webrtc,nvenc,screen-mirroring,duet-display-alternative,astropad-alternative,gaming,low-latency,virtual-display,python,open-source,free 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "Topics call failed once, retrying after a short pause (repo may still be initializing)..." -ForegroundColor DarkGray
    Start-Sleep -Seconds 3
    gh repo edit xmeti/winpad --add-topic ipad,second-monitor,windows,wireless-display,webrtc,nvenc,screen-mirroring,duet-display-alternative,astropad-alternative,gaming,low-latency,virtual-display,python,open-source,free 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Couldn't set topics automatically -- set them manually at https://github.com/xmeti/winpad (gear icon next to About)." -ForegroundColor Yellow
    }
}

# --- 7. Create the release + upload the two build artifacts ---
$setupExe = Join-Path $Root "dist_build\output\WinPad-Setup.exe"
$portableZip = Join-Path $Root "dist_build\output\WinPad-Portable.zip"

if (-not (Test-Path $setupExe) -or -not (Test-Path $portableZip)) {
    Write-Host "WARNING: build artifacts not found in dist_build\output\ -- run package_dist.py + ISCC.exe first." -ForegroundColor Red
} else {
    $tag = "v1.0.0"
    gh release view $tag -R xmeti/winpad 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Creating release $tag and uploading assets (this will take a few minutes for ~200MB)..." -ForegroundColor Cyan
        $releaseOut = gh release create $tag $setupExe $portableZip `
            -R xmeti/winpad `
            --title "WinPad $tag" `
            --notes "First public release. Download **WinPad-Setup.exe** for a normal install (Start Menu shortcut, uninstaller, optional driver install), or **WinPad-Portable.zip** if you'd rather not install anything -- unzip and run WinPad.exe directly. See the README for setup and the supported iPad models table." 2>&1
        Write-Host $releaseOut
        if ($LASTEXITCODE -ne 0 -and $releaseOut -match "workflow.*scope") {
            Write-Host "`nGitHub says the 'workflow' scope is needed -- requesting it (another browser approval)..." -ForegroundColor Yellow
            gh auth refresh -h github.com -s workflow
            Write-Host "Retrying release creation..." -ForegroundColor Cyan
            gh release create $tag $setupExe $portableZip `
                -R xmeti/winpad `
                --title "WinPad $tag" `
                --notes "First public release. Download **WinPad-Setup.exe** for a normal install (Start Menu shortcut, uninstaller, optional driver install), or **WinPad-Portable.zip** if you'd rather not install anything -- unzip and run WinPad.exe directly. See the README for setup and the supported iPad models table."
        }
    } else {
        Write-Host "Release $tag already exists -- uploading/overwriting assets." -ForegroundColor DarkGray
        gh release upload $tag $setupExe $portableZip -R xmeti/winpad --clobber
    }
}

Write-Host "`nDone. Repo: https://github.com/xmeti/winpad" -ForegroundColor Green
Write-Host "Release:    https://github.com/xmeti/winpad/releases/latest" -ForegroundColor Green
Write-Host "`nNext step (optional): enable GitHub Pages for the landing page --" -ForegroundColor Cyan
Write-Host "  copy marketing\landing-page.html to docs\index.html, commit+push, then" -ForegroundColor Cyan
Write-Host "  Settings > Pages > Deploy from branch > main /docs." -ForegroundColor Cyan

Stop-Transcript | Out-Null
Read-Host "`n(Press Enter to close this window.)"
