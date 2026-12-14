# SESSION — Magnet effect: mở rộng render effect từ PSD

Tóm tắt session để session mới tiếp tục không phải làm lại từ đầu. Ngày: 2026-09-22.

## Bối cảnh
Tool `studio/` (web app aiohttp) có tính năng **Magnet** (`/magnet`): đổi tên hàng loạt trên
template PSD. Khi thay tên, phần layer tên cần **vẽ lại effect** theo chữ mới (phần nền không
đổi đã bake sẵn trong `base.png`). Session này mở rộng số loại effect render được.

## Câu hỏi cốt lõi đã chốt
- **Đọc effect từ PSD: generic, tự động.** `_effects(layer)` đọc sống `layer.effects`. Khác
  **thông số** cùng **kiểu** → tự chạy, KHÔNG sửa code, KHÔNG gửi file.
- **Render một kiểu effect code CHƯA biết: bất khả generic** — mỗi effect là thuật toán vẽ
  pixel riêng, PSD chỉ lưu tham số chứ không lưu "cách vẽ". Giải pháp = code từng loại (PS có
  10 loại cố định), mỗi loại cần **1 ảnh PNG xuất từ Photoshop** làm ground-truth để verify
  (psd_tools render effect KHÔNG trung thực — không dùng làm chuẩn được).
- **Data effect (kể cả pattern bitmap) CÓ nhúng trong PSD và trích được** (ban đầu tưởng không,
  đã đính chính). Nhưng **trích được data ≠ dựng lại được ảnh**: chrome nhiều-effect (vd "Daddy")
  = gộp ~10 effect theo engine Photoshop; khớp 100% = viết lại mini-Photoshop → không làm.

## ĐÃ LÀM XONG trong session này (đã tích hợp vào `studio/magnet.py`)
Mở rộng từ 3 → **7 loại effect** render lại được, verify từng cái với ground-truth
`magnet_tooltool/EFFECT_PNG.psd` + PNG thật `magnet_tooltool/20260922-153833.png` (chữ "Daddy"):

| Effect | Trạng thái | Verify |
|---|---|---|
| Stroke, Drop Shadow, Color Overlay | ✅ (có sẵn) | khớp chuẩn |
| **Gradient Overlay** | ✅ mới | self-check biến thiên + visual |
| **Outer Glow** | ✅ mới | self-check hào quang ngoài mép; Screen+màu tối → bỏ (tránh blob đen) |
| **Inner Shadow** | ✅ mới | self-check vùng tối trong chữ |
| **Bevel/Emboss** | ✅ mới (*xấp xỉ ~90%*) | visual "Daddy" bạc ≈ bản thật |
| Satin, Pattern Overlay, Inner Glow | ❌ chưa (⚠ cảnh báo) | Pattern trích được nhưng chưa wire (cần lưu bitmap) |

**Kết quả "Daddy":** silver metallic + viền đen + shadow — khớp bản Photoshop khá tốt (khác nhẹ:
shadow hơi dày/tròn hơn tí). Đây là ngưỡng thực tế cho ca chrome 10-effect.

## Chi tiết code (magnet.py)
- Import thêm `ImageChops`.
- `_effects()`: thêm nhánh `GradientOverlay`→`gradient`, `OuterGlow`→`glow` (bỏ nếu Screen+tối),
  `InnerShadow`→`inner_shadow`, `BevelEmboss`→`bevel`. Còn lại vào `_unsupported` (Satin/Pattern/InnerGlow).
- `_grad(e)`: đọc gradient stops (`b'Clrs'`, loc/4096), gtype lin/rad, angle, reversed.
- `_draw_field()`: thêm z-order: outer glow → drop shadow → (fast-path solid nếu không có
  grad/bev/insh) → stroke → fill nâng cao (bevel > gradient > solid, mask bằng alpha chữ) → inner shadow.
- `_grad_fill(size, bbox, grad)`: gradient trải theo **bbox chữ** (không phải cả canvas — quan
  trọng, nếu trải cả canvas thì trong chữ gần như phẳng).
- `_bevel_fill(amask, bev)`: nền kim loại = **trung điểm hl/sh** (KHÔNG dùng gradient nâu bên
  dưới), + emboss lighting theo normal của alpha (angle/altitude). k=0.05.
- `_selfcheck_effects()` trong `_demo()`: chạy `python3 magnet.py` là kiểm (không cần PSD).
- `_color(d)`: giữ nguyên — màu descriptor thang **0-255, KHÔNG rescale** (đã verify từ trước:
  float nhỏ 0.21 → round 0 = đen, đúng với PS).

## Regression đã chạy (đều PASS)
```
python3 magnet.py                       # self-check effect
MAGNET_SAMPLE=<LNG psd> python3 magnet.py   # 3-effect cũ không vỡ
MAGNET_SAMPLE=<LTL psd> python3 magnet.py   # chữ cong (arc) không vỡ
```

## UI
`magnet.html` có cảnh báo ⚠ tại field khi effect chưa render được (`effects._unsupported`).
Giờ danh sách ⚠ chỉ còn Satin/Pattern/InnerGlow.

## CÒN LẠI / có thể làm tiếp (nếu user cần)
- **Pattern Overlay**: đã decode được ("Tree Tile 4" 946×946, grayscale, từ tagged block toàn cục
  `b'Patt'` → `.data[0].data.channels`). Chưa wire vào render vì cần **lưu bitmap** vào template dir
  (JSON không chứa được). Làm khi có template thật dùng pattern nhìn thấy.
- **Bevel/Satin khớp hơn**: cần mô phỏng contour/soften kỹ hơn — chỉ làm nếu thực sự cần.
- **Rebuild `flat-studio-mac.zip`**: code đã đổi từ lần đóng gói trước → cần đóng gói lại khi
  giao cho Mac.

## File tham chiếu
- Ground-truth test: `magnet_tooltool/EFFECT_PNG.psd` (Daddy, 10 effect) + `20260922-153833.png`.
- Prototype/verify (scratchpad, có thể bỏ): `effproto.py`, `bevel.py`, `cmp_*.png`.
- Mẫu thật của user (chỉ dùng 3 effect đầu): LNG152406A51, LTL142607A18, 3 mẫu magnet/.
- Handoff Mac tổng quát: `HANDOFF-MAC.md`.

## Lưu ý ràng buộc (global CLAUDE.md)
- Trả lời **tiếng Việt**. Trước khi kết thúc lượt có làm việc → chạy `larkdone "<mô tả>"`.
