# Quy trình: Ảnh váy mặc thật → Layout cắt-may phẳng (all-over-print)

Chuyển ảnh chụp váy hoá trang (mặc trên người) thành **layout sản xuất phẳng**:
các mảnh rập (thân trước/sau, chân váy trước/sau, nẹp collar/sleeves) đặt trên nền xám,
đúng kiểu template.

---

## Nguyên tắc

- Thử bằng Chatgpt/codex nếu báo lỗi thì fallback sang Openart Seedream

---

## Flow 5 bước

1. **Detect** ảnh gốc → xác định phần **dễ lỗi khi gen nguyên tấm**:
   mặt nhân vật, váy nhún/bèo, hoạ tiết cong theo gấu, chi tiết nhỏ.
2. **Cắt riêng** từng phần đó ra khỏi ảnh gốc.
3. **Ép model gen ra dạng PHẲNG như mẫu** (flat vector), KHÔNG dựng hình học thủ công:
   - thân = tank phẳng, chân váy = fan (quạt) phẳng, nẹp = dải thẳng.
4. Ra còn 3D/nhún/texture → **gen lại, siết prompt mạnh hơn** (không polar-warp).
5. Đủ bộ phận → **cutout nền + ghép** đúng thứ tự trên nền xám.

---

## Chọn model

| Thứ tự | Model | Ghi chú |
|---|---|---|
| 1 | **ChatGPT / codex** (`chatgpt-imagegen`, backend codex) | thử trước;
| 2 | OpenArt Seedream 4.5 | fallback nếu Chatgpt báo lỗi |

### OpenArt Seedream = CLI `openart` (KHÔNG phải browser, KHÔNG phải Seedream API)

```
openart generate image "<prompt>" --model byte-plus-seedream-4-5 \
  --image <crop>.png --image <shape_guide>.png -o out.png --yes --compact
```
- `--image` lặp lại cho từng ref (tự upload). `-o` = file/thư mục tải về.
- ~25-40s/ảnh → gọi TỪNG panel với `timeout` đủ dài (đừng gộp 4 lệnh trong 1 Bash 120s).
- `openart account` / `openart model list` để xem credit + model id.
- Lưu ý: `byte-plus-seedream-4-5` (OpenArt) ≠ `seedream-4-0` (ByteDance ARK API). Người dùng muốn CLI OpenArt.


---

## Prompt ép phẳng (chuẩn)

```
A 2D FLAT VECTOR sewing-pattern diagram, absolutely flat and symmetric, front view,
on a plain flat light grey background. SOLID FLAT COLOR FILL only — NO fabric texture,
NO fabric weave, NO gathers, NO ruffles, NO folds, NO wrinkles, NO shading, NO gradient,
NO highlights, NO drop shadow, NO 3D, completely matte. Pure clean flat color blocks with
crisp edges, like a technical flat CAD garment panel. No human body, no head, no arms, no legs.
```

+ mô tả graphic cụ thể của part (màu, vị trí chi tiết)
+ **2 ảnh reference**: `[crop phần gốc]` + `[crop shape mẫu template]` (tank hoặc fan).

Chân váy fan thêm: *"boundary is a single smooth clean curved arc (no gathers, no ruffle),
stripes/bands follow the curved arc parallel to the hem."*

---

## Cutout nền (quan trọng)

Dùng **fixed-range flood-fill** (KHÔNG floating-range):

- Floating-range đi theo gradient mép → "ăn" nhầm vải trắng/vàng, chỉ chừa lại chi tiết đậm.
- Fixed-range so với **màu nền gốc** → giữ nguyên vải sáng, **xoá sạch bóng đổ**.

```python
flags = 8 | (255 << 8) | cv2.FLOODFILL_FIXED_RANGE | cv2.FLOODFILL_MASK_ONLY
# floodFill từ 8 điểm biên, loDiff=upDiff=(22,22,22)
# rồi giữ largest connected component (bỏ đốm/bóng rời)
```

**CẢNH BÁO**: nếu nền panel xám SÁNG (~238) và costume có **vải trắng** (~248),
flood-fill loDiff=22 sẽ ăn luôn vải trắng → mất mảng thân (vd Jessie bodice front mất
nút + đai). Khi đó dùng cutout theo **ngưỡng khác biệt nền** thay flood-fill:

