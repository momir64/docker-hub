// Shows the logo as it will look after saving. A new file and the removal exclude each other.

const page = document.querySelector(".page-organizations-settings");

if (page) {
  const preview = page.querySelector(".logo-preview");
  const file = page.querySelector("input[name=image]");
  const remove = page.querySelector("input[name=remove_image]");
  const saved = preview.firstElementChild;
  let address;

  const letter = () => {
    const avatar = document.createElement("span");
    avatar.className = "c-org-avatar";
    avatar.ariaHidden = "true";
    avatar.textContent = preview.dataset.letter;
    return avatar;
  };

  const picture = () => {
    const avatar = document.createElement("img");
    avatar.className = "c-org-avatar";
    avatar.alt = "";
    // A file that is not a picture, the server explains it after saving
    avatar.addEventListener("error", () => preview.replaceChildren(saved));
    address = URL.createObjectURL(file.files[0]);
    avatar.src = address;
    return avatar;
  };

  const show = () => {
    URL.revokeObjectURL(address);
    if (file.files.length) {
      preview.replaceChildren(picture());
    } else {
      preview.replaceChildren(remove?.checked ? letter() : saved);
    }
  };

  file.addEventListener("change", () => {
    if (remove && file.files.length) {
      remove.checked = false;
    }
    show();
  });
  remove?.addEventListener("change", () => {
    if (remove.checked) {
      file.value = "";
    }
    show();
  });
  // The browser may restore the fields after a reload
  show();
}
