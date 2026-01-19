<#
.SYNOPSIS
Transitous GTFS Archive Downloader (PowerShell)

.DESCRIPTION
Downloads GTFS feeds from Zenodo archive using 01_catalog.json.

.EXAMPLE
.\download_data.ps1 -Country DE -RecordId 12345
#>

param (
    [string]$Country,
    [string]$Region,
    [string]$RecordId,
    [switch]$List
)

$CatalogFile = "01_catalog.json"

if (-not (Test-Path $CatalogFile)) {
    Write-Error "$CatalogFile not found."
    exit 1
}

$feeds = Get-Content $CatalogFile | ConvertFrom-Json

if ($Country) {
    $feeds = $feeds | Where-Object { $_.country_code -eq $Country }
}
if ($Region) {
    $feeds = $feeds | Where-Object { $_.region_name -match $Region }
}

Write-Host "Found $($feeds.Count) feeds."

if ($List -or -not $RecordId) {
    $feeds | Select-Object name, country_code, archive_filename | Format-Table
    if (-not $RecordId) {
        Write-Warning "No -RecordId provided. Use -RecordId <ID> to download."
    }
    exit
}

New-Item -ItemType Directory -Force -Path "transitous_feeds" | Out-Null

foreach ($feed in $feeds) {
    if (-not $feed.archive_filename) { continue }
    $url = "https://zenodo.org/records/$RecordId/files/$($feed.archive_filename)?download=1"
    $dest = Join-Path "transitous_feeds" $feed.archive_filename
    
    Write-Host "Downloading $($feed.archive_filename)..."
    Invoke-WebRequest -Uri $url -OutFile $dest
}
