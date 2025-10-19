# PharmApp — YouTube Subtitle Indexer

A lightweight, local‑first desktop app to **index, search, preview, and export** YouTube **subtitles/transcripts** from your own files. Built with **Python + Tkinter** and **SQLite FTS5** for fast full‑text search, it’s ideal for researchers, students, and creators who keep subtitle/transcript libraries on disk.

> Works fully **offline** with local `.srt/.vtt/.txt/.json` files. You can integrate online fetching (e.g., `yt-dlp`, `youtube-transcript-api`) in your own pipeline if needed.

---

## ✨ Features

- **Full‑text search (FTS5)** across large collections.
- **Instant preview** of matched lines with timestamps.
- **Open video at timestamp** (when a video URL is available).
- **Export results** to CSV/Markdown.
- **Index builder**: scan folders and (re)build the search index.
- **Multilingual‑friendly** (UTF‑8; English/Vietnamese ready).
- **Offline‑first**: operates on local files only.

> Current code entry point: `index_search_view_gui_v6.py` (see the _Code_ tab).

---

## 🧩 Supported inputs

- **Subtitle files**: `.srt`, `.vtt`
- **Transcript files**: `.txt`, `.json` (e.g., YouTube transcript JSON)
- **Optional metadata**: channel/title/video URL can be inferred from filenames or maintained in your own sidecar CSV/JSON.

The index typically stores: `video_id`, `title`, `channel`, `publish_date`, `language`, `start`, `end`, `text`. An FTS5 virtual table powers fast text queries.

---

## 🚀 Quick Start

### 1) Clone & create a virtual environment

```bash
git clone https://github.com/nghiencuuthuoc/PharmApp_YouTube_Subtitle_Indexer.git
cd PharmApp_YouTube_Subtitle_Indexer

# Windows
python -m venv .venv
.venv\Scripts\activate

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
```

### 2) Install dependencies

This repo keeps dependencies minimal. Commonly used packages:

```bash
pip install pandas chardet tqdm
# Optional if you plan to fetch transcripts:
pip install yt-dlp youtube-transcript-api

# If your Python lacks SQLite FTS5 support:
pip install pysqlite3-binary
```

> `tkinter` and `sqlite3` ship with most Python distributions. On Linux, install Tk via your package manager (e.g., `sudo apt-get install python3-tk`).

### 3) Run the app

```bash
python index_search_view_gui_v6.py
```

Point the app at a **folder** that contains your subtitle/transcript files. The app will **build an index** and show the search UI.

---

## 🔍 How to use

1. **Select data folder** → where your `.srt/.vtt/.txt/.json` live.
2. **Build/Rebuild index** → parse files and create/update the SQLite FTS5 index.
3. **Search** → type keywords/phrases; matched rows show context & timestamps.
4. **Open video / Reveal file** → open source video (if URL known) or show the file in Finder/Explorer.
5. **Export** → save results to CSV or Markdown for analysis or sharing.

> **Troubleshooting**: if the database appears locked, close the app and delete the journal files beside the DB (e.g., `subs_index.sqlite-wal`, `subs_index.sqlite-shm`), then relaunch and **Rebuild**.

---

## 📦 Build a standalone app (optional)

### Windows (.exe via PyInstaller)

```powershell
pyinstaller --noconfirm --clean --onefile --windowed ^
  --name "YT-Subtitle-Indexer" ^
  --icon assets\app.ico ^
  index_search_view_gui_v6.py
```

If bundling extra assets (icons, a default DB, etc.), add for Windows:

```powershell
--add-data "assets;assets"
```

### macOS (.app via PyInstaller)

```bash
pyinstaller --noconfirm --clean --onefile --windowed   --name "YT-Subtitle-Indexer"   --icon assets/app.icns   index_search_view_gui_v6.py
```

If you embed a default database or assets, add on macOS:

```bash
--add-data "assets:assets"
```

> On macOS, you may need to right‑click → **Open** the first time due to Gatekeeper. For distribution, consider signing/notarization.

---

## 🗂️ Suggested project layout

```
PharmApp_YouTube_Subtitle_Indexer/
├─ index_search_view_gui_v6.py
├─ assets/                 # icons, logos (optional)
├─ data/                   # your subtitles/transcripts
└─ index/                  # SQLite DB (e.g., subs_index.sqlite)
```

You can keep transcripts anywhere; the app just needs a path.

---

## 🧪 Tips

- **FTS5 missing?** Upgrade Python/SQLite, or `pip install pysqlite3-binary` and ensure your app imports that build first.
- **Encoding issues?** Use `chardet` to auto‑detect mixed encodings.
- **Large libraries**: prefer SSD/local disk for faster indexing and search.
- **Backups**: periodically back up `index/subs_index.sqlite` (and your data folder).

---

## 🗺️ Roadmap ideas

- Highlight matches & show rich snippets
- Watch‑folder & incremental indexing
- Batch fetch transcripts via `yt-dlp` / `youtube-transcript-api`
- HTML exports with clickable timestamps
- Multi‑window compare view

PRs and issues are welcome!

---

## 🤝 Contributing

1. Fork the repo
2. Create a branch: `git checkout -b feature/my-feature`
3. Commit and open a Pull Request

Please keep the GUI simple and cross‑platform.

---

## 📦 Releases

- Latest release: **v6** (Oct 19, 2025). See the **Releases** page for packaged builds/assets.

---

## 📄 License

No license file is present yet. Until one is added, all rights are reserved by the repository owner. If you want to reuse this code, please open an issue to discuss licensing.

---

## 👤 Author

- Repo owner: **@nghiencuuthuoc**
- Part of the broader **PharmApp** tooling ecosystem.
