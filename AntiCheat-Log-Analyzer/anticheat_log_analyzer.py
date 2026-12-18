import csv
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

PATTERNS = [
    ("Movement", re.compile(r"velocity|prediction|movement|position|simulation|speed", re.I)),
    ("Rotation", re.compile(r"rotation|aim|look|yaw|pitch", re.I)),
    ("Placement", re.compile(r"place|scaffold|block|fast.?place|multi.?place", re.I)),
    ("Network/Lag", re.compile(r"ping|latency|transaction|keep.?alive|timeout|lag|packet", re.I)),
]

class Analyzer(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Anti-Cheat Log Analyzer")
        self.geometry("980x650")
        self.minsize(760, 480)
        self.rows = []
        bar = ttk.Frame(self, padding=10)
        bar.pack(fill="x")
        ttk.Button(bar, text="Open log file", command=self.open_file).pack(side="left")
        ttk.Button(bar, text="Export CSV", command=self.export_csv).pack(side="left", padx=8)
        self.status = tk.StringVar(value="Open a server Anti-Cheat log (.log, .txt).")
        ttk.Label(bar, textvariable=self.status).pack(side="left", padx=12)
        cols = ("line", "category", "signal", "text")
        self.table = ttk.Treeview(self, columns=cols, show="headings")
        for col, title, width in [
            ("line", "Line", 65), ("category", "Category", 135),
            ("signal", "Matched signal", 180), ("text", "Log entry", 560)
        ]:
            self.table.heading(col, text=title)
            self.table.column(col, width=width, anchor="w")
        self.table.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.table.bind("<Double-1>", self.show_entry)

    def classify(self, line):
        for category, pattern in PATTERNS:
            match = pattern.search(line)
            if match:
                return category, match.group(0)
        return "Other", ""

    def open_file(self):
        path = filedialog.askopenfilename(filetypes=[("Log files", "*.log *.txt"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except OSError as exc:
            messagebox.showerror("Read error", str(exc))
            return
        self.rows.clear()
        self.table.delete(*self.table.get_children())
        for number, raw in enumerate(lines, 1):
            text = raw.strip()
            if not text:
                continue
            category, signal = self.classify(text)
            if category != "Other":
                row = (number, category, signal, text)
                self.rows.append(row)
                self.table.insert("", "end", values=row)
        self.status.set(f"{len(self.rows)} candidate entries from {len(lines)} lines. Review manually; matches are not proof of cheating.")

    def show_entry(self, _event):
        selected = self.table.selection()
        if selected:
            values = self.table.item(selected[0], "values")
            messagebox.showinfo(f"Log line {values[0]}", values[3])

    def export_csv(self):
        if not self.rows:
            messagebox.showinfo("Nothing to export", "Open a log containing matching entries first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["line", "category", "matched_signal", "log_entry"])
                writer.writerows(self.rows)
            self.status.set(f"Exported {len(self.rows)} entries.")
        except OSError as exc:
            messagebox.showerror("Export error", str(exc))

if __name__ == "__main__":
    Analyzer().mainloop()
