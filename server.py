import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel


def get_resource_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).parent.resolve()


def get_app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent.resolve()
    return Path(__file__).parent.resolve()


RESOURCE_DIR = get_resource_dir()
APP_ROOT = get_app_root()


def resolve_ui_file(filename: str) -> Path:
    """Prefer external file next to ROMX.exe for instant updates without rebuilding .exe."""
    ext = APP_ROOT / filename
    if ext.exists():
        return ext
    return RESOURCE_DIR / filename

WORKSPACE_MODE = os.getenv("WORKSPACE_MODE", "private").lower()
DEFAULT_DATA_DIR = Path.home() / "Documents" / "ROMX_Studio_Data"
BASE_DIR = Path(os.getenv("ROM_BASE_DIR", str(DEFAULT_DATA_DIR))).resolve()
PRIVATE_DIR = BASE_DIR / "Private_Workspace"
DEVICES_DIR = PRIVATE_DIR / "_Devices"
GSI_DIR = PRIVATE_DIR / "_GSI_Library"
INBOX_DIR = PRIVATE_DIR / "_Inbox_Downloads"
PUBLIC_DIR = BASE_DIR / "Public_Releases"
BACKUPS_DIR = PRIVATE_DIR / "_Backups"
PROJECTS_MD_DIR = PRIVATE_DIR / "_Projects_MD"
RELEASES_DIR = PRIVATE_DIR / "_Releases"
PROJECTS_ROOT = PRIVATE_DIR / "Projects"
SHARED_EXPORTS_DIR = BASE_DIR / "Shared_Exports"
STATE_FILE = PRIVATE_DIR / "studio_state.json"

