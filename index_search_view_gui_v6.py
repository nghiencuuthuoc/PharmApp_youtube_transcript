#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
index_search_view_gui_v6.py
PharmApp Subtitle Indexer & Searcher (Tk GUI)
- Build/rebuild SQLite từ .vtt/.srt
- Tìm kiếm, mở link YouTube tại mốc thời gian
- Preview inline (collapsible)
- Reader Window: Treeview 2 cột (Time | Text), zebra rows, resize cột, cuộn dọc/ngang
  + Zoom (Ctrl+Wheel, +/- , Ctrl++/Ctrl+-), chọn Font & cỡ chữ, đổi Time fmt
  + Khi mở sẽ nhảy đúng dòng chứa thời điểm search
- Context menu + phím tắt đầy đủ
- Nút nào cũng có shortcut (hiện ngay trên nhãn nút)

Chạy:
    python index_search_view_gui_v6.py
"""

import os
import re
import shutil
import sqlite3
import threading
import webbrowser
import platform
import subprocess
from pathlib import Path
from typing import List, Tuple, Optional, Callable

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import tkinter.font as tkfont


# ================= THEME =================
def apply_pharmapp_theme(root: tk.Tk):
    root.configure(bg="#fdf5e6")
    style = ttk.Style(root)
    try:
        style.theme_use("default")
    except tk.TclError:
        pass

    text_color = "#2a2a2a"
    style.configure("TFrame", background="#fdf5e6")
    style.configure("TLabel", background="#fdf5e6", foreground=text_color, font=("Arial", 11))
    style.configure("TEntry", padding=5, foreground=text_color, fieldbackground="white")
    style.configure("TCombobox", padding=5, foreground=text_color, fieldbackground="white")

    style.configure(
        "TButton",
        font=("Arial", 10, "bold"),
        foreground="black",
        background="#f4a261",
        borderwidth=0,
        anchor="center",
        padding=(10, 6),
    )
    style.map(
        "TButton",
        background=[("active", "#e76f51")],
        relief=[("pressed", "flat"), ("!pressed", "flat")],
    )

    style.configure(
        "Treeview",
        background="white",
        foreground=text_color,
        fieldbackground="white",
        rowheight=25,
        font=("Arial", 10),
    )
    style.map("Treeview", background=[("selected", "#e9c46a")])
    style.configure(
        "Treeview.Heading",
        background="#b5838d",
        foreground="white",
        font=("Arial", 10, "bold"),
    )

    root.option_add("*TCombobox*Listbox.font", "Arial 10")
    root.option_add("*tearOff", False)


# ============== PARSERS / HELPERS ==============
VTT_CUE_LINE = re.compile(
    r"(?P<start>\d{2}:\d{2}:\d{2}\.\d{3})\s*-->\s*(?P<end>\d{2}:\d{2}:\d{2}\.\d{3})(?P<settings>.*)?"
)
SRT_TS = re.compile(
    r"(?P<start>\d{2}:\d{2}:\d{2}),(?P<sms>\d{3})\s*-->\s*(?P<end>\d{2}:\d{2}:\d{2}),(?P<ems>\d{3})(?:[^\n]*)?"
)

def hms_to_seconds(hms: str) -> float:
    if "." in hms:
        h, m, s_ms = hms.split(":")
        s, ms = s_ms.split(".")
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0
    h, m, s = hms.split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)

def seconds_to_fmt(sec: float, mode: str = "HH:MM:SS") -> str:
    total = int(round(sec))
    if mode == "Seconds":
        return str(total)
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    if mode == "MM:SS" and h == 0:
        return f"{m:02d}:{s:02d}"
    return f"{h:02d}:{m:02d}:{s:02d}"

def strip_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text).replace("&nbsp;", " ").strip()

def parse_vtt(path: Path):
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    i, n, idx = 0, len(lines), 0
    while i < n and lines[i].strip() != "":
        i += 1
    while i < n and lines[i].strip() == "":
        i += 1
    while i < n:
        if lines[i].strip().isdigit():
            i += 1
        if i >= n:
            break
        m = VTT_CUE_LINE.search(lines[i])
        if not m:
            i += 1
            continue
        start = hms_to_seconds(m.group("start"))
        end = hms_to_seconds(m.group("end"))
        i += 1
        buf = []
        while i < n and lines[i].strip() != "":
            buf.append(strip_tags(lines[i]))
            i += 1
        text = " ".join([b for b in buf if b]).strip()
        idx += 1
        yield idx, start, end, text
        while i < n and lines[i].strip() == "":
            i += 1

def parse_srt(path: Path):
    content = path.read_text(encoding="utf-8", errors="ignore")
    blocks = re.split(r"\n\s*\n", content.strip())
    idx = 0
    for b in blocks:
        lines = b.splitlines()
        if not lines:
            continue
        if lines[0].strip().isdigit():
            lines = lines[1:]
        if not lines:
            continue
        m = SRT_TS.search(lines[0])
        if not m:
            continue
        start = hms_to_seconds(m.group("start")) + int(m.group("sms")) / 1000.0
        end = hms_to_seconds(m.group("end")) + int(m.group("ems")) / 1000.0
        text = " ".join(strip_tags(x) for x in lines[1:] if x.strip())
        idx += 1
        yield idx, start, end, text


# ---------- find cue line number in file for a given time ----------
def _find_cue_line_for_time(path: Path, sec: float) -> Optional[int]:
    """
    Trả về line number (1-based) của dòng timestamp chứa sec trong file phụ đề.
    Nếu không trúng đoạn nào, trả về dòng gần nhất theo start<=sec hoặc gần nhất tuyệt đối.
    """
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return None
    best_i = None
    best_dist = 10**9
    for i, line in enumerate(lines, start=1):
        mv = VTT_CUE_LINE.search(line)
        if mv:
            s = hms_to_seconds(mv.group("start"))
            e = hms_to_seconds(mv.group("end"))
            if s <= sec < e:
                return i
            d = abs(s - sec)
            if d < best_dist:
                best_dist, best_i = d, i
            continue
        ms = SRT_TS.search(line)
        if ms:
            s = hms_to_seconds(ms.group("start")) + int(ms.group("sms")) / 1000.0
            e = hms_to_seconds(ms.group("end")) + int(ms.group("ems")) / 1000.0
            if s <= sec < e:
                return i
            d = abs(s - sec)
            if d < best_dist:
                best_dist, best_i = d, i
    return best_i


# ============== DB ==============
def open_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    ensure_schema(conn)
    return conn

def ensure_schema(conn: sqlite3.Connection):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cues(
            video_id TEXT,
            title    TEXT,
            path     TEXT,
            start_sec REAL,
            end_sec   REAL,
            text      TEXT,
            lang      TEXT,
            fmt       TEXT,
            cue_idx   INTEGER
        )
        """
    )
    cur = conn.execute("PRAGMA table_info(cues)")
    cols = {row[1] for row in cur.fetchall()}
    for c in ["end_sec", "lang", "fmt", "cue_idx"]:
        if c not in cols:
            conn.execute(
                f"ALTER TABLE cues ADD COLUMN {c} "
                f"{'REAL' if c=='end_sec' else ('INTEGER' if c=='cue_idx' else 'TEXT')}"
            )
    conn.execute("CREATE INDEX IF NOT EXISTS cues_text_idx ON cues(text)")
    conn.execute("CREATE INDEX IF NOT EXISTS cues_vid_time_idx ON cues(video_id, start_sec)")
    conn.execute("CREATE INDEX IF NOT EXISTS cues_path_time_idx ON cues(path, start_sec)")
    conn.commit()

