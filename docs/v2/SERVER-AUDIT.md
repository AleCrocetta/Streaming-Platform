# Jellyfin Server archive audit — experimental

Version 12.4 portable server archives are listed in `v2/server-candidates.json` for Windows x64, macOS Intel x64, and macOS Apple Silicon ARM64. The filenames and sizes correspond to the official Jellyfin server archive repository.

The candidate list remains separate from the canonical installation manifest. The three JSON/log pairs from [successful audit run 48811347532](https://github.com/AleCrocetta/Streaming-Platform/actions/runs/48811347532) were reviewed against candidate metadata and matching log digests. All six component/target pairs are now pinned in `v2/artifacts.json` for experimental staging.

On changes to the candidate list or audit implementation, GitHub Actions runs `Audit official Jellyfin server archives`. The job downloads each archive over HTTPS directly from the official Amsterdam mirror `ams1.mirror.jellyfin.org`, verifies final origin and exact byte count, checks archive metadata for a Jellyfin server executable, and computes SHA-256. It produces a target-specific `jellyfin-audit-<target>.json` and log as build artifacts and lists the hashes in the GitHub Actions job summary.

Because the server archive SHA is calculated during the audit rather than independently supplied by the publisher, the hash acts as a **reproducibility pin**; it is not an independent digital signature or proof of supply-chain provenance. The initial pins were added by deliberate review; future version changes require the same review. Archive extraction compatibility and real startup still need testing on Windows and macOS.

The audit deliberately never executes downloaded files, never updates the user drive, and never modifies `main`. User tests are not required yet.

Sources:
- https://jellyfin.org/docs/general/installation/advanced/manual/
- https://ams1.mirror.jellyfin.org/main/files/server/windows/latest-stable/amd64/
- https://ams1.mirror.jellyfin.org/main/files/server/macos/latest-stable/amd64/
- https://ams1.mirror.jellyfin.org/main/files/server/macos/latest-stable/arm64/

The direct mirror is used to isolate potential redirect or repository routing failures. All three filenames and sizes were checked against its public index. The versioned filenames and exact byte limits remain mandatory; if the latest-stable index changes, the audit must fail rather than silently select another version. Logs report the requested URL, final response URL, downloaded byte count and archive inspection stage. This is a diagnostic change, not proof that the previous failures were caused by redirects.
