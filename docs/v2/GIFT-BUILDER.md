# Gift Builder v2 — experimental

The builder stages verified portable media components. It does NOT start Jellyfin, create accounts, or prove that playback works.

## Official component availability

- Pinned upstream Jellyfin-FFmpeg 8.1.3-2 archives: Windows x64, macOS Intel x64, macOS Apple Silicon ARM64.
- The SHA-256 digests and sizes were retrieved from the official jellyfin/jellyfin-ffmpeg v8.1.3-2 GitHub release asset metadata.
- Jellyfin Server 12.4 archives for all three targets are pinned using reviewed digests from [audit run 48811347532](https://github.com/AleCrocetta/Streaming-Platform/actions/runs/48811347532). These are reproducibility pins, not independent publisher signatures.
- Both components can now be staged by the default builder; real archive extraction, FFmpeg execution and Jellyfin startup still require native tests.
- Sonarr, Radarr, Prowlarr and qBittorrent are not part of v2.

## Developer test steps (Python 3.12)

Run tests: `python -m unittest discover -s tests -v`

Preview the complete artifact plan: `python -m v2.gift_builder --root /path/to/empty-test-folder`

Stage both pinned components for all targets (downloads files): `python -m v2.gift_builder --root /path/to/empty-test-folder --install`

Default execution is dry-run and writes nothing. Installation requires `--install`.
Add `--target windows-x64` (or `macos-x64`, `macos-arm64`, or `all`) to select platform.
New targets must be empty unless `--allow-nonempty` explicitly permits adding the layout to a nonempty directory. Existing data are never deleted.
Nonempty runtime directories are not overwritten. A matching receipt indicates the same version was staged previously, NOT that Jellyfin was tested.

## Safety and limitations

The builder validates HTTPS origin and redirects, pinned hash and byte count, path traversal, archives with non-file members, expanded archive size, and executable presence.
Some upstream archives may contain links or paths not handled by this conservative extraction policy. The builder will fail closed; this needs real archive tests.
Checksums do not replace signature validation, notarization, compatible packaging, executable permissions or real playback tests.
macOS and exFAT/SQLite portability remain unverified. Do not give this build to recipients as a finished application.