def infer_meta_from_name(fname: str):
    vid = ""
    m = re.search(r"\[(?P<id>[A-Za-z0-9_-]{6,15})\]\.[a-zA-Z0-9.]+$", fname)
    if m:
        vid = m.group("id")
    stem = Path(fname).stem
    stem = re.sub(r"\s*\[[A-Za-z0-9_-]{6,15}\]$", "", stem)
    lang = ""
    parts = Path(fname).name.split(".")
    if len(parts) >= 3 and parts[-2].lower() not in ("vtt", "srt"):
        lang = parts[-2].lower()
    title = stem
    return vid, title, lang

def build_index(
    db_path: Path,
    subs_dir: Path,
    rebuild: bool = False,
    on_progress: Optional[Callable[[int, int, int], None]] = None,
) -> Tuple[int, int]:
    conn = open_db(db_path)
    if rebuild:
        conn.execute("DELETE FROM cues")
        conn.commit()

    files = list(subs_dir.rglob("*.vtt")) + list(subs_dir.rglob("*.srt"))
    total_files, cues_total = len(files), 0

    for idx, f in enumerate(files, start=1):
        try:
            fmt = f.suffix.lower().lstrip(".")
            vid, title, lang = infer_meta_from_name(f.name)
            parser = parse_vtt if fmt == "vtt" else parse_srt
            rows = []
            for cue_idx, start, end, text in parser(f):
                if not text:
                    continue
                rows.append((vid, title, str(f), float(start), float(end), text, lang, fmt, cue_idx))
            if rows:
                conn.executemany(
                    """
                    INSERT INTO cues(video_id,title,path,start_sec,end_sec,text,lang,fmt,cue_idx)
                    VALUES (?,?,?,?,?,?,?,?,?)
                    """,
                    rows,
                )
                cues_total += len(rows)
        except Exception:
            pass
        if on_progress:
            on_progress(idx, total_files, cues_total)

    conn.commit()
    return total_files, cues_total

def search_cues(db_path: Path, phrase: str, limit: int = 200, order_by: str = "video_then_time"):
    conn = open_db(db_path)
    q = f"%{phrase.lower()}%"
    base = "SELECT video_id,title,path,start_sec,end_sec,text,lang,fmt,cue_idx FROM cues WHERE lower(text) LIKE ? "
    if order_by == "time":
        base += " ORDER BY start_sec ASC "
    elif order_by == "time_desc":
        base += " ORDER BY start_sec DESC "
    else:
        base += " ORDER BY video_id, start_sec ASC "
    base += " LIMIT ?"
    return conn.execute(base, (q, limit)).fetchall()


