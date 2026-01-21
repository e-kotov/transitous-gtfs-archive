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
    [switch]$List,
    [switch]$Sandbox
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

$BaseUrl = if ($Sandbox) { "https://sandbox.zenodo.org" } else { "https://zenodo.org" }

# Load assembly for zip extraction
Add-Type -AssemblyName System.IO.Compression.FileSystem

foreach ($feed in $feeds) {
    if (-not $feed.archive_filename) { continue }
    
    $shard = $feed.shard_file
    $dest = Join-Path "transitous_feeds" $feed.archive_filename
    
    if (Test-Path $dest) {
        Write-Host "Skipping $($feed.archive_filename) (exists)"
        continue
    }

    if ($shard -and $RecordId) {
        if (-not (Test-Path $shard)) {
            $url = "$BaseUrl/records/$RecordId/files/$shard?download=1"
            Write-Host "📥 Downloading shard $shard from Zenodo..."
            Invoke-WebRequest -Uri $url -OutFile $shard
        }

        if (Test-Path $shard) {
            Write-Host "📂 Extracting $($feed.archive_filename) from $shard..."
            $zip = [System.IO.Compression.ZipFile]::OpenRead((Resolve-Path $shard).Path)
            $entry = $zip.GetEntry($feed.archive_filename)
            if ($entry) {
                [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, (Resolve-Path $dest -ErrorAction SilentlyContinue).Path ?? $dest, $true)
            } else {
                Write-Error "Could not find $($feed.archive_filename) in $shard"
            }
            $zip.Dispose()
        }
    } else {
        # Fallback to source URL if no shard or record ID
        Write-Host "🌐 Downloading $($feed.archive_filename) from source..."
        Invoke-WebRequest -Uri $feed.url -OutFile $dest
    }
}
