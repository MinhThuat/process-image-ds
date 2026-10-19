#!/usr/bin/env python3
"""Flat Studio — web server (aiohttp) lái flat_pipeline.

  python3 server.py [--port 8770]

- Upload ảnh -> chọn mode -> chạy flat_pipeline (subprocess) với --emit vào thư mục run.
- UI poll /state: log + danh sách ảnh (crop, panel, final) hiện dần lên canvas.
- /codex/status + /codex/login: kiểm tra & đăng nhập lại codex khi hết hạn.
- Tự phát hiện code đổi (mtime) -> UI hiện nút Restart.
"""
import argparse, glob, json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path
from aiohttp import web

try:                                    # thiếu psd-tools -> chỉ tắt trang magnet, app cũ vẫn chạy
    import magnet
except Exception as _me:
    magnet = None
    _MAGNET_ERR = f"Custom chưa dùng được (thiếu thư viện?): {_me}. Chạy lại setup.bat."

ROOT = Path(__file__).resolve().parent
HOME = Path(os.path.expanduser("~"))
# Dữ liệu KHÔNG nằm trong studio: mặc định folder cạnh studio (cùng folder cha),
# hoặc override bằng env STUDIO_DATA=<đường dẫn folder tùy chọn>.
DATA = Path(os.getenv("STUDIO_DATA", ROOT.parent / "flat_studio_data")).expanduser()
RUNS = DATA / "runs"
UPLOADS = DATA / "uploads"
RUNS.mkdir(parents=True, exist_ok=True); UPLOADS.mkdir(parents=True, exist_ok=True)
# Magnet: upload PSD học mẫu + kết quả render (đều ngoài repo, như dữ liệu khác).
MAGNET_UP = DATA / "magnet_uploads"
MAGNET_RUNS = DATA / "magnet_runs"
MAGNET_REG = DATA / "magnet_templates"
for d in (MAGNET_UP, MAGNET_RUNS, MAGNET_REG):
    d.mkdir(parents=True, exist_ok=True)
PIPELINE = ROOT / "flat_pipeline.py"
CODEX_AUTH = HOME / ".codex" / "auth.json"
CODEX_LOGIN_LOG = DATA / "codex_login.log"
SRC = [ROOT / "server.py", ROOT / "index.html", ROOT / "magnet.html", ROOT / "magnet.py", PIPELINE]

MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
# slug mảnh (khớp flat_pipeline) -> parse tên file final_[<person>_]<slug>.png để gắn nút gen lại
KNOWN_SLUGS = ["ao_truoc", "ao_sau", "quan_truoc", "quan_sau",
               "tay_truoc", "tay_sau", "tay_trai_truoc", "tay_trai_sau",
               "tay_phai_truoc", "tay_phai_sau", "than_truoc", "than_sau", "ta_truoc", "ta_sau"]
# codex hết hạn: log thật thường là 'token refresh failed: HTTP 401' / 'access token expired'
# (không kèm chữ 'codex') -> bắt trực tiếp các dấu hiệu này, khỏi cần chữ 'codex' đứng trước.
CODEX_ERR = re.compile(
    r"token refresh failed|access token expired|http 401|\bunauthor|requires newer codex"
    r"|codex.*(login|auth|expired|401|token)", re.I)
# auth.json vẫn còn khi token hết hạn -> nhớ phiên bản (mtime) auth.json đã lỗi;
# OK lại khi auth.json được ghi mới (login lại / refresh thành công).
_codex_bad_auth = None
_codex_err_seen = {}   # rid -> (số dòng lỗi auth đã thấy, mtime auth.json lúc đó); chỉ lỗi MỚI mới latch

def _auth_mtime():
    return CODEX_AUTH.stat().st_mtime if CODEX_AUTH.is_file() else None

def _codex_ok():
    m = _auth_mtime()
    return m is not None and m != _codex_bad_auth

def _note_codex_err(rid, logf, logtxt):
    global _codex_bad_auth
    n = len(CODEX_ERR.findall(logtxt))
    m = _auth_mtime()
    prev = _codex_err_seen.get(rid)
    _codex_err_seen[rid] = (n, m)
    if m is None or n == 0:
        return
    if prev is None:   # lần đầu thấy run này (vd. sau restart): chỉ tính nếu log ghi sau auth.json
        new_err = logf.stat().st_mtime > m
    else:              # auth.json đổi giữa 2 lần poll -> lỗi mới có thể thuộc token cũ, bỏ qua
        new_err = n > prev[0] and prev[1] == m
    if new_err:
        _codex_bad_auth = m

