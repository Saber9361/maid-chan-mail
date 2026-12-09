import { CharacterStageAdapter } from "./live2d-adapter.js";

const state = {
  activeCharacter: null,
  characters: [],
  localModels: [],
  settings: {},
  presets: {},
  llmProviders: {},
  emails: [],
  filterStatus: "pending_approval",
  selectedEmailId: null,
};

const stage = new CharacterStageAdapter(
  document.getElementById("stage-canvas-wrap"),
  document.getElementById("renderer-pill")
);

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "請求失敗");
  return data;
}

function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => el.classList.remove("show"), 3200);
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function applyCharacterTheme(char) {
  const accent = char?.theme?.accent || "#ff7eb6";
  const accentSoft = char?.theme?.accentSoft || "rgba(255, 126, 182, 0.16)";
  document.documentElement.style.setProperty("--accent", accent);
  document.documentElement.style.setProperty("--accent-soft", accentSoft);
  document.getElementById("stage-char-name").textContent = char?.name || "女僕醬";
  document.getElementById("brand-subtitle").textContent = char?.subtitle || "Sakurasou Room 102";
}

function say(text, emotion = "idle") {
  document.getElementById("speech-bubble").textContent = text;
  stage.setEmotion(emotion);
  document.querySelectorAll(".emotion-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.emotion === emotion);
  });
}

function updateStats(stats) {
  if (!stats) return;
  document.getElementById("stat-pending").textContent = stats.pending_approval ?? 0;
  document.getElementById("stat-sent").textContent = stats.sent ?? 0;
}

