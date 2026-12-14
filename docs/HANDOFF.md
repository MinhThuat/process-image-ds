# Flat Studio — Bàn giao (đọc file này trước khi tiếp tục)

Chuyển ảnh trang phục mặc thật → **layout/rập PHẲNG** (cut-and-sew, in tràn). Có web app Windows.
Ngày cập nhật gần nhất: 2026-09-18.

## 0. Đọc nhanh cho session sau
- Toàn bộ chương trình nằm ở `studio/`. Đây là 1 git repo riêng (remote: `github.com/MinhThuat/process-image-ds`, nhánh `main`).
- **Không có `.codegraph/`** → làm việc bình thường (bỏ qua quy tắc CodeGraph trong CLAUDE.md).
- Giao hàng cho khách bằng **`flat_studio.zip`** (nén từ `studio/`, KÈM `.git`, `bin/`, `.env`).
- Sửa file **code thuần** (flat_pipeline.py, server.py, index.html) → khách `git push` là autoupdate được.
  Sửa `bin/` hoặc `.env` → **phải gửi lại zip** (2 thứ này trong `.gitignore`).

## 1. Pipeline lõi (`studio/flat_pipeline.py`)
1. **Vision `dola-seed`** (ARK/BytePlus ModelArk, OpenAI-compatible) nhìn ảnh → trả JSON (bbox 0–1000 + mô tả phẳng).
   - Model chính: `seed-2-0-lite-260428` (dola-seed lite); backup: `seed-2-0-mini-260428` (dola-seed mini). (Đổi 2026-09-18; `VMODELS` trong flat_pipeline.py.)
   - Toạ độ chuẩn hoá **0–1000** → nhân `w/1000, h/1000` ra pixel (`crop_norm`).
   - Ảnh gửi vision **thu nhỏ ≤1152px** (`_vision_uri`) cho nhanh (không đổi bbox).
2. **Gen**: `gen_panel()` thử `chatgpt-imagegen` (backend codex) trước → lỗi thì fallback **OpenArt Seedream 4.5**.
3. **Ghép/cắt nền** tuỳ mode.

### ARK key & song song (QUAN TRỌNG)
- ARK **serialize theo KEY** (1 request/lần/key). Đã kiểm chứng bằng test.
- → Hỗ trợ **nhiều key**: `.env` có `ARK_API_KEY`, `ARK_API_KEY2`, `ARK_API_KEY3…` hoặc `ARK_API_KEYS=k1,k2`.
  `_ark_keys()`/`_ark_clients()` nạp hết; front/back và mỗi người chạy trên key khác nhau → **song song thật**.
- 1 key thì vision front+back gộp 1 request (`seed_two_images`) — KHÔNG nhanh hơn (đo được ~296s ≈ 300s), chỉ 2 key mới nhanh gấp đôi.

### Gen codex — lưu ý
- `chatgpt-imagegen` **KHÔNG spawn CLI**, mà POST thẳng `chatgpt.com/backend-api/codex/responses`, dùng token `~/.codex/auth.json`.
- Gen 4 panel song song: chạy panel ĐẦU một mình để refresh token (tránh đua xoay refresh_token) rồi mới bung — `_gen_assemble`. `FLAT_GEN_WORKERS` (mặc định 4).

## 2. MODE — CHỈ CÒN 2 (đã gộp 2026-09-18, bỏ hết mode cũ, KHÔNG ghép thành phẩm nữa)
| CLI | UI | Output |
|---|---|---|
| `--pieces` (mặc định) | Tách mảnh | auto nhận VÁY vs ÁO+QUẦN → mỗi mảnh 1 file. Áo/quần: full-bleed chữ nhật (tràn kín). Váy: cắt cong theo silhouette (`cutout()`, nền trong suốt). Tách từng người. |
| `--art` | Art phẳng | 1 bản vẽ CAD phẳng nguyên bộ, mặt trước (đúng `--outfit` cũ, đổi tên). Tách từng người. |

