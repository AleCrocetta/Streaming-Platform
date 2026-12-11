#!/usr/bin/env python3
"""A friendly one-window wizard for a portable local media player."""
from __future__ import annotations

import platform
import sys
import threading
import webbrowser
from pathlib import Path

from paths import asset_path, data_root, is_bundled
ROOT = data_root()
if not is_bundled():
    sys.path.insert(0, str(ROOT / 'scripts'))


def main():
    if sys.version_info < (3, 9):
        print('Python 3.9 or later is required. Visit https://python.org/downloads/')
        return 1
    try:
        import tkinter as tk
        from tkinter import messagebox, ttk
    except ImportError:
        print('The Python GUI component (Tkinter) is unavailable.')
        print('Install the official Python distribution with Tkinter support.')
        print('For now you can run: python scripts/bootstrap.py')
        return 1

    from bootstrap import setup, requirements_digest, runtime_home
    from jellyfin_portable import start_portable, stop_portable
    import launcher
    import updater

    app = tk.Tk()
    app.title('Streaming Platform | Welcome')
    app.geometry('650x515')
    app.minsize(580, 465)
    app.configure(bg='#101521')
    app.protocol('WM_DELETE_WINDOW', lambda: close())
    host = ttk.Frame(app, padding=26)
    host.pack(fill='both', expand=True)
    style = ttk.Style(app)
    style.theme_use('clam')
    style.configure('TFrame', background='#101521')
    style.configure('TLabel', background='#101521', foreground='#e4e9f4', font=('Arial', 12))
    style.configure('Heading.TLabel', font=('Arial', 21, 'bold'), foreground='#ffffff')
    style.configure('Small.TLabel', font=('Arial', 10), foreground='#a3afbf')
    style.configure('TButton', padding=9, font=('Arial', 11))
    style.configure('TRadiobutton', background='#101521', foreground='#e4e9f4', font=('Arial', 12))
    active = {'server': None, 'thread': None, 'browser': None, 'profile': None, 'busy': False, 'jellyfin': None}
    system = platform.system()
    os_choice = tk.StringVar(value=('Windows' if system == 'Windows' else 'macOS' if system == 'Darwin' else 'Other'))
    first_time = tk.StringVar(value='yes')
    mode = tk.StringVar(value='2')
    update_checked = {'done': False}

    def clear():
        for child in host.winfo_children():
            child.destroy()

    def label(text, style_name='TLabel', **kwargs):
        control = ttk.Label(host, text=text, style=style_name, wraplength=565, **kwargs)
        control.pack(anchor='w', pady=8)
        return control

    def button(text, fn):
        control = ttk.Button(host, text=text, command=fn)
        control.pack(fill='x', pady=7)
        return control

    def heading(title, sub):
        clear()
        label('STREAMING PLATFORM', 'Small.TLabel')
        label(title, 'Heading.TLabel')
        label(sub)

    def close():
        if active['busy']:
            if not messagebox.askyesno('Setup in progress', 'Setup is still running. Exit anyway?'):
                return
        if active['server']:
            active['server'].shutdown()
            active['server'].server_close()
        if active['browser'] is not None:
            browser = active['browser']
            if browser.poll() is None:
                browser.terminate()
            if active['profile']:
                import shutil
                shutil.rmtree(active['profile'], ignore_errors=True)
        stop_portable(active['jellyfin'])
        active['jellyfin'] = None
        app.destroy()

    def first_step():
        heading('Welcome!', 'We will get you ready in a few simple steps.')
        label('Which computer are you using?')
        for text, value in [('Windows PC', 'Windows'), ('Apple macOS', 'macOS'), ('Other / Linux', 'Other')]:
            ttk.Radiobutton(host, text=text, variable=os_choice, value=value).pack(anchor='w', pady=5)
        label('Your operating system is detected automatically. You can change the selection if needed.', 'Small.TLabel')
        button('Continue →', ask_first_time)

    def has_setup():
        if is_bundled():
            return True  # Python and all needed packages are inside the executable.
        try:
            import json
            marker = runtime_home() / 'setup-complete.json'
            data = json.loads(marker.read_text(encoding='utf-8'))
            return data.get('success') is True and data.get('requirements_sha256') == requirements_digest()
        except (OSError, ValueError):
            return False

    def ask_first_time():
        expected = 'Windows' if system == 'Windows' else 'macOS' if system == 'Darwin' else 'Other'
        if os_choice.get() != expected:
            messagebox.showwarning('Different computer selected', 'This application will run on the operating system actually detected: ' + expected + '. Please select that option.')
            return
        heading('First-time setup', 'Is this your first time using Streaming Platform on this computer?')
        for text, value in [('Yes, help me set things up', 'yes'), ('No, I have used it before', 'no')]:
            ttk.Radiobutton(host, text=text, value=value, variable=first_time).pack(anchor='w', pady=7)
        if is_bundled():
            label('Everything is already included: no Python or extra packages to install!', 'Small.TLabel')
        elif has_setup():
            label('Good news! Setup was already completed here. You can continue without downloading anything.', 'Small.TLabel')
        button('Continue →', setup_step)
        button('← Back', first_step)

    def setup_step():
        if first_time.get() != 'yes' or has_setup():
            tutorial_step()
            return
        if not messagebox.askyesno('Install optional packages', 'Install the optional packages now? This requires Internet and saves them on the external drive. No admin privileges are required.\n\nYou can also skip this and watch videos with the standard interface.'):
            tutorial_step()
            return
        heading('Getting everything ready', 'The optional packages are being downloaded. This happens only once per computer and Python version.')
        status = label('Installing…', 'Small.TLabel')
        active['busy'] = True
        def run():
            try:
                setup()
                error = None
            except (OSError, RuntimeError) as exc:
                error = str(exc)
            def done():
                active['busy'] = False
                if error:
                    messagebox.showwarning('Setup not complete', error + '\n\nYou can still use the standard media player.')
                tutorial_step()
            app.after(0, done)
        threading.Thread(target=run, daemon=True).start()

    tutorial_pages = [
        ('Add videos', 'Put your own video files in the Movies or TV-Shows folders on the drive. The library will find them automatically.'),
        ('Watch on a TV with HDMI', 'Connect an HDMI cable from your computer to your TV. Select the corresponding HDMI input on the TV. If needed, mirror your computer screen.'),
        ('Watch over Wi-Fi', 'Keep your computer and Smart TV connected to the same Wi-Fi network. Pick the network option, then enter the displayed address into your TV browser.'),
        ('While watching', 'Keep the Streaming Platform window open. You can close the full-screen browser when you finish. Click Stop to turn off the local server.'),
    ]

    def tutorial_step():
        heading('Quick tour', 'Would you like a short tutorial?')
        button('Yes, show me how it works', lambda: tutorial_page(0))
        button('No thanks, start watching →', choose_playback)

    def tutorial_page(i):
        title, description = tutorial_pages[i]
        heading(f'Tutorial {i + 1} of {len(tutorial_pages)}', title)
        label(description)
        button('Next →' if i < len(tutorial_pages)-1 else 'Finish tutorial →', lambda: tutorial_page(i+1) if i < len(tutorial_pages)-1 else choose_playback())
        button('Skip tutorial', choose_playback)

    def choose_playback():
        heading('Where would you like to watch?', 'Select an option, then click Start Streaming.')
        for text, value in [
            ('On this PC', '1'),
            ('On a TV connected by HDMI (full screen)', '2'),
            ('On a Smart TV using home Wi-Fi', '3'),
        ]:
            ttk.Radiobutton(host, text=text, variable=mode, value=value).pack(anchor='w', pady=8)
        button('▶ Start Streaming', start_server)
        button('View tutorial', lambda: tutorial_page(0))
        button('Check GitHub for updates', check_updates)
        if not update_checked['done']:
            update_checked['done'] = True
            app.after(300, lambda: check_updates(auto=True))
        label('You can watch local media without Internet. For online sources or updates, a connection may be needed.', 'Small.TLabel')

    def start_server():
        from server import PORT, create_server, local_ip
        if active['server']:
            return
        selection = mode.get()
        host_ip = '0.0.0.0' if selection == '3' else '127.0.0.1'
        try:
            server = create_server(host=host_ip)
        except OSError as exc:
            messagebox.showerror('Could not start', f'Cannot start the player on port {PORT}: {exc}')
            return
        active['server'] = server
        try:
            active['jellyfin'] = start_portable()
        except OSError as exc:
            messagebox.showwarning('Jellyfin unavailable', 'Could not start the optional portable Jellyfin server: ' + str(exc))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        active['thread'] = worker
        worker.start()
        url = f'http://127.0.0.1:{PORT}'
        heading('You are ready!', 'Keep this window open while watching your videos.')
        if selection == '3':
            label(f'On your TV, open its web browser and visit:\nhttp://{local_ip()}:{PORT}')
            label('Your TV and computer must use the same local network. Never open this port to the public Internet.', 'Small.TLabel')
        elif selection == '2':
            label('Choose the correct HDMI input on your TV. If the screen is blank, mirror your computer display in system settings.')
            active['browser'], active['profile'] = launcher.launch_fullscreen(url)
        else:
            webbrowser.open(url)
        if selection == '3':
            button('Open player on this computer too', lambda: webbrowser.open(url))
        button('■ Stop Streaming', stop_server)

    def stop_server():
        if active['server']:
            active['server'].shutdown()
            active['server'].server_close()
            active['server'] = None
            active['thread'].join(timeout=3)
            active['thread'] = None
        browser = active['browser']
        if browser is not None and browser.poll() is None:
            browser.terminate()
            try: browser.wait(timeout=3)
            except Exception: browser.kill()
        if active['profile']:
            import shutil
            shutil.rmtree(active['profile'], ignore_errors=True)
        active['browser'] = None
        active['profile'] = None
        stop_portable(active['jellyfin'])
        active['jellyfin'] = None
        choose_playback()

    def check_updates(auto=False):
        if active['busy'] or active['server']:
            return
        active['busy'] = True
        def background():
            try:
                current = asset_path('scripts/version.txt').read_text(encoding='utf-8').strip()
                latest = updater.latest_release_tag() if is_bundled() else updater.latest_tag()
                error = None
            except Exception as exc:
                latest, current, error = None, None, str(exc)
            def on_result():
                active['busy'] = False
                if error:
                    if not auto:
                        messagebox.showinfo('Updates', 'Could not check for updates. You can continue watching offline.')
                elif not latest or not updater.is_newer(latest, current):
                    if not auto:
                        messagebox.showinfo('Updates', 'You already have the latest version.')
                elif messagebox.askyesno('Update available', f'New version {latest} is available (installed: {current}).\n\nWould you like to update now?'):
                    run_update(latest)
            app.after(0, on_result)
        threading.Thread(target=background, daemon=True).start()

    def run_update(tag):
        if is_bundled():
            from urllib.parse import quote
            url = f'https://github.com/{updater.REPO}/releases/tag/{quote(tag, safe="")}'
            webbrowser.open(url)
            messagebox.showinfo('Get the new app',
                'The release page has opened in your browser. Download the package for your computer, '
                'close Streaming Platform, and replace the old app. Keep Movies, TV-Shows and online.json.\n\n'
                'The current app remains usable until you replace it.')
            return
        heading('Installing update', 'Downloading the new version from GitHub…')
        active['busy'] = True
        def background():
            try:
                from urllib.parse import quote
                data = updater.request_bytes(f'https://github.com/{updater.REPO}/archive/refs/tags/{quote(tag, safe="")}.zip')
                files = updater.source_files_from_zip(data, tag)
                updater.install_files(files)
                error = None
            except Exception as exc:
                error = str(exc)
            def done():
                active['busy'] = False
                if error:
                    messagebox.showerror('Update failed', error + '\nYour current application can still be used.')
                else:
                    messagebox.showinfo('Updated', 'Update installed successfully. Close and reopen Streaming Platform to use the new version.')
                choose_playback()
            app.after(0, done)
        threading.Thread(target=background, daemon=True).start()

    first_step()
    app.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
