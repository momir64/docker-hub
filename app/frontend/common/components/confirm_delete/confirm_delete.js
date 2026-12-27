// The button is disabled only here, so the form also works without JavaScript: the server checks the name again.
export function setUpConfirmDelete(container) {
  for (const form of container.querySelectorAll(".c-confirm-delete[data-confirm-name]")) {
    const input = form.querySelector("[name=confirm_name]");
    const button = form.querySelector("[type=submit]");
    const update = () => {
      button.disabled = input.value !== form.dataset.confirmName;
    };
    input.addEventListener("input", update);
    update();
  }
}

setUpConfirmDelete(document);
