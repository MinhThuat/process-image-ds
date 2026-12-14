# HANDOFF — Flat Studio (bản Mac) cho session mới

Đọc file này là hiểu toàn bộ để tiếp tục, tập trung **bản chạy trên macOS**.

## 1. Tool là gì
`studio/` = web app aiohttp chạy local. 2 phần:
- **Lõi:** ảnh váy mặc thật → rập cắt-may phẳng (pipeline dola-seed + codex/OpenArt).
- **Magnet (`/magnet`):** đổi tên hàng loạt trên template PSD (nam châm in tên khách). Đây là phần đang phát triển tích cực.

Server: `studio/server.py`. UI 1-file: `studio/index.html` (trang chính), `studio/magnet.html` (magnet). Lõi magnet: `studio/magnet.py`.

## 2. Bản Mac — cách chạy
Windows dùng `setup.bat`/`start.bat`. **macOS dùng 2 file `.command` (double-click chạy được, không cần .bat):**
```
cd studio
./setup-mac.command      # cài 1 lần: brew Python/Node/Git → .venv → pip libs → codex → OpenArt(Mac) → login
./start-mac.command      # chạy app (cổng 8770), có vòng lặp cho nút Restart; ./start-mac.command 9000 để đổi cổng
```
- Lần đầu Gatekeeper chặn (file tải từ zip bị cờ `com.apple.quarantine`): **cách nhanh** = Terminal chạy `xattr -dr com.apple.quarantine <kéo-thả folder studio>` (1 lần); **hoặc** System Settings → Privacy & Security → **Open Anyway** cho từng `.command`. (Sequoia 15 đã bỏ mẹo chuột-phải→Open; máy cũ hơn vẫn dùng được.) Chi tiết trong `studio/README.md` mục macOS. Mất quyền chạy sau khi copy → `chmod +x *.command`.
- `setup-mac.command`: dùng **venv** (`.venv/`) để né lỗi PEP 668 của Python brew. Tự copy `bin/openart-darwin-{amd64|arm64}` (theo `uname -m`) → `bin/openart`.
- **Intel vs Apple Silicon:** Homebrew bản mới đã BỎ hỗ trợ Intel (x86_64) → báo "only supported on Apple Silicon". `setup-mac.command` giờ tự nhận: có `brew` (Apple Silicon) dùng brew như cũ; KHÔNG có brew (Intel) → cài Python 3.12 từ python.org (installer universal2, cần macOS 11+), Node 20 từ nodejs.org, Git qua `xcode-select --install`. Phần venv/pip/codex/openart/login giữ nguyên. Chẩn đoán chip: `sysctl -n sysctl.proc_translated; uname -m` (proc_translated=1 → Apple Silicon chạy nhầm Rosetta, bỏ tick "Open using Rosetta" ở Terminal; x86_64 thật → đường Intel).
- `start-mac.command`: `PY=./.venv/bin/python` (fallback `python3`); chạy `autoupdate.sh` nếu là git repo; `open` trình duyệt sau 2s; vòng lặp `while true` để nút Restart nạp lại code.
- **OpenArt Mac đã bundle sẵn** trong `studio/bin/openart-darwin-amd64` (Intel) + `openart-darwin-arm64` (Apple Silicon), lấy từ OpenArt-AI/cli release v0.1.1. Không cần tải mạng.

**Toàn bộ lõi + Magnet chạy y hệt Windows** (Python thuần, đa nền tảng). Chỉ khác đúng bộ khởi chạy (`.command` thay `.bat`).

## 3. Gói giao cho máy Mac
`/mnt/6C96C1A096C16AE2/vsc/XU_LY_ANH_DSDS/flat-studio-mac.zip` (~15MB, 25 file).
- Tạo bằng: `zip -r -X flat-studio-mac.zip studio -x 'studio/.git/*' 'studio/**/__pycache__/*' 'studio/**/*.pyc' 'studio/.venv/*'`
- Giữ nguyên quyền chạy `-rwxrwxrwx` cho `.command` + 2 binary openart (đã verify).
- Rebuild lại khi code đổi (đặc biệt `magnet.py`/`magnet.html`).

## 4. Magnet — trạng thái effect (phần hay được hỏi)
Khi thay tên, **mọi thứ KHÔNG đổi (nền, tiêu đề) bê nguyên 100%** vì đã `composite()` chín trong `base.png`. Chỉ **layer tên** cần vẽ lại effect theo chữ mới.

**Đọc effect: tự động, generic** — `_effects(layer)` đọc sống `layer.effects` từ mỗi PSD. Khác THÔNG SỐ cùng KIỂU (viền 4px hay 12px, bóng góc bất kỳ) → **tự chạy, không sửa code, không gửi file**. Thông số ghi vào `template.json` từng mẫu.

