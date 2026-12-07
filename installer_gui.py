import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


def resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).parent.resolve()


def create_shortcut(target_exe: Path, shortcut_path: Path, icon_path: Path, work_dir: Path):
    if not sys.platform.startswith("win"):
        return
    ps = (
        f'$s=(New-Object -COM WScript.Shell).CreateShortcut("{shortcut_path}");'
        f'$s.TargetPath="{target_exe}";'
        f'$s.WorkingDirectory="{work_dir}";'
        f'$s.IconLocation="{icon_path}";'
        f'$s.Save()'
    )
    subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps], capture_output=True)


class SetupWizard:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("تثبيت ROMX Studio")
        self.root.geometry("560x460")
        self.root.resizable(False, False)
        self.root.configure(bg="#0b0e14")

        default_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ROMX Studio"
        self.install_dir = tk.StringVar(value=str(default_dir))
        self.dev_name = tk.StringVar(value=os.environ.get("USERNAME", "Developer"))
        self.agreed_terms = tk.BooleanVar(value=False)
        self.mk_desktop = tk.BooleanVar(value=True)
        self.mk_start = tk.BooleanVar(value=True)
        self.launch_after = tk.BooleanVar(value=True)

        # Top animated banner canvas
        self.banner = tk.Canvas(self.root, width=560, height=74, bg="#131823", highlightthickness=0)
        self.banner.pack(fill="x")
        self._pulse_phase = 0
        self._animate_banner()

        self.container = tk.Frame(self.root, bg="#0b0e14", padx=28, pady=18)
        self.container.pack(fill="both", expand=True)
        self.show_step_welcome()

    def _animate_banner(self):
        if not self.banner.winfo_exists():
            return
        self.banner.delete("all")
        self._pulse_phase = (self._pulse_phase + 1) % 60
        offset = abs(30 - self._pulse_phase)
        r = 16 + offset * 0.4
        self.banner.create_oval(24 - r, 37 - r, 24 + r, 37 + r, outline="#06b6d4", width=1.5)
        self.banner.create_oval(14, 27, 34, 47, fill="#06b6d4", outline="")
        self.banner.create_text(532, 28, anchor="e", text="ROMX Studio Setup", fill="#ffffff", font=("Segoe UI", 14, "bold"))
        self.banner.create_text(532, 50, anchor="e", text="منصة تنظيم الرومات والتطبيقات والمزامنة الذكية", fill="#22d3ee", font=("Segoe UI", 9))
        self.root.after(45, self._animate_banner)

    def clear(self):
        for w in self.container.winfo_children():
            w.destroy()

    def show_step_welcome(self):
        self.clear()
        tk.Label(self.container, text="مرحباً بك في معالج تثبيت ROMX Studio", font=("Segoe UI", 14, "bold"), fg="#ffffff", bg="#0b0e14").pack(anchor="e", pady=(10, 6))
        tk.Label(
            self.container,
            text="سيقوم هذا المعالج بتثبيت البرنامج والمحدّث التلقائي (update.exe) وإضافة المتصفح على جهازك بضغطات بسيطة، مع حفظ بياناتك بأمان في مجلد Documents.",
            font=("Segoe UI", 10),
            fg="#94a3b8",
            bg="#0b0e14",
            wraplength=490,
            justify="right",
        ).pack(anchor="e", pady=10)

        nav = tk.Frame(self.container, bg="#0b0e14")
        nav.pack(side="bottom", fill="x")
        tk.Button(nav, text="التالي >", command=self.show_step_terms_dev, bg="#06b6d4", fg="#020617", font=("Segoe UI", 10, "bold"), relief="flat", padx=20, pady=7).pack(side="left")
        tk.Button(nav, text="إلغاء", command=self.root.destroy, bg="#1e293b", fg="#cbd5e1", font=("Segoe UI", 10), relief="flat", padx=16, pady=7).pack(side="right")

    def show_step_terms_dev(self):
        self.clear()

        # Pack bottom navigation FIRST so it is always visible and never clipped!
        nav = tk.Frame(self.container, bg="#0b0e14")
        nav.pack(side="bottom", fill="x", pady=(10, 0))

        next_btn = tk.Button(nav, text="التالي >", command=self.show_step_options, bg="#06b6d4", fg="#020617", font=("Segoe UI", 10, "bold"), relief="flat", padx=20, pady=7)
        next_btn.pack(side="left")
        tk.Button(nav, text="< السابق", command=self.show_step_welcome, bg="#1e293b", fg="#cbd5e1", font=("Segoe UI", 10), relief="flat", padx=16, pady=7).pack(side="right")

        tk.Label(self.container, text="بيانات المطوّر والموافقة على الشروط", font=("Segoe UI", 13, "bold"), fg="#ffffff", bg="#0b0e14").pack(anchor="e", pady=(2, 8))

        dev_row = tk.Frame(self.container, bg="#0b0e14")
        dev_row.pack(fill="x", pady=(0, 8))
        tk.Entry(dev_row, textvariable=self.dev_name, bg="#131823", fg="#22d3ee", insertbackground="#22d3ee", relief="flat", font=("Segoe UI", 10), justify="right").pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 8))
        tk.Label(dev_row, text="اسم المطوّر:", font=("Segoe UI", 10, "bold"), fg="#cbd5e1", bg="#0b0e14").pack(side="right")

        terms_box = tk.Text(self.container, height=4, bg="#131823", fg="#94a3b8", relief="flat", font=("Segoe UI", 9), wrap="word", padx=10, pady=8)
        terms_box.insert("1.0", "اتفاقية استخدام ROMX Studio:\n• تُحفظ جميع مشاريعك وملفات التوثيق (MD) والإصدارات محلياً على جهازك في Documents\\ROMX_Studio_Data.\n• يدعم البرنامج التحديث التلقائي دون المساس ببياناتك الخاصة.\n• أنت مسؤول عن الرومات والحزم التي تطوّرها وتنشرها باستخدام المنصة.")
        terms_box.configure(state="disabled")
        terms_box.pack(fill="x", pady=4)

        def toggle_next():
            agreed = self.agreed_terms.get()
            next_btn.configure(
                state="normal" if agreed else "disabled",
                bg="#06b6d4" if agreed else "#1e293b",
                fg="#020617" if agreed else "#64748b",
            )

        tk.Checkbutton(self.container, text="أوافق على الشروط والأحكام", variable=self.agreed_terms, command=toggle_next, bg="#0b0e14", fg="#34d399", selectcolor="#131823", activebackground="#0b0e14", font=("Segoe UI", 10, "bold")).pack(anchor="e", pady=6)
        toggle_next()

    def show_step_options(self):
        self.clear()
        tk.Label(self.container, text="مكان التثبيت والاختصارات", font=("Segoe UI", 13, "bold"), fg="#ffffff", bg="#0b0e14").pack(anchor="e", pady=(4, 10))

        dir_row = tk.Frame(self.container, bg="#0b0e14")
        dir_row.pack(fill="x", pady=6)
        tk.Entry(dir_row, textvariable=self.install_dir, bg="#131823", fg="#22d3ee", insertbackground="#22d3ee", relief="flat", font=("Consolas", 9)).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        tk.Button(dir_row, text="تغيير...", command=self.browse_dir, bg="#1e293b", fg="#e2e8f0", relief="flat", padx=12, pady=5).pack(side="left")

        tk.Checkbutton(self.container, text="إنشاء أيقونة اختصار على سطح المكتب (Desktop)", variable=self.mk_desktop, bg="#0b0e14", fg="#cbd5e1", selectcolor="#131823", activebackground="#0b0e14", font=("Segoe UI", 10)).pack(anchor="e", pady=(14, 4))
        tk.Checkbutton(self.container, text="إضافة إلى قائمة ابدأ (Start Menu)", variable=self.mk_start, bg="#0b0e14", fg="#cbd5e1", selectcolor="#131823", activebackground="#0b0e14", font=("Segoe UI", 10)).pack(anchor="e", pady=4)

        nav = tk.Frame(self.container, bg="#0b0e14")
        nav.pack(side="bottom", fill="x")
        tk.Button(nav, text="تثبيت الآن >", command=self.show_step_install, bg="#10b981", fg="#020617", font=("Segoe UI", 10, "bold"), relief="flat", padx=20, pady=7).pack(side="left")
        tk.Button(nav, text="< السابق", command=self.show_step_terms_dev, bg="#1e293b", fg="#cbd5e1", font=("Segoe UI", 10), relief="flat", padx=16, pady=7).pack(side="right")

    def browse_dir(self):
        chosen = filedialog.askdirectory(initialdir=self.install_dir.get())
        if chosen:
            self.install_dir.set(chosen)

    def show_step_install(self):
        self.clear()
        tk.Label(self.container, text="جاري تثبيت ROMX Studio...", font=("Segoe UI", 13, "bold"), fg="#22d3ee", bg="#0b0e14").pack(anchor="e", pady=(18, 10))
        self.prog = ttk.Progressbar(self.container, orient="horizontal", length=490, mode="determinate")
        self.prog.pack(pady=14)
        self.inst_lbl = tk.Label(self.container, text="جاري تجهيز الملفات...", font=("Segoe UI", 9), fg="#94a3b8", bg="#0b0e14")
        self.inst_lbl.pack(anchor="e")

        def do_install():
            try:
                src = resource_root()
                dst = Path(self.install_dir.get()).resolve()
                dst.mkdir(parents=True, exist_ok=True)

                # Save developer profile in Documents/ROMX_Studio_Data
                data_dir = Path.home() / "Documents" / "ROMX_Studio_Data"
                data_dir.mkdir(parents=True, exist_ok=True)
                (data_dir / "developer_profile.json").write_text(
                    json.dumps({"developer": self.dev_name.get().strip() or "Developer", "installedAt": int(time.time() * 1000)}, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

                items = [("ROMX.exe", dst / "ROMX.exe"), ("update.exe", dst / "update.exe"), ("icon.ico", dst / "icon.ico")]
                for idx, (name, target) in enumerate(items, 1):
                    s = src / name
                    if s.exists():
                        shutil.copy2(s, target)
                    self.root.after(0, lambda v=int(idx * 25): self.prog.configure(value=v))
                    time.sleep(0.15)

                ext_src = src / "chrome_extension"
                if ext_src.exists():
                    shutil.copytree(ext_src, dst / "chrome_extension", dirs_exist_ok=True)
                self.root.after(0, lambda: self.prog.configure(value=85))

                exe_path = dst / "ROMX.exe"
                ico_path = dst / "icon.ico"
                if self.mk_desktop.get():
                    desktop = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
                    create_shortcut(exe_path, desktop / "ROMX Studio.lnk", ico_path, dst)
                if self.mk_start.get():
                    start_menu = Path(os.environ.get("APPDATA", str(Path.home()))) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
                    start_menu.mkdir(parents=True, exist_ok=True)
                    create_shortcut(exe_path, start_menu / "ROMX Studio.lnk", ico_path, dst)

                self.root.after(0, lambda: self.prog.configure(value=100))
                time.sleep(0.3)
                self.root.after(0, self.show_step_finish)
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("خطأ", f"فشل التثبيت: {e}"))

        threading.Thread(target=do_install, daemon=True).start()

    def show_step_finish(self):
        self.clear()
        tk.Label(self.container, text=f"تم تثبيت ROMX Studio بنجاح ✓", font=("Segoe UI", 14, "bold"), fg="#34d399", bg="#0b0e14").pack(anchor="e", pady=(14, 6))
        tk.Label(self.container, text=f"مرحباً {self.dev_name.get()} — أصبح البرنامج جاهزاً على سطح المكتب.", font=("Segoe UI", 10), fg="#cbd5e1", bg="#0b0e14").pack(anchor="e", pady=6)
        tk.Checkbutton(self.container, text="تشغيل ROMX Studio الآن", variable=self.launch_after, bg="#0b0e14", fg="#22d3ee", selectcolor="#131823", activebackground="#0b0e14", font=("Segoe UI", 10, "bold")).pack(anchor="e", pady=16)

        nav = tk.Frame(self.container, bg="#0b0e14")
        nav.pack(side="bottom", fill="x")
        tk.Button(nav, text="إنهاء", command=self.finish_and_launch, bg="#06b6d4", fg="#020617", font=("Segoe UI", 10, "bold"), relief="flat", padx=24, pady=7).pack(side="left")

    def finish_and_launch(self):
        if self.launch_after.get():
            dst = Path(self.install_dir.get()).resolve()
            exe = dst / "ROMX.exe"
            if exe.exists():
                subprocess.Popen([str(exe)], cwd=str(dst))
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    SetupWizard().run()
