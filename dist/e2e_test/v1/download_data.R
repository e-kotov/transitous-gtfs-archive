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
  
  for (i in 1:nrow(filtered)) {
    filename <- filtered$archive_filename[i]
    if (is.na(filename)) next
    
    url <- sprintf("https://zenodo.org/records/%s/files/%s?download=1", record_id, filename)
    dest <- file.path("transitous_feeds", filename)
    
    cat(sprintf("Downloading %s...\n", filename))
    download.file(url, dest, mode = "wb", quiet = TRUE)
  }
}
