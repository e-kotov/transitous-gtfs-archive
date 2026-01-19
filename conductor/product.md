# Initial Concept
The goal is to build an automated archival system for [Transitous](https://transitous.org/) GTFS data. This system will create regular snapshots of the global GTFS dataset and publish them to Zenodo, creating a permanent, citable historical record for researchers.

# Product Definition

## Vision
To create a permanent historical archive of global public transit schedules for research purposes. By automating the preservation of ephemeral GTFS data, we enable longitudinal accessibility research and ensure open data remains accessible even after source feeds expire or replaced or paywalled by companies that also collect and archive such data.

## Target Audience
*   **Academic Researchers:** Conducting historical accessibility analysis (e.g., changes in transit frequency over years).
*   **Open Data Archivists:** Preserving digital heritage and ensuring long-term data availability.

## Core Features
### 1. Automated Mirroring (The "Snapshot")
*   **Goal:** Create a complete, time-stamped replica of the `https://api.transitous.org/gtfs/` directory.
*   **Mechanism:** Efficiently download all valid GTFS feeds.
*   **Constraint:** Must operate within the ~14GB disk limit of standard GitHub Actions runners.
*   **Strategy:** "Stream-and-Delete" (Download -> Zip -> Delete) or efficient `wget` mirroring. *Implementation detail to be validated via research.* It probably makes no sense to put all files into a single zip file.

### 2. License Compliance
*   **Goal:** Reference data providers' license terms.
*   **Mechanism:** Parse the Transitous `license.json`.
*   **Action:** Make sure to bundle the original `license.json` in every snapshot as it contains links to the original license terms.
*   **Attribution:** Include the original `license.json` in every snapshot.

### 3. Zenodo Integration
*   **Goal:** Permanent hosting and citation.
*   **Mechanism:** Upload the final snapshot to a Zenodo Dataset via API.
*   **Metadata:** Auto-update versioning and publication details.

### 4. Zero-Maintenance Automation
*   **Goal:** Set-and-forget operation.
*   **Mechanism:** Scheduled GitHub Actions (Cron) to run weekly/monthly.
*   **Reliability:** Automatic retries and failure notifications.
