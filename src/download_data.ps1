<#
.SYNOPSIS
Transitous GTFS Archive Downloader (PowerShell)

.DESCRIPTION
Downloads GTFS feeds from Zenodo archive using '02_catalog.csv'.

.EXAMPLE
.\download_data.ps1 -Country DE -RecordId <zenodo_id>
#>

param (
    [Parameter(HelpMessage="Filter by Country Code (e.g. DE)")]
    [string]$Country,

    [Parameter(HelpMessage="Filter by Region/Feed Name (partial match)")]
    [string]$Region,

    [Parameter(HelpMessage="Zenodo Record ID for remote download")]
    [string]$RecordId,

    [switch]$List,
    [switch]$Sandbox,
    [string]$OutputDir = "transitous_feeds",
    [switch]$KeepShards
)

$CatalogFile = "02_catalog.csv"

if (-not (Test-Path $CatalogFile)) {
    Write-Error "❌ $CatalogFile not found. Please download it from Zenodo first."
    exit 1
}

# Import CSV catalog
$feeds = Import-Csv -Path $CatalogFile

# Filtering logic
if ($Country) {
    if ($Country.Length -eq 2) {
        $feeds = $feeds | Where-Object { $_.country_code -ieq $Country }
    } else {
        $feeds = $feeds | Where-Object { $_.country_name -ilike "*$Country*" }
    }
}
if ($Region) {
    $feeds = $feeds | Where-Object { $_.feed_name -ilike "*$Region*" }
}

if ($feeds.Count -eq 0) {
    Write-Host "No feeds found matching your criteria."
    exit
}

Write-Host "🔍 Found $($feeds.Count) feeds matching criteria."

if ($List -or -not $RecordId) {
    $feeds | Select-Object @{N="Name";E={$_.feed_name}}, @{N="CC";E={$_.country_code}}, @{N="File";E={$_.archive_filename}} | Format-Table
    
    if (-not $RecordId -and -not $List) {
        Write-Warning "💡 No -RecordId provided. Use -RecordId <ID> to download."
    }
    exit
}

# Download logic
if (-not (Test-Path $OutputDir)) {
    New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
}

$BaseUrl = if ($Sandbox) { "https://sandbox.zenodo.org" } else { "https://zenodo.org" }

# Track downloaded shards for cleanup
$downloadedShards = @()

foreach ($feed in $feeds) {
    $filename = $feed.archive_filename
    $shard = $feed.shard_file
    
    if (-not $filename) { continue }
    
    $dest = Join-Path $OutputDir $filename
    
    if (Test-Path $dest) {
        Write-Host "Skipping $filename (already exists in $OutputDir)"
        continue
    }

    if ($RecordId -and $shard) {
        # 1. Remote download from Zenodo
        if (-not (Test-Path $shard)) {
            $url = "$BaseUrl/records/$RecordId/files/$shard?download=1"
            Write-Host "📥 Downloading shard $shard from Zenodo..."
            try {
                Invoke-WebRequest -Uri $url -OutFile $shard -ErrorAction Stop
                if ($downloadedShards -notcontains $shard) { $downloadedShards += $shard }
            } catch {
                Write-Error "❌ Failed to download shard $shard: $($_.Exception.Message)"
                continue
            }
        }

        # 2. Extract specific feed from shard
        if (Test-Path $shard) {
            Write-Host "📂 Extracting $filename from $shard..."
            try {
                # Use .NET to extract specific file from ZIP
                Add-Type -AssemblyName System.IO.Compression.FileSystem
                $zip = [System.IO.Compression.ZipFile]::OpenRead((Resolve-Path $shard).Path)
                $entry = $zip.GetEntry($filename)
                
                if ($entry) {
                    $targetPath = Join-Path (Get-Location) $dest
                    [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $targetPath, $true)
                } else {
                    Write-Error "❌ Could not find $filename in $shard"
                }
                $zip.Dispose()
            } catch {
                Write-Error "❌ Error extracting $filename: $($_.Exception.Message)"
            }
        }
    } else {
        # Fallback to original source URL
        $sourceUrl = $feed.source_url
        if ($sourceUrl) {
            Write-Host "🌐 Downloading $filename from original source..."
            try {
                Invoke-WebRequest -Uri $sourceUrl -OutFile $dest -ErrorAction Stop
            } catch {
                Write-Error "❌ Error downloading $filename from source: $($_.Exception.Message)"
            }
        } else {
            Write-Warning "⚠ No source URL or Record ID available for $filename"
        }
    }
}

# Final cleanup of shards
if (-not $KeepShards) {
    foreach ($s in $downloadedShards) {
        if (Test-Path $s) {
            Write-Host "🧹 Cleaning up $s..."
            Remove-Item $s
        }
    }
}

Write-Host "✅ Done! Feeds are in '$OutputDir' directory."
