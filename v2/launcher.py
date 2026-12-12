"""Developer prototype for a locally hosted, portable Jellyfin session.

Not a packaged recipient launcher. Requires Python and an explicit device ID.
"""
import argparse
import errno
import getpass
import socket
import subprocess
import sys
import webbrowser
import xml.etree.ElementTree as ET
from pathlib import Path

from .portable import DriveError, DriveLayout, preflight, target_for
from .runtime import ManagedServer, check_local_server, create_plan
from .setup_jellyfin import LocalJellyfin, configure_new_profile, verify_libraries

LOCAL_WEB = "http://127.0.0.1:8096/web/index.html"
NETWORK_SETTINGS = {
    "EnableIPv4": "true", "EnableIPv6": "false", "EnableRemoteAccess": "false",
    "AutoDiscovery": "false", "InternalHttpPort": "8096",
    "EnableHttps": "false", "RequireHttps": "false", "BaseUrl": "",
}


def require_free_port(port=8096):
    """Reject an active loopback service before starting Jellyfin.

    On POSIX, a client connection probe avoids treating old TIME_WAIT
    connections as active listeners. A refused connection is not a guarantee
    that a subsequent bind will succeed; Jellyfin must bind and start itself.
    Windows retains the exclusive bind/listen check.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            if sys.platform == "win32":
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                probe.bind(("127.0.0.1", port))
                probe.listen(1)
            else:
                probe.settimeout(1.0)
                result = probe.connect_ex(("127.0.0.1", port))
                if result == 0:
                    raise DriveError("Local port %d already has a listening service" % port)
                if result != errno.ECONNREFUSED:
                    raise DriveError("Cannot verify local port %d (socket error %d)" % (port, result))
        except OSError as exc:
            raise DriveError("Cannot verify local port %d; another service may be using it" % port) from exc


def ensure_local_network(profile):
    """Write a fresh local-only configuration or validate, never overwrite."""
    config = profile / "config"
    path = config / "network.xml"
    if not config.resolve().is_relative_to(profile.resolve()) or path.is_symlink():
        raise DriveError("Unsafe network configuration path")
    if not path.exists():
        if any(config.iterdir()) or any((profile / "data").iterdir()):
            raise DriveError("Existing profile has no network settings; manual review required")
        root = ET.Element("NetworkConfiguration")
        for key, value in NETWORK_SETTINGS.items():
            ET.SubElement(root, key).text = value
        ET.SubElement(ET.SubElement(root, "LocalNetworkAddresses"), "string").text = "127.0.0.1"
        with path.open("xb") as file:
            ET.ElementTree(root).write(file, encoding="utf-8", xml_declaration=True)
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        raise DriveError("Cannot read network configuration") from exc
    if root.tag != "NetworkConfiguration":
        raise DriveError("Unexpected network configuration")
    for key, value in NETWORK_SETTINGS.items():
        fields = root.findall(key)
        if len(fields) != 1 or (fields[0].text or "").strip() != value:
            raise DriveError("Unsafe or unexpected network setting: " + key)
    addresses = root.findall("LocalNetworkAddresses")
    if len(addresses) != 1 or len(addresses[0]) != 1 or addresses[0][0].tag != "string" or addresses[0][0].text != "127.0.0.1":
        raise DriveError("Jellyfin must bind exclusively to 127.0.0.1")


def graceful_shutdown(server, client, timeout=30):
    """Request shutdown over the authenticated local API and reap our process."""
    proc = server.process
    if proc is None or proc.poll() is not None:
        raise DriveError("Managed server is not running")
    if not client.token:
        raise DriveError("Administrator authentication is required for shutdown")
    client.request("POST", "/System/Shutdown", timeout=10)
    try:
        code = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise DriveError("Jellyfin did not exit after shutdown request") from exc
    server.process = None
    if code != 0:
        raise DriveError("Jellyfin exited with an unexpected status: %s" % code)
    if check_local_server():
        raise DriveError("A local server still responds after shutdown")


def run_session(root, device_id):
    target = target_for()
    layout = DriveLayout(Path(root).resolve())
    report = preflight(layout, target)
    if report["warnings"]:
        raise DriveError("; ".join(report["warnings"]))
    require_free_port()
    plan = create_plan(layout, target, device_id)
    ensure_local_network(plan.profile)
    server = ManagedServer(plan)
    client = LocalJellyfin()
    try:
        server.start()
        server.wait_ready(timeout=180)
        info = client.request("GET", "/System/Info/Public")
        if not isinstance(info, dict) or type(info.get("StartupWizardCompleted")) is not bool:
            raise DriveError("Unknown startup wizard status")
        username = input("Nome amministratore: ").strip()
        password = getpass.getpass("Password amministratore: ")
        if info["StartupWizardCompleted"]:
            client.authenticate(username, password)
            verify_libraries(client, layout)
        else:
            if password != getpass.getpass("Conferma password: "):
                raise DriveError("Passwords do not match")
            configure_new_profile(client, layout, username, password)
        del password
        ensure_local_network(plan.profile)
        if not webbrowser.open(LOCAL_WEB):
            print("Apri manualmente:", LOCAL_WEB, flush=True)
        input("Premi Invio per arrestare Jellyfin prima di espellere il disco. ")
    finally:
        if server.process is not None:
            try:
                graceful_shutdown(server, client)
            except (DriveError, OSError):
                print("Arresto API non confermato; uso il fallback. Controllare i log e il database prima di espellere il disco.", file=sys.stderr)
                server.stop()
                raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--device-id", required=True, help="Stable identifier for this test computer")
    args = parser.parse_args()
    try:
        run_session(args.root, args.device_id)
        return 0
    except (DriveError, OSError, KeyboardInterrupt, EOFError) as exc:
        print("Sessione terminata:", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
