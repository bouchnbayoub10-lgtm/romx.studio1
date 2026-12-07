let activeProjectId = null;
let isInjecting = false;

function findPromptInput() {
  return (
    document.querySelector('div.ql-editor[contenteditable="true"]') ||
    document.querySelector('rich-textarea div[contenteditable="true"]') ||
    document.querySelector('div[contenteditable="true"][role="textbox"]') ||
    document.querySelector("textarea")
  );
}

function findSendButton() {
  const direct =
    document.querySelector('button[aria-label*="Send" i]') ||
    document.querySelector('button[aria-label*="إرسال"]') ||
    document.querySelector("button.send-button");
  if (direct) return direct;
  const icon = document.querySelector('mat-icon[fonticon="send"], .send-button-icon');
  return icon ? icon.closest("button") : null;
}

async function injectAndSend(promptText) {
  if (!promptText) return false;
  for (let i = 0; i < 25; i++) {
    const box = findPromptInput();
    if (box) {
      box.focus();
      if (box.tagName === "TEXTAREA") {
        box.value = promptText;
        box.dispatchEvent(new Event("input", { bubbles: true }));
        box.dispatchEvent(new Event("change", { bubbles: true }));
      } else {
        // Reliable Quill / Angular contenteditable injection
        box.innerHTML = "";
        const ok = document.execCommand("insertText", false, promptText);
        if (!ok || !box.textContent.trim()) {
          box.textContent = promptText;
        }
        box.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: promptText }));
        box.dispatchEvent(new Event("change", { bubbles: true }));
      }

      await new Promise((r) => setTimeout(r, 650));
      const sendBtn = findSendButton();
      if (sendBtn && !sendBtn.disabled && sendBtn.getAttribute("aria-disabled") !== "true") {
        sendBtn.click();
        return true;
      }
      // Fallback: press Enter
      box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }));
      return true;
    }
    await new Promise((r) => setTimeout(r, 450));
  }
  return false;
}

async function checkPendingTask() {
  if (isInjecting) return;
  try {
    const res = await chrome.storage.local.get("pendingRomxTask");
    const task = res?.pendingRomxTask;
    if (!task) return;
    if (Date.now() - (task.ts || 0) > 90000) {
      await chrome.storage.local.remove("pendingRomxTask");
      return;
    }
    isInjecting = true;
    await chrome.storage.local.remove("pendingRomxTask");
    activeProjectId = task.projectId || null;
    await injectAndSend(task.prompt);
    addSaveReplyButton();
    isInjecting = false;
  } catch (e) {
    isInjecting = false;
  }
}

function extractLastGeminiReply() {
  const selectors = [
    "model-response .model-response-text",
    "model-response message-content",
    "model-response",
    ".model-response-text",
    "message-content",
  ];
  for (const sel of selectors) {
    const els = document.querySelectorAll(sel);
    if (els.length) {
      const txt = (els[els.length - 1]?.innerText || "").trim();
      if (txt) return txt;
    }
  }
  return "";
}

function addSaveReplyButton() {
  if (document.getElementById("romx-save-reply-btn")) return;
  const btn = document.createElement("button");
  btn.id = "romx-save-reply-btn";
  btn.textContent = "حفظ آخر رد في ROMX";
  Object.assign(btn.style, {
    position: "fixed",
    bottom: "18px",
    left: "18px",
    zIndex: "99999",
    background: "linear-gradient(135deg, #06b6d4, #7c3aed)",
    color: "#fff",
    border: "none",
    borderRadius: "999px",
    padding: "10px 18px",
    fontSize: "12px",
    fontWeight: "700",
    cursor: "pointer",
    boxShadow: "0 8px 24px rgba(0,0,0,0.4)",
  });

  btn.addEventListener("click", () => {
    const text = extractLastGeminiReply();
    if (!text) {
      alert("لم يتم العثور على رد في هذه الصفحة لحفظه.");
      return;
    }
    btn.textContent = "جاري الحفظ...";
    chrome.runtime.sendMessage(
      { type: "ROMX_SAVE_REPLY", projectId: activeProjectId, content: text },
      (resp) => {
        if (chrome.runtime.lastError || !resp?.ok) {
          btn.textContent = "تعذر الاتصال بـ ROMX";
          alert(resp?.error || "تأكد من تشغيل ROMX.exe وإعادة فتحه.");
          setTimeout(() => (btn.textContent = "حفظ آخر رد في ROMX"), 2200);
          return;
        }
        btn.textContent = `تم الحفظ (${resp.file}) ✓`;
        setTimeout(() => (btn.textContent = "حفظ آخر رد في ROMX"), 2500);
      }
    );
  });

  document.body.appendChild(btn);
}

chrome.runtime.onMessage.addListener((msg) => {
  if (msg.type === "ROMX_CHECK_PENDING") {
    checkPendingTask();
  }
});

setInterval(() => {
  chrome.runtime.sendMessage({ type: "ROMX_PING" }, () => void chrome.runtime.lastError);
  checkPendingTask();
}, 1500);

setTimeout(() => {
  addSaveReplyButton();
  checkPendingTask();
}, 1000);
