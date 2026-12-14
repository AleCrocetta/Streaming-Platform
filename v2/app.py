"""Experimental graphical launcher, packaged separately for each native target."""
import argparse
import contextlib
import traceback
import plistlib
import queue
import secrets
import subprocess
import sys
import threading
import tkinter as tk
import uuid
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from v2.prepare_app import prepare_test_folder
from v2.gift_builder import download_tls_context, tls_backend_name
from v2.launcher import LOCAL_WEB, ensure_local_network, graceful_shutdown, require_free_port
from v2.portable import DriveError, DriveLayout, preflight, target_for
from v2.runtime import ManagedServer, create_plan
from v2.smoke_playback import test_direct_stream
from v2.web_customization import prepare_web_plan
from v2.watch_history import export_watch_state
from v2.setup_jellyfin import LocalJellyfin, configure_new_profile, verify_libraries


def application_folder(executable, target):
    path = Path(executable).resolve()
    if target.startswith("macos") and path.parent.name == "MacOS" and path.parent.parent.name == "Contents":
        bundle = path.parent.parent.parent
        if bundle.suffix == ".app":
            return bundle.parent
    return path.parent


def device_identifier(target):
    # No hardware identifier is transmitted or logged. The layout hashes it.
    if target == "windows-x64":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            value = winreg.QueryValueEx(key, "MachineGuid")[0]
    elif target.startswith("macos"):
        raw = subprocess.check_output(
            ["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice", "-a"],
            timeout=10)
        value = plistlib.loads(raw)[0]["IOPlatformUUID"]
    else:
        raise DriveError("Unsupported device")
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError, TypeError) as exc:
        raise DriveError("Unable to identify this computer reliably") from exc


class Session:
    def __init__(self):
        self.server = None
        self.client = LocalJellyfin()

    def start(self, root, username, password, confirmation):
        if self.server is not None and self.server.process is not None:
            raise DriveError("Previous server session is still active")
        self.client = LocalJellyfin()
        target = target_for()
        layout = DriveLayout(Path(root).resolve())
        report = preflight(layout, target)
        if report["warnings"]:
            raise DriveError("; ".join(report["warnings"]))
        require_free_port()
        plan = create_plan(layout, target, device_identifier(target))
        ensure_local_network(plan.profile)
        plan = prepare_web_plan(layout, target, plan)
        self.server = ManagedServer(plan)
        try:
            self.server.start()
            self.server.wait_ready(timeout=180)
            info = self.client.request("GET", "/System/Info/Public")
            if not isinstance(info, dict) or type(info.get("StartupWizardCompleted")) is not bool:
                raise DriveError("Unknown startup wizard status")
            if info["StartupWizardCompleted"]:
                self.client.authenticate(username, password)
                verify_libraries(self.client, layout)
            else:
                if password != confirmation:
                    raise DriveError("First setup requires matching passwords")
                configure_new_profile(self.client, layout, username, password)
            ensure_local_network(plan.profile)
        except Exception as original:
            try:
                self.stop()
            except Exception as cleanup:
                raise original from cleanup
            raise

    def export_history(self, root):
        if self.server is None or self.server.process is None or self.server.process.poll() is not None:
            raise DriveError("Jellyfin non e in esecuzione.")
        return export_watch_state(self.client, DriveLayout(Path(root).resolve()))

    def refresh_library(self):
        if self.server is None or self.server.process is None or self.server.process.poll() is not None:
            raise DriveError("Jellyfin non e in esecuzione.")
        if not self.client.token:
            raise DriveError("Sessione amministratore non autenticata.")
        # Jellyfin accepts the scan asynchronously; this is not a completion signal.
        self.client.request("POST", "/Library/Refresh", timeout=30)

    def stop(self):
        if self.server is None or self.server.process is None:
            return
        if self.server.process.poll() is not None:
            self.server.stop()
            raise DriveError("Jellyfin exited unexpectedly; check the profile logs and database")
        try:
            graceful_shutdown(self.server, self.client)
        except (DriveError, OSError) as exc:
            self.server.stop()
            raise DriveError("Graceful shutdown not confirmed; forced stop attempted. Check logs and database before ejecting.") from exc


