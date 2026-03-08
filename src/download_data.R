#!/usr/bin/env Rscript
# Transitous GTFS Archive Downloader (R)
# usage: Rscript download_data.R --country DE --record-id <zenodo_id>

args <- commandArgs(trailingOnly = TRUE)

# Simple argument parser
get_arg <- function(flag) {
  idx <- which(args == flag)
  if (length(idx) > 0 && idx < length(args)) return(args[idx + 1])
  return(NULL)
}

# Increase timeout for large shard downloads (default is often too low)
options(timeout = 600)

country_filter <- get_arg("--country")
region_filter <- get_arg("--region")
record_id <- get_arg("--record-id")
sandbox <- "--sandbox" %in% args
list_only <- "--list" %in% args

catalog_file <- "02_catalog.csv"

if (!file.exists(catalog_file)) {
  stop(paste("❌", catalog_file, "not found. Please download it from Zenodo first."))
}

# Load CSV catalog
catalog <- read.csv(catalog_file, stringsAsFactors = FALSE)

# Filter logic
filtered <- catalog

if (!is.null(country_filter)) {
  # If 2-letter code, match country_code exactly
  if (nchar(country_filter) == 2) {
    mask <- toupper(filtered$country_code) == toupper(country_filter)
  } else {
    # Otherwise partial match on country name
    mask <- grepl(country_filter, filtered$country_name, ignore.case = TRUE)
  }
  filtered <- filtered[mask & !is.na(mask), ]
}

if (!is.null(region_filter)) {
  # Match by feed_name (partial)
  mask <- grepl(region_filter, filtered$feed_name, ignore.case = TRUE)
  filtered <- filtered[mask & !is.na(mask), ]
}

cat(sprintf("🔍 Found %d feeds matching criteria.\n", nrow(filtered)))

if (nrow(filtered) == 0) {
  quit(save = "no")
}

if (list_only || is.null(record_id)) {
  # Display relevant columns
  print(filtered[, c("feed_name", "country_code", "archive_filename")])
  
  if (is.null(record_id)) {
    cat("\n💡 To download these feeds, provide --record-id <ID>\n")
  }
  quit(save = "no")
}

# Download logic
output_dir <- "transitous_feeds"
if (!dir.exists(output_dir)) {
  dir.create(output_dir, showWarnings = FALSE)
}

base_url <- if (sandbox) "https://sandbox.zenodo.org" else "https://zenodo.org"

# Track downloaded shards to avoid re-downloading
downloaded_shards <- character(0)

for (i in 1:nrow(filtered)) {
  filename <- filtered$archive_filename[i]
  shard <- filtered$shard_file[i]
  source_url <- filtered$source_url[i]
  
  if (is.na(filename) || filename == "") next
  
  dest <- file.path(output_dir, filename)
  if (file.exists(dest)) {
    cat(sprintf("Skipping %s (already exists in %s)\n", filename, output_dir))
    next
  }

  if (!is.null(record_id) && !is.na(shard) && shard != "") {
    # 1. Remote download from Zenodo
    if (!file.exists(shard)) {
      url <- sprintf("%s/records/%s/files/%s?download=1", base_url, record_id, shard)
      cat(sprintf("📥 Downloading shard %s from Zenodo...\n", shard))
      tryCatch({
        download.file(url, shard, mode = "wb", quiet = TRUE)
        downloaded_shards <- c(downloaded_shards, shard)
      }, error = function(e) {
        cat(sprintf("❌ Failed to download shard %s: %s\n", shard, e$message))
      })
    }
    
    # 2. Extract specific feed from shard
    if (file.exists(shard)) {
      cat(sprintf("📂 Extracting %s from %s...\n", filename, shard))
      tryCatch({
        unzip(shard, files = filename, exdir = output_dir, junkpaths = TRUE)
      }, error = function(e) {
        cat(sprintf("❌ Error extracting %s: %s\n", filename, e$message))
      })
    }
  } else if (!is.na(source_url) && source_url != "") {
    # Fallback to source
    cat(sprintf("🌐 Downloading %s from original source...\n", filename))
    tryCatch({
      download.file(source_url, dest, mode = "wb", quiet = TRUE)
    }, error = function(e) {
      cat(sprintf("❌ Error downloading %s from source: %s\n", filename, e$message))
    })
  } else {
    cat(sprintf("⚠ No source URL or Record ID available for %s\n", filename))
  }
}

# Cleanup shards
if (length(downloaded_shards) > 0) {
  for (s in unique(downloaded_shards)) {
    if (file.exists(s)) {
      cat(sprintf("🧹 Cleaning up %s...\n", s))
      file.remove(s)
    }
  }
}

cat(sprintf("✅ Done! Feeds are in '%s/' directory.\n", output_dir))