**Render effect: 3/10 loại Photoshop:**
| Loại | Trạng thái |
|---|---|
| Stroke (viền), Drop Shadow (bóng), Color Overlay (đè màu) | ✅ render lại được |
| Nhiều loại KHÁC chồng nhau (shadow+stroke+fill) | ✅ z-order chuẩn: bóng sau → viền → chữ; bóng ôm cả viền |
| Cùng loại nhiều lần (2 viền / 2 bóng) | ❌ giữ 1 (cái sau đè) — **DỄ thêm**: đổi dict→list, lặp render cũ; cần 1 mẫu canh thứ tự |
| Loại mới: Outer/Inner Glow, Gradient, Bevel, Satin, Pattern, Inner Shadow | ❌ chưa — **KHÓ**: mỗi loại là thuật toán vẽ riêng, cần build + 1 mẫu thật để verify khớp PS |

**Vì sao không "bê nguyên effect lạ":** PSD chỉ lưu *thông số*, không lưu *cách vẽ*. Mỗi effect = thuật toán pixel riêng (Photoshop cũng code riêng từng loại). Không tồn tại hàm generic `vẽ(effect_bất_kỳ)`. Giải pháp thật = code hết danh sách hữu hạn 10 loại, mỗi loại **1 lần**, cần 1 mẫu thật để soi khớp (nhớ vụ màu bóng ra xanh lá do nhầm thang 0-1 vs 0-255).

**Cảnh báo ⚠ (mới thêm):** `_effects` gom loại chưa dựng vào key `effects._unsupported`; `magnet.html` hiện `⚠ <tên effect>` ngay tại field lúc học mẫu → không còn ra output thiếu effect mà không biết. (Chưa cảnh báo ca "cùng loại nhiều lần".)

## 5. Chi tiết kỹ thuật magnet cần nhớ (nếu sửa `magnet.py`)
- `_calibrate`: cỡ chữ khớp CHIỀU CAO box, đo bằng anchor baseline `getbbox(ref, anchor="ls")`; `top_frac` = phần trên baseline / size. (Đã fix bug chữ dịch lên trên do lệch anchor.)
- **Auto-shrink** (`_draw_field`): chỉ co theo BỀ NGANG, 1 phát `size×box_w/w`, sàn 4px, **chỉ co không nở**, không wrap.
- `_color(d)`: màu descriptor effect thang **0-255** (KHÔNG rescale) — đừng nhân 255.
- `_effects`: mỗi loại 1 key; loại lạ → `_unsupported[]`.
- Vẽ effect trong `_draw_field`: shadow (layer riêng offset+GaussianBlur+opacity, alpha_composite phía sau) → text với `stroke_width/stroke_fill` + `fill`.
- **Chữ cong (arc):** PSD lưu warpNone → `_detect_arc` tự dò parabol vào đáy mực; guard `abs(sag) >= max(25, 0.25*h)` né font script false-positive. Vẽ từng glyph xoay tiếp tuyến trong `_draw_arc`. UI có cột "Cong" + tay kéo chấm vàng.
- **DPI:** `_dpi` đọc `image_resources.get(1005).horizontal/65536`, đóng dấu vào output. Xuất **cả PNG + JPG** (`render_rows`).

## 6. Git / triển khai
- Nhánh hiện tại: `main` (đã gộp toàn bộ tính năng magnet). HEAD gần nhất gồm effect + JPG + Mac scripts + cảnh báo effect.
- `autoupdate.sh`: mỗi 60s `git fetch` + `reset --hard` về origin → máy production tự nạp code mới, app hiện nút **Restart**.
- ⚠ Local `main` == `origin/main` (có thể đã push). Nếu chưa muốn production tự cập nhật thì cẩn thận khi push `main`.
- Dữ liệu (ảnh, template) nằm NGOÀI repo ở `../flat_studio_data/` nên `reset --hard` an toàn.

## 7. Việc đang để ngỏ
- (Chờ user quyết) Mở "cùng loại effect nhiều lần" (2 viền/2 bóng) — dễ, cần 1 mẫu.
- (Chờ mẫu thật) Build loại effect mới Glow/Gradient/Bevel — mỗi loại 1 mẫu để verify.
- (Tùy chọn) Cảnh báo khi 1 layer có >1 stroke/shadow.

## 8. Quy ước bắt buộc (global CLAUDE.md)
- **Trước khi kết thúc MỖI lượt có làm việc**, chạy `larkdone "<mô tả>"` (báo về bot Lark). Ngoại lệ: lượt chỉ hỏi làm rõ.
- Trả lời user bằng **tiếng Việt**.
- Ưu tiên CodeGraph nếu repo có `.codegraph/` (hiện chưa có → làm bình thường).
