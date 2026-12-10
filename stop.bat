@echo off
echo Stopping Background Gesture Scroller...
set "APP_DIR=%~dp0"
powershell -NoProfile -Command "$dir = [System.Management.Automation.WildcardPattern]::Escape($env:APP_DIR.TrimEnd('\')); $procs = Get-CimInstance Win32_Process | Where-Object { ($_.Name -match '^pythonw?\.exe$') -and ($_.CommandLine -like ('*' + $dir + '*main.pyw*')) }; if ($procs) { $procs | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host '[+] Stopped Gesture Scroller PID:' $_.ProcessId } } else { Write-Host '[*] No running Gesture Scroller found.' }"
timeout /t 2 >nul
