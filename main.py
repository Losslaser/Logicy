import ast, glob, json, os, runpy, shutil, sys, time, tkinter as tk
from tkinter import messagebox

BASE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
SAVES = os.path.join(BASE, "saves")
THEMES = {
    "dark": dict(bg="#11131a", panel="#1b1f2a", fg="#e8ebf2", grid="#252a37",
                 part="#252b3a", line="#9aa4bd", on="#35e08a", accent="#6c8cff"),
    "light": dict(bg="#f7f8fc", panel="#e9ecf5", fg="#1c2030", grid="#e1e4ee",
                  part="#ffffff", line="#59627a", on="#0fae60", accent="#3d5fe0"),
}
GATES = ["AND", "OR", "NOT", "NAND", "NOR", "XOR", "XNOR"]
TABS = {"Gates": GATES, "Input": ["Button", "Switch", "Lever", "Battery"],
        "Output": ["LED", "Display"], "Misc": ["MCU", "Block-MCU"]}
W, H = 100, 70
VALUES = ["ON", "OFF", "A", "B", "not A", "not B", "A and B", "A or B", "A != B", "not X", "not Y"]
BLOCKS = {"set": ("#4c97ff", "X", "ON"), "if": ("#ffab19", "A", None),
          "else": ("#ffab19", None, None), "end": ("#ffab19", None, None),
          "wait": ("#9966ff", 5, None)}
SAFE = (ast.Module, ast.Assign, ast.If, ast.Name, ast.Load, ast.Store, ast.Constant,
        ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.BinOp, ast.Add, ast.Sub,
        ast.BitXor, ast.BitAnd, ast.BitOr, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.Gt)


def compile_code(text):
    """Only simple logic is allowed, so a shared save file can't run harmful code."""
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if not isinstance(node, SAFE):
            raise ValueError("Not allowed: " + type(node).__name__)
        if isinstance(node, ast.Constant) and not isinstance(node.value, (bool, int)):
            raise ValueError("Only numbers, True and False")
    return compile(tree, "mcu", "exec")


def run_blocks(blocks, env):
    def val(expr):
        return bool(eval(compile(expr.replace("ON", "True").replace("OFF", "False"), "b", "eval"),
                         {"__builtins__": {}}, env)) if expr in VALUES else False
    while True:
        stack = []
        for kind, a, b in blocks:
            if kind == "if":
                stack.append(val(a))
            elif kind == "else" and stack:
                stack[-1] = not stack[-1]
            elif kind == "end" and stack:
                stack.pop()
            elif all(stack):
                if kind == "set":
                    env[a] = val(b)
                elif kind == "wait":
                    for _ in range(int(a)):
                        yield
        yield


TERMS = """TERMS OF MODIFICATION (summary, see LICENSE.txt)

YOU MAY: play, share unchanged copies, and make mods as separate files in the mods folder.

YOU MAY NOT: change the source code, share changed versions, sell Logicy or mods, or claim Logicy as your own.

MODS MUST NOT: destroy or damage saves, steal data, or contain malware.

Mods that change saves MUST warn players before the program is entered."""


def modifies_saves(path):
    try:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        return any(isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "MODIFIES_SAVES"
                   and getattr(n.value, "value", False) is True for n in tree.body)
    except (OSError, SyntaxError, ValueError):
        return False


def load_mods(app):
    mods = sorted(glob.glob(os.path.join(BASE, "mods", "*.py")))
    if not mods:
        return
    names = "\n".join(os.path.basename(m) + ("  (CHANGES YOUR SAVES!)" if modifies_saves(m) else "")
                      for m in mods)
    if not messagebox.askyesno("Mod warning", "Load these mods?\n\n" + names +
                               "\n\nMods can change or delete files, including your saves. "
                               "Only load mods you trust.", default="no", icon="warning"):
        return
    if os.path.isdir(SAVES):
        shutil.copytree(SAVES, os.path.join(BASE, "backups", time.strftime("%Y%m%d-%H%M%S")))
    for m in mods:
        try:
            runpy.run_path(m)["register"]({"app": app, "themes": THEMES})
        except Exception as e:
            messagebox.showerror("Mod failed", f"{os.path.basename(m)}: {e}")
    app.menu()


