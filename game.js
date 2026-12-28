// ============================================
// Trix Online — Game Client (Jawaker-style UI)
// ============================================

const API_BASE =
  window.location.protocol === "file:"
    ? "http://127.0.0.1:8080"
    : window.location.origin;

const SUIT_SYMBOL = { S: "♠", H: "♥", D: "♦", C: "♣" };
const SUIT_NAME   = { S: "سبيت", H: "هارت", D: "دايموند", C: "كلوبز" };
const RED_SUITS = new Set(["H", "D"]);
const PLAYER_ICONS = ["👤", "🤖", "🎮", "🃏"];
const AVATAR_COLORS = ["#10b981", "#60a5fa", "#f59e0b", "#ef4444"];

let playerId = sessionStorage.getItem("trix_player_id") || null;
let playerName = sessionStorage.getItem("trix_player_name") || "";
let pollTimer = null;
let lastStateHash = "";
let lastOnlineState = null;
const domCache = new Map();

function setHtmlIfChanged(el, html) {
  if (!el || domCache.get(el) === html) return false;
  domCache.set(el, html);
  el.innerHTML = html;
  return true;
}

// ===== DOM Elements =====
const serverStatusEl    = document.getElementById("serverStatus");
const lobbySection      = document.getElementById("lobbySection");
const gameSection       = document.getElementById("gameSection");
const lobbyCountBadge   = document.getElementById("lobbyCountBadge");
const playersSlotsEl    = document.getElementById("playersSlots");
const playerNameInput   = document.getElementById("playerNameInput");
const gameModeSelect    = document.getElementById("gameModeSelect");
const btnJoin           = document.getElementById("btnJoin");
const btnAddBot         = document.getElementById("btnAddBot");
const btnStartGame      = document.getElementById("btnStartGame");
const btnResetGlobal    = document.getElementById("btnResetGlobal");
const btnFinishSave     = document.getElementById("btnFinishSave");
const btnPassTrix       = document.getElementById("btnPassTrix");

const contractLabelEl       = document.getElementById("contractLabel");
const contractDescEl        = document.getElementById("contractDesc");
const kingdomProgressEl     = document.getElementById("kingdomProgress");
const centerBoardEl         = document.getElementById("centerBoard");
const myHandTitleEl         = document.getElementById("myHandTitle");
const turnHintEl            = document.getElementById("turnHint");
const myHandCardsEl         = document.getElementById("myHandCards");
const remainingContractsEl  = document.getElementById("remainingContracts");
const toastEl               = document.getElementById("toast");

// Seat elements (positioned around the table)
const seatEls = {
  top:    document.getElementById("seatTop"),
  right:  document.getElementById("seatRight"),
  bottom: document.getElementById("seatBottom"),
  left:   document.getElementById("seatLeft"),
};

if (playerName) playerNameInput.value = playerName;

// ===== Utilities =====
function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.style.display = "block";
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => { toastEl.style.display = "none"; }, 3200);
}

function setOnlineStatus(online) {
  if (lastOnlineState === online) return;
  lastOnlineState = online;
  if (online) {
    serverStatusEl.classList.remove("offline");
    serverStatusEl.innerHTML = `<span class="dot"></span><span>متصل بالخادم</span>`;
  } else {
    serverStatusEl.classList.add("offline");
    serverStatusEl.innerHTML = `<span class="dot"></span><span>غير متصل</span>`;
  }
}

async function apiRequest(path, method = "GET", body = null) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body !== null) opts.body = JSON.stringify(body);
  const resp = await fetch(`${API_BASE}${path}`, opts);
  const data = await resp.json();
  if (!resp.ok || data.ok === false) throw new Error(data.error || "خطأ في الاتصال");
  return data;
}

// ===== Card Rendering =====
const FACE_RANKS = new Set(["J", "Q", "K", "A"]);

function renderCardHTML(card, extraClass = "") {
  const suit = card.slice(-1);
  const rank = card.slice(0, -1);
  const sym = SUIT_SYMBOL[suit] || suit;
  const redCls = RED_SUITS.has(suit) ? "red" : "";
  const faceCls = FACE_RANKS.has(rank) ? "face-card" : "";
  return `
    <div class="playing-card ${redCls} ${faceCls} ${extraClass}" data-card="${card}">
      <div class="card-top"><span>${rank}</span><span class="card-mini-suit">${sym}</span></div>
      <div class="card-center">${sym}</div>
      <div class="card-bottom"><span>${rank}</span><span class="card-mini-suit">${sym}</span></div>
    </div>`;
}

