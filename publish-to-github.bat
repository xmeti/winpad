@echo off
REM Double-click this file to publish WinPad to GitHub.
REM Forces PowerShell's execution policy open for this one script only --
REM most Windows machines default to blocking .ps1 files entirely, which is
REM why double-clicking publish-to-github.ps1 directly just flashes and closes.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0publish-to-github.ps1"