# ============== READER (2 CỘT) ==============
class ReaderWindow:
    """Reader dùng Treeview 2 cột: Time | Text, có zebra rows, zoom/đổi font, đổi time fmt."""

    def __init__(self, master: tk.Tk, icon_img: Optional[tk.PhotoImage], path: Path, focus_sec: float, default_timefmt: str):
        self.master = master
        self.path = path
        self.focus_sec = float(focus_sec)
        self.timefmt = tk.StringVar(value=default_timefmt)

        self.font_family = tk.StringVar(value="Consolas")
        self.font_size = tk.IntVar(value=12)

        top = tk.Toplevel(master)
        self.top = top
        top.title(f"Reader — {path.name}")
        top.geometry("960x620")
        top.minsize(720, 420)
        top.transient(master)
        top.grab_set()
        top.focus_force()
        apply_pharmapp_theme(top)
        if icon_img:
            try:
                top.iconphoto(False, icon_img)
            except Exception:
                pass

        # Header
        hdr = ttk.Frame(top, padding=(8, 8, 8, 4))
        hdr.grid(row=0, column=0, sticky="ew")
        hdr.columnconfigure(0, weight=1)

        ttk.Label(hdr, text=str(path), font=("Arial", 11)).grid(row=0, column=0, sticky="w")
        ttk.Label(hdr, text="Time fmt:").grid(row=0, column=1, sticky="e", padx=(8, 4))
        tfc = ttk.Combobox(hdr, textvariable=self.timefmt, width=10,
                           values=["HH:MM:SS", "MM:SS", "Seconds"], state="readonly")
        tfc.grid(row=0, column=2, sticky="w", padx=(0, 10))
        tfc.bind("<<ComboboxSelected>>", lambda e: self._render_times_only())

        ttk.Label(hdr, text="Font:").grid(row=0, column=3, sticky="e")
        ffc = ttk.Combobox(hdr, textvariable=self.font_family, width=18,
                           values=self._candidate_fonts(), state="readonly")
        ffc.grid(row=0, column=4, sticky="w", padx=(4, 10))
        ffc.bind("<<ComboboxSelected>>", lambda e: self._apply_font())

        ttk.Label(hdr, text="Size:").grid(row=0, column=5, sticky="e")
        ttk.Button(hdr, text="–", width=3, command=self.zoom_out).grid(row=0, column=6, sticky="w", padx=(4, 2))
        ttk.Button(hdr, text="+", width=3, command=self.zoom_in).grid(row=0, column=7, sticky="w", padx=(0, 10))
        ttk.Button(hdr, text="Close (Esc)", command=top.destroy).grid(row=0, column=8, sticky="e")

        # Body: Treeview 2 cột + 2 scrollbar
        body = ttk.Frame(top, padding=(8, 0, 8, 8))
        body.grid(row=1, column=0, sticky="nsew")
        top.rowconfigure(1, weight=1)
        top.columnconfigure(0, weight=1)

        self.reader_style = ttk.Style(top)
        self.reader_style.configure("Reader.Treeview", font=("Consolas", 12), rowheight=26)
               # heading màu theo theme
        self.reader_style.configure("Reader.Treeview.Heading", font=("Arial", 10, "bold"),
                                    background="#b5838d", foreground="white")
        self.reader_style.map("Reader.Treeview", background=[("selected", "#e9c46a")])

        self.tv = ttk.Treeview(body, columns=("Time", "Text"), show="headings",
                               style="Reader.Treeview", selectmode="browse")
        self.tv.heading("Time", text="Time")
        self.tv.heading("Text", text="Text")
        self.tv.column("Time", width=140, anchor="w", stretch=False)
        self.tv.column("Text", width=700, anchor="w", stretch=True)
        self.tv.grid(row=0, column=0, sticky="nsew")
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

        ysb = ttk.Scrollbar(body, orient="vertical", command=self.tv.yview)
        xsb = ttk.Scrollbar(body, orient="horizontal", command=self.tv.xview)
        ysb.grid(row=0, column=1, sticky="ns")
        xsb.grid(row=1, column=0, sticky="ew")
        self.tv.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)

        self.tv.tag_configure("oddrow", background="#fff2dc")
        self.tv.tag_configure("evenrow", background="#fff7ea")

        # Load cues
        if path.suffix.lower() == ".vtt":
            self.cues = list(parse_vtt(path))
        elif path.suffix.lower() == ".srt":
            self.cues = list(parse_srt(path))
        else:
            self.cues = []
            self.tv.insert("", "end", values=("N/A", f"Reader not supported for {path.suffix}"))
            self.tv.configure(selectmode="none")

        # Render + select đúng dòng chứa focus_sec
        self._render_rows()
        idx = self._index_containing_or_closest(self.focus_sec)
        if idx is not None:
            iid = self._iid_from_index(idx)
            if iid:
                self.tv.selection_set(iid)
                self.tv.see(iid)

        # Bindings
        top.bind("<Escape>", lambda e: top.destroy())
        for seq in ("<Control-plus>", "<Control-KP_Add>", "<Control-equal>"):
            top.bind(seq, lambda e: self.zoom_in())
        for seq in ("<Control-minus>", "<Control-KP_Subtract>"):
            top.bind(seq, lambda e: self.zoom_out())
        top.bind("<Control-MouseWheel>", self._on_ctrl_wheel)
        top.bind("<Control-Button-4>", lambda e: self.zoom_in())
        top.bind("<Control-Button-5>", lambda e: self.zoom_out())
        top.bind("<Control-c>", self._copy_selected_row)
        self.tv.bind("<Return>", lambda e: "break")

        top.wait_window()

    # ----- fonts/zoom/timefmt -----
    def _candidate_fonts(self) -> List[str]:
        fams = sorted(set(tkfont.families()))
        preferred = ["Consolas", "DejaVu Sans Mono", "Fira Code", "Noto Sans Mono",
                     "Monaco", "Courier New", "JetBrains Mono", "Source Code Pro",
                     "Arial", "Noto Sans", "Times New Roman", "Noto Serif"]
        ordered = [f for f in preferred if f in fams]
        ordered += [f for f in fams if "Mono" in f and f not in ordered]
        return ordered[:30] if ordered else fams[:30]

    def _apply_font(self):
        fam = self.font_family.get()
        size = self.font_size.get()
        lspace = tkfont.Font(family=fam, size=size).metrics("linespace")
        rowh = max(22, int(lspace + 8))
        self.reader_style.configure("Reader.Treeview", font=(fam, size), rowheight=rowh)
        self.reader_style.configure("Reader.Treeview.Heading", font=("Arial", max(9, size-2), "bold"))
        self._render_rows(reuse_selection=True)

    def zoom_in(self):
        self.font_size.set(min(self.font_size.get() + 1, 40))
        self._apply_font()

    def zoom_out(self):
        self.font_size.set(max(self.font_size.get() - 1, 8))
        self._apply_font()

    def _on_ctrl_wheel(self, event):
        if getattr(event, "delta", 0) > 0:
            self.zoom_in()
        else:
            self.zoom_out()

    # ----- selection helpers -----
    def _index_containing_or_closest(self, sec: float) -> Optional[int]:
        if not self.cues:
            return None
        for i, (_ci, s, e, _t) in enumerate(self.cues):
            if s <= sec < e:
                return i
        candidates = [i for i, (_ci, s, _e, _t) in enumerate(self.cues) if s <= sec]
        if candidates:
            return max(candidates)
        return min(range(len(self.cues)), key=lambda i: abs(self.cues[i][1] - sec))

    def _iid_from_index(self, idx: int) -> Optional[str]:
        ch = self.tv.get_children("")
        if 0 <= idx < len(ch):
            return ch[idx]
        return None

    # ----- rendering -----
    def _render_rows(self, reuse_selection: bool = False):
        selected = self.tv.selection()
        self.tv.delete(*self.tv.get_children(""))

        mode = self.timefmt.get()
        for i, (_ci, s, e, txt) in enumerate(self.cues):
            tdisp = f"{seconds_to_fmt(s, mode)}–{seconds_to_fmt(e, mode)}"
            tag = "oddrow" if i % 2 else "evenrow"
            self.tv.insert("", "end", values=(tdisp, txt), tags=(tag,))

        if reuse_selection and selected:
            try:
                self.tv.selection_set(selected[0])
                self.tv.see(selected[0])
            except Exception:
                pass

    def _render_times_only(self):
        mode = self.timefmt.get()
        ch = self.tv.get_children("")
        for i, iid in enumerate(ch):
            if i < len(self.cues):
                s = self.cues[i][1]; e = self.cues[i][2]
                tdisp = f"{seconds_to_fmt(s, mode)}–{seconds_to_fmt(e, mode)}"
                self.tv.set(iid, "Time", tdisp)

    def _copy_selected_row(self, event=None):
        sel = self.tv.selection()
        if not sel:
            return "break"
        iid = sel[0]
        time_val = self.tv.set(iid, "Time")
        text_val = self.tv.set(iid, "Text")
        self.top.clipboard_clear()
        self.top.clipboard_append(f"{time_val}  {text_val}")
        return "break"