// ===== Seat Position Mapping =====
// Maps absolute player indices to relative positions around the table
// "me" is always at the bottom
function getRelativePositions(myIndex, totalPlayers) {
  // positions: 0=bottom(me), 1=right, 2=top, 3=left
  const positionNames = ["bottom", "right", "top", "left"];
  const mapping = {};
  for (let i = 0; i < totalPlayers; i++) {
    const offset = (i - (myIndex || 0) + totalPlayers) % totalPlayers;
    mapping[i] = positionNames[offset];
  }
  return mapping;
}

function renderSeatHTML(player, isCompact = false) {
  const icon = player.is_bot ? "🤖" : "👤";
  const turnCls = player.is_turn ? "is-turn" : "";
  const meCls = player.is_me ? "is-me" : "";
  const crown = player.is_owner ? `<span class="crown">👑</span>` : "";
  const meTag = player.is_me ? " (أنت)" : "";
  const scoreCls = player.score >= 0 ? "score-pos" : "score-neg";

  return `
    <div class="seat-inner ${turnCls} ${meCls}">
      <div class="seat-avatar">${icon}</div>
      <div class="seat-details">
        <div class="seat-name">${crown}${escapeHtml(player.name)}${meTag}</div>
        <div class="seat-score ${scoreCls}">${player.score} نقطة</div>
        <div class="seat-meta">
          <span>🃏 ${player.cards_count}</span>
          <span>الجولة: ${player.round_score}</span>
        </div>
      </div>
    </div>`;
}

// ===== State Rendering =====
function renderState(state) {
  const hash = JSON.stringify(state);
  if (hash === lastStateHash) return;
  lastStateHash = hash;

  if (state.phase === "lobby") {
    lobbySection.classList.remove("hidden");
    gameSection.classList.add("hidden");
    renderLobby(state);
  } else {
    lobbySection.classList.add("hidden");
    gameSection.classList.remove("hidden");
    renderGame(state);
  }
}

function renderLobby(state) {
  const count = state.players.length;
  lobbyCountBadge.textContent = `${count} / 4`;
  btnStartGame.disabled = count < 4;
  btnAddBot.disabled = count >= 4;

  let slotsHtml = "";
  for (let i = 0; i < 4; i++) {
    const p = state.players[i];
    if (p) {
      const icon = p.is_bot ? "🤖" : "👤";
      const tag = p.is_bot
        ? `<span class="badge badge-bot">بوت</span>`
        : p.is_me
        ? `<span class="badge badge-gold">أنت</span>`
        : `<span class="badge">لاعب</span>`;
      slotsHtml += `
        <div class="slot-card filled">
          <div style="display:flex;align-items:center;gap:8px;">
            <span style="font-size:1.3rem;">${icon}</span>
            <strong>${escapeHtml(p.name)}</strong>
          </div>
          ${tag}
        </div>`;
    } else {
      slotsHtml += `
        <div class="slot-card">
          <span style="color:var(--text-muted);">مقعد فارغ #${i + 1}</span>
          <span class="badge">بانتظار</span>
        </div>`;
    }
  }
  setHtmlIfChanged(playersSlotsEl, slotsHtml);
}

function renderGame(state) {
  // Kingdom progress with current kingdom owner name
  const curK = Math.min(state.kingdoms_completed + 1, state.total_kingdoms);
  const owner = state.players[state.kingdom_owner_idx];
  const ownerName = owner ? owner.name : "—";
  kingdomProgressEl.textContent = `👑 مملكة: ${ownerName} (${curK} / ${state.total_kingdoms})`;

  // Contract info
  if (state.current_contract) {
    contractLabelEl.textContent = `العقد: ${state.current_contract.name_ar}`;
    contractDescEl.textContent = state.current_contract.desc_ar;
  } else if (state.phase === "choose_contract") {
    const owner = state.players[state.kingdom_owner_idx];
    contractLabelEl.textContent = `اختيار العقد — ${owner ? owner.name : ""}`;
    contractDescEl.textContent = "يختار صاحب المملكة أحد العقود المتبقية.";
  } else if (state.phase === "game_over") {
    contractLabelEl.textContent = "🏆 انتهت المباراة!";
    contractDescEl.textContent = "تم حفظ النتيجة النهائية.";
  }

  // Render player seats around the table
  renderSeats(state);

  // Center board
  renderCenterBoard(state);

  // My hand
  renderMyHand(state);

  // Remaining contracts
  const contractsHtml = state.available_contracts.length > 0
    ? state.available_contracts
        .map(c => `<span class="badge badge-gold">${c.name_ar}</span>`)
        .join("")
    : `<span class="badge">اكتملت العقود</span>`;
  setHtmlIfChanged(remainingContractsEl, contractsHtml);
}

