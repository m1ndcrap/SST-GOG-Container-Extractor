import tkinter as tk
from tkinter import filedialog, messagebox
import threading
import os
import sys
import math
import struct

# Magic bytes
DDS_MAGIC = bytes([0x44, 0x44, 0x53, 0x20])

# Vertex-batch / geometry constants
VERTEX_STRIDE   = 48    # default stride; overridden per-batch by auto-detection

# Minimum run of consecutive sentinels to qualify as a vertex region
MIN_SENTINEL_RUN = 3

POS_OFFSET_F    = 0 # float index of position X
UV_OFFSET_F     = 10    # float index of UV u  (was 4 — wrong)
NORMAL_OFFSET_F = 3 # float index of normal X  (was 8 — wrong)
VERTEX_STRIDE_RIGID   = 48  # bytes per vertex — rigid/static mesh
VERTEX_STRIDE_SKINNED = 56  # bytes per vertex — skinned mesh (body)

# DDS extraction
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


def extract_dds(data: bytes, out_dir: str, stem: str, log_fn=None) -> int:
    offsets = find_dds_offsets(data)

    if log_fn:
        log_fn(f"    ↳ {len(offsets)} DDS texture(s) found", "info")

    count = 0

    for n, start in enumerate(offsets):
        end = offsets[n + 1] if n + 1 < len(offsets) else len(data)
        chunk = data[start:end]
        out_path = os.path.join(out_dir, f"{stem}_texture_{n:03d}.dds")

        with open(out_path, "wb") as fh:
            fh.write(chunk)

        count += 1

    return count

# Geometry extraction helpers
def _is_valid_vertex_data(data: bytes, vdata_offset: int) -> bool:
    if vdata_offset + 48 > len(data):
        return False
    
    import math as _math

    floats = struct.unpack_from("<12f", data, vdata_offset)

    px, py, pz = floats[0], floats[1], floats[2]

    if not all(_math.isfinite(f) for f in (px, py, pz)):
        return False
    
    pos_mag = _math.sqrt(px*px + py*py + pz*pz)

    if not (0.05 <= pos_mag <= 200.0):
        return False
    
    nx, ny, nz = floats[3], floats[4], floats[5]

    if not all(_math.isfinite(f) for f in (nx, ny, nz)):
        return False
    
    nrm_mag = _math.sqrt(nx*nx + ny*ny + nz*nz)

    if not (0.90 <= nrm_mag <= 1.10):
        return False
    
    if floats[9] not in (-1.0, 1.0):
        return False
    
    u, v = floats[10], floats[11]

    if not (-0.05 <= u <= 1.05 and -0.05 <= v <= 1.05):
        return False
    
    return True

def _detect_stride(data: bytes, vdata_start: int) -> int:
    SENT_NEG = bytes([0x00, 0x00, 0x80, 0xBF])
    SENT_POS = bytes([0x00, 0x00, 0x80, 0x3F])

    for stride in (VERTEX_STRIDE_RIGID, VERTEX_STRIDE_SKINNED):
        pos = vdata_start + 36 + stride

        if pos + 4 <= len(data) and (
                data[pos:pos + 4] == SENT_NEG or
                data[pos:pos + 4] == SENT_POS):
            return stride
        
    return VERTEX_STRIDE  # safe fallback


def _read_vertices(data: bytes, vertex_data_offset: int, n_verts: int, stride: int = VERTEX_STRIDE) -> tuple:
    positions = []
    uvs = []
    normals = []
    off = vertex_data_offset

    for _ in range(n_verts):
        if off + stride > len(data):
            break

        floats = struct.unpack_from("<12f", data, off)
        positions.append((floats[POS_OFFSET_F], floats[POS_OFFSET_F + 1], floats[POS_OFFSET_F + 2]))
        uvs.append((floats[UV_OFFSET_F], floats[UV_OFFSET_F + 1]))
        normals.append((floats[NORMAL_OFFSET_F], floats[NORMAL_OFFSET_F + 1], floats[NORMAL_OFFSET_F + 2]))
        off += stride
    return positions, uvs, normals

