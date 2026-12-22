(() => {
  const params = () => new URLSearchParams(location.search);
  const requested = () =>
    ["time", "revision", "compare", "deployment"].some((k) =>
      params().has(k),
    ) || params().get("mode") === "timeline";
  const clock = document.querySelector("#clock");
  clock.tabIndex = 0;
  clock.setAttribute("role", "button");
  clock.setAttribute("aria-label", "Open SOL Continuum");
  clock.title = "Explore website history";
  clock.style.cursor = "pointer";
  clock.addEventListener("keydown", (e) => {
    if (["Enter", " "].includes(e.key)) {
      e.preventDefault();
      clock.click();
    }
  });
  const dialog = document.createElement("dialog");
  dialog.id = "continuum";
  dialog.setAttribute("aria-labelledby", "ct-title");
  dialog.innerHTML = `<style>
    #continuum{box-sizing:border-box;width:min(1140px,98vw);max-width:98vw;height:94dvh;max-height:96dvh;padding:5px;background:#ccc;border:3px outset white;color:#101522;font:14px/1.45 system-ui;overflow:auto}
    #continuum[open]{display:flex;flex-direction:column;gap:6px}
    #continuum::backdrop{background:#001828ba}
    #continuum header,#continuum .row{display:flex;gap:6px;align-items:center;flex-wrap:wrap;padding:4px}
    #continuum header{background:linear-gradient(90deg,#07176c,#156782);color:white;padding:6px 10px}
    #continuum strong{margin-right:auto}
    #continuum button,#continuum select{font:inherit;color:black;background:#eee;border:2px outset white;min-height:34px;padding:3px 8px;max-width:100%;cursor:pointer}
    #continuum input[type=range]{flex:1;min-width:120px;accent-color:#073978}
    #continuum :focus-visible{outline:3px solid #b34200}
    #continuum .views{display:flex;gap:5px;flex:auto;min-height:310px}
    #continuum iframe{min-width:0;width:100%;flex:1;border:2px inset white;background:#075858}
    #continuum small{font-size:12px}
    #continuum a{color:#062988}
    @media(max-width:680px){#continuum .views{flex-direction:column}#continuum .row{gap:4px}#continuum{font-size:13px}}
  </style>
  <header><strong id="ct-title">◷ SOL Continuum</strong> <button id="present">Return to present ×</button></header>
  <div class="row"><button id="prev" aria-label="Previous milestone">◀</button>
    <button id="play">Play</button><button id="next" aria-label="Next milestone">▶</button>
    <select id="speed" aria-label="Playback speed"><option value="5000">0.5×</option><option value="2500" selected>1×</option><option value="1250">2×</option></select>
    <input id="date" type="range" step="1" aria-label="UTC date"><output id="day"></output></div>
  <div class="row"><select id="rev" aria-label="Source revision"></select>
    <select id="deploy" aria-label="Deployment record"><option value="">Deployments</option></select>
    <select id="doc" aria-label="Follow document"><option value="desktop">Desktop</option><option value="article">David GPT-2 · text</option></select>
    <select id="other" aria-label="Compare with"><option value="">Compare with…</option></select>
    <a id="share">Permalink</a></div>
  <div role="status" id="period"></div>
  <div class="views"><iframe title="Selected historical preview" sandbox></iframe><iframe title="Comparison preview" sandbox hidden></iframe></div>
  <small>Recorded Git sources · Reconstructed previews. Dates use the latest retained source by end of day UTC. Gaps are unobserved. Deployment records do not certify a successful release. Historical scripts are disabled. Speculative mode is unavailable.</small>`;
  document.body.append(dialog);
  const $ = (id) => dialog.querySelector("#" + id);
  const frames = dialog.querySelectorAll("iframe");
  let rows,
    deployments,
    i = 0,
    timer,
    generation = 0,
    loading;
  const day = (d) => Math.floor(Date.parse(d) / 86400000);
  const iso = (d) => new Date(d * 86400000).toISOString().slice(0, 10);
  const label = (r) =>
    r.date.slice(0, 16).replace("T", " ") + " • " + r.revision.slice(0, 7);
  const read = async (path) => {
    const r = await fetch("/continuum/" + path + ".json");
    if (!r.ok) throw Error("Source unavailable");
    return r.json();
  };
  const escape = (s) =>
    String(s).replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
  async function preview(row, doc) {
    const data = row[doc] && (await read("objects/" + row[doc]));
    const previous = rows[rows.indexOf(row) - 1];
    const prior =
      doc === "desktop" && previous
        ? await read("objects/" + previous.desktop)
        : null;
    const priorNames = new Set(prior?.icons.map((icon) => icon[0]));
    let body = "<p>No retained source for this document at this revision.</p>";
    if (data && doc === "article")
      body = "<article>" + escape(data) + "</article>";
    else if (data)
      body =
        "<h2>" +
        escape(data.title) +
        "</h2>" +
        escape(data.text) +
        "<main>" +
        data.icons
          .map(
            ([name, img]) =>
              "<div>" +
              (prior && !priorNames.has(name) ? "<small>+ NEW</small>" : "") +
              (img ? '<img alt="" src="' + escape(img) + '">' : "<b>▣</b>") +
              escape(name) +
              "</div>",
          )
          .join("") +
        "</main>";
    return `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
      <style>body{margin:0;background:#007878;color:white;font:14px Arial}header{position:sticky;top:0;background:#000078;padding:9px;font-weight:bold}h2,p{margin:12px;font-size:15px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(90px,1fr));gap:15px 3px;padding:8px}small{display:block;color:#fff980}div{text-align:center;text-shadow:1px 1px #003}img,b{display:block;width:42px;height:42px;margin:4px auto;font-size:38px;color:#ffea98}article{background:#fffef5;color:#122;padding:5%;white-space:pre-wrap;overflow-wrap:anywhere;font:17px/1.6 Georgia}</style>
      <header>${label(row)} UTC · Reconstruction</header>${body}`;
  }
  function stop() {
    clearInterval(timer);
    timer = null;
    $("play").textContent = "Play";
  }
  async function render(message = "", initial = false) {
    const token = ++generation,
      row = rows[i],
      other = $("other").value,
      doc = $("doc").value;
    if (doc !== "desktop") $("deploy").value = "";
    $("rev").value = i;
    $("day").textContent = iso(+$("date").value);
    $("date").setAttribute("aria-valuetext", $("day").textContent);
    $("period").textContent =
      message + " Recorded source " + label(row) + " UTC";
    const url = new URL(location.href);
    for (const k of [
      "mode",
      "revision",
      "deployment",
      "time",
      "compare",
      "document",
    ])
      url.searchParams.delete(k);
    if (other !== "")
      url.searchParams.set(
        "compare",
        row.revision + "," + rows[other].revision,
      );
    else if ($("deploy").value)
      url.searchParams.set("deployment", $("deploy").value);
    else url.searchParams.set("revision", row.revision);
    if (doc === "article") url.searchParams.set("document", doc);
    if (initial && params().has("time") && !params().has("compare")) {
      url.searchParams.delete("revision");
      url.searchParams.set("time", params().get("time"));
      $("day").textContent = params().get("time");
    }
    $("share").href = url;
    if (!initial) history.replaceState(null, "", url);
    frames[1].hidden = other === "";
    try {
      const result = await Promise.all(
        [row, ...(other === "" ? [] : [rows[other]])].map((r) =>
          preview(r, doc),
        ),
      );
      if (token === generation)
        result.forEach((v, n) => (frames[n].srcdoc = v));
    } catch {
      if (token === generation) {
        stop();
        frames.forEach((f) => (f.srcdoc = ""));
        $("period").textContent = "Preview unavailable";
      }
    }
  }
  function resolve(value) {
    if (
      /^\d{4}-\d\d-\d\d$/.test(value) &&
      Number.isFinite(day(value)) &&
      iso(day(value)) === value
    )
      return rows.findLastIndex((r) => day(r.date) <= day(value));
    if (!/^[a-f0-9]{7,40}$/.test(value)) return -1;
    const matches = rows.filter((r) => r.revision.startsWith(value));
    return matches.length === 1 ? rows.indexOf(matches[0]) : -1;
  }
  function choose(n, message = "", initial = false) {
    if (n < 0 || n >= rows.length) {
      ++generation;
      stop();
      frames.forEach((f) => (f.srcdoc = ""));
      $("period").textContent = "No retained preview for this selection.";
      $("share").removeAttribute("href");
      $("rev").selectedIndex = -1;
      return;
    }
    i = n;
    $("date").value = day(rows[i].date);
    render(message, initial);
  }
  function move(n) {
    $("deploy").value = "";
    choose((n + rows.length) % rows.length);
  }
  function deployment(initial = false) {
    const d = deployments.find((r) => r.id === $("deploy").value);
    if (!d) {
      choose(-1);
      return;
    }
    $("doc").value = "desktop";
    $("other").value = "";
    choose(
      resolve(d.preview || d.revision),
      "Deployment " + d.id + " · " + d.date + " · matching desktop.",
      initial,
    );
  }
  async function init() {
    [rows, deployments] = await Promise.all(
      ["timeline", "deployments"].map((k) => read("catalog/" + k)),
    );
    rows.forEach((r, n) =>
      ["rev", "other"].forEach((k) => $(k).add(new Option(label(r), n))),
    );
    deployments.forEach((d) =>
      $("deploy").add(
        new Option(
          d.date.slice(0, 10) +
            " #" +
            d.id +
            (d.preview ? "" : " · record only"),
          d.id,
        ),
      ),
    );
    $("date").min = day(rows[0].date);
    $("date").max = day(rows.at(-1).date);
  }
  async function open() {
    if (!dialog.open) dialog.showModal();
    try {
      await (loading ||= init());
    } catch {
      loading = null;
      $("period").textContent = "Catalog unavailable";
      return;
    }
    const p = params(),
      [a, b] = (p.get("compare") || "").split(",");
    $("doc").value = p.get("document") === "article" ? "article" : "desktop";
    $("other").value = b ? resolve(b) : "";
    $("deploy").value = p.get("deployment") || "";
    if (p.has("deployment")) return deployment(true);
    const key = a || p.get("revision") || p.get("time");
    choose(
      p.has("compare") && (!b || resolve(b) < 0)
        ? -1
        : key
          ? resolve(key)
          : rows.length - 1,
      key ? "Selection " + key + " ·" : "",
      true,
    );
  }
  $("prev").onclick = () => move(i - 1);
  $("next").onclick = () => move(i + 1);
  $("rev").onchange = () => move(+$("rev").value);
  $("deploy").onchange = () => deployment();
  $("other").onchange = $("doc").onchange = () => render();
  $("date").oninput = () => {
    stop();
    $("deploy").value = "";
    i = resolve(iso(+$("date").value));
    render();
  };
  $("play").onclick = () => {
    if (timer) return stop();
    $("play").textContent = "Pause";
    move(i + 1);
    timer = setInterval(() => move(i + 1), +$("speed").value);
  };
  $("speed").onchange = () => {
    if (timer) {
      stop();
      $("play").click();
    }
  };
  $("present").onclick = () => dialog.close();
  dialog.onclose = () => {
    stop();
    const u = new URL(location.href);
    for (const k of [
      "time",
      "compare",
      "deployment",
      "mode",
      "revision",
      "document",
    ])
      u.searchParams.delete(k);
    history.replaceState(null, "", u);
    clock.focus();
  };
  clock.onclick = () => {
    const u = new URL(location.href);
    u.searchParams.set("mode", "timeline");
    history.pushState(null, "", u);
    open();
  };
  window.addEventListener("popstate", () =>
    requested() ? open() : dialog.close(),
  );
  if (requested()) open();
})();
