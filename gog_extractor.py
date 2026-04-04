import tkinter as tk
from tkinter import filedialog, messagebox
import threading
import os
import sys
import math

# Find .DDS Magic Bytes and Extract
DDS_MAGIC = bytes([0x44, 0x44, 0x53, 0x20])

def find_dds_offsets(data: bytes) -> list[int]:
    offsets = []
    start = 0

    while True:
        idx = data.find(DDS_MAGIC, start)

        if idx == -1:
            break
        
        offsets.append(idx)
        start = idx + 1

    return offsets

def extract_gog(gog_path: str, out_dir: str, log_fn = None) -> int:
    os.makedirs(out_dir, exist_ok = True)

    with open(gog_path, "rb") as fh:
        data = fh.read()

    offsets = find_dds_offsets(data)

    if log_fn:
        base = os.path.basename(gog_path)
        log_fn(f"  |_ {base}: {len(offsets)} DDS texture(s) found", "info")

    stem = os.path.splitext(os.path.basename(gog_path))[0]
    count = 0

    for n, start in enumerate(offsets):
        end = offsets[n + 1] if n + 1 < len(offsets) else len(data)
        chunk = data[start:end]
        out_path = os.path.join(out_dir, f"{stem}_texture_{n:03d}.dds")

        with open(out_path, "wb") as out:
            out.write(chunk)

        count += 1

    return count

# GUI
BG = "#1259a0" 
SURFACE = "#0a3060"
PANEL = "#0d4080"
BORDER = "#2878d0"
ACCENT = "#f5d800"
ACCENT2 = "#c9a800"
ACCENTTXT = "#1a1a00"
TEXT = "#ffffff"
MUTED = "#a8c8f0"
SUCCESS = "#60ff80"
ERROR = "#ff6060"
STAR_CLR = "#fffbe0"
FONT_TITLE = ("Impact", 22)
FONT_LABEL = ("Arial", 9, "bold")
FONT_BTN = ("Arial", 10, "bold")
FONT_LOG = ("Courier New", 9)
FONT_MONO = ("Courier New", 9)
FONT_STATUS = ("Arial", 9, "bold")
STAR_POSITIONS = [
    (0.05, 0.12, 14), (0.92, 0.08, 10), (0.15, 0.45,  8),
    (0.88, 0.30, 12), (0.50, 0.06, 10), (0.70, 0.52,  8),
    (0.03, 0.70, 10), (0.95, 0.65, 14), (0.30, 0.88,  8),
    (0.78, 0.82, 10), (0.60, 0.92,  8), (0.20, 0.18,  6),
    (0.85, 0.18,  6), (0.40, 0.75,  6), (0.55, 0.40,  6),
]

def _draw_star(canvas: tk.Canvas, cx: float, cy: float, r: float, colour: str):
    points = []

    for i in range(10):
        angle = math.radians(i * 36 - 90)
        radius = r if i % 2 == 0 else r * 0.42
        points.append(cx + radius * math.cos(angle))
        points.append(cy + radius * math.sin(angle))

    canvas.create_polygon(points, fill = colour, outline = "", tags = "star")

def _load_icon(root: tk.Tk):
    try:
        if getattr(sys, "frozen", False):
            base_path = sys._MEIPASS
        else:
            base_path = os.path.dirname(os.path.abspath(__file__))

        ico_path = os.path.join(base_path, "app_icon.ico")

        if os.path.exists(ico_path):
            root.iconbitmap(ico_path)
    except Exception:
        pass

class GogExtractorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GOG Texture Extractor")
        self.configure(bg = BG)
        self.resizable(False, False)
        self.geometry("660x640")
        self._gog_files: list[str] = []
        self._out_dir: tk.StringVar = tk.StringVar(value = "")
        self._running = False
        _load_icon(self)
        self._build_ui()
        self._center()

    def _build_ui(self):
        self._star_canvas = tk.Canvas(self, bg = BG, highlightthickness = 0, bd = 0)
        self._star_canvas.place(x = 0, y = 0, relwidth = 1, relheight = 1)
        self.after(60, self._draw_stars)
        hdr = tk.Frame(self, bg = PANEL, pady = 14)
        hdr.pack(fill = "x")
        tk.Label(hdr, text = "GOG TEXTURE EXTRACTOR", font = FONT_TITLE, fg = ACCENT, bg = PANEL).pack()
        tk.Label(hdr, text = "Sega Superstars Tennis .GOG Container Tool", font = ("Arial", 9), fg = TEXT, bg = PANEL).pack(pady = (2, 0))

        sep = tk.Frame(self, height = 5, bg = ACCENT)
        sep.pack(fill = "x")

        body = tk.Frame(self, bg = BG, padx = 28, pady = 20)
        body.pack(fill = "both", expand = True)

        self._section(body, "INPUT - .GOG FILES")

        file_row = tk.Frame(body, bg = BG)
        file_row.pack(fill = "x", pady = (6, 0))
        self._btn(file_row, "+ ADD FILES", self._add_files).pack(side = "left")
        self._btn(file_row, "X CLEAR LIST", self._clear_files, secondary = True).pack(side = "left", padx = (8, 0))

        list_frame = tk.Frame(body, bg = BORDER, pady = 2, padx = 2)
        list_frame.pack(fill = "x", pady = (8, 0))
        inner = tk.Frame(list_frame, bg = SURFACE)
        inner.pack(fill = "x")
        sb = tk.Scrollbar(inner, bg = BORDER, troughcolor = SURFACE, relief = "flat", width = 10)  # CHANGE: blue scroll colours
        self._file_listbox = tk.Listbox(inner, height = 7, bg = SURFACE, fg = TEXT, selectbackground = ACCENT, selectforeground = ACCENTTXT, font = FONT_LOG, relief = "flat", bd = 0, highlightthickness = 0, activestyle = "none", yscrollcommand = sb.set)
        sb.config(command = self._file_listbox.yview)
        self._file_listbox.pack(side = "left", fill = "x", expand = True, padx = 6, pady = 4)
        sb.pack(side = "right", fill = "y")

        self._section(body, "OUTPUT - DESTINATION FOLDER")

        out_row = tk.Frame(body, bg = BG)
        out_row.pack(fill = "x", pady = (6, 0))
        out_box_frame = tk.Frame(out_row, bg = BORDER, pady = 2, padx = 2)
        out_box_frame.pack(side = "left", fill = "x", expand = True)
        tk.Entry(out_box_frame, textvariable = self._out_dir, bg = SURFACE, fg = TEXT, insertbackground = ACCENT, font = FONT_MONO, relief = "flat", bd = 4, highlightthickness = 0).pack(fill = "x")
        self._btn(out_row, "BROWSE", self._browse_out).pack(side = "left", padx = (8, 0))

        self._extract_btn = tk.Button(body, text = "EXTRACT ALL TEXTURES", font = ("Impact", 14), bg = ACCENT, fg = ACCENTTXT, activebackground = ACCENT2, activeforeground = ACCENTTXT, relief = "flat", bd = 0, padx = 20, pady = 12, cursor = "hand2", command = self._start_extract)
        self._extract_btn.pack(fill = "x", pady = (20, 0))

        self._section(body, "EXTRACTION LOG")

        log_frame = tk.Frame(body, bg = BORDER, pady = 2, padx = 2)
        log_frame.pack(fill = "both", expand = True, pady = (6, 0))
        log_inner = tk.Frame(log_frame, bg = SURFACE)
        log_inner.pack(fill = "both", expand = True)
        lsb = tk.Scrollbar(log_inner, bg = BORDER, troughcolor = SURFACE, relief = "flat", width = 10)
        self._log = tk.Text(log_inner, height = 6, bg = SURFACE, fg = MUTED, font = FONT_LOG, relief = "flat", bd = 0, highlightthickness = 0, state = "disabled", wrap = "word", yscrollcommand = lsb.set)
        lsb.config(command = self._log.yview)
        self._log.pack(side = "left", fill = "both", expand = True, padx = 6, pady = 4)
        lsb.pack(side = "right", fill = "y")

        self._status_var = tk.StringVar(value = "Ready.")

        status = tk.Frame(self, bg = PANEL, pady = 5)
        status.pack(fill = "x", side = "bottom")
        tk.Label(status, text = "●", font = FONT_STATUS, fg = ACCENT, bg = PANEL).pack(side = "left", padx = (12, 4))
        tk.Label(status, textvariable = self._status_var, font = FONT_STATUS, fg = TEXT, bg = PANEL).pack(side = "left")

    def _draw_stars(self):
        w = self.winfo_width()
        h = self.winfo_height()
        self._star_canvas.delete("star")

        for (xf, yf, size) in STAR_POSITIONS:
            _draw_star(self._star_canvas, cx = xf * w, cy = yf * h, r = size, colour = STAR_CLR)

    # Helper Functions
    def _section(self, parent, title):
        f = tk.Frame(parent, bg = BG)
        f.pack(fill = "x", pady = (14, 0))
        tk.Label(f, text = title, font = ("Arial", 8, "bold"), fg = ACCENT, bg = BG).pack(side = "left")
        tk.Frame(f, bg = BORDER, height = 2).pack(side = "left", fill = "x", expand = True, padx = (8, 0), pady = 1)

    def _btn(self, parent, text, cmd, secondary = False):
        if secondary:
            return tk.Button(parent, text = text, command = cmd, font = FONT_BTN, bg = PANEL, fg = MUTED, activebackground = SURFACE, activeforeground = TEXT, relief = "flat", bd = 0, padx = 12, pady = 6, cursor = "hand2")
        return tk.Button(parent, text = text, command = cmd, font = FONT_BTN, bg = ACCENT, fg = ACCENTTXT, activebackground = ACCENT2, activeforeground = ACCENTTXT, relief = "flat", bd = 0, padx = 12, pady = 6, cursor = "hand2")

    def _center(self):
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

    def _log_write(self, msg: str, kind: str = "normal"):
        self._log.config(state = "normal")
        colour_map = {
            "normal": TEXT,
            "info": MUTED,
            "success": SUCCESS,
            "error": ERROR,
            "heading": ACCENT,
        }
        colour = colour_map.get(kind, TEXT)
        tag = f"tag_{kind}"
        self._log.tag_configure(tag, foreground = colour)
        self._log.insert("end", msg + "\n", tag)
        self._log.see("end")
        self._log.config(state = "disabled")

    # Core Functions
    def _add_files(self):
        paths = filedialog.askopenfilenames(title = "Select .gog file(s)", filetypes = [("GOG containers", "*.gog"), ("All files", "*.*")])
        
        for p in paths:
            if p not in self._gog_files:
                self._gog_files.append(p)
                self._file_listbox.insert("end", os.path.basename(p))

    def _clear_files(self):
        self._gog_files.clear()
        self._file_listbox.delete(0, "end")

    def _browse_out(self):
        d = filedialog.askdirectory(title = "Select output folder")
        
        if d:
            self._out_dir.set(d)

    def _start_extract(self):
        if self._running:
            return
        
        if not self._gog_files:
            messagebox.showwarning("No files", "Please add at least one .gog file.")
            return
        
        out = self._out_dir.get().strip()
        
        if not out:
            messagebox.showwarning("No output", "Please choose an output folder.")
            return

        self._running = True
        self._extract_btn.config(state = "disabled", text = "EXTRACTING...", bg = SURFACE, fg = MUTED)
        self._status_var.set("Extracting textures...")
        self._log_write(f"Starting extraction -> {out}", "heading")
        threading.Thread(target = self._do_extract, args = (list(self._gog_files), out), daemon = True).start()

    def _do_extract(self, files, out_dir):
        total = 0
        errors = 0

        for path in files:
            try:
                count = extract_gog(path, out_dir, log_fn = self._log_write)
                total += count
            except Exception as e:
                self._log_write(f"ERROR: {os.path.basename(path)}: {e}", "error")
                errors += 1

        if errors == 0:
            self._log_write(f"Done! {total} texture(s) extracted from {len(files)} file(s).", "success")
            self.after(0, lambda: self._status_var.set(f"Done - {total} textures extracted."))
        else:
            self._log_write(f"Finished with {errors} error(s). {total} texture(s) extracted.", "error")
            self.after(0, lambda: self._status_var.set(f"Finished with errors - {total} textures extracted."))

        self.after(0, self._reset_btn)

    def _reset_btn(self):
        self._running = False
        self._extract_btn.config(state = "normal", text = "EXTRACT ALL TEXTURES", bg = ACCENT, fg = ACCENTTXT)

if __name__ == "__main__":
    app = GogExtractorApp()
    app.mainloop()