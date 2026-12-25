const form = document.getElementById("print-form");
const statusEl = document.getElementById("status");
const submitBtn = document.getElementById("submit-btn");

function showStatus(message, kind) {
  statusEl.hidden = false;
  statusEl.textContent = message;
  statusEl.className = "status " + kind;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const fileInput = document.getElementById("file");
  if (!fileInput.files.length) {
    showStatus("请先选择要打印的文件。", "error");
    return;
  }

  const data = new FormData(form);
  submitBtn.disabled = true;
  showStatus("正在上传并处理，请稍候…", "ok");

  try {
    const response = await fetch("/print", {
      method: "POST",
      body: data,
    });
    let payload = {};
    try {
      payload = await response.json();
    } catch (_error) {
      throw new Error(response.status === 401 ? "登录已失效，请重新登录。" : "服务器返回了无法识别的结果");
    }
    if (response.status === 401) {
      window.location.href = "/login";
      return;
    }
    if (!response.ok || !payload.ok) {
      throw new Error(payload.error || "打印失败");
    }
    showStatus(payload.message || "已送入打印队列。", "ok");
    form.reset();
  } catch (error) {
    showStatus(error.message || "打印失败，请稍后重试。", "error");
  } finally {
    submitBtn.disabled = false;
  }
});