def _read_indices(data: bytes, idx_start: int, idx_end: int, max_vertex_index: int) -> list:
    faces = []

    if idx_end <= idx_start:
        return faces
    
    count = (idx_end - idx_start) // 2

    if count == 0:
        return faces
    
    indices = struct.unpack_from(f"<{count}H", data, idx_start)
    i = 0

    while i + 2 < len(indices):
        a, b, c = indices[i], indices[i + 1], indices[i + 2]
        i += 3

        if a == b or b == c or a == c:
            continue

        if a >= max_vertex_index or b >= max_vertex_index or c >= max_vertex_index:
            continue

        faces.append((a, b, c))
    return faces

def _write_obj(out_path: str, groups: list) -> None:
    with open(out_path, "w") as fh:
        fh.write("# GOG Geometry Extractor\n")
        fh.write(f"# {len(groups)} mesh group(s)\n\n")
        global_v = 0
        global_vt = 0
        global_vn = 0

        for g in groups:
            name = g["name"]
            positions = g["positions"]
            uvs = g["uvs"]
            normals = g["normals"]
            faces = g["faces"]

            fh.write(f"o {name}\n")

            for (x, y, z) in positions:
                fh.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")

            has_uv = bool(uvs)

            if has_uv:
                for (u, v) in uvs:
                    fh.write(f"vt {u:.6f} {v:.6f}\n")

            has_normals = bool(normals)

            if has_normals:
                for (nx, ny, nz) in normals:
                    fh.write(f"vn {nx:.6f} {ny:.6f} {nz:.6f}\n")

            for (a, b, c) in faces:
                va = a + global_v + 1
                vb = b + global_v + 1
                vc = c + global_v + 1

                if has_uv and has_normals:
                    ta = a + global_vt + 1;  tb = b + global_vt + 1;  tc = c + global_vt + 1
                    na = a + global_vn + 1;  nb = b + global_vn + 1;  nc = c + global_vn + 1
                    fh.write(f"f {va}/{ta}/{na} {vb}/{tb}/{nb} {vc}/{tc}/{nc}\n")
                elif has_uv:
                    ta = a + global_vt + 1;  tb = b + global_vt + 1;  tc = c + global_vt + 1
                    fh.write(f"f {va}/{ta} {vb}/{tb} {vc}/{tc}\n")
                elif has_normals:
                    na = a + global_vn + 1;  nb = b + global_vn + 1;  nc = c + global_vn + 1
                    fh.write(f"f {va}//{na} {vb}//{nb} {vc}//{nc}\n")
                else:
                    fh.write(f"f {va} {vb} {vc}\n")

            global_v  += len(positions)
            global_vt += len(uvs)
            global_vn += len(normals)
            fh.write("\n")


