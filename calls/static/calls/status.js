// Re-fetch the status panel until the call ends.
(() => {
  const live = document.getElementById("live");
  const stale = document.getElementById("stale");
  const stopAt = Date.now() + 15 * 60 * 1000;
  let failures = 0;

  const isFinal = () => live.querySelector("#status").dataset.final === "true";
  const stop = () => { stale.hidden = false; };

  const poll = async () => {
    try {
      const response = await fetch(live.dataset.url, { redirect: "error" });
      if (!response.ok) throw new Error(response.status);
      const html = (await response.text()).trim();
      // Only touch the page on a change, so screen readers aren't interrupted.
      if (html !== live.dataset.last) {
        live.innerHTML = html;
        live.dataset.last = html;
      }
      failures = 0;
    } catch {
      failures += 1;
    }
    if (isFinal()) return;
    if (failures >= 5 || Date.now() > stopAt) return stop();
    setTimeout(poll, 1500);
  };

  if (!isFinal()) setTimeout(poll, 1000);
})();
