/* SutraKhata Client Runtime — Voice Capture, Wispr Flow Dock, Ledger Telemetry */

(function () {
  "use strict";

  const transcriptInput = document.getElementById("transcriptInput");
  const presetRibbon = document.getElementById("presetRibbon");
  const micBtn = document.getElementById("micBtn");
  const micBtnLabel = document.getElementById("micBtnLabel");
  const micStateLed = document.getElementById("micStateLed");
  const micStateLabel = document.getElementById("micStateLabel");
  const latencyBadge = document.getElementById("latencyBadge");
  const parseBtn = document.getElementById("parseBtn");
  const undoBtn = document.getElementById("undoBtn");
  const ttsToggle = document.getElementById("ttsToggle");

  const parseEmptyState = document.getElementById("parseEmptyState");
  const parseActiveState = document.getElementById("parseActiveState");
  const confidencePill = document.getElementById("confidencePill");
  const correctionsList = document.getElementById("correctionsList");
  const entitySummary = document.getElementById("entitySummary");
  const parsedItemsWrap = document.getElementById("parsedItemsWrap");
  const spokenConfirmationText = document.getElementById("spokenConfirmationText");
  const speakAgainBtn = document.getElementById("speakAgainBtn");
  const confirmCommitBtn = document.getElementById("confirmCommitBtn");

  const receiptPanel = document.getElementById("receiptPanel");
  const receiptMessageText = document.getElementById("receiptMessageText");
  const whatsappShareLink = document.getElementById("whatsappShareLink");
  const upiUriCode = document.getElementById("upiUriCode");
  const closeReceiptBtn = document.getElementById("closeReceiptBtn");

  let currentParse = null;
  let recognition = null;
  let isListening = false;
  let parseDebounceTimer = null;

  function speakHinglish(text) {
    if (!ttsToggle.checked || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = "hi-IN";
    utter.rate = 1.03;
    window.speechSynthesis.speak(utter);
  }

  function formatInr(amount) {
    const val = Number(amount || 0);
    return `₹${val.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
  }

  function setMicUi(listening) {
    isListening = listening;
    micStateLed.classList.toggle("listening", listening);
    micBtnLabel.textContent = listening ? "Listening... Tap to Stop" : "Tap to Speak (Hinglish)";
    micStateLabel.textContent = listening
      ? "LIVE MIC ACTIVE · SPEAK NATURALLY IN HINGLISH"
      : "STANDBY · PRESS SPACE OR TAP MIC";
    if (window.SutraAcousticScene) {
      window.SutraAcousticScene.setMode(listening ? "listening" : "idle");
    }
  }

  function buildTableHeadRow(headers) {
    const thead = document.createElement("thead");
    const tr = document.createElement("tr");
    for (const h of headers) {
      const th = document.createElement("th");
      th.textContent = h;
      tr.appendChild(th);
    }
    thead.appendChild(tr);
    return thead;
  }

  function renderParseResult(res) {
    currentParse = res;
    parseEmptyState.classList.add("hidden");
    parseActiveState.classList.remove("hidden");

    const pct = Math.round((res.confidence || 0) * 100);
    confidencePill.textContent = `${res.intent} · ${pct}% CONFIDENCE`;

    correctionsList.replaceChildren();
    if (!res.corrections || res.corrections.length === 0) {
      const cleanEl = document.createElement("div");
      cleanEl.className = "hint-text";
      cleanEl.textContent = res.fillers_removed && res.fillers_removed.length
        ? `Stripped ${res.fillers_removed.length} filler(s): ${res.fillers_removed.join(", ")}`
        : "No mid-sentence retractions detected in this utterance.";
      correctionsList.appendChild(cleanEl);
    } else {
      for (const corr of res.corrections) {
        const row = document.createElement("div");
        row.className = "correction-row";

        const cue = document.createElement("span");
        cue.className = "mono-badge";
        cue.textContent = corr.cue;

        const oldTok = document.createElement("span");
        oldTok.className = "strike-token";
        oldTok.textContent = corr.discarded_text;

        const arrow = document.createElement("span");
        arrow.textContent = "->";

        const newTok = document.createElement("span");
        newTok.className = "accepted-token";
        newTok.textContent = corr.accepted_text;

        row.append(cue, oldTok, arrow, newTok);
        correctionsList.appendChild(row);
      }
    }

    entitySummary.replaceChildren();
    const entities = [
      ["Intent", res.intent],
      ["Customer", res.customer_name || "Walk-in"],
      ["Total", formatInr(res.amount_inr)],
    ];
    if (res.reminder_text) entities.push(["Reminder", res.reminder_text]);

    for (const [label, val] of entities) {
      const tag = document.createElement("span");
      tag.className = "entity-tag";
      tag.textContent = `${label}: ${val}`;
      entitySummary.appendChild(tag);
    }

    parsedItemsWrap.replaceChildren();
    if (res.items && res.items.length > 0) {
      const table = document.createElement("table");
      table.className = "items-table";
      table.appendChild(buildTableHeadRow(["SKU", "Qty", "Rate", "Subtotal"]));
      const tbody = document.createElement("tbody");
      for (const it of res.items) {
        const tr = document.createElement("tr");
        const tdName = document.createElement("td");
        tdName.textContent = it.canonical_name;
        const tdQty = document.createElement("td");
        tdQty.textContent = `${it.quantity} ${it.unit}`;
        const tdRate = document.createElement("td");
        tdRate.textContent = formatInr(it.unit_price_inr);
        const tdSub = document.createElement("td");
        tdSub.textContent = formatInr(it.subtotal_inr);
        tr.append(tdName, tdQty, tdRate, tdSub);
        tbody.appendChild(tr);
      }
      table.appendChild(tbody);
      parsedItemsWrap.appendChild(table);
    }

    spokenConfirmationText.textContent = res.spoken_confirmation;
    confirmCommitBtn.textContent = res.requires_confirmation ? "Haan, Save Entry" : "Run Voice Query";
    if (window.SutraAcousticScene) {
      window.SutraAcousticScene.setMode("confirming");
    }
    speakHinglish(res.spoken_confirmation);
  }

  async function parseCurrentTranscript() {
    const raw = transcriptInput.value.trim();
    if (raw.length < 2) return;
    const t0 = performance.now();
    const resp = await fetch("/api/voice/parse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript: raw, language_hint: "hinglish" }),
    });
    if (!resp.ok) return;
    const data = await resp.json();
    const dt = Math.max(1, Math.round(performance.now() - t0));
    latencyBadge.textContent = `PARSED IN ${dt}MS`;
    renderParseResult(data);
  }

  async function commitCurrentParse() {
    if (!currentParse) return;
    const key = `sk-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
    const payload = {
      idempotency_key: key,
      raw_transcript: currentParse.raw_transcript,
      cleaned_transcript: currentParse.cleaned_transcript,
      intent: currentParse.intent,
      customer_name: currentParse.customer_name,
      items: currentParse.items,
      amount_inr: currentParse.amount_inr,
      reminder_text: currentParse.reminder_text,
      corrections: currentParse.corrections,
      confidence: currentParse.confidence,
    };

    const resp = await fetch("/api/voice/commit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) return;
    const res = await resp.json();
    spokenConfirmationText.textContent = res.spoken_reply;
    speakHinglish(res.spoken_reply);

    if (res.whatsapp_receipt) {
      receiptPanel.classList.remove("hidden");
      receiptMessageText.textContent = res.whatsapp_receipt.message_text;
      whatsappShareLink.href = res.whatsapp_receipt.whatsapp_url;
      upiUriCode.textContent = res.whatsapp_receipt.upi_uri;
    }
    await loadDashboard();
  }

  async function undoLast() {
    const resp = await fetch("/api/voice/undo", { method: "POST" });
    if (!resp.ok) return;
    const res = await resp.json();
    spokenConfirmationText.textContent = res.spoken_reply;
    speakHinglish(res.spoken_reply);
    await loadDashboard();
  }

  async function triggerReminder(customerId) {
    const resp = await fetch(`/api/customers/${customerId}/remind`, { method: "POST" });
    if (!resp.ok) return;
    const receipt = await resp.json();
    receiptPanel.classList.remove("hidden");
    receiptMessageText.textContent = receipt.message_text;
    whatsappShareLink.href = receipt.whatsapp_url;
    upiUriCode.textContent = receipt.upi_uri;
  }

  async function loadDashboard() {
    const resp = await fetch("/api/dashboard");
    if (!resp.ok) return;
    const dash = await resp.json();

    document.getElementById("kpiCash").textContent = formatInr(dash.cash_today_inr);
    document.getElementById("kpiUdhaar").textContent = formatInr(dash.udhaar_issued_today_inr);
    document.getElementById("kpiCollected").textContent = formatInr(dash.udhaar_collected_today_inr);
    document.getElementById("kpiOutstanding").textContent = formatInr(dash.total_outstanding_udhaar_inr);
    document.getElementById("lowStockBadge").textContent = String(dash.low_stock_count);
    document.getElementById("correctionsBadge").textContent = String(dash.self_corrections_caught);

    const custList = document.getElementById("customersList");
    custList.replaceChildren();
    for (const cust of dash.customers) {
      const row = document.createElement("div");
      row.className = "ledger-row";

      const main = document.createElement("div");
      main.className = "ledger-row-main";
      const strong = document.createElement("strong");
      strong.textContent = cust.name;
      const sub = document.createElement("span");
      sub.className = "ledger-row-sub";
      sub.textContent = `${cust.phone} · ${cust.tx_count} voice entries`;
      main.append(strong, sub);

      const right = document.createElement("div");
      right.className = "ledger-row-right";
      const bal = document.createElement("span");
      bal.className = "balance-num";
      bal.textContent = formatInr(cust.balance_inr);
      right.appendChild(bal);

      if (cust.balance_inr > 0) {
        const remBtn = document.createElement("button");
        remBtn.className = "btn-ghost-sm";
        remBtn.type = "button";
        remBtn.textContent = "Remind";
        remBtn.addEventListener("click", () => triggerReminder(cust.id));
        right.appendChild(remBtn);
      }

      row.append(main, right);
      custList.appendChild(row);
    }

    const invList = document.getElementById("inventoryList");
    invList.replaceChildren();
    for (const item of dash.inventory) {
      const row = document.createElement("div");
      row.className = "ledger-row";

      const main = document.createElement("div");
      main.className = "ledger-row-main";
      const strong = document.createElement("strong");
      strong.textContent = item.name;
      const sub = document.createElement("span");
      sub.className = "ledger-row-sub";
      sub.textContent = `${formatInr(item.unit_price_inr)} / ${item.unit}`;
      main.append(strong, sub);

      const right = document.createElement("div");
      right.className = "ledger-row-right";
      const qty = document.createElement("span");
      qty.className = "balance-num";
      qty.textContent = `${item.stock_qty} ${item.unit}`;
      right.appendChild(qty);
      if (item.low_stock) {
        const tag = document.createElement("span");
        tag.className = "low-stock-tag";
        tag.textContent = "LOW STOCK";
        right.appendChild(tag);
      }

      row.append(main, right);
      invList.appendChild(row);
    }

    const auditList = document.getElementById("auditList");
    auditList.replaceChildren();
    for (const tx of dash.recent_transactions) {
      const row = document.createElement("div");
      row.className = "ledger-row";

      const main = document.createElement("div");
      main.className = "ledger-row-main";
      const strong = document.createElement("strong");
      strong.textContent = `${tx.customer_name || "Counter"} · ${tx.items_summary}`;
      const sub = document.createElement("span");
      sub.className = "ledger-row-sub";
      sub.textContent = `${tx.intent} · ${tx.corrections_count} edits fixed · ${tx.status}`;
      main.append(strong, sub);

      const right = document.createElement("div");
      right.className = "ledger-row-right";
      const amt = document.createElement("span");
      amt.className = "balance-num";
      amt.textContent = formatInr(tx.amount_inr);
      right.appendChild(amt);

      row.append(main, right);
      auditList.appendChild(row);
    }
  }

  async function loadPresets() {
    const resp = await fetch("/api/presets");
    if (!resp.ok) return;
    const presets = await resp.json();
    presetRibbon.replaceChildren();
    for (const preset of presets) {
      const btn = document.createElement("button");
      btn.className = "preset-chip";
      btn.type = "button";
      btn.textContent = preset.label;
      btn.addEventListener("click", () => {
        transcriptInput.value = preset.transcript;
        parseCurrentTranscript();
      });
      presetRibbon.appendChild(btn);
    }
  }

  function toggleVoiceMic() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      micStateLabel.textContent = "BROWSER MIC UNAVAILABLE · USE WISPR FLOW OR PRESETS";
      transcriptInput.focus();
      return;
    }

    if (isListening && recognition) {
      recognition.stop();
      setMicUi(false);
      return;
    }

    recognition = new SpeechRecognition();
    recognition.lang = "en-IN";
    recognition.interimResults = true;
    recognition.continuous = false;

    recognition.onstart = () => setMicUi(true);
    recognition.onend = () => {
      setMicUi(false);
      if (transcriptInput.value.trim().length > 2) {
        parseCurrentTranscript();
      }
    };
    recognition.onerror = () => setMicUi(false);
    recognition.onresult = (event) => {
      let text = "";
      for (let i = 0; i < event.results.length; i++) {
        text += event.results[i][0].transcript + " ";
      }
      transcriptInput.value = text.trim();
      if (window.SutraAcousticScene) {
        window.SutraAcousticScene.setEnergy(0.92);
      }
    };
    recognition.start();
  }

  for (const btn of document.querySelectorAll(".studio-btn")) {
    btn.addEventListener("click", () => {
      for (const b of document.querySelectorAll(".studio-btn")) b.classList.remove("active");
      btn.classList.add("active");
      const theme = btn.getAttribute("data-theme-target") || "midnight-carbon";
      document.documentElement.setAttribute("data-theme", theme);
      if (window.SutraAcousticScene) window.SutraAcousticScene.setThemeColors(theme);
    });
  }

  for (const tab of document.querySelectorAll(".rail-tab")) {
    tab.addEventListener("click", () => {
      for (const t of document.querySelectorAll(".rail-tab")) t.classList.remove("active");
      for (const p of document.querySelectorAll(".tab-pane")) p.classList.add("hidden");
      tab.classList.add("active");
      const target = document.getElementById(`tab-${tab.getAttribute("data-tab")}`);
      if (target) target.classList.remove("hidden");
    });
  }

  transcriptInput.addEventListener("input", () => {
    clearTimeout(parseDebounceTimer);
    parseDebounceTimer = setTimeout(() => {
      if (transcriptInput.value.trim().length >= 8) {
        parseCurrentTranscript();
      }
    }, 550);
  });

  document.addEventListener("keydown", (evt) => {
    if (evt.code === "Space" && document.activeElement !== transcriptInput) {
      evt.preventDefault();
      toggleVoiceMic();
    }
  });

  micBtn.addEventListener("click", toggleVoiceMic);
  parseBtn.addEventListener("click", parseCurrentTranscript);
  confirmCommitBtn.addEventListener("click", commitCurrentParse);
  undoBtn.addEventListener("click", undoLast);
  speakAgainBtn.addEventListener("click", () => {
    if (currentParse) speakHinglish(currentParse.spoken_confirmation);
  });
  closeReceiptBtn.addEventListener("click", () => receiptPanel.classList.add("hidden"));

  loadPresets();
  loadDashboard();
})();
