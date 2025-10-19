# PharmApp — YouTube Subtitle Indexer (Trình lập chỉ mục & tìm kiếm phụ đề/ transcript YouTube)

Ứng dụng desktop gọn nhẹ, **ưu tiên chạy cục bộ (local‑first)** để **lập chỉ mục, tìm kiếm, xem nhanh và xuất** phụ đề/ transcript từ thư viện tệp của bạn. Xây dựng bằng **Python + Tkinter** và **SQLite FTS5** cho tìm kiếm toàn văn tốc độ cao — phù hợp cho nhà nghiên cứu, sinh viên, và creator.

> Ứng dụng hoạt động **offline** với tệp `.srt/.vtt/.txt/.json`. Nếu cần tải transcript trực tuyến, bạn có thể tự tích hợp `yt-dlp`, `youtube-transcript-api` trong quy trình của mình.

---

## ✨ Tính năng

- **Tìm kiếm toàn văn (FTS5)** trên bộ sưu tập lớn.
- **Xem nhanh** dòng khớp (kèm timestamp).
- **Mở video tại mốc thời gian** (khi có URL).
- **Xuất kết quả** ra CSV/Markdown.
- **Xây dựng chỉ mục**: quét thư mục và (re)build chỉ mục tìm kiếm.
- **Hỗ trợ đa ngôn ngữ** (UTF‑8; tốt cho Anh/Việt).
- **Local‑first**: chỉ làm việc với tệp cục bộ, không cần internet.

> Điểm vào hiện tại: `index_search_view_gui_v6.py`.

---

## 🧩 Định dạng hỗ trợ

- **Phụ đề**: `.srt`, `.vtt`
- **Transcript**: `.txt`, `.json` (ví dụ JSON transcript YouTube)
- **Metadata tùy chọn**: `title/channel/URL` có thể suy từ tên file hoặc quản lý bằng CSV/JSON phụ.

Schema chỉ mục gợi ý: `video_id`, `title`, `channel`, `publish_date`, `language`, `start`, `end`, `text`. Bảng ảo FTS5 dùng cho truy vấn nhanh.

---

## 🚀 Cài đặt nhanh

### 1) Clone & tạo môi trường ảo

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

### 2) Cài thư viện cần thiết

Repo tối giản phụ thuộc. Gợi ý:

```bash
pip install pandas chardet tqdm
# Tùy chọn nếu muốn fetch transcript:
pip install yt-dlp youtube-transcript-api

# Nếu Python của bạn thiếu SQLite FTS5:
pip install pysqlite3-binary
```

> `tkinter` và `sqlite3` thường đi kèm Python. Trên Linux, cài Tk qua package manager (ví dụ `sudo apt-get install python3-tk`).

### 3) Chạy ứng dụng

```bash
python index_search_view_gui_v6.py
```

Chọn **thư mục dữ liệu** chứa phụ đề/ transcript của bạn. Ứng dụng sẽ **build chỉ mục** và hiển thị giao diện tìm kiếm.

---

## 🔍 Cách dùng

1. **Chọn thư mục dữ liệu** → nơi có `.srt/.vtt/.txt/.json`.
2. **Build/Rebuild Index** → phân tích tệp và tạo/cập nhật chỉ mục FTS5.
3. **Tìm kiếm** → nhập từ khóa/ cụm; kết quả hiển thị ngữ cảnh & timestamp.
4. **Open video / Reveal file** → mở video (nếu có URL) hoặc mở thư mục chứa file.
5. **Export** → lưu kết quả ra CSV/Markdown để phân tích/ chia sẻ.

> **Khắc phục sự cố**: nếu DB bị khóa (locked), hãy đóng app và xóa 2 file journal cạnh DB (ví dụ `subs_index.sqlite-wal`, `subs_index.sqlite-shm`), rồi mở lại và **Rebuild**.

---

## 📦 Đóng gói standalone (tùy chọn)

### Windows (.exe với PyInstaller)

```powershell
pyinstaller --noconfirm --clean --onefile --windowed ^
  --name "YT-Subtitle-Indexer" ^
  --icon assets\app.ico ^
  index_search_view_gui_v6.py
```

Nếu cần gom thêm tài nguyên (icon, DB mặc định, …), thêm:

```powershell
--add-data "assets;assets"
```

### macOS (.app với PyInstaller)

```bash
pyinstaller --noconfirm --clean --onefile --windowed   --name "YT-Subtitle-Indexer"   --icon assets/app.icns   index_search_view_gui_v6.py
```

Nếu embed tài nguyên/DB, thêm:

```bash
--add-data "assets:assets"
```

> Lần chạy đầu trên macOS có thể cần **Right‑click → Open** do Gatekeeper. Phân phối rộng rãi nên cân nhắc sign/notarize.

---

## 🗂️ Gợi ý cấu trúc thư mục

```
PharmApp_YouTube_Subtitle_Indexer/
├─ index_search_view_gui_v6.py
├─ assets/                 # icon, logo (tùy chọn)
├─ data/                   # phụ đề/ transcript của bạn
└─ index/                  # SQLite DB (vd: subs_index.sqlite)
```

Bạn có thể lưu thư viện ở bất kỳ đâu; app chỉ cần đường dẫn.

---

## 🧪 Mẹo sử dụng

- **Thiếu FTS5?** Nâng cấp Python/SQLite, hoặc `pip install pysqlite3-binary` và đảm bảo app import build đó trước.
- **Lỗi mã hóa (encoding)?** Dùng `chardet` để tự phát hiện nhiều encoding.
- **Thư viện lớn**: ưu tiên SSD/ ổ cục bộ để index/ search nhanh.
- **Sao lưu**: định kỳ backup `index/subs_index.sqlite` (và thư mục dữ liệu).

---

## 🗺️ Roadmap (ý tưởng)

- Tô đậm **highlight** kết quả & hiển thị **snippet**
- **Watch‑folder** & incremental indexing
- Batch fetch transcript qua `yt-dlp` / `youtube-transcript-api`
- Xuất **HTML** có timestamp click‑được
- Màn hình so sánh **multi‑window**

Rất hoan nghênh PR/Issue!

---

## 🤝 Đóng góp

1. Fork repository
2. Tạo nhánh: `git checkout -b feature/ten-tinh-nang`
3. Commit & mở Pull Request

Giữ GUI đơn giản, **đa nền tảng** (Windows/ macOS/ Linux).

---

## 📄 Giấy phép

Chưa có tệp giấy phép. Cho đến khi bổ sung, **mọi quyền được bảo lưu** bởi chủ sở hữu repository. Nếu cần tái sử dụng mã nguồn, vui lòng mở issue để trao đổi.

---

## 👤 Tác giả

- Chủ repo: **@nghiencuuthuoc**
- Một phần của hệ sinh thái **PharmApp**.
