import queue
import tkinter as tk
from tkinter import ttk, messagebox

from bot import MAX_SESSION_MINUTES


class BotGUI:
    """
    Tkinter GUI that lives on the main thread only.
    Communicates with CocBot via a thread-safe queue.
    """

    def __init__(self, root: tk.Tk, bot, msg_queue: queue.Queue):
        self.root = root
        self.bot = bot
        self.msg_queue = msg_queue

        self.root.title("COC Auto Farm")
        self.root.geometry("520x680")
        self.root.minsize(470, 600)

        self._build_ui()
        self._poll_queue()

    def _number_field(self, parent, label, row, value):
        ttk.Label(parent, text=label).grid(column=1, row=row, sticky=tk.W)
        var = tk.IntVar(value=value)
        ttk.Entry(parent, width=10, textvariable=var).grid(
            column=2, row=row, sticky=(tk.W, tk.E)
        )
        return var

    def _build_ui(self):
        mainframe = ttk.Frame(self.root, padding="10 10 10 10")
        mainframe.grid(column=0, row=0, sticky=(tk.N, tk.W, tk.E, tk.S))
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        # --- Thresholds (what to look for) ---
        ttk.Label(mainframe, text="--- Thresholds (attack if above) ---").grid(
            column=1, row=0, columnspan=2, sticky=tk.W, pady=(0, 5)
        )
        self.min_gold = self._number_field(mainframe, "Min Gold", 1, 500000)
        self.min_elixir = self._number_field(mainframe, "Min Elixir", 2, 500000)
        self.min_dark = self._number_field(mainframe, "Min Dark Elixir", 3, 0)

        # --- Goals (stop when totals reach) ---
        ttk.Label(mainframe, text="--- Goals (stop farm when reached) ---").grid(
            column=1, row=4, columnspan=2, sticky=tk.W, pady=(10, 5)
        )
        self.goal_gold = self._number_field(mainframe, "Total Gold", 5, 20000000)
        self.goal_elixir = self._number_field(mainframe, "Total Elixir", 6, 20000000)
        self.goal_dark = self._number_field(mainframe, "Total Dark Elixir", 7, 0)

        # --- Session length ---
        self.max_minutes = self._number_field(
            mainframe, f"Max run (min, 1-{MAX_SESSION_MINUTES})", 8, 90
        )

        # --- Controls ---
        ctrl_frame = ttk.Frame(mainframe)
        ctrl_frame.grid(column=1, row=9, columnspan=2, pady=(15, 5), sticky=(tk.W, tk.E))

        self.start_btn = ttk.Button(ctrl_frame, text="Start Farm", command=self._on_start)
        self.start_btn.pack(side=tk.LEFT, padx=(0, 10))

        self.stop_btn = ttk.Button(ctrl_frame, text="Stop Farm (F12)", command=self._on_stop)
        self.stop_btn.pack(side=tk.LEFT)
        self.stop_btn.config(state="disabled")

        # --- Status ---
        self.status_var = tk.StringVar(value="Idle")
        ttk.Label(mainframe, text="Status:").grid(column=1, row=10, sticky=tk.W, pady=(10, 0))
        ttk.Label(mainframe, textvariable=self.status_var).grid(
            column=2, row=10, sticky=(tk.W, tk.E), pady=(10, 0)
        )

        # --- Stats dashboard ---
        dash = ttk.LabelFrame(mainframe, text="Session stats", padding="8 4 8 4")
        dash.grid(column=1, row=11, columnspan=2, sticky=(tk.W, tk.E), pady=(10, 0))
        self.stat_vars = {}
        for i, (key, label) in enumerate([
            ("time", "Running"),
            ("raids", "Raids"),
            ("damage", "Avg damage"),
            ("gold", "Gold"),
            ("elixir", "Elixir"),
            ("dark", "Dark Elixir"),
        ]):
            ttk.Label(dash, text=label + ":").grid(column=0, row=i, sticky=tk.W)
            var = tk.StringVar(value="-")
            ttk.Label(dash, textvariable=var).grid(column=1, row=i, sticky=tk.W, padx=(8, 0))
            self.stat_vars[key] = var

        # --- Log viewer ---
        ttk.Label(mainframe, text="Log:").grid(
            column=1, row=12, columnspan=2, sticky=tk.W, pady=(10, 0)
        )
        log_frame = ttk.Frame(mainframe)
        log_frame.grid(column=1, row=13, columnspan=2, sticky=(tk.N, tk.W, tk.E, tk.S), pady=(0, 5))
        mainframe.rowconfigure(13, weight=1)
        mainframe.columnconfigure(2, weight=1)

        self.log_text = tk.Text(log_frame, height=10, wrap=tk.WORD, state="disabled")
        vsb = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=vsb.set)

        self.log_text.grid(column=0, row=0, sticky=(tk.N, tk.S, tk.E, tk.W))
        vsb.grid(column=1, row=0, sticky=(tk.N, tk.S))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

    def _on_start(self):
        try:
            targets = (
                self.min_gold.get(),
                self.min_elixir.get(),
                self.min_dark.get(),
            )
            goals = (
                self.goal_gold.get(),
                self.goal_elixir.get(),
                self.goal_dark.get(),
            )
            minutes = self.max_minutes.get()
        except tk.TclError:
            messagebox.showerror(
                "Invalid number", "Every threshold, goal and the run time must be a whole number."
            )
            return
        if not 1 <= minutes <= MAX_SESSION_MINUTES:
            messagebox.showerror(
                "Invalid run time", f"Max run must be 1 to {MAX_SESSION_MINUTES} minutes."
            )
            return
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.status_var.set("starting...")
        self.bot.start(targets, goals, minutes)

    def _on_stop(self):
        self.stop_btn.config(state="disabled")
        self.bot.stop()

    def _log(self, text: str):
        self.log_text.config(state="normal")
        self.log_text.insert(tk.END, text + "\n")
        self.log_text.see(tk.END)
        self.log_text.config(state="disabled")

    def _show_stats(self, s: dict):
        v = self.stat_vars
        v["time"].set(f"{s['elapsed_min']} min")
        v["raids"].set(
            f"{s['raids']}  ({s['success']} ok / {s['failed']} failed)  "
            f"skipped {s['skipped']}"
        )
        v["damage"].set(f"{s['avg_damage']}%")
        v["gold"].set(f"{s['gold']:,}  ({s['gold_h']:,}/h)")
        v["elixir"].set(f"{s['elixir']:,}  ({s['elixir_h']:,}/h)")
        v["dark"].set(f"{s['delixir']:,}  ({s['delixir_h']:,}/h)")

    def _poll_queue(self):
        """Drain the bot queue every 150ms on the main thread."""
        try:
            while True:
                msg = self.msg_queue.get_nowait()
                mtype = msg.get("type")

                if mtype == "log":
                    self._log(msg.get("text", ""))

                elif mtype == "status":
                    state = msg.get("state", "unknown")
                    self.status_var.set(state)
                    if state in ("stopped", "error"):
                        self.start_btn.config(state="normal")
                        self.stop_btn.config(state="disabled")
                        self.root.deiconify()
                    elif state == "running":
                        self.start_btn.config(state="disabled")
                        self.stop_btn.config(state="normal")
                        # Keep the window visible so Stop Farm stays clickable.
                        self.status_var.set("running - press F12 or Stop Farm")

                elif mtype == "alert":
                    messagebox.showinfo("Bot Alert", msg.get("text", ""))

                elif mtype == "stats":
                    self._show_stats(msg.get("data", {}))
        except queue.Empty:
            pass
        finally:
            self.root.after(150, self._poll_queue)
