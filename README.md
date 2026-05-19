# getRaw — Auto Download Manga RAW

Tool tự động lấy link download manga từ các site host file, hỗ trợ giải mã link tốc độ cao.

---

## Tech Stack

- **Python 3.10+**
- **Flask** — local web server + SSE (Server-Sent Events)
- **requests + BeautifulSoup4** — scrape HTML
- **Playwright** *(Step 2 — chưa làm)* — headless browser tự động hoá

---

## Cài đặt

### 1. Clone / copy project về máy

```bash
git clone <repo-url>
cd raw-auto-get
```

### 2. Cài dependencies

```bash
pip3 install -r requirements.txt
```

> Nếu máy báo lỗi "externally-managed-environment" (macOS Homebrew Python):
> ```bash
> pip3 install -r requirements.txt --break-system-packages
> ```

### 3. Chạy app

```bash
python3 app.py
# hoặc
./run.sh
```

Browser tự mở `http://127.0.0.1:5050`

---

## Cấu trúc project

```
raw-auto-get/
├── app.py                  # Flask backend + scraping logic
├── requirements.txt        # Python dependencies
├── run.sh                  # Script chạy nhanh
├── README.md               # File này
└── templates/
    └── index.html          # Web UI (dark mode)
```

---

## Workflow

### ✅ Step 1 — Lấy link từ Web A (DONE)

**Web A ví dụ:** `https://manga-zip.com/raw/[tên-manga]/`

1. Nhập URL trang manga vào ô **Website URL**
2. Nhấn **Fetch Hosts** → app tự fetch trang, liệt kê toàn bộ host có sẵn (rapidgator, katfile, krakenfiles, v.v.) vào dropdown
3. Chọn host từ dropdown
4. Nhấn **Start** → app scrape và hiển thị real-time từng link kèm title tập
5. Copy từng link, hoặc **Copy All** / **Export .txt**

**API nội bộ:**
- `POST /hosts` — fetch trang, trả về danh sách host + số lượng link
- `POST /start` — bắt đầu scrape, trả về `session_id`
- `GET /stream/<session_id>` — SSE stream trả về từng link real-time

---

### 🔲 Step 2 — Giải mã link tốc độ cao qua Web B (TODO)

**Web B:** `https://unstrict.dugi.io.vn`

**Mục tiêu:** với mỗi link host (ví dụ rapidgator) lấy được ở Step 1:
1. Mở Web B bằng **Playwright** (headless browser — tránh 403 / JS rendering)
2. Paste link vào input
3. Click nút giải mã
4. Lấy link tốc độ cao từ output
5. Tự động download file về máy (hoặc trả link về UI để user download)

**Việc cần làm khi có máy mới:**

- [ ] Cài Playwright: `pip3 install playwright && playwright install chromium`
- [ ] Mở `https://unstrict.dugi.io.vn` trên trình duyệt, xác định:
  - Selector của ô input paste link (id / class / placeholder)
  - Selector của nút giải mã / submit
  - Selector của output link tốc độ cao
  - Hoặc check **DevTools → Network** xem site gọi API gì (nếu có API thì gọi thẳng, bỏ qua Playwright)
- [ ] Viết `step2_decoder.py` với Playwright
- [ ] Tích hợp vào `app.py`:
  - Thêm button **Decode & Download** trên UI
  - Sau Step 1 lấy được link list → Step 2 tự động chạy queue decode từng link
  - Hiển thị progress decode real-time qua SSE

**Ghi chú kỹ thuật:**
- Site trả 403 với `requests` thông thường → bắt buộc dùng Playwright (real browser engine)
- Cân nhắc dùng `playwright` async mode để không block Flask thread
- Có thể cần xử lý CAPTCHA nếu site có bảo vệ

---

## Dependencies

```
flask>=3.0.0
requests>=2.31.0
beautifulsoup4>=4.12.0
playwright>=1.44.0        # Step 2 — cài thêm khi làm Step 2
```

---

## Notes

- App chạy ngầm trên `localhost:5050`, không chiếm chuột
- Scraping chạy trong background thread riêng, UI không bị đơ
- SSL cert lỗi được tự động bypass (một số manga site dùng cert cũ)
- Đã test với: `manga-zip.com` — detect đúng 8 host (katfile, rapidgator, krakenfiles, frdl, dailyuploads, turbobit, cloubix, uploady)
