STREAMING PLATFORM — PC & TV — VERSION 1
=========================================

REQUIREMENTS
------------
- Python 3.9+ installed on the PC, with pip for dependency setup.
- A browser; Chrome, Edge, or Firefox is recommended for fullscreen TV mode.
- Internet is required for downloading dependencies on first launch and checking GitHub tags. Local video playback works offline.
- An external drive connected to the PC. Smart TVs do not execute the launch scripts.

QUICK START
-----------
1. Extract the project to the external drive.
2. Copy .mp4 or .webm video files into Movies/ and TV-Shows/.
3. Run a launcher:
   Windows: double-click Start-Windows.bat
   macOS: double-click Start-macOS.command
   Linux: run ./Start-Linux.sh in a terminal
4. The first launch installs the latest compatible Python packages listed in requirements.txt and writes a setup marker after successful installation.
5. Choose a viewing mode:
   [1] PC — open the site in the default browser.
   [2] HDMI TV — open a fullscreen Chrome/Edge/Firefox browser.
   [3] Smart TV Wi-Fi/LAN — show a local-network URL to open on the TV.
6. Keep the terminal open while watching. Return to it and press ENTER to stop the server.

FIRST-RUN SETUP AND MARKER FILE
-------------------------------
- bootstrap.py stores packages in _runtime/ on the external drive.
- Currently, rich is installed to provide a colorful terminal menu.
- Packages are never installed into the PC's global Python environment.
- After setup, the marker is saved as _runtime/<os>-<cpu>-<python>/setup-complete.json.
- Setup runs again if the Python environment or requirements.txt changes.
- With no Internet or pip, the plain-text launcher still works, and setup will be retried next time.
- To refresh dependencies manually:
  Windows: Update-Dependencies-Windows.bat
  macOS: Update-Dependencies-macOS.command
  Linux: python3 bootstrap.py --update
- Python, browsers, and device drivers are NOT installed by this script.

HDMI TV MODE (OPTION 2)
-----------------------
1. Connect the PC to the TV with HDMI and choose the appropriate TV input.
2. Set the display mode to mirror/duplicate so the TV shows the same screen:
   Windows: Win + P, then select Duplicate.
   macOS: System Settings > Displays > Mirror Displays.
   If using extended displays, make the TV the primary display before launch.
3. Start the launcher and choose option 2. The site opens at http://127.0.0.1:8765.
4. Close the fullscreen browser with Alt + F4 (Windows/Linux) or Command + Q (macOS), then press ENTER in the launcher to stop the server.
5. If Chrome/Edge/Firefox is unavailable, the default browser opens. Use F11 (Windows/Linux) or Control + Command + F (macOS) to enter fullscreen manually.

SMART TV OVER WI-FI/LAN (OPTION 3)
---------------------------------
1. Connect the PC and TV to the SAME local network.
2. Select option 3 and open the TV's web browser.
3. Enter the URL displayed on the PC, such as http://192.168.1.20:8765.
4. TV browser support for local HTTP media and codecs may vary.
5. If prompted, allow Python through the firewall on your PRIVATE network.
Do not enable router port forwarding to this server: it does not have authentication.

AUTHORIZED ONLINE SOURCES
-------------------------
Edit online.json (a valid JSON array), for example:
{"title":"Example movie","type":"Online","mode":"external","url":"https://example.com/watch"}
Or, for a DIRECT MP4/WebM URL:
{"title":"Example video","type":"Online","mode":"video","url":"https://example.com/video.mp4"}
- mode=external opens the provider page in another browser tab.
- mode=video attempts playback in the HTML video player. It does not bypass DRM or embedding restrictions.
- The app includes no commercial streaming catalogue or movie downloads.

IMPORTANT LIMITATIONS
---------------------
- The drive contains the app, not a fully bundled copy of Python or a browser.
- Add only videos you own or have permission to use.
- No transcoding is provided. MP4 with H.264 video and AAC audio is recommended.
- PC and HDMI modes bind to 127.0.0.1 (local machine only).
- Wi-Fi/LAN mode binds to 0.0.0.0, exposing the server to the local network.
- Fullscreen mode may create a disposable browser profile. It does not use your primary browser history.
- Favorites, watch progress, and multiple user accounts are not currently supported.

TROUBLESHOOTING
---------------
- Port 8765 in use: close other running copies of Streaming Platform.
- macOS blocks .command: in Terminal, run chmod +x Start-macOS.command and then ./Start-macOS.command.
- Video fails: try an MP4 file encoded with H.264/AAC in the correct folder.
- No fullscreen browser: install Chrome or enable fullscreen manually.
- TV shows the wrong screen: check HDMI input, Windows Win + P, or display mirror/extend settings.

GITHUB UPDATES
--------------
- Each Start-* script calls updater.py BEFORE dependency setup.
- The updater compares version.txt with numeric Git tags in the GitHub repository.
- Initial version: 1. Publish later versions under tags such as 2, v1.1, or 3.
- When a higher tag exists, it asks: Would you like to update now? [y/N]
- Only an explicit Yes downloads and installs code from the matching tag.
- Movies/, TV-Shows/, online.json and _runtime/ are preserved.
- A failed or offline update check does not prevent local startup.
- When publishing a new version, update version.txt first, push to main, then create the corresponding version tag pointing at that commit.
- Dependencies are not upgraded automatically by app updates unless requirements.txt changes.

FIRST PUBLICATION: Upload the files in this directory into the repository root and create Git tag 1 on the commit containing version.txt = 1.
