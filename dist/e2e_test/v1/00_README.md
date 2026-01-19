# Transitous GTFS Archive

**Snapshot Date:** 2026-01-19
**Total Feeds:** 718

## About This Dataset
This is a snapshot of GTFS (General Transit Feed Specification) data from [Transitous](https://transitous.org/). 
It contains public transit schedule data from multiple transit agencies worldwide, filtered to include only feeds with open licenses that permit redistribution.

## Files
- `00_README.md`: This file.
- `01_catalog.json`: Index of all feeds with metadata (Country, Region, Agency).
- `download_data.py`: Helper script to filter and download feeds from this archive (Python).
- `download_data.sh`: Helper script (Bash/Linux/macOS).
- `download_data.ps1`: Helper script (Windows PowerShell).
- `download_data.R`: Helper script (R).
- `license.json`: Detailed license information for each feed.
- `*.zip`: Individual GTFS feeds.

## Usage
### Easiest Way to Filter Data
You can use the included scripts to filter and download specific feeds.
See script headers for detailed usage.

This dataset is automatically generated and published for research purposes, enabling longitudinal accessibility analysis of public transit systems.