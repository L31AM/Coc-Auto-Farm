"""Session statistics for the GUI dashboard and the raids.csv log."""

import csv
import os
import time

from attack_logic import SUCCESS

CSV_FIELDS = ["time", "result", "damage", "gold", "elixir", "dark", "seconds"]


class SessionStats:
    def __init__(self, start):
        self.start = start
        self.raids = []  # one dict per finished raid
        self.skipped = 0

    def record_skip(self):
        self.skipped += 1

    def record_raid(self, result, damage, gold, elixir, dark, seconds):
        row = {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "result": result,
            "damage": damage,
            "gold": gold,
            "elixir": elixir,
            "dark": dark,
            "seconds": round(seconds, 1),
        }
        self.raids.append(row)
        return row

    @property
    def totals(self):
        return {
            "gold": sum(r["gold"] for r in self.raids),
            "elixir": sum(r["elixir"] for r in self.raids),
            "delixir": sum(r["dark"] for r in self.raids),
        }

    def summary(self, now):
        """Numbers shown on the dashboard."""
        elapsed = max(0.0, now - self.start)
        hours = elapsed / 3600
        totals = self.totals
        wins = sum(1 for r in self.raids if r["result"] == SUCCESS)
        damages = [r["damage"] for r in self.raids]

        def per_hour(v):
            return int(v / hours) if hours > 0 else 0

        return {
            "raids": len(self.raids),
            "success": wins,
            "failed": len(self.raids) - wins,
            "skipped": self.skipped,
            "avg_damage": round(sum(damages) / len(damages)) if damages else 0,
            "elapsed_min": int(elapsed // 60),
            **totals,
            "gold_h": per_hour(totals["gold"]),
            "elixir_h": per_hour(totals["elixir"]),
            "delixir_h": per_hour(totals["delixir"]),
        }


def append_raid_csv(path, row):
    """Append one raid to ``path``, writing the header on a new file."""
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(row)