function renderCharacterSelectors() {
  const quick = document.getElementById("quick-char-select");
  quick.innerHTML = state.characters
    .map(
      (c) =>
        `<option value="${escapeHtml(c.id)}" ${
          c.id === state.activeCharacter?.id ? "selected" : ""
        }>${escapeHtml(c.name)}</option>`
    )
    .join("");

  const editSel = document.getElementById("char-edit-select");
  editSel.innerHTML = state.characters
    .map((c) => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)} (${escapeHtml(c.id)})</option>`)
    .join("");

  const modelSel = document.getElementById("char-local-model-select");
  if (state.localModels.length === 0) {
    modelSel.innerHTML = `<option value="">— 尚未在 models/ 偵測到 .model3.json —</option>`;
  } else {
    modelSel.innerHTML =
      `<option value="">— 選擇本地 Live2D 模型 —</option>` +
      state.localModels
        .map((m) => `<option value="${escapeHtml(m.url)}">${escapeHtml(m.name)} (${m.version})</option>`)
        .join("");
  }
}

function renderEmailList() {
  const listEl = document.getElementById("email-list");
  if (!state.emails.length) {
    listEl.innerHTML = `<div class="empty-state" style="padding: 28px 12px;">
      <div style="font-size: 26px;">📭</div>
      <div style="font-size: 13px;">此分類目前沒有郵件</div>
    </div>`;
    return;
  }

  const priorityLabel = { urgent: "緊急", normal: "一般", spam: "雜訊" };
  listEl.innerHTML = state.emails
    .map((em) => {
      const active = em.id === state.selectedEmailId ? "active" : "";
      const pBadge = `<span class="badge badge-${em.priority || "normal"}">${
        priorityLabel[em.priority] || "一般"
      }</span>`;
      const sBadge = em.is_simulated ? `<span class="badge badge-sim">模擬</span>` : "";
      const sentBadge = em.status === "sent" ? `<span class="badge badge-sent">已寄出</span>` : "";
      return `
        <div class="email-card ${active}" data-id="${em.id}">
          <div class="email-card-top">
            <span class="sender-name">${escapeHtml(em.sender_name || em.sender_email)}</span>
            <div style="display:flex; gap:4px;">${sBadge}${sentBadge}${pBadge}</div>
          </div>
          <div class="email-subject">${escapeHtml(em.subject)}</div>
          <div class="email-preview">${escapeHtml(em.body)}</div>
        </div>
      `;
    })
    .join("");

  listEl.querySelectorAll(".email-card").forEach((card) => {
    card.addEventListener("click", () => selectEmail(Number(card.dataset.id)));
  });
}

function selectEmail(id) {
  state.selectedEmailId = id;
  renderEmailList();
  const em = state.emails.find((e) => e.id === id);
  if (!em) return;

  const statusText = {
    pending_approval: "⏳ 待主人審批",
    sent: "✅ 已批准並寄出",
    ignored: "🚫 已忽略",
  };
  document.getElementById("desk-status-tag").textContent = statusText[em.status] || em.status;

  if (em.character_comment) {
    say(em.character_comment, em.character_emotion || "idle");
  }

  const isLocked = em.status === "sent";
  const desk = document.getElementById("desk-body");
  desk.innerHTML = `
    <div class="mail-box">
      <div class="mail-meta">
        <div>
          <h2>${escapeHtml(em.subject)}</h2>
          <p>寄件人：${escapeHtml(em.sender_name)} &lt;${escapeHtml(em.sender_email)}&gt;</p>
        </div>
        <span class="badge badge-${em.priority || "normal"}">${escapeHtml(em.priority || "normal")}</span>
      </div>
      <div class="mail-content">${escapeHtml(em.body)}</div>
    </div>

    <div class="char-brief">
      <div class="char-brief-title">💬 ${escapeHtml(state.activeCharacter?.name || "女僕醬")} 的匯報</div>
      <div>${escapeHtml(em.character_comment || "草稿已備妥，請主人過目。")}</div>
    </div>

    <div class="draft-box">
      <div>
        <label class="field-label">代擬回信主旨</label>
        <input type="text" id="draft-subject" value="${escapeHtml(em.draft_subject || "")}" ${isLocked ? "disabled" : ""} />
      </div>
      <div>
        <label class="field-label">代擬回信內文（可直接編輯後再批准寄出）</label>
        <textarea class="draft-textarea" id="draft-body" ${isLocked ? "disabled" : ""}>${escapeHtml(em.draft_body || "")}</textarea>
      </div>

      ${
        !isLocked
          ? `
        <div class="regen-row">
          <input type="text" id="regen-instruction" placeholder="給角色的額外修改指示（例如：語氣更委婉 / 直接幫我婉拒）" />
          <button class="btn" id="btn-regen" style="white-space: nowrap;">✨ 重新生成</button>
        </div>
        <div class="approval-actions">
          <div style="display:flex; gap:8px;">
            <button class="btn" id="btn-save-draft">💾 儲存草稿</button>
            <button class="btn btn-danger" id="btn-ignore">忽略此信</button>
          </div>
          <button class="btn btn-success" id="btn-approve">
            ${em.is_simulated ? "✅ 批准寄出（模擬模式）" : "🚀 批准並透過 SMTP 寄出"}
          </button>
        </div>
      `
          : `<div class="hint-box">✅ 此郵件已於 ${escapeHtml(em.sent_at || "")} 寄出。</div>`
      }
    </div>
  `;

  if (!isLocked) {
    document.getElementById("btn-save-draft").addEventListener("click", async () => {
      try {
        const res = await api(`/api/emails/${em.id}/draft`, {
          method: "PUT",
          body: JSON.stringify({
            draft_subject: document.getElementById("draft-subject").value,
            draft_body: document.getElementById("draft-body").value,
          }),
        });
        replaceEmailInState(res.email);
        toast("草稿已儲存");
      } catch (e) {
        toast("儲存失敗：" + e.message);
      }
    });

    document.getElementById("btn-regen").addEventListener("click", async () => {
      const btn = document.getElementById("btn-regen");
      btn.disabled = true;
      btn.textContent = "生成中...";
      try {
        const instruction = document.getElementById("regen-instruction").value.trim();
        const res = await api(`/api/emails/${em.id}/draft`, {
          method: "POST",
          body: JSON.stringify({ instruction }),
        });
        replaceEmailInState(res.email);
        selectEmail(em.id);
        toast("已依最新角色人設重新擬稿");
      } catch (e) {
        toast("重新生成失敗：" + e.message);
      } finally {
        btn.disabled = false;
        btn.textContent = "✨ 重新生成";
      }
    });

    document.getElementById("btn-ignore").addEventListener("click", async () => {
      try {
        const res = await api(`/api/emails/${em.id}/ignore`, { method: "POST" });
        updateStats(res.stats);
        say("了解！這封無關緊要的信就幫您丟進忽略區囉♪", "smug");
        await loadEmails();
      } catch (e) {
        toast("操作失敗：" + e.message);
      }
    });

    document.getElementById("btn-approve").addEventListener("click", async () => {
      const btn = document.getElementById("btn-approve");
      btn.disabled = true;
      btn.textContent = "寄送中...";
      try {
        const res = await api(`/api/emails/${em.id}/approve`, {
          method: "POST",
          body: JSON.stringify({
            draft_subject: document.getElementById("draft-subject").value,
            draft_body: document.getElementById("draft-body").value,
          }),
        });
        updateStats(res.stats);
        toast(res.message || "已批准寄出！");
        say("遵命！回信已經完美送出了，您繼續專心做事吧♪", "happy");
        await loadEmails();
      } catch (e) {
        toast("寄出失敗：" + e.message);
        say("嗚……SMTP 寄信好像失敗了，請確認一下信箱設定喔。", "annoyed");
      } finally {
        btn.disabled = false;
      }
    });
  }
}

function replaceEmailInState(updated) {
  const idx = state.emails.findIndex((x) => x.id === updated.id);
  if (idx !== -1) state.emails[idx] = updated;
}

async function loadEmails() {
  const data = await api(`/api/emails?status=${encodeURIComponent(state.filterStatus)}`);
  state.emails = data.emails || [];
  updateStats(data.stats);
  renderEmailList();
  if (state.emails.length && !state.emails.some((e) => e.id === state.selectedEmailId)) {
    selectEmail(state.emails[0].id);
  } else if (!state.emails.length) {
    state.selectedEmailId = null;
    document.getElementById("desk-status-tag").textContent = "目前無待處理信件";
    document.getElementById("desk-body").innerHTML = `
      <div class="empty-state">
        <div style="font-size: 36px;">✨</div>
        <h3>收件匣清空完畢！</h3>
        <p style="font-size: 13px;">可以點「🔄 同步信箱」拉取真實郵件，或點「✨ 模擬來信」測試新信件。</p>
      </div>`;
  }
}

async function switchActiveCharacter(charId) {
  const res = await api("/api/characters/active", {
    method: "POST",
    body: JSON.stringify({ characterId: charId }),
  });
  state.activeCharacter = res.activeCharacter;
  applyCharacterTheme(state.activeCharacter);
  await stage.mount(state.activeCharacter);
  say(state.activeCharacter.greeting || "已切換角色！", "happy");
  renderCharacterSelectors();
}

function fillCharacterForm(char) {
  document.getElementById("char-id").value = char.id || "";
  document.getElementById("char-name").value = char.name || "";
  document.getElementById("char-master-title").value = char.masterTitle || "主人";
  document.getElementById("char-accent").value = char.theme?.accent || "#ff7eb6";
  document.getElementById("char-model-url").value = char.live2d?.modelUrl || "";
  document.getElementById("char-scale").value = char.live2d?.scale ?? 0.25;
  document.getElementById("char-offset-y").value = char.live2d?.offsetY ?? 20;
  document.getElementById("char-greeting").value = char.greeting || "";
  document.getElementById("char-prompt").value = char.systemPrompt || "";
  document.getElementById("char-emotion-map").value = JSON.stringify(
    char.live2d?.emotionMap || {},
    null,
    2
  );
}

function fillSettingsForm() {
  const s = state.settings;
  document.getElementById("set-imap-host").value = s.imap_host || "";
  document.getElementById("set-imap-port").value = s.imap_port || "993";
  document.getElementById("set-imap-user").value = s.imap_user || "";
  document.getElementById("set-imap-pass").value = s.imap_password || "";
  document.getElementById("set-smtp-host").value = s.smtp_host || "";
  document.getElementById("set-smtp-port").value = s.smtp_port || "465";
  document.getElementById("set-smtp-ssl").value = s.smtp_use_ssl || "true";
  document.getElementById("set-auto-poll").value = s.auto_poll_enabled || "false";

  const llmProvSel = document.getElementById("set-llm-provider");
  llmProvSel.innerHTML = Object.entries(state.llmProviders)
    .map(([k, v]) => `<option value="${k}">${escapeHtml(v.label)}</option>`)
    .join("");
  const currentProv = s.llm_provider || "openai";
  llmProvSel.value = currentProv;
  updateLlmProviderUI(currentProv, false);

  document.getElementById("set-llm-url").value = s.llm_base_url || "https://api.openai.com/v1";
  document.getElementById("set-llm-model").value = s.llm_model || "gpt-4o-mini";
  document.getElementById("set-llm-key").value = s.llm_api_key || "";

  const presetSel = document.getElementById("mail-preset-select");
  presetSel.innerHTML =
    `<option value="">— 選擇信箱服務商自動填入 —</option>` +
    Object.entries(state.presets)
      .map(([k, v]) => `<option value="${k}">${escapeHtml(v.label)}</option>`)
      .join("");
}

function bindEvents() {
  // Filter tabs
  document.querySelectorAll("#filter-tabs .tab-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      document.querySelectorAll("#filter-tabs .tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.filterStatus = btn.dataset.status;
      await loadEmails();
    });
  });

  // Sync IMAP
  document.getElementById("btn-sync-imap").addEventListener("click", async () => {
    const btn = document.getElementById("btn-sync-imap");
    btn.disabled = true;
    btn.textContent = "同步中...";
    try {
      const res = await api("/api/emails/sync", { method: "POST" });
      updateStats(res.stats);
      toast(`已檢查 ${res.fetched} 封信，匯入 ${res.imported} 封新郵件`);
      await loadEmails();
    } catch (e) {
      toast(e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "🔄 同步信箱";
    }
  });

  // Simulate incoming email
  document.getElementById("btn-simulate").addEventListener("click", async () => {
    const btn = document.getElementById("btn-simulate");
    btn.disabled = true;
    btn.textContent = "擬稿中...";
    try {
      const res = await api("/api/emails/simulate", { method: "POST", body: JSON.stringify({}) });
      updateStats(res.stats);
      state.filterStatus = "pending_approval";
      document.querySelectorAll("#filter-tabs .tab-btn").forEach((b) => {
        b.classList.toggle("active", b.dataset.status === "pending_approval");
      });
      await loadEmails();
      selectEmail(res.email.id);
      toast("收到模擬來信，已自動擬好審批草稿！");
    } catch (e) {
      toast("模擬失敗：" + e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "✨ 模擬來信";
    }
  });

  // Quick character switch
  document.getElementById("quick-char-select").addEventListener("change", (e) => {
    switchActiveCharacter(e.target.value);
  });

  // Emotion test buttons
  document.querySelectorAll("#emotion-bar .emotion-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      stage.setEmotion(btn.dataset.emotion);
      document.querySelectorAll(".emotion-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
    });
  });

  // Modal open/close
  document.getElementById("btn-open-settings").addEventListener("click", () => {
    fillSettingsForm();
    document.getElementById("modal-settings").classList.add("open");
  });
  document.getElementById("btn-open-chars").addEventListener("click", () => {
    renderCharacterSelectors();
    if (state.activeCharacter) {
      document.getElementById("char-edit-select").value = state.activeCharacter.id;
      fillCharacterForm(state.activeCharacter);
    }
    document.getElementById("modal-chars").classList.add("open");
  });
  document.querySelectorAll("[data-close]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById(btn.dataset.close).classList.remove("open");
    });
  });

  // Mail preset auto-fill
  document.getElementById("mail-preset-select").addEventListener("change", (e) => {
    const p = state.presets[e.target.value];
    const hint = document.getElementById("preset-hint");
    if (!p) {
      hint.style.display = "none";
      return;
    }
    document.getElementById("set-imap-host").value = p.imap_host;
    document.getElementById("set-imap-port").value = p.imap_port;
    document.getElementById("set-smtp-host").value = p.smtp_host;
    document.getElementById("set-smtp-port").value = p.smtp_port;
    document.getElementById("set-smtp-ssl").value = p.smtp_use_ssl;
    hint.textContent = "💡 " + p.hint;
    hint.style.display = "block";
  });

  // Test Mail Connection
  document.getElementById("btn-test-mail").addEventListener("click", async () => {
    const out = document.getElementById("mail-test-result");
    out.textContent = "連線測試中...";
    try {
      const payload = collectSettingsPayload();
      const res = await api("/api/settings/test-mail", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      out.textContent = `IMAP: ${res.imap.ok ? "✅" : "❌"} ${res.imap.message} ｜ SMTP: ${
        res.smtp.ok ? "✅" : "❌"
      } ${res.smtp.message}`;
    } catch (e) {
      out.textContent = "測試錯誤：" + e.message;
    }
  });

  // LLM provider switcher & test
  document.getElementById("set-llm-provider").addEventListener("change", (e) => {
    updateLlmProviderUI(e.target.value, true);
  });

  document.getElementById("btn-test-llm").addEventListener("click", async () => {
    const out = document.getElementById("llm-test-result");
    out.textContent = "AI 連線測試中...";
    try {
      const res = await api("/api/settings/test-llm", {
        method: "POST",
        body: JSON.stringify(collectSettingsPayload()),
      });
      out.textContent = `${res.ok ? "✅" : "❌"} ${res.message}`;
    } catch (e) {
      out.textContent = "測試錯誤：" + e.message;
    }
  });

  // Save Settings
  document.getElementById("btn-save-settings").addEventListener("click", async () => {
    try {
      const res = await api("/api/settings", {
        method: "POST",
        body: JSON.stringify(collectSettingsPayload()),
      });
      state.settings = res.settings;
      document.getElementById("modal-settings").classList.remove("open");
      toast("設定已儲存！");
    } catch (e) {
      toast("儲存失敗：" + e.message);
    }
  });

  // Character manager events
  document.getElementById("char-edit-select").addEventListener("change", (e) => {
    const c = state.characters.find((x) => x.id === e.target.value);
    if (c) fillCharacterForm(c);
  });

  document.getElementById("char-local-model-select").addEventListener("change", (e) => {
    if (e.target.value) {
      document.getElementById("char-model-url").value = e.target.value;
    }
  });

  document.getElementById("btn-new-char").addEventListener("click", () => {
    fillCharacterForm({
      id: "custom-char",
      name: "新角色",
      masterTitle: "主人",
      theme: { accent: "#a78bfa" },
      greeting: "你好！從今天起由我來幫你審閱郵件。",
      systemPrompt: "請輸入這位角色的性格、說話口吻與代回郵件原則。",
      live2d: {
        renderer: "live2d",
        modelUrl: "",
        scale: 0.25,
        offsetY: 20,
        emotionMap: {
          idle: { expression: "", motion: "Idle" },
          happy: { expression: "smile", motion: "TapBody" },
          smug: { expression: "smug", motion: "TapBody" },
          annoyed: { expression: "angry", motion: "Shake" },
          shy: { expression: "blush", motion: "TapHead" },
          serious: { expression: "serious", motion: "Idle" },
        },
      },
    });
  });

  document.getElementById("btn-save-char").addEventListener("click", async () => {
    try {
      let emotionMap = {};
      const rawMap = document.getElementById("char-emotion-map").value.trim();
      if (rawMap) emotionMap = JSON.parse(rawMap);

      const modelUrl = document.getElementById("char-model-url").value.trim();
      const accent = document.getElementById("char-accent").value.trim() || "#ff7eb6";
      const payload = {
        id: document.getElementById("char-id").value.trim(),
        name: document.getElementById("char-name").value.trim(),
        subtitle: modelUrl ? "Live2D 角色插件" : "互動立繪角色",
        masterTitle: document.getElementById("char-master-title").value.trim() || "主人",
        theme: { accent, accentSoft: `${accent}29` },
        greeting: document.getElementById("char-greeting").value.trim(),
        systemPrompt: document.getElementById("char-prompt").value.trim(),
        live2d: {
          renderer: modelUrl ? "live2d" : "svg-maid",
          modelUrl,
          scale: Number(document.getElementById("char-scale").value) || 0.25,
          offsetX: 0,
          offsetY: Number(document.getElementById("char-offset-y").value) || 0,
          emotionMap,
        },
      };

      const res = await api("/api/characters", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      state.characters = res.characters;
      await switchActiveCharacter(res.character.id);
      document.getElementById("modal-chars").classList.remove("open");
      toast(`已儲存並切換為「${res.character.name}」`);
    } catch (e) {
      toast("儲存角色失敗（請檢查 JSON 格式）：" + e.message);
    }
  });

  document.getElementById("btn-delete-char").addEventListener("click", async () => {
    const id = document.getElementById("char-edit-select").value;
    try {
      const res = await api(`/api/characters/${encodeURIComponent(id)}`, { method: "DELETE" });
      state.characters = res.characters;
      await switchActiveCharacter("maid-chan");
      fillCharacterForm(state.activeCharacter);
      toast("已刪除角色");
    } catch (e) {
      toast(e.message);
    }
  });
}

function updateLlmProviderUI(providerId, overwriteFields) {
  const p = state.llmProviders[providerId];
  const hint = document.getElementById("llm-provider-hint");
  const dl = document.getElementById("llm-model-suggestions");
  if (!p) return;
  if (p.hint) {
    hint.textContent = "💡 " + p.hint;
    hint.style.display = "block";
  } else {
    hint.style.display = "none";
  }
  dl.innerHTML = (p.models || []).map((m) => `<option value="${escapeHtml(m)}"></option>`).join("");
  if (overwriteFields) {
    document.getElementById("set-llm-url").value = p.base_url || "";
    document.getElementById("set-llm-model").value = p.default_model || "";
  }
}

function collectSettingsPayload() {
  const user = document.getElementById("set-imap-user").value.trim();
  const pass = document.getElementById("set-imap-pass").value;
  return {
    imap_host: document.getElementById("set-imap-host").value.trim(),
    imap_port: document.getElementById("set-imap-port").value,
    imap_user: user,
    imap_password: pass,
    smtp_host: document.getElementById("set-smtp-host").value.trim(),
    smtp_port: document.getElementById("set-smtp-port").value,
    smtp_user: user,
    smtp_password: pass,
    smtp_use_ssl: document.getElementById("set-smtp-ssl").value,
    auto_poll_enabled: document.getElementById("set-auto-poll").value,
    llm_provider: document.getElementById("set-llm-provider").value,
    llm_base_url: document.getElementById("set-llm-url").value.trim(),
    llm_model: document.getElementById("set-llm-model").value.trim(),
    llm_api_key: document.getElementById("set-llm-key").value,
  };
}

async function init() {
  bindEvents();
  const data = await api("/api/state");
  state.activeCharacter = data.activeCharacter;
  state.characters = data.characters;
  state.localModels = data.localModels || [];
  state.settings = data.settings;
  state.presets = data.presets;
  state.llmProviders = data.llmProviders || {};
  updateStats(data.stats);

  applyCharacterTheme(state.activeCharacter);
  renderCharacterSelectors();
  await stage.mount(state.activeCharacter);
  say(state.activeCharacter.greeting || "歡迎回來，主人♪", "happy");
  await loadEmails();
}

init().catch((err) => {
  console.error(err);
  toast("初始化失敗：" + err.message);
});
