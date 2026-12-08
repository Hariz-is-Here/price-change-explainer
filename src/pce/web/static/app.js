"use strict";

const token = document.querySelector('meta[name="pce-token"]').content;

async function post(url, body) {
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-PCE-Token": token},
      body: JSON.stringify(body || {}),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok && !data.message) {
      data.message = "Something went wrong (error " + response.status + ").";
    }
    return data;
  } catch (error) {
    return {ok: false, message: "The app is not answering. Is its window still open?"};
  }
}

function show(element, message, ok) {
  element.textContent = message || "";
  element.classList.toggle("ok", ok === true);
  element.classList.toggle("bad", ok === false);
}

function startPage(root) {
  const key = document.getElementById("key");
  const model = document.getElementById("model");
  const save = document.getElementById("save");
  const saveStatus = document.getElementById("save-status");
  const progress = document.getElementById("progress");
  const result = document.getElementById("result");
  const folders = {exports: document.getElementById("exports"), company: document.getElementById("company")};
  const state = {keyOk: false, exports: false, company: false, mode: root.dataset.mode};

  function refresh() {
    const dataOk = state.mode === "sample" || (state.mode === "own" && state.exports && state.company);
    save.disabled = !(state.keyOk && dataOk);
    document.getElementById("step-key").classList.toggle("done", state.keyOk);
    document.getElementById("step-data").classList.toggle("done", dataOk);
    if (!state.keyOk) {
      show(saveStatus, "Paste your key and press Test key.");
    } else if (!dataOk) {
      show(saveStatus, state.mode === "own" ? "Choose both folders." : "Now choose which files to read.");
    } else {
      show(saveStatus, "Ready when you are.", true);
    }
  }

  async function testKey() {
    const status = document.getElementById("key-status");
    show(status, "Testing the key...");
    const answer = await post("/api/settings/test-key", {key: key.value, model: model.value});
    state.keyOk = answer.ok === true;
    show(status, answer.message, state.keyOk);
    refresh();
  }

  async function checkFolder(kind) {
    const status = document.getElementById(kind + "-status");
    show(status, "Looking in the folder...");
    const answer = await post("/api/settings/check-folder", {kind: kind, path: folders[kind].value});
    state[kind] = answer.ok === true;
    show(status, answer.message, state[kind]);
    refresh();
  }

  async function browse(kind) {
    const answer = await post("/api/settings/pick-folder", {kind: kind, path: folders[kind].value});
    if (answer.path) {
      folders[kind].value = answer.path;
      await checkFolder(kind);
    }
  }

  function choose(mode) {
    state.mode = mode;
    document.getElementById("use-sample").setAttribute("aria-pressed", String(mode === "sample"));
    document.getElementById("use-own").setAttribute("aria-pressed", String(mode === "own"));
    document.getElementById("own-folders").hidden = mode !== "own";
    refresh();
  }

  function phase(id, step) {
    document.getElementById(id).className = step;
  }

  function fill(found) {
    for (const field of result.querySelectorAll("[data-field]")) {
      const value = found[field.dataset.field];
      field.textContent = Array.isArray(value) ? value.join(", ") : String(value);
    }
    document.getElementById("result-skipped").hidden = found.skipped.length === 0;
    document.getElementById("result-biggest").hidden = !found.biggest;
    if (found.biggest) {
      const link = document.getElementById("biggest-link");
      link.href = "/product/" + encodeURIComponent(found.biggest.product);
      link.textContent = found.biggest.name;
      document.getElementById("biggest-change").textContent = found.biggest.change;
    }
    result.hidden = false;
    result.scrollIntoView({block: "nearest"});
  }

  async function saveAndRead() {
    save.disabled = true;
    result.hidden = true;
    progress.hidden = false;
    document.getElementById("step-go").classList.remove("done");
    phase("phase-save", "active");
    phase("phase-read", "");
    show(saveStatus, "");
    const saved = await post(root.dataset.saveUrl, {
      key: key.value,
      model: model.value,
      exports: folders.exports.value,
      company: folders.company.value,
      use_sample: state.mode === "sample",
    });
    if (!saved.ok) {
      phase("phase-save", "failed");
      show(saveStatus, saved.message, false);
      save.disabled = false;
      return;
    }
    phase("phase-save", "done");
    root.dataset.saveUrl = "/api/settings/save";
    key.value = "";
    phase("phase-read", "active");
    const found = await post("/api/reload");
    if (!found.ok) {
      phase("phase-read", "failed");
      show(saveStatus, found.message, false);
      save.disabled = false;
      return;
    }
    phase("phase-read", "done");
    document.getElementById("step-go").classList.add("done");
    show(saveStatus, "");
    fill(found);
    save.disabled = false;
  }

  key.addEventListener("input", () => { state.keyOk = false; refresh(); });
  model.addEventListener("input", () => {
    state.keyOk = false;
    document.getElementById("model-name").textContent = model.value;
    refresh();
  });
  key.addEventListener("keydown", (event) => { if (event.key === "Enter") testKey(); });
  key.addEventListener("paste", () => setTimeout(testKey, 0));
  document.getElementById("test-key").addEventListener("click", testKey);
  for (const kind of ["exports", "company"]) {
    folders[kind].addEventListener("change", () => checkFolder(kind));
    document.getElementById(kind + "-browse").addEventListener("click", () => browse(kind));
    if (folders[kind].value) {
      checkFolder(kind);
    }
  }
  document.getElementById("use-sample").addEventListener("click", () => choose("sample"));
  document.getElementById("use-own").addEventListener("click", () => choose("own"));
  save.addEventListener("click", saveAndRead);
  choose(state.mode);
  if (root.dataset.hasKey === "yes") {
    testKey();
  }
}

function explainButton(button) {
  const status = document.getElementById("explain-status");
  button.addEventListener("click", async () => {
    button.disabled = true;
    show(status, "Asking the AI. This takes about a minute, please keep this page open...");
    const result = await post("/api/explain/" + encodeURIComponent(button.dataset.product));
    if (result.ok) {
      window.location.reload();
      return;
    }
    if (result.key_rejected) {
      window.location.href = "/?key=rejected";
      return;
    }
    show(status, result.message, false);
    button.disabled = false;
  });
}

function reloadButton(button) {
  const status = document.getElementById("reload-status");
  button.addEventListener("click", async () => {
    button.disabled = true;
    show(status, "Reading and cleaning the files, this takes a few seconds...");
    await post("/api/reload");
    window.location.reload();
  });
}

function openItem(hash) {
  const target = hash ? document.getElementById(hash.slice(1)) : null;
  if (target && target.tagName === "DETAILS") {
    target.open = true;
  }
}

function printView() {
  let closed = [];
  window.addEventListener("beforeprint", () => {
    closed = Array.from(document.querySelectorAll("details:not([open]):not(.item)"));
    closed.forEach((details) => { details.open = true; });
  });
  window.addEventListener("afterprint", () => {
    closed.forEach((details) => { details.open = false; });
  });
  const button = document.getElementById("print");
  if (button) {
    button.addEventListener("click", () => window.print());
  }
}

document.addEventListener("DOMContentLoaded", () => {
  printView();
  openItem(window.location.hash);
  document.addEventListener("click", (event) => {
    const link = event.target.closest('a[href^="#item-"]');
    if (link) {
      openItem(link.hash);
    }
  });
  const setup = document.getElementById("setup");
  if (setup) {
    startPage(setup);
  }
  const ask = document.getElementById("explain");
  if (ask) {
    explainButton(ask);
  }
  const reload = document.getElementById("reload");
  if (reload) {
    reloadButton(reload);
  }
});
