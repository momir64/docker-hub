const RESET_AFTER_MS = 2000;

async function copy(input) {
  input.select();
  if (navigator.clipboard) {
    await navigator.clipboard.writeText(input.value);
  } else if (!document.execCommand("copy")) {
    // Browsers offer the clipboard only over HTTPS and on localhost, this is the older way
    throw new Error("Copying is not allowed");
  }
}

for (const root of document.querySelectorAll(".c-copy-command")) {
  const input = root.querySelector("input");
  const button = root.querySelector("button");
  const icon = button.querySelector(".icon");
  const status = root.querySelector("[role=status]");
  let timer;

  button.hidden = false;
  button.addEventListener("click", async () => {
    try {
      await copy(input);
      icon.textContent = "check";
      status.textContent = "Copied";
    } catch {
      icon.textContent = "error";
      status.textContent = "Copying failed, the command is selected";
    }
    clearTimeout(timer);
    timer = setTimeout(() => {
      icon.textContent = "content_copy";
      status.textContent = "";
    }, RESET_AFTER_MS);
  });
}
