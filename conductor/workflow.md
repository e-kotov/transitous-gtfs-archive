# Workflow

## Branching Strategy
*   **Feature Branch Workflow:**
    *   **Main Branch:** `main` (Production-ready code).
    *   **Feature Branches:** `feature/description` or `fix/issue-id`.
    *   **Process:**
        1.  Create a branch from `main`: `git checkout -b feature/new-feature`
        2.  Commit changes using Conventional Commits.
        3.  Push to origin and open a Pull Request (PR).
        4.  Review and merge into `main`.

## Pull Request Process
1.  **CI Checks:** All tests and linters (Black/Flake8) must pass.
2.  **Review:** At least one approval required (if team-based) or self-review (if solo).
3.  **Merge:** Squash and merge to keep the history clean.