function renderSeats(state) {
  const positions = getRelativePositions(state.my_index, 4);
  const nextSeatHtml = { top: "", right: "", bottom: "", left: "" };

  state.players.forEach((p, idx) => {
    const pos = positions[idx];
    if (pos && pos in nextSeatHtml) {
      nextSeatHtml[pos] = renderSeatHTML(p);
    }
  });

  Object.entries(seatEls).forEach(([pos, el]) => {
    setHtmlIfChanged(el, nextSeatHtml[pos] || "");
  });
}

function renderCenterBoard(state) {
  let centerHtml = "";

  // --- Choose Contract ---
  if (state.phase === "choose_contract") {
    const owner = state.players[state.kingdom_owner_idx];
    const amOwner = state.my_index === state.kingdom_owner_idx;
    if (amOwner) {
      centerHtml = `
        <div style="font-weight:800; color:var(--gold); margin-bottom:4px; font-size:0.95rem;">
          أنت صاحب المملكة — اختر العقد:
        </div>
        <div class="contracts-grid">
          ${state.available_contracts.map(c => `
            <button class="contract-btn" onclick="chooseContract('${c.id}')">
              <strong>${c.name_ar}</strong>
              <small>${c.desc_ar}</small>
            </button>`).join("")}
        </div>`;
    } else {
      centerHtml = `
        <div style="text-align:center;">
          <div style="font-size:2rem; margin-bottom:8px;">👑</div>
          <h3 style="color:var(--gold); font-size:1rem;">بانتظار ${escapeHtml(owner ? owner.name : "")} لاختيار العقد</h3>
          <p style="color:var(--text-secondary); font-size:0.8rem; margin-top:4px;">سيتم التحديث تلقائياً</p>
        </div>`;
    }
    setHtmlIfChanged(centerBoardEl, centerHtml);
    return;
  }

  // --- Contract Summary ---
  if (state.phase === "contract_summary") {
    const last = state.contract_history[state.contract_history.length - 1];
    const owner = state.players[state.kingdom_owner_idx];
    const switchedKingdom = last && owner && last.kingdom_owner !== owner.name;
    const kingdomHint = switchedKingdom
      ? `<div style="font-size:0.85rem; color:var(--gold); margin-top:4px;">انتهت المملكة! الانتقال إلى مملكة: <strong>${escapeHtml(owner.name)}</strong> 👑</div>`
      : `<div style="font-size:0.82rem; color:var(--text-secondary); margin-top:4px;">ما زلنا في مملكة <strong>${escapeHtml(owner ? owner.name : "")}</strong> (متبقي ${state.available_contracts.length} عقود)</div>`;
    const rows = state.players
      .map(p => `<span class="player-chip"><strong>${escapeHtml(p.name)}</strong>: ${p.round_score} | ${p.score}</span>`)
      .join("");
    centerHtml = `
      <h3 style="color:var(--gold); font-size:1rem;">انتهى عقد ${last ? last.contract_name : ""}!</h3>
      ${kingdomHint}
      <div style="display:flex; flex-wrap:wrap; justify-content:center; gap:6px;">${rows}</div>
      <button class="btn btn-primary" onclick="nextContract()" style="margin-top:8px;">الانتقال للعقد التالي ▶</button>`;
    setHtmlIfChanged(centerBoardEl, centerHtml);
    return;
  }

  // --- Game Over ---
  if (state.phase === "game_over") {
    const sorted = [...state.players].sort((a, b) => b.score - a.score);
    const winner = sorted[0];
    centerHtml = `
      <div style="font-size:2.5rem; margin-bottom:4px;">🏆</div>
      <h2 style="color:var(--gold); font-size:1.1rem;">الفائز: ${escapeHtml(winner.name)} (${winner.score})</h2>
      <div style="display:flex; flex-wrap:wrap; justify-content:center; gap:6px;">
        ${sorted.map((p, i) => {
          const medal = i === 0 ? "🥇" : i === 1 ? "🥈" : i === 2 ? "🥉" : "#4";
          return `<span class="player-chip">${medal} <strong>${escapeHtml(p.name)}</strong>: ${p.score}</span>`;
        }).join("")}
      </div>
      <div style="display:flex; gap:8px; margin-top:10px; flex-wrap:wrap;">
        <a href="results.html" class="btn btn-gold">🏆 صفحة النتائج</a>
        <button class="btn btn-primary" onclick="resetRoom()">مباراة جديدة</button>
      </div>`;
    setHtmlIfChanged(centerBoardEl, centerHtml);
    return;
  }

  // --- Playing: Trix (4 vertical stacked columns by suit, Jawaker style) ---
  if (state.current_contract && state.current_contract.id === "trix") {
    const suits = ["S", "H", "D", "C"];
    centerHtml = `
      <div class="trix-board">
        ${suits.map(s => {
          const played = [...(state.trix_layout[s] || [])].reverse(); // من الأعلى (A) إلى الأسفل (2)
          const redCls = RED_SUITS.has(s) ? "red" : "";
          const stackHtml = played.length > 0
            ? played.map(r => {
                const jackCls = r === "J" ? "trix-jack" : "";
                return `
                  <div class="trix-stack-card ${redCls} ${jackCls}">
                    <div class="trix-card-head">
                      <span>${r}</span>
                      <span>${SUIT_SYMBOL[s]}</span>
                    </div>
                    <div class="trix-card-body">${SUIT_SYMBOL[s]}</div>
                  </div>`;
              }).join("")
            : `<div class="trix-empty-slot ${redCls}">J${SUIT_SYMBOL[s]}</div>`;
          return `
            <div class="trix-column">
              <div class="trix-col-header ${redCls}">${SUIT_SYMBOL[s]}</div>
              <div class="trix-stack">${stackHtml}</div>
            </div>`;
        }).join("")}
      </div>`;
    setHtmlIfChanged(centerBoardEl, centerHtml);
    return;
  }

  // --- Playing: Trick-based (Diamond / Jawaker layout in front of each seat) ---
  const positions = getRelativePositions(state.my_index, 4);
  const trickSlots = { top: "", right: "", bottom: "", left: "" };
  const winnerIdx = state.trick_clearing && state.last_trick ? state.last_trick.winner_idx : null;

  state.current_trick.forEach(item => {
    const pos = positions[item.player_idx];
    if (pos && pos in trickSlots) {
      const winCls = winnerIdx === item.player_idx ? "trick-winner-card" : "";
      trickSlots[pos] = `
        <div class="trick-item ${winCls}">
          ${renderCardHTML(item.card)}
        </div>`;
    }
  });

  const centerBadge = state.trick_clearing && state.last_trick
    ? `<div class="badge badge-gold trick-center-badge">
         🏆 ${escapeHtml(state.last_trick.winner_name)}
         ${state.last_trick.penalty ? ` (${state.last_trick.penalty})` : ""}
       </div>`
    : `<div class="trick-center-num">#${state.tricks_played + 1}</div>`;

  const lastInfo = !state.trick_clearing && state.last_trick
    ? `<div style="font-size:0.75rem; color:#a7f3d0; text-align:center;">
         آخر لطشة: <strong>${escapeHtml(state.last_trick.winner_name)}</strong>
         ${state.last_trick.penalty ? ` (${state.last_trick.penalty})` : ""}
       </div>`
    : "";

  centerHtml = `
    <div class="trick-diamond">
      <div class="trick-slot trick-top">${trickSlots.top}</div>
      <div class="trick-slot trick-left">${trickSlots.left}</div>
      <div class="trick-center">${centerBadge}</div>
      <div class="trick-slot trick-right">${trickSlots.right}</div>
      <div class="trick-slot trick-bottom">${trickSlots.bottom}</div>
    </div>
    ${lastInfo}`;
  setHtmlIfChanged(centerBoardEl, centerHtml);
}

