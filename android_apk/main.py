"""ROMX Studio Mobile Companion (Kivy / Android APK)"""
import json
import urllib.request
from pathlib import Path
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
import webbrowser


class RomxMobileApp(App):
    def build(self):
        self.title = "ROMX Studio Mobile"
        self.cfg_path = Path(self.user_data_dir) / "romx_mobile_cfg.json"
        saved_url = "http://192.168.1.100:8000"
        if self.cfg_path.exists():
            try:
                saved_url = json.loads(self.cfg_path.read_text()).get("pc_url", saved_url)
            except Exception:
                pass

        root = BoxLayout(orientation="vertical", padding=24, spacing=16)
        root.add_widget(Label(text="ROMX Studio — جسر الهاتف والكمبيوتر", font_size="22sp", size_hint_y=None, height=60))
        self.url_input = TextInput(text=saved_url, multiline=False, font_size="18sp", size_hint_y=None, height=56)
        root.add_widget(self.url_input)
        self.status_lbl = Label(text="أدخل رابط الكمبيوتر (LAN) أو رابط البورت على الإنترنت", font_size="15sp")
        root.add_widget(self.status_lbl)

        btn_connect = Button(text="اتصال وفتح ROMX Studio", font_size="18sp", size_hint_y=None, height=64)
        btn_connect.bind(on_press=self.connect_and_open)
        root.add_widget(btn_connect)
        return root

    def connect_and_open(self, _instance):
        url = self.url_input.text.strip().rstrip("/")
        if not url.startswith("http"):
            url = "http://" + url
        try:
            with urllib.request.urlopen(f"{url}/api/sync/status", timeout=4) as r:
                data = json.loads(r.read().decode("utf-8"))
                self.cfg_path.write_text(json.dumps({"pc_url": url}))
                self.status_lbl.text = f"متصل! المشاريع: {data.get('projectsCount', 0)}"
                webbrowser.open(url)
        except Exception as exc:
            self.status_lbl.text = f"تعذر الاتصال: {exc}"


if __name__ == "__main__":
    RomxMobileApp().run()
