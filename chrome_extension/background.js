const API_BASES = ["http://127.0.0.1:8000", "http://localhost:8000"];

async function fetchLocal(path, options) {
  for (const base of API_BASES) {
    try {
      const res = await fetch(`${base}${path}`, options);
      if (res.ok) return res;
    } catch (e) {}
  }
  return null;
}

async function pollBridge() {
  const res = await fetchLocal("/api/bridge/poll");
  if (!res) return;
  const data = await res.json();
  if (!data.task) return;

  const task = { ...data.task, ts: Date.now() };
  // Save to storage so content.js ALWAYS picks it up even if page takes seconds to load!
  await chrome.storage.local.set({ pendingRomxTask: task });

  const { chatUrl } = task;
  const targetUrl =
    chatUrl && chatUrl.startsWith("https://gemini.google.com")
      ? chatUrl
      : "https://gemini.google.com/app";

  const tabs = await chrome.tabs.query({ url: "https://gemini.google.com/*" });
  let tab = tabs.find((t) => chatUrl && t.url && t.url.startsWith(chatUrl)) || tabs[0];

  if (tab) {
    await chrome.tabs.update(tab.id, { active: true });
    if (chatUrl && !tab.url.startsWith(chatUrl)) {
      await chrome.tabs.update(tab.id, { url: targetUrl });
    } else {
      chrome.tabs.sendMessage(tab.id, { type: "ROMX_CHECK_PENDING" }).catch(() => {});
    }
  } else {
    await chrome.tabs.create({ url: targetUrl, active: true });
  }
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "ROMX_PING") {
    pollBridge().then(() => sendResponse({ ok: true })).catch(() => sendResponse({ ok: false }));
    return true;
  }
  if (msg.type === "ROMX_SAVE_REPLY") {
    (async () => {
      const res = await fetchLocal("/api/bridge/save-reply", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          projectId: msg.projectId || null,
          content: msg.content || "",
        }),
      });
      if (!res) {
        sendResponse({ ok: false, error: "تأكد من تشغيل ROMX.exe وإعادة فتحه" });
        return;
      }
      const data = await res.json();
      sendResponse({ ok: true, file: data.file });
    })();
    return true;
  }
});

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create("romx_keepalive", { periodInMinutes: 0.5 });
  pollBridge();
});

chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create("romx_keepalive", { periodInMinutes: 0.5 });
  pollBridge();
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "romx_keepalive") pollBridge();
});

setInterval(pollBridge, 1500);
pollBridge();
