const mailPosition = new Map();
"use strict";
const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text) node.textContent = text;
  return node;
};
const svg = (tag, attrs) => {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
};
const paths = {
  mail: "M3 5h18v14H3z M3 6l9 7 9-7",
  bolt: "M14 2 4 14h7l-1 8 10-12h-7z",
  add: "M12 5v14M5 12h14",
  close: "m6 6 12 12M6 18 18 6",
  trash: "M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
  settings: "M3 7h10m4 0h4M3 17h4m4 0h10M13 4v6h4V4zM7 14v6h4v-6z",
  key: "M14 14a6 6 0 1 0-4-4l-8 8v4h4v-3h3v-2zM16 7h.2",
  menu: "M3 6h18M3 12h18M3 18h18",
  arrow: "M4 12h16m-7-7 7 7-7 7",
  corner: "M5 19 19 5M6 5h13v13",
  chat: "M4 4h16v13H9l-5 4zM8 9h8M8 13h5",
  globe: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M3 12h18M12 3q-8 9 0 18 8-9 0-18",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l4 2",
  mic: "M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v4",
  phone: "M7 2h10q2 0 2 2v16q0 2-2 2H7q-2 0-2-2V4q0-2 2-2M11 18h2",
  windows: "M3 4h18v13H3zM12 17v4m-5 0h10",
  remote: "m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10",
  check: "m4 12 5 5L20 6",
};
function icon(name) {
  const node = svg("svg", {
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    "stroke-width": 1.65,
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "aria-hidden": true,
  });
  node.append(svg("path", { d: paths[name] }));
  return node;
}
document
  .querySelectorAll("[data-icon]")
  .forEach((n) => n.append(icon(n.dataset.icon)));
function button(cls, text, handler) {
  const b = el("button", cls, text);
  b.type = "button";
  b.onclick = handler;
  return b;
}
function tool(name, title, handler) {
  const b = button("icon", null, handler);
  b.title = title;
  b.setAttribute("aria-label", title);
  b.append(icon(name));
  return b;
}
for (let i = 0; i < 40; i++) {
  const angle = (i * Math.PI) / 20;
  $("orb").append(
    svg("ellipse", {
      rx: 113 + 25 * Math.cos(angle),
      ry: 45 + 11 * Math.sin(angle),
      transform: "rotate(" + 19 * Math.sin(angle) + ")",
      fill: "none",
      stroke: "#72f5e2",
      "stroke-width": 0.8,
      opacity: 0.34 + 0.26 * Math.cos(angle),
    }),
  );
}
for (const [d, fill] of [
  ["M0 -25 14 0 0 25 -14 0Z", "#f6ae39"],
  ["M0 -25 14 0H-14Z", "#ffdf85"],
  ["M0 -25V0H-14Z", "#fff4c8"],
  ["M0 0H14L0 25Z", "#d57f1d"],
]) {
  $("orb").append(svg("path", { d, fill }));
}
const hash = location.hash.slice(1);
if (hash) {
  sessionStorage.setItem("vision", hash);
  history.replaceState(null, "", "/");
}
const token = sessionStorage.getItem("vision");
let state,
  mode = "auto",
  selected = null,
  timer,
  loading = 0,
  snapshot = "",
  previousTicket;
