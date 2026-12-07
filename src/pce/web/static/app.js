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

function setupPage(root) {
  const key = document.getElementById("key");
  const model = document.getElementById("model");
  const save = document.getElementById("save");
  const saveStatus = document.getElementById("save-status");
  const folders = {exports: document.getElementById("exports"), company: document.getElementById("company")};
  const state = {keyOk: false, exports: false, company: false, sample: root.dataset.useSample === "yes"};

  function refresh() {
    save.disabled = !(state.keyOk && (state.sample || (state.exports && state.company)));
    if (!state.keyOk) {
      show(saveStatus, "Test the key first. Save and start stays off until the test passes.");
    } else if (save.disabled) {
      show(saveStatus, "Now choose the two folders, or use the sample data.");
    } else {
      show(saveStatus, "Ready.", true);
    }
  }

  async function testKey() {
    const status = document.getElementById("key-status");
    show(status, "Testing the key...");
    const result = await post("/api/settings/test-key", {key: key.value, model: model.value});
    state.keyOk = result.ok === true;
    show(status, result.message, state.keyOk);
    refresh();
  }

  async function checkFolder(kind) {
    const status = document.getElementById(kind + "-status");
    show(status, "Looking in the folder...");
    const result = await post("/api/settings/check-folder", {kind: kind, path: folders[kind].value});
    state[kind] = result.ok === true;
    show(status, result.message, state[kind]);
    refresh();
  }

  async function browse(kind) {
    const result = await post("/api/settings/pick-folder", {kind: kind, path: folders[kind].value});
    if (result.path) {
      folders[kind].value = result.path;
      await checkFolder(kind);
    }
  }

  function useSample(on) {
    state.sample = on;
    document.getElementById("own-folders").hidden = on;
    document.getElementById("sample-chosen").hidden = !on;
    refresh();
  }

  async function saveAll() {
    save.disabled = true;
    show(saveStatus, "Checking and saving...");
    const result = await post(root.dataset.saveUrl, {
      key: key.value,
      model: model.value,
      exports: folders.exports.value,
      company: folders.company.value,
      use_sample: state.sample,
    });
    if (result.ok) {
      key.value = "";
      show(saveStatus, "Saved. Reading the files, this takes a few seconds...", true);
      window.location.href = "/";
    } else {
      show(saveStatus, result.message, false);
      save.disabled = false;
    }
  }

  key.addEventListener("input", () => { state.keyOk = false; refresh(); });
  model.addEventListener("input", () => { state.keyOk = false; refresh(); });
  key.addEventListener("keydown", (event) => { if (event.key === "Enter") testKey(); });
  document.getElementById("test-key").addEventListener("click", testKey);
  for (const kind of ["exports", "company"]) {
    folders[kind].addEventListener("change", () => checkFolder(kind));
    document.getElementById(kind + "-browse").addEventListener("click", () => browse(kind));
    if (folders[kind].value) {
      checkFolder(kind);
    }
  }
  document.getElementById("use-sample").addEventListener("click", () => useSample(true));
  document.getElementById("use-own").addEventListener("click", () => useSample(false));
  save.addEventListener("click", saveAll);
  useSample(state.sample);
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
      window.location.href = "/settings?key=rejected";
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
    setupPage(setup);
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