def _parse_piece(stem):
    """final_<slug> hoặc final_<person>_<slug> -> (person, slug); None nếu không phải mảnh."""
    if not stem.startswith("final_"):
        return None
    rest = stem[len("final_"):]
    for slug in KNOWN_SLUGS:
        if rest == slug:
            return (1, slug)
        m = re.fullmatch(rf"(\d+)_{re.escape(slug)}", rest)
        if m:
            return (int(m.group(1)), slug)
    return None

_procs = {}   # run_id -> Popen


def _src_mtime():
    return max((f.stat().st_mtime for f in SRC if f.exists()), default=0)


_NOCACHE = {"Cache-Control": "no-cache"}   # HTML luôn revalidate -> không serve bản cũ đã cache

async def index(request):
    return web.FileResponse(ROOT / "index.html", headers=_NOCACHE)


async def media(request):
    p = Path(os.path.realpath(request.query.get("p", "")))
    if not str(p).startswith(str(RUNS)) and not str(p).startswith(str(UPLOADS)):
        return web.Response(status=403, text="forbidden")
    if not p.is_file():
        return web.Response(status=404, text="not found")
    return web.FileResponse(p, headers={"Content-Type": MIME.get(p.suffix.lower(), "application/octet-stream")})


IMG_CT = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif"}

async def reveal(request):
    """Mở thư mục chứa ảnh bằng file manager của HĐH (chỉ trong data/)."""
    p = Path(os.path.realpath(request.query.get("p", "")))
    if not (str(p).startswith(str(RUNS)) or str(p).startswith(str(UPLOADS))) or not p.exists():
        return web.json_response({"error": "not found"}, status=404)
    d = str(p.parent)
    try:
        if sys.platform == "win32":
            os.startfile(d)                                    # noqa: Windows Explorer
        elif sys.platform == "darwin":
            subprocess.Popen(["open", d])
        else:
            subprocess.Popen(["xdg-open", d])
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)
    return web.json_response({"ok": True})


async def upload(request):
    reader = await request.multipart()
    saved = []
    async for part in reader:
        ct = (part.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        ext = os.path.splitext(part.filename or "")[1].lower()
        if ext not in IMG_CT.values():                 # tên file thiếu/không rõ -> lấy từ content-type
            ext = IMG_CT.get(ct, ".png" if ct.startswith("image/") else "")
        if not ext:                                    # không phải ảnh -> bỏ
            continue
        dst = UPLOADS / f"up_{int(time.time()*1000)}_{len(saved)}{ext}"
        with open(dst, "wb") as f:
            while chunk := await part.read_chunk():
                f.write(chunk)
        saved.append(str(dst))
    if not saved:
        return web.json_response({"error": "không đọc được ảnh (clipboard rỗng?)"}, status=400)
    return web.json_response({"paths": saved})


async def fetch_url(request):
    """Tải ảnh từ URL (khi kéo-thả/dán ảnh từ web) -> lưu vào uploads."""
    body = await request.json()
    url = (body.get("url") or "").strip()
    if not url.startswith(("http://", "https://")):
        return web.json_response({"error": "URL không hợp lệ"}, status=400)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            ct = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
            data = resp.read(40 * 1024 * 1024)
    except Exception as e:
        return web.json_response({"error": f"tải ảnh lỗi: {e}"}, status=400)
    ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
           "image/gif": ".gif"}.get(ct, "")
    if not ext:
        for e2 in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            if url.lower().split("?")[0].endswith(e2):
                ext = e2; break
    if not ext:
        return web.json_response({"error": "không phải ảnh"}, status=400)
    dst = UPLOADS / f"web_{int(time.time()*1000)}{ext}"
    dst.write_bytes(data)
    return web.json_response({"path": str(dst)})