DOWNLOAD_TASKS: Dict[str, Dict] = {}
TUNNEL_STATE: Dict[str, Optional[str]] = {"status": "stopped", "url": None, "error": None}
TUNNEL_PROC: Optional[subprocess.Popen] = None


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def ensure_workspace_structure():
    if WORKSPACE_MODE == "public":
        PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
        return
    for d in [DEVICES_DIR, GSI_DIR, INBOX_DIR, PUBLIC_DIR, BACKUPS_DIR, PROJECTS_MD_DIR, RELEASES_DIR, PROJECTS_ROOT, SHARED_EXPORTS_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    legacy_dir = APP_ROOT / "ROM_Data" / "Private_Workspace"
    if legacy_dir.exists() and not STATE_FILE.exists():
        import shutil
        for sub in ["studio_state.json", "_Projects_MD", "_Backups", "_Releases"]:
            src = legacy_dir / sub
            dst = PRIVATE_DIR / sub
            if src.exists() and not dst.exists():
                if src.is_dir():
                    shutil.copytree(src, dst, dirs_exist_ok=True)
                else:
                    shutil.copy2(src, dst)

    if not any(DEVICES_DIR.iterdir()):
        seed_devices = [
            ("Oppo_A11k", {"id": "oppo_a11k", "name": "Oppo A11k", "codename": "CPH2071", "chipset": "MediaTek Helio P35 (MT6765)", "owned": True, "note": "الجهاز الرئيسي قيد التطوير حالياً"}),
            ("Realme_9i", {"id": "realme_9i", "name": "Realme 9i", "codename": "RMX3491", "chipset": "Snapdragon 680 4G", "owned": False, "note": "مضاف للقائمة (بانتظار توفر الجهاز)"}),
            ("Redmi_Note_12_Pro_5G", {"id": "redmi_note_12_pro_5g", "name": "Redmi Note 12 Pro 5G", "codename": "ruby", "chipset": "MediaTek Dimensity 1080", "owned": False, "note": "هاتفك الشخصي (مجهز للمشاريع القادمة)"}),
        ]
        for slug, meta in seed_devices:
            dev_dir = DEVICES_DIR / slug
            (dev_dir / "01_In_Progress").mkdir(parents=True, exist_ok=True)
            (dev_dir / "02_Completed").mkdir(parents=True, exist_ok=True)
            (dev_dir / "device.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        proj_dir = DEVICES_DIR / "Oppo_A11k" / "01_In_Progress" / "One_UI_4.1_Port"
        proj_dir.mkdir(parents=True, exist_ok=True)
        proj_meta = {
            "id": "proj_oneui_41_m32",
            "name": "One UI 4.1 Port",
            "sourceDevice": "مأخوذة من Samsung Galaxy M32",
            "androidVersion": "Android 12",
            "status": "in_progress",
            "summaryNote": "تم التشغيل بنجاح! بقي فقط تجميع الملفات وضغطها في ملف ZIP.",
            "checklist": [
                {"id": "boot", "title": "Boot / Kernel", "desc": "الإقلاع الأولي والتعرف على الكيرنل", "done": True},
                {"id": "bootanim", "title": "Boot Animation", "desc": "الوصول إلى شعار التشغيل والأنيميشن", "done": True},
                {"id": "systemui", "title": "System UI", "desc": "الإقلاع الكامل والوصول للواجهة الرئيسية", "done": True},
                {"id": "ril", "title": "RIL & Network", "desc": "الشبكة، الشريحة، الواي فاي، البلوتوث", "done": True},
                {"id": "hardware", "title": "Hardware & Sensors", "desc": "الصوت، الكاميرا، الشحن، المستشعرات", "done": True},
                {"id": "zip", "title": "تجميع وضغط ZIP", "desc": "التجميع النهائي وضغط ملف الروم للتثبيت", "done": False},
            ],
        }
        (proj_dir / "status.json").write_text(json.dumps(proj_meta, ensure_ascii=False, indent=2), encoding="utf-8")
        (proj_dir / "status_and_next.md").write_text(
            "# One UI 4.1 Port — Oppo A11k\n\n- مأخوذ من **Samsung Galaxy M32**.\n- تم الإقلاع والوصول للواجهة وتشغيل الخدمات بنجاح.\n- **المتبقي:** التجميع النهائي وضغط الروم إلى ملف `.zip`.\n",
            encoding="utf-8",
        )


def safe_resolve(base: Path, *parts: str) -> Path:
    target = (base.joinpath(*parts)).resolve()
    if base not in target.parents and target != base:
        raise HTTPException(status_code=403, detail="Access denied")
    return target


def format_bytes(size: int) -> str:
    if size == 0:
        return "0 B"
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.2f} {unit}" if unit in ("MB", "GB") else f"{int(size)} {unit}"
        size /= 1024
    return f"{size:.2f} TB"


ensure_workspace_structure()

app = FastAPI(title="ROMX Studio API", version="1.3.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def require_private_mode():
    if WORKSPACE_MODE == "public":
        raise HTTPException(status_code=403, detail="Write operations disabled in public mode")


@app.get("/", response_class=HTMLResponse)
def serve_frontend():
    f = resolve_ui_file("index.html")
    return f.read_text(encoding="utf-8") if f.exists() else "<h1>ROMX Studio Running</h1>"


@app.get("/mobile", response_class=HTMLResponse)
def serve_mobile():
    f = resolve_ui_file("mobile.html")
    return f.read_text(encoding="utf-8") if f.exists() else serve_frontend()


@app.get("/manifest.json")
def serve_manifest():
    f = resolve_ui_file("manifest.json")
    return FileResponse(f, media_type="application/manifest+json") if f.exists() else {}


@app.get("/sw.js")
def serve_sw():
    f = resolve_ui_file("sw.js")
    return FileResponse(f, media_type="application/javascript") if f.exists() else {}


@app.get("/icon-192.png")
def serve_icon_192():
    f = resolve_ui_file("icon-192.png")
    return FileResponse(f, media_type="image/png") if f.exists() else {}


@app.get("/icon-512.png")
def serve_icon_512():
    f = resolve_ui_file("icon-512.png")
    return FileResponse(f, media_type="image/png") if f.exists() else {}


def resolve_ui_dir(dirname: str) -> Path:
    ext = APP_ROOT / dirname
    if ext.exists() and ext.is_dir():
        return ext
    return RESOURCE_DIR / dirname


@app.get("/assets/{filename}")
def serve_asset(filename: str):
    assets_dir = resolve_ui_dir("assets").resolve()
    target = safe_resolve(assets_dir, Path(filename).name)
    if not target.exists():
        raise HTTPException(status_code=404, detail="Asset not found")
    return FileResponse(target, headers={"Cache-Control": "no-store, must-revalidate"})


@app.get("/api/network-info")
def get_network_info():
    lan_ip = get_lan_ip()
    port = int(os.getenv("ROMFORGE_PORT", "8000"))
    return {"lan_ip": lan_ip, "port": port, "phone_url": f"http://{lan_ip}:{port}", "data_dir": str(BASE_DIR)}


# ==========================================
# Built-in HTTPS Tunnel Manager (One-Click in UI)
# ==========================================
def _run_tunnel_thread():
    global TUNNEL_PROC
    try:
        cf_path = APP_ROOT / "cloudflared.exe"
        if not cf_path.exists():
            TUNNEL_STATE["status"] = "downloading"
            url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
            urllib.request.urlretrieve(url, str(cf_path))

        TUNNEL_STATE["status"] = "starting"
        port = int(os.getenv("ROMFORGE_PORT", "8000"))
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        TUNNEL_PROC = subprocess.Popen(
            [str(cf_path), "tunnel", "--url", f"http://127.0.0.1:{port}"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=creationflags,
        )
        for line in TUNNEL_PROC.stdout:
            m = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", line)
            if m:
                TUNNEL_STATE["url"] = m.group(0)
                TUNNEL_STATE["status"] = "running"
                break
        if TUNNEL_PROC.poll() is not None and not TUNNEL_STATE["url"]:
            TUNNEL_STATE["status"] = "error"
            TUNNEL_STATE["error"] = "Tunnel exited unexpectedly"
    except Exception as exc:
        TUNNEL_STATE["status"] = "error"
        TUNNEL_STATE["error"] = str(exc)


@app.post("/api/tunnel/start")
def start_https_tunnel():
    require_private_mode()
    if TUNNEL_STATE["status"] in ("running", "starting", "downloading"):
        return TUNNEL_STATE
    TUNNEL_STATE.update({"status": "starting", "url": None, "error": None})
    threading.Thread(target=_run_tunnel_thread, daemon=True).start()
    return TUNNEL_STATE


@app.get("/api/tunnel/status")
def get_tunnel_status():
    return TUNNEL_STATE


@app.post("/api/tunnel/stop")
def stop_https_tunnel():
    global TUNNEL_PROC
    if TUNNEL_PROC and TUNNEL_PROC.poll() is None:
        TUNNEL_PROC.terminate()
    TUNNEL_PROC = None
    TUNNEL_STATE.update({"status": "stopped", "url": None, "error": None})
    return TUNNEL_STATE


@app.get("/api/storage-analysis")
def analyze_storage():
    require_private_mode()
    total_bytes = 0
    rom_files = []
    md_count = 0
    for root, _, files in os.walk(BASE_DIR):
        for fname in files:
            fpath = Path(root) / fname
            try:
                sz = fpath.stat().st_size
            except OSError:
                sz = 0
            total_bytes += sz
            ext = fpath.suffix.lower()
            if ext in {".zip", ".img", ".tar", ".xz", ".gz"}:
                rom_files.append({"name": fname, "size_bytes": sz, "size_human": format_bytes(sz), "path": str(fpath.relative_to(BASE_DIR))})
            elif ext == ".md":
                md_count += 1
    rom_files.sort(key=lambda x: x["size_bytes"], reverse=True)
    return {
        "total_bytes": total_bytes,
        "total_human": format_bytes(total_bytes),
        "rom_files_count": len(rom_files),
        "md_files_count": md_count,
        "rom_files": rom_files[:30],
    }


@app.get("/api/workspace")
def get_workspace():
    require_private_mode()
    devices = []
    projects = []
    for dev_dir in sorted(DEVICES_DIR.iterdir()):
        if not dev_dir.is_dir():
            continue
        meta_file = dev_dir / "device.json"
        meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {"id": dev_dir.name, "name": dev_dir.name}
        meta["slug"] = dev_dir.name
        devices.append(meta)
        for bucket, status_label in [("01_In_Progress", "in_progress"), ("02_Completed", "completed")]:
            bdir = dev_dir / bucket
            if not bdir.exists():
                continue
            for pdir in sorted(bdir.iterdir()):
                if not pdir.is_dir():
                    continue
                sfile = pdir / "status.json"
                pmeta = json.loads(sfile.read_text(encoding="utf-8")) if sfile.exists() else {"id": pdir.name, "name": pdir.name, "checklist": []}
                pmeta["slug"] = pdir.name
                pmeta["deviceId"] = meta.get("id", dev_dir.name)
                pmeta["deviceSlug"] = dev_dir.name
                pmeta["status"] = status_label
                pmeta["mdFiles"] = [{"name": f.name, "content": f.read_text(encoding="utf-8"), "updatedAt": int(f.stat().st_mtime * 1000)} for f in sorted(pdir.glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True)]
                projects.append(pmeta)
    return {"devices": devices, "projects": projects}


class RemoteDownloadRequest(BaseModel):
    url: str
    target_type: str = "inbox"
    device_slug: Optional[str] = None
    custom_filename: Optional[str] = None


def _download_worker(task_id: str, url: str, dest_path: Path):
    try:
        DOWNLOAD_TASKS[task_id]["status"] = "downloading"
        req = urllib.request.Request(url, headers={"User-Agent": "ROMX-Studio/3.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            DOWNLOAD_TASKS[task_id]["total_bytes"] = total
            downloaded = 0
            with open(dest_path, "wb") as f:
                while True:
                    chunk = resp.read(262144)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    DOWNLOAD_TASKS[task_id]["downloaded_bytes"] = downloaded
                    if total > 0:
                        DOWNLOAD_TASKS[task_id]["progress"] = round((downloaded / total) * 100, 1)
        DOWNLOAD_TASKS[task_id]["status"] = "completed"
        DOWNLOAD_TASKS[task_id]["progress"] = 100
    except Exception as exc:
        DOWNLOAD_TASKS[task_id]["status"] = "error"
        DOWNLOAD_TASKS[task_id]["error"] = str(exc)


@app.post("/api/remote-download")
def start_remote_download(payload: RemoteDownloadRequest):
    require_private_mode()
    parsed = urlparse(payload.url)
    if parsed.scheme not in {"http", "https"}:
        raise HTTPException(status_code=400, detail="Only http/https URLs supported")
    filename = payload.custom_filename or Path(parsed.path).name or f"rom_{int(time.time())}.zip"
    filename = filename.replace("/", "_").replace("\\", "_")
    if payload.target_type == "device" and payload.device_slug:
        target_dir = safe_resolve(DEVICES_DIR, payload.device_slug, "01_In_Progress")
        target_dir.mkdir(parents=True, exist_ok=True)
    else:
        target_dir = INBOX_DIR
    dest_path = safe_resolve(target_dir, filename)
    task_id = f"dl_{int(time.time() * 1000)}"
    DOWNLOAD_TASKS[task_id] = {
        "id": task_id, "filename": filename, "url": payload.url,
        "dest_folder": str(target_dir), "status": "queued",
        "progress": 0, "downloaded_bytes": 0, "total_bytes": 0, "error": None,
    }
    threading.Thread(target=_download_worker, args=(task_id, payload.url, dest_path), daemon=True).start()
    return {"task_id": task_id, "filename": filename}


@app.get("/api/downloads")
def list_downloads():
    require_private_mode()
    return {"tasks": list(DOWNLOAD_TASKS.values())[::-1]}


UPDATER_CONFIG_FILE = BASE_DIR / "updater_config.json"


@app.get("/api/update/config")
def get_updater_config():
    require_private_mode()
    if UPDATER_CONFIG_FILE.exists():
        try:
            return json.loads(UPDATER_CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"repo": ""}


@app.post("/api/update/from-zip")
async def update_from_zip(request: Request):
    """Apply a full update .zip via update.exe (if present) or in-place without touching Documents data."""
    require_private_mode()
    import io, tempfile, zipfile
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty zip payload")

    updater_exe = APP_ROOT / "update.exe"
    if updater_exe.exists():
        tmp_zip = Path(tempfile.gettempdir()) / f"romx_update_{int(time.time())}.zip"
        tmp_zip.write_bytes(raw)
        subprocess.Popen(
            [str(updater_exe), "--zip", str(tmp_zip), "--pid", str(os.getpid()), "--app-dir", str(APP_ROOT)],
            cwd=str(APP_ROOT),
        )
        threading.Timer(0.7, lambda: os._exit(0)).start()
        return {"status": "restarting_updater", "files": ["ROMX.exe (Full Update)"]}

    allowed = {"index.html", "mobile.html", "server.py", "launcher.py", "manifest.json", "sw.js", "icon-192.png", "icon-512.png", "icon.ico", "README.md", "requirements.txt", "update.py", "installer_gui.py"}
    updated = []
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        for member in zf.namelist():
            if member.endswith("/"):
                continue
            parts = Path(member).parts
            rel = Path(*parts[1:]) if len(parts) > 1 and parts[0] == "romforge_studio" else Path(member)
            name = rel.name
            if name in allowed and len(rel.parts) == 1:
                if "/assets/" in member.replace("\\", "/"):
                    (APP_ROOT / "assets").mkdir(parents=True, exist_ok=True)
                    (APP_ROOT / "assets" / name).write_bytes(zf.read(member))
                    updated.append(f"assets/{name}")
                    continue
                (APP_ROOT / name).write_bytes(zf.read(member))
                updated.append(name)
            elif len(rel.parts) >= 2 and rel.parts[0] in {"frontend", "static", "chrome_extension"}:
                dest = safe_resolve(APP_ROOT, *rel.parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(zf.read(member))
                updated.append(str(rel))
    return {"status": "updated", "files": updated}


DEFAULT_GITHUB_REPO = "bouchnbayoub10-lgtm/romx.studio1"

class GithubUpdateReq(BaseModel):
    repo: str = DEFAULT_GITHUB_REPO
    branch: str = "main"
    token: str = ""


@app.post("/api/update/from-github")
def update_from_github(payload: GithubUpdateReq):
    """Pull latest full release from GitHub via update.exe (or raw files fallback) without touching Documents data."""
    require_private_mode()
    repo = payload.repo.strip().replace("https://github.com/", "").strip("/")
    if "/" not in repo:
        raise HTTPException(status_code=400, detail="Use format: username/repo")

    _atomic_write_json(UPDATER_CONFIG_FILE, {"repo": repo})

    updater_exe = APP_ROOT / "update.exe"
    if updater_exe.exists():
        subprocess.Popen(
            [str(updater_exe), "--repo", repo, "--pid", str(os.getpid()), "--app-dir", str(APP_ROOT)],
            cwd=str(APP_ROOT),
        )
        threading.Timer(0.7, lambda: os._exit(0)).start()
        return {"status": "restarting_updater", "files": ["GitHub Release (Full Update)"]}

    base_url = f"https://raw.githubusercontent.com/{repo}/{payload.branch}"
    updated = []
    (APP_ROOT / "assets").mkdir(parents=True, exist_ok=True)
    for fname in ["index.html", "server.py", "manifest.json", "sw.js", "assets/track_android.jpg", "assets/track_windows.jpg", "assets/track_rom.jpg", "assets/track_code.jpg"]:
        try:
            tok = getattr(payload, "token", "").strip()
            if not tok:
                tok_file = Path.home() / "Documents" / "ROMX_Studio_Data" / "github_token.txt"
                if tok_file.exists():
                    tok = tok_file.read_text(encoding="utf-8").strip()
            headers = {"Authorization": f"Bearer {tok}"} if tok else {}
            req = urllib.request.Request(f"{base_url}/{fname}", headers=headers)
            with urllib.request.urlopen(req, timeout=10) as resp:
                (APP_ROOT / fname).write_bytes(resp.read())
                updated.append(fname)
        except Exception:
            pass
    if not updated:
        raise HTTPException(status_code=404, detail="No updatable files found in GitHub repo")
    return {"status": "updated", "files": updated}


def sanitize_slug(raw: Optional[str], fallback: str = "project") -> str:
    val = re.sub(r"[^a-zA-Z0-9_.-]+", "_", (raw or "").strip()).strip("_.")
    return val or fallback


def resolve_project_slug(project_id_or_slug: str) -> str:
    """Resolve consistent project folder slug from studio_state.json if available."""
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            for proj in data.get("projects", []):
                if proj.get("id") == project_id_or_slug or proj.get("slug") == project_id_or_slug:
                    return sanitize_slug(proj.get("slug") or proj.get("id"), "project")
        except Exception:
            pass
    return sanitize_slug(project_id_or_slug, "project")


def get_project_dirs(project_id_or_slug: str) -> Dict[str, Path]:
    """Return isolated per-project directories and migrate any legacy files automatically."""
    import shutil
    pslug = resolve_project_slug(project_id_or_slug)
    root = safe_resolve(PROJECTS_ROOT, pslug)
    dirs = {
        "slug": Path(pslug),
        "root": root,
        "md": root / "md",
        "pdf": root / "pdf",
        "releases": root / "releases",
        "images": root / "images",
    }
    for k in ("root", "md", "pdf", "releases", "images"):
        dirs[k].mkdir(parents=True, exist_ok=True)

    # Auto-migrate legacy _Projects_MD/<pslug> and _Releases/<pslug> if present
    candidates = {pslug, sanitize_slug(project_id_or_slug)}
    for cand_slug in candidates:
        leg_md = PROJECTS_MD_DIR / cand_slug
        if leg_md.exists() and leg_md.is_dir():
            for f in leg_md.iterdir():
                if f.is_file() and f.suffix.lower() == ".md":
                    dst = dirs["md"] / f.name
                    if not dst.exists():
                        shutil.copy2(f, dst)
        leg_rel = RELEASES_DIR / cand_slug
        if leg_rel.exists() and leg_rel.is_dir():
            for f in leg_rel.iterdir():
                if f.is_file():
                    if f.name.startswith("project_cover"):
                        dst = dirs["images"] / f.name
                    else:
                        dst = dirs["releases"] / f.name
                    if not dst.exists():
                        shutil.copy2(f, dst)
    return dirs


def _find_project_file(
    project_id: Optional[str],
    project_slug: Optional[str],
    device_slug: Optional[str],
    filename: Optional[str],
    file_type: str = "auto",
) -> Optional[Path]:
    """Locate an exact project file without ever falling back to a random directory."""
    key = project_id or project_slug or ""
    pdirs = get_project_dirs(key) if key else None
    fname = Path(filename).name if filename else ""

    if not fname:
        if pdirs:
            sub = pdirs.get(file_type) if file_type in ("md", "pdf", "releases", "images") else pdirs["root"]
            return sub
        return None

    search_dirs: List[Path] = []
    if pdirs:
        if file_type == "md":
            search_dirs.append(pdirs["md"])
        elif file_type == "pdf":
            search_dirs.append(pdirs["pdf"])
        elif file_type in ("release", "releases"):
            search_dirs.append(pdirs["releases"])
        else:
            search_dirs.extend([pdirs["md"], pdirs["pdf"], pdirs["releases"], pdirs["images"], pdirs["root"]])

    # Legacy fallbacks for older saved projects
    for cand_slug in filter(None, {resolve_project_slug(key) if key else None, sanitize_slug(project_slug) if project_slug else None}):
        search_dirs.append(PROJECTS_MD_DIR / cand_slug)
        search_dirs.append(RELEASES_DIR / cand_slug)
        if device_slug:
            for bucket in ("01_In_Progress", "02_Completed"):
                search_dirs.append(DEVICES_DIR / device_slug / bucket / cand_slug)

    for d in search_dirs:
        if d.exists() and d.is_dir():
            cand = safe_resolve(d, fname)
            if cand.exists() and cand.is_file():
                return cand
    return None


class OpenFileReq(BaseModel):
    projectId: Optional[str] = None
    deviceSlug: Optional[str] = None
    projectSlug: Optional[str] = None
    filename: Optional[str] = None
    fileType: str = "auto"
    selectInExplorer: bool = True


@app.post("/api/open-file")
def open_local_file(payload: OpenFileReq):
    """Open the exact project file or highlight it in Explorer. Never opens a random folder."""
    require_private_mode()
    target = _find_project_file(
        payload.projectId,
        payload.projectSlug,
        payload.deviceSlug,
        payload.filename,
        payload.fileType,
    )
    if target is None or not target.exists():
        raise HTTPException(status_code=404, detail=f"الملف غير موجود: {payload.filename or payload.projectSlug}")
    try:
        if os.name == "nt":
            if target.is_file() and payload.selectInExplorer:
                subprocess.Popen(["explorer", "/select,", str(target)])
            else:
                os.startfile(str(target))
        return {"status": "opened", "path": str(target), "isFile": target.is_file()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


class GeminiChatReq(BaseModel):
    message: str
    keys: Dict[str, str]
    activeSlot: int = 1
    autoSwitch: bool = True
    projectsSummary: str = ""
    history: List[Dict] = []


@app.post("/api/gemini/chat")
def gemini_chat(payload: GeminiChatReq):
    """Call Gemini Pro API with automatic 4-account rotation on quota exhaustion (429)."""
    require_private_mode()
    order = [payload.activeSlot] + [i for i in (1, 2, 3, 4) if i != payload.activeSlot]
    valid_slots = [(slot, payload.keys.get(str(slot), "").strip()) for slot in order if payload.keys.get(str(slot), "").strip()]
    if not valid_slots:
        raise HTTPException(status_code=400, detail="أضف مفتاح API واحد على الأقل من Google AI Studio")

    sys_inst = (
        "أنت مساعد ROMX الذكي لتطوير الرومات والتطبيقات. لديك وصول كامل لبيانات المشاريع وملفات MD التالية:\n"
        + payload.projectsSummary
        + "\nأجب بالعربية بوضوح، وإذا طلب المستخدم فتح مشروع معين اذكر اسمه بوضوح."
    )
    contents = []
    for h in payload.history[-8:]:
        contents.append({"role": h.get("role", "user"), "parts": [{"text": h.get("text", "")}]})
    contents.append({"role": "user", "parts": [{"text": payload.message}]})

    body = json.dumps({
        "system_instruction": {"parts": [{"text": sys_inst}]},
        "contents": contents,
    }).encode("utf-8")

    last_err = ""
    for slot, api_key in valid_slots:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                res = json.loads(resp.read().decode("utf-8"))
                text = res["candidates"][0]["content"]["parts"][0]["text"]
                return {"reply": text, "usedSlot": slot}
        except urllib.error.HTTPError as e:
            last_err = f"HTTP {e.code}"
            if e.code == 429 and payload.autoSwitch:
                continue
            break
        except Exception as e:
            last_err = str(e)
            break

    raise HTTPException(status_code=502, detail=f"تعذر الاتصال بـ Gemini ({last_err})")


VOICE_LOG: List[Dict] = []


class OpenProfileReq(BaseModel):
    slot: int = 1
    service: str = "gemini"
    chatUrl: Optional[str] = None


@app.post("/api/profiles/open")
def open_account_profile(payload: OpenProfileReq):
    """Open Gemini (or pinned chat URL) or Drive directly in Brave/Chrome where the extension & login are active."""
    require_private_mode()
    if payload.chatUrl and payload.chatUrl.startswith("https://gemini.google.com"):
        target_url = payload.chatUrl
    else:
        target_url = "https://drive.google.com" if payload.service == "drive" else "https://gemini.google.com/app"

    import shutil
    browsers = [
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
        os.path.expandvars(r"%LocalAppData%\BraveSoftware\Brave-Browser\Application\brave.exe"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        shutil.which("brave"),
        shutil.which("chrome"),
        shutil.which("msedge"),
    ]
    for b in browsers:
        if b and os.path.exists(b):
            subprocess.Popen([b, target_url])
            return {"status": "opened", "browser": Path(b).name, "service": payload.service}

    import webbrowser
    webbrowser.open(target_url)
    return {"status": "fallback"}


class VoiceBridgeReq(BaseModel):
    text: str
    autoPaste: bool = False


@app.post("/api/voice-bridge")
def receive_phone_voice(payload: VoiceBridgeReq):
    """Receive voice-to-text from phone over Wi-Fi, copy to PC clipboard, and optionally paste+send."""
    require_private_mode()
    entry = {"text": payload.text, "time": time.strftime("%H:%M:%S")}
    VOICE_LOG.insert(0, entry)
    if len(VOICE_LOG) > 20:
        VOICE_LOG.pop()

    if os.name == "nt":
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $input"], input=payload.text.encode("utf-8"), check=False)
            if payload.autoPaste:
                ps_send = 'Add-Type -AssemblyName System.Windows.Forms; Start-Sleep -Milliseconds 150; [System.Windows.Forms.SendKeys]::SendWait("^v{ENTER}")'
                subprocess.Popen(["powershell", "-NoProfile", "-Command", ps_send])
        except Exception:
            pass
    return {"status": "received", "entry": entry}


@app.get("/api/voice-bridge")
def get_voice_log():
    return {"items": VOICE_LOG}


# ==========================================
# Zero-Data-Loss Persistence, Backups & ADB
# ==========================================
def _atomic_write_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _sync_md_files_to_disk(state_data: dict):
    for proj in state_data.get("projects", []):
        pslug = sanitize_slug(proj.get("slug") or proj.get("id"), "project")
        pdirs = get_project_dirs(pslug)
        md_dir = pdirs["md"]
        expected_names = set()
        for f in proj.get("mdFiles", []):
            fname = Path(f.get("name", "notes.md")).name
            if not fname.lower().endswith(".md"):
                fname += ".md"
            expected_names.add(fname)
            target = safe_resolve(md_dir, fname)
            target.write_text(f.get("content", ""), encoding="utf-8")
        # Remove deleted MD files from this project's isolated folder
        for existing in md_dir.glob("*.md"):
            if existing.name not in expected_names:
                try:
                    existing.unlink()
                except Exception:
                    pass


@app.get("/api/state")
def get_studio_state():
    require_private_mode()
    if STATE_FILE.exists():
        try:
            return {"exists": True, "data": json.loads(STATE_FILE.read_text(encoding="utf-8"))}
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to read state: {e}")
    return {"exists": False, "data": None}


@app.post("/api/state")
async def save_studio_state(request: Request):
    require_private_mode()
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    if not isinstance(payload, dict) or "projects" not in payload:
        raise HTTPException(status_code=400, detail="State must include projects")
    _atomic_write_json(STATE_FILE, payload)
    _sync_md_files_to_disk(payload)
    return {"status": "saved", "savedAt": int(time.time() * 1000)}


def _create_backup_zip(tag: str = "manual") -> Path:
    import zipfile
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe_tag = re.sub(r"[^a-zA-Z0-9_-]+", "", tag) or "backup"
    bpath = BACKUPS_DIR / f"romx_backup_{stamp}_{safe_tag}.zip"
    with zipfile.ZipFile(bpath, "w", zipfile.ZIP_DEFLATED) as zf:
        if STATE_FILE.exists():
            zf.write(STATE_FILE, "studio_state.json")
        for folder in [PROJECTS_ROOT, PROJECTS_MD_DIR, DEVICES_DIR]:
            if folder.exists():
                for p in folder.rglob("*"):
                    if p.is_file() and p.suffix.lower() in {".md", ".pdf", ".json", ".txt"}:
                        zf.write(p, p.relative_to(PRIVATE_DIR))
    # Rotate: keep latest 15 backups
    existing = sorted(BACKUPS_DIR.glob("romx_backup_*.zip"), key=lambda x: x.stat().st_mtime, reverse=True)
    for old_b in existing[15:]:
        try:
            old_b.unlink()
        except Exception:
            pass
    return bpath


@app.post("/api/backup/create")
def create_backup():
    require_private_mode()
    bpath = _create_backup_zip("manual")
    return {"status": "created", "name": bpath.name, "size_human": format_bytes(bpath.stat().st_size)}


@app.get("/api/backup/list")
def list_backups():
    require_private_mode()
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(BACKUPS_DIR.glob("romx_backup_*.zip"), key=lambda x: x.stat().st_mtime, reverse=True)
    return {
        "backups": [
            {
                "name": f.name,
                "size_human": format_bytes(f.stat().st_size),
                "createdAt": int(f.stat().st_mtime * 1000),
            }
            for f in files
        ]
    }


@app.get("/api/backup/download/{filename}")
def download_backup(filename: str):
    require_private_mode()
    target = safe_resolve(BACKUPS_DIR, Path(filename).name)
    if not target.exists():
        raise HTTPException(status_code=404, detail="Backup not found")
    return FileResponse(target, media_type="application/zip", filename=target.name)


@app.get("/api/adb/devices")
def get_adb_devices():
    require_private_mode()
    try:
        res = subprocess.run(["adb", "devices", "-l"], capture_output=True, text=True, timeout=4)
        if res.returncode != 0:
            return {"available": False, "devices": []}
        devices = []
        for line in res.stdout.splitlines()[1:]:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            serial = parts[0]
            status = parts[1] if len(parts) > 1 else "unknown"
            model = ""
            codename = ""
            for token in parts[2:]:
                if token.startswith("model:"):
                    model = token.split(":", 1)[1]
                elif token.startswith("device:"):
                    codename = token.split(":", 1)[1]
            devices.append({"serial": serial, "status": status, "model": model, "codename": codename})
        return {"available": True, "devices": devices}
    except Exception:
        return {"available": False, "devices": []}


# ==========================================
# Browser Bridge Queue (Auto-Send & Save Reply)
# ==========================================
BRIDGE_QUEUE: List[Dict] = []
BRIDGE_LAST_SEEN: float = 0.0


class BridgeEnqueueReq(BaseModel):
    projectId: Optional[str] = None
    projectName: Optional[str] = None
    prompt: str
    chatUrl: Optional[str] = None


class BridgeSaveReplyReq(BaseModel):
    projectId: Optional[str] = None
    content: str


@app.post("/api/bridge/enqueue")
def bridge_enqueue(payload: BridgeEnqueueReq):
    require_private_mode()
    BRIDGE_QUEUE.append({
        "projectId": payload.projectId,
        "projectName": payload.projectName,
        "prompt": payload.prompt,
        "chatUrl": payload.chatUrl,
        "createdAt": time.time(),
    })
    connected = (time.time() - BRIDGE_LAST_SEEN) < 6.0
    return {"status": "queued", "bridgeConnected": connected}


@app.get("/api/bridge/poll")
def bridge_poll():
    global BRIDGE_LAST_SEEN
    BRIDGE_LAST_SEEN = time.time()
    task = BRIDGE_QUEUE.pop(0) if BRIDGE_QUEUE else None
    return {"task": task}


@app.get("/api/bridge/status")
def bridge_status():
    connected = (time.time() - BRIDGE_LAST_SEEN) < 6.0
    return {"connected": connected, "lastSeen": BRIDGE_LAST_SEEN}


@app.post("/api/bridge/save-reply")
def bridge_save_reply(payload: BridgeSaveReplyReq):
    require_private_mode()
    if not STATE_FILE.exists():
        # Fallback: save directly into _Projects_MD/_Inbox_Replies if state wasn't synced yet
        inbox = PROJECTS_MD_DIR / "_Inbox_Replies"
        inbox.mkdir(parents=True, exist_ok=True)
        fname = f"gemini_reply_{time.strftime('%Y%m%d_%H%M%S')}.md"
        safe_resolve(inbox, fname).write_text(payload.content, encoding="utf-8")
        return {"status": "saved", "file": fname, "projectId": payload.projectId}
    data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    projects = data.get("projects", [])
    target = next((p for p in projects if p.get("id") == payload.projectId), None) or (projects[0] if projects else None)
    if not target:
        raise HTTPException(status_code=404, detail="No target project found")
    mds = target.setdefault("mdFiles", [])
    next_num = len(mds) + 1
    fname = f"v{next_num}_gemini.md"
    mds.append({
        "name": fname,
        "content": payload.content,
        "updatedAt": int(time.time() * 1000),
    })
    _atomic_write_json(STATE_FILE, data)
    _sync_md_files_to_disk(data)
    return {"status": "saved", "file": fname, "projectId": target.get("id")}


# ==========================================
# Project Releases (ZIP / APK / EXE / Folder + Auto-Versioning)
# ==========================================
@app.get("/api/projects/{project_id}/releases/list")
def list_project_releases(project_id: str):
    require_private_mode()
    pdirs = get_project_dirs(project_id)
    pslug = str(pdirs["slug"])
    rdir = pdirs["releases"]
    rdir.mkdir(parents=True, exist_ok=True)
    meta_file = rdir / "releases_meta.json"
    meta_map = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    files = sorted([f for f in rdir.iterdir() if f.is_file() and f.name != "releases_meta.json"], key=lambda x: x.stat().st_mtime, reverse=True)
    return {
        "baseDir": str(BASE_DIR),
        "releases": [
            {
                "name": f.name,
                "size_human": format_bytes(f.stat().st_size),
                "updatedAt": int(f.stat().st_mtime * 1000),
                "version": meta_map.get(f.name, {}).get("version", ""),
                "releaseType": meta_map.get(f.name, {}).get("releaseType", ""),
            }
            for f in files
        ],
    }


@app.post("/api/projects/{project_id}/releases/upload")
async def upload_project_release(
    project_id: str,
    request: Request,
    filename: str = "release.zip",
    version: str = "",
    releaseType: str = "",
):
    require_private_mode()
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file body")
    pdirs = get_project_dirs(project_id)
    pslug = str(pdirs["slug"])
    rdir = pdirs["releases"]
    rdir.mkdir(parents=True, exist_ok=True)
    orig = Path(filename)
    ext = orig.suffix or ".zip"
    stem = re.sub(r"[^a-zA-Z0-9_.\-() ]+", "_", orig.stem) or "release"
    safe_ver = re.sub(r"[^a-zA-Z0-9_.\-]+", "", version.strip())
    if safe_ver and safe_ver.lower() not in stem.lower():
        safe_name = f"{stem}_{safe_ver}{ext}"
    else:
        safe_name = f"{stem}{ext}"
    target = safe_resolve(rdir, safe_name)
    target.write_bytes(raw)

    meta_file = rdir / "releases_meta.json"
    meta_map = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    meta_map[safe_name] = {
        "version": safe_ver,
        "releaseType": releaseType,
        "updatedAt": int(time.time() * 1000),
    }
    _atomic_write_json(meta_file, meta_map)

    return {
        "status": "uploaded",
        "name": safe_name,
        "version": safe_ver,
        "releaseType": releaseType,
        "size_human": format_bytes(len(raw)),
        "updatedAt": int(time.time() * 1000),
        "path": str(target),
    }


@app.get("/api/projects/{project_id}/releases/download/{filename}")
def download_project_release(project_id: str, filename: str):
    require_private_mode()
    pdirs = get_project_dirs(project_id)
    target = safe_resolve(pdirs["releases"], Path(filename).name)
    if not target.exists():
        raise HTTPException(status_code=404, detail="Release file not found")
    return FileResponse(target, filename=target.name)


@app.post("/api/projects/{project_id}/releases/open-folder")
def open_project_release_folder(project_id: str):
    require_private_mode()
    pdirs = get_project_dirs(project_id)
    pslug = str(pdirs["slug"])
    rdir = pdirs["releases"]
    rdir.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("win"):
        os.startfile(str(rdir))
    return {"status": "opened", "path": str(rdir)}


# ==========================================
# Project Cover Image Upload & Script-to-EXE / APK Builders
# ==========================================
@app.post("/api/projects/{project_id}/image/upload")
async def upload_project_image(project_id: str, request: Request, filename: str = "cover.png"):
    require_private_mode()
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty image body")
    pdirs = get_project_dirs(project_id)
    pslug = str(pdirs["slug"])
    idir = pdirs["images"]
    idir.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix.lower() or ".png"
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico"}:
        ext = ".png"
    target = safe_resolve(idir, f"project_cover{ext}")
    target.write_bytes(raw)
    url = f"/api/projects/{pslug}/image/project_cover{ext}?t={int(time.time())}"
    return {"status": "uploaded", "url": url}


@app.get("/api/projects/{project_id}/image/{filename}")
def get_project_image(project_id: str, filename: str):
    require_private_mode()
    pdirs = get_project_dirs(project_id)
    target = safe_resolve(pdirs["images"], Path(filename).name)
    if not target.exists():
        target = safe_resolve(pdirs["releases"], Path(filename).name)
    if not target.exists():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(target)


class BuildExeReq(BaseModel):
    scriptPath: str
    appName: str = "MyApp"
    noConsole: bool = True


@app.post("/api/projects/{project_id}/build-exe")
def build_script_to_exe(project_id: str, payload: BuildExeReq):
    require_private_mode()
    script = Path(payload.scriptPath.strip().strip('"')).resolve()
    if not script.exists() or script.suffix.lower() != ".py":
        raise HTTPException(status_code=400, detail="مسار ملف .py غير صحيح أو غير موجود")

    pdirs = get_project_dirs(project_id)
    out_dir = pdirs["releases"]
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", payload.appName) or script.stem

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--onefile",
        "--distpath", str(out_dir),
        "--name", safe_name,
    ]
    if payload.noConsole:
        cmd.append("--noconsole")
    cmd.append(str(script))

    try:
        res = subprocess.run(cmd, cwd=str(script.parent), capture_output=True, text=True, timeout=180)
        if res.returncode != 0:
            raise HTTPException(status_code=500, detail=f"فشل البناء: {res.stderr[-400:]}")
        exe_file = out_dir / f"{safe_name}.exe"
        return {"status": "built", "name": exe_file.name if exe_file.exists() else safe_name, "outDir": str(out_dir)}
    except FileNotFoundError:
        raise HTTPException(status_code=400, detail="ثبّت PyInstaller أولاً: pip install pyinstaller")


class BuildApkReq(BaseModel):
    scriptPath: str
    appName: str = "MyAndroidApp"
    packageName: str = "com.romx.myapp"


@app.post("/api/projects/{project_id}/prepare-apk")
def prepare_script_to_apk(project_id: str, payload: BuildApkReq):
    require_private_mode()
    import shutil, zipfile
    script = Path(payload.scriptPath.strip().strip('"')).resolve()
    if not script.exists():
        raise HTTPException(status_code=400, detail="مسار السكربت غير موجود")

    pdirs = get_project_dirs(project_id)
    out_dir = pdirs["releases"]
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", payload.appName) or "MyAndroidApp"
    pkg_domain = ".".join(payload.packageName.split(".")[:-1]) or "com.romx"
    pkg_name = payload.packageName.split(".")[-1] or safe_name.lower()

    # Try local flet / briefcase if installed, otherwise generate a ready Buildozer + GitHub Actions APK bundle!
    bundle_zip = out_dir / f"{safe_name}_Android_APK_Kit.zip"
    buildozer_spec = f"""[app]
title = {payload.appName}
package.name = {pkg_name}
package.domain = {pkg_domain}
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,html
version = 0.1
requirements = python3,kivy
orientation = portrait
android.permissions = INTERNET

[buildozer]
log_level = 2
"""
    gh_yml = """name: Build Android APK
on: [push, workflow_dispatch]
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: ArtemSBulgakov/buildozer-action@v1
        with:
          command: buildozer android debug
          buildozer_version: stable
      - uses: actions/upload-artifact@v4
        with:
          name: app-apk
          path: bin/*.apk
"""
    with zipfile.ZipFile(bundle_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(script, "main.py")
        zf.writestr("buildozer.spec", buildozer_spec)
        zf.writestr(".github/workflows/build-apk.yml", gh_yml)

    return {
        "status": "prepared",
        "name": bundle_zip.name,
        "message": "تم تجهيز حزمة APK (main.py + buildozer.spec + GitHub APK Builder) وحفظها في الإصدارات!",
    }



# ==========================================
# Per-Project Isolated MD & PDF Management + Share
# ==========================================
@app.get("/api/projects/{project_id}/md/list")
def list_project_md_files(project_id: str):
    require_private_mode()
    pdirs = get_project_dirs(project_id)
    md_dir = pdirs["md"]
    files = sorted(md_dir.glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True)
    return {
        "projectSlug": str(pdirs["slug"]),
        "files": [
            {
                "name": f.name,
                "size_human": format_bytes(f.stat().st_size),
                "updatedAt": int(f.stat().st_mtime * 1000),
                "downloadUrl": f"/api/projects/{pdirs['slug']}/md/download/{f.name}",
            }
            for f in files
        ],
    }


@app.post("/api/projects/{project_id}/md/upload")
async def upload_project_md_file(project_id: str, request: Request, filename: str = "notes.md"):
    require_private_mode()
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty MD file")
    pdirs = get_project_dirs(project_id)
    fname = Path(filename).name
    if not fname.lower().endswith(".md"):
        fname += ".md"
    target = safe_resolve(pdirs["md"], fname)
    text = raw.decode("utf-8", errors="replace")
    target.write_text(text, encoding="utf-8")

    # Sync into studio_state.json if present
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            for proj in data.get("projects", []):
                if proj.get("id") == project_id or sanitize_slug(proj.get("slug") or proj.get("id")) == str(pdirs["slug"]):
                    mds = proj.setdefault("mdFiles", [])
                    now_ms = int(time.time() * 1000)
                    ex = next((m for m in mds if m.get("name") == fname), None)
                    if ex:
                        ex["content"] = text
                        ex["updatedAt"] = now_ms
                    else:
                        mds.append({"name": fname, "content": text, "updatedAt": now_ms})
                    _atomic_write_json(STATE_FILE, data)
                    break
        except Exception:
            pass

    return {
        "status": "uploaded",
        "name": fname,
        "content": text,
        "updatedAt": int(time.time() * 1000),
        "path": str(target),
    }


@app.get("/api/projects/{project_id}/md/download/{filename}")
def download_project_md_file(project_id: str, filename: str):
    require_private_mode()
    pdirs = get_project_dirs(project_id)
    target = safe_resolve(pdirs["md"], Path(filename).name)
    if not target.exists():
        raise HTTPException(status_code=404, detail="MD file not found")
    return FileResponse(target, media_type="text/markdown; charset=utf-8", filename=target.name)


@app.delete("/api/projects/{project_id}/md/{filename}")
def delete_project_md_file(project_id: str, filename: str):
    require_private_mode()
    pdirs = get_project_dirs(project_id)
    fname = Path(filename).name
    target = safe_resolve(pdirs["md"], fname)
    if target.exists():
        target.unlink()
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            for proj in data.get("projects", []):
                if proj.get("id") == project_id or sanitize_slug(proj.get("slug") or proj.get("id")) == str(pdirs["slug"]):
                    proj["mdFiles"] = [m for m in proj.get("mdFiles", []) if m.get("name") != fname]
                    _atomic_write_json(STATE_FILE, data)
                    break
        except Exception:
            pass
    return {"status": "deleted", "name": fname}


@app.get("/api/projects/{project_id}/pdfs/list")
def list_project_pdfs(project_id: str):
    require_private_mode()
    pdirs = get_project_dirs(project_id)
    pdf_dir = pdirs["pdf"]
    files = sorted(pdf_dir.glob("*.pdf"), key=lambda x: x.stat().st_mtime, reverse=True)
    return {
        "projectSlug": str(pdirs["slug"]),
        "pdfs": [
            {
                "name": f.name,
                "size_human": format_bytes(f.stat().st_size),
                "updatedAt": int(f.stat().st_mtime * 1000),
                "downloadUrl": f"/api/projects/{pdirs['slug']}/pdfs/download/{f.name}",
                "viewUrl": f"/api/projects/{pdirs['slug']}/pdfs/download/{f.name}?inline=1",
            }
            for f in files
        ],
    }


@app.post("/api/projects/{project_id}/pdfs/upload")
async def upload_project_pdf(project_id: str, request: Request, filename: str = "document.pdf"):
    require_private_mode()
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty PDF body")
    pdirs = get_project_dirs(project_id)
    orig = Path(filename)
    stem = re.sub(r"[^a-zA-Z0-9_.\-() ]+", "_", orig.stem) or "document"
    fname = f"{stem}.pdf"
    target = safe_resolve(pdirs["pdf"], fname)
    target.write_bytes(raw)
    return {
        "status": "uploaded",
        "name": fname,
        "size_human": format_bytes(len(raw)),
        "updatedAt": int(time.time() * 1000),
        "path": str(target),
        "downloadUrl": f"/api/projects/{pdirs['slug']}/pdfs/download/{fname}",
        "viewUrl": f"/api/projects/{pdirs['slug']}/pdfs/download/{fname}?inline=1",
    }


@app.get("/api/projects/{project_id}/pdfs/download/{filename}")
def download_project_pdf(project_id: str, filename: str, inline: int = 0):
    require_private_mode()
    pdirs = get_project_dirs(project_id)
    target = safe_resolve(pdirs["pdf"], Path(filename).name)
    if not target.exists():
        raise HTTPException(status_code=404, detail="PDF not found")
    if inline:
        return FileResponse(target, media_type="application/pdf")
    return FileResponse(target, media_type="application/pdf", filename=target.name)


@app.delete("/api/projects/{project_id}/pdfs/{filename}")
def delete_project_pdf(project_id: str, filename: str):
    require_private_mode()
    pdirs = get_project_dirs(project_id)
    target = safe_resolve(pdirs["pdf"], Path(filename).name)
    if not target.exists():
        raise HTTPException(status_code=404, detail="PDF not found")
    target.unlink()
    return {"status": "deleted", "name": target.name}


@app.delete("/api/projects/{project_id}/releases/{filename}")
def delete_project_release(project_id: str, filename: str):
    require_private_mode()
    pdirs = get_project_dirs(project_id)
    target = safe_resolve(pdirs["releases"], Path(filename).name)
    if not target.exists():
        raise HTTPException(status_code=404, detail="Release not found")
    target.unlink()
    return {"status": "deleted", "name": target.name}


class ShareFileReq(BaseModel):
    filename: str
    fileType: str = "auto"
    openFolder: bool = True


@app.post("/api/projects/{project_id}/files/share")
def share_project_file(project_id: str, payload: ShareFileReq):
    """Copy file to Shared_Exports, highlight it in Explorer on PC, and return direct LAN share URL."""
    require_private_mode()
    import shutil
    pdirs = get_project_dirs(project_id)
    pslug = str(pdirs["slug"])
    target = _find_project_file(project_id, pslug, None, payload.filename, payload.fileType)
    if not target or not target.exists():
        raise HTTPException(status_code=404, detail="الملف غير موجود للمشاركة")

    export_dir = safe_resolve(SHARED_EXPORTS_DIR, pslug)
    export_dir.mkdir(parents=True, exist_ok=True)
    shared_copy = safe_resolve(export_dir, target.name)
    shutil.copy2(target, shared_copy)

    if os.name == "nt" and payload.openFolder:
        try:
            subprocess.Popen(["explorer", "/select,", str(shared_copy)])
        except Exception:
            pass

    if target.parent == pdirs["pdf"] or payload.fileType == "pdf":
        rel_url = f"/api/projects/{pslug}/pdfs/download/{target.name}"
    elif target.parent == pdirs["releases"] or payload.fileType in ("release", "releases"):
        rel_url = f"/api/projects/{pslug}/releases/download/{target.name}"
    else:
        rel_url = f"/api/projects/{pslug}/md/download/{target.name}"

    lan_ip = get_lan_ip()
    port = int(os.getenv("ROMFORGE_PORT", "8000"))
    return {
        "status": "shared",
        "filename": target.name,
        "path": str(target),
        "sharedCopyPath": str(shared_copy),
        "downloadUrl": rel_url,
        "lanDownloadUrl": f"http://{lan_ip}:{port}{rel_url}",
    }


# ==========================================
# PC <-> Phone Auto-Sync (Projects, MD & Small Files <= 10 MB)
# ==========================================
MAX_SYNC_FILE_BYTES = 10 * 1024 * 1024  # 10 MB


@app.get("/api/sync/status")
def sync_status():
    lan_ip = get_lan_ip()
    port = int(os.getenv("ROMFORGE_PORT", "8000"))
    projects_count = 0
    devices_count = 0
    last_saved = 0
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            projects_count = len(data.get("projects", []))
            devices_count = len(data.get("devices", []))
            last_saved = int(STATE_FILE.stat().st_mtime * 1000)
        except Exception:
            pass
    return {
        "status": "online",
        "pcLanUrl": f"http://{lan_ip}:{port}",
        "projectsCount": projects_count,
        "devicesCount": devices_count,
        "lastSavedAt": last_saved,
        "maxSyncFileBytes": MAX_SYNC_FILE_BYTES,
        "serverTime": int(time.time() * 1000),
    }


@app.get("/api/sync/bundle")
def sync_bundle(includeFiles: int = 1):
    """Return full state + all small files (<= 10 MB) per project for offline phone storage."""
    import base64
    require_private_mode()
    data = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {"projects": [], "devices": []}
    project_files = {}
    small_files = []
    for proj in data.get("projects", []):
        pid = proj.get("id") or proj.get("slug") or "project"
        pdirs = get_project_dirs(proj.get("slug") or pid)
        pslug = str(pdirs["slug"])
        project_files[pid] = {
            "slug": pslug,
            "mdCount": len(list(pdirs["md"].glob("*.md"))),
            "pdfCount": len(list(pdirs["pdf"].glob("*.pdf"))),
            "releaseCount": len([f for f in pdirs["releases"].iterdir() if f.is_file() and f.name != "releases_meta.json"]),
        }
        if includeFiles:
            for ftype, folder in (("pdf", pdirs["pdf"]), ("release", pdirs["releases"])):
                if not folder.exists():
                    continue
                for f in folder.iterdir():
                    if not f.is_file() or f.name == "releases_meta.json":
                        continue
                    sz = f.stat().st_size
                    if sz <= MAX_SYNC_FILE_BYTES:
                        small_files.append({
                            "projectId": pid,
                            "projectSlug": pslug,
                            "fileType": ftype,
                            "name": f.name,
                            "size": sz,
                            "updatedAt": int(f.stat().st_mtime * 1000),
                            "contentB64": base64.b64encode(f.read_bytes()).decode("ascii"),
                        })
    return {
        "state": data,
        "projectFiles": project_files,
        "smallFiles": small_files,
        "serverTime": int(time.time() * 1000),
    }


@app.post("/api/sync/push")
async def sync_push(request: Request):
    """Merge incoming mobile/web state and small files (<= 10 MB) into PC storage."""
    import base64
    require_private_mode()
    incoming = await request.json()
    if not isinstance(incoming, dict) or "projects" not in incoming:
        raise HTTPException(status_code=400, detail="Invalid sync payload")

    current = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {"projects": [], "devices": []}
    curr_map = {p.get("id"): p for p in current.get("projects", []) if p.get("id")}

    for inc_p in incoming.get("projects", []):
        pid = inc_p.get("id")
        if not pid:
            continue
        if pid not in curr_map:
            curr_map[pid] = inc_p
        else:
            cur_p = curr_map[pid]
            md_map = {m.get("name"): m for m in cur_p.get("mdFiles", []) if m.get("name")}
            for inc_m in inc_p.get("mdFiles", []):
                mname = inc_m.get("name")
                if not mname:
                    continue
                if mname not in md_map or (inc_m.get("updatedAt", 0) >= md_map[mname].get("updatedAt", 0)):
                    md_map[mname] = inc_m
            merged = dict(inc_p) if (inc_p.get("updatedAt", 0) >= cur_p.get("updatedAt", 0)) else dict(cur_p)
            merged["mdFiles"] = list(md_map.values())
            curr_map[pid] = merged

    current["projects"] = list(curr_map.values())
    if incoming.get("devices") and not current.get("devices"):
        current["devices"] = incoming["devices"]

    _atomic_write_json(STATE_FILE, current)
    _sync_md_files_to_disk(current)

    # Sync small files (<= 10 MB) pushed from phone
    synced_files = 0
    for sf in incoming.get("smallFiles", []):
        try:
            pid = sf.get("projectId") or sf.get("projectSlug")
            fname = Path(sf.get("name", "")).name
            ftype = sf.get("fileType", "pdf")
            b64 = sf.get("contentB64", "")
            if not pid or not fname or not b64:
                continue
            raw = base64.b64decode(b64)
            if len(raw) > MAX_SYNC_FILE_BYTES:
                continue
            pdirs = get_project_dirs(pid)
            dest_dir = pdirs["pdf"] if ftype == "pdf" else pdirs["releases"]
            target = safe_resolve(dest_dir, fname)
            inc_ts = sf.get("updatedAt", 0) / 1000.0
            if not target.exists() or inc_ts >= target.stat().st_mtime:
                target.write_bytes(raw)
                synced_files += 1
        except Exception:
            continue

    return {
        "status": "synced",
        "projectsCount": len(current["projects"]),
        "syncedFiles": synced_files,
        "serverTime": int(time.time() * 1000),
    }


@app.get("/api/mobile/apk-kit")
def download_mobile_apk_kit():
    """Download ready-to-build Android APK kit (Kivy + Buildozer + GitHub Actions) pre-configured with PC LAN URL."""
    import io, zipfile
    from fastapi.responses import StreamingResponse
    lan_ip = get_lan_ip()
    port = int(os.getenv("ROMFORGE_PORT", "8000"))
    apk_dir = resolve_ui_dir("android_apk")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        main_py = apk_dir / "main.py"
        if main_py.exists():
            txt = main_py.read_text(encoding="utf-8").replace("http://192.168.1.100:8000", f"http://{lan_ip}:{port}")
            zf.writestr("main.py", txt)
        spec = apk_dir / "buildozer.spec"
        if spec.exists():
            zf.write(spec, "buildozer.spec")
        wf = resolve_ui_dir(".github") / "workflows" / "build-apk.yml"
        if wf.exists():
            zf.write(wf, ".github/workflows/build-apk.yml")
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="ROMX_Android_APK_Kit.zip"'})


# ==========================================
# v1.3 Smart Compression, Global File Search & Themes
# ==========================================
@app.get("/api/themes")
def list_themes():
    tf = resolve_ui_dir("themes") / "themes_manifest.json"
    if tf.exists():
        return {"themes": json.loads(tf.read_text(encoding="utf-8"))}
    return {"themes": []}


@app.get("/api/files/search")
def global_file_search(q: str = ""):
    require_private_mode()
    query = q.strip().lower()
    results = []
    for root, _, files in os.walk(PRIVATE_DIR):
        for fname in files:
            if not query or query in fname.lower():
                fp = Path(root) / fname
                try:
                    sz = fp.stat().st_size
                except OSError:
                    sz = 0
                results.append({
                    "name": fname,
                    "size_human": format_bytes(sz),
                    "path": str(fp.relative_to(PRIVATE_DIR)),
                })
                if len(results) >= 60:
                    return {"results": results}
    return {"results": results}