const modes = {
  auto: [
    "Auto",
    "bolt",
    "",
    "Simple opens run locally. Multi-step Chrome tasks share page text and controls with your model.",
  ],
  ask: [
    "Ask",
    "chat",
    "",
    "Your prompt goes to eligible providers. Task history stays on this device.",
  ],
  browser: [
    "Browser",
    "globe",
    "Public page · https://…",
    "Use the system setting for an isolated browser. With a Chrome profile, tasks can share the page text and controls with your model.",
  ],
  windows: [
    "Windows",
    "windows",
    "Desktop or one window title · Calculator",
    "Desktop shares window titles and selected app text. For visual clicks, enter Screen: followed by one window title. Screenshots go to your image model.",
  ],
  vm: [
    "NOCA VM",
    "remote",
    "",
    "Run on the live desktop or start a fresh guest for one task. AI tasks share screenshots with eligible models.",
  ],
  noca: [
    "External VM",
    "remote",
    "Linked Lite sandbox name",
    "Shares desktop screenshots with eligible providers. Review every input before it runs.",
  ],
  watch: [
    "Watch",
    "clock",
    "Public page · https://…",
    "Reads page text on a schedule. No clicks or metered routes. Keep VISION running.",
  ],
};
const samples = {
  mail: ["", "Open my email"],
  files: ["", "Open Downloads"],
  ask: [
    "",
    "Turn a weekend open-source launch into a five-step checklist with a clear owner for each step.",
  ],
  browser: [
    "https://example.com/",
    "Read this page and explain what the domain is reserved for.",
  ],
  watch: [
    "https://www.python.org/downloads/",
    "Report the latest stable Python release. Flag a version change since the last check.",
  ],
};
const finished = (job) => ["done", "stopped", "failed"].includes(job.state);
function notice(text, sticky = false) {
  clearTimeout(timer);
  $("toast").textContent = text;
  $("toast").hidden = false;
  if (!sticky) timer = setTimeout(() => ($("toast").hidden = true), 5200);
}
async function api(path, method = "GET", body) {
  const response = await fetch("/api/" + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + token,
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const value = await response.json();
  if (!response.ok) throw Error(value.error || "Could not complete request.");
  return value;
}
function setMode(next) {
  mode = next;
  for (const b of $("modes").children)
    b.setAttribute("aria-pressed", b.dataset.mode === mode);
  $("targetRow").hidden = ["auto", "ask", "vm"].includes(mode);
  $("profile").hidden =
    !desktopOptions?.profiles ||
    !Object.keys(desktopOptions.profiles).length ||
    !["auto", "browser", "windows"].includes(mode);
  $("mailbox").hidden = !["auto", "windows"].includes(mode);
  $("approval").hidden = ["watch", "ask", "noca"].includes(mode);
  $("prompt").placeholder =
    mode === "auto"
      ? "Try “Open my unread emails” or paste a link…"
      : "Describe a task…";
  application();
  $("target").required = !$("targetRow").hidden;
  $("target").placeholder = modes[mode][2];
  $("target").value = mode === "windows" ? "Desktop" : "";
  $("setupVM").hidden = mode !== "noca";
  renderGuest();
  $("frequency").hidden = mode !== "watch";
  $("hint").textContent =
    mode === "vm" && state && !state.vm
      ? "Use the full Windows installer for the bundled desktop. Choose External VM to use an existing NOCA sandbox."
      : modes[mode][3] + reviewHint();
  $("paid").value = "0";
  $("paid").disabled =
    mode === "watch" || !state?.providers.some((p) => p.metered);
  $("run").disabled = mode === "windows" && state && !state.windows;
}
$("setupVM").onclick = async () => {
  if (!state.windows)
    return notice("Run vision --setup-noca in a terminal on the desktop host.");
  if (
    !confirm(
      "Open the NOCA setup wizard in Ubuntu on WSL2? It will ask before installing tools or linking a desktop.",
    )
  )
    return;
  try {
    await api("noca/setup", "POST");
    notice("Complete setup in Ubuntu, then enter your Lite sandbox name here.");
  } catch (e) {
    notice(e.message);
  }
};
for (const [id, [label, symbol]] of Object.entries(modes)) {
  const b = button("", label, () => setMode(id));
  b.prepend(icon(symbol));
  b.dataset.mode = id;
  $("modes").append(b);
}
document.querySelectorAll("[data-example]").forEach(
  (b) =>
    (b.onclick = () => {
      const id = b.dataset.example;
      setMode(id === "mail" || id === "files" ? "auto" : id);
      [$("target").value, $("prompt").value] = samples[id];
      $("prompt").focus();
    }),
);
function sidebar(open) {
  $("sidebar").classList.toggle("open", open);
  $("shade").hidden = !open;
}
$("menu").onclick = () => sidebar(true);
$("shade").onclick = () => sidebar(false);
function select(id) {
  sidebar(false);
  selected = id;
  snapshot = "";
  previousTicket = null;
  render();
  window.scrollTo(0, 0);
}
$("new").onclick = () => {
  select(null);
  setMode("auto");
  $("prompt").value = "";
  $("prompt").focus();
};
$("create").onsubmit = async (e) => {
  e.preventDefault();
  if (!state.providers.length && (!state.desktop || !["auto","windows","browser"].includes(mode))) {
    openSettings();
    return;
  }
  if (
    !["auto", "windows", "browser"].includes(mode) &&
    (!$("paid").value ||
      ($("paid").value === "0" && state.providers.every((p) => p.metered)))
  ) {
    notice(
      "Only metered providers are connected. Choose a paid request limit or add a free-tier account.",
    );
    return;
  }
  $("run").disabled = true;
  try {
    const speak = $("speak").checked;
    const task = await api("tasks", "POST", {
      approval: $("approval").value,
      session: mode==="vm" ? state.live?.session || "" : "",
      profile: $("profile").hidden ? "" : $("profile").value,
      mailbox: $("mailbox").value,
      speak,
      ...(!$("application").hidden && $("application").open
        ? {
            contact: {
              first: $("given").value,
              last: $("family").value,
              email: $("email").value,
              phone: $("telephone").value,
              linkedin: $("linkedin").value,
            },
            resume: $("resume").value,
          }
        : {}),
      prompt: $("prompt").value,
      mode,
      target: $("target").value,
      paid_limit: Number($("paid").value),
      interval: Number($("frequency").value),
    });
    selected = task.id;
    if (speak && !state.desktop) waitingSpeech.add(task.id);
    for (const key of [
      "given",
      "family",
      "email",
      "telephone",
      "linkedin",
      "resume",
    ])
      $(key).value = "";
    $("application").open = false;
    $("prompt").value = "";
    setMode("auto");
    await refresh();
  } catch (err) {
    notice(err.message);
  } finally {
    $("run").disabled = false;
  }
};
$("prompt").onkeydown = (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && !$("run").disabled)
    $("create").requestSubmit();
};
let desktopOptions;
const waitingSpeech = new Set();
function reviewHint() {
  if (["ask", "noca", "watch"].includes(mode)) return "";
  if ($("approval").value === "quiet") return " Routine actions run automatically. VISION stops before an action that needs review.";
  if ($("approval").value === "step") return " Review each input.";
  if (mode === "vm") return " Run approves this VM task.";
  return " Run approves routine steps. VISION pauses for sensitive or unclear actions.";
}
$("approval").onchange = () => {
  $("hint").textContent = modes[mode][3] + reviewHint();
};
function application() {
  const show =
    state?.windows &&
    ["browser", "auto", "windows"].includes(mode) &&
    /(?:greenhouse\.io|jobs\.(?:eu\.)?lever\.co|jobs\.ashbyhq\.com)/i.test($("prompt").value + " " + $("target").value);
  $("application").hidden = !show;
  $("mailWarning").hidden = !["auto","browser","windows"].includes(mode) || !/\bread\b.*\b(?:emails?|inbox|gmail|mail|unread)\b/i.test($("prompt").value);
  for (const input of $("fields").children) input.disabled = !show;
}
$("prompt").addEventListener("input", application);
$("target").addEventListener("input", application);
async function initializeDesktop() {
  desktopOptions = await api("desktop");
  for (const [key, name] of Object.entries(desktopOptions.profiles))
    $("profile").add(new Option("Chrome · " + name + " (" + key + ")", key));
  for (const item of desktopOptions.resumes)
    $("resume").add(new Option(item, item));
  if (
    desktopOptions.profile &&
    !Object.hasOwn(desktopOptions.profiles, desktopOptions.profile)
  ) {
    $("profile").add(new Option("Unavailable profile", desktopOptions.profile));
    notice(
      "Your saved Chrome profile is unavailable. Select a different profile.",
    );
  }
  $("showStatus").checked=desktopOptions.show_status!==false;
  $("continuous").checked = !!desktopOptions.continuous;
  if(desktopOptions.device) $("inputDevice").add(new Option(desktopOptions.device,desktopOptions.device,true,true));
  $("profile").value = desktopOptions.profile || "";
  $("mailbox").value = desktopOptions.mailbox || "gmail";
  $("profile").hidden =
    !Object.keys(desktopOptions.profiles).length ||
    !["windows", "auto", "browser"].includes(mode);
  $("speak").checked = state.desktop && desktopOptions.speak;
  $("speakLabel").hidden = !state.desktop && !window.speechSynthesis;
  $("dictate").hidden = !state.desktop && !SpeechRecognition;
  $("dictate").title = state.desktop
    ? "Listen once with Windows and run the command"
    : "Listen once and run. Your browser may process audio online.";
  if (state.desktop) {
    $("voiceStatus").textContent =
      "Speak or type a command. VISION can answer out loud.";
  }
}
$("startApplication").onclick=()=>api("application","POST").catch(e=>notice(e.message));
$("soundSettings").onclick = async () => {
  $("audioPanel").showModal();
  const {devices} = await api("audio?devices=true");
  const chosen = $("inputDevice").value;
  $("inputDevice").replaceChildren(new Option("Windows default",""));
  for (const name of new Set([...devices,chosen])) if(name) $("inputDevice").add(new Option(name,name));
  $("inputDevice").value = chosen;
};
let testingMic=false;
$("checkMic").onclick=async()=>{
  try {
    await api("audio/check?stop="+testingMic,"POST");
  }catch(e){$("checkState").textContent=e.message;}
};
$("audioPanel").onclose=()=>{if(testingMic)api("audio/check?stop=true","POST").catch(()=>{});};
$("closeSound").onclick=()=>$("audioPanel").close();
$("testVoice").onclick=()=>api("audio/test","POST").catch(e=>notice(e.message));
setInterval(async()=>{
  if(!$("audioPanel").open) return;
  try {
    const {level,heard,check}=await api("audio");
    testingMic=["wake","reply","follow"].includes(check?.phase);
    $("checkMic").textContent=testingMic?"Stop check":"Test Hey Vision";
    $("testVoice").disabled=testingMic;
    $("inputDevice").disabled=testingMic;
    if(check?.message)$("checkState").textContent=check.message+(check.rate?" · "+check.rate+" Hz · "+check.blocks+" blocks · "+check.overflows+" overflows":"");
    $("level").value=level;
    $("heard").textContent=state.handsfree==="off"?"Turn on Hey Vision to test your microphone.":state.voice_error || (heard?"Last heard · "+heard:"Say “Hey Vision” and watch the meter.");
  }catch{}
},300);
for (const key of ["profile", "mailbox", "speak","offline","inputDevice","continuous","showStatus"])
  $(key).onchange = async () => {
    if (state.desktop)
      try {
        await api("preferences", "PUT", {
          profile: $("profile").value,
          mailbox: $("mailbox").value,
          speak: $("speak").checked,
          offline: $("offline").checked,
          device: $("inputDevice").value,
          continuous: $("continuous").checked,
          show_status:$("showStatus").checked,
        });
        await refresh();
      } catch (e) {
        $("offline").checked = !!state.offline;
        notice(e.message);
      }
  };
