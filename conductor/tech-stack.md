# Technology Stack

## Core Language
*   **Python:** Primary scripting language for logic and Zenodo integration.

## Libraries & Tools
*   **requests:** For HTTP interactions with Transitous and Zenodo APIs.
*   **tqdm:** For progress bars during large file operations.
*   **PyYAML:** For parsing external metadata configuration.
*   **zen:** Python library for Zenodo API interactions and deposition management (versioning support).
*   **beautifulsoup4:** For robust HTML parsing of directory listings.

## Environment & Build
*   **uv:** Fast Python package manager for dependency resolution and virtual environments.

## Metadata Standards
*   **Frictionless Data Package (v2.0):** Standard for containerizing data and metadata.
*   **SHA-256:** Cryptographic hashing for feed integrity and fixity.

## Infrastructure
*   **GitHub Actions:** Automation runner (Cron schedule).
*   **Zenodo:** Archival storage provider with DOI versioning.