def _find_vertex_regions(data: bytes) -> list[dict]:
    SENT_NEG = bytes([0x00, 0x00, 0x80, 0xBF])  # tangent W = -1.0
    SENT_POS = bytes([0x00, 0x00, 0x80, 0x3F])  # tangent W = +1.0

    # Build set of ALL tangent-W marker positions for O(1) lookup.
    # The engine stores tangent handedness as ±1.0 at byte offset 36.
    # Both values are valid; scanning only for -1.0 missed vertices
    # with positive handedness, creating false gaps inside batches.
    sentinel_set = set()
    for i in range(0, len(data) - 4):
        if data[i:i + 4] == SENT_NEG or data[i:i + 4] == SENT_POS:
            sentinel_set.add(i)

    regions  = []
    visited  = set()

    for s0 in sorted(sentinel_set):
        if s0 in visited:
            continue

        # Try each valid stride.
        for stride in (VERTEX_STRIDE_RIGID, VERTEX_STRIDE_SKINNED):
            run = [s0]
            pos = s0 + stride
            gaps_used = 0

            while pos < len(data):
                if pos in sentinel_set:
                    run.append(pos)
                    visited.add(pos)
                    pos += stride
                    gaps_used = 0
                elif gaps_used == 0 and (pos + stride) in sentinel_set:
                    # Tolerate one gap (false-negative sentinel).
                    run.append(None)
                    pos += stride
                    gaps_used += 1
                else:
                    break

            # Drop trailing placeholder.
            while run and run[-1] is None:
                run.pop()

            real_sents = [x for x in run if x is not None]

            if len(real_sents) < 3: # too short to be meaningful
                continue

            vdata_start = s0 - 36   # sentinel is at byte 36 in vertex

            if vdata_start < 0:
                continue

            if not _is_valid_vertex_data(data, vdata_start):
                continue

            # Estimate vertex count from sentinel span.
            span = real_sents[-1] - s0
            n_verts = span // stride + 1
            vdata_end = vdata_start + n_verts * stride

            if vdata_end > len(data):
                n_verts = (len(data) - vdata_start) // stride
                vdata_end = vdata_start + n_verts * stride

            visited.add(s0)

            for s in real_sents:
                visited.add(s)

            regions.append(dict(vdata_start = vdata_start, vdata_end = vdata_end, n_verts = n_verts, stride = stride,))
            break   # found a valid stride for this sentinel; move on

    regions.sort(key=lambda r: r["vdata_start"])
    return regions

def extract_geometry(data: bytes, out_dir: str, stem: str, log_fn=None) -> int:
    regions = _find_vertex_regions(data)

    if not regions:
        if log_fn:
            log_fn("    \u21b3 No geometry found", "info")

        return 0

    if log_fn:
        log_fn(f"    \u21b3 {len(regions)} vertex region(s) found", "info")

    groups_out = []

    for g_idx, region in enumerate(regions):
        vdata_start = region["vdata_start"]
        vdata_end = region["vdata_end"]
        n_verts = region["n_verts"]
        stride = region["stride"]

        # Read vertices.
        positions, uvs, normals = _read_vertices(
            data, vdata_start, n_verts, stride)

        if not positions:
            continue

        # Index buffer lives between this region's vdata_end and the next
        # region's vdata_start (or EOF, but clip to first DDS block ahead).
        if g_idx + 1 < len(regions):
            idx_end = regions[g_idx + 1]["vdata_start"]
        else:
            first_dds = data.find(DDS_MAGIC, vdata_end)

            if first_dds != -1 and first_dds > vdata_end:
                idx_end = first_dds
            else:
                idx_end = len(data)

        faces = _read_indices(data, vdata_end, idx_end, n_verts)

        # Flip V coordinate (OBJ convention) and validate UV range.
        validated_uv = []

        for (u, v) in uvs:
            if -0.1 <= u <= 1.1 and -0.1 <= v <= 1.1:
                validated_uv.append((u, 1.0 - v))
            else:
                validated_uv.append((0.0, 0.0))

        groups_out.append({
            "name" : f"mesh_{g_idx:03d}",
            "positions": positions,
            "uvs" : validated_uv,
            "normals" : normals,
            "faces" : faces,
        })

        if log_fn:
            log_fn(f"      mesh_{g_idx:03d}: {n_verts} verts, "f"{len(faces)} tris, stride={stride}", "info",)

    if not groups_out:
        if log_fn:
            log_fn("    \u21b3 No exportable mesh groups", "info")

        return 0

    obj_path = os.path.join(out_dir, f"{stem}_geometry.obj")
    _write_obj(obj_path, groups_out)

    if log_fn:
        log_fn(f"    \u21b3 Written: {os.path.basename(obj_path)}", "success")

    return len(groups_out)