$("handsfree").onclick = async () => {
  const enabled = state.handsfree === "off";
  $("handsfree").disabled=true;
  try {
    await api("handsfree?enabled="+enabled,"POST");
    await refresh();
  } catch(e) { notice(e.message); }
  finally { $("handsfree").disabled=false; }
};
$("pauseSpeech").onclick = async () => {
  await api("playback?action="+(state.paused?"resume":"pause"),"POST");
  await refresh();
};
const SpeechRecognition =
  window.SpeechRecognition || window.webkitSpeechRecognition;
function recognized(text) {
  if (!text) return;
  const empty = !$("prompt").value.trim();
  $("prompt").value += (empty ? "" : " ") + text;
  application();
  if (empty && mode === "auto") {
    $("speak").checked = true;
    $("create").requestSubmit();
  }
}
$("mute").onclick = async () => {
  window.speechSynthesis?.cancel();
  if (state.desktop) await api("silence", "POST");
  $("mute").hidden = true;
};
$("dictate").onclick = async () => {
  if ($("dictate").classList.contains("active")) return;
  $("dictate").classList.add("active");
  const original = $("voiceStatus").textContent;
  $("voiceStatus").textContent = state.desktop
    ? "Listening… Say one command after the tone."
    : "Listening… Your browser may process audio online.";
  const finish = () => {
    $("dictate").classList.remove("active");
    $("voiceStatus").textContent = original;
  };
  if (state.desktop) {
    try {
      const r = await api("listen", "POST");
      recognized(r.text);
    } catch (e) {
      notice(e.message);
    } finally {
      finish();
    }
    return;
  }
  const rec = new SpeechRecognition();
  rec.lang = navigator.language;
  rec.onresult = (e) => recognized(e.results[0][0].transcript);
  rec.onerror = () =>
    notice(
      "Speech unavailable. Check microphone access or use the Windows shortcut.",
    );
  rec.onend = finish;
  try {
    rec.start();
  } catch {
    finish();
  }
};
function openSettings() {
  if (!state) return;
  sidebar(false);
  $("formError").textContent = "";
  $("entries").replaceChildren();
  $("ollama").value =
    state.providers.find((p) => p.id === "ollama")?.model || "";
  $("remember").disabled = !state.can_save;
  $("remember").checked = state.saved;
  $("storage").textContent = state.can_save
    ? "Leave this off to forget keys when VISION exits."
    : "No unlocked system keychain found. Keys stay in memory until exit.";
  $("forget").hidden = !state.providers.length;
  $("dismiss").hidden = !state.providers.length && !state.desktop;
  $("skipSetup").hidden = !state.desktop || !!state.providers.length;
  for (const [id, s] of Object.entries(state.services)) {
    const current = state.providers.find((p) => p.id === id);
    const line = el("div", "entry"),
      head = el("div", "row"),
      label = el("label", "", s.title);
    label.htmlFor = "key-" + id;
    label.append(el("span", "badge", s.paid ? "Metered" : "Check free tier"));
    const a = el("a", "", id === "gemini" ? "Google AI Studio ↗" : "Get key ↗");
    a.hidden = !s.console;
    a.href = s.console;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    head.append(label, a);
    const input = el("input");
    input.id = "key-" + id;
    input.type = "password";
    input.autocomplete = "new-password";
    input.placeholder = current
      ? "Key connected · leave blank to keep"
      : "Paste API key";
    input.maxLength = 1024;
    const controls = el("div", "flex");
    controls.append(input);
    const advanced = el("div", "advanced");
    advanced.hidden = id !== "custom" || !current;
    if (id === "custom") {
      const url = el("input");
      url.type = "url";
      url.placeholder = "https://api.example.com/v1";
      url.id = "custom-url";
      url.value = current?.endpoint || "";
      const title = el("label", "", "Base URL");
      title.htmlFor = url.id;
      advanced.append(title, url);
    }
    const model = el("input");
    model.type = "text";
    if (id === "custom") model.placeholder = "OpenAI-compatible model ID";
    model.value = current?.model || s.model;
    model.id = "model-" + id;
    model.setAttribute("aria-label", s.title + " model ID");
    const modelLabel = el("label", "", "Model ID");
    modelLabel.htmlFor = model.id;
    advanced.append(modelLabel, model);
    const meter = el("input");
    meter.type = "checkbox";
    meter.checked = s.paid || (current?.metered ?? id === "custom");
    meter.disabled = s.paid;
    meter.id = "paid-" + id;
    const meterLabel = el("label", "billing", "Metered");
    meterLabel.prepend(meter);
    if (!s.paid) {
      label.querySelector(".badge").remove();
      head.insertBefore(meterLabel, a);
    }
    const toggle = tool("settings", s.title + " model and billing", () => {
      advanced.hidden = !advanced.hidden;
      toggle.setAttribute("aria-expanded", !advanced.hidden);
    });
    controls.append(toggle);
    if (id === "custom") {
      input.onfocus = () => {
        advanced.hidden = false;
        toggle.setAttribute("aria-expanded", "true");
      };
      input.oninput = input.onfocus;
      advanced.append(
        el(
          "small",
          "",
          "Use a dedicated key. This endpoint can receive task text and screenshots.",
        ),
      );
    }
    if (current)
      controls.append(
        tool("close", "Remove " + s.title, () => {
          line.remove();
        }),
      );
    line.append(head, controls, advanced);
    $("entries").append(line);
  }
  $("setup").showModal();
  $("key-gemini").focus();
}
$("setup").oncancel = (e) => {
  if (!state.providers.length && !state.desktop) e.preventDefault();
};
$("setup").onclose = () => {
  if (!$("setup").open) $("entries").replaceChildren();
};
let setupSkipped = false;
$("skipSetup").onclick = $("dismiss").onclick = () => {setupSkipped=true; $("setup").close();};
$("manage").onclick = $("settings").onclick = openSettings;
$("keys").onsubmit = async (e) => {
  e.preventDefault();
  const providers = {};
  for (const id of Object.keys(state.services)) {
    const input = $("key-" + id);
    if (!input) continue;
    const key = input.value.trim();
    if (key || state.providers.some((p) => p.id === id))
      providers[id] = {
        key: key || null,
        endpoint: id === "custom" ? $("custom-url").value.trim() : "",
        model: $("model-" + id).value.trim(),
        metered: $("paid-" + id)?.checked ?? true,
      };
  }
  if (!Object.keys(providers).length && !$("ollama").value.trim()) {
    $("formError").textContent = "Enter at least one key or an installed Ollama model.";
    return;
  }
  $("save").disabled = true;
  try {
    await api("providers", "PUT", {
      providers,
      ollama: $("ollama").value.trim(),
      remember: $("remember").checked,
    });
    $("setup").close();
    await refresh();
    $("paid").value = "0";
    notice("Providers saved. Keys are checked on first use.");
  } catch (err) {
    $("formError").textContent = err.message;
  } finally {
    $("save").disabled = false;
  }
};
$("forget").onclick = async () => {
  if (!confirm("Remove all VISION keys from memory and the system keychain?"))
    return;
  try {
    await api("providers", "DELETE");
    $("setup").close();
    await refresh();
  } catch (err) {
    $("formError").textContent = err.message;
  }
};
$("clear").onclick = async () => {
  if (!confirm("Delete local task history? This cannot be undone.")) return;
  try {
    await api("history", "DELETE");
    selected = null;
    await refresh();
  } catch (err) {
    notice(err.message);
  }
};
const statuses = {
  approval: "Needs approval",
  done: "Completed",
  running: "Running",
  failed: "Failed",
  queued: "Queued",
  waiting: "Waiting for quota",
  stopped: "Stopped",
  scheduled: "Watching",
};
const stamp = (t) =>
  new Date(t * 1000).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