class LauncherWindow:
    def __init__(self, window):
        self.window = window
        self.session = Session()
        self.events = queue.Queue()
        self.state = "idle"
        window.title("Streaming Platform v2 - Test Portable-2")
        window.geometry("650x540")
        window.minsize(500, 400)
        window.protocol("WM_DELETE_WINDOW", self.close)
        panel = ttk.Frame(window, padding=20)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="Streaming Platform", font=("TkDefaultFont", 20, "bold")).pack(anchor="w")
        ttk.Label(panel, text="Versione sperimentale Portable-2 - TLS nativo macOS").pack(anchor="w", pady=(0, 12))
        base = application_folder(sys.executable, target_for()) if getattr(sys, "frozen", False) else Path.cwd()
        self.folder = tk.StringVar(value=str(base))
        self.user = tk.StringVar()
        self.password = tk.StringVar()
        self.confirm = tk.StringVar()
        self.entries = []
        for label, var, secret in (("Cartella Streaming Platform", self.folder, False),
                                   ("Nome amministratore", self.user, False),
                                   ("Password (almeno 16 caratteri al primo avvio)", self.password, True),
                                   ("Conferma password (solo primo avvio)", self.confirm, True)):
            ttk.Label(panel, text=label).pack(anchor="w")
            entry = ttk.Entry(panel, textvariable=var, show="*" if secret else "")
            entry.pack(fill="x", pady=(0, 5))
            self.entries.append(entry)
        self.browse = ttk.Button(panel, text="Scegli cartella", command=self.choose_folder)
        self.browse.pack(anchor="w")
        preparation = ttk.Frame(panel)
        preparation.pack(fill="x", pady=6)
        self.prepare_button = ttk.Button(preparation, text="Prepara questo computer", command=self.prepare)
        self.prepare_button.pack(side="left")
        self.prepare_all_button = ttk.Button(preparation, text="Prepara Windows e Mac", command=lambda: self.prepare("all"))
        self.prepare_all_button.pack(side="left", padx=8)
        controls = ttk.Frame(panel)
        controls.pack(fill="x", pady=12)
        self.start_button = ttk.Button(controls, text="Avvia", command=self.start)
        self.start_button.pack(side="left")
        self.open_button = ttk.Button(controls, text="Apri Jellyfin", command=lambda: webbrowser.open(LOCAL_WEB), state="disabled")
        self.open_button.pack(side="left", padx=8)
        self.refresh_button = ttk.Button(controls, text="Aggiorna libreria", command=self.refresh_library, state="disabled")
        self.refresh_button.pack(side="left", padx=(0, 8))
        self.stop_button = ttk.Button(controls, text="Arresta", command=self.stop, state="disabled")
        self.stop_button.pack(side="left")
        self.history_button = ttk.Button(panel, text="Esporta progressi di visione", command=self.export_history, state="disabled")
        self.history_button.pack(anchor="w", pady=(0, 8))
        self.status = tk.StringVar(value="Scegli una cartella di prova vuota e premi Prepara cartella. Internet richiesto solo per la preparazione.")
        ttk.Label(panel, textvariable=self.status, wraplength=500).pack(anchor="w")
        window.after(100, self.poll)

    def choose_folder(self):
        selected = filedialog.askdirectory(initialdir=self.folder.get())
        if selected:
            self.folder.set(selected)

    def set_state(self, state, status):
        self.state = state
        self.status.set(status)
        for widget in self.entries + [self.browse, self.start_button, self.prepare_button, self.prepare_all_button]:
            widget.configure(state="normal" if state == "idle" else "disabled")
        for widget in (self.open_button, self.refresh_button, self.stop_button, self.history_button):
            widget.configure(state="normal" if state == "running" else "disabled")

    def launch_worker(self, operation, fn, *args):
        def work():
            try:
                fn(*args)
                self.events.put((operation, None))
            except Exception as exc:
                # API errors contain endpoint/status only, not request credentials.
                self.events.put((operation, str(exc)))
        threading.Thread(target=work, daemon=False).start()

    def prepare(self, target=None):
        if self.state != "idle":
            return
        root = self.folder.get().strip()
        if not root:
            messagebox.showwarning("Cartella mancante", "Scegli una cartella di prova vuota.")
            return
        question = ("Preparare Windows x64, Mac Intel e Mac Apple Silicon? "
                    "Servono Internet e almeno 8 GiB liberi. I componenti gia preparati "
                    "saranno riutilizzati. Film e profili non verranno sostituiti."
                    if target == "all" else
                    "Scaricare Jellyfin e FFmpeg per questo computer? Non verranno sovrascritti i file esistenti.")
        if not messagebox.askyesno("Preparazione", question):
            return
        self.set_state("preparing", "Verifica e preparazione della cartella...")
        self.launch_worker("prepare-all" if target == "all" else "prepare",
                           prepare_test_folder, root, target,
                           lambda status: self.events.put(("progress", status)))

    def start(self):
        root, user, password, confirm = self.folder.get(), self.user.get().strip(), self.password.get(), self.confirm.get()
        if not root.strip() or not user or not password:
            messagebox.showwarning("Dati mancanti", "Inserisci cartella, nome e password.")
            return
        self.password.set("")
        self.confirm.set("")
        self.set_state("starting", "Avvio e verifica di Jellyfin...")
        self.launch_worker("start", self.session.start, root, user, password, confirm)

    def export_history(self):
        if self.state != "running":
            return
        if not messagebox.askyesno("Esporta progressi", "Salvare una copia della cronologia dell'amministratore autenticato sul disco? Non vengono esportate password o token. Per ora il ripristino non e disponibile."):
            return
        self.set_state("exporting", "Esportazione dei progressi di visione...")
        self.launch_worker("history", self.session.export_history, self.folder.get())

    def refresh_library(self):
        if self.state != "running":
            return
        self.set_state("refreshing", "Richiesta di scansione delle librerie Film e Serie TV...")
        self.launch_worker("refresh", self.session.refresh_library)

    def stop(self):
        self.set_state("stopping", "Arresto di Jellyfin in corso...")
        self.launch_worker("stop", self.session.stop)

    def poll(self):
        try:
            operation, error = self.events.get_nowait()
        except queue.Empty:
            self.window.after(100, self.poll)
            return
        if operation == "progress":
            self.status.set(error)
        elif error:
            # A failed scan must not hide the stop control for a managed server.
            if operation in ("refresh", "history"):
                managed = self.session.server is not None and self.session.server.process is not None
                self.set_state("running" if managed else "idle",
                               "Operazione non riuscita. Riprova o arresta Jellyfin." if managed
                               else "Jellyfin non attivo.")
            else:
                self.set_state("idle", "Errore: controllare i log nella cartella Data/Profiles.")
            messagebox.showerror("Streaming Platform", error)
        elif operation == "prepare-all":
            self.set_state("idle", "Componenti Windows e Mac preparati. Avvia con il launcher del computer; i profili restano separati.")
        elif operation == "prepare":
            self.set_state("idle", "Preparazione completata. Inserisci le credenziali e premi Avvia.")
        elif operation == "start":
            self.set_state("running", "Jellyfin attivo. Arrestalo prima di espellere il disco.")
            webbrowser.open(LOCAL_WEB)
        elif operation == "history":
            self.set_state("running", "Progressi esportati in Data/Preferences/WatchHistory. Nessun ripristino automatico.")
        elif operation == "refresh":
            self.set_state("running", "Scansione richiesta. Jellyfin aggiornera Film e Serie TV in background; ricarica la pagina dopo la scansione.")
        else:
            self.set_state("idle", "Arresto confermato. Puoi espellere il disco dopo aver chiuso le altre app.")
        self.window.after(100, self.poll)

    def close(self):
        if self.state == "running":
            self.stop()
        elif self.state == "idle":
            self.window.destroy()
        else:
            messagebox.showinfo("Streaming Platform", "Attendi la conclusione dell'operazione.")


