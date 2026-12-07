import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


DATA_DIR = Path.home() / "Documents" / "ROMX_Studio_Data"
CONFIG_FILE = DATA_DIR / "updater_config.json"
DEFAULT_REPO = "bouchnbayoub10-lgtm/romx.studio1"


def load_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"repo": "bouchnbayoub10-lgtm/romx.studio1"}


def save_config(cfg: dict):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def wait_for_pid_exit(pid: int, timeout: float = 12.0):
    if not pid or pid <= 0:
        return
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
            time.sleep(0.25)
        except OSError:
            return
    if sys.platform.startswith("win"):
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
        time.sleep(0.5)


def extract_full_update(zip_path: Path, app_dir: Path, log_cb):
    log_cb("جاري فك ضغط ملفات التحديث الكامل...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        members = [m for m in zf.infolist() if not m.is_dir()]
        # Detect top-level wrapper folder (e.g. romforge_studio/ or repo-main/)
        top_prefixes = {Path(m.filename).parts[0] for m in members if len(Path(m.filename).parts) > 1}
        strip_prefix = len(top_prefixes) == 1
        total = max(1, len(members))

        for idx, m in enumerate(members, 1):
            parts = Path(m.filename).parts
            rel = Path(*parts[1:]) if strip_prefix and len(parts) > 1 else Path(*parts)
            if not rel.parts or "ROM_Data" in rel.parts or "__pycache__" in rel.parts:
                continue
            # Never overwrite the running updater itself while it is executing
            if rel.name.lower() == "update.exe":
                dest = app_dir / "update.exe.new"
            else:
                dest = (app_dir / rel).resolve()
                if app_dir.resolve() not in dest.parents and dest != app_dir.resolve():
                    continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(m) as src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
            if idx % 10 == 0 or idx == total:
                log_cb(f"تم تحديث {idx} / {total} ملف...", int((idx / total) * 100))


def download_github_update(repo: str, log_cb) -> Path:
    repo = repo.strip().replace("https://github.com/", "").strip("/")
    if "/" not in repo:
        raise ValueError("صيغة المستودع غير صحيحة. استخدم: username/repo")

    tmp_dir = Path(tempfile.mkdtemp(prefix="romx_upd_"))
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    dl_url = None
    asset_name = "update.zip"

    log_cb(f"جاري التحقق من أحدث إصدار في {repo}...")
    try:
        req = urllib.request.Request(api_url, headers={"User-Agent": "ROMX-Updater"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            rel = json.loads(resp.read().decode("utf-8"))
            for asset in rel.get("assets", []):
                aname = asset.get("name", "").lower()
                if aname.endswith(".zip") or aname == "romx.exe":
                    dl_url = asset.get("browser_download_url")
                    asset_name = asset.get("name")
                    break
            if not dl_url and rel.get("zipball_url"):
                dl_url = rel["zipball_url"]
    except Exception:
        dl_url = f"https://github.com/{repo}/archive/refs/heads/main.zip"

    if not dl_url:
        dl_url = f"https://github.com/{repo}/archive/refs/heads/main.zip"

    dest = tmp_dir / asset_name
    log_cb(f"جاري تنزيل {asset_name}...")
    req = urllib.request.Request(dl_url, headers={"User-Agent": "ROMX-Updater"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        read = 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            out.write(chunk)
            read += len(chunk)
            if total > 0:
                log_cb(f"جاري التنزيل... {int(read * 100 / total)}%", int(read * 100 / total))
    return dest


class UpdaterApp:
    def __init__(self, args):
        self.args = args
        self.app_dir = Path(args.app_dir).resolve() if args.app_dir else (
            Path(sys.executable).parent.resolve() if getattr(sys, "frozen", False) else Path(__file__).parent.resolve()
        )
        self.cfg = load_config()

        self.root = tk.Tk()
        self.root.title("ROMX Studio Updater")
        self.root.geometry("460x260")
        self.root.resizable(False, False)
        self.root.configure(bg="#0b0e14")

        tk.Label(self.root, text="محدّث ROMX Studio الشامل", font=("Segoe UI", 14, "bold"), fg="#22d3ee", bg="#0b0e14").pack(pady=(16, 4))
        self.status_var = tk.StringVar(value="جاهز لتطبيق التحديث الكامل دون المساس ببياناتك")
        tk.Label(self.root, textvariable=self.status_var, font=("Segoe UI", 9), fg="#cbd5e1", bg="#0b0e14", wraplength=410).pack(pady=4)

        self.progress = ttk.Progressbar(self.root, orient="horizontal", length=390, mode="determinate")
        self.progress.pack(pady=10)

        repo_frame = tk.Frame(self.root, bg="#0b0e14")
        repo_frame.pack(pady=4)
        tk.Label(repo_frame, text="مستودع GitHub:", font=("Segoe UI", 9), fg="#94a3b8", bg="#0b0e14").pack(side="left", padx=6)
        self.repo_entry = tk.Entry(repo_frame, width=28, bg="#131823", fg="#ffffff", insertbackground="#22d3ee", relief="flat")
        self.repo_entry.insert(0, args.repo or self.cfg.get("repo", ""))
        self.repo_entry.pack(side="left", ipady=4)

        btn_frame = tk.Frame(self.root, bg="#0b0e14")
        btn_frame.pack(pady=14)
        tk.Button(btn_frame, text="تحديث من GitHub", command=self.start_github, bg="#06b6d4", fg="#020617", font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=6).pack(side="left", padx=6)
        tk.Button(btn_frame, text="اختيار ملف ZIP", command=self.pick_zip, bg="#1e293b", fg="#e2e8f0", font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=6).pack(side="left", padx=6)

        if args.zip or args.repo:
            self.root.after(250, lambda: self.run_worker(zip_path=args.zip, repo=args.repo))

    def set_status(self, msg: str, pct: int = None):
        self.root.after(0, lambda: self.status_var.set(msg))
        if pct is not None:
            self.root.after(0, lambda: self.progress.configure(value=pct))

    def pick_zip(self):
        p = filedialog.askopenfilename(title="اختر ملف التحديث ZIP", filetypes=[("ZIP archives", "*.zip")])
        if p:
            self.run_worker(zip_path=p)

    def start_github(self):
        repo = self.repo_entry.get().strip()
        if not repo:
            messagebox.showwarning("تنبيه", "أدخل اسم المستودع بصيغة username/repo")
            return
        self.cfg["repo"] = repo
        save_config(self.cfg)
        self.run_worker(repo=repo)

    def run_worker(self, zip_path=None, repo=None):
        def worker():
            try:
                if self.args.pid:
                    self.set_status("بانتظار إغلاق ROMX Studio...", 10)
                    wait_for_pid_exit(self.args.pid)

                src = Path(zip_path) if zip_path else download_github_update(repo, self.set_status)
                if src.suffix.lower() == ".exe":
                    self.set_status("جاري استبدال ROMX.exe...", 85)
                    shutil.copy2(src, self.app_dir / "ROMX.exe")
                else:
                    extract_full_update(src, self.app_dir, self.set_status)

                self.set_status("اكتمل التحديث بنجاح! جاري إعادة تشغيل ROMX Studio...", 100)
                time.sleep(0.8)
                exe = self.app_dir / "ROMX.exe"
                if exe.exists():
                    subprocess.Popen([str(exe)], cwd=str(self.app_dir))
                self.root.after(400, self.root.destroy)
            except Exception as e:
                self.set_status(f"خطأ في التحديث: {e}", 0)

        threading.Thread(target=worker, daemon=True).start()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", default="")
    parser.add_argument("--repo", default="")
    parser.add_argument("--pid", type=int, default=0)
    parser.add_argument("--app-dir", default="")
    UpdaterApp(parser.parse_args()).run()