class Logicy:
    def __init__(self, root):
        self.root = root
        root.title("Logicy")
        root.geometry("1100x700")
        self.cfg = dict(theme="dark", style="Engineering", grid=True, arrows=True)
        try:
            with open(os.path.join(BASE, "settings.json")) as f:
                self.cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.slot, self.canvas, self.tab = None, None, "Gates"
        root.protocol("WM_DELETE_WINDOW", lambda: (self.save(), root.destroy()))
        self.menu()
        self.tick()

    # ---------- screens ----------
    @property
    def c(self):
        return THEMES.get(self.cfg["theme"], THEMES["dark"])

    def button(self, parent, text, cmd, **kw):
        opts = dict(bg=self.c["part"], fg=self.c["fg"], activebackground=self.c["accent"],
                    relief="flat", padx=12, pady=6, font=("Segoe UI", 10), cursor="hand2")
        opts.update(kw)
        return tk.Button(parent, text=text, command=cmd, **opts)

    def clear_screen(self):
        for w in self.root.winfo_children():
            w.destroy()
        self.root.configure(bg=self.c["bg"])
        self.canvas = None

    def menu(self):
        self.save()
        self.slot = None
        self.clear_screen()
        tk.Label(self.root, text="Logicy", font=("Segoe UI", 40, "bold"),
                 bg=self.c["bg"], fg=self.c["accent"]).pack(pady=(70, 30))
        for n in range(1, 6):
            used = "saved" if os.path.exists(self.path(n)) else "empty"
            self.button(self.root, f"Save spot {n}   ({used})", lambda n=n: self.open(n),
                        width=30, pady=10).pack(pady=5)
        self.button(self.root, "⚙ Settings", self.settings).pack(pady=(20, 5))
        self.button(self.root, "⚖ Terms of Modification", lambda: messagebox.showinfo("Terms of Modification", TERMS)).pack()

    def path(self, n):
        return os.path.join(SAVES, f"slot{n}.json")

    def open(self, n):
        data = {"parts": [], "wires": [], "mode": "Beginner"}
        try:
            with open(self.path(n), encoding="utf-8") as f:
                data.update(json.load(f))
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            messagebox.showerror("Logicy", "This save file is damaged.")
            return
        self.slot, self.mode = n, data["mode"]
        self.parts = {p["id"]: p for p in data["parts"]}
        self.wires = data["wires"]
        for w in self.wires:
            if len(w) == 4:  # old save: flip ground wires and keep the old shape
                if w[1] == "-":
                    w[:] = [w[2], "-", w[0], "-"]
                a = self.pins(self.parts[w[0]]).get(w[1])
                b = self.pins(self.parts[w[2]]).get(w[3])
                mx = (a[0] + b[0]) / 2 if a and b else 0
                w += [[[mx, a[1]], [mx, b[1]]] if a and b else [], False]
        self.editor()

    def save(self):
        if self.slot is None:
            return
        os.makedirs(SAVES, exist_ok=True)
        with open(self.path(self.slot), "w", encoding="utf-8") as f:
            json.dump({"mode": self.mode, "parts": list(self.parts.values()),
                       "wires": self.wires}, f)

    def editor(self):
        self.clear_screen()
        self.out, self.run = {}, {}
        self.placing = self.pending = self.drag = self.held = self.bend = None
        self.bends = []
        self.mouse = (0, 0)
        top = tk.Frame(self.root, bg=self.c["panel"])
        top.pack(fill="x")
        self.button(top, "← Menu", self.menu).pack(side="left", padx=3, pady=4)
        self.button(top, "Save", self.save).pack(side="left", padx=3)
        self.button(top, "Clear", self.clear_all).pack(side="left", padx=3)
        self.button(top, f"Mode: {self.mode}", self.toggle_mode,
                    bg=self.c["accent"], fg="white").pack(side="left", padx=3)
        self.button(top, "⚙ Settings", self.settings).pack(side="right", padx=3)
        style = self.button(top, "", None)

        def label():
            style.config(text="New traces: " + ("Curved" if self.cfg.get("curved") else "Straight"))

        def flip():
            self.cfg["curved"] = not self.cfg.get("curved")
            label()
        style.config(command=flip)
        label()
        style.pack(side="left", padx=3)
        side = tk.Frame(self.root, bg=self.c["panel"], width=190)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tabs = tk.Frame(side, bg=self.c["panel"])
        tabs.pack(fill="x")
        for i, name in enumerate(TABS):
            self.button(tabs, name, lambda n=name: self.set_tab(n), padx=2,
                        bg=self.c["accent" if name == self.tab else "part"]
                        ).grid(row=i // 2, column=i % 2, sticky="ew", padx=2, pady=2)
        tabs.columnconfigure((0, 1), weight=1)
        for kind in TABS[self.tab]:
            self.button(side, kind, lambda k=kind: setattr(self, "placing", k)
                        ).pack(fill="x", padx=10, pady=3)
        self.status = tk.Label(side, bg=self.c["panel"], fg=self.c["fg"], wraplength=170,
                               justify="left")
        self.status.pack(side="bottom", pady=10)
        self.canvas = tk.Canvas(self.root, bg=self.c["bg"], highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.motion)
        self.canvas.bind("<Motion>", self.motion)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Double-Button-1>", self.double)
        self.canvas.bind("<Button-2>", self.delete)
        self.canvas.bind("<Button-3>", self.delete)

    def set_tab(self, name):
        self.tab = name
        self.editor()

    def toggle_mode(self):
        self.mode = "Engineer" if self.mode == "Beginner" else "Beginner"
        self.editor()

    def clear_all(self):
        self.parts, self.wires = {}, []
        self.editor()

    def settings(self):
        win = tk.Toplevel(self.root, bg=self.c["panel"], padx=25, pady=20)
        win.title("Settings")

        def change(key, value):
            self.cfg[key] = value
            with open(os.path.join(BASE, "settings.json"), "w") as f:
                json.dump(self.cfg, f)
            win.destroy()
            self.editor() if self.slot else self.menu()
            self.settings()
        for key, label, options in [("theme", "Theme", list(THEMES)),
                                    ("style", "Gate look", ["Engineering", "Casual"]),
                                    ("grid", "Grid", [True, False]),
                                    ("arrows", "Trace arrows", [True, False])]:
            tk.Label(win, text=label, bg=self.c["panel"], fg=self.c["fg"]).pack(anchor="w")
            row = tk.Frame(win, bg=self.c["panel"])
            row.pack(anchor="w", pady=(0, 10))
            for o in options:
                text = {True: "On", False: "Off"}.get(o, str(o).title())
                self.button(row, text, lambda k=key, o=o: change(k, o),
                            bg=self.c["accent" if self.cfg[key] == o else "part"]
                            ).pack(side="left", padx=2)

    # ---------- circuit ----------
    def pins(self, p):
        """Returns {name: (x, y, is_output)}."""
        k, x, y, eng = p["type"], p["x"], p["y"], self.mode == "Engineer"
        ins, outs, extra = [], [], {}
        if k in GATES:
            ins, outs = (["A"] if k == "NOT" else ["A", "B"]), ["Y"]
        elif k in ("MCU", "Block-MCU"):
            ins, outs = ["A", "B"], ["X", "Y"]
        elif k == "LED":
            ins = ["A"]
        elif k == "Display":
            ins = ["1", "2", "4", "8"]
        elif k == "Battery":
            outs = ["+"]
            extra = {"-": (x + W, y + H * 2 / 3, False)}
        else:
            ins, outs = (["IN"] if eng else []), ["Y"]
        if eng and (k in GATES or "MCU" in k):
            extra = {"+": (x + W / 2, y, False), "-": (x + W / 2, y + H, True)}
        if eng and k in ("LED", "Display"):
            extra = {"-": (x + W / 2, y + H, True)}
        for names, px, is_out in ((ins, x, False), (outs, x + W, True)):
            for i, n in enumerate(names):
                extra[n] = (px, y + H * (i + 1) / (len(names) + (2 if k == "Battery" else 1)), is_out)
        return extra

    def signal(self, pid, pin):
        if pin == "-":
            return any(w[0] == pid and w[1] == "-" and w[3] == "-" for w in self.wires)
        return any(w[2] == pid and w[3] == pin and self.out.get((w[0], w[1]), False)
                   for w in self.wires)

    def powered(self, p):
        if self.mode == "Beginner":
            return True
        has_plus = p["type"] in ("LED", "Display") or self.signal(p["id"], "+")
        return has_plus and self.signal(p["id"], "-")

    def simulate(self):
        for i, p in self.parts.items():
            if p["type"] in ("MCU", "Block-MCU"):
                self.step_mcu(p)
        for _ in range(8):
            for i, p in self.parts.items():
                k = p["type"]
                if k == "Battery":
                    self.out[i, "+"] = self.mode == "Engineer"
                elif k in ("Button", "Switch", "Lever"):
                    on = self.held == i if k == "Button" else p.get("on", False)
                    self.out[i, "Y"] = on and (self.mode == "Beginner" or self.signal(i, "IN"))
                elif k in GATES:
                    a, b = self.signal(i, "A"), self.signal(i, "B")
                    r = {"AND": a and b, "OR": a or b, "NOT": not a, "NAND": not (a and b),
                         "NOR": not (a or b), "XOR": a != b, "XNOR": a == b}[k]
                    self.out[i, "Y"] = r and self.powered(p)

    def step_mcu(self, p):
        i = p["id"]
        if not self.powered(p):
            self.run.pop(i, None)
            self.out[i, "X"] = self.out[i, "Y"] = False
            return
        if i not in self.run:
            env = {"X": False, "Y": False}
            self.run[i] = [env, None]
        env, prog = self.run[i]
        env["A"], env["B"] = self.signal(i, "A"), self.signal(i, "B")
        try:
            if p["type"] == "MCU":
                exec(compile_code(p.get("code", "")), {"__builtins__": {}}, env)
                for key, v in env.items():
                    env[key] = v & 0xFFFF
            else:
                if prog is None:
                    prog = self.run[i][1] = run_blocks(p.get("blocks", []), env)
                next(prog)
        except Exception as e:
            self.status.config(text=f"MCU error: {e}")
        self.out[i, "X"], self.out[i, "Y"] = bool(env["X"]), bool(env["Y"])

    # ---------- drawing ----------
    def tick(self):
        if self.canvas:
            self.simulate()
            self.draw()
        self.root.after(100, self.tick)

    def route(self, a, b, bends, curved):
        pts = [(a[0], a[1]), *map(tuple, bends), (b[0], b[1])]
        if not curved:
            return pts
        if bends:  # smooth curve that passes through every bend point
            ext = [pts[0], *pts, pts[-1]]
            ctrl = [(p1, [p1[k] + (p2[k] - p0[k]) / 6 for k in (0, 1)],
                     [p2[k] - (p3[k] - p1[k]) / 6 for k in (0, 1)], p2)
                    for p0, p1, p2, p3 in zip(ext, ext[1:], ext[2:], ext[3:])]
        else:
            p, q = pts
            dx = max(40, abs(q[0] - p[0]) / 2)
            ctrl = [(p, (p[0] + dx, p[1]), (q[0] - dx, q[1]), q)]
        out = [pts[0]]
        for c in ctrl:
            for n in range(1, 17):
                t = n / 16
                f = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
                out.append(tuple(sum(f[j] * c[j][k] for j in range(4)) for k in (0, 1)))
        return out

    def wire_path(self, w):
        a = self.pins(self.parts[w[0]]).get(w[1])
        b = self.pins(self.parts[w[2]]).get(w[3])
        return self.route(a, b, w[4], w[5]) if a and b else []

    def trace(self, pts, color, **kw):
        arrows = self.cfg["arrows"]
        self.canvas.create_line(*pts, fill=color, width=3,
                                arrow="last" if arrows else "none", **kw)
        if not arrows:
            return
        segs = [(p, q, ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** 0.5)
                for p, q in zip(pts, pts[1:])]
        half = sum(d for *_, d in segs) / 2
        for p, q, d in segs:
            if d and half <= d:
                ux, uy = (q[0] - p[0]) / d, (q[1] - p[1]) / d
                x, y = p[0] + ux * half, p[1] + uy * half
                self.canvas.create_line(x - ux * 6, y - uy * 6, x + ux * 6, y + uy * 6,
                                        fill=color, width=3, arrow="last")
                return
            half -= d

    def draw(self):
        cv, c = self.canvas, self.c
        cv.delete("all")
        if self.cfg["grid"]:
            for x in range(0, cv.winfo_width(), 25):
                cv.create_line(x, 0, x, cv.winfo_height(), fill=c["grid"])
            for y in range(0, cv.winfo_height(), 25):
                cv.create_line(0, y, cv.winfo_width(), y, fill=c["grid"])
        for w in self.wires:
            pts = self.wire_path(w)
            if pts:
                self.trace(pts, c["on"] if self.out.get((w[0], w[1])) else c["line"])
                for x, y in w[4]:
                    cv.create_oval(x - 3, y - 3, x + 3, y + 3, fill=c["accent"], outline="")
        for p in self.parts.values():
            self.draw_part(p)
        if self.pending:
            a = self.pins(self.parts[self.pending[0]])[self.pending[1]]
            self.trace(self.route(a, self.mouse, self.bends, self.cfg.get("curved")),
                       c["accent"], dash=(4, 3))
        hint = (f"Placing {self.placing}: click the canvas." if self.placing else
                "Click an output dot, click empty space to add bends, then click an input dot. "
                "Hold Shift for level lines.\nDrag bends to move them.\nDouble-click a trace: "
                "straight/curved.\nRight-click: undo or delete.\nDouble-click an MCU to program it.")
        if self.mode == "Engineer":
            hint += "\n\nMake a loop: Battery + → parts → back to Battery -."
        if not self.status.cget("text").startswith("MCU error"):
            self.status.config(text=hint)

    def draw_part(self, p):
        cv, c, k, x, y = self.canvas, self.c, p["type"], p["x"], p["y"]
        i, style = p["id"], dict(fill=c["part"], outline=c["fg"], width=2)

        def text(tx, ty, t, size=10, color=c["fg"]):
            cv.create_text(tx, ty, text=t, fill=color, font=("Segoe UI", size, "bold"))

        def circle(cx, cy, r, fill):
            cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fill, outline=c["fg"], width=2)

        def shape(*v):
            return [n + (x if j % 2 == 0 else y) for j, n in enumerate(v)]
        if k in GATES and self.cfg["style"] == "Engineering":
            if k in ("AND", "NAND"):
                cv.create_polygon(shape(15, 8, 50, 8, 68, 12, 80, 24, 84, 35, 80, 46,
                                        68, 58, 50, 62, 15, 62), **style)
            elif k == "NOT":
                cv.create_polygon(shape(18, 10, 76, 35, 18, 60), **style)
            else:
                cv.create_polygon(shape(15, 8, 15, 8, 50, 8, 72, 18, 86, 35, 86, 35, 72, 52,
                                        50, 62, 15, 62, 15, 62, 30, 35), smooth=True, **style)
                if k in ("XOR", "XNOR"):
                    cv.create_line(shape(6, 8, 21, 35, 6, 62), smooth=True, fill=c["fg"], width=2)
            if k in ("NOT", "NAND", "NOR", "XNOR"):
                circle(x + (82 if k == "NOT" else 90), y + 35, 6, c["part"])
            for name, (px, py, is_out) in self.pins(p).items():
                if name in ("A", "B", "Y"):
                    cv.create_line(px, py, x + (80 if is_out else 25), py, fill=c["line"], width=2)
        else:
            cv.create_rectangle(x, y, x + W, y + H, **style)
            if k in GATES or "MCU" in k:
                text(x + 50, y + 35, k, 9 if "MCU" in k else 13)
                for name, (px, py, is_out) in self.pins(p).items():
                    if name not in "+-":
                        label = "Output" if name == "Y" and k in GATES else name
                        text(px + (-22 if label == "Output" else -10 if is_out else 10),
                             py, label, 8)
            elif k == "LED":
                lit = self.signal(i, "A") and self.powered(p)
                circle(x + 50, y + 35, 22, "#ffd43b" if lit else c["grid"])
            elif k == "Display":
                n = sum(int(b) for b in "1248" if self.signal(i, b))
                cv.create_rectangle(x + 22, y + 8, x + 80, y + 62, fill="black")
                text(x + 51, y + 35, f"{n:X}" if self.powered(p) else "", 28, "#ff5050")
            elif k == "Battery":
                text(x + 40, y + 35, "Battery", 10)
            else:
                on = self.held == i if k == "Button" else p.get("on", False)
                col = c["on"] if on else c["grid"]
                if k == "Button":
                    circle(x + 50, y + 30, 14 if on else 18, col)
                elif k == "Switch":
                    cv.create_rectangle(x + 30, y + 20, x + 70, y + 40, fill=col)
                    circle(x + (60 if on else 40), y + 30, 9, c["fg"])
                else:
                    cv.create_line(x + 50, y + 45, x + (70 if on else 30), y + 12,
                                   fill=col, width=8)
                    circle(x + 50, y + 45, 7, c["part"])
                text(x + 50, y + 59, k, 8)
        for name, (px, py, is_out) in self.pins(p).items():
            circle(px, py, 5, c["on"] if self.out.get((i, name)) else c["accent"])
            if name in "+-":
                text(px + 11, py, name, 11)

    # ---------- mouse ----------
    def pin_at(self, x, y):
        for i, p in reversed(list(self.parts.items())):
            for name, (px, py, is_out) in self.pins(p).items():
                if abs(px - x) < 9 and abs(py - y) < 9:
                    return i, name, is_out

    def bend_at(self, x, y):
        for w in self.wires:
            if self.wire_path(w):
                for point in w[4]:
                    if abs(point[0] - x) < 7 and abs(point[1] - y) < 7:
                        return w, point

    def wire_at(self, x, y):
        for w in reversed(self.wires):
            pts = self.wire_path(w)
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                dx, dy = x2 - x1, y2 - y1
                t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
                if (x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2 < 49:
                    return w

    def snap(self, e):
        if self.pending and e.state & 1:  # Shift: level with the previous point
            last = self.bends[-1] if self.bends else self.pins(
                self.parts[self.pending[0]])[self.pending[1]]
            if abs(e.x - last[0]) > abs(e.y - last[1]):
                return e.x, last[1]
            return last[0], e.y
        return e.x, e.y

    def part_at(self, x, y):
        for i, p in reversed(list(self.parts.items())):
            if p["x"] <= x <= p["x"] + W and p["y"] <= y <= p["y"] + H:
                return i

    def press(self, e):
        self.status.config(text="")
        if self.placing:
            i = max(self.parts, default=0) + 1
            self.parts[i] = dict(id=i, type=self.placing, x=e.x - W // 2, y=e.y - H // 2)
            if self.placing == "MCU":
                self.parts[i]["code"] = "X = A and B\nY = not X"
            self.placing = None
            return
        hit = self.pin_at(e.x, e.y)
        if hit:
            i, name, is_out = hit
            if is_out:
                self.pending, self.bends = (i, name), []
            elif self.pending:
                wire = [*self.pending, i, name]
                if (wire[1] == "-") == (name == "-") and all(w[:4] != wire for w in self.wires):
                    self.wires.append(wire + [self.bends, bool(self.cfg.get("curved"))])
                self.pending, self.bends = None, []
            return
        if self.pending:
            self.bends.append(list(self.snap(e)))
            return
        hit = self.bend_at(e.x, e.y)
        if hit:
            self.bend = hit[1]
            return
        i = self.part_at(e.x, e.y)
        if i:
            p = self.parts[i]
            if p["type"] == "Button":
                self.held = i
            self.drag = [i, e.x - p["x"], e.y - p["y"], e.x, e.y, False]

    def motion(self, e):
        self.mouse = self.snap(e)
        if self.bend:
            self.bend[:] = [e.x, e.y]
        if self.drag:
            i, dx, dy, sx, sy, moved = self.drag
            if moved or abs(e.x - sx) + abs(e.y - sy) > 5:
                self.drag[5] = True
                self.parts[i].update(x=e.x - dx, y=e.y - dy)

    def release(self, e):
        if self.drag and not self.drag[5]:
            p = self.parts[self.drag[0]]
            if p["type"] in ("Switch", "Lever"):
                p["on"] = not p.get("on", False)
        self.drag = self.held = self.bend = None

    def delete(self, e):
        if self.pending and self.bends:
            self.bends.pop()
            return
        if self.pending or self.placing:
            self.pending = self.placing = None
            return
        hit = self.bend_at(e.x, e.y)
        if hit:
            hit[0][4].remove(hit[1])
            return
        i = self.part_at(e.x, e.y)
        if i:
            del self.parts[i]
            self.run.pop(i, None)
            self.wires = [w for w in self.wires if i not in (w[0], w[2])]
            self.out = {k: v for k, v in self.out.items() if k[0] != i}
            return
        w = self.wire_at(e.x, e.y)
        if w:
            self.wires.remove(w)

    # ---------- programming ----------
    def double(self, e):
        if self.pending or self.placing or self.pin_at(e.x, e.y):
            self.press(e)
            return
        i = self.part_at(e.x, e.y)
        w = self.wire_at(e.x, e.y)
        if not i and w:
            w[5] = not w[5]
        if i and self.parts[i]["type"] == "MCU":
            self.code_editor(self.parts[i])
        elif i and self.parts[i]["type"] == "Block-MCU":
            self.block_editor(self.parts[i])

    def code_editor(self, p):
        win = tk.Toplevel(self.root, bg=self.c["panel"])
        win.title("Microcontroller")
        tk.Label(win, text="Inputs A, B. Outputs X, Y. Runs 10x per second.\n"
                 "Use =, if, and, or, not, +, -", bg=self.c["panel"], fg=self.c["fg"]).pack()
        box = tk.Text(win, width=45, height=14, font=("Consolas", 12))
        box.insert("1.0", p.get("code", ""))
        box.pack(padx=10)
        msg = tk.Label(win, bg=self.c["panel"], fg="#ff6060")
        msg.pack()

        def upload():
            code = box.get("1.0", "end-1c")
            try:
                compile_code(code)
            except (SyntaxError, ValueError) as err:
                msg.config(text=str(err))
                return
            p["code"] = code
            self.run.pop(p["id"], None)
            win.destroy()
        self.button(win, "Upload", upload).pack(pady=8)

    def block_editor(self, p):
        win = tk.Toplevel(self.root, bg=self.c["panel"])
        win.title("Block-Microcontroller")
        blocks = p.setdefault("blocks", [])
        bar = tk.Frame(win, bg=self.c["panel"])
        bar.pack(side="left", fill="y", padx=8, pady=8)
        area = tk.Canvas(win, width=380, height=460, bg=self.c["bg"], highlightthickness=0)
        scroll = tk.Scrollbar(win, command=area.yview)
        area.config(yscrollcommand=scroll.set)
        area.pack(side="left", fill="y")
        scroll.pack(side="left", fill="y")

        def wheel(e):
            up = e.num == 4 or e.delta > 0
            area.yview_scroll(-1 if up else 1, "units")
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            win.bind(event, wheel)
        area.config(yscrollincrement=34)

        def redraw():
            self.run.pop(p["id"], None)
            area.delete("all")
            for w in area.winfo_children():
                w.destroy()
            area.create_rectangle(10, 8, 200, 38, fill="#ffbf00", outline="")
            area.create_text(105, 23, text="⚑ forever")
            depth = 0
            for n, block in enumerate(blocks):
                kind, a, b = block
                if kind in ("else", "end"):
                    depth = max(depth - 1, 0)
                x, y = 25 + depth * 22, 42 + n * 34
                area.create_rectangle(x, y, x + 300, y + 31, fill=BLOCKS[kind][0],
                                      outline="", tags=f"b{n}")
                area.create_text(x + 8, y + 15, text="≡ " + kind, anchor="w", tags=f"b{n}")
                fields = {"set": [(1, ["X", "Y"]), (2, VALUES)], "if": [(1, VALUES)],
                          "wait": [(1, [2, 5, 10, 20, 50])]}.get(kind, [])
                for col, (slot, options) in enumerate(fields):
                    var = tk.StringVar(value=block[slot])

                    def pick(v, block=block, slot=slot):
                        block[slot] = v
                        self.run.pop(p["id"], None)
                    menu = tk.OptionMenu(area, var, *options, command=pick)
                    area.create_window(x + 80 + col * 95, y + 15, window=menu,
                                       anchor="w", height=27)
                area.create_text(x + 288, y + 15, text="✕", tags=f"x{n}")
                area.tag_bind(f"x{n}", "<Button-1>", lambda e, n=n: (blocks.pop(n), redraw()))
                area.tag_bind(f"b{n}", "<ButtonRelease-1>", lambda e, n=n: move(n, e.y))
                if kind in ("if", "else"):
                    depth += 1

            area.config(scrollregion=(0, 0, 380, max(int(area["height"]), 50 + len(blocks) * 34)))

        def move(n, y):
            y = area.canvasy(y)
            new = max(0, min(len(blocks) - 1, int((y - 42) // 34)))
            if new != n:
                blocks.insert(new, blocks.pop(n))
                redraw()

        def add(kind):
            blocks.append([kind, BLOCKS[kind][1], BLOCKS[kind][2]])
            redraw()
            area.yview_moveto(1)
        for kind in BLOCKS:
            self.button(bar, "+ " + kind, lambda k=kind: add(k),
                        bg=BLOCKS[kind][0], fg="black").pack(fill="x", pady=3)
        redraw()


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    app = Logicy(root)
    ok = app.cfg.get("terms") or messagebox.askyesno("Terms of Modification", TERMS + "\n\nDo you accept?")
    if not ok:
        root.destroy()
        sys.exit()
    app.cfg["terms"] = True
    with open(os.path.join(BASE, "settings.json"), "w") as f:
        json.dump(app.cfg, f)
    root.deiconify()
    load_mods(app)
    root.mainloop()
