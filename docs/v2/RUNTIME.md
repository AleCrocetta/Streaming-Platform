# Jellyfin runtime lifecycle (experimental)

The module `v2/runtime.py` is the foundation of the future one-click launcher.

- Finds one staged Jellyfin executable for a selected platform; requires a matching Gift Builder receipt.
- Creates a per-device profile on the external drive, with Jellyfin data, config, cache and logs kept there.
- Uses Jellyfin's command-line options `--datadir`, `--configdir`, `--cachedir` and `--logdir`.
- Probes the local port 8096, refuses to start over an already running Jellyfin, starts a managed process and stops only the process it created.
- Offline unit tests use mocks. The native smoke workflow separately stages both pinned components, verifies FFmpeg and FFprobe can execute, and exercises managed Jellyfin startup, its HTTP health endpoint and shutdown on Windows x64, macOS Intel and Apple Silicon. Passing native CI runs are required before claiming real startup.

Still needed: successful native smoke results, first-run account creation, media libraries, FFmpeg configuration, port collision handling, database durability tests, signed macOS packaging, GUI, and actual playback verification.

Official server path documentation: https://jellyfin.org/docs/general/administration/configuration/

The native smoke workflow uses a fresh disposable runner directory with spaces in its path. It does not configure media libraries, exercise playback, or prove exFAT durability. Run it from GitHub Actions under **V2 native Jellyfin smoke**.
