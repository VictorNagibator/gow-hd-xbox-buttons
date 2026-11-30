"""Tkinter front end: pick the game (folder or ISO) and RPCS3, then install or uninstall.

The work runs in a background thread; it talks to the window only through a queue that the
main loop polls, because Tk widgets must not be touched from other threads.
"""
import json
import os
import queue
import sys
import threading
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import installer
import rpcs3

APP = 'God of War Collection: Xbox Button Prompts'
SETTINGS = os.path.join(os.path.expanduser('~'), '.gow_xbox_buttons.json')
HOWTO = ('After installing, open RPCS3, right-click God of War Collection > Manage Game Patches, '
         'tick "Xbox button prompts" for God of War® Collection, God of War: HD and God of War: II HD, '
         'and press Save. Untick them any time to get the PlayStation symbols back.')


def asset(name):
    """Path of a file in assets/, both from source and from a PyInstaller build."""
    base = getattr(sys, '_MEIPASS', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    return os.path.join(base, 'assets', name)


def load_settings():
    try:
        with open(SETTINGS) as f: return json.load(f)
    except Exception:
        return {}


def save_settings(d):
    try:
        with open(SETTINGS, 'w') as f: json.dump(d, f, indent=1)
    except Exception:
        pass


class App(tk.Tk):
    def __init__(s):
        super().__init__()
        s.title(APP)
        try:
            s._icon = tk.PhotoImage(file=asset('icon.png'))
            s.iconphoto(True, s._icon)
        except Exception:
            pass
        s.minsize(640, 560)
        s.q = queue.Queue()
        s.busy = False
        s.settings = load_settings()
        s.game = tk.StringVar(value=s.settings.get('game', ''))
        s.dest = tk.StringVar(value=s.settings.get('iso_dest', ''))
        s.emu = tk.StringVar(value=s.settings.get('rpcs3', ''))
        s.game_status = tk.StringVar(); s.emu_status = tk.StringVar()
        s._style(); s._layout()
        s.game.trace_add('write', lambda *_: s.refresh())
        s.emu.trace_add('write', lambda *_: s.refresh())
        s.refresh()
        s.after(100, s._poll)

    # ------------------------------------------------------------ look
    def _style(s):
        st = ttk.Style(s)
        for t in ('vista', 'clam'):
            if t in st.theme_names():
                st.theme_use(t); break
        st.configure('Title.TLabel', font=('Segoe UI', 15, 'bold'))
        st.configure('Sub.TLabel', foreground='#666')
        st.configure('Ok.TLabel', foreground='#1f7a1f')
        st.configure('Warn.TLabel', foreground='#b36b00')
        st.configure('Big.TButton', font=('Segoe UI', 10, 'bold'), padding=(14, 6))

    def _layout(s):
        root = ttk.Frame(s, padding=16); root.pack(fill='both', expand=True)
        head = ttk.Frame(root); head.pack(fill='x')
        badges = tk.Canvas(head, width=132, height=34, highlightthickness=0, bg=s.cget('bg'))
        for i, (txt, col) in enumerate((('A', '#6ec83c'), ('B', '#e8473c'), ('X', '#3c8cf0'), ('Y', '#f5c832'))):
            x = 4 + i * 32
            badges.create_oval(x, 3, x + 28, 31, fill='#222', outline='')
            badges.create_text(x + 14, 17, text=txt, fill=col, font=('Segoe UI', 12, 'bold'))
        badges.pack(side='left', padx=(0, 12))
        tt = ttk.Frame(head); tt.pack(side='left', fill='x')
        ttk.Label(tt, text='Xbox Button Prompts', style='Title.TLabel').pack(anchor='w')
        ttk.Label(tt, text='for God of War Collection (BCES00791) in RPCS3', style='Sub.TLabel').pack(anchor='w')

        g = ttk.LabelFrame(root, text=' 1. Game ', padding=10); g.pack(fill='x', pady=(14, 6))
        row = ttk.Frame(g); row.pack(fill='x')
        ttk.Entry(row, textvariable=s.game).pack(side='left', fill='x', expand=True)
        ttk.Button(row, text='Folder...', command=s.pick_folder).pack(side='left', padx=(6, 0))
        ttk.Button(row, text='ISO...', command=s.pick_iso).pack(side='left', padx=(6, 0))
        s.dest_row = ttk.Frame(g)
        ttk.Label(s.dest_row, text='Extract ISO to:').pack(side='left')
        ttk.Entry(s.dest_row, textvariable=s.dest).pack(side='left', fill='x', expand=True, padx=6)
        ttk.Button(s.dest_row, text='Browse...', command=s.pick_dest).pack(side='left')
        s.game_lbl = ttk.Label(g, textvariable=s.game_status, wraplength=580); s.game_lbl.pack(anchor='w', pady=(6, 0))

        e = ttk.LabelFrame(root, text=' 2. RPCS3 ', padding=10); e.pack(fill='x', pady=6)
        row = ttk.Frame(e); row.pack(fill='x')
        ttk.Entry(row, textvariable=s.emu).pack(side='left', fill='x', expand=True)
        ttk.Button(row, text='Browse...', command=s.pick_emu).pack(side='left', padx=(6, 0))
        s.emu_lbl = ttk.Label(e, textvariable=s.emu_status, wraplength=580); s.emu_lbl.pack(anchor='w', pady=(6, 0))

        b = ttk.Frame(root); b.pack(fill='x', pady=(10, 6))
        s.btn_install = ttk.Button(b, text='Install', style='Big.TButton', command=s.do_install)
        s.btn_install.pack(side='left')
        s.btn_remove = ttk.Button(b, text='Uninstall', command=s.do_uninstall)
        s.btn_remove.pack(side='left', padx=8)
        s.pbar = ttk.Progressbar(b, mode='determinate', maximum=1.0)
        s.pbar.pack(side='left', fill='x', expand=True, padx=(8, 0))

        lf = ttk.Frame(root); lf.pack(fill='both', expand=True)
        s.log_box = tk.Text(lf, height=10, wrap='word', font=('Consolas', 9), relief='flat',
                            bg='#1e1e1e', fg='#d4d4d4', insertbackground='#d4d4d4')
        sb = ttk.Scrollbar(lf, command=s.log_box.yview); s.log_box.configure(yscrollcommand=sb.set)
        s.log_box.pack(side='left', fill='both', expand=True); sb.pack(side='left', fill='y')
        s.log_box.insert('end', 'Ready. Choose the game and press Install.\n')
        s.log_box.configure(state='disabled')
        ttk.Label(root, text=HOWTO, wraplength=600, style='Sub.TLabel', justify='left').pack(anchor='w', pady=(8, 0))

    # ------------------------------------------------------------ pickers
    def pick_folder(s):
        p = filedialog.askdirectory(title='Choose the God of War Collection folder (contains PS3_GAME)')
        if p: s.game.set(os.path.normpath(p))

    def pick_iso(s):
        p = filedialog.askopenfilename(title='Choose the game ISO', filetypes=[('Disc image', '*.iso'), ('All files', '*.*')])
        if p:
            s.game.set(os.path.normpath(p))
            if not s.dest.get(): s.dest.set(installer.iso_default_dest(p))

    def pick_dest(s):
        p = filedialog.askdirectory(title='Where to extract the game')
        if p: s.dest.set(os.path.normpath(p))

    def pick_emu(s):
        p = filedialog.askdirectory(title='Choose the RPCS3 folder (contains rpcs3.exe)')
        if p: s.emu.set(os.path.normpath(p))

    # ------------------------------------------------------------ status
    def is_iso(s):
        return s.game.get().lower().endswith('.iso') and os.path.isfile(s.game.get())

    def refresh(s):
        g = s.game.get().strip()
        if s.is_iso():
            s.dest_row.pack(fill='x', pady=(6, 0), before=s.game_lbl)
            s._status(s.game_lbl, s.game_status, 'ISO image: it will be extracted to a folder first '
                      '(RPCS3 then runs the game from that folder: File > Boot Game or Add Games).', 'Sub')
        else:
            s.dest_row.pack_forget()
            if not g:
                s._status(s.game_lbl, s.game_status, 'Choose the game folder or an ISO image.', 'Sub')
            else:
                try:
                    u = installer.find_usrdir(g)
                    info = installer.game_info(u)
                    st = installer.status(u)
                    ok = info.get('TITLE_ID') == installer.TITLE
                    s.btn_install.configure(text='Reinstall' if st == 'installed' else 'Install')
                    s._status(s.game_lbl, s.game_status,
                              f'{info.get("TITLE", "?")} [{info.get("TITLE_ID", "?")}]  -  mod {st}'
                              + ('' if ok else '  -  only BCES00791 is supported'), 'Ok' if ok else 'Warn')
                    if not s.emu.get():
                        c = rpcs3.candidates(g)
                        if c: s.emu.set(c[0])
                except Exception as e:
                    s._status(s.game_lbl, s.game_status, str(e), 'Warn')
        r = s.emu.get().strip()
        if not r:
            s._status(s.emu_lbl, s.emu_status, 'Choose the RPCS3 folder so the patch can be added automatically '
                      '(optional: without it only the game files are prepared).', 'Sub')
        elif not rpcs3.is_rpcs3(r):
            s._status(s.emu_lbl, s.emu_status, 'This does not look like an RPCS3 folder.', 'Warn')
        else:
            v = rpcs3.update_version(r)
            on = rpcs3.patch_installed(r)
            if v == '01.01':
                s._status(s.emu_lbl, s.emu_status, 'Update 01.01 installed.' + ('  Patch added.' if on else ''), 'Ok')
            else:
                s._status(s.emu_lbl, s.emu_status, ('Update 01.01 for BCES00791 not found. ' if v is None else f'Installed update is {v}. ')
                          + 'The patch needs update 01.01: install it in RPCS3 and start the game once.', 'Warn')

    @staticmethod
    def _status(lbl, var, text, kind):
        var.set(text); lbl.configure(style=f'{kind}.TLabel')

    # ------------------------------------------------------------ actions
    def log(s, text):
        s.q.put(('log', text))

    def _poll(s):
        try:
            while True:
                kind, val = s.q.get_nowait()
                if kind == 'log':
                    s.log_box.configure(state='normal'); s.log_box.insert('end', val + '\n')
                    s.log_box.see('end'); s.log_box.configure(state='disabled')
                elif kind == 'progress':
                    s.pbar['value'] = val
                elif kind == 'done':
                    s.busy = False
                    for w in (s.btn_install, s.btn_remove): w.state(['!disabled'])
                    s.refresh()
                    ok, msg = val
                    (messagebox.showinfo if ok else messagebox.showerror)(APP, msg)
        except queue.Empty:
            pass
        s.after(100, s._poll)

    def _run(s, fn):
        if s.busy: return
        s.busy = True
        for w in (s.btn_install, s.btn_remove): w.state(['disabled'])
        s.pbar['value'] = 0
        s.settings.update(game=s.game.get(), iso_dest=s.dest.get(), rpcs3=s.emu.get()); save_settings(s.settings)

        def work():
            try:
                msg = fn()
                s.q.put(('done', (True, msg)))
            except installer.InstallError as e:
                s.log('ERROR: ' + str(e)); s.q.put(('done', (False, str(e))))
            except Exception as e:
                s.log(traceback.format_exc()); s.q.put(('done', (False, f'Unexpected error: {e}')))
        threading.Thread(target=work, daemon=True).start()

    def _emu(s):
        r = s.emu.get().strip()
        return r if r and rpcs3.is_rpcs3(r) else None

    def do_install(s):
        g = s.game.get().strip()
        if not g:
            messagebox.showwarning(APP, 'Choose the game folder or ISO first.'); return
        iso = s.is_iso(); dest = s.dest.get().strip()
        if iso and not dest:
            messagebox.showwarning(APP, 'Choose where to extract the ISO.'); return
        emu = s._emu()
        prog = lambda x: s.q.put(('progress', x))

        def fn():
            if iso:
                u = installer.extract_iso(g, dest, log=s.log,
                                          progress=lambda f, p: s.q.put(('progress', f * 0.6)))
                s.q.put(('log', 'ISO extracted.'))
                s.after(0, lambda: s.game.set(os.path.dirname(os.path.dirname(u))))
                step = lambda x: prog(0.6 + 0.4 * x)
            else:
                u = installer.find_usrdir(g); step = prog
            installer.install(u, emu, log=s.log, progress=step)
            return ('Installed.\n\n' + HOWTO) if emu else \
                ('Game files are ready.\n\nNo RPCS3 folder was chosen, so add the patch yourself: '
                 'copy the entries from patches/imported_patch.yml of this tool into RPCS3.')
        s._run(fn)

    def do_uninstall(s):
        g = s.game.get().strip()
        if not g or s.is_iso():
            messagebox.showwarning(APP, 'Choose the game folder the mod was installed into.'); return
        emu = s._emu()
        if not messagebox.askyesno(APP, 'Remove the mod and restore the original game files?'): return

        def fn():
            installer.uninstall(installer.find_usrdir(g), emu, log=s.log)
            s.q.put(('progress', 1.0))
            return 'The mod was removed. The game files are original again.'
        s._run(fn)


def main():
    if sys.platform == 'win32':
        try:
            import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    App().mainloop()
