// Live preview, character count and double-click protection. The form works without it.
(() => {
  const form = document.getElementById("call-form");
  const sender = document.getElementById("id_sender_name");
  const message = document.getElementById("id_message");
  const help = document.getElementById("id_message_help");
  const opening = document.getElementById("preview-opening");
  const spoken = document.getElementById("preview-message");
  const button = form.querySelector("button[type=submit]");
  const limit = Number(message.dataset.limit);

  const update = () => {
    const name = sender.value.trim() || sender.placeholder || "[your name]";
    opening.textContent = opening.dataset.template.replace("{sender}", () => name);
    const text = message.value.trim();
    spoken.textContent = text || "Your message goes here.";
    spoken.classList.toggle("empty", !text);
    // Count characters the way the server does, not UTF-16 units.
    const left = limit - [...text].length;
    help.textContent = left >= 0 ? `${left} characters left.` : `${-left} characters too long.`;
    help.classList.toggle("over", left < 0);
  };

  form.addEventListener("input", update);
  form.addEventListener("submit", () => { button.disabled = true; });
  // Coming back with the Back button restores the page as it was left.
  window.addEventListener("pageshow", () => { button.disabled = false; update(); });
  update();
})();