- **Mảnh áo+quần**: `ao_truoc/sau`, `quan_truoc/sau`. **Tay** (mọi phần đều trước/sau): vision trả `sleeves_same` + `sl_front/sl_back` (tay trái) `sr_front/sr_back` (tay phải). Giống → `tay_truoc/sau` (2 mảnh); khác → `tay_trai_truoc/sau` + `tay_phai_truoc/sau` (4 mảnh). Sinh bởi `_pieces_plan(js)` + `_make_piece(spec,...)`.
- **Mảnh váy**: `than_truoc/sau` (bodice 3-lỗ) + `ta_truoc/sau` (tà) — gen `FLAT+SHAPE_*` nền xám → `cutout()` cắt cong, nền trong suốt.
- **Full-bleed phải ĐỤC**: `_make_piece` gọi `_flatten_white()` cho áo/quần/tay (codex hay trả PNG nền trắng = trong suốt → ghép lên trắng). Mảnh váy KHÔNG flatten (giữ trong suốt).
- **Gen lẻ**: pipeline ghi `pieces.json` (vision) vào thư mục run. `--only <slug,...>` chỉ gen mảnh đó; `--cache <pieces.json>` nạp lại mô tả, BỎ vision. UI: nút ⟳ trên mỗi mảnh (`/regen`, dùng desc cũ) + ô "chỉ gen mảnh chọn" trước khi chạy.
- **Mặt sau**: mặc định 1 ảnh → `seed_pieces(..., "infer")` TỰ SUY từ họa tiết trước; `--back b.png` (2 ảnh, `"two"`) hoặc `--combined` (1 ảnh có cả 2 mặt, `"combined"`) → lưng THẬT.
- **Vision gộp** `seed_pieces`: 1 lần trả `{type, <panel descs 2 mặt>}` (prompt `_PIECES_INTRO[infer|two|combined]` + `_PIECES_SCHEMA`).
- Cả 2 mode dùng `_run_perperson` (detect người → song song đa key). `--back/--combined` bỏ qua detect (1 trang phục).
- Prompt gen: `PANEL_BLEED` (áo/quần/tay, có neo `{base}` — xem lỗi #10); `DRESS_FAITHFUL`+`SHAPE_BODICE`/`SHAPE_FAN` (váy); `OUTFIT_FLAT` (art).
- **Mode Tách mảnh có 2 KIỂU VẼ** (2026-09-18, cờ `--flat` / checkbox "Vẽ phẳng vector"):
  - Mặc định (3D): `PANEL_BLEED` + `DRESS_FAITHFUL` — giữ NGUYÊN chi tiết/bóng/nổi giả-3D, chỉ tách panel.
  - `--flat`: `PANEL_BLEED_FLAT` + `DRESS_FLAT` — vẽ VECTOR phẳng (bỏ 3D/bóng) như bản gốc ban đầu.
  - Nối cờ: `_make_piece(..., flat)` ← `run_pieces_one` ← `run_pieces`; server `/run` & `/regen` nhận `flat`; UI checkbox `cbflat`. So sánh: `ex6 ex6/SO_SANH_3D_vs_PHANG.jpg`.

## 3. Web app (Windows, `studio/`)
- `setup.bat` (chạy 1 lần, không cần admin): tải Python+Node+Git portable vào `%USERPROFILE%\dsds_studio\tools`,
  pip (aiohttp/pillow/opencv/scipy/openai/dotenv), codex (npm), **tự tải `openart.exe`** (GitHub release), rồi
  đăng nhập **OpenArt → codex**. Dùng `call` cho npm/codex (.cmd) để không tắt giữa chừng; giải nén bằng `%SystemRoot%\System32\tar.exe`.
- `start.bat`: `chcp 65001`, nạp `_env.bat`, chạy autoupdate (bản copy ngoài repo), mở trình duyệt, **vòng lặp** chạy `server.py` (Restart = thoát rồi bật lại).
- `server.py` (aiohttp): upload/paste/drag ảnh, `/run` (mode→flag), `/state` (poll log+ảnh), `/reveal` (mở folder), `/codex/*`, `/restart`. Dữ liệu để **NGOÀI** studio: `../flat_studio_data/` (env `STUDIO_DATA` override).
- `index.html`: theme "bàn cắt", canvas hiện crop/panel/final, nút mode, nút **Restart** luôn hiện + heartbeat 8s (báo codex hết hạn/có code mới), badge codex hết hạn.
- `_env.bat`: set **`PYTHONUTF8=1`** + PATH tools.
- `autoupdate.sh`: chạy từ bản copy `%TEMP%` (start.bat truyền repo dir), `git fetch`+`reset --hard` mỗi 60s.

## 4. Binaries (`studio/bin/`, trong `.gitignore` → chỉ vào zip)
- `chatgpt-imagegen` = **script Python** (chạy qua `python`, `_launcher` tự thêm interpreter trên Windows).
  - `FALLBACK_VERSION = "0.154.0"` (đã sửa; 0.130.0 bị backend từ chối "requires newer Codex").
- `openart` = **binary Linux (ELF)**; `openart.exe` = bản Windows (setup tự tải). `_win_native_ok` chặn chạy ELF trên Windows.

## 5. Các LỖI đã gặp & cách sửa (để khỏi lặp lại)
1. **`WinError 193`**: chatgpt-imagegen là script python chạy như .exe → sửa: chạy qua python (`_launcher`). openart ELF trên Windows → tải `openart.exe`.
2. **setup.bat tắt sau khi tải Node**: gọi `npm.cmd` thiếu `call` → thêm `call`.
3. **`tar: Cannot connect to C:`**: PortableGit chèn GNU tar vào PATH → dùng `%SystemRoot%\System32\tar.exe`.
4. **autoupdate `Permission denied`**: script tự ghi đè chính nó → chạy từ bản copy `%TEMP%`.
5. **codex lỗi 400 "requires newer Codex"**: `FALLBACK_VERSION` 0.130→0.154.
6. **UnicodeEncodeError cp1252 (chữ Ủ trong đường dẫn `THỦY`)**: chatgpt-imagegen gen XONG nhưng crash lúc `print(out_path)` → bị coi là lỗi → fallback nhầm. Sửa: `PYTHONUTF8=1` (trong `_env.bat`) + `_run` đọc UTF-8 (`encoding="utf-8", errors="replace"`).
7. **Vision "tuần tự" dù song song**: ARK serialize theo key → cần 2 key (đã làm).
8. **Gen 4 panel song song hỏng codex**: đua refresh token → warmup panel đầu.
9. **`--pieces` đốm ĐEN trên đồ nền TRẮNG**: `PANEL_BLEED` cấm "NO white background" → bộ đồ nền vải trắng, model lấp vùng trắng bằng đen (+ rìa matte đỏ/vàng ở tay áo). Sửa: đổi prompt cho phép màu nền vải (kể cả trắng) lấp vùng không graphic, chỉ cấm nền ĐEN/rỗng/trong suốt/viền. Đã verify trên `2026-09-18_09-50.png` (Buzz).
10. **Mảnh THƯA chi tiết → model tô ĐEN + GLOW vùng lớn** (gặp ở `ao_sau` mặt sau tự suy, ít graphic): dù desc "base white", model kịch tính hoá vùng trơn thành void đen có ánh sáng. Sửa: parse màu nền `base <màu>` từ desc (`_base_colour`) và neo `{base}` vào `PANEL_BLEED` ("toàn khung là {base}, vùng trơn giữ {base}, cấm void/glow/vignette"). Verify: `ex6 ex6/pieces_test_0950/new2/out_ao_sau.png` (base trắng đúng).

## 6. Deploy / test
- Nén: `cd XU_LY_ANH_DSDS && zip -rqy flat_studio.zip studio -x "studio/__pycache__/*" "studio/data/*" "studio/flat_studio_data/*" "studio/magnet_audit/*"`
  (LƯU Ý: `zip` phải chạy từ thư mục CHA `XU_LY_ANH_DSDS`, không phải trong `studio/`.)
- Test 1 hàm nhanh (khỏi detect lại): gọi thẳng `run_*_one(client, crop.png, out)` trên crop `person_*.png` có sẵn.
- Vision ~90–150s/ảnh (độ trễ model ARK, không phá được); gen codex ~30–90s/panel.
- `.env` chứa **2 key ARK thật** → cẩn thận khi phát tán zip.

## 7. Ví dụ đã chạy (trong repo)
- `ex2` váy Jessie, `ex3` Zurg/Cars, `ex5` Cheshire/Avatar, `ex6` onesie Potato Head + bộ Buzz.
- Output test AOP/outfit/pieces đã copy vào `ex6 ex6/` (aop_*, outfit_*, pieces_buzz).

## 8. ĐANG DỞ (việc tiếp theo)
- **ĐÃ GỘP VỀ 2 MODE (2026-09-18)** — xem mục 2. `--pieces` (auto váy/áo-quần, full-bleed/cắt-cong, tự suy mặt sau, `--back`/`--combined` dùng lưng thật) + `--art`. Bỏ hết `run/run_twoviews/run_multi/run_aop/assemble/_gen_assemble` và các prompt cũ. UI còn 2 nút + checkbox "ảnh gồm cả 2 mặt". `python3 flat_pipeline.py --selfcheck` xanh.
- **Đã verify từng phần (crop Buzz `person_1.png`)**: `--pieces` infer → 6 mảnh gồm mặt sau tự suy (`ex6 ex6/pieces_test_0950/new/`); lỗi #10 (ao_sau đen+glow) đã sửa và verify (`new2/out_ao_sau.png`).
- **Đã verify VÁY + 2-ẢNH (2026-09-18)**: `--pieces --front ex2/input1 --back ex2/input2` → auto nhận `dress` → 4 mảnh cắt-cong nền trong suốt (RGBA, ~31–34% pixel trong suốt), mặt sau đúng ảnh thật (than_sau không cúc, ta_sau có seam lưng). Output `ex2/pieces_test/` (kèm `prev_*.jpg` ghép nền trắng để xem). Lưu ý: RGBA trong suốt — trình xem hay hiện nền xám, KHÔNG phải lỗi.
- **CHƯA test**: (1) `--combined` (1 ảnh chứa cả 2 mặt) chạy thật; (2) full qua `server.py`+`index.html` (nhiều người, checkbox trên UI). Nên chạy 1 lượt mỗi cái.