def run_packaged_check(args):
    if args.self_test:
        print("Checking target architecture", flush=True)
        if target_for() != args.self_test:
            raise DriveError("Frozen executable architecture mismatch")
        print("Checking Tcl runtime", flush=True)
        tk.Tcl().eval("info patchlevel")
        print("Checking HTTPS backend: " + tls_backend_name(), flush=True)
        context = download_tls_context()
        # The native truststore context does not expose a CA certificate list.
        # The subsequent packaged integration performs actual HTTPS validation.
        if tls_backend_name() != "macOS native trust" and not context.get_ca_certs():
            raise DriveError("HTTPS trust store contains no root certificates")
        print("Checking device identifier", flush=True)
        device_identifier(args.self_test)
        print("Standalone executable self-test passed", flush=True)
        return 0
    root = args.prepare_test.resolve()
    if not root.is_dir() or any(root.iterdir()):
        raise DriveError("Packaged integration test requires an empty directory")
    print("Preparing verified runtimes", flush=True)
    prepare_test_folder(root, target="all" if args.prepare_all_test else None,
                        progress=lambda status: print(status, flush=True))
    if args.prepare_all_test:
        from v2.portable import TARGETS
        layout = DriveLayout(root)
        for system in TARGETS:
            report = preflight(layout, system)
            if set(report["components"].values()) != {"staged-not-tested"} or report["warnings"]:
                raise DriveError("Cross-platform staging not confirmed: " + system)
        print("All six pinned components staged; only the native runtime will execute", flush=True)
    print("Preparing server session", flush=True)
    session = Session()
    password = secrets.token_urlsafe(32)
    try:
        print("Starting initial session", flush=True)
        session.start(root, "packaged-ci", password, password)
        print("Stopping initial session", flush=True)
        session.stop()
        print("Restarting configured session", flush=True)
        session.start(root, "packaged-ci", password, "")
        print("Checking customized web index and script served by Jellyfin", flush=True)
        import urllib.request
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for path, marker in (("index.html", b"sp-library-refresh.js"),
                             ("sp-library-refresh.js", b"/Library/Refresh"),
                             ("sp-library-refresh.css", b"#sp-library-refresh")):
            with opener.open("http://127.0.0.1:8096/web/" + path, timeout=30) as response:
                if marker not in response.read(2_000_000):
                    raise DriveError("Customized web asset not served: " + path)
        print("Testing library refresh and indexed video through frozen session", flush=True)
        item_id = test_direct_stream(session.client, DriveLayout(root), session.server.plan,
                                     refresh=session.refresh_library)
        print("Testing read-only portable watch history export", flush=True)
        session.client.request("POST", "/UserPlayedItems/" + item_id)
        import json
        snapshot = json.loads(session.export_history(root).read_text(encoding="utf-8"))
        if not any(item["played"] and item["path"].endswith("SP Synthetic CI Video.mp4")
                   for item in snapshot["items"]):
            raise DriveError("Played synthetic video not found in portable watch snapshot")
        print("Stopping restarted session", flush=True)
        session.stop()
    except Exception:
        # Keep the original error in the diagnostic even if cleanup fails.
        traceback.print_exc()
        raise
    finally:
        if session.server and session.server.process is not None:
            session.stop()
    print("Frozen application integration check passed", flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", choices=("windows-x64", "macos-x64", "macos-arm64"))
    parser.add_argument("--prepare-test", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--prepare-all-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--diagnostic-log", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.prepare_all_test and not args.prepare_test:
        parser.error("--prepare-all-test requires --prepare-test")
    if args.self_test or args.prepare_test:
        if args.diagnostic_log:
            with args.diagnostic_log.open("w", encoding="utf-8", buffering=1) as log:
                with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                    try:
                        return run_packaged_check(args)
                    except Exception:
                        traceback.print_exc()
                        return 1
        return run_packaged_check(args)
    window = tk.Tk()
    LauncherWindow(window)
    window.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
