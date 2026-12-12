# Jellyfin runtime lifecycle (experimental)

The module `v2/runtime.py` is the foundation of the future one-click launcher.

- Finds one staged Jellyfin executable for a selected platform; requires a matching Gift Builder receipt.
- Creates a per-device profile on the external drive, with Jellyfin data, config, cache and logs kept there.
- Uses Jellyfin's command-line options `--datadir`, `--configdir`, `--cachedir`, `--logdir` and `--ffmpeg`. The encoder is resolved from the staged native FFmpeg bundle on every launch; no system PATH fallback is allowed. FFprobe must be beside FFmpeg.
- Probes the local port 8096, refuses to start over an already running Jellyfin, starts a managed process and stops only the process it created.
- Offline unit tests use mocks. The native smoke workflow separately stages both pinned components, verifies FFmpeg and FFprobe can execute, and exercises managed Jellyfin startup, its HTTP health endpoint and shutdown on Windows x64, macOS Intel and Apple Silicon. Passing native CI runs are required before claiming real startup.

Native startup with bundled FFmpeg passed on all three platforms in [run 48816391394](https://github.com/AleCrocetta/Streaming-Platform/actions/runs/48816391394). The next smoke revision exercises first-run account creation, Film/Serie TV registration and a restart with the same profile. This is CI-only: the password is randomly generated in memory, and existing profiles are not configured. Pending: successful setup smoke results, recipient setup UX, port collision handling, drive relocation, physical database durability tests, signed macOS packaging, GUI and playback.

Official server path documentation: https://jellyfin.org/docs/general/administration/configuration/

The native smoke workflow uses a fresh disposable runner directory with spaces in its path. It configures two empty media libraries on the disposable profile; it does not exercise playback or prove exFAT durability. Run it from GitHub Actions under **V2 native Jellyfin smoke**.

The initial smoke run succeeded on Windows but both macOS runners failed with `Failed to find valid ffmpeg`. Windows had used a PATH-resolved encoder instead of proving portable FFmpeg use. The revised smoke requires the full core startup log, explicit portable encoder path in the log, and HTTP health before declaring success.

The first setup smoke (run 48818880920) created the initial administrator and successfully authenticated on Windows and macOS Intel, but the next protected request was challenged. Jellyfin 12.4 reads `Token` from the `Authorization: MediaBrowser ...` header; `X-Emby-Token` is conditional on legacy authorization. The setup client now uses the canonical header, without enabling legacy authorization. The server locale is `it`, matching the upstream Italian resource; country remains `IT`. Native CI must verify the fix.

Setup and restart passed on Windows and macOS Intel in [run 48833107486](https://github.com/AleCrocetta/Streaming-Platform/actions/runs/48833107486); Apple Silicon was still queued at the time of this change. The next revision adds a three-second synthetic MP4 generated with bundled FFmpeg, a library scan, authenticated static video streaming, SHA-256 comparison and software decoding of received video/audio. This proves direct delivery only if native CI passes; browser playback, transcoding and physical external-drive durability remain separate tests.
