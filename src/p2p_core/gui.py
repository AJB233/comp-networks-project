"""Styled Tkinter window for the P2P file-transfer app.

Uses the same PeerDiscovery and FileTransfer classes as the command-line menu
in main.py, so it does not change how the network code works.

Run from the repository root:
    PYTHONPATH=src python3 -m p2p_core.gui                 (Mac / Linux)
    $env:PYTHONPATH="src"; python -m p2p_core.gui          (Windows PowerShell)
"""
from datetime import datetime
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .discovery import PeerDiscovery
from .transfer import FileTransfer
from .utils import get_local_ip

BROADCAST_PORT = 50000
TCP_PORT = 50001
SAVE_DIR = "./received_files"
BROADCAST_EVERY = 3.0   # seconds
TICK_MS = 500           # how often the window refreshes

# Color palette (Slate Dark + AirDrop Blue)
BG = "#0F172A"
SURFACE = "#1E293B"
INPUT_BG = "#0B1220"
BORDER = "#334155"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"
ACCENT = "#3B82F6"
ACCENT_HOVER = "#2563EB"
SUCCESS = "#22C55E"
ERROR = "#EF4444"

class App:
    def __init__(self, root: tk.Tk, handle: str):
        self.root = root
        self.handle = handle
        self.my_ip = get_local_ip()
        self.results = queue.Queue()      # worker threads -> window
        self.sending = False
        self.peer_ips = []                # parallel to the listbox rows
        self.seen_files = set()           # (name, size, mtime) already announced
        self.pending_files = {}           # name -> signature, waiting to settle
        self.transfer_progress = (0, 0)   # (bytes_sent, total_bytes)

        self.discovery = PeerDiscovery(BROADCAST_PORT, handle)
        self.transfer = FileTransfer(TCP_PORT, SAVE_DIR, sender_name=handle)
        self.stop_broadcast = threading.Event()

        self._configure_styles()
        self._build_window()
        self._start_network()
        self._remember_existing_files()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(TICK_MS, self._tick)

    # ---------- theme & styling --------
    def _configure_styles(self):
        self.root.configure(bg=BG)
        style = ttk.Style(self.root)
        style.theme_use("clam")

        style.configure("App.TFrame", background=BG)
        style.configure("Card.TFrame", background=SURFACE)

        style.configure(
            "Title.TLabel",
            background=BG,
            foreground=TEXT,
            font=("Segoe UI", 14, "bold"),
        )
        style.configure(
            "Sub.TLabel",
            background=BG,
            foreground=MUTED,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Online.TLabel",
            background=BG,
            foreground=SUCCESS,
            font=("Segoe UI", 9, "bold"),
        )
        style.configure(
            "Section.TLabel",
            background=SURFACE,
            foreground=TEXT,
            font=("Segoe UI", 10, "bold"),
        )
        style.configure(
            "CardMuted.TLabel",
            background=SURFACE,
            foreground=MUTED,
            font=("Segoe UI", 9),
        )

        style.configure(
            "Dark.TEntry",
            fieldbackground=INPUT_BG,
            foreground=TEXT,
            insertcolor=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            padding=(8, 6),
        )

        style.configure(
            "Accent.TButton",
            background=ACCENT,
            foreground=TEXT,
            borderwidth=0,
            focusthickness=0,
            padding=(14, 10),
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Accent.TButton",
            background=[("active", ACCENT_HOVER), ("disabled", BORDER)],
            foreground=[("disabled", MUTED)],
        )

        style.configure(
            "Accent.Horizontal.TProgressbar",
            troughcolor=INPUT_BG,
            background=ACCENT,
            bordercolor=SURFACE,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=6,
        )

        style.configure(
            "Dark.Vertical.TScrollbar",
            background=BORDER,
            troughcolor=INPUT_BG,
            bordercolor=INPUT_BG,
            arrowcolor=MUTED,
        )

    # ---------- window layout ----------
    def _build_window(self):
        self.root.title("P2P AirDrop")
        self.root.geometry("540x600")
        self.root.minsize(480, 520)

        outer = ttk.Frame(self.root, style="App.TFrame", padding = 18)
        outer.pack(fill="both", expand=True)

        # Header
        header = ttk.Frame(outer, style="App.TFrame")
        header.pack(fill="x", pady=(0,14))
        ttk.Label(header, text="P2P AirDrop", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="● LAN Active", style="Online.TLabel").pack(side="right")

        ttk.Label(
            outer,
            text=f"Signed in as {self.handle}  •  {self.my_ip}",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(0, 12))

        # Peers Card
        peers_card = ttk.Frame(outer, style="Card.TFrame", padding=14)
        peers_card.pack(fill="x", pady=(0, 12))

        ttk.Label(peers_card, text="Nearby Computers", style="Section.TLabel").pack(
            anchor="w", pady=(0, 8)
        )

        list_container = ttk.Frame(peers_card, style="Card.TFrame")
        list_container.pack(fill="x")

        self.listbox = tk.Listbox(
            list_container,
            height=6,
            exportselection=False,
            bg=INPUT_BG,
            fg=TEXT,
            selectbackground=ACCENT,
            selectforeground=TEXT,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            highlightthickness=1,
            bd=0,
            activestyle="none",
            font=("Segoe UI", 10),
        )
        self.listbox.pack(fill="x")

        self.empty_hint = ttk.Label(
            list_container,
            text="Scanning local network... peers appear within a few seconds.",
            style="CardMuted.TLabel",
        )
        self.empty_hint.pack(anchor="w", pady=(6, 0))

        # Manual IP + Send Controls
        ip_row = ttk.Frame(peers_card, style="Card.TFrame")
        ip_row.pack(fill="x", pady=(12, 10))
        ttk.Label(ip_row, text="Direct IP (optional):", style="CardMuted.TLabel").pack(
            side="left"
        )
        self.ip_entry = ttk.Entry(ip_row, width=20, style="Dark.TEntry")
        self.ip_entry.pack(side="left", padx=(8, 0), fill="x", expand=True)

        self.send_btn = ttk.Button(
            peers_card,
            text="Choose File & Send",
            style="Accent.TButton",
            cursor="hand2",
            command=self.on_send,
        )
        self.send_btn.pack(fill="x", pady=(0, 8))

        self.progress = ttk.Progressbar(
            peers_card,
            mode="determinate",
            maximum=100,
            value=0,
            style="Accent.Horizontal.TProgressbar",
        )
        self.progress.pack(fill="x")

        self.progress_label = ttk.Label(
            peers_card,
            text="",
            style="CardMuted.TLabel",
        )
        self.progress_label.pack(anchor="w", pady=(4,0))

        # Activity Card
        log_card = ttk.Frame(outer, style="Card.TFrame", padding=14)
        log_card.pack(fill="both", expand=True)

        ttk.Label(log_card, text="Transfer Activity", style="Section.TLabel").pack(
            anchor="w", pady=(0, 8)
        )

        log_frame = ttk.Frame(log_card, style="Card.TFrame")
        log_frame.pack(fill="both", expand=True)

        self.log_box = tk.Text(
            log_frame,
            height=8,
            state="disabled",
            wrap="word",
            bg=INPUT_BG,
            fg=TEXT,
            insertbackground=TEXT,
            highlightbackground=BORDER,
            highlightthickness=1,
            bd=0,
            padx=8,
            pady=6,
            font=("Consolas", 9),
        )
        self.log_box.tag_configure("time", foreground=MUTED)
        self.log_box.tag_configure("info", foreground=TEXT)
        self.log_box.tag_configure("success", foreground=SUCCESS)
        self.log_box.tag_configure("error", foreground=ERROR)

        scroll = ttk.Scrollbar(
            log_frame,
            command=self.log_box.yview,
            style="Dark.Vertical.TScrollbar",
        )
        self.log_box.configure(yscrollcommand=scroll.set)
        self.log_box.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        # Footer
        self.status = ttk.Label(
            outer,
            text=f"Save folder: {os.path.abspath(SAVE_DIR)}",
            style="Sub.TLabel",
        )
        self.status.pack(anchor="w", pady=(10, 0))

    def log(self, text: str, level: str = "info"):
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{stamp}] ", "time")
        self.log_box.insert("end", text + "\n", level)
        self.log_box.see("end")
        self.log_box.configure(state="disabled")
       
    # ---------- network start / stop ----------
    def _start_network(self):
        self.discovery.start_listening()
        self.transfer.start_server()

        def broadcast_loop():
            while not self.stop_broadcast.is_set():
                try:
                    self.discovery.broadcast_presence()
                except OSError:
                    pass  # network briefly unavailable; try again next round
                self.stop_broadcast.wait(BROADCAST_EVERY)

        threading.Thread(target=broadcast_loop, daemon=True).start()
        self.log("Started. Waiting for other computers on this network.")

    def close(self):
        self.stop_broadcast.set()
        self.discovery.stop()
        self.transfer.stop()
        self.root.destroy()

    # ---------- sending ----------
    def _target_ip(self):
        typed = self.ip_entry.get().strip()
        if typed:
            return typed
        sel = self.listbox.curselection()
        if sel and sel[0] < len(self.peer_ips):
            return self.peer_ips[sel[0]]
        return None

    def on_send(self):
        if self.sending:
            return
        ip = self._target_ip()
        if not ip:
            messagebox.showinfo("Pick a computer",
                                "Click a computer in the list, or type its IP address first.")
            return
        path = filedialog.askopenfilename(title="Choose a file to send")
        if not path:
            return
        self.sending = True
        self.transfer_progress = (0,0)
        self.send_btn.state(["disabled"])
        self.progress["value"] = 0
        self.progress_label.configure(text="Hashing file before transfer...")
        self.log(f"Sending {os.path.basename(path)} to {ip}...", "info")

        def on_progress(sent: int, total: int):
            self.transfer_progress = (sent, total)

        def worker():
            ok = self.transfer.send_file(ip, path)
            self.results.put((ok, os.path.basename(path), ip))

        threading.Thread(target=worker, daemon=True).start()
        self._poll_progress()

    # ---------- periodic refresh ----------
    def _tick(self):
        self._refresh_peers()
        self._check_send_results()
        self._check_received_files()
        self.root.after(TICK_MS, self._tick)

    def _refresh_peers(self):
        peers = self.discovery.get_active_peers()   # {ip: name}
        ips = sorted(peers)
        if ips == self.peer_ips:
            return
        selected_ip = None
        sel = self.listbox.curselection()
        if sel and sel[0] < len(self.peer_ips):
            selected_ip = self.peer_ips[sel[0]]
        self.peer_ips = ips
        self.listbox.delete(0, "end")
        for ip in ips:
            self.listbox.insert("end", f"{peers[ip]}  ({ip})")
        if selected_ip in ips:
            self.listbox.selection_set(ips.index(selected_ip))
        if ips:
            self.empty_hint.pack_forget()
        else:
            self.empty_hint.pack(anchor="w")

    def _check_send_results(self):
        try:
            while True:
                ok, name, ip = self.results.get_nowait()
                self.sending = False
                self.progress["value"] = 100 if ok else 0
                self.progress_label.configure(
                    text="Transfer complete (SHA-256 verified)" if ok else "Transfer failed"
                )
                self.send_btn.state(["!disabled"])
                if ok:
                    self.log(f"Sent {name} to {ip}.")
                else:
                    self.log(f"Could not send {name} to {ip}. "
                             "Check the IP address and that the other app is running.")
                    messagebox.showerror("Transfer failed",
                                         f"Could not send {name} to {ip}.")
        except queue.Empty:
            pass

    # ---------- announcing received files ----------
    def _signature(self, path):
        st = os.stat(path)
        return (st.st_size, st.st_mtime_ns)

    def _remember_existing_files(self):
        if os.path.isdir(SAVE_DIR):
            for name in os.listdir(SAVE_DIR):
                path = os.path.join(SAVE_DIR, name)
                if os.path.isfile(path):
                    self.seen_files.add((name, self._signature(path)))

    def _check_received_files(self):
        """A file counts as received once its size stops changing between ticks."""
        if not os.path.isdir(SAVE_DIR):
            return
        present = set(os.listdir(SAVE_DIR))
        for name in list(self.pending_files):
            if name not in present:               # failed transfer deletes the file
                del self.pending_files[name]
        for name in present:
            path = os.path.join(SAVE_DIR, name)
            try:
                sig = self._signature(path)
            except OSError:
                continue
            if (name, sig) in self.seen_files:
                continue
            if self.pending_files.get(name) == sig:
                self.seen_files.add((name, sig))
                del self.pending_files[name]
                self.log(f"Received {name} ({sig[0]:,} bytes).")
            else:
                self.pending_files[name] = sig

    def _poll_progress(self):
        if not self.sending:
            return
        sent, total = self.transfer_progress
        if total > 0:
            pct = min(100.0, (sent / total) * 100)
            self.progress["value"] = pct
            if sent >= total:
                self.progress_label.configure(
                    text="100.0%  •  Verifying SHA-256 checksum..."
                )
            else:
                sent_mb = sent / (1024 * 1024)
                total_mb = total / (1024 * 1024)
                self.progress_label.configure(
                    text=f"{pct:.1f}%  ({sent_mb:.1f} / {total_mb:.1f} MB)"
                )
        self.root.after(50, self._poll_progress)


def main():
    root = tk.Tk()
    root.withdraw()
    handle = simpledialog.askstring("P2P AirDrop", "Enter your display name:", parent=root)
    if not handle or not handle.strip():
        return
    root.deiconify()
    App(root, handle.strip())
    root.mainloop()


if __name__ == "__main__":
    main()