const countdown = (t) => {
  const secs = Math.max(0, Math.ceil(t - Date.now() / 1000));
  return secs > 3600
    ? Math.ceil(secs / 3600) + "h"
    : secs > 60
      ? Math.ceil(secs / 60) + "m"
      : secs + "s";
};
async function action(path) {
  try {
    await api("tasks/" + selected + "/" + path, "POST");
    await refresh();
  } catch (err) {
    notice(err.message);
  }
}
function renderDetail(job) {
  const detail = $("detail");
  const top = el("div", "row"),
    label = el(
      "div",
      "eyebrow",
      (job.source === "Android" ? "Android / " : "") +
        modes[job.mode][0] +
        " / " +
        statuses[job.state],
    );
  label.prepend(el("i", job.state));
  top.append(label);
  if (!finished(job))
    top.append(button("outline danger", "Stop task", () => action("stop")));
  else
    top.append(
      button("outline", "Use prompt", () => {
        select(null);
        setMode(
          job.mode === "auto" &&
            job.original_link &&
            !job.prompt.includes("https://")
            ? "browser"
            : job.mode,
        );
        $("prompt").value =
          job.original_link && job.target && job.prompt.includes(job.target)
            ? job.prompt.replace(job.target, job.original_link)
            : job.prompt;
        $("target").value = job.original_link || job.target;
        if (job.profile) $("profile").value = job.profile;
        application();
      }),
    );
  detail.replaceChildren(
    top,
    el(
      "h1",
      "",
      job.prompt.length > 180 ? job.prompt.slice(0, 170) + "…" : job.prompt,
    ),
  );
  if (job.prompt.length > 180) {
    const more = el("details", "full-command");
    more.append(el("summary", "", "Full command"), el("p", "", job.prompt));
    detail.append(more);
  }
  if (!finished(job) && !job.approval)
    detail.append(el("p", "progress", job.events.at(-1).text));
  if (job.target) detail.append(el("div", "target", job.target));
  if (job.wake)
    detail.append(el("p", "", "Scheduled in " + countdown(job.wake)));
  if (job.approval) {
    const { ticket, description, image, handoff } = job.approval;
    const box = el("div", "card approval");
    box.append(
      el("h3", "", handoff?"Your turn in Chrome":"Review the next action"),
      el("div", "answer", description),
    );
    if (image) {
      const img = el("img");
      img.alt = "Target before this action";
      box.append(img);
      if (previousTicket?.ticket === ticket) img.src = previousTicket.src;
      else
        api("tasks/" + job.id + "/view")
          .then((v) => {
            if (v.image) {
              img.src = v.image;
              previousTicket = { ticket, src: v.image };
            }
          })
          .catch(() => notice("Could not load the desktop image."));
    }
    const controls = el("div", "flex");
    if (
      !handoff && job.approval_mode !== "task" &&
      ["vm", "browser", "windows"].includes(job.mode)
    ) {
      controls.append(
        button("primary", "Approve task", () =>
          action("approve/" + ticket + "?scope=task"),
        ),
      );
      box.append(
        el(
          "p",
          "",
          job.mode === "vm"
            ? "Approve task runs the remaining steps on this temporary desktop."
            : "Approve task allows this input and routine steps for this task. Sensitive actions still pause.",
        ),
      );
    }
    controls.append(
      button("primary", handoff?"Continue":"Approve once", () => action("approve/" + ticket)),
      button("outline", "Reject & stop", () => action("stop")),
    );
    box.append(controls);
    detail.append(box);
  } else previousTicket = null;
  if (job.final_view) {
    if (job.live && state.live?.session===job.live) {
      detail.append(button("primary","Return to live desktop",()=>$("activeGuest").click()));
    }
    const frame = el("figure", "vm-result");
    const img = el("img");
    img.alt = "NOCA desktop at the end of this task";
    frame.append(
      img,
      el(
        "figcaption",
        "",
        "Desktop at task completion · This snapshot stays in memory only.",
      ),
    );
    detail.append(frame);
    api("tasks/" + job.id + "/view")
      .then((v) => {
        if (v.image) img.src = v.image;
        else frame.remove();
      })
      .catch(() => frame.remove());
  }
  if (job.mail_count) {
    const card = el("div","card");
    const top = el("div","row");
    const which = el("h3","");
    const title = el("strong","");
    const body = el("div","answer mailBody");
    let index = Math.min(mailPosition.get(job.id)||0,job.mail_count-1);
    const prev=button("outline","Previous",()=>loadMail(index-1));
    const next=button("outline","Next",()=>loadMail(index+1));
    async function loadMail(i) {
      index=i;
      mailPosition.set(job.id,i);
      prev.disabled = !i;
      next.disabled = i+1>=job.mail_count;
      which.textContent = "Conversation "+(i+1)+" of "+job.mail_count;
      try {
        const item=await api("tasks/"+job.id+"/mail/"+i);
        if(index===i){title.textContent=item.title;body.textContent=item.body;}
      } catch(e){body.textContent=e.message;}
    }
    top.append(which,prev,next);
    card.append(top,title,body,el("small","","Kept in memory. Opening mail in Gmail can mark it as read."));
    detail.append(card);
    loadMail(index);
  }
  if (job.result || job.state === "failed") {
    const box = el("div", "card");
    box.append(
      el(
        "h3",
        job.state === "failed" ? "danger" : "",
        job.state === "failed" ? "Task interrupted" : "Result",
      ),
      el(
        "div",
        "answer",
        job.state === "failed" ? job.events.at(-1).text : job.result,
      ),
    );
    if (job.result)
      box.append(
        button("outline", "Copy result", async () => {
          await navigator.clipboard.writeText(job.result);
          notice("Result copied.");
        }),
      );
    detail.append(box);
  }
  const trace = el("div", "trace"),
    ul = el("ul");
  trace.append(
    el(
      "div",
      "eyebrow",
      "Activity   /   " +
        job.steps +
        " actions   /   " +
        job.paid_calls +
        " of " +
        job.paid_limit +
        " metered requests",
    ),
  );
  for (const event of [...job.events].reverse()) {
    const item = el("li");
    item.append(el("time", "", stamp(event.time)), el("span", "", event.text));
    ul.append(item);
  }
  trace.append(ul);
  detail.append(trace);
}
$("pair").onclick = () => {
  $("enablePair").hidden = false;
  $("pairDetails").hidden = true;
  $("unpair").hidden = !state?.phone;
  $("enablePair").textContent = state?.phone
    ? "Show private code"
    : "Start pairing";
  $("pairError").textContent = "";
  $("phone").showModal();
};
$("phoneClose").onclick = () => $("phone").close();
$("phone").onclose = () => {
  $("address").textContent = $("pairKey").textContent = "";
  $("pairCode").width = 0;
};
$("enablePair").onclick = async () => {
  $("enablePair").disabled = true;
  $("pairError").textContent = "Checking Tailscale…";
  try {
    const { qr, address, key } = await api("phone", "POST");
    if (!$("phone").open) return;
    const canvas = $("pairCode");
    canvas.width = canvas.height = qr.length * 6;
    const ctx = canvas.getContext("2d");
    qr.forEach((row, y) =>
      row.forEach((black, x) => {
        ctx.fillStyle = black ? "#000" : "#fff";
        ctx.fillRect(6 * x, 6 * y, 6, 6);
      }),
    );
    $("pairDetails").hidden = $("unpair").hidden = false;
    $("pairError").textContent =
      "This code expires when you disconnect or quit VISION.";
    $("enablePair").textContent = "Done";
    $("enablePair").hidden = true;
    $("address").textContent = address;
    $("pairKey").textContent = key;
  } catch (e) {
    $("pairError").textContent = e.message;
  } finally {
    $("enablePair").disabled = false;
    await refresh();
  }
};
$("unpair").onclick = async () => {
  try {
    await api("phone", "DELETE");
    $("phone").close();
    await refresh();
    notice("Phone disconnected. Existing tasks remain in your queue.");
  } catch (e) {
    $("pairError").textContent = e.message;
  }
};
function render() {
  if (!state) return;
  const job = state.tasks.find((t) => t.id === selected);
  const sig = JSON.stringify([
    state,
    selected,
    job?.wake ? countdown(job.wake) : null,
    state.providers.map((p) => (p.until ? countdown(p.until) : "")),
  ]);
  if (sig === snapshot) return;
  snapshot = sig;
  if (!desktopOptions) initializeDesktop().catch((e) => notice(e.message));
  $("mute").hidden = !state.speaking && !state.paused && !window.speechSynthesis?.speaking;
  $("pauseSpeech").hidden = !state.desktop || (!state.speaking && !state.paused);
  $("pauseSpeech").textContent = state.paused?"Resume":"Pause";
  $("activeGuest").hidden=!state.live?.session;
  $("voiceBar").hidden = !state.desktop;
  if (state.desktop) {
    const mode = state.handsfree;
    $("offline").checked = !!state.offline;
    $("handsfree").setAttribute("aria-pressed",String(mode!=="off"));
    $("voiceMode").textContent = ({off:"Hands-free off",starting:"Starting microphone…",active:"Listening for a follow-up",ready:"Listening for “Hey Vision”",speaking:"Speaking",muted:"Listening once"})[mode];
    $("voiceHint").textContent = state.voice_error || (mode==="off" ? "Turn on the microphone to listen for “Hey Vision” locally." : mode==="speaking" ? "Say “Hey Vision stop” to interrupt." : mode==="active" ? ($("continuous").checked?"Listening until you say “Go to sleep”.":"Speak again within 45 seconds or say “Go to sleep”.") : "Try “Hey Vision, open my email”. Say “Stop listening” to turn off the mic.");
  }
  $("hotkeys").hidden = !state.desktop;
  $("hotkeys").textContent =
    state.voice_error ||
    [
      ["palette", "Ctrl + Alt + Space  ·  Command"],
      ["listen", "Ctrl + Alt + V  ·  Talk"],
      ["application","Ctrl + Alt + J  ·  Apply"],
      ["stop", "Ctrl + Alt + X  ·  Stop"],
    ]
      .filter(([k]) => state.hotkeys.includes(k))
      .map(([, text]) => text)
      .join("     ");
  for (const item of state.tasks)
    if (waitingSpeech.has(item.id) && finished(item)) {
      waitingSpeech.delete(item.id);
      if (item.result && window.speechSynthesis) {
        const utterance = new SpeechSynthesisUtterance(
          item.result,
        );
        $("mute").hidden = false;
        utterance.onend = () => {
          $("mute").hidden = true;
        };
        window.speechSynthesis.speak(utterance);
      }
    }
  $("pairLabel").textContent = state.phone ? "Pairing active" : "Android";
  $("pair").classList.toggle("connected", state.phone);
  $("history").replaceChildren();
  if (!state.tasks.length)
    $("history").append(el("div", "empty", "Your tasks will appear here."));
  for (const task of state.tasks) {
    const b = button(selected === task.id ? "current" : "", null, () =>
      select(task.id),
    );
    b.title = statuses[task.state] + " · " + task.prompt;
    b.setAttribute("aria-label", b.title);
    b.append(
      icon(task.source === "Android" ? "phone" : modes[task.mode][1]),
      el("span", "truncate", task.prompt),
      el("i", task.state),
    );
    $("history").append(b);
  }
  $("routes").replaceChildren();
  for (const p of state.providers) {
    const b = button("provider", null, openSettings);
    b.title =
      p.model +
      " · " +
      p.calls +
      " requests" +
      (p.issue ? " · " + p.issue : "");
    const waiting = p.until > Date.now() / 1000;
    b.append(
      el("i", p.blocked ? "failed" : waiting ? "waiting" : ""),
      el("span", "truncate", p.title),
      el(
        "small",
        "",
        p.blocked
          ? "Check setup"
          : waiting
            ? countdown(p.until)
            : p.metered
              ? "Metered"
              : p.calls
                ? "Ready"
                : "Added",
      ),
    );
    $("routes").append(b);
  }
  $("paid").disabled =
    mode === "watch" || !state.providers.some((p) => p.metered);
  renderGuest();
  $("detail").hidden = !job;
  $("composer").hidden = !!job;
  if (!job) $("detail").replaceChildren();
  $("location").textContent = job ? "Task details" : "New task";
  if (job) renderDetail(job);
  if (!state.providers.length && !setupSkipped && !$("setup").open) openSettings();
}
async function refresh() {
  const seq = ++loading;
  try {
    const next = await api("state");
    if (seq !== loading) return;
    state = next;
    render();
    $("connection").lastChild.textContent = "Local session";
  } catch (err) {
    $("connection").lastChild.textContent = "Disconnected";
    notice(
      err.message === "Failed to fetch"
        ? "VISION is offline. Restart the local app to reconnect."
        : err.message,
      true,
    );
  }
}
$("activeGuest").onclick=()=>{select(null);setMode("vm");$("guest").scrollIntoView({block:"center"});};
let displayed=null, sending=false, reading=false;
function paintFrame(view){
  if(!view.image || !view.frame || view.session!==state?.live?.session) return;
  displayed=view;
  $("display").src=view.image;
  $("screen").hidden=false;
}
function renderGuest(){
  const live=state?.live;
  $("guest").hidden=mode!=="vm" || !state?.vm || !live;
  if($("guest").hidden) return;
  const on=!!live.session;
  $("boot").hidden=on;
  $("endGuest").hidden=!on;
  $("endGuest").disabled=live.phase==="ready" && live.busy;
  $("guestStatus").textContent=live.issue || (live.phase==="starting"?"Booting NOCA · allow a few minutes":live.busy?"VISION is working":on?"Live · click to control":"Offline desktop");
  if(!on || displayed?.session!==live.session) {
    displayed=null;
    $("screen").hidden=true;
    $("display").removeAttribute("src");
  }
  if(live.frame && displayed?.frame!==live.frame && !reading && !sending){
    reading=true;
    api("vm/view").then(paintFrame).catch(e=>notice(e.message)).finally(()=>reading=false);
  }
}
$("boot").onclick=async()=>{
  $("boot").disabled=true;
  try { await api("vm/start","POST"); await refresh(); }
  catch(e){ notice(e.message); }
  finally { $("boot").disabled=false; }
};
$("endGuest").onclick=async()=>{
  if(!confirm("Close the guest and discard its files?"))return;
  try { await api("vm/stop","POST",{session:state.live.session});await refresh(); }
  catch(e){notice(e.message);}
};
async function guestInput(command){
  if(sending || !displayed || state.live.busy) return notice("Wait for the desktop to be ready.");
  sending=true;
  try{
    const view=await api("vm/input","POST",{session:displayed.session,frame:displayed.frame,command});
    paintFrame(view);
    if(command.startsWith("type ")) $("guestText").value="";
  }catch(e){notice(e.message);}
  finally {sending=false;await refresh();}
}
$("display").onclick=e=>{
  const rect=e.currentTarget.getBoundingClientRect();
  guestInput('point "'+Math.floor((e.clientX-rect.left)*1024/rect.width)+','+Math.floor((e.clientY-rect.top)*720/rect.height)+'"');
};
$("typeGuest").onclick=()=>guestInput("type "+JSON.stringify($("guestText").value));
$("guestText").onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();$("typeGuest").click();}};
$("pressGuest").onclick=()=>guestInput("press "+$("guestKey").value.toLowerCase());
$("refreshGuest").onclick=()=>guestInput("");
setMode("auto");
refresh();
setInterval(() => {
  if (
    state &&
    !$("setup").open &&
    (state.live?.session || state.desktop ||
      state.phone ||
      state.tasks.some((t) => !finished(t)) ||
      state.providers.some((p) => p.until > Date.now() / 1000))
  )
    refresh();
}, 1400);
window.addEventListener("focus", () => {
  if (!$("setup").open) refresh();
});
