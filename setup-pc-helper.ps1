# 🖥️ Pi AI PC helper (Windows): your PC writes down the smart speaker's questions, about 3x faster than the Pi.
#
#   One command, in PowerShell on the PC:
#   powershell -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/akshajtripathi24-ui/pi-self-learning-ai/main/setup-pc-helper.ps1 | iex"
#
# It installs into its own folder (%USERPROFILE%\pi-ai-helper, nothing else on the PC changes), downloads the speech model
# (small.en, about 480 MB) and the helper-brain training tools (about 1 GB), starts the helper, and makes it start whenever
# you log in. The Pi finds it by itself. At 1 am the Pi asks it to train its helper brain (about 10 minutes): leave it on.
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
Write-Host "════════ The helper-brain training tools (about 1 GB, once) ════════"
# (the nightly helper-brain training, feature 9: PyTorch for the processor, Transformers and PEFT for LoRA, gguf to convert)
& $vpy -m pip install --quiet --disable-pip-version-check torch --index-url https://download.pytorch.org/whl/cpu
& $vpy -m pip install --quiet --disable-pip-version-check transformers peft gguf sentencepiece safetensors
Write-Host "✅ installed"
Write-Host "════════ The helper ════════"
foreach ($f in "pc_helper.py", "pc_trainer.py") {
  Invoke-WebRequest -UseBasicParsing "https://raw.githubusercontent.com/akshajtripathi24-ui/pi-self-learning-ai/main/$f" -OutFile "$d\$f"
  Write-Host "✅ $d\$f"
}
Write-Host "════════ The speech model (about 480 MB, once) ════════"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"; $env:HF_HUB_DISABLE_PROGRESS_BARS = "1"
& $vpy -c "from faster_whisper import WhisperModel; WhisperModel('small.en', device='cpu', compute_type='int8', download_root=r'$d\models'); print('ready')"
Write-Host "════════ The firewall (so the Pi can reach it) ════════"
# (Windows blocks other devices when the Wi-Fi is set as a "Public" network, as Akshaj's was. One rule: only TCP port 8150,
#  only this helper, only from the home network. It needs an administrator Yes, so a Yes/No box appears once.)
if (Get-NetFirewallRule -DisplayName "Pi AI helper*" -ErrorAction SilentlyContinue) { Write-Host "✅ already allowed" } else {
  $fw = @"
`$log = '$d\firewall.log'
try {
  New-NetFirewallRule -DisplayName 'Pi AI helper (port 8150, home network only)' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8150 -RemoteAddress LocalSubnet -Program '$d\venv\Scripts\pythonw.exe' -Profile Any -ErrorAction Stop | Out-Null
  'ok' | Out-File `$log -Encoding utf8
} catch { ('failed: ' + `$_.Exception.Message) | Out-File `$log -Encoding utf8 }
"@
  [IO.File]::WriteAllText("$d\allow-firewall.ps1", $fw)
  Remove-Item "$d\firewall.log" -ErrorAction SilentlyContinue
  Write-Host "A Windows Yes/No box will appear: click Yes."
  try { Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$d\allow-firewall.ps1`"" } catch {}
  if ((Test-Path "$d\firewall.log") -and ((Get-Content "$d\firewall.log") -like "ok*")) { Write-Host "✅ allowed (port 8150, home network only)" }
  else { Write-Host "⚠️  Not allowed (the Yes/No box was closed or said No): the Pi can't reach the helper. Run this again to retry." }
}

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
