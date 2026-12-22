// Keep readable articles and browser-only controls available without a backend.
(() => {
  document.addEventListener("DOMContentLoaded", () => {
    const notice = document.createElement("aside");
    notice.style.cssText =
      "background:#102e38;color:white;font:14px/1.5 system-ui;padding:7px 14px;text-align:center;position:relative;z-index:10";
    const link = document.createElement("a");
    link.style.color = "#9ff";
    link.href = "https://sol.system42.one" + location.pathname;
    link.textContent = "Open the live version for server features ↗";
    notice.append("SOL archive · ", link);
    document.body.prepend(notice);
  });
  const localFetch = window.fetch.bind(window);
  window.fetch = (resource, options) => {
    const url = new URL(resource.url || resource, location.href);
    if (
      /^\/(api|push)\//.test(url.pathname) ||
      (options?.method || resource.method || "GET") !== "GET"
    )
      return Promise.reject(new Error("Available on the live SOL site"));
    return localFetch(resource, options);
  };
  document.addEventListener("DOMContentLoaded", () => {
    for (const el of document.querySelectorAll(
      'form[action] button, form[action] input[type=submit], #continuation-form button, #speech-play, #narration-play, form[action*="api"] button, #inquiry-form button, #saayn-form button',
    )) {
      el.disabled = true;
      el.title = "Available on the live SOL site";
    }
  });
})();
