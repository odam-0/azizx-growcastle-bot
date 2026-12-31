"""Counts what the bot did since it was started."""
import collections
import time

NAMES = ["cycles", "returns to battle", "chests", "repairs", "diamond upgrades", "diamond games", "freeze warnings"]


class Session:
    def __init__(self):
        self.started = time.time()
        self.counts = collections.Counter()

    def add(self, name):
        if name not in NAMES:
            raise ValueError(name)
        self.counts[name] += 1

    def summary(self):
        minutes = int(time.time() - self.started) // 60
        parts = [f"{minutes // 60} h {minutes % 60} min"]
        parts += [f"{self.counts[name]} {name}" for name in NAMES if self.counts[name] or name == "cycles"]
        return ", ".join(parts)