```python
bg = median(4 góc); fg = |img-bg|.max(axis=2) > 12
fg = close(5x5); giữ largest component; ndimage.binary_fill_holes(fg)
```
Ngưỡng T≈12 giữ vải trắng, `fill_holes` vá lỗ do chi tiết cùng màu nền.

---

## Layout ghép (theo template Skater/Skirt Dress)

Nền xám `(228,228,228)`, canvas ~2400×1900:

```
[ nẹp COLLAR  (dải ngang) ]
[ nẹp SLEEVES (dải ngang) ]
Cột trái            Cột phải
 fan FRONT           thân FRONT
 fan BACK            thân BACK
```

Mỗi mảnh: fit-trong-khung giữ tỉ lệ, canh giữa, `alpha_composite`.

---

## File script (trong scratchpad, tái dùng được)

- `gen_parts.py` / `bz_gen.py` — định nghĩa jobs (prompt + refs + size) từng part, gọi `seedream_gen.generate_image`.
- `assemble.py` — cutout + ghép. Chạy: `python3 assemble.py <prefix> <output.png>`
  (prefix `""` = Jessie, `"bz_"` = Buzz).

Shape guide cắt từ template: `shape_bodice.png` (tank), `shape_fan.png` (quạt).

---

## Kết quả đã làm

| Bộ | File | Ghi chú |
|---|---|---|
| ex2 | `ex2/output_floating.png` | flat vector, 6 mảnh |
| ex2 Jessie (OpenArt) | `ex2/jessie_oa_flat.png` | **full pipeline**: seed auto-crop (input1 front + input2 back) → OpenArt CLI Seedream 4.5 → cutout ngưỡng + ghép |
| ex3 ex3 | `ex3 ex3/1_mcqueen_oa.png` |flat vector, 6 mảnh |
| ex3 ex3 | `ex3 ex3/2_blue_oa.png` |flat vector, 6 mảnh |
| ex3 ex3 | `ex3 ex3/3_mater_oa.png` |flat vector, 6 mảnh |
| ex3 ex3 | `ex3 ex3/4_green_oa.png` |flat vector, 6 mảnh |
| ex3 ex3 | `ex3 ex3/5_navy_oa.png` |flat vector, 6 mảnh |
| ex3 ex3 | `ex3 ex3/6_bus_oa.png` |flat vector, 6 mảnh |
| ex3 ex3 | `ex3 ex3/zurg_dress.png` |flat vector, 6 mảnh |
| ex4 Jessie kids | `ex4/jessie_kids_flat.png` | flat vector, 6 mảnh |
| ex4 Buzz kids | `ex4/buzz_kids_flat.png` | flat vector, 6 mảnh |
| ex5 Cheshire | `ex5 ex5/cheshire_flat.png` | flat vector, 6 mảnh (sọc hồng + mặt mèo cười) |
| ex5 Avatar family | `ex5 ex5/avatar_{woman,girl,man,boy}_flat.png` | **fashion-flat CẢ BỘ** (không tách panel) — costume nhiều chi tiết 3D |

---

## Biến thể: fashion-flat CẢ BỘ (không tách panel)

Khi costume nhiều chi tiết 3D (lông vũ, hạt, da) hoặc là bộ nhiều món (áo sơ mi, váy rời)
→ KHÔNG ép vào template fan+bodice. Gen mỗi món thành 1 **technical fashion-flat** cả bộ:

- Prompt: `FLAT` đổi "sewing-pattern diagram" → "technical fashion-flat drawing of the COMPLETE single garment, laid flat", giữ nguyên các cấm 3D/texture.
- 1 ref (crop cả người), không cần shape guide.
- Size: váy `1728x2304` (dọc), áo `2048x2048`.
- Chi tiết 3D tự đơn giản thành mảng màu phẳng. Nếu rớt chi tiết quan trọng (vd lông vũ) → gen lại, thêm câu "IMPORTANT: keep the ... clearly visible, do not omit it."
- Script: `av_gen.py` (scratchpad).

## Bonus: auto-crop bằng vision API (thay crop tay)

`autocrop.py` — model `seed-2-0-pro-260328` (BytePlus ARK, cùng key Seedream) nhìn ảnh trả
bounding box. LƯU Ý: toạ độ chuẩn hoá **0–1000**, phải scale × (w,h)/1000 ra pixel.
`seed-1-6/1-8` bị 404 trên account hiện tại.