async def run(request):
    body = await request.json()
    mode = body.get("mode", "pieces")   # pieces | art
    front = body.get("front"); back = body.get("back")
    combined = bool(body.get("combined"))
    flat = bool(body.get("flat"))        # True -> vẽ phẳng vector; False -> giữ 3D
    only = body.get("only") or []        # danh sách slug -> chỉ gen mảnh đó
    if not front or not Path(front).is_file():
        return web.json_response({"error": "chưa có ảnh front"}, status=400)
    rid = time.strftime("%Y%m%d-%H%M%S")
    rundir = RUNS / rid; rundir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(PIPELINE), "--front", front,
           "-o", str(rundir / "final.png"), "--emit", str(rundir),
           "--log", str(rundir / "run.log")]
    if mode == "art":
        cmd += ["--art"]
    else:                                # pieces (mặc định)
        cmd += ["--pieces"]
        if combined:
            cmd += ["--combined"]
        elif back and Path(back).is_file():
            cmd += ["--back", back]
        if only:
            cmd += ["--only", ",".join(only)]
        if flat:
            cmd += ["--flat"]
    p = subprocess.Popen(cmd, cwd=str(ROOT))
    _procs[rid] = p
    return web.json_response({"run": rid})


async def regen(request):
    """Gen lại 1 mảnh của 1 run cũ: dùng lại pieces.json (KHÔNG vision lại) -> chỉ gen slug đó."""
    body = await request.json()
    rid = body.get("run", ""); slug = body.get("slug", "")
    try:
        person = int(body.get("person", 1) or 1)
    except (TypeError, ValueError):
        person = 1
    rundir = RUNS / rid
    if not rundir.is_dir() or slug not in KNOWN_SLUGS:
        return web.json_response({"error": "run/slug không hợp lệ"}, status=400)
    pdir = rundir / f"person_{person}"
    cache = pdir / "pieces.json"; front = pdir / "crop_front.png"
    if not cache.is_file() or not front.is_file():
        return web.json_response({"error": "thiếu pieces.json/crop để gen lẻ"}, status=400)
    multi = len(list(rundir.glob("person_*.png"))) > 1
    out = rundir / (f"final_{person}.png" if multi else "final.png")
    cmd = [sys.executable, str(PIPELINE), "--pieces", "--front", str(front),
           "--cache", str(cache), "--only", slug, "-o", str(out),
           "--emit", str(pdir), "--log", str(rundir / "run.log")]
    if bool(body.get("flat")):
        cmd += ["--flat"]
    back = pdir / "crop_back.png"
    if back.is_file():
        cmd += ["--back", str(back)]
    _procs[rid] = subprocess.Popen(cmd, cwd=str(ROOT))
    return web.json_response({"ok": True, "run": rid})


def _item(p, name):
    from urllib.parse import quote
    return {"src": "/media?p=" + quote(str(p)), "path": str(p), "name": name}

def _list_images(rundir: Path):
    """Trả về ảnh theo nhóm để UI xếp lên canvas (kèm path thật để mở thư mục)."""
    groups = {"crop": [], "panel": [], "final": []}
    # gộp cả run trực tiếp lẫn các thư mục con person_* (nhiều người)
    for base in [rundir] + [p for p in sorted(rundir.glob("person_*")) if p.is_dir()]:
        tag = base.name if base != rundir else ""
        for c in sorted(base.glob("crop_*.png")):
            groups["crop"].append(_item(c, (tag + " " + c.stem).strip()))
    for f in sorted(rundir.glob("final*.png")):
        it = _item(f, f.stem)
        pp = _parse_piece(f.stem)
        if pp:
            it["person"], it["slug"] = pp     # -> UI gắn nút gen lại
        groups["final"].append(it)
    return groups


async def state(request):
    rid = request.query.get("run", "")
    rundir = RUNS / rid
    if not rundir.is_dir():
        return web.json_response({"error": "run không tồn tại"}, status=404)
    logf = rundir / "run.log"
    logtxt = logf.read_text(encoding="utf-8", errors="replace") if logf.exists() else ""
    p = _procs.get(rid)
    running = p is not None and p.poll() is None
    if logf.exists():
        _note_codex_err(rid, logf, logtxt)
    codex_bad = not _codex_ok()
    return web.json_response({
        "log": logtxt, "images": _list_images(rundir),
        "running": running, "codex_bad": codex_bad,
        "src_changed": _src_mtime() > request.app["boot_mtime"],
    })


async def codex_status(request):
    ok = _codex_ok()
    return web.json_response({"ok": ok, "reason": "" if ok else "codex chưa đăng nhập / hết hạn",
                             "src_changed": _src_mtime() > request.app["boot_mtime"]})


