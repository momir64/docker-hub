// Closes the success and info messages in the corner after a while, but not while somebody is reading them.

const VISIBLE_MS = 6000;

for (const message of document.querySelectorAll(".message-corner .alert[role=status]")) {
  let timer;
  const start = () => {
    clearTimeout(timer);
    timer = setTimeout(() => window.bootstrap.Alert.getOrCreateInstance(message).close(), VISIBLE_MS);
  };
  const stop = () => clearTimeout(timer);

  message.addEventListener("mouseenter", stop);
  message.addEventListener("mouseleave", start);
  message.addEventListener("focusin", stop);
  message.addEventListener("focusout", start);
  start();
}
