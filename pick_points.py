"""Window for setting the hero positions (python growcastle_bot.py --pick).

It shows a screenshot of the game. Click the heroes in the order they should be cast;
"Save" writes them to config.json as tap_points and leaves the other settings alone.
"""
import json
import os
import re

from settings import CONFIG_PATH, HEIGHT, WIDTH, read_config

HELP = "Click your heroes in the order they should be cast. Leave Smith II out."


def save(points, path=CONFIG_PATH):
    cfg = read_config(path)
    cfg["tap_points"] = [list(p) for p in points]
    text = json.dumps(cfg, indent=2, ensure_ascii=False)
    text = re.sub(r"\[\s+(\d+),\s+(\d+)\s+\]", r"[\1, \2]", text)  # one point, one line
    with open(path + ".new", "w", encoding="utf-8") as f:
        f.write(text + "\n")
    os.replace(path + ".new", path)


class Picker:
    """take() returns a new screenshot; old are the points used until now, shown in grey."""

    def __init__(self, root, take, old=(), path=CONFIG_PATH):
        import tkinter as tk
        self.root, self.take, self.old, self.path = root, take, list(old), path
        self.points = []
        self.saved = False
        root.title("Hero positions")
        root.resizable(False, False)
        self.canvas = tk.Canvas(root, width=WIDTH, height=HEIGHT, highlightthickness=0, cursor="crosshair")
        self.canvas.pack()
        bar = tk.Frame(root)
        bar.pack(fill="x", padx=8, pady=6)
        self.text = tk.Label(bar, text=HELP)
        self.text.pack(side="left")
        self.save_button = tk.Button(bar, text="Save", width=10, command=self.finish)
        self.save_button.pack(side="right")
        tk.Button(bar, text="Undo", width=10, command=self.undo).pack(side="right", padx=6)
        tk.Button(bar, text="New picture", width=12, command=self.refresh).pack(side="right")
        self.canvas.bind("<Button-1>", lambda e: self.add(e.x, e.y))
        self.canvas.bind("<Button-3>", lambda e: self.undo())
        root.bind("<Control-z>", lambda e: self.undo())
        root.bind("<Escape>", lambda e: root.destroy())
        self.refresh()

    def refresh(self):
        from PIL import ImageTk
        # The picture is always 1280x720, so a click already is a config.json coordinate.
        self.photo = ImageTk.PhotoImage(self.take().resize((WIDTH, HEIGHT)), master=self.root)
        self.draw()

    def add(self, x, y):
        if 0 <= x < WIDTH and 0 <= y < HEIGHT:
            self.points.append((x, y))
            self.draw()

    def undo(self):
        if self.points:
            self.points.pop()
            self.draw()

    def draw(self):
        c = self.canvas
        c.delete("all")
        c.create_image(0, 0, image=self.photo, anchor="nw")
        if not self.points:
            for x, y in self.old:
                c.create_oval(x - 6, y - 6, x + 6, y + 6, fill="#888888", outline="white")
        for i, (x, y) in enumerate(self.points, 1):
            c.create_oval(x - 12, y - 12, x + 12, y + 12, fill="#c62828", outline="white", width=2)
            c.create_text(x, y, text=str(i), fill="white", font=("Segoe UI", 10, "bold"))
        self.save_button.config(state="normal" if self.points else "disabled")

    def finish(self):
        if self.points:
            save(self.points, self.path)
            self.saved = True
            self.root.destroy()


def run(take, old=()):
    """Returns the new points, or None when the window was closed without saving."""
    import tkinter as tk
    root = tk.Tk()
    picker = Picker(root, take, old)
    root.mainloop()
    return picker.points if picker.saved else None