# Main extraction entry point
def extract_gog(gog_path: str, out_dir: str, extract_tex: bool = True, extract_geo: bool = True, log_fn=None,) -> dict:
    os.makedirs(out_dir, exist_ok=True)

    with open(gog_path, "rb") as fh:
        data = fh.read()

    base = os.path.basename(gog_path)
    stem = os.path.splitext(base)[0]

    if log_fn:
        log_fn(f"  ┌ {base}", "heading")

    result = {"textures": 0, "meshes": 0}

    if extract_tex:
        result["textures"] = extract_dds(data, out_dir, stem, log_fn)

    if extract_geo:
        result["meshes"] = extract_geometry(data, out_dir, stem, log_fn)

    if log_fn:
        log_fn(
            f"  └ Done: {result['textures']} texture(s), {result['meshes']} mesh group(s)", "success",)

    return result

# GUI theme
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
WARN = "#ffb347"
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

def _draw_star(canvas: tk.Canvas, cx, cy, r, colour):
    points = []

    for i in range(10):
        angle  = math.radians(i * 36 - 90)
        radius = r if i % 2 == 0 else r * 0.42
        points.append(cx + radius * math.cos(angle))
        points.append(cy + radius * math.sin(angle))

    canvas.create_polygon(points, fill=colour, outline="", tags="star")

def _load_icon(root: tk.Tk):
    try:
        base_path = (sys._MEIPASS if getattr(sys, "frozen", False)
                     else os.path.dirname(os.path.abspath(__file__)))
        ico_path  = os.path.join(base_path, "app_icon.ico")

        if os.path.exists(ico_path):
            root.iconbitmap(ico_path)
    except Exception:
        pass