async def codex_login(request):
    """Chạy `codex login`, ghi output ra file để UI đọc URL/mã device."""
    CODEX_LOGIN_LOG.write_text("Đang khởi động codex login...\n", encoding="utf-8")
    with open(CODEX_LOGIN_LOG, "a", encoding="utf-8") as lf:
        try:
            subprocess.Popen(["codex", "login"], stdout=lf, stderr=lf,
                             cwd=str(ROOT), shell=(sys.platform == "win32"))
        except Exception as e:
            lf.write(f"Lỗi chạy codex login: {e}\n")
    return web.json_response({"ok": True})


async def codex_login_log(request):
    txt = CODEX_LOGIN_LOG.read_text(encoding="utf-8", errors="replace") if CODEX_LOGIN_LOG.exists() else ""
    return web.json_response({"log": txt, "ok": _codex_ok()})


async def restart(request):
    """Thoát process để start.bat/khởi động lại nạp code mới."""
    async def _bye():
        import asyncio
        await asyncio.sleep(0.3); os._exit(0)
    import asyncio; asyncio.ensure_future(_bye())
    return web.json_response({"ok": True})


# ===================== MAGNET (đổi tên hàng loạt) =====================
from urllib.parse import quote

def _magnet_url(p):
    return "/magnet/img?p=" + quote(str(p))

MAGNET_ROOTS = (MAGNET_UP, MAGNET_RUNS, MAGNET_REG)

def _need_magnet(h):
    async def w(request):
        if magnet is None:
            return web.json_response({"error": _MAGNET_ERR}, status=503)
        return await h(request)
    return w

async def magnet_page(request):
    return web.FileResponse(ROOT / "magnet.html", headers=_NOCACHE)

async def magnet_img(request):
    p = Path(os.path.realpath(request.query.get("p", "")))
    if not any(str(p).startswith(str(r)) for r in MAGNET_ROOTS) or not p.is_file():
        return web.Response(status=404, text="not found")
    return web.FileResponse(p, headers={"Content-Type": MIME.get(p.suffix.lower(), "application/octet-stream")})

MAGNET_UP_EXT = {".psd", ".ttf", ".otf", ".ttc"}

async def magnet_learn(request):
    """Nhận PSD (+ font kèm) qua multipart -> phân tích field + preview."""
    reader = await request.multipart()
    dst = MAGNET_UP / time.strftime("%Y%m%d-%H%M%S")
    dst.mkdir(parents=True, exist_ok=True)
    try:
        async for part in reader:
            fn = os.path.basename(part.filename or "")
            if not fn or os.path.splitext(fn)[1].lower() not in MAGNET_UP_EXT:
                continue                                 # bỏ thư mục/file lạ
            with open(dst / fn, "wb") as f:
                while chunk := await part.read_chunk():
                    f.write(chunk)
    except ConnectionResetError:
        return web.json_response({"error": "upload bị ngắt (thả cả folder? chọn 'Chọn folder' hoặc thả file PSD + font)"}, status=400)
    psds = list(dst.glob("*.psd")) + list(dst.glob("*.PSD"))
    if not psds:
        return web.json_response({"error": "không thấy file .psd trong dữ liệu thả vào"}, status=400)
    try:
        a = magnet.analyze(psds[0])
    except Exception as e:
        return web.json_response({"error": f"đọc PSD lỗi: {e}"}, status=400)
    prev = dst / "_preview.png"
    a["preview"].convert("RGB").save(prev)          # PIL image -> file (UI hiển thị)
    return web.json_response({
        "psd": str(psds[0]), "canvas": a["canvas"], "fields": a["fields"],
        "preview": _magnet_url(prev), "background": a.get("background"),
    })

async def magnet_save(request):
    body = await request.json()
    psd, slug, fields = body.get("psd"), body.get("slug", ""), body.get("fields") or []
    if not psd or not Path(psd).is_file():
        return web.json_response({"error": "thiếu PSD (học lại mẫu)"}, status=400)
    if not fields:
        return web.json_response({"error": "chưa chọn field nào"}, status=400)
    try:
        tpl = magnet.save_template(psd, slug, fields, DATA)
    except Exception as e:
        return web.json_response({"error": f"lưu template lỗi: {e}"}, status=400)
    tdir = MAGNET_REG / tpl["slug"]
    return web.json_response({"ok": True, "slug": tpl["slug"],
                             "base": _magnet_url(tdir / "base.png"),
                             "templates": magnet.list_templates(DATA)})

async def magnet_templates(request):
    return web.json_response({"templates": magnet.list_templates(DATA)})

