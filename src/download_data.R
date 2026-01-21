#!/usr/bin/env Rscript
# Transitous GTFS Archive Downloader (R)
# usage: Rscript download_data.R --country DE --record_id 12345

args <- commandArgs(trailingOnly = TRUE)

# Parse arguments manually or use optparse if available (trying to stay dependency-free-ish)
get_arg <- function(name) {
  idx <- which(args == name)
  if (length(idx) > 0 && idx < length(args)) return(args[idx + 1])
  return(NULL)
}

country <- get_arg("--country")
region <- get_arg("--region")
record_id <- get_arg("--record_id")
sandbox <- "--sandbox" %in% args

if (!file.exists("01_catalog.json")) {
  stop("01_catalog.json not found.")
}

library(jsonlite)
catalog <- fromJSON("01_catalog.json")

# Filter
filtered <- catalog
if (!is.null(country)) {
  filtered <- filtered[filtered$country_code == country & !is.na(filtered$country_code), ]
}
if (!is.null(region)) {
  filtered <- filtered[grepl(region, filtered$region_name, ignore.case=TRUE), ]
}

cat(sprintf("Found %d feeds.\n", nrow(filtered)))

if (is.null(record_id)) {
  print(filtered[, c("name", "country_code", "archive_filename")])
  cat("\nTo download, provide --record_id <ID>\n")
} else {
  dir.create("transitous_feeds", showWarnings = FALSE)
  
  base_url <- if (sandbox) "https://sandbox.zenodo.org" else "https://zenodo.org"
  
  for (i in 1:nrow(filtered)) {
    filename <- filtered$archive_filename[i]
    shard <- filtered$shard_file[i]
    if (is.na(filename)) next
    
    dest <- file.path("transitous_feeds", filename)
    if (file.exists(dest)) {
      cat(sprintf("Skipping %s (exists)\n", filename))
      next
    }

    if (!is.na(shard) && !is.null(record_id)) {
      if (!file.exists(shard)) {
        url <- sprintf("%s/records/%s/files/%s?download=1", base_url, record_id, shard)
        cat(sprintf("📥 Downloading shard %s from Zenodo...\n", shard))
        download.file(url, shard, mode = "wb", quiet = TRUE)
      }
      
      if (file.exists(shard)) {
        cat(sprintf("📂 Extracting %s from %s...\n", filename, shard))
        unzip(shard, files = filename, exdir = "transitous_feeds", junkpaths = TRUE)
      }
    } else {
      # Fallback to source
      cat(sprintf("🌐 Downloading %s from source...\n", filename))
      download.file(filtered$url[i], dest, mode = "wb", quiet = TRUE)
    }
  }
}
