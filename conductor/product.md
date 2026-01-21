# Initial Concept
The goal is to build an automated archival system for [Transitous](https://transitous.org/) GTFS data. This system will create regular snapshots of the global GTFS dataset and publish them to Zenodo, creating a permanent, citable historical record for researchers.

# Product Definition

## Vision
To create a permanent historical archive of global public transit schedules for research purposes. By automating the preservation of ephemeral GTFS data, we enable longitudinal accessibility research and ensure that transit data remains accessible for historical context, regardless of original feed expiration or replacement. We preserve the entire Transitous catalog while maintaining the original license metadata for attribution.

## Target Audience
*   **Academic Researchers:** Conducting historical accessibility analysis (e.g., changes in transit frequency over years).
*   **Open Data Archivists:** Preserving digital heritage and ensuring long-term data availability.

## Core Features
### 1. Automated Mirroring (The "Snapshot")
*   **Goal:** Create a complete, time-stamped replica of the `https://api.transitous.org/gtfs/` directory.
*   **Mechanism:** Discover all available feeds directly from the directory listing and cross-reference with metadata to ensure 100% coverage.
*   **Constraint:** Must operate within the ~14GB disk limit of standard GitHub Actions runners.
*   **Strategy:** Download all feeds to local storage, then create a single zip archive. The GitHub Actions disk cleanup hack provides ~55GB of available space, sufficient for all current feeds.

### 2. License Compliance
*   **Goal:** Reference data providers' license terms.
*   **Mechanism:** Parse the Transitous `license.json`.
*   **Action:** Make sure to bundle the original `license.json` in every snapshot as it contains links to the original license terms.
*   **Attribution:** Include the original `license.json` in every snapshot.

### 3. Zenodo Integration
*   **Goal:** Permanent hosting and citation.
*   **Mechanism:** Upload the final snapshot to a Zenodo Dataset via API.
*   **Metadata:** Auto-update versioning and publication details. Uses ISO-8601 date versioning (YYYY-MM-DD) for consistent snapshots.

### 4. Zero-Maintenance Automation
*   **Goal:** Set-and-forget operation.
*   **Mechanism:** Scheduled GitHub Actions (Cron) to run weekly/monthly.
*   **Reliability:** Automatic retries and failure notifications.

### 5. Data Integrity & Standards
*   **Goal:** Ensure data is verifiable and machine-readable (FAIR principles).
*   **Checksums:** Calculate and store SHA-256 fingerprints for every individual feed.
*   **Packaging:** Adhere to the [Frictionless Data Package](https://specs.frictionlessdata.io/data-package/) standard.
*   **Discovery:** Provide a rich `catalog.csv` index (including original source `Last-Modified` timestamps) alongside a `datapackage.json` descriptor for automated integration.