function renderMyHand(state) {
  if (state.my_index === null || state.my_index === undefined) {
    myHandTitleEl.textContent = "وضع المشاهدة";
    turnHintEl.textContent = "مشاهد";
    turnHintEl.className = "badge";
    setHtmlIfChanged(myHandCardsEl, `<span style="color:var(--text-muted);">أنت تشاهد الطاولة</span>`);
    btnPassTrix.classList.add("hidden");
    return;
  }

  const me = state.players[state.my_index];
  myHandTitleEl.textContent = `أوراقك — ${me.name} (${state.my_hand.length})`;

  const isMyTurn = state.phase === "playing" && state.turn_idx === state.my_index;
  const activePlayer = state.players[state.turn_idx];

  if (state.phase === "playing") {
    turnHintEl.textContent = isMyTurn ? "🟢 دورك!" : `دور ${activePlayer ? activePlayer.name : "..."}`;
    turnHintEl.className = isMyTurn ? "badge badge-gold" : "badge";
  } else {
    turnHintEl.textContent = state.phase === "choose_contract" ? "اختيار العقد" : "—";
    turnHintEl.className = "badge";
  }

  const legalSet = new Set(state.legal_moves || []);
  if (isMyTurn && legalSet.has("PASS")) {
    btnPassTrix.classList.remove("hidden");
  } else {
    btnPassTrix.classList.add("hidden");
  }

  const handHtml = state.my_hand
    .map(c => {
      const canPlay = isMyTurn && legalSet.has(c);
      return renderCardHTML(c, canPlay ? "playable" : "disabled-card");
    })
    .join("");

  if (setHtmlIfChanged(myHandCardsEl, handHtml)) {
    myHandCardsEl.querySelectorAll(".playing-card.playable").forEach(el => {
      el.addEventListener("click", () => playCard(el.dataset.card));
    });
  }
}

