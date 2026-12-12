"""Experimental local Jellyfin first-run API client.

Only invoked by native CI on a freshly created disposable profile for now.
Never reset an existing user's password or replace existing libraries.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

from .portable import DriveError

BASE = "http://127.0.0.1:8096"
CLIENT = 'MediaBrowser Client="Streaming Platform", Device="Local setup", DeviceId="sp-v2-setup", Version="2.0"'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LocalJellyfin:
    def __init__(self):
        # Never route credentials through a configured proxy or a redirect.
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect())
        self.token = None

    def request(self, method, path, body=None, query=None, *, binary=False, timeout=30):
        if not path.startswith("/") or path.startswith("//"):
            raise DriveError("Invalid local Jellyfin API path")
        url = BASE + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        if binary and not self.token:
            raise DriveError("Authenticated request required for media stream")
        headers = {"Accept": "video/mp4" if binary else "application/json", "Authorization": CLIENT}
        if self.token:
            # Jellyfin 12.4 only accepts legacy token headers when explicitly enabled.
            # Keep credentials in the canonical Authorization header, never the URL.
            headers["Authorization"] += ', Token="' + urllib.parse.quote(self.token, safe="") + '"'
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            limit = 8_000_000 if binary else 2_000_000
            with self.opener.open(request, timeout=timeout) as response:
                raw = response.read(limit + 1)
            if len(raw) > limit:
                raise DriveError("Jellyfin API response exceeds limit")
            return raw if binary else (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as exc:
            raise DriveError("%s %s returned HTTP %d" % (method, path, exc.code)) from None
        except (OSError, ValueError):
            raise DriveError("%s %s failed" % (method, path)) from None

    def authenticate(self, username, password):
        self.token = None
        result = self.request("POST", "/Users/AuthenticateByName",
                              {"Username": username, "Pw": password})
        if not isinstance(result, dict) or not isinstance(result.get("AccessToken"), str) or not result["AccessToken"]:
            raise DriveError("Jellyfin authentication returned no token")
        if not result.get("User", {}).get("Policy", {}).get("IsAdministrator"):
            raise DriveError("Expected initial administrator account")
        self.token = result["AccessToken"]


def expected_libraries(layout):
    result = {}
    for name, kind, category in (("Film", "movies", "Movies"),
                                 ("Serie TV", "tvshows", "TV-Shows")):
        path = layout.media(category).resolve()
        if not path.is_dir() or not path.is_relative_to(layout.root.resolve()):
            raise DriveError("Media directory must remain on the prepared drive")
        result[name] = (kind, str(path))
    return result


def verify_libraries(client, layout):
    folders = client.request("GET", "/Library/VirtualFolders")
    if not isinstance(folders, list):
        raise DriveError("Unexpected library response")
    for name, (kind, path) in expected_libraries(layout).items():
        matches = [f for f in folders if f.get("Name") == name]
        if len(matches) != 1 or matches[0].get("CollectionType") != kind or path not in matches[0].get("Locations", []):
            raise DriveError("Expected library not registered: " + name)


def configure_new_profile(client, layout, username, password):
    if not username.strip() or len(password) < 16:
        raise DriveError("Use an explicit username and strong password")
    libraries = expected_libraries(layout)
    info = client.request("GET", "/System/Info/Public")
    if not isinstance(info, dict) or info.get("StartupWizardCompleted") is not False:
        raise DriveError("Refusing to configure an existing or unknown profile")
    client.request("GET", "/Startup/FirstUser")
    client.request("POST", "/Startup/Configuration", {
        "ServerName": "Streaming Platform", "UICulture": "it",
        "MetadataCountryCode": "IT", "PreferredMetadataLanguage": "it",
    })
    client.request("POST", "/Startup/RemoteAccess", {"EnableRemoteAccess": False})
    client.request("POST", "/Startup/User", {"Name": username, "Password": password})
    client.request("POST", "/Startup/Complete")
    client.authenticate(username, password)
    if client.request("GET", "/Library/VirtualFolders") != []:
        raise DriveError("Refusing to modify existing libraries")
    for name, (kind, path) in libraries.items():
        client.request("POST", "/Library/VirtualFolders",
                       {"LibraryOptions": {"PathInfos": [{"Path": path}],
                                           "EnableRealtimeMonitor": False}},
                       {"name": name, "collectionType": kind, "refreshLibrary": "false"})
    verify_libraries(client, layout)
    info = client.request("GET", "/System/Info/Public")
    if not isinstance(info, dict) or info.get("StartupWizardCompleted") is not True:
        raise DriveError("Startup wizard completion not confirmed")
