# Streaming Platform — Easy Start

Streaming Platform is a portable local media player for videos you own or are authorized to use.

## Start here

**Windows:** double-click `Start-Windows.bat`.  
**macOS:** double-click `Start-macOS.command` (on first launch macOS may require right-click → Open).  
**Linux:** run `sh scripts/Start-Linux.sh`.

The guided welcome screen asks:
1. Which computer you use (Windows/macOS, automatically suggested).
2. Whether this is your first time. If yes, optional Python dependencies are installed to the drive. A successful setup is recorded; later runs skip it.
3. Whether you would like a short tutorial.
4. Where you want to watch: PC, TV via HDMI fullscreen, or Smart TV over your home network.

Put your local videos into `Movies/` or `TV-Shows/`. Keep the running app open while watching.

### Prerequisite

**Python 3.9+ must already be installed**. For a gift that works on a computer without Python, provide a separately packaged Windows `.exe` or macOS `.app` rather than these source launchers. An HTML file cannot launch native programs on both operating systems.

### Internet and updates

First-time optional dependencies need Internet access. The welcome screen also checks for newer GitHub tags (only with Internet); if a newer version is available, it asks before updating. An update protects your `Movies/`, `TV-Shows/`, `online.json`, and `_runtime/` data. A tag must have the same version as `scripts/version.txt`, e.g. `v1.1.0` and `1.1.0`.

The old v1 launcher cannot install this folder restructuring by itself: install the first guided release once manually. Future releases can be updated by the new updater.

### Technical files

Internal scripts, the web interface, package requirements, and the updater are in `scripts/`.

### TV options

- **HDMI:** connect the laptop to the TV and select its HDMI input; choose the HDMI fullscreen option in the wizard. Mirror the display if needed.
- **Local Wi-Fi:** choose the Smart TV option, then enter the displayed address on your TV browser. The PC must stay running and both devices must use the same network.

Never forward the media server port to the public Internet. The server has no authentication.
