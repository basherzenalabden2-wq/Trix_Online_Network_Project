const API_BASE =
  window.location.protocol === "file:"
    ? "http://127.0.0.1:8080"
    : window.location.origin;

const serverStatusEl = document.getElementById("serverStatus");
const kpiMatches = document.getElementById("kpiMatches");
const kpiTopPlayer = document.getElementById("kpiTopPlayer");
const kpiTotalRequests = document.getElementById("kpiTotalRequests");
const kpiPeakConn = document.getElementById("kpiPeakConn");
const leaderboardBody = document.getElementById("leaderboardBody");
const matchesBody = document.getElementById("matchesBody");
const searchPlayerInput = document.getElementById("searchPlayerInput");
const btnRefresh = document.getElementById("btnRefresh");
const btnClearResults = document.getElementById("btnClearResults");
const toastEl = document.getElementById("toast");

let cachedResults = [];
let lastOnlineState = null;
const domCache = new Map();

function setHtmlIfChanged(el, html) {
  if (!el || domCache.get(el) === html) return false;
  domCache.set(el, html);
  el.innerHTML = html;
  return true;
}

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.style.display = "block";
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => {
    toastEl.style.display = "none";
  }, 3000);
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function setOnlineStatus(online) {
  if (lastOnlineState === online) return;
  lastOnlineState = online;
  if (online) {
    serverStatusEl.classList.remove("offline");
    serverStatusEl.innerHTML = `<span class="dot"></span><span>متصل بالخادم</span>`;
  } else {
    serverStatusEl.classList.add("offline");
    serverStatusEl.innerHTML = `<span class="dot"></span><span>غير متصل بالخادم</span>`;
  }
}

function renderMatches(results) {
  const query = searchPlayerInput.value.trim().toLowerCase();
  const filtered = query
    ? results.filter(
        (m) =>
          (m.winner || "").toLowerCase().includes(query) ||
          (m.players || []).some((p) => (p.name || "").toLowerCase().includes(query))
      )
    : results;

  if (filtered.length === 0) {
    setHtmlIfChanged(matchesBody, `<tr><td colspan="5" style="text-align:center; color:var(--text-muted);">لا توجد مباريات مطابقة حالياً. العب مباراة في صفحة اللعبة لتُحفظ هنا تلقائياً!</td></tr>`);
    return;
  }

  const matchesHtml = filtered
    .map((m) => {
      const playersHtml = (m.players || [])
        .map((p) => {
          const cls = p.score >= 0 ? "score-pos" : "score-neg";
          return `<span class="player-chip"><strong>${escapeHtml(p.name)}</strong>: <span class="${cls}">${p.score}</span></span>`;
        })
        .join("");
      return `
        <tr>
          <td><code>${escapeHtml(m.match_id)}</code></td>
          <td>${escapeHtml(m.timestamp)}</td>
          <td>${escapeHtml(m.mode || "تركس")}</td>
          <td><span class="badge badge-gold">🏆 ${escapeHtml(m.winner)}</span></td>
          <td>${playersHtml}</td>
        </tr>
      `;
    })
    .join("");
  setHtmlIfChanged(matchesBody, matchesHtml);
}

function renderLeaderboard(board) {
  if (!board || board.length === 0) {
    setHtmlIfChanged(leaderboardBody, `<tr><td colspan="6" style="text-align:center; color:var(--text-muted);">لا توجد بيانات لاعبين بعد.</td></tr>`);
    kpiTopPlayer.textContent = "—";
    return;
  }

  kpiTopPlayer.textContent = board[0].name;
  const boardHtml = board
    .map((p, idx) => {
      const totalCls = p.total_score >= 0 ? "score-pos" : "score-neg";
      const medal = idx === 0 ? "🥇" : idx === 1 ? "🥈" : idx === 2 ? "🥉" : `#${idx + 1}`;
      return `
        <tr>
          <td><strong>${medal}</strong></td>
          <td><strong>${escapeHtml(p.name)}</strong></td>
          <td>${p.matches}</td>
          <td>${p.wins}</td>
          <td>${p.best_score}</td>
          <td class="${totalCls}">${p.total_score}</td>
        </tr>
      `;
    })
    .join("");
  setHtmlIfChanged(leaderboardBody, boardHtml);
}

async function loadAllData() {
  try {
    const [resResp, healthResp] = await Promise.all([
      fetch(`${API_BASE}/api/results`),
      fetch(`${API_BASE}/api/health`),
    ]);
    const resData = await resResp.json();
    const healthData = await healthResp.json();

    setOnlineStatus(true);
    cachedResults = resData.results || [];
    kpiMatches.textContent = cachedResults.length;
    kpiTotalRequests.textContent = healthData.stats?.total_requests ?? 0;
    kpiPeakConn.textContent = healthData.stats?.peak_concurrent_connections ?? 0;

    renderLeaderboard(resData.leaderboard || []);
    renderMatches(cachedResults);
  } catch (err) {
    setOnlineStatus(false);
  }
}

async function clearResults() {
  if (!confirm("هل أنت متأكد من مسح جميع النتائج المحفوظة؟")) return;
  try {
    await fetch(`${API_BASE}/api/results`, { method: "DELETE" });
    showToast("تم مسح سجل النتائج.");
    await loadAllData();
  } catch (err) {
    showToast("تعذّر الاتصال بالخادم.");
  }
}

searchPlayerInput.addEventListener("input", () => renderMatches(cachedResults));
btnRefresh.addEventListener("click", loadAllData);
btnClearResults.addEventListener("click", clearResults);

loadAllData();
setInterval(loadAllData, 3000);
