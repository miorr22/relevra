# Relevra project updates

This log records the changes included in the project and their verification status.

## 13 December 2026 — Sign-up and account persistence

- Added a storage check to the Render build. If the account database directory has no mounted disk, registration shows a temporary unavailability message.
- Verified sign-up, sign-out and sign-in through the API locally, including sign-in after starting a new app instance with the same SQLite database.
- Prepared the GitHub project documentation and Render deployment configuration. The existing live deployment and demo URL still need verification.

## 26 November 2026 — V2 80:20 deployment build and navigation

- Packaged the Docker deployment build with its fitted model, compiled interface and aggregate evaluation results.
- Prepared the navigation patch included in this repository's frontend build.
- Recorded the V2 comparison across the keyword baseline and three hybrid classifiers. See the [evaluation summary](../docs/evaluation.md).
