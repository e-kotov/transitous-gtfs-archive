# SPDX-License-Identifier: MIT
# Download and verify every file of one version of the Transitous GTFS Archive.
#   powershell -ExecutionPolicy Bypass -File download_all.ps1 [-RecordId ID] [-Target DIR]
# Works in Windows PowerShell 5.1 and PowerShell 7. Re-running skips files that
# are already correct. For single feeds use transitous_archive.py, which
# downloads only their bytes.
param(
  [string]$RecordId = "",
  [string]$Target = "."
)
$RECORD_ID = ""        # filled in at upload
$ZENODO_URL = "https://zenodo.org"
if (-not $RecordId) { $RecordId = $RECORD_ID }
if (-not $RecordId) { Write-Output "Usage: download_all.ps1 -RecordId ID [-Target DIR]"; exit 2 }
$ProgressPreference = "SilentlyContinue"   # the progress bar slows Invoke-WebRequest a lot
New-Item -ItemType Directory -Force -Path $Target | Out-Null
Set-Location $Target

function Get-RecordFile([string]$Name) {
  $url = "$ZENODO_URL/api/records/$RecordId/files/$Name/content"
  for ($i = 1; $i -le 5; $i++) {
    try {
      Invoke-WebRequest -Uri $url -OutFile "$Name.part" -UseBasicParsing -UserAgent "transitous-archive-download_all.ps1" -ErrorAction Stop
      Move-Item -Force "$Name.part" $Name
      return $true
    } catch { Start-Sleep -Seconds (10 * $i) }
  }
  return $false
}
function Test-Sum([string]$Name, [string]$Hash) {
  (Test-Path -LiteralPath $Name) -and ((Get-FileHash -Algorithm SHA256 -LiteralPath $Name).Hash.ToLower() -eq $Hash)
}

if (-not (Get-RecordFile "sha256sums.txt")) { Write-Output "Could not download sha256sums.txt for record $RecordId."; exit 1 }
$failed = 0
foreach ($line in Get-Content "sha256sums.txt") {
  $parts = $line -split "\s+", 2
  if ($parts.Count -lt 2) { continue }
  $hash = $parts[0]; $name = $parts[1]
  if (Test-Sum $name $hash) { Write-Output "ok (already here) $name"; continue }
  for ($try = 1; $try -le 2; $try++) {
    [void](Get-RecordFile $name)
    if (Test-Sum $name $hash) { break }
  }
  if (Test-Sum $name $hash) { Write-Output "ok $name" } else { Write-Output "FAILED $name"; $failed++ }
}
if ($failed -gt 0) { Write-Output "$failed file(s) failed verification."; exit 1 }
Write-Output "All files downloaded and verified in $(Get-Location)."