// ===== API Actions =====
async function joinGame() {
  const name = playerNameInput.value.trim();
  if (!name) { showToast("يرجى كتابة اسمك أولاً."); return; }
  try {
    const res = await apiRequest("/api/join", "POST", { name });
    playerId = res.player_id;
    playerName = res.player_name;
    sessionStorage.setItem("trix_player_id", playerId);
    sessionStorage.setItem("trix_player_name", playerName);
    showToast(`أهلاً بك يا ${playerName}!`);
    renderState(res.state);
  } catch (err) { showToast(err.message); }
}

async function addBot() {
  try {
    const res = await apiRequest("/api/add_bot", "POST", {});
    showToast(`تمت إضافة ${res.bot}`);
    await fetchState();
  } catch (err) { showToast(err.message); }
}

async function startGame() {
  try {
    const res = await apiRequest("/api/start", "POST", {
      mode: gameModeSelect.value,
      player_id: playerId,
    });
    renderState(res.state);
  } catch (err) { showToast(err.message); }
}

window.chooseContract = async function (contractId) {
  try {
    const res = await apiRequest("/api/choose_contract", "POST", {
      player_id: playerId,
      contract: contractId,
    });
    renderState(res.state);
  } catch (err) { showToast(err.message); }
};

async function playCard(card) {
  try {
    const res = await apiRequest("/api/play", "POST", {
      player_id: playerId,
      card,
    });
    renderState(res.state);
  } catch (err) { showToast(err.message); }
}

window.nextContract = async function () {
  try {
    const res = await apiRequest("/api/next_contract", "POST", { player_id: playerId });
    renderState(res.state);
  } catch (err) { showToast(err.message); }
};

async function finishAndSave() {
  try {
    const res = await apiRequest("/api/finish_now", "POST", {});
    showToast("تم حفظ النتيجة!");
    renderState(res.state);
  } catch (err) { showToast(err.message); }
}

window.resetRoom = async function () {
  try {
    const res = await apiRequest("/api/reset", "POST", {});
    playerId = null;
    sessionStorage.removeItem("trix_player_id");
    showToast("تمت إعادة ضبط الغرفة.");
    renderState(res.state);
  } catch (err) { showToast(err.message); }
};

async function fetchState() {
  try {
    const query = playerId ? `?player_id=${encodeURIComponent(playerId)}` : "";
    const res = await apiRequest(`/api/state${query}`, "GET");
    setOnlineStatus(true);
    renderState(res.state);
  } catch (err) {
    setOnlineStatus(false);
  }
}

// ===== Event Bindings =====
btnJoin.addEventListener("click", joinGame);
playerNameInput.addEventListener("keydown", e => { if (e.key === "Enter") joinGame(); });
btnAddBot.addEventListener("click", addBot);
btnStartGame.addEventListener("click", startGame);
btnResetGlobal.addEventListener("click", window.resetRoom);
btnFinishSave.addEventListener("click", finishAndSave);
btnPassTrix.addEventListener("click", () => playCard("PASS"));

// ===== Start Polling =====
fetchState();
pollTimer = setInterval(fetchState, 400);
