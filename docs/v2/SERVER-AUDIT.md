# Jellyfin Server archive audit — experimental

Version 12.4 portable server archives are listed in `v2/server-candidates.json` for Windows x64, macOS Intel x64, and macOS Apple Silicon ARM64. The filenames and sizes correspond to the official Jellyfin server archive repository.

These are **candidates**, not trusted installation pins. `v2/artifacts.json` intentionally contains only the reviewed FFmpeg packages.

On changes to the candidate list or audit implementation, GitHub Actions runs `Audit official Jellyfin server archives`. The job downloads each archive over HTTPS from `repo.jellyfin.org`, verifies final origin and exact byte count, checks archive metadata for a Jellyfin server executable, and computes SHA-256. It produces `jellyfin-server-artifacts.review.json` as a build artifact and lists the hashes in the GitHub Actions job summary.

Because the server archive SHA is calculated during the audit rather than independently supplied by the publisher, the hash acts as a **reproducibility pin**; it is not an independent digital signature or proof of supply-chain provenance. Before enabling automatic installation, the candidate JSON must be reviewed and copied into the canonical manifest by a deliberate code change. Archive extraction compatibility and real startup still need testing on Windows and macOS.

The audit deliberately never executes downloaded files, never updates the user drive, and never modifies `main`. User tests are not required yet.

Sources:
- https://jellyfin.org/docs/general/installation/advanced/manual/
- https://repo.jellyfin.org/main/files/server/windows/stable/v12.4/amd64/
- https://repo.jellyfin.org/main/files/server/macos/stable/v12.4/amd64/
- https://repo.jellyfin.org/main/files/server/macos/stable/v12.4/arm64/
