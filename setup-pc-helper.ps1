# 🖥️ Pi AI PC helper (Windows): your PC writes down the smart speaker's questions, about 3x faster than the Pi.
#
#   One command, in PowerShell on the PC:
#   powershell -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/akshajtripathi24-ui/pi-self-learning-ai/main/setup-pc-helper.ps1 | iex"
#
# It installs into its own folder (%USERPROFILE%\pi-ai-helper, nothing else on the PC changes), downloads the speech model
# (small.en, about 480 MB), starts the helper, and makes it start whenever you log in. The Pi finds it by itself.
# The first time, Windows may ask whether Python can use the network: tick "Private networks" and press Allow.
# Safe to run again. To remove it: delete the folder and the "Pi AI helper" shortcut in your Startup folder.
$ErrorActionPreference = "Stop"
$d = "$env:USERPROFILE\pi-ai-helper"
New-Item -ItemType Directory -Force $d | Out-Null
Write-Host "════════ Python ════════"
$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command py -ErrorAction SilentlyContinue).Source }
if (-not $py) { Write-Host "⚠️  Python isn't installed. Install it from python.org (tick 'Add python.exe to PATH'), then run this again."; return }
if (-not (Test-Path "$d\venv\Scripts\python.exe")) { & $py -m venv "$d\venv" }
$vpy = "$d\venv\Scripts\python.exe"
Write-Host "════════ The speech engine ════════"
# (av below 16: the newest av dropped an option faster-whisper 1.2 uses: "unexpected keyword argument 'metadata_errors'")
& $vpy -m pip install --quiet --disable-pip-version-check faster-whisper "av<16"
Write-Host "✅ installed"
Write-Host "════════ The helper ════════"
Invoke-WebRequest -UseBasicParsing "https://raw.githubusercontent.com/akshajtripathi24-ui/pi-self-learning-ai/main/pc_helper.py" -OutFile "$d\pc_helper.py"
Write-Host "✅ $d\pc_helper.py"
Write-Host "════════ The speech model (about 480 MB, once) ════════"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"; $env:HF_HUB_DISABLE_PROGRESS_BARS = "1"
& $vpy -c "from faster_whisper import WhisperModel; WhisperModel('small.en', device='cpu', compute_type='int8', download_root=r'$d\models'); print('ready')"
Write-Host "════════ Starting it (and whenever you log in) ════════"
$startup = [Environment]::GetFolderPath("Startup")
$sc = (New-Object -ComObject WScript.Shell).CreateShortcut("$startup\Pi AI helper.lnk")
$sc.TargetPath = "$d\venv\Scripts\pythonw.exe"
$sc.Arguments = "`"$d\pc_helper.py`""
$sc.WorkingDirectory = $d
$sc.Description = "Pi AI PC helper: writes down the smart speaker's questions"
$sc.Save()
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -like "*pi-ai-helper*pc_helper.py*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Process -FilePath "$d\venv\Scripts\pythonw.exe" -ArgumentList "`"$d\pc_helper.py`"" -WorkingDirectory $d -WindowStyle Hidden
$ok = $false
foreach ($i in 1..30) { Start-Sleep 2; try { $h = Invoke-RestMethod "http://127.0.0.1:8150/health" -TimeoutSec 2; if ($h.ok) { $ok = $true; break } } catch {} }
if ($ok) { Write-Host "✅ running. The Pi's smart speaker finds it by itself (its log says 'found the PC helper')." }
else { Write-Host "⚠️  It didn't start: see $d\helper.log" }