async def magnet_rename(request):
    body = await request.json()
    old, new = body.get("old", ""), body.get("new", "")
    try:
        tpl = magnet.rename_template(old, new, DATA)
    except Exception as e:
        return web.json_response({"error": str(e)}, status=400)
    return web.json_response({"ok": True, "slug": tpl["slug"], "templates": magnet.list_templates(DATA)})

async def magnet_delete(request):
    body = await request.json()
    try:
        magnet.delete_template(body.get("slug", ""), DATA)
    except Exception as e:
        return web.json_response({"error": str(e)}, status=400)
    return web.json_response({"ok": True, "templates": magnet.list_templates(DATA)})

async def magnet_template(request):
    slug = request.query.get("slug", "")
    tpl = magnet.load_template(slug, DATA)
    if not tpl:
        return web.json_response({"error": "template không tồn tại"}, status=404)
    return web.json_response({"tpl": tpl, "csv": magnet.csv_header(tpl),
                             "base": _magnet_url(MAGNET_REG / slug / "base.png")})

async def magnet_csv(request):
    slug = request.query.get("slug", "")
    tpl = magnet.load_template(slug, DATA)
    if not tpl:
        return web.Response(status=404, text="not found")
    return web.Response(text=magnet.csv_header(tpl), headers={
        "Content-Type": "text/csv; charset=utf-8",
        "Content-Disposition": f'attachment; filename="{slug}.csv"'})

async def magnet_render(request):
    body = await request.json()
    slug, rows = body.get("slug", ""), body.get("rows") or []
    fmts = [f for f in (body.get("fmts") or ["png", "jpg"]) if f in ("png", "jpg")] or ["png", "jpg"]
    if not magnet.load_template(slug, DATA):
        return web.json_response({"error": "template không tồn tại"}, status=404)
    if not rows:
        return web.json_response({"error": "chưa có dòng đơn nào"}, status=400)
    rid = time.strftime("%Y%m%d-%H%M%S")
    outdir = MAGNET_RUNS / slug / rid
    try:
        paths = magnet.render_rows(slug, rows, DATA, outdir, fmts)
    except Exception as e:
        return web.json_response({"error": f"render lỗi: {e}"}, status=400)
    imgs = [{"name": p.stem, "full": _magnet_url(p)} for p in paths]   # bỏ thumb, preview = ảnh thật
    return web.json_response({"run": rid, "images": imgs, "dir": str(outdir)})

async def magnet_reveal(request):
    """Mở thư mục kết quả render trong file manager (khỏi tải/giải nén zip)."""
    p = Path(os.path.realpath(request.query.get("p", "")))
    if not str(p).startswith(str(MAGNET_RUNS)) or not p.exists():
        return web.json_response({"error": "not found"}, status=404)
    d = p if p.is_dir() else p.parent
    try:
        if sys.platform == "win32":
            os.startfile(str(d))                               # noqa: Windows Explorer
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(d)])
        else:
            subprocess.Popen(["xdg-open", str(d)])
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)
    return web.json_response({"ok": True})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    a = ap.parse_args()
    app = web.Application(client_max_size=256 * 1024 * 1024)   # PSD magnet có thể >100MB
    app["boot_mtime"] = _src_mtime()
    app.add_routes([
        web.get("/", index), web.get("/media", media), web.get("/reveal", reveal),
        web.post("/upload", upload), web.post("/fetch_url", fetch_url),
        web.post("/run", run), web.post("/regen", regen), web.get("/state", state),
        web.get("/codex/status", codex_status), web.post("/codex/login", codex_login),
        web.get("/codex/login/log", codex_login_log), web.post("/restart", restart),
        web.get("/magnet", magnet_page), web.get("/magnet/img", magnet_img),
        web.post("/magnet/learn", _need_magnet(magnet_learn)), web.post("/magnet/save", _need_magnet(magnet_save)),
        web.get("/magnet/templates", _need_magnet(magnet_templates)), web.get("/magnet/template", _need_magnet(magnet_template)),
        web.post("/magnet/rename", _need_magnet(magnet_rename)), web.post("/magnet/delete", _need_magnet(magnet_delete)),
        web.get("/magnet/csv", _need_magnet(magnet_csv)), web.post("/magnet/render", _need_magnet(magnet_render)),
        web.get("/magnet/reveal", _need_magnet(magnet_reveal)),
    ])
    print(f"Flat Studio chạy ở http://127.0.0.1:{a.port}")
    web.run_app(app, host="127.0.0.1", port=a.port, print=None)


if __name__ == "__main__":
    main()