# ============== MAIN APP ==============
class App(ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=(6, 6, 6, 6))
        self.master = master
        self.grid(row=0, column=0, sticky="nsew")
        self._make_vars()
        self._build_ui()
        self._bind_events()

    # ----- Vars & icon
    def _make_vars(self):
        self.subs_dir_var = tk.StringVar()
        self.db_path_var = tk.StringVar(value="subs_index.sqlite")
        self.search_var = tk.StringVar()
        self.limit_var = tk.IntVar(value=150)
        self.status_var = tk.StringVar(value="Ready.")
        self.order_var = tk.StringVar(value="video_then_time")
        self.timefmt_var = tk.StringVar(value="HH:MM:SS")
        self.merge_window_var = tk.IntVar(value=0)

        self._build_thread = None
        self._sort_state = {"t": True, "Title": True, "Lang": True}
        self._preview_open = False
        self._current_rows = []

        self.icon_img = self._load_icon()

    def _load_icon(self) -> Optional[tk.PhotoImage]:
        try:
            icon_path = Path(__file__).parent / "assets" / "nct_logo.png"
            if icon_path.exists():
                img = tk.PhotoImage(file=str(icon_path))
                try:
                    self.master.iconphoto(True, img)
                except Exception:
                    pass
                return img
        except Exception:
            pass
        return None

    # ----- UI
    def _build_ui(self):
        # Line 1
        top1 = ttk.Frame(self)
        top1.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        top1.columnconfigure(1, weight=1)
        top1.columnconfigure(4, weight=1)

        ttk.Label(top1, text="Subs:").grid(row=0, column=0, sticky="w")
        self.entry_subs = ttk.Entry(top1, textvariable=self.subs_dir_var)
        self.entry_subs.grid(row=0, column=1, sticky="ew", padx=(6, 6))

        self.btn_browse = ttk.Button(top1, text="Browse (Ctrl+D)", command=self.on_browse_subs)
        self.btn_browse.grid(row=0, column=2, padx=(0, 6))

        ttk.Label(top1, text="DB:").grid(row=0, column=3, sticky="e")
        self.entry_db = ttk.Entry(top1, textvariable=self.db_path_var, width=28)
        self.entry_db.grid(row=0, column=4, sticky="ew", padx=(6, 6))

        self.btn_saveas = ttk.Button(top1, text="Save As (Ctrl+Shift+S)", command=self.on_browse_db)
        self.btn_saveas.grid(row=0, column=5)

        # Line 2 (Search rộng)
        top2 = ttk.Frame(self)
        top2.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        for col, w in [(0,0), (1,0), (2,0), (3,6), (4,0), (5,0), (6,0), (7,0), (8,0), (9,0), (10,0), (11,0), (12,0), (13,0), (14,0)]:
            top2.columnconfigure(col, weight=w)

        self.btn_build = ttk.Button(top2, text="Build (Ctrl+B)", command=lambda: self.start_build(False))
        self.btn_rebuild = ttk.Button(top2, text="Rebuild (Ctrl+Shift+B)", command=lambda: self.start_build(True))
        self.btn_build.grid(row=0, column=0, padx=(0, 6))
        self.btn_rebuild.grid(row=0, column=1, padx=(0, 12))

        ttk.Label(top2, text="Search:").grid(row=0, column=2, sticky="e")
        self.search_entry = ttk.Entry(top2, textvariable=self.search_var, width=10)
        self.search_entry.grid(row=0, column=3, sticky="ew", padx=(6, 6))

        ttk.Label(top2, text="Limit:").grid(row=0, column=4, sticky="e")
        self.limit_spin = ttk.Spinbox(top2, from_=1, to=5000, textvariable=self.limit_var, width=6)
        self.limit_spin.grid(row=0, column=5, padx=(6, 10))

        self.btn_search = ttk.Button(top2, text="Search (F3)", command=self.on_search)
        self.btn_clear = ttk.Button(top2, text="Clear (Ctrl+K)", command=self.on_clear_results)
        self.btn_search.grid(row=0, column=6, padx=(0, 6))
        self.btn_clear.grid(row=0, column=7, padx=(0, 10))

        ttk.Label(top2, text="Order:").grid(row=0, column=8, sticky="e")
        self.order_combo = ttk.Combobox(top2, textvariable=self.order_var, width=14,
                                        values=["video_then_time", "time", "time_desc"], state="readonly")
        self.order_combo.grid(row=0, column=9, padx=(6, 10))

        ttk.Label(top2, text="Time fmt:").grid(row=0, column=10, sticky="e")
        self.timefmt_combo = ttk.Combobox(top2, textvariable=self.timefmt_var, width=10,
                                          values=["HH:MM:SS","MM:SS","Seconds"], state="readonly")
        self.timefmt_combo.grid(row=0, column=11, padx=(6, 10))

        ttk.Label(top2, text="Merge±:").grid(row=0, column=12, sticky="e")
        self.merge_spin = ttk.Spinbox(top2, from_=0, to=5, textvariable=self.merge_window_var, width=4)
        self.merge_spin.grid(row=0, column=13, padx=(6, 0))
        ttk.Label(top2, text="s").grid(row=0, column=14, sticky="w")

        # Progress
        bar = ttk.Frame(self)
        bar.grid(row=2, column=0, sticky="ew", pady=(0, 4))
        bar.columnconfigure(0, weight=1)
        self.progress = ttk.Progressbar(bar, mode="determinate")
        self.progress.grid(row=0, column=0, sticky="ew")

        # Treeview
        cols = ("t", "Cue", "Title", "Lang", "Link")
        self.tv = ttk.Treeview(self, columns=cols, show="headings", height=16)
        for c, w in zip(cols, (90, 520, 260, 60, 260)):
            self.tv.heading(c, text=c, command=(lambda col=c: self._sort_by(col)))
            self.tv.column(c, width=w, anchor="w")
        self.tv.grid(row=3, column=0, sticky="nsew")
        self.rowconfigure(3, weight=1)
        self.columnconfigure(0, weight=1)

        yscroll = ttk.Scrollbar(self, orient="vertical", command=self.tv.yview)
        yscroll.grid(row=3, column=1, sticky="ns")
        self.tv.configure(yscrollcommand=yscroll.set)

        # Preview (collapsible)
        prev_hdr = ttk.Frame(self)
        prev_hdr.grid(row=4, column=0, sticky="ew")
        prev_hdr.columnconfigure(0, weight=1)
        self.preview_btn = ttk.Button(prev_hdr, text="Preview ⌄ (Ctrl+P)", command=self._toggle_preview)
        self.preview_btn.grid(row=0, column=0, sticky="w")

        self.preview_frame = ttk.Frame(self)
        self.preview_text = tk.Text(self.preview_frame, height=6, wrap="word", font=("Consolas", 10),
                                    bg="#fff7ea", fg="#2a2a2a", bd=0, relief="flat")
        self.preview_text.grid(row=0, column=0, sticky="nsew")
        self.preview_frame.rowconfigure(0, weight=1)
        self.preview_frame.columnconfigure(0, weight=1)

        # Status
        status = ttk.Frame(self)
        status.grid(row=5, column=0, sticky="ew")
        status.columnconfigure(0, weight=1)
        ttk.Label(status, textvariable=self.status_var).grid(row=0, column=0, sticky="w")

        # Context menu + accelerator text
        self.menu = tk.Menu(self, tearoff=False)
        self.menu.add_command(label="Open Link", accelerator="Ctrl+L", command=self.on_open_link)
        self.menu.add_command(label="Open in Reader (New Window)", accelerator="Ctrl+R", command=self.on_read_in_window)
        self.menu.add_command(label="Open Subtitle File", accelerator="Ctrl+O", command=self.on_open_file)
        self.menu.add_command(label="Open Containing Folder", accelerator="Ctrl+Shift+O", command=self.on_open_folder)
        self.menu.add_separator()
        self.menu.add_command(label="Copy Link", accelerator="Ctrl+Shift+C", command=self.on_copy_link)
        self.menu.add_command(label="Copy Cue", accelerator="Ctrl+C", command=self.on_copy_cue)

    def _bind_events(self):
        # Button-related
        self.search_entry.bind("<Return>", lambda e: self.on_search())
        self.timefmt_combo.bind("<<ComboboxSelected>>", lambda e: self._refresh_time_column())

        # Treeview
        self.tv.bind("<Double-1>", lambda e: self.on_open_link())
        self.tv.bind("<Button-3>", self._popup_menu)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._update_preview_for_selection())

        # Shortcuts
        self._bind_shortcuts_table()
        self._bind_global_shortcuts()

    # ----- Shortcuts for table/context (as before)
    def _bind_shortcuts_table(self):
        tv = self.tv
        tv.bind("<Return>", lambda e: (self.on_open_link(), "break"))
        tv.bind("<Control-l>", lambda e: (self.on_open_link(), "break"))
        tv.bind("<Control-r>", lambda e: (self.on_read_in_window(), "break"))
        tv.bind("<Control-o>", lambda e: (self.on_open_file(), "break"))
        tv.bind("<Control-Shift-O>", lambda e: (self.on_open_folder(), "break"))
        tv.bind("<Control-c>", lambda e: (self.on_copy_cue(), "break"))
        tv.bind("<Control-Shift-C>", lambda e: (self.on_copy_link(), "break"))
        tv.bind("<Menu>", self._keyboard_popup_menu)
        tv.bind("<Shift-F10>", self._keyboard_popup_menu)
        if platform.system() == "Darwin":
            tv.bind("<Command-l>", lambda e: (self.on_open_link(), "break"))
            tv.bind("<Command-r>", lambda e: (self.on_read_in_window(), "break"))
            tv.bind("<Command-o>", lambda e: (self.on_open_file(), "break"))
            tv.bind("<Command-Shift-O>", lambda e: (self.on_open_folder(), "break"))
            tv.bind("<Command-c>", lambda e: (self.on_copy_cue(), "break"))
            tv.bind("<Command-Shift-C>", lambda e: (self.on_copy_link(), "break"))

    # ----- Global shortcuts for ALL buttons/controls
    def _bind_global_shortcuts(self):
        root = self.master

        # Buttons
        root.bind("<Control-b>", lambda e: self.start_build(False))
        root.bind("<Control-Shift-B>", lambda e: self.start_build(True))
        root.bind("<Control-d>", lambda e: self.on_browse_subs())
        root.bind("<Control-Shift-S>", lambda e: self.on_browse_db())
        root.bind("<F3>", lambda e: self.on_search())
        root.bind("<Control-k>", lambda e: self.on_clear_results())
        root.bind("<Control-p>", lambda e: self._toggle_preview())

        # Search focus
        def _focus_search(event=None):
            self.search_entry.focus_set()
            self.search_entry.select_range(0, "end")
            return "break"
        root.bind("<Control-f>", _focus_search)

        # Order switches
        root.bind("<Control-Key-1>", lambda e: self._set_order("video_then_time"))
        root.bind("<Control-Key-2>", lambda e: self._set_order("time"))
        root.bind("<Control-Key-3>", lambda e: self._set_order("time_desc"))

        # Time format cycle
        root.bind("<Control-t>", lambda e: self._cycle_timefmt())

        # Merge focus
        root.bind("<Control-m>", lambda e: (self.merge_spin.focus_set(), "break"))

        # macOS equivalents
        if platform.system() == "Darwin":
            root.bind("<Command-b>", lambda e: self.start_build(False))
            root.bind("<Command-Shift-B>", lambda e: self.start_build(True))
            root.bind("<Command-d>", lambda e: self.on_browse_subs())
            root.bind("<Command-Shift-S>", lambda e: self.on_browse_db())
            root.bind("<Command-k>", lambda e: self.on_clear_results())
            root.bind("<Command-p>", lambda e: self._toggle_preview())
            root.bind("<Command-f>", _focus_search)
            root.bind("<Command-t>", lambda e: self._cycle_timefmt())
            root.bind("<Command-m>", lambda e: (self.merge_spin.focus_set(), "break"))
            root.bind("<Command-1>", lambda e: self._set_order("video_then_time"))
            root.bind("<Command-2>", lambda e: self._set_order("time"))
            root.bind("<Command-3>", lambda e: self._set_order("time_desc"))

    # ----- helpers for shortcuts
    def _set_order(self, val: str):
        self.order_var.set(val)
        self.order_combo.set(val)

    def _cycle_timefmt(self):
        vals = ["HH:MM:SS", "MM:SS", "Seconds"]
        cur = self.timefmt_var.get()
        try:
            idx = (vals.index(cur) + 1) % len(vals)
        except ValueError:
            idx = 0
        self.timefmt_var.set(vals[idx])
        self.timefmt_combo.set(vals[idx])
        self._refresh_time_column()

    # ----- Popup menu
    def _popup_menu(self, event):
        try:
            row = self.tv.identify_row(event.y)
            if row:
                self.tv.selection_set(row)
                self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def _keyboard_popup_menu(self, event=None):
        sel = self.tv.selection()
        if not sel:
            return "break"
        try:
            bbox = self.tv.bbox(sel[0], column="#1")
            if bbox:
                x, y, w, h = bbox
                rx = self.tv.winfo_rootx() + x + w // 2
                ry = self.tv.winfo_rooty() + y + h // 2
            else:
                raise Exception("no bbox")
        except Exception:
            rx = self.tv.winfo_rootx() + 20
            ry = self.tv.winfo_rooty() + 20
        self.menu.tk_popup(rx, ry)
        self.menu.grab_release()
        return "break"

    # ----- Sorting / Preview helpers
    def _toggle_preview(self):
        self._preview_open = not self._preview_open
        if self._preview_open:
            self.preview_btn.configure(text="Preview ⌃ (Ctrl+P)")
            self.preview_frame.grid(row=4, column=0, sticky="nsew", pady=(0, 4))
        else:
            self.preview_btn.configure(text="Preview ⌄ (Ctrl+P)")
            self.preview_frame.grid_forget()

    def _sort_by(self, col: str):
        if col not in self._sort_state:
            return
        asc = self._sort_state[col]
        items = [(self.tv.set(k, col), k) for k in self.tv.get_children("")]
        if col == "t":
            items = [(float(self.tv.item(k, "tags")[0].split("::")[3]), k) for (_, k) in items]
        else:
            items = [(self.tv.set(k, col).casefold(), k) for (_, k) in items]
        items.sort(key=lambda x: x[0], reverse=(not asc))
        for i, (_, k) in enumerate(items):
            self.tv.move(k, "", i)
        self._sort_state[col] = not asc

    def _refresh_time_column(self):
        mode = self.timefmt_var.get()
        for iid in self.tv.get_children(""):
            tag = self.tv.item(iid, "tags")[0]
            start = float(tag.split("::")[3])
            self.tv.set(iid, "t", seconds_to_fmt(start, mode))

    # ----- File dialogs
    def on_browse_subs(self):
        d = filedialog.askdirectory(title="Choose subtitles folder")
        if d:
            self.subs_dir_var.set(d)

    def on_browse_db(self):
        f = filedialog.asksaveasfilename(
            title="Choose / create SQLite DB",
            defaultextension=".sqlite",
            filetypes=[("SQLite DB", "*.sqlite *.db"), ("All files", "*.*")],
        )
        if f:
            self.db_path_var.set(f)

    # ----- Build / Rebuild
    def start_build(self, rebuild: bool):
        subs_dir = Path(self.subs_dir_var.get().strip())
        db_path = Path(self.db_path_var.get().strip())
        if not subs_dir.exists():
            messagebox.showwarning("Missing", "Please choose a valid Subs Folder.")
            return
        if self._build_thread and self._build_thread.is_alive():
            messagebox.showinfo("Running", "A build is already in progress.")
            return

        self.progress.configure(value=0, maximum=100)
        self.status_var.set("Indexing…")
        self.btn_build.state(["disabled"])
        self.btn_rebuild.state(["disabled"])
        self.btn_search.state(["disabled"])

        def on_progress(done, total, cues):
            pct = int(done / total * 100) if total else 0
            self.master.after(0, lambda: self._update_progress(pct, done, total, cues))

        def worker():
            try:
                total_files, cues_total = build_index(db_path, subs_dir, rebuild=rebuild, on_progress=on_progress)
                self.master.after(0, lambda: self._finish_build(total_files, cues_total))
            except Exception as e:
                self.master.after(0, lambda: self._finish_build(0, 0, error=str(e)))

        self._build_thread = threading.Thread(target=worker, daemon=True)
        self._build_thread.start()

    def _update_progress(self, pct: int, done: int, total: int, cues: int):
        self.progress.configure(value=pct, maximum=100)
        self.status_var.set(f"Indexing… {done}/{total} files, {cues} cues")

    def _finish_build(self, total_files: int, cues_total: int, error: Optional[str] = None):
        self.btn_build.state(["!disabled"])
        self.btn_rebuild.state(["!disabled"])
        self.btn_search.state(["!disabled"])
        if error:
            self.status_var.set(f"Error: {error}")
            messagebox.showerror("Build failed", error)
        else:
            self.status_var.set(f"Done. Indexed {cues_total} cues from {total_files} files.")

    # ----- Search
    def on_search(self):
        db_path = Path(self.db_path_var.get().strip())
        phrase = self.search_var.get().strip()
        limit = max(1, int(self.limit_var.get()))
        if not db_path.exists():
            messagebox.showwarning("DB not found", "SQLite DB file not found. Please Build/Rebuild first.")
            return
        if not phrase:
            messagebox.showwarning("Empty", "Please enter a search phrase.")
            return

        try:
            rows = search_cues(db_path, phrase, limit=limit, order_by=self.order_var.get())
            mwin = int(self.merge_window_var.get())
            if mwin > 0:
                rows = self._merge_rows(rows, mwin)
        except Exception as e:
            messagebox.showerror("Search failed", str(e))
            return

        self._current_rows = rows
        self._fill_results(rows)
        self.status_var.set(f"{len(rows)} result(s) for: {phrase}")

    def _merge_rows(self, rows, window_sec: int):
        merged, buf = [], None
        for r in rows:
            vid, title, path, start, end, text, lang, fmt, cue_idx = r
            if buf is None:
                buf = [vid, title, path, start, end, text, lang, fmt, cue_idx]
                continue
            if path == buf[2] and start - buf[4] <= window_sec:
                buf[4] = max(buf[4], end)
                buf[5] = (buf[5] + " " + text).strip()
            else:
                merged.append(tuple(buf)); buf = [vid, title, path, start, end, text, lang, fmt, cue_idx]
        if buf is not None:
            merged.append(tuple(buf))
        return merged

    def on_clear_results(self):
        for item in self.tv.get_children():
            self.tv.delete(item)
        self.status_var.set("Cleared.")

    def _fill_results(self, rows: List[tuple]):
        self.on_clear_results()
        mode = self.timefmt_var.get()
        for r in rows:
            vid, title, path, start, end, text, lang, fmt, cue_idx = r
            link = f"https://youtu.be/{vid}?t={int(start)}" if vid else path
            tdisp = seconds_to_fmt(start, mode)
            iid = self.tv.insert("", "end", values=(tdisp, text, title or "(unknown)", lang or "", link))
            self.tv.item(iid, tags=(f"path::{path}::start::{start}",))

    # ----- Preview
    def _update_preview_for_selection(self):
        if not self._preview_open:
            return
        sel = self.tv.selection()
        if not sel:
            return
        tag = self.tv.item(sel[0], "tags")[0]
        parts = tag.split("::")
        path = parts[1]
        start = float(parts[3])
        try:
            self._load_preview(Path(path), start)
        except Exception as e:
            self.preview_text.delete("1.0", "end")
            self.preview_text.insert("end", f"Preview failed: {e}")

    def _load_preview(self, path: Path, start_sec: float, radius: int = 4):
        if path.suffix.lower() == ".vtt":
            cues = list(parse_vtt(path))
        elif path.suffix.lower() == ".srt":
            cues = list(parse_srt(path))
        else:
            self.preview_text.delete("1.0", "end")
            self.preview_text.insert("end", f"Preview not supported for {path.suffix}")
            return
        idx = 0
        for i, (_ci, s, e, _tx) in enumerate(cues):
            if s <= start_sec <= e or (start_sec < s and i == 0) or (i>0 and cues[i-1][2] <= start_sec <= s):
                idx = i
                break
        begin = max(0, idx - radius)
        end = min(len(cues), idx + radius + 1)

        self.preview_text.delete("1.0", "end")
        for j in range(begin, end):
            ci, s, e, tx = cues[j]
            mark = ">> " if j == idx else "   "
            t1 = seconds_to_fmt(s, self.timefmt_var.get())
            t2 = seconds_to_fmt(e, self.timefmt_var.get())
            self.preview_text.insert("end", f"{mark}{t1}–{t2}  {tx}\n")
        self.preview_text.see("end")

    # ----- Actions
    def _get_selected(self):
        sel = self.tv.selection()
        if not sel:
            return None
        return self.tv.item(sel[0], "values"), self.tv.item(sel[0], "tags")

    def on_open_link(self):
        vt = self._get_selected()
        if not vt: return
        vals, _ = vt
        link = vals[4]
        if link:
            try: webbrowser.open(link)
            except Exception as e: messagebox.showerror("Open failed", str(e))

    def _open_editor_at_line(self, path: str, line_no: int) -> bool:
        """Cố gắng mở external editor tại line_no. VS Code / Notepad++ / Sublime."""
        if shutil.which("code"):
            try:
                subprocess.Popen(["code", "--goto", f"{path}:{line_no}"])
                return True
            except Exception:
                pass
        if shutil.which("notepad++"):
            try:
                subprocess.Popen(["notepad++", "-n", str(line_no), path])
                return True
            except Exception:
                pass
        if shutil.which("subl"):
            try:
                subprocess.Popen(["subl", "-n", f"{path}:{line_no}"])
                return True
            except Exception:
                pass
        return False

    def on_open_file(self):
        vt = self._get_selected()
        if not vt: return
        _vals, tags = vt
        path = Path(tags[0].split("::")[1])
        start_sec = float(tags[0].split("::")[3])
        line_no = _find_cue_line_for_time(path, start_sec)

        if line_no is not None and self._open_editor_at_line(str(path), int(line_no)):
            return

        try:
            ReaderWindow(self.master, self.icon_img, path, start_sec, self.timefmt_var.get())
        except Exception as e:
            try:
                if platform.system() == "Windows":
                    os.startfile(str(path))  # type: ignore
                elif platform.system() == "Darwin":
                    subprocess.run(["open", str(path)], check=False)
                else:
                    subprocess.run(["xdg-open", str(path)], check=False)
            except Exception:
                messagebox.showerror("Open failed", str(e))

    def on_open_folder(self):
        vt = self._get_selected()
        if not vt: return
        _vals, tags = vt
        path = tags[0].split("::")[1]
        try:
            if platform.system() == "Windows":
                subprocess.run(["explorer", "/select,", path])
            elif platform.system() == "Darwin":
                subprocess.run(["open", "-R", path], check=False)
            else:
                subprocess.run(["xdg-open", str(Path(path).parent)], check=False)
        except Exception as e:
            messagebox.showerror("Open folder failed", str(e))

    def on_copy_link(self):
        vt = self._get_selected()
        if vt:
            vals, _ = vt
            self.clipboard_clear()
            self.clipboard_append(vals[4])
            self.status_var.set("Link copied.")

    def on_copy_cue(self):
        vt = self._get_selected()
        if vt:
            vals, _ = vt
            self.clipboard_clear()
            self.clipboard_append(vals[1])
            self.status_var.set("Cue copied.")

    def on_read_in_window(self):
        vt = self._get_selected()
        if not vt: return
        _vals, tags = vt
        parts = tags[0].split("::")
        path = Path(parts[1])
        start = float(parts[3])
        ReaderWindow(self.master, self.icon_img, path, start, self.timefmt_var.get())


# ============== MAIN ==============
def main():
    root = tk.Tk()
    root.title("PharmApp Subtitle Indexer & Searcher — v6")
    root.geometry("1100x600")
    root.minsize(860, 440)
    apply_pharmapp_theme(root)

    root.rowconfigure(0, weight=1)
    root.columnconfigure(0, weight=1)

    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
