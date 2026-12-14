# Streaming Platform v2 (in development)

This document describes the NEW project under `v2/` on the
`redesign/v2` branch. The current v1 application remains unchanged.

**Nothing needs to be downloaded manually right now.** The experimental Gift
Builder can download and stage pinned Jellyfin and FFmpeg archives. Binaries
are not committed to this repository. Native startup, direct-stream decoding and authenticated shutdown passed on all three platforms in run 48963717067. The project is not ready for gift recipients.

Technical decisions, storage risks and developer test commands are documented
in [docs/v2/ARCHITECTURE.md](docs/v2/ARCHITECTURE.md).

The experimental Gift Builder can retrieve official Windows/macOS Jellyfin and
matching Jellyfin-FFmpeg builds, validate the downloads and prepare both
system-specific runtimes on the external drive. No Sonarr/Radarr/Prowlarr/
qBittorrent installation is planned for v2.

## Gift Builder (experimental)

See [Gift Builder documentation](docs/v2/GIFT-BUILDER.md). All six archives are now pinned for verified staging. Native extraction and startup have passed in CI.

## Experimental graphical packages

The **V2 experimental launcher packages** workflow builds a standalone Windows executable and separate Intel/Apple Silicon macOS apps with Python and Tcl/Tk included. Artifacts are experimental, not releases; the packaged binary self-test checks native architecture, Tcl loading and machine identity, not interactive GUI behavior or playback. The graphical app now integrates Gift Builder: select a dedicated empty test folder and press Prepara cartella. The current native target is downloaded from official pinned upstream URLs, verified and staged without installing Python. The package build also exercises preparation, account creation, shutdown and restart through the frozen executable in a disposable CI folder. This requires network access during initial preparation; subsequent local playback does not require downloading runtimes again. Runtime binaries are not redistributed in the launcher ZIP. macOS bundles contain symbolic links: extract to APFS for now, not exFAT. The app is not notarized. Choose a prepared disposable test folder on the external disk; no valuable data. Profiles remain per device, and media path relocation and physical SQLite durability are not yet verified.

The first integrated packaged lifecycle succeeded on Windows in run 48964532078; both macOS packaged checks failed, while all native smoke and foundation tests passed. Exact failure cause was not available via the job API. The next build records the frozen application's stage markers and traceback in separate diagnostics outside the disposable runtime folder, even on failure. No TLS verification or safety checks are disabled.

## HTTPS trust in the standalone launcher

The first real Apple Silicon test reported `CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate` during preparation despite passing hosted CI. The frozen launcher now ships certifi 2026.11.20 (Mozilla public CA roots, MPL-2.0) and passes its CA file explicitly to a verified SSL context. Developer Python continues to use its normal trust configuration. The frozen self-test runs with intentionally missing system CA files; the full packaged integration still performs real verified downloads. Hostname checks and pinned archive SHA-256 checks remain mandatory. No insecure fallback is allowed. Networks intercepting TLS with private CA roots may still require separate diagnosis. Existing partially prepared test folders can be retried; valid staged components are reused.

### Native macOS trust (TLS-native-1)

The Apple Silicon recipient reported the same certificate verification failure after the certifi revision passed CI. This does not identify the failing certificate chain or prove TLS interception. Frozen macOS now uses truststore 0.10.5 (MIT) with the native Security framework via an explicit client SSL context. Windows retains certifi and source commands retain Python defaults. No global SSL patch, unverified context, custom CA import or insecure retry is used. The GUI visibly identifies TLS-native-1; certificate failure messages identify component, origin host and selected trust backend. Native trust initialization and fail-closed behavior are unit tested, and the packaged lifecycle must perform the real downloads. Actual recipient network trust remains a manual verification gate.

### Library refresh (Library-1)

The first real Apple Silicon manual test confirmed that the native TLS launcher could prepare and open Jellyfin, and that a manually scanned MP4 became visible. The launcher now offers Aggiorna libreria while its authenticated server session is running. It submits POST /Library/Refresh on loopback using the existing administrator token, keeps the GUI responsive, and reports acceptance rather than claiming the scan completed. Scan errors leave the managed server stoppable. The frozen integration creates a synthetic MP4, calls the same session refresh action, waits for indexing, verifies direct-stream bytes and decodes the received video/audio. Existing prepared folders are unchanged. Realtime monitoring remains disabled; physical browser playback, offline restart, cross-device state and disk integrity still require manual validation.

### Web-Library-1

User confirmed the launcher refresh works and requested the action inside Jellyfin. A versioned copy of the bundled web client is created under System/Web/<target>; the original runtime web directory remains unchanged. Jellyfin's documented --webdir option serves this copy. The local homepage action uses the Jellyfin v12.4 window.ApiClient session, checks administrator privileges, and sends POST /Library/Refresh only to the same loopback origin. No launcher token is exposed to the browser. The original launcher button remains available. Frozen CI checks that the patched index, JS and CSS are actually served, then verifies indexing and streaming through the launcher API; visibility and browser interaction still need manual verification. A separate web copy needs additional space and versioned copies are not automatically deleted.

### Portable-1: prepare all native runtimes

The graphical Gift Builder now offers native-only preparation or Prepara Windows e Mac, which stages the six pinned Jellyfin/FFmpeg archives for Windows x64, macOS Intel and Apple Silicon on the selected disk. Preparation requires 8 GiB free for all targets (4 GiB for one); verified existing runtime receipts are reused, unknown nonempty runtimes are refused. Each target is checked separately and progress is shown as component n/6. The Apple Silicon frozen integration exercises all-target staging followed by its own native lifecycle, web customization and synthetic direct stream; it does not execute foreign binaries. Windows and Intel retain native frozen checks. This is a staging milestone, not proof of moving a physical drive between systems. Launchers remain separate, macOS bundles should be extracted on APFS, profiles and watch progress are still per-device, and filesystem/drive-letter changes and native execution permissions must be tested on real hardware. No data migration is attempted.

### Portable-2: watch state export foundation

A manual authenticated export now reads the current administrator's Movie/Episode user data through Jellyfin 12.4 GET /Users/Me and GET /Items, with bounded pagination and duplicate/count checks. Snapshots are written as new JSON files under Data/Preferences/WatchHistory; no passwords, tokens, database files or absolute media paths are stored. Each item contains its relative media path, file size, runtime, position, played flag, play count and last played date. The relative path and size are only candidates for future matching, not content identity. Virtual/nonlocal/unsupported items are skipped and counted. Snapshots are not a transaction across live Jellyfin changes; stop playback and finish scans before exporting. A future explicit import needs user mapping, content verification, conflict handling and real two-device tests. This commit performs no import or automatic account matching. Frozen CI marks its synthetic disposable movie played and checks it is present in the exported snapshot. Physical disk crash durability is not established.
