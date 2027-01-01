// Opens links marked data-dialog in a Bootstrap modal. When anything goes wrong the link opens as a page.

const MODAL = `
  <div class="modal fade" tabindex="-1" aria-labelledby="dialog-heading">
    <div class="modal-dialog modal-dialog-centered"><div class="modal-content"></div></div>
  </div>`;

async function fetchDialog(url) {
  const response = await fetch(url, { headers: { "X-Requested-With": "XMLHttpRequest" } });
  const page = new DOMParser().parseFromString(await response.text(), "text/html");
  const dialog = page.querySelector(".dialog-fragment");
  if (!response.ok || !dialog) {
    // For example the login page, when the session has expired
    throw new Error("The answer is not a dialog");
  }
  return dialog;
}

async function show(link) {
  const dialog = await fetchDialog(link.href);

  // Scripts of a fetched fragment never run by themselves
  const sources = [...dialog.querySelectorAll("script[type=module][src]")].map((script) => script.src);
  const scripts = await Promise.all(sources.map((source) => import(source)));

  for (const form of dialog.querySelectorAll("form:not([action])")) {
    form.action = link.href;
  }
  for (const cancel of dialog.querySelectorAll("[data-dialog-cancel]")) {
    cancel.dataset.bsDismiss = "modal";
  }

  const template = document.createElement("template");
  template.innerHTML = MODAL.trim();
  const modal = document.importNode(template.content.firstElementChild, true);
  modal.querySelector(".modal-content").append(dialog);
  document.body.append(modal);
  scripts.forEach((script) => script.setUp?.(modal));

  modal.addEventListener("shown.bs.modal", () => modal.querySelector("input:not([type=hidden])")?.focus());
  modal.addEventListener("hidden.bs.modal", () => {
    modal.remove();
    link.focus();
  });
  window.bootstrap.Modal.getOrCreateInstance(modal).show();
}

let loading = false;

document.addEventListener("click", async (event) => {
  const link = event.target.closest("a[data-dialog]");
  const opensElsewhere = event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey;
  if (!link || opensElsewhere || event.defaultPrevented) {
    return;
  }
  event.preventDefault();
  if (loading) {
    return;
  }
  loading = true;
  try {
    await show(link);
  } catch {
    window.location.assign(link.href);
  } finally {
    loading = false;
  }
});
