# Product Guidelines

## Communication Style
*   **Tone:** Balanced - Precise and rigorous enough for academic citation, but accessible and transparent for open-source contributors.
*   **Perspective:** Helpful and authoritative. Explain *why* a decision was made (e.g., zip chunking) alongside *how* it works.

## Documentation Priorities
### 1. Data Dictionary & Schema
*   **Audience:** Researchers & Archivists.
*   **Content:**
    *   Clear mapping of the archived folder structure.
    *   Explanation of `license.json` fields and their implications for reuse.
    *   Definition of the "snapshot" concept (completeness, timestamping).
    *   **Versioning:** Snapshots use ISO-8601 date versioning (YYYY-MM-DD) for consistency and precise citation.

### 2. Operational Runbooks
*   **Audience:** Maintainers & Contributors.
*   **Content:**
    *   **Recovery:** Steps to handle failed GitHub Action runs.
    *   **Credential Management:** Secure handling of Zenodo tokens.
    *   **Resource Management:** Monitoring GitHub Actions disk usage (~14GB limit).

## Design Principles
*   **Transparency:** All exclusion logic (e.g., filtered feeds) must be logged.
*   **Reproducibility:** The archive process should be deterministic where possible.
*   **Frugality:** Optimize for storage and compute limits.