# Main application window
class GogExtractorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GOG Extractor")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.geometry("660x720")
        self._gog_files: list[str] = []
        self._out_dir = tk.StringVar(value="")
        self._do_textures = tk.BooleanVar(value=True)
        self._do_geometry = tk.BooleanVar(value=True)
        self._running = False
        _load_icon(self)
        self._build_ui()
        self._center()

    # UI construction
    def _build_ui(self):
        # Star canvas (background)
        self._star_canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self._star_canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.after(60, self._draw_stars)

        # Header
        hdr = tk.Frame(self, bg=PANEL, pady=14)
        hdr.pack(fill="x")
        tk.Label(hdr, text="GOG EXTRACTOR", font=FONT_TITLE, fg=ACCENT, bg=PANEL).pack()
        tk.Label(hdr, text="Sega Superstars Tennis | GOG Extractor Tool", font=("Arial", 9), fg=TEXT, bg=PANEL).pack(pady=(2, 0))
        sep = tk.Frame(self, height=5, bg=ACCENT)
        sep.pack(fill="x")
        body = tk.Frame(self, bg=BG, padx=28, pady=20)
        body.pack(fill="both", expand=True)

        # Input files
        self._section(body, "INPUT - .GOG FILES")
        file_row = tk.Frame(body, bg=BG)
        file_row.pack(fill="x", pady=(6, 0))
        self._btn(file_row, "+ ADD FILES",  self._add_files).pack(side="left")
        self._btn(file_row, "X CLEAR LIST", self._clear_files, secondary=True).pack(side="left", padx=(8, 0))
        list_frame = tk.Frame(body, bg=BORDER, pady=2, padx=2)
        list_frame.pack(fill="x", pady=(8, 0))
        inner = tk.Frame(list_frame, bg=SURFACE)
        inner.pack(fill="x")
        sb = tk.Scrollbar(inner, bg=BORDER, troughcolor=SURFACE, relief="flat", width=10)
        
        self._file_listbox = tk.Listbox(
            inner, height=6, bg=SURFACE, fg=TEXT,
            selectbackground=ACCENT, selectforeground=ACCENTTXT,
            font=FONT_LOG, relief="flat", bd=0,
            highlightthickness=0, activestyle="none",
            yscrollcommand=sb.set,
        )
        
        sb.config(command=self._file_listbox.yview)
        self._file_listbox.pack(side="left", fill="x", expand=True, padx=6, pady=4)
        sb.pack(side="right", fill="y")

        # Output folder
        self._section(body, "OUTPUT - DESTINATION FOLDER")
        out_row = tk.Frame(body, bg=BG)
        out_row.pack(fill="x", pady=(6, 0))
        out_box_frame = tk.Frame(out_row, bg=BORDER, pady=2, padx=2)
        out_box_frame.pack(side="left", fill="x", expand=True)
        
        tk.Entry(out_box_frame, textvariable=self._out_dir,
                 bg=SURFACE, fg=TEXT, insertbackground=ACCENT,
                 font=FONT_MONO, relief="flat", bd=4,
                 highlightthickness=0).pack(fill="x")
        
        self._btn(out_row, "BROWSE", self._browse_out).pack(side="left", padx=(8, 0))

        # Extraction options
        self._section(body, "EXTRACTION OPTIONS")

        opt_row = tk.Frame(body, bg=BG)
        opt_row.pack(fill="x", pady=(8, 0))
        self._make_checkbox(opt_row, "Extract DDS Textures (.dds)", self._do_textures).pack(side="left")
        self._make_checkbox(opt_row, "Extract 3-D Geometry (.obj)", self._do_geometry).pack(side="left", padx=(24, 0))

        # Geometry info panel
        info = tk.Frame(body, bg=SURFACE, padx=12, pady=8)
        info.pack(fill="x", pady=(8, 0))

        info_text = (
            "Geometry notes:  vertex stride = 48 B  (pos·uv·normal per vertex)\n"
            "Exports one .obj per .gog with all mesh groups as named objects.\n"
            "Open in Blender: File -> Import -> Wavefront (.obj)"
        )

        tk.Label(info, text=info_text, font=("Courier New", 8), fg=MUTED, bg=SURFACE, justify="left").pack(anchor="w")

        # Extract button
        self._extract_btn = tk.Button(
            body, text="EXTRACT", font=("Impact", 14),
            bg=ACCENT, fg=ACCENTTXT,
            activebackground=ACCENT2, activeforeground=ACCENTTXT,
            relief="flat", bd=0, padx=20, pady=12,
            cursor="hand2", command=self._start_extract,
        )
        self._extract_btn.pack(fill="x", pady=(18, 0))

        # Log
        self._section(body, "EXTRACTION LOG")
        log_frame = tk.Frame(body, bg=BORDER, pady=2, padx=2)
        log_frame.pack(fill="both", expand=True, pady=(6, 0))
        log_inner = tk.Frame(log_frame, bg=SURFACE)
        log_inner.pack(fill="both", expand=True)
        lsb = tk.Scrollbar(log_inner, bg=BORDER, troughcolor=SURFACE, relief="flat", width=10)
        
        self._log = tk.Text(
            log_inner, height=7, bg=SURFACE, fg=MUTED,
            font=FONT_LOG, relief="flat", bd=0,
            highlightthickness=0, state="disabled",
            wrap="word", yscrollcommand=lsb.set,
        )
        
        lsb.config(command=self._log.yview)
        self._log.pack(side="left", fill="both", expand=True, padx=6, pady=4)
        lsb.pack(side="right", fill="y")

        # Status bar
        self._status_var = tk.StringVar(value="Ready.")
        status = tk.Frame(self, bg=PANEL, pady=5)
        status.pack(fill="x", side="bottom")
        tk.Label(status, text="●", font=FONT_STATUS, fg=ACCENT, bg=PANEL).pack(side="left", padx=(12, 4))
        tk.Label(status, textvariable=self._status_var, font=FONT_STATUS, fg=TEXT, bg=PANEL).pack(side="left")

    def _draw_stars(self):
        w = self.winfo_width()
        h = self.winfo_height()
        self._star_canvas.delete("star")

        for (xf, yf, size) in STAR_POSITIONS:
            _draw_star(self._star_canvas, xf * w, yf * h, size, STAR_CLR)

    # Widget helpers
    def _section(self, parent, title):
        f = tk.Frame(parent, bg=BG)
        f.pack(fill="x", pady=(14, 0))
        tk.Label(f, text=title, font=("Arial", 8, "bold"), fg=ACCENT, bg=BG).pack(side="left")
        tk.Frame(f, bg=BORDER, height=2).pack(side="left", fill="x", expand=True, padx=(8, 0), pady=1)

    def _btn(self, parent, text, cmd, secondary=False):
        colours = (
            (PANEL, MUTED, SURFACE, TEXT)
            if secondary else
            (ACCENT, ACCENTTXT, ACCENT2, ACCENTTXT)
        )

        return tk.Button(
            parent, text=text, command=cmd, font=FONT_BTN,
            bg=colours[0], fg=colours[1],
            activebackground=colours[2], activeforeground=colours[3],
            relief="flat", bd=0, padx=12, pady=6, cursor="hand2",
        )

    def _make_checkbox(self, parent, label, var):
        return tk.Checkbutton(
            parent, text=label, variable=var,
            bg=BG, fg=TEXT, selectcolor=SURFACE,
            activebackground=BG, activeforeground=ACCENT,
            font=("Arial", 9, "bold"),
        )

    def _center(self):
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")

    def _log_write(self, msg: str, kind: str = "normal"):
        self._log.config(state="normal")

        colour_map = {
            "normal" : TEXT,
            "info" : MUTED,
            "success": SUCCESS,
            "error" : ERROR,
            "warn" : WARN,
            "heading": ACCENT,
        }

        colour = colour_map.get(kind, TEXT)
        tag    = f"tag_{kind}"
        self._log.tag_configure(tag, foreground=colour)
        self._log.insert("end", msg + "\n", tag)
        self._log.see("end")
        self._log.config(state="disabled")

    # Core actions
    def _add_files(self):
        paths = filedialog.askopenfilenames(
            title="Select .gog file(s)",
            filetypes=[("GOG containers", "*.gog"), ("All files", "*.*")],
        )

        for p in paths:
            if p not in self._gog_files:
                self._gog_files.append(p)
                self._file_listbox.insert("end", os.path.basename(p))

    def _clear_files(self):
        self._gog_files.clear()
        self._file_listbox.delete(0, "end")

    def _browse_out(self):
        d = filedialog.askdirectory(title="Select output folder")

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
        
        if not self._do_textures.get() and not self._do_geometry.get():
            messagebox.showwarning("Nothing to do", "Enable at least one extraction option.")
            return

        self._running = True
        self._extract_btn.config(state="disabled", text="EXTRACTING...", bg=SURFACE, fg=MUTED)
        self._status_var.set("Extracting...")
        self._log_write(f"Starting → {out}", "heading")

        threading.Thread(
            target=self._do_extract,
            args=(list(self._gog_files), out, self._do_textures.get(), self._do_geometry.get()),
            daemon=True,
        ).start()

    def _do_extract(self, files, out_dir, tex, geo):
        total_tex = 0
        total_geo = 0
        errors    = 0

        for path in files:
            try:
                res = extract_gog(
                    path, out_dir,
                    extract_tex=tex,
                    extract_geo=geo,
                    log_fn=self._log_write,
                )

                total_tex += res["textures"]
                total_geo += res["meshes"]
            except Exception as e:
                self._log_write(
                    f"ERROR: {os.path.basename(path)}: {e}", "error")
                errors += 1

        parts = []

        if tex:
            parts.append(f"{total_tex} texture(s)")

        if geo:
            parts.append(f"{total_geo} mesh group(s)")

        summary = ", ".join(parts)

        if errors == 0:
            self._log_write(f"All done! {summary} extracted.", "success")
            self.after(0, lambda: self._status_var.set(f"Done — {summary}"))
        else:
            self._log_write(
                f"Finished with {errors} error(s). {summary} extracted.", "error")
            self.after(0, lambda: self._status_var.set(
                f"Errors — {summary}"))

        self.after(0, self._reset_btn)

    def _reset_btn(self):
        self._running = False
        self._extract_btn.config(
            state="normal", text="EXTRACT", bg=ACCENT, fg=ACCENTTXT)

if __name__ == "__main__":
    app = GogExtractorApp()
    app.mainloop()