// =====================================================================
// FarmEase – Supporting Every Step of Farmers
// Complete Modular Frontend Application Logic (public/app.js)
// =====================================================================

const AUTH_STORAGE_KEY = 'farmease_auth_session';
const AI_HISTORY_KEY = 'farmease_ai_history_v1';
const AI_LANG_KEY = 'farmease_ai_lang_v1';

let chartInstances = {};
let latestWeatherSnapshot = null;
let lastIrrigationPlan = null;
let mandiAllRows = [];
let allSchemesList = [];
let selectedSchemeCategory = 'All';
let schemeEligibilityMap = {};
let cameraStream = null;
let currentDiagnosticCropId = 'paddy';

// ─── Core Utilities ──────────────────────────────────────────
function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function getAuthSession() {
  try {
    const raw = localStorage.getItem(AUTH_STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch (e) {
    return null;
  }
}

function authHeaders(extra = {}) {
  const session = getAuthSession();
  const h = { ...extra };
  if (session && session.token) {
    h['Authorization'] = `Bearer ${session.token}`;
  }
  return h;
}

function showToast(message, isError = false) {
  const toast = document.getElementById('toast-notification');
  const msgEl = document.getElementById('toast-message');
  if (!toast || !msgEl) return;
  msgEl.textContent = message;
  toast.className = `fixed bottom-5 right-5 z-50 px-4 py-3 rounded-xl shadow-xl text-xs font-bold flex items-center gap-2 border ${isError
      ? 'bg-red-900 text-white border-red-700'
      : 'bg-emerald-900 text-white border-emerald-700'
    }`;
  toast.firstElementChild.textContent = isError ? '⚠️' : '✅';
  toast.classList.remove('hidden');
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => toast.classList.add('hidden'), 3600);
}

function renderChart(canvasId, config) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || typeof Chart === 'undefined') return;
  if (chartInstances[canvasId]) {
    chartInstances[canvasId].destroy();
  }
  chartInstances[canvasId] = new Chart(canvas, config);
}

// ─── Tab Navigation ──────────────────────────────────────────
function switchTab(tabId) {
  document.querySelectorAll('.tab-content').forEach(el => {
    el.classList.add('hidden');
    el.classList.remove('block');
  });

  const target = document.getElementById('tab-' + tabId);
  if (target) {
    target.classList.remove('hidden');
    target.classList.add('block');
  }

  document.querySelectorAll('.nav-btn').forEach(btn => {
    btn.classList.remove('bg-emerald-50', 'text-emerald-700', 'font-bold');
    if (btn.id === 'nav-' + tabId) {
      btn.classList.add('bg-emerald-50', 'text-emerald-700', 'font-bold');
    }
  });

  if (tabId === 'dashboard') loadDashboardStats();
  if (tabId === 'weather') fetchWeatherForecast();
  if (tabId === 'irrigation') loadIrrigationLogs();
  if (tabId === 'marketplace') { renderWasteListings(); loadWasteOrders(); }
  if (tabId === 'mandi') loadMandiPrices(false);
  if (tabId === 'finance') loadFinanceData();
  if (tabId === 'community') loadCommunityPosts();
  if (tabId === 'schemes') loadSchemes();
  if (tabId === 'notifications') loadNotifications();
  if (tabId === 'user-dashboard') loadUserDashboard();
  if (tabId === 'admin') loadAdminOverview();

  if (typeof lucide !== 'undefined') lucide.createIcons();
}

// ─── Auth UI & Logout ────────────────────────────────────────
function logoutSession() {
  const session = getAuthSession();
  if (session && session.token) {
    fetch('/api/auth/logout', { method: 'POST', headers: authHeaders() }).catch(() => { });
  }
  localStorage.removeItem(AUTH_STORAGE_KEY);
  renderAuthUI();
  switchTab('dashboard');
  loadNotifications();
  showToast('Logged out successfully.');
}

function renderAuthUI() {
  const container = document.getElementById('auth-header-controls');
  const adminBtn = document.getElementById('nav-admin');
  const userHubBtn = document.getElementById('nav-user-dashboard');
  if (!container) return;

  const session = getAuthSession();
  if (!session) {
    if (adminBtn) adminBtn.classList.add('hidden');
    if (userHubBtn) userHubBtn.classList.add('hidden');
    container.innerHTML = `
      <a href="/user-login" class="bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 rounded-xl text-xs font-bold shadow-sm transition whitespace-nowrap">👤 User Login</a>
      <a href="/admin-login" class="bg-slate-900 hover:bg-slate-800 text-white px-3 py-1.5 rounded-xl text-xs font-bold shadow-sm transition whitespace-nowrap">🛡️ Admin Login</a>
    `;
    return;
  }

  const isAdmin = session.role === 'admin';
  if (adminBtn) adminBtn.classList.toggle('hidden', !isAdmin);
  if (userHubBtn) userHubBtn.classList.remove('hidden');

  container.innerHTML = `
    <div class="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-xl text-xs font-bold border ${isAdmin ? 'bg-indigo-50 text-indigo-900 border-indigo-200' : 'bg-emerald-50 text-emerald-900 border-emerald-200'}">
      <span>${isAdmin ? '🛡️' : '👨‍🌾'}</span>
      <span class="max-w-[110px] truncate">${escapeHtml(session.name)}</span>
      <span class="px-1.5 py-0.5 rounded text-[10px] uppercase ${isAdmin ? 'bg-indigo-600 text-white' : 'bg-emerald-600 text-white'}">${isAdmin ? 'Admin' : 'User'}</span>
    </div>
    <button type="button" onclick="logoutSession()" class="bg-slate-100 hover:bg-red-50 hover:text-red-700 text-slate-700 px-3 py-1.5 rounded-xl text-xs font-bold border border-slate-200 transition">Logout</button>
  `;

  const adminDetails = document.getElementById('admin-banner-details');
  if (adminDetails && isAdmin) {
    adminDetails.textContent = `Logged in as ${session.name} • Email: ${session.email || 'Admin'} • Role: Administrator`;
  }
}

let lastDashWeatherAt = 0;

// ─── Dashboard Stats, Charts & Weather Snapshot ──────────────
async function loadDashboardStats(forceWeather = false) {
  try {
    const res = await fetch('/api/dashboard/stats');
    if (res.ok) {
      const data = await res.json();
      document.getElementById('stat-farmers').textContent = data.registeredFarmers ?? 0;
      document.getElementById('stat-listings').textContent = data.activeListings ?? 0;
      document.getElementById('stat-orders').textContent = data.wasteOrders ?? 0;
      document.getElementById('stat-ai-queries').textContent = data.aiQueries ?? 0;
      document.getElementById('stat-community').textContent = data.communityPosts ?? 0;

      const actBox = document.getElementById('dash-recent-activities');
      const acts = data.recentActivities || [];
      if (actBox) {
        actBox.innerHTML = acts.length
          ? acts.map(a => `
              <div class="p-2.5 rounded-xl bg-slate-50 border border-slate-100 flex justify-between gap-2">
                <div class="min-w-0">
                  <div class="font-bold text-slate-800 truncate">${escapeHtml(a.actor_name)} <span class="text-[10px] font-semibold text-emerald-700">(${escapeHtml(a.action)})</span></div>
                  <div class="text-[11px] text-slate-500 truncate">${escapeHtml(a.details || '')}</div>
                </div>
                <span class="text-[10px] text-slate-400 shrink-0">${escapeHtml((a.created_at || '').slice(0, 16))}</span>
              </div>
            `).join('')
          : '<div class="text-slate-400 py-4 text-center">No recent activities yet.</div>';
      }

      const cats = data.listingCategories || [];
      if (cats.length > 0) {
        renderChart('dash-listings-chart', {
          type: 'doughnut',
          data: {
            labels: cats.map(c => c.category),
            datasets: [{
              data: cats.map(c => c.count),
              backgroundColor: ['#16a34a', '#d97706', '#0ea5e9', '#8b5cf6', '#ec4899', '#14b8a6']
            }]
          },
          options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, font: { size: 11 } } } } }
        });
      }
    }
  } catch (e) {
    console.warn('Dashboard stats error:', e);
  }

  // Dashboard Mandi snapshot chart
  try {
    const mr = await fetch('/api/mandi-prices');
    if (mr.ok) {
      const md = await mr.json();
      const top = (md.prices || []).slice(0, 6);
      if (top.length > 0) {
        renderChart('dash-mandi-chart', {
          type: 'bar',
          data: {
            labels: top.map(p => p.crop.split(' ')[0]),
            datasets: [{
              label: 'Modal Price (₹/Qtl)',
              data: top.map(p => p.modal_price || p.price),
              backgroundColor: '#16a34a',
              borderRadius: 6
            }]
          },
          options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } }
        });
      }
    }
  } catch (e) { }

  // Dashboard weather overview (cached 2 minutes to avoid redundant API calls on tab switches)
  const session = getAuthSession();
  const city = session?.village?.split(',')[0]?.trim() || 'Karnal';
  const wBody = document.getElementById('dash-weather-body');
  if (wBody && (forceWeather || !latestWeatherSnapshot || (Date.now() - lastDashWeatherAt > 120000))) {
    try {
      const wr = await fetch(`/api/weather/forecast?city=${encodeURIComponent(city)}`);
      const wd = await wr.json();
      if (wr.ok && wd.available) {
        latestWeatherSnapshot = wd;
        lastDashWeatherAt = Date.now();
        wBody.innerHTML = `
          <div class="flex items-center justify-between">
            <div>
              <div class="text-2xl font-extrabold">${wd.current.icon} ${wd.current.temperature}°C</div>
              <div class="text-[11px] text-emerald-100">${escapeHtml(wd.location)} • ${escapeHtml(wd.current.condition)}</div>
            </div>
            <div class="text-right text-[11px] text-emerald-100 space-y-0.5">
              <div>💧 Humidity: ${wd.current.humidity}%</div>
              <div>💨 Wind: ${wd.current.windSpeed} km/h</div>
              <div>🌧️ Rain: ${wd.current.rainProb}%</div>
            </div>
          </div>
          ${wd.alerts?.length ? `<div class="mt-2 px-2.5 py-1.5 rounded-lg bg-amber-500/20 border border-amber-300/40 text-amber-100 font-bold text-[11px]">⚠️ ${escapeHtml(wd.alerts[0].title)}</div>` : ''}
        `;
      } else {
        wBody.innerHTML = `<div class="text-[11px] text-emerald-100">Live weather unavailable offline. Open the Weather tab to retry with your location.</div>`;
      }
    } catch (e) {
      wBody.innerHTML = `<div class="text-[11px] text-emerald-100">Weather service unreachable right now.</div>`;
    }
  }
}

// ─── KISAN AI Assistant (5 Languages + Voice Input + TTS + History) ──
function loadAiChatHistory() {
  const langSelect = document.getElementById('ai-lang-select');
  const savedLang = localStorage.getItem(AI_LANG_KEY) || 'en';
  if (langSelect) langSelect.value = savedLang;

  const container = document.getElementById('chat-messages');
  if (!container) return;
  container.innerHTML = '';

  let history = [];
  try {
    history = JSON.parse(localStorage.getItem(AI_HISTORY_KEY) || '[]');
  } catch (e) { history = []; }

  if (!Array.isArray(history) || history.length === 0) {
    appendChatMessage(
      "**Namaste! Welcome to FarmEase KISAN AI**\nAsk me in English, Telugu, Hindi, Tamil, or Punjabi about crop cultivation, fertilizers, pests, irrigation, waste monetization, or government schemes.",
      'bot',
      null,
      false
    );
    return;
  }
  history.forEach(item => appendChatMessage(item.text, item.sender, item.card || null, false));
}

function saveAiLanguage() {
  const val = document.getElementById('ai-lang-select')?.value || 'en';
  localStorage.setItem(AI_LANG_KEY, val);
  showToast(`AI language set to ${val.toUpperCase()}`);
}

function persistChatItem(text, sender, card = null) {
  try {
    const history = JSON.parse(localStorage.getItem(AI_HISTORY_KEY) || '[]');
    history.push({ text, sender, card });
    localStorage.setItem(AI_HISTORY_KEY, JSON.stringify(history.slice(-30)));
  } catch (e) { }
}

async function handleChatSubmit(e) {
  if (e) e.preventDefault();
  const input = document.getElementById('chat-input');
  const query = input.value.trim();
  if (!query) return;

  const lang = document.getElementById('ai-lang-select')?.value || 'en';
  const session = getAuthSession();
  appendChatMessage(query, 'user', null, true);
  input.value = '';

  const modeLabel = document.getElementById('ai-mode-label');
  if (modeLabel) modeLabel.textContent = 'Thinking...';

  try {
    const history = JSON.parse(localStorage.getItem(AI_HISTORY_KEY) || '[]')
      .slice(-8)
      .map(h => ({ role: h.sender === 'user' ? 'user' : 'assistant', content: h.text }));

    const res = await fetch('/api/assistant', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        message: query,
        lang,
        history,
        profile: session ? { name: session.name, village: session.village } : {}
      })
    });
    const data = await res.json();
    const reply = data.reply || data.response || data.error || 'No response received.';
    appendChatMessage(reply, 'bot', data.card || null, true);
    if (modeLabel) {
      modeLabel.textContent = data.ai_live ? 'Live Cloud AI (Groq)' : 'Verified Agronomy Advisory';
    }
  } catch (err) {
    appendChatMessage('Unable to reach the FarmEase backend right now. Please ensure the server is running.', 'bot', null, true);
    if (modeLabel) modeLabel.textContent = 'Connection Error';
  }
}

function sendQuickPrompt(promptText) {
  const input = document.getElementById('chat-input');
  if (input) {
    input.value = promptText;
    handleChatSubmit();
  }
}

function appendChatMessage(text, sender, card = null, save = true) {
  const container = document.getElementById('chat-messages');
  if (!container) return;
  const div = document.createElement('div');
  div.className = sender === 'user' ? 'flex justify-end' : 'flex items-start gap-2.5';

  if (sender === 'user') {
    div.innerHTML = `<div class="bg-emerald-600 text-white rounded-2xl rounded-tr-none px-4 py-2.5 max-w-lg shadow-sm font-medium text-xs sm:text-sm">${escapeHtml(text)}</div>`;
  } else {
    const safeId = 'tts-' + Date.now() + '-' + Math.floor(Math.random() * 1000);
    let innerHtml = '';
    if (card && card.steps) {
      innerHtml = `
        <div class="font-extrabold text-emerald-900 text-sm">${escapeHtml(card.title)}</div>
        <div class="text-xs text-slate-600 mt-0.5 mb-2">${escapeHtml(card.summary)}</div>
        <ul class="list-disc ml-4 space-y-1 text-xs text-slate-700">${card.steps.map(s => `<li>${escapeHtml(s)}</li>`).join('')}</ul>
      `;
    } else {
      innerHtml = `<div class="text-xs sm:text-sm text-slate-800 leading-relaxed">${escapeHtml(text).replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>').replace(/\n/g, '<br>')}</div>`;
    }

    div.innerHTML = `
      <div class="w-8 h-8 rounded-full bg-emerald-600 text-white flex items-center justify-center shrink-0 text-sm">🌾</div>
      <div class="bg-white border border-slate-200 rounded-2xl rounded-tl-none p-3.5 max-w-2xl shadow-sm space-y-2">
        ${innerHtml}
        <div class="flex justify-end pt-1 border-t border-slate-100">
          <button type="button" id="${safeId}" class="text-[11px] font-bold text-emerald-700 hover:underline">🔊 Listen</button>
        </div>
      </div>
    `;
    div.querySelector('#' + safeId).addEventListener('click', () => speakText(text));
  }

  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
  if (save) persistChatItem(text, sender, card);
}

function clearChat() {
  localStorage.removeItem(AI_HISTORY_KEY);
  loadAiChatHistory();
  showToast('Chat history cleared.');
}

function speakText(text) {
  if (!('speechSynthesis' in window)) {
    showToast('Text-to-speech is not supported in this browser.', true);
    return;
  }
  window.speechSynthesis.cancel();
  const clean = String(text || '').replace(/\*\*/g, '');
  const utter = new SpeechSynthesisUtterance(clean);
  const lang = document.getElementById('ai-lang-select')?.value || 'en';
  const langMap = { en: 'en-IN', hi: 'hi-IN', te: 'te-IN', ta: 'ta-IN', pa: 'pa-IN' };
  utter.lang = langMap[lang] || 'en-IN';
  window.speechSynthesis.speak(utter);
}

function stopSpeaking() {
  if ('speechSynthesis' in window) window.speechSynthesis.cancel();
}

function startVoiceInput() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    showToast('Voice input is not supported in this browser (try Chrome or Edge).', true);
    return;
  }
  const btn = document.getElementById('voice-input-btn');
  const rec = new SpeechRec();
  const lang = document.getElementById('ai-lang-select')?.value || 'en';
  const langMap = { en: 'en-IN', hi: 'hi-IN', te: 'te-IN', ta: 'ta-IN', pa: 'pa-IN' };
  rec.lang = langMap[lang] || 'en-IN';
  rec.interimResults = false;
  if (btn) btn.textContent = '🔴';
  rec.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    const input = document.getElementById('chat-input');
    if (input) input.value = transcript;
    if (btn) btn.textContent = '🎤';
  };
  rec.onerror = () => {
    if (btn) btn.textContent = '🎤';
    showToast('Could not capture voice input. Check microphone permissions.', true);
  };
  rec.onend = () => { if (btn) btn.textContent = '🎤'; };
  rec.start();
}

// ─── Crop & Soil Advisory + Comparison + Recommender ─────────
const CROP_GUIDES = [
  {
    id: 'paddy', name: 'Paddy (Rice)', emoji: '🌾', season: 'Kharif', duration: '120–145 Days',
    expectedYield: '22–28 Qtl/Acre', seedRateKgPerAcre: 12, waterLitersPerAcre: 4800000,
    waterSummary: '1,200 mm total (~48 Lakh L/acre)', npkPerAcre: '48 kg N : 24 kg P2O5 : 16 kg K2O + 4 Tons FYM',
    howToGrow: {
      sowingWindow: 'June – July (Nursery transplanting at 21–25 days)',
      seedAndSpacing: '10–12 kg/acre (transplanted) • Spacing: 20 × 15 cm',
      fertilizerPlan: 'Basal: Full P & K + 1/3rd Urea + Zinc Sulphate (10 kg/acre). Split remaining Urea at tillering & panicle initiation.',
      harvesting: 'Harvest when 80–85% spikelets turn golden yellow. Bale straw instead of burning.'
    },
    soilBasics: { idealSoil: 'Clay Loam, Silty Clay & Alluvial Soil', phRange: '5.5 – 7.0', landPrep: '2–3 summer ploughings, Dhaincha green manuring, puddling & leveling.' },
    waterSchedule: { method: 'Alternate Wetting & Drying (AWD) / Shallow Flooding', criticalStages: 'Transplanting, Tillering, Panicle Initiation, Flowering', irrigations: 'Keep 2–5 cm water; drain 10–15 days before harvest.' },
    pesticides: { majorPests: 'Stem Borer, BPH, Bacterial Leaf Blight, Blast', organicControl: 'Pseudomonas @ 10g/L, Neem Oil 1500 ppm @ 3–5ml/L, Trichogramma @ 50,000/acre.', chemicalControl: 'Chlorantraniliprole 18.5% SC @ 0.3ml/L; Tricyclazole 75% WP @ 0.6g/L (Blast).' }
  },
  {
    id: 'wheat', name: 'Wheat', emoji: '🌿', season: 'Rabi', duration: '125–140 Days',
    expectedYield: '18–24 Qtl/Acre', seedRateKgPerAcre: 40, waterLitersPerAcre: 1800000,
    waterSummary: '450 mm total (~18 Lakh L/acre)', npkPerAcre: '48 kg N : 24 kg P2O5 : 16 kg K2O + 3 Tons FYM',
    howToGrow: {
      sowingWindow: 'November 1 – November 25',
      seedAndSpacing: '40 kg/acre (Zero-Till / Seed Drill) • Row spacing: 20–22.5 cm',
      fertilizerPlan: 'Basal: 1/2 N + Full DAP & MOP. Remaining 1/2 Urea after 1st irrigation (21 DAS).',
      harvesting: 'Harvest when grain is hard (<14% moisture) and straw turns dry golden.'
    },
    soilBasics: { idealSoil: 'Well-drained Alluvial Loam & Clay Loam', phRange: '6.5 – 7.5', landPrep: 'Happy Seeder / Zero-Till drill directly into paddy stubble to retain moisture.' },
    waterSchedule: { method: 'Check Basin / Sprinkler Irrigation (5–6 irrigations)', criticalStages: 'CRI (21 DAS), Tillering (45 DAS), Jointing, Flowering, Milk/Dough', irrigations: 'Apply 6–7 cm water per irrigation; avoid heavy water in March winds.' },
    pesticides: { majorPests: 'Yellow Rust, Loose Smut, Aphids, Termites', organicControl: 'Seed treatment with Trichoderma @ 5g/kg; sour buttermilk @ 50ml/L or Neem Oil @ 3ml/L.', chemicalControl: 'Propiconazole 25% EC @ 1ml/L (Yellow Rust); Thiamethoxam 25% WG @ 0.25g/L (Aphids).' }
  },
  {
    id: 'cotton', name: 'Cotton', emoji: '🧶', season: 'Kharif', duration: '150–180 Days',
    expectedYield: '10–14 Qtl/Acre', seedRateKgPerAcre: 1, waterLitersPerAcre: 2800000,
    waterSummary: '700 mm total (~28 Lakh L/acre)', npkPerAcre: '40 kg N : 20 kg P2O5 : 20 kg K2O + 5 Tons FYM',
    howToGrow: {
      sowingWindow: 'May – June (Irrigated) or Monsoon Onset',
      seedAndSpacing: '1 kg/acre (Bt Hybrid) • Spacing: 90 × 60 cm',
      fertilizerPlan: 'Basal: Full P + 1/4th N & K. Split remaining N & K at 30, 60, 90 DAS.',
      harvesting: 'Pick dry burst bolls in clean morning hours; shred stalks for briquettes.'
    },
    soilBasics: { idealSoil: 'Deep Black Cotton Soil (Vertisol) & Medium Loam', phRange: '6.5 – 8.0', landPrep: 'Ridge-and-furrow formation for monsoon drainage.' },
    waterSchedule: { method: 'Drip Irrigation (saves ~45% water) or Furrow', criticalStages: 'Square Formation, Peak Flowering, Boll Development', irrigations: '6–8 irrigations; stop watering when 35% bolls open.' },
    pesticides: { majorPests: 'Pink Bollworm, Whitefly, Thrips, Jassids', organicControl: 'Pheromone traps @ 5/ac, Yellow sticky traps @ 8/ac, Neem Oil @ 5ml/L.', chemicalControl: 'Emamectin Benzoate 5% SG @ 0.5g/L (Bollworm); Flonicamid 50% WG @ 0.3g/L (Whitefly).' }
  },
  {
    id: 'sugarcane', name: 'Sugarcane', emoji: '🎋', season: 'Annual', duration: '10–12 Months',
    expectedYield: '40–55 Tons/Acre', seedRateKgPerAcre: 2800, waterLitersPerAcre: 7200000,
    waterSummary: '1,800 mm total (~72 Lakh L/acre)', npkPerAcre: '100 kg N : 32 kg P2O5 : 32 kg K2O + 8 Tons FYM',
    howToGrow: {
      sowingWindow: 'Feb–March (Spring) or Oct–Nov (Autumn)',
      seedAndSpacing: '2.5–3 Tons setts/acre • Paired row spacing: 90–120 cm',
      fertilizerPlan: 'Basal: Full P + 1/3rd N & K. Remaining N at 45 & 90 DAP before earthing-up.',
      harvesting: 'Harvest at 10–12 months (Brix 18–20%); mulch cane trash.'
    },
    soilBasics: { idealSoil: 'Deep Well-Drained Loamy & Clay Loam', phRange: '6.5 – 7.5', landPrep: 'Deep subsoiling + 2 harrowings + inter-row trash mulching.' },
    waterSchedule: { method: 'Subsurface Paired-Row Drip (saves 40–50% water)', criticalStages: 'Germination (0–35 DAP), Tillering (35–100 DAP), Grand Growth', irrigations: 'Every 7–10 days summer; stop 25 days before harvest.' },
    pesticides: { majorPests: 'Early Shoot Borer, Top Borer, Red Rot', organicControl: 'Trichoderma sett dip @ 10g/L; Trichogramma @ 20,000/ac; Neem cake @ 100 kg/ac.', chemicalControl: 'Carbendazim 50% WP @ 1g/L (Red Rot dip); Chlorantraniliprole 0.4% GR @ 4 kg/ac.' }
  },
  {
    id: 'maize', name: 'Maize (Corn)', emoji: '🌽', season: 'Kharif / Rabi', duration: '95–110 Days',
    expectedYield: '20–26 Qtl/Acre', seedRateKgPerAcre: 8, waterLitersPerAcre: 2000000,
    waterSummary: '500 mm total (~20 Lakh L/acre)', npkPerAcre: '48 kg N : 24 kg P2O5 : 16 kg K2O + 4 Tons FYM',
    howToGrow: {
      sowingWindow: 'June–July (Kharif) or Oct–Nov (Rabi)',
      seedAndSpacing: '8 kg/acre • Spacing: 60 × 20 cm on ridges',
      fertilizerPlan: 'Basal: 1/3rd N + Full P & K + Zinc (10 kg/acre). Remaining N at 30 & 50 DAS.',
      harvesting: 'Harvest when husks dry brown and black layer forms at kernel base.'
    },
    soilBasics: { idealSoil: 'Well-Drained Sandy Loam to Silty Loam', phRange: '6.0 – 7.5', landPrep: 'Ridge-and-furrow sowing prevents waterlogging.' },
    waterSchedule: { method: 'Furrow or Drip Irrigation', criticalStages: 'Knee-high (30 DAS), Tasseling & Silking, Grain Filling', irrigations: 'Never allow standing water > 24 hours.' },
    pesticides: { majorPests: 'Fall Armyworm, Stem Borer, Leaf Blight', organicControl: 'Sand+Lime (9:1) or Azadirachtin 1500 ppm @ 5ml/L into whorl.', chemicalControl: 'Emamectin Benzoate 5% SG @ 0.4g/L or Spinetoram 11.7% SC @ 0.5ml/L.' }
  },
  {
    id: 'soybean', name: 'Soybean', emoji: '🫘', season: 'Kharif', duration: '95–105 Days',
    expectedYield: '8–12 Qtl/Acre', seedRateKgPerAcre: 28, waterLitersPerAcre: 1600000,
    waterSummary: '400 mm total (~16 Lakh L/acre)', npkPerAcre: '10 kg N : 28 kg P2O5 : 12 kg K2O + Rhizobium',
    howToGrow: {
      sowingWindow: 'Mid-June to Early July',
      seedAndSpacing: '28 kg/acre • 45 × 5 cm Broad Bed & Furrow',
      fertilizerPlan: 'Treat seed with Rhizobium + PSB @ 5g/kg; basal DAP + Sulphur (10 kg/acre).',
      harvesting: 'Harvest when 90% pods turn tan/brown and rattle.'
    },
    soilBasics: { idealSoil: 'Well-Drained Black Clay Loam', phRange: '6.0 – 7.2', landPrep: 'Broad Bed & Furrow (BBF) protects against both drought and excess rain.' },
    waterSchedule: { method: 'Rainfed + Protective Sprinkler', criticalStages: 'Emergence, Flowering (40 DAS), Pod Filling (65 DAS)', irrigations: 'Ensure field channels drain monsoon excess promptly.' },
    pesticides: { majorPests: 'Girdle Beetle, Caterpillars, Yellow Mosaic', organicControl: 'Bird perches @ 10/ac, Yellow sticky traps, Neem Oil @ 3ml/L.', chemicalControl: 'Thiamethoxam + Lambda Cyhalothrin @ 0.3ml/L; Chlorantraniliprole @ 0.3ml/L.' }
  },
  {
    id: 'mustard', name: 'Mustard (Sarson)', emoji: '🌼', season: 'Rabi', duration: '115–135 Days',
    expectedYield: '8–11 Qtl/Acre', seedRateKgPerAcre: 2, waterLitersPerAcre: 1100000,
    waterSummary: '280 mm total (~11 Lakh L/acre)', npkPerAcre: '32 kg N : 16 kg P2O5 : 12 kg K2O + 15 kg Sulphur',
    howToGrow: {
      sowingWindow: 'October 10 – November 10',
      seedAndSpacing: '1.5–2 kg/acre • Spacing: 35 × 12 cm',
      fertilizerPlan: 'Apply SSP or Bentonite Sulphur @ 15 kg/acre for oil content + split Urea.',
      harvesting: 'Harvest when 75–80% siliquae turn yellow to avoid shattering.'
    },
    soilBasics: { idealSoil: 'Light Sandy Loam to Medium Loam', phRange: '6.5 – 7.8', landPrep: 'Fine tilth seedbed with planking to hold moisture at 2–3 cm depth.' },
    waterSchedule: { method: 'Light Border Strip / Sprinkler (2–3 irrigations)', criticalStages: 'Pre-flowering (30 DAS) and Pod Filling (65 DAS)', irrigations: 'Avoid heavy flooding to prevent White Rust.' },
    pesticides: { majorPests: 'Mustard Aphid, White Rust, Alternaria Blight', organicControl: 'Yellow sticky traps @ 6/ac, Neem Oil @ 5ml/L, Verticillium lecanii @ 5g/L.', chemicalControl: 'Imidacloprid 17.8% SL @ 0.3ml/L (after 4 PM to protect bees); Metalaxyl+Mancozeb @ 2g/L.' }
  },
  {
    id: 'tomato', name: 'Tomato & Chilli', emoji: '🍅', season: 'Vegetable / Cash', duration: '110–130 Days',
    expectedYield: '120–160 Qtl/Acre', seedRateKgPerAcre: 0.15, waterLitersPerAcre: 2400000,
    waterSummary: '600 mm total (~24 Lakh L/acre)', npkPerAcre: '50 kg N : 30 kg P2O5 : 30 kg K2O + 8 Tons FYM',
    howToGrow: {
      sowingWindow: 'Jun–Jul, Oct–Nov, Jan–Feb (Pro-tray nursery 25–28 days)',
      seedAndSpacing: '150 g/acre • Raised beds, 90 × 45 cm',
      fertilizerPlan: '8 Tons FYM + Neem cake + drip fertigation (19:19:19, 13:0:45, Calcium Nitrate).',
      harvesting: 'Stake at 30 DAT; harvest at pink/breaker stage for transport.'
    },
    soilBasics: { idealSoil: 'Well-Drained Sandy/Red Loam Rich in Organic Matter', phRange: '6.0 – 7.0', landPrep: '20 cm raised beds with mulch + drip laterals.' },
    waterSchedule: { method: 'Drip Irrigation with Mulching', criticalStages: 'Establishment, Flowering, Fruit Sizing', irrigations: '30–45 min drip every 1–2 days; avoid overhead evening watering.' },
    pesticides: { majorPests: 'Fruit Borer, Thrips, Whitefly Leaf Curl, Early Blight', organicControl: 'Blue/Yellow sticky traps @ 10/ac, Neem Oil @ 3ml/L, Trichoderma drench @ 5g/L.', chemicalControl: 'Spinosad 45% SC @ 0.3ml/L (Borer/Thrips); Mancozeb @ 2.5g/L (Blight).' }
  }
];

const SOIL_BASICS = [
  { name: 'Alluvial Soil', emoji: '🏞️', ph: '6.5 – 7.8', retention: 'Balanced drainage & retention', bestCrops: 'Paddy, Wheat, Sugarcane, Maize', tip: 'Rich in Potash; supplement N splits & Zinc Sulphate.' },
  { name: 'Black Cotton (Vertisol)', emoji: '🖤', ph: '7.0 – 8.4', retention: 'High moisture retention; cracks dry', bestCrops: 'Cotton, Soybean, Gram, Wheat', tip: 'Use raised beds for drainage; Gypsum if pH > 8.2.' },
  { name: 'Red & Yellow Soil', emoji: '🧱', ph: '5.5 – 6.8', retention: 'Moderate to low; drains fast', bestCrops: 'Groundnut, Millets, Chilli, Tomato', tip: 'Apply FYM/compost + drip irrigation & mulching.' },
  { name: 'Laterite Soil', emoji: '🟠', ph: '4.8 – 6.0', retention: 'Porous & acidic', bestCrops: 'Coconut, Cashew, Banana, Tapioca', tip: 'Apply Agricultural Lime (200–300 kg/ac) + FYM.' },
  { name: 'Sandy Loam Soil', emoji: '🏖️', ph: '6.5 – 7.8', retention: 'Fast drainage; dries fast', bestCrops: 'Mustard, Bajra, Groundnut, Melons', tip: 'Frequent light drip/sprinkler + straw mulch.' }
];

let selectedCropSeason = 'All';
let activeCropId = 'paddy';

function renderCropSeasonFilters() {
  const container = document.getElementById('crop-season-filters');
  if (!container) return;
  const seasons = ['All', 'Kharif', 'Rabi', 'Annual', 'Vegetable / Cash'];
  container.innerHTML = seasons.map(s => `
    <button type="button" onclick="setCropSeason('${s}')"
      class="px-3 py-1.5 rounded-full text-xs font-bold border transition ${selectedCropSeason === s ? 'bg-emerald-600 text-white border-emerald-600 shadow-sm' : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-emerald-50'}">
      ${escapeHtml(s)}
    </button>
  `).join('');
}

function setCropSeason(season) {
  selectedCropSeason = season;
  renderCropSelector();
}

function renderCropSelector() {
  renderCropSeasonFilters();
  const grid = document.getElementById('crop-selector-grid');
  if (!grid) return;

  const query = (document.getElementById('crop-guide-search')?.value || '').trim().toLowerCase();
  const filtered = CROP_GUIDES.filter(c => {
    const matchSeason = selectedCropSeason === 'All' || c.season.includes(selectedCropSeason);
    if (!matchSeason) return false;
    return !query || JSON.stringify(c).toLowerCase().includes(query);
  });

  if (filtered.length === 0) {
    grid.innerHTML = `<div class="col-span-full text-center text-xs text-slate-500 py-4">No matching crops found.</div>`;
    return;
  }
  if (!filtered.some(c => c.id === activeCropId)) activeCropId = filtered[0].id;

  grid.innerHTML = filtered.map(c => {
    const active = c.id === activeCropId;
    return `
      <button type="button" onclick="selectCropGuide('${c.id}')"
        class="p-3 rounded-xl border text-left transition flex flex-col justify-between gap-1 ${active ? 'bg-emerald-50 border-emerald-500 ring-1 ring-emerald-500 shadow-sm' : 'bg-white border-slate-200 hover:border-emerald-300'}">
        <div class="flex items-center justify-between">
          <span class="text-2xl">${c.emoji}</span>
          <span class="text-[10px] font-bold px-2 py-0.5 rounded-full ${active ? 'bg-emerald-600 text-white' : 'bg-slate-100 text-slate-600'}">${escapeHtml(c.season.split(' ')[0])}</span>
        </div>
        <div class="font-bold text-xs text-slate-900 mt-1">${escapeHtml(c.name)}</div>
        <div class="text-[10px] text-slate-500">${escapeHtml(c.duration)}</div>
      </button>
    `;
  }).join('');

  renderCropDetail();
  populateCompareDropdowns();
}

function selectCropGuide(cropId) {
  activeCropId = cropId;
  renderCropSelector();
}

function renderCropDetail() {
  const container = document.getElementById('crop-detail-container');
  const crop = CROP_GUIDES.find(c => c.id === activeCropId) || CROP_GUIDES[0];
  if (!container || !crop) return;

  container.innerHTML = `
    <div class="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
      <div class="bg-gradient-to-r from-emerald-900 to-emerald-700 text-white p-6 flex flex-col lg:flex-row justify-between items-start lg:items-center gap-4">
        <div class="flex items-start gap-4">
          <div class="w-14 h-14 rounded-2xl bg-white/15 flex items-center justify-center text-3xl shrink-0">${crop.emoji}</div>
          <div>
            <div class="flex flex-wrap items-center gap-2">
              <h3 class="text-2xl font-extrabold">${escapeHtml(crop.name)}</h3>
              <span class="px-2.5 py-0.5 rounded-full bg-emerald-400/20 border border-emerald-300/30 text-emerald-100 text-xs font-bold">${escapeHtml(crop.season)} Season</span>
            </div>
            <div class="flex flex-wrap gap-x-4 gap-y-1 text-xs text-emerald-100 mt-1.5">
              <span>⏱️ Duration: <strong>${escapeHtml(crop.duration)}</strong></span>
              <span>📦 Yield: <strong>${escapeHtml(crop.expectedYield)}</strong></span>
              <span>💧 Water: <strong>${escapeHtml(crop.waterSummary)}</strong></span>
            </div>
          </div>
        </div>
        <div class="bg-white/10 border border-white/20 rounded-xl p-3.5 w-full lg:w-auto">
          <div class="flex items-center justify-between gap-3 mb-2">
            <label class="text-[11px] font-bold uppercase tracking-wider text-emerald-100">Farm Size (Acres)</label>
            <input type="number" id="crop-calc-acres" value="2" min="0.5" step="0.5" oninput="updateCropCalculator()" class="w-20 px-2.5 py-1 rounded-lg bg-white text-slate-900 font-extrabold text-xs text-center" />
          </div>
          <div class="grid grid-cols-2 gap-3 text-xs">
            <div class="bg-black/20 rounded-lg px-2.5 py-1.5"><span class="text-[10px] text-emerald-200 block">Seed Needed</span><strong id="calc-seed-out"></strong></div>
            <div class="bg-black/20 rounded-lg px-2.5 py-1.5"><span class="text-[10px] text-emerald-200 block">Season Water</span><strong id="calc-water-out"></strong></div>
          </div>
        </div>
      </div>

      <div class="p-6 grid grid-cols-1 lg:grid-cols-2 gap-5 text-xs leading-relaxed">
        <div class="bg-emerald-50/60 border border-emerald-200 rounded-2xl p-5 space-y-2">
          <h4 class="text-sm font-extrabold text-emerald-900">🌱 1. How to Grow (Cultivation Steps)</h4>
          <div><strong>Sowing Window:</strong> ${escapeHtml(crop.howToGrow.sowingWindow)}</div>
          <div><strong>Seed &amp; Spacing:</strong> ${escapeHtml(crop.howToGrow.seedAndSpacing)}</div>
          <div><strong>NPK Schedule:</strong> ${escapeHtml(crop.npkPerAcre)} — ${escapeHtml(crop.howToGrow.fertilizerPlan)}</div>
          <div><strong>Harvesting:</strong> ${escapeHtml(crop.howToGrow.harvesting)}</div>
        </div>
        <div class="bg-amber-50/60 border border-amber-200 rounded-2xl p-5 space-y-2">
          <h4 class="text-sm font-extrabold text-amber-900">🪨 2. Soil Basics &amp; Land Prep</h4>
          <div><strong>Ideal Soil:</strong> ${escapeHtml(crop.soilBasics.idealSoil)}</div>
          <div><strong>Optimal pH:</strong> <span class="px-2 py-0.5 rounded bg-amber-100 text-amber-900 font-bold">${escapeHtml(crop.soilBasics.phRange)}</span></div>
          <div><strong>Land Prep:</strong> ${escapeHtml(crop.soilBasics.landPrep)}</div>
        </div>
        <div class="bg-blue-50/60 border border-blue-200 rounded-2xl p-5 space-y-2">
          <h4 class="text-sm font-extrabold text-blue-900">💧 3. Water Quantity &amp; Irrigation</h4>
          <div><strong>Total Requirement:</strong> ${escapeHtml(crop.waterSummary)}</div>
          <div><strong>Method:</strong> ${escapeHtml(crop.waterSchedule.method)}</div>
          <div><strong>Critical Stages:</strong> ${escapeHtml(crop.waterSchedule.criticalStages)}</div>
          <div><strong>Rule:</strong> ${escapeHtml(crop.waterSchedule.irrigations)}</div>
        </div>
        <div class="bg-rose-50/60 border border-rose-200 rounded-2xl p-5 space-y-2">
          <h4 class="text-sm font-extrabold text-rose-900">🛡️ 4. Pests, Diseases &amp; Pesticides</h4>
          <div><strong>Target Pests:</strong> ${escapeHtml(crop.pesticides.majorPests)}</div>
          <div><strong class="text-emerald-900">Organic Control:</strong> ${escapeHtml(crop.pesticides.organicControl)}</div>
          <div><strong class="text-rose-900">Chemical Dosage:</strong> ${escapeHtml(crop.pesticides.chemicalControl)}</div>
        </div>
      </div>
    </div>
  `;
  updateCropCalculator();
}

function updateCropCalculator() {
  const crop = CROP_GUIDES.find(c => c.id === activeCropId) || CROP_GUIDES[0];
  const acres = Math.max(0.5, parseFloat(document.getElementById('crop-calc-acres')?.value) || 1);
  const seedOut = document.getElementById('calc-seed-out');
  const waterOut = document.getElementById('calc-water-out');
  if (!crop || !seedOut || !waterOut) return;
  const totalSeed = crop.seedRateKgPerAcre * acres;
  seedOut.textContent = totalSeed >= 1000 ? `${(totalSeed / 1000).toFixed(1)} Tons` : `${Math.round(totalSeed * 10) / 10} kg`;
  waterOut.textContent = `${((crop.waterLitersPerAcre * acres) / 100000).toFixed(1)} Lakh L`;
}

function populateCompareDropdowns() {
  const selA = document.getElementById('compare-crop-a');
  const selB = document.getElementById('compare-crop-b');
  if (!selA || !selB || selA.options.length > 0) {
    renderCropComparison();
    return;
  }
  const opts = CROP_GUIDES.map(c => `<option value="${c.id}">${c.emoji} ${escapeHtml(c.name)}</option>`).join('');
  selA.innerHTML = opts;
  selB.innerHTML = opts;
  selA.value = 'paddy';
  selB.value = 'wheat';
  renderCropComparison();
}

function renderCropComparison() {
  const box = document.getElementById('crop-comparison-table');
  const idA = document.getElementById('compare-crop-a')?.value || 'paddy';
  const idB = document.getElementById('compare-crop-b')?.value || 'wheat';
  const a = CROP_GUIDES.find(c => c.id === idA) || CROP_GUIDES[0];
  const b = CROP_GUIDES.find(c => c.id === idB) || CROP_GUIDES[1];
  if (!box) return;

  const rows = [
    ['Season', a.season, b.season],
    ['Duration', a.duration, b.duration],
    ['Expected Yield', a.expectedYield, b.expectedYield],
    ['Water Quantity', a.waterSummary, b.waterSummary],
    ['Ideal Soil & pH', `${a.soilBasics.idealSoil} (pH ${a.soilBasics.phRange})`, `${b.soilBasics.idealSoil} (pH ${b.soilBasics.phRange})`],
    ['NPK per Acre', a.npkPerAcre, b.npkPerAcre],
    ['Major Pests', a.pesticides.majorPests, b.pesticides.majorPests]
  ];

  box.innerHTML = `
    <table class="w-full text-left border-collapse text-xs">
      <thead>
        <tr class="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
          <th class="py-2.5 px-3">Parameter</th>
          <th class="py-2.5 px-3 text-emerald-800">${a.emoji} ${escapeHtml(a.name)}</th>
          <th class="py-2.5 px-3 text-indigo-800">${b.emoji} ${escapeHtml(b.name)}</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-slate-100">
        ${rows.map(([k, va, vb]) => `
          <tr>
            <td class="py-2.5 px-3 font-bold text-slate-700">${escapeHtml(k)}</td>
            <td class="py-2.5 px-3 text-slate-700">${escapeHtml(va)}</td>
            <td class="py-2.5 px-3 text-slate-700">${escapeHtml(vb)}</td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
}

async function runCropRecommendation(e) {
  e.preventDefault();
  const state = document.getElementById('rec-state').value;
  const district = document.getElementById('rec-district').value.trim();
  const soil_type = document.getElementById('rec-soil').value;
  const season = document.getElementById('rec-season').value;
  const ph = parseFloat(document.getElementById('rec-ph').value || 6.8);
  const rainfall = parseFloat(document.getElementById('rec-rain').value || 800);

  const box = document.getElementById('rec-results-grid');
  box.classList.remove('hidden');
  box.innerHTML = `<div class="col-span-full text-xs text-slate-500">Analyzing soil &amp; regional suitability...</div>`;

  try {
    const res = await fetch('/api/crop-recommendation', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ state: district ? `${district}, ${state}` : state, soil_type, season, ph, rainfall })
    });
    const data = await res.json();
    const recs = data.recommendations || [];
    if (recs.length === 0) {
      box.innerHTML = `<div class="col-span-full text-xs text-amber-800 bg-amber-50 p-3 rounded-xl">No high-match crop rules found for pH ${ph} and ${rainfall} mm. Adjust pH/season or consult local KVK.</div>`;
      return;
    }
    box.innerHTML = recs.slice(0, 3).map(r => `
      <div class="bg-emerald-50/60 border border-emerald-200 rounded-xl p-3.5 text-xs space-y-1">
        <div class="flex justify-between items-center">
          <span class="font-extrabold text-emerald-900">${escapeHtml(r.crop)}</span>
          <span class="px-2 py-0.5 rounded-full bg-emerald-600 text-white text-[10px] font-bold">${r.match_score}% Match</span>
        </div>
        <div class="text-slate-600">Season: <strong>${escapeHtml(r.season)}</strong> • Yield: <strong>${escapeHtml(r.expected_yield)}</strong></div>
        <div class="text-slate-600">💧 ${escapeHtml(r.water_need)}</div>
        <div class="text-[11px] text-slate-500">${escapeHtml(r.key_benefits)}</div>
      </div>
    `).join('');
  } catch (err) {
    box.innerHTML = `<div class="col-span-full text-xs text-red-600">Could not reach crop recommendation API.</div>`;
  }
}

async function saveCurrentCropAdvisory() {
  const session = getAuthSession();
  if (!session) {
    showToast('Please sign in via User Login to save advisories to your profile.', true);
    return;
  }
  const crop = CROP_GUIDES.find(c => c.id === activeCropId) || CROP_GUIDES[0];
  try {
    const res = await fetch('/api/saved-recommendations', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        crop_name: crop.name,
        soil_type: crop.soilBasics.idealSoil,
        season: crop.season,
        state: document.getElementById('rec-state')?.value || '',
        district: document.getElementById('rec-district')?.value || '',
        summary: `${crop.expectedYield} | ${crop.waterSummary} | pH ${crop.soilBasics.phRange}`
      })
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error);
    showToast(d.message);
  } catch (err) {
    showToast(err.message || 'Unable to save recommendation', true);
  }
}

function renderSoilBasics() {
  const grid = document.getElementById('soil-basics-grid');
  if (!grid) return;
  grid.innerHTML = SOIL_BASICS.map(s => `
    <div class="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-2 text-xs flex flex-col justify-between">
      <div>
        <div class="flex items-center justify-between">
          <span class="text-xl">${s.emoji}</span>
          <span class="px-2 py-0.5 rounded-full bg-white border border-slate-200 text-[10px] font-bold text-slate-700">pH ${escapeHtml(s.ph)}</span>
        </div>
        <h4 class="font-extrabold text-slate-900 text-sm mt-2">${escapeHtml(s.name)}</h4>
        <p class="text-[11px] text-slate-500 mt-0.5">${escapeHtml(s.retention)}</p>
        <div class="mt-2 text-[11px] text-slate-700"><strong>Best Crops:</strong> ${escapeHtml(s.bestCrops)}</div>
      </div>
      <div class="pt-2 border-t border-slate-200 text-[11px] text-emerald-800 font-medium">💡 ${escapeHtml(s.tip)}</div>
    </div>
  `).join('');
}

// ─── Feature 1: Weather Forecast & Alerts ────────────────────
async function fetchWeatherForecast(e) {
  if (e) e.preventDefault();
  const city = (document.getElementById('weather-city-input')?.value || 'Karnal').trim();
  const area = document.getElementById('weather-content-area');
  if (!area) return;

  area.innerHTML = `<div class="bg-white p-8 rounded-2xl border border-slate-200 text-center text-xs text-slate-500 animate-pulse">Fetching live weather &amp; agricultural alerts for ${escapeHtml(city)}...</div>`;

  try {
    const res = await fetch(`/api/weather/forecast?city=${encodeURIComponent(city)}`);
    const data = await res.json();
    if (!res.ok || !data.available) {
      area.innerHTML = `
        <div class="bg-amber-50 border border-amber-200 rounded-2xl p-6 text-xs text-amber-900 space-y-2">
          <div class="font-extrabold text-sm">⚠️ Live Weather Unavailable</div>
          <p>${escapeHtml(data.error || 'Weather API could not be reached.')}</p>
          <p class="text-[11px] text-amber-700">No fabricated weather forecast is shown. Check your internet connection or set <code>OPENWEATHER_API_KEY</code> in <code>backend/.env</code>.</p>
        </div>
      `;
      return;
    }

    latestWeatherSnapshot = data;
    const alertsHtml = (data.alerts || []).map(a => `
      <div class="p-4 rounded-2xl border ${a.severity === 'high' ? 'bg-red-50 border-red-200 text-red-900' : 'bg-amber-50 border-amber-200 text-amber-900'} text-xs">
        <div class="font-extrabold text-sm">🚨 ${escapeHtml(a.title)}</div>
        <p class="mt-1">${escapeHtml(a.message)}</p>
      </div>
    `).join('');

    const recsHtml = (data.recommendations || []).map(r => `<li>${escapeHtml(r)}</li>`).join('');

    area.innerHTML = `
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div class="lg:col-span-5 bg-gradient-to-br from-sky-900 to-emerald-800 text-white rounded-2xl p-6 shadow-lg flex flex-col justify-between">
          <div>
            <div class="text-xs font-bold text-sky-200 uppercase">${escapeHtml(data.source)}</div>
            <h3 class="text-2xl font-extrabold mt-1">${escapeHtml(data.location)}</h3>
            <div class="flex items-center gap-4 my-4">
              <span class="text-5xl">${data.current.icon}</span>
              <div>
                <div class="text-4xl font-extrabold">${data.current.temperature}°C</div>
                <div class="text-sm text-sky-100">${escapeHtml(data.current.condition)}</div>
              </div>
            </div>
          </div>
          <div class="grid grid-cols-3 gap-2 text-xs bg-white/10 rounded-xl p-3">
            <div><span class="text-sky-200 block text-[10px]">Humidity</span><strong>${data.current.humidity}%</strong></div>
            <div><span class="text-sky-200 block text-[10px]">Rain Prob</span><strong>${data.current.rainProb}%</strong></div>
            <div><span class="text-sky-200 block text-[10px]">Wind Speed</span><strong>${data.current.windSpeed} km/h</strong></div>
          </div>
          <div class="text-[11px] text-sky-200 mt-3">Last updated: ${escapeHtml(data.updatedAt)}</div>
        </div>

        <div class="lg:col-span-7 space-y-4">
          ${alertsHtml}
          <div class="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm text-xs space-y-2">
            <h4 class="font-extrabold text-slate-900 text-sm">🌾 Weather-Based Farming Recommendations</h4>
            <ul class="list-disc ml-5 space-y-1.5 text-slate-700">${recsHtml}</ul>
          </div>
        </div>
      </div>

      <div class="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-4">
        <h3 class="font-extrabold text-slate-900 text-base">7-Day Agricultural Forecast</h3>
        <div class="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
          ${(data.daily || []).map(d => `
            <div class="bg-slate-50 border border-slate-200 rounded-xl p-3 text-center text-xs space-y-1">
              <div class="font-bold text-slate-700">${escapeHtml(d.date.slice(5))}</div>
              <div class="text-2xl my-1">${d.icon}</div>
              <div class="font-extrabold text-slate-900">${d.tempMax}° / ${d.tempMin}°</div>
              <div class="text-[11px] text-blue-700 font-semibold">🌧️ ${d.rainProb}% (${d.rainMm}mm)</div>
              <div class="text-[10px] text-slate-500">💧 ${d.humidity}% • 💨 ${d.windSpeed}</div>
            </div>
          `).join('')}
        </div>
      </div>
    `;
  } catch (err) {
    area.innerHTML = `<div class="bg-red-50 border border-red-200 rounded-2xl p-6 text-xs text-red-800">Failed to fetch weather forecast.</div>`;
  }
}

// ─── Feature 3: Smart Irrigation Advisory ────────────────────
function syncWeatherToIrrigation() {
  if (!latestWeatherSnapshot || !latestWeatherSnapshot.available) {
    showToast('Open Weather tab or wait for live weather first.', true);
    return;
  }
  document.getElementById('irr-rain').value = latestWeatherSnapshot.current.rainProb ?? 10;
  document.getElementById('irr-temp').value = latestWeatherSnapshot.current.temperature ?? 30;
  showToast(`Synced weather from ${latestWeatherSnapshot.location}!`);
}

async function runIrrigationAdvisory(e) {
  if (e) e.preventDefault();
  const payload = {
    crop: document.getElementById('irr-crop').value,
    soil_type: document.getElementById('irr-soil').value,
    acres: parseFloat(document.getElementById('irr-acres').value || 1),
    method: document.getElementById('irr-method').value,
    rain_prob: parseFloat(document.getElementById('irr-rain').value || 0),
    temp: parseFloat(document.getElementById('irr-temp').value || 30)
  };
  const card = document.getElementById('irrigation-result-card');
  try {
    const res = await fetch('/api/irrigation/advisory', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const d = await res.json();
    lastIrrigationPlan = { ...d, rawMethod: payload.method };
    card.innerHTML = `
      <div class="flex justify-between items-start border-b border-slate-100 pb-3">
        <div>
          <h3 class="text-lg font-extrabold text-slate-900">${escapeHtml(d.crop)} • ${escapeHtml(d.soilType)} Soil (${d.acres} Acres)</h3>
          <p class="text-xs text-slate-500">Method: <strong>${escapeHtml(d.method)}</strong> • Interval: <strong>${escapeHtml(d.intervalRecommendation)}</strong></p>
        </div>
        <button type="button" onclick="saveCurrentIrrigationLog()" class="bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-3.5 py-2 rounded-xl text-xs">+ Log Schedule</button>
      </div>
      <div class="grid grid-cols-2 gap-3 text-xs">
        <div class="bg-blue-50 border border-blue-200 rounded-xl p-3.5">
          <span class="text-[11px] font-bold text-blue-700 block">Season Water Required</span>
          <strong class="text-xl text-blue-950">${(d.seasonWaterLiters / 100000).toFixed(2)} Lakh L</strong>
        </div>
        <div class="bg-emerald-50 border border-emerald-200 rounded-xl p-3.5">
          <span class="text-[11px] font-bold text-emerald-700 block">Water Saved vs Flood</span>
          <strong class="text-xl text-emerald-950">${(d.waterSavedLiters / 100000).toFixed(2)} Lakh L</strong>
        </div>
      </div>
      <div class="space-y-2 text-xs text-slate-700">
        <div><strong>Critical Stages:</strong> ${escapeHtml(d.criticalStages)}</div>
        <div><strong>Soil Advice:</strong> ${escapeHtml(d.soilGuidance)}</div>
        <div class="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-900"><strong>🌤️ Weather Advisory:</strong> ${escapeHtml(d.weatherGuidance)}</div>
        <div class="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900"><strong>💡 Water-Saving Tip:</strong> ${escapeHtml(d.waterSavingTip)}</div>
        <div class="text-[11px] text-slate-500">ℹ️ ${escapeHtml(d.sensor_notice)}</div>
      </div>
    `;
  } catch (err) {
    card.innerHTML = `<div class="text-xs text-red-600">Failed to compute irrigation advisory.</div>`;
  }
}

async function saveCurrentIrrigationLog() {
  if (!getAuthSession()) {
    showToast('Please sign in via User Login to save irrigation history.', true);
    return;
  }
  if (!lastIrrigationPlan) return;
  try {
    const res = await fetch('/api/irrigation/logs', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        crop_name: lastIrrigationPlan.crop,
        soil_type: lastIrrigationPlan.soilType,
        farm_acres: lastIrrigationPlan.acres,
        method: lastIrrigationPlan.method,
        recommended_liters: lastIrrigationPlan.seasonWaterLiters,
        water_saved_liters: lastIrrigationPlan.waterSavedLiters,
        weather_note: lastIrrigationPlan.weatherGuidance
      })
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error);
    showToast('Irrigation schedule logged!');
    loadIrrigationLogs();
  } catch (err) {
    showToast(err.message || 'Could not log irrigation', true);
  }
}

async function loadIrrigationLogs() {
  const box = document.getElementById('irrigation-history-list');
  if (!box) return;
  if (!getAuthSession()) {
    box.innerHTML = `<div class="text-slate-500">Sign in via <a href="/user-login" class="text-emerald-700 font-bold underline">User Login</a> to log and view your irrigation history.</div>`;
    return;
  }
  try {
    const res = await fetch('/api/irrigation/logs', { headers: authHeaders() });
    const d = await res.json();
    const logs = d.logs || [];
    if (logs.length === 0) {
      box.innerHTML = `<div class="text-slate-400">No irrigation schedules logged yet. Run the calculator above and click "+ Log Schedule".</div>`;
      return;
    }
    box.innerHTML = `
      <div class="overflow-x-auto">
        <table class="w-full text-left border-collapse text-xs">
          <thead><tr class="bg-slate-50 border-b text-slate-500 uppercase"><th class="py-2 px-3">Date</th><th class="py-2 px-3">Crop &amp; Soil</th><th class="py-2 px-3">Acres</th><th class="py-2 px-3">Method</th><th class="py-2 px-3">Water Needed</th><th class="py-2 px-3">Saved</th></tr></thead>
          <tbody class="divide-y divide-slate-100">
            ${logs.map(l => `
              <tr>
                <td class="py-2 px-3 text-slate-500">${escapeHtml((l.logged_at || '').slice(0, 16))}</td>
                <td class="py-2 px-3 font-bold text-slate-800">${escapeHtml(l.crop_name)} (${escapeHtml(l.soil_type)})</td>
                <td class="py-2 px-3">${l.farm_acres}</td>
                <td class="py-2 px-3">${escapeHtml(l.method)}</td>
                <td class="py-2 px-3 font-bold text-blue-700">${(l.recommended_liters / 100000).toFixed(2)} Lakh L</td>
                <td class="py-2 px-3 font-bold text-emerald-700">${(l.water_saved_liters / 100000).toFixed(2)} Lakh L</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    `;
  } catch (e) { }
}

// ─── Waste Marketplace (Preserved Presets + Batch Modal + Backend Orders) ──
const WASTE_ITEM_PRESETS = [
  { id: 'paddy-straw', name: 'Paddy Straw Bales', category: 'Crop Straw', emoji: '📦', bgClass: 'bg-amber-50', defaultTitle: 'Baled Paddy Straw (Grade A)', suggestedPrice: 2200, grade: 'Moisture < 12% • Tightly Baled', description: 'Tightly baled paddy straw ready for bio-coal, biomass power, and pellet plants.' },
  { id: 'wheat-straw', name: 'Wheat Straw (Bhusa)', category: 'Crop Straw', emoji: '🌾', bgClass: 'bg-orange-50', defaultTitle: 'Fine Shredded Wheat Straw (Bhusa)', suggestedPrice: 3400, grade: 'Clean Dry Shred', description: 'Suitable for mushroom cultivation substrate, dairy fodder, and paper packaging.' },
  { id: 'sugarcane-bagasse', name: 'Sugarcane Bagasse', category: 'Stalks & Bagasse', emoji: '🌿', bgClass: 'bg-emerald-50', defaultTitle: 'Dry Sugarcane Trash & Bagasse', suggestedPrice: 1950, grade: 'Boiler Ready', description: 'High calorific value biomass ideal for industrial boiler furnaces and paper pulp.' },
  { id: 'cotton-stalks', name: 'Cotton Stalks (Kapas)', category: 'Stalks & Bagasse', emoji: '🌱', bgClass: 'bg-lime-50', defaultTitle: 'Chopped Dry Cotton Stalks', suggestedPrice: 2100, grade: 'Sun-Dried • Woody', description: 'Dense woody cotton stalks suitable for briquetting, particle board, and biochar.' },
  { id: 'rice-husk', name: 'Rice Husk (Bhusi)', category: 'Husk & Shells', emoji: '🍚', bgClass: 'bg-yellow-50', defaultTitle: 'Milled Dry Rice Husk (Bhusi)', suggestedPrice: 2600, grade: 'Moisture < 10%', description: 'Clean rice husk suited for biomass boilers, poultry bedding, and silica ash recovery.' },
  { id: 'maize-stover', name: 'Maize Cobs & Stover', category: 'Crop Straw', emoji: '🌽', bgClass: 'bg-amber-50', defaultTitle: 'Crushed Maize Cobs & Stover', suggestedPrice: 1850, grade: 'Pellet & Silage Ready', description: 'Sun-dried corn cobs and stalks for bio-ethanol plants, briquettes, and fodder.' },
  { id: 'mustard-husk', name: 'Mustard Husk & Stalks', category: 'Husk & Shells', emoji: '🌼', bgClass: 'bg-yellow-50', defaultTitle: 'Dry Mustard Husk & Toor Stalks', suggestedPrice: 2350, grade: 'Brick Kiln & Boiler Grade', description: 'High-energy mustard residue widely used in brick kilns and industrial heating.' },
  { id: 'groundnut-shells', name: 'Groundnut Shells', category: 'Husk & Shells', emoji: '🥜', bgClass: 'bg-orange-50', defaultTitle: 'Crushed Groundnut (Peanut) Shells', suggestedPrice: 2800, grade: 'Clean & Dry', description: 'Ideal for activated carbon, bio-pellets, mulching, and composite boards.' },
  { id: 'coconut-coir', name: 'Coconut Coir & Shells', category: 'Husk & Shells', emoji: '🥥', bgClass: 'bg-stone-100', defaultTitle: 'Coconut Shell & Coir Husk Waste', suggestedPrice: 3100, grade: 'Charcoal & Cocopeat Grade', description: 'Hard coconut shells and coir fiber suited for activated charcoal and cocopeat.' },
  { id: 'banana-biomass', name: 'Banana Stem Biomass', category: 'Horticulture Waste', emoji: '🍌', bgClass: 'bg-lime-50', defaultTitle: 'Shredded Banana Pseudostem & Leaves', suggestedPrice: 1600, grade: 'Fiber & Compost', description: 'Fiber-rich banana stem waste for natural fiber extraction and vermicompost.' },
  { id: 'pulse-husk', name: 'Soybean & Pulse Husk', category: 'Husk & Shells', emoji: '🫘', bgClass: 'bg-amber-50', defaultTitle: 'Soybean & Gram Churi Husk', suggestedPrice: 2500, grade: 'Feed & Pellet Grade', description: 'Clean pulse milling husk suitable for livestock feed mixes and organic compost.' },
  { id: 'vermicompost', name: 'Manure / Vermicompost', category: 'Organic & Manure', emoji: '♻️', bgClass: 'bg-emerald-50', defaultTitle: 'Enriched Farmyard Manure & Vermicompost', suggestedPrice: 3800, grade: 'NPK Rich', description: 'Well-decomposed organic farmyard compost ready for nurseries and organic farms.' },
  { id: 'custom-item', name: 'Custom Waste Item', category: 'Crop Straw', emoji: '✨', bgClass: 'bg-teal-50', defaultTitle: '', suggestedPrice: 2000, grade: '', description: '' }
];

let wasteListingsCache = [];
let selectedWasteCategory = 'All';
let selectedPresetId = 'paddy-straw';
let queuedWasteItems = [];
let activeContactListingId = null;

function setWasteCategory(cat) {
  selectedWasteCategory = cat;
  renderWasteListings();
}

async function renderWasteListings() {
  const grid = document.getElementById('waste-listings-grid');
  if (!grid) return;

  try {
    const res = await fetch('/api/waste/listings');
    const data = await res.json();
    wasteListingsCache = data.listings || [];
  } catch (e) {
    wasteListingsCache = [];
  }

  const catBox = document.getElementById('waste-category-filters');
  const categories = ['All', 'Crop Straw', 'Husk & Shells', 'Stalks & Bagasse', 'Organic & Manure', 'Horticulture Waste'];
  if (catBox) {
    catBox.innerHTML = categories.map(cat => {
      const cnt = cat === 'All' ? wasteListingsCache.length : wasteListingsCache.filter(l => l.category === cat).length;
      const active = selectedWasteCategory === cat;
      return `<button type="button" onclick="setWasteCategory('${cat}')" class="px-3 py-1.5 rounded-full text-xs font-bold border transition ${active ? 'bg-emerald-600 text-white border-emerald-600' : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-emerald-50'}">${escapeHtml(cat)} (${cnt})</button>`;
    }).join('');
  }

  const q = (document.getElementById('waste-search')?.value || '').trim().toLowerCase();
  const locQ = (document.getElementById('waste-location-filter')?.value || '').trim().toLowerCase();
  const filtered = wasteListingsCache.filter(item => {
    if (selectedWasteCategory !== 'All' && item.category !== selectedWasteCategory) return false;
    if (locQ && !String(item.location || '').toLowerCase().includes(locQ)) return false;
    if (!q) return true;
    return [item.crop, item.item_type, item.category, item.location, item.notes, item.farmer_name].join(' ').toLowerCase().includes(q);
  });

  const totalTons = filtered.reduce((s, x) => {
    const qty = parseFloat(String(x.quantity).replace(/[^\d.]/g, '')) || 0;
    return s + (x.unit === 'Quintals' ? qty * 0.1 : qty);
  }, 0);
  const cntEl = document.getElementById('waste-summary-count');
  const tonsEl = document.getElementById('waste-summary-tons');
  if (cntEl) cntEl.textContent = `${filtered.length} listing${filtered.length === 1 ? '' : 's'}`;
  if (tonsEl) tonsEl.textContent = `${Math.round(totalTons * 10) / 10} Tons`;

  if (filtered.length === 0) {
    grid.innerHTML = `<div class="col-span-full bg-white rounded-2xl border border-dashed border-slate-300 p-10 text-center text-xs text-slate-500">No waste listings match your filters.</div>`;
    return;
  }

  const session = getAuthSession();
  grid.innerHTML = filtered.map(item => {
    const canDelete = session && (session.role === 'admin' || session.userId === item.user_id);
    const priceNum = parseFloat(String(item.price).replace(/[^\d.]/g, '')) || 0;
    return `
      <div class="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-sm hover:shadow-md transition flex flex-col">
        <div class="h-28 ${escapeHtml(item.bg_class || 'bg-amber-50')} flex items-center justify-center text-5xl relative">
          <span>${escapeHtml(item.emoji || '🌾')}</span>
          ${item.seller_verified === 'VERIFIED' ? `<span class="absolute top-3 left-3 px-2 py-0.5 rounded-full bg-emerald-600 text-white text-[10px] font-bold">✓ Verified Seller</span>` : ''}
          ${canDelete ? `<button type="button" onclick="deleteWasteListing(${item.id})" class="absolute top-3 right-3 w-7 h-7 rounded-full bg-white text-slate-600 hover:text-red-600 border text-sm font-bold flex items-center justify-center">&times;</button>` : ''}
        </div>
        <div class="p-5 flex-1 flex flex-col justify-between">
          <div>
            <div class="flex flex-wrap gap-1.5">
              <span class="px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-800 text-[11px] font-bold">${escapeHtml(item.item_type || item.category)}</span>
              <span class="px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 text-[10px] font-semibold">${escapeHtml(item.category)}</span>
            </div>
            <h3 class="font-bold text-slate-900 text-lg mt-2 leading-snug">${escapeHtml(item.crop)}</h3>
            <p class="text-xs text-slate-500 mt-1 line-clamp-2">${escapeHtml(item.notes || '')}</p>
            <div class="mt-2.5 text-[11px] text-slate-500 space-y-0.5">
              <div>📍 ${escapeHtml(item.location)}</div>
              <div>👨‍🌾 ${escapeHtml(item.farmer_name || item.owner_name || 'Verified Farmer')} ${item.grade ? `• ${escapeHtml(item.grade)}` : ''}</div>
            </div>
          </div>
          <div class="mt-4 pt-3 border-t border-slate-100 flex justify-between items-center gap-2">
            <div>
              <span class="text-xs text-slate-400 block">Available: ${escapeHtml(item.quantity)} ${escapeHtml(item.unit || 'Tons')}</span>
              <span class="text-lg font-extrabold text-emerald-700">₹${priceNum.toLocaleString('en-IN')} <span class="text-xs font-normal text-slate-500">/ ${escapeHtml((item.unit || 'Tons').replace(/s$/, ''))}</span></span>
            </div>
            <button type="button" onclick="openContactModal(${item.id})" class="bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-3.5 py-2 rounded-lg text-xs transition shrink-0">Buy / Contact</button>
          </div>
        </div>
      </div>
    `;
  }).join('');
}

function openWasteModal() {
  if (!getAuthSession()) {
    showToast('Please sign in via User Login before posting waste listings.', true);
    setTimeout(() => { window.location.href = '/user-login'; }, 900);
    return;
  }
  const modal = document.getElementById('waste-post-modal');
  if (!modal) return;
  modal.classList.remove('hidden');
  document.getElementById('preset-item-search').value = '';
  selectSpecificPreset(selectedPresetId || 'paddy-straw');
  renderSpecificItemsPicker();
  renderWasteQueue();

  const session = getAuthSession();
  if (session) {
    document.getElementById('waste-farmer').value = session.name || '';
    document.getElementById('waste-phone').value = session.phoneDisplay || '';
    if (session.village) document.getElementById('waste-location').value = session.village;
  }
}

function closeWasteModal() {
  document.getElementById('waste-post-modal')?.classList.add('hidden');
}

function renderSpecificItemsPicker() {
  const container = document.getElementById('specific-items-picker');
  if (!container) return;
  const q = (document.getElementById('preset-item-search')?.value || '').trim().toLowerCase();
  const filtered = WASTE_ITEM_PRESETS.filter(p => !q || p.name.toLowerCase().includes(q) || p.category.toLowerCase().includes(q));
  container.innerHTML = filtered.map(preset => `
    <button type="button" onclick="selectSpecificPreset('${preset.id}')"
      class="text-left p-2.5 rounded-xl border transition flex items-center gap-2 ${preset.id === selectedPresetId ? 'bg-emerald-50 border-emerald-500 ring-1 ring-emerald-500' : 'bg-white border-slate-200 hover:border-emerald-300'}">
      <span class="text-xl">${preset.emoji}</span>
      <div class="min-w-0">
        <div class="text-xs font-bold text-slate-800 truncate">${escapeHtml(preset.name)}</div>
        <div class="text-[10px] text-slate-500 truncate">${escapeHtml(preset.category)} • ~₹${preset.suggestedPrice}</div>
      </div>
    </button>
  `).join('');
}

function selectSpecificPreset(presetId) {
  const preset = WASTE_ITEM_PRESETS.find(p => p.id === presetId) || WASTE_ITEM_PRESETS[0];
  selectedPresetId = preset.id;
  document.getElementById('selected-preset-badge').textContent = `Selected: ${preset.emoji} ${preset.name}`;
  document.getElementById('waste-title').value = preset.defaultTitle;
  document.getElementById('waste-category').value = preset.category;
  document.getElementById('waste-price').value = preset.suggestedPrice;
  document.getElementById('waste-grade').value = preset.grade;
  document.getElementById('waste-description').value = preset.description;
  if (!document.getElementById('waste-quantity').value) document.getElementById('waste-quantity').value = 25;
  renderSpecificItemsPicker();
}

function readCurrentWasteForm(strict) {
  const preset = WASTE_ITEM_PRESETS.find(p => p.id === selectedPresetId) || WASTE_ITEM_PRESETS[0];
  const title = document.getElementById('waste-title').value.trim();
  const category = document.getElementById('waste-category').value;
  const quantity = parseFloat(document.getElementById('waste-quantity').value);
  const unit = document.getElementById('waste-unit').value;
  const price = parseFloat(document.getElementById('waste-price').value);
  const grade = document.getElementById('waste-grade').value.trim();
  const farmer = document.getElementById('waste-farmer').value.trim();
  const location = document.getElementById('waste-location').value.trim();
  const phone = document.getElementById('waste-phone').value.trim();
  const description = document.getElementById('waste-description').value.trim();

  if (strict) {
    if (!title || !quantity || quantity <= 0 || !price || price <= 0 || !farmer || !location || !phone) {
      showToast('Please complete all required listing fields.', true);
      return null;
    }
  } else if (!title || !quantity || quantity <= 0 || !price || price <= 0 || !farmer || !location || !phone) {
    return null;
  }

  return {
    itemType: preset.id === 'custom-item' ? title : preset.name,
    category, emoji: preset.emoji, bgClass: preset.bgClass,
    title, description, grade, quantity, unit, price, farmer, location, phone
  };
}

function addCurrentItemToQueue() {
  const item = readCurrentWasteForm(true);
  if (!item) return;
  queuedWasteItems.push(item);
  renderWasteQueue();
  showToast(`Added "${item.title}" to batch list!`);
  document.getElementById('waste-title').value = '';
  document.getElementById('waste-quantity').value = '';
  document.getElementById('waste-grade').value = '';
  document.getElementById('waste-description').value = '';
}

function removeQueuedItem(idx) {
  queuedWasteItems.splice(idx, 1);
  renderWasteQueue();
}

function clearWasteQueue() {
  queuedWasteItems = [];
  renderWasteQueue();
}

function renderWasteQueue() {
  const container = document.getElementById('waste-queue-container');
  const list = document.getElementById('waste-queue-list');
  const countEl = document.getElementById('waste-queue-count');
  const btn = document.getElementById('publish-waste-btn');
  if (!container || !list) return;

  if (queuedWasteItems.length === 0) {
    container.classList.add('hidden');
    btn.textContent = 'Publish Waste Listing';
    return;
  }
  container.classList.remove('hidden');
  countEl.textContent = String(queuedWasteItems.length);
  btn.textContent = `Publish ${queuedWasteItems.length} Waste Item(s)`;
  list.innerHTML = queuedWasteItems.map((item, idx) => `
    <div class="bg-white border rounded-lg px-3 py-2 flex justify-between items-center text-xs">
      <span>${item.emoji} <strong>${escapeHtml(item.title)}</strong> (${item.quantity} ${item.unit} @ ₹${item.price})</span>
      <button type="button" onclick="removeQueuedItem(${idx})" class="text-red-600 font-bold">Remove</button>
    </div>
  `).join('');
}

async function handlePublishWaste(e) {
  e.preventDefault();
  let items = [...queuedWasteItems];
  if (items.length === 0) {
    const single = readCurrentWasteForm(true);
    if (!single) return;
    items.push(single);
  } else {
    const extra = readCurrentWasteForm(false);
    if (extra) items.push(extra);
  }

  try {
    const res = await fetch('/api/waste/listings', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ items })
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error);
    queuedWasteItems = [];
    closeWasteModal();
    document.getElementById('waste-item-form').reset();
    await renderWasteListings();
    showToast(d.message);
  } catch (err) {
    showToast(err.message || 'Failed to publish waste listing', true);
  }
}

async function deleteWasteListing(id) {
  if (!confirm('Remove this waste listing from the marketplace?')) return;
  try {
    const res = await fetch(`/api/waste/listings/${id}`, { method: 'DELETE', headers: authHeaders() });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error);
    renderWasteListings();
    showToast('Listing removed.');
  } catch (err) {
    showToast(err.message || 'Unable to delete listing', true);
  }
}

function openContactModal(listingId) {
  const item = wasteListingsCache.find(l => l.id === listingId);
  if (!item) return;
  activeContactListingId = listingId;
  const priceNum = parseFloat(String(item.price).replace(/[^\d.]/g, '')) || 0;
  document.getElementById('contact-item-subtitle').textContent = `${item.crop} (${item.quantity} ${item.unit || 'Tons'})`;
  document.getElementById('contact-farmer-details').innerHTML = `
    <div class="font-bold text-slate-800">👨‍🌾 Seller: ${escapeHtml(item.farmer_name || item.owner_name || 'Farmer')}</div>
    <div>📞 Phone: <span class="font-mono font-semibold">${escapeHtml(item.farmer_phone || 'Available on order')}</span></div>
    <div>📍 Location: ${escapeHtml(item.location)}</div>
    <div class="text-emerald-700 font-bold">💰 Rate: ₹${priceNum.toLocaleString('en-IN')} / ${escapeHtml((item.unit || 'Tons').replace(/s$/, ''))}</div>
    <div class="text-slate-600 pt-1">${escapeHtml(item.notes || '')}</div>
  `;
  const session = getAuthSession();
  if (session) {
    document.getElementById('buyer-name').value = session.name || '';
    document.getElementById('buyer-phone').value = session.phoneDisplay || '';
  }
  document.getElementById('buyer-qty').value = 10;
  document.getElementById('contact-farmer-modal').classList.remove('hidden');
}

function closeContactModal() {
  document.getElementById('contact-farmer-modal')?.classList.add('hidden');
  activeContactListingId = null;
}

async function submitFarmerInquiry(e) {
  e.preventDefault();
  if (!getAuthSession()) {
    showToast('Please sign in via User Login to submit a buy order.', true);
    return;
  }
  try {
    const res = await fetch('/api/waste/orders', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        listing_id: activeContactListingId,
        buyer_name: document.getElementById('buyer-name').value.trim(),
        buyer_phone: document.getElementById('buyer-phone').value.trim(),
        requested_qty: parseFloat(document.getElementById('buyer-qty').value),
        notes: document.getElementById('buyer-notes').value.trim()
      })
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error);
    closeContactModal();
    e.target.reset();
    loadWasteOrders();
    showToast(d.message);
  } catch (err) {
    showToast(err.message || 'Order submission failed', true);
  }
}

async function loadWasteOrders() {
  const box = document.getElementById('waste-orders-list');
  if (!box) return;
  const session = getAuthSession();
  if (!session) {
    box.innerHTML = `<div class="text-slate-500">Sign in via <a href="/user-login" class="text-emerald-700 font-bold underline">User Login</a> to place buy requests and track orders.</div>`;
    return;
  }
  try {
    const res = await fetch('/api/waste/orders', { headers: authHeaders() });
    const d = await res.json();
    const orders = d.orders || [];
    if (orders.length === 0) {
      box.innerHTML = `<div class="text-slate-400">No waste orders yet. Click "Buy / Contact" on any item above to submit a request.</div>`;
      return;
    }
    box.innerHTML = `
      <div class="overflow-x-auto">
        <table class="w-full text-left border-collapse text-xs">
          <thead><tr class="bg-slate-50 border-b text-slate-500 uppercase"><th class="py-2 px-3">Order #</th><th class="py-2 px-3">Item</th><th class="py-2 px-3">Qty</th><th class="py-2 px-3">Total</th><th class="py-2 px-3">Status</th><th class="py-2 px-3 text-right">Action</th></tr></thead>
          <tbody class="divide-y divide-slate-100">
            ${orders.map(o => {
      const isSellerOrAdmin = session.role === 'admin' || session.userId === o.seller_id;
      let actionHtml = `<span class="text-slate-400">Seller manages</span>`;
      if (isSellerOrAdmin) {
        actionHtml = `<select onchange="updateWasteOrderStatus(${o.id}, this.value)" class="border border-slate-200 rounded-lg px-2 py-1 text-[11px] bg-white font-semibold">
                  ${['REQUESTED', 'CONFIRMED', 'IN_TRANSIT', 'COMPLETED', 'CANCELLED'].map(s => `<option value="${s}" ${o.status === s ? 'selected' : ''}>${s}</option>`).join('')}
                </select>`;
      } else if (o.status === 'REQUESTED') {
        actionHtml = `<button type="button" onclick="updateWasteOrderStatus(${o.id}, 'CANCELLED')" class="text-red-600 font-bold hover:underline">Cancel</button>`;
      }
      return `
                <tr>
                  <td class="py-2.5 px-3 font-mono font-bold text-slate-800">${escapeHtml(o.order_number)}</td>
                  <td class="py-2.5 px-3 font-bold">${escapeHtml(o.item_title)}</td>
                  <td class="py-2.5 px-3">${o.requested_qty} ${escapeHtml(o.unit)}</td>
                  <td class="py-2.5 px-3 font-extrabold text-emerald-700">₹${Number(o.total_amount).toLocaleString('en-IN')}</td>
                  <td class="py-2.5 px-3"><span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800">${escapeHtml(o.status)}</span></td>
                  <td class="py-2.5 px-3 text-right">${actionHtml}</td>
                </tr>
              `;
    }).join('')}
          </tbody>
        </table>
      </div>
    `;
  } catch (e) { }
}

async function updateWasteOrderStatus(orderId, status) {
  try {
    const res = await fetch(`/api/waste/orders/${orderId}/status`, {
      method: 'PATCH',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ status })
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error);
    showToast(d.message);
    loadWasteOrders();
  } catch (err) {
    showToast(err.message || 'Status update failed', true);
  }
}

// ─── Mandi Rates & Historical Chart ──────────────────────────
async function loadMandiPrices(toastFlag = false) {
  const tbody = document.getElementById('mandi-table-body');
  const meta = document.getElementById('mandi-source-meta');
  const badge = document.getElementById('mandi-data-badge');
  const notice = document.getElementById('mandi-api-notice');
  if (!tbody) return;

  try {
    const res = await fetch('/api/mandi-prices');
    const data = await res.json();
    mandiAllRows = data.prices || [];
    if (meta) meta.textContent = `Source: ${data.source} • Updated: ${data.updated}`;
    if (badge) {
      badge.textContent = data.is_live ? '🟢 Live Agmarknet API' : '🟡 Reference Sample Snapshot';
      badge.className = data.is_live
        ? 'px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[11px] font-bold'
        : 'px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-900 text-[11px] font-bold';
    }
    if (notice) {
      if (data.notice) {
        notice.textContent = `ℹ️ ${data.notice}`;
        notice.classList.remove('hidden');
      } else {
        notice.classList.add('hidden');
      }
    }
    filterMandiLocal();
    if (toastFlag) showToast('Mandi rates refreshed!');
  } catch (err) {
    if (meta) meta.textContent = 'Mandi API unreachable';
    tbody.innerHTML = `<tr><td colspan="6" class="py-6 text-center text-red-600 text-xs">Failed to load Mandi data from backend.</td></tr>`;
  }
}

function filterMandiLocal() {
  const tbody = document.getElementById('mandi-table-body');
  if (!tbody) return;
  const cq = (document.getElementById('mandi-crop-filter')?.value || '').trim().toLowerCase();
  const sq = (document.getElementById('mandi-state-filter')?.value || '').trim().toLowerCase();
  const mq = (document.getElementById('mandi-market-filter')?.value || '').trim().toLowerCase();

  const filtered = mandiAllRows.filter(item => {
    if (cq && !item.crop.toLowerCase().includes(cq)) return false;
    if (sq && !String(item.state || '').toLowerCase().includes(sq)) return false;
    if (mq && !String(item.mandi || '').toLowerCase().includes(mq) && !String(item.district || '').toLowerCase().includes(mq)) return false;
    return true;
  });

  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="py-6 text-center text-slate-400 text-xs">No matching commodities found.</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered.map((item, idx) => `
    <tr onclick="selectMandiChart(${mandiAllRows.indexOf(item)})" class="hover:bg-emerald-50/40 cursor-pointer transition">
      <td class="py-3 px-4 font-bold text-slate-900">${escapeHtml(item.crop)}</td>
      <td class="py-3 px-4 text-slate-500 text-xs">${escapeHtml(item.mandi)}, ${escapeHtml(item.state)}</td>
      <td class="py-3 px-4 text-slate-600">₹${item.min_price}</td>
      <td class="py-3 px-4 text-slate-600">₹${item.max_price}</td>
      <td class="py-3 px-4 font-extrabold text-emerald-700">₹${item.modal_price || item.price}</td>
      <td class="py-3 px-4 text-right font-bold ${item.trend === 'up' ? 'text-emerald-600' : item.trend === 'down' ? 'text-red-500' : 'text-slate-500'}">${escapeHtml(item.change_pct)}</td>
    </tr>
  `).join('');

  selectMandiChart(mandiAllRows.indexOf(filtered[0]));
}

function selectMandiChart(index) {
  const item = mandiAllRows[index];
  if (!item) return;
  const titleEl = document.getElementById('mandi-chart-title');
  if (titleEl) titleEl.textContent = `${item.crop} — 7-Day Trend (${item.mandi})`;
  const hist = item.history || [item.price];
  renderChart('mandi-history-chart', {
    type: 'line',
    data: {
      labels: hist.map((_, i) => i === hist.length - 1 ? 'Today' : `D-${hist.length - 1 - i}`),
      datasets: [{
        label: 'Modal Price (₹/Qtl)',
        data: hist,
        borderColor: '#16a34a',
        backgroundColor: 'rgba(22, 163, 74, 0.12)',
        fill: true,
        tension: 0.3
      }]
    },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } }
  });
}

// ─── Disease AI (Honest Image Analysis + Camera + Reference Cases) ──
const diagnosticDemos = {
  leaf_blight: { cropId: 'paddy', title: "Paddy Bacterial Leaf Blight", symptoms: "Water-soaked lesions on leaf margins rapidly turning yellow to straw-white with wavy edges.", organic: "Spray Pseudomonas fluorescens @ 10g/L or fresh Cow dung extract (20%) spray.", chemical: "Copper Hydroxide 53.8% DF @ 2g/L mixed with Streptocycline @ 0.1g/L at early lesion stage.", care: "Drain excess standing water for 3–4 days, avoid excessive Urea, and verify with local KVK agronomist." },
  yellow_rust: { cropId: 'wheat', title: "Wheat Stripe / Yellow Rust", symptoms: "Bright yellow powdery pustules arranged in linear stripes along leaf veins.", organic: "Foliar spray of fermented sour buttermilk (Chhach) @ 50ml/L or Trichoderma viride @ 5g/L.", chemical: "Propiconazole 25% EC (Tilt) @ 1ml/L at first appearance of yellow stripes.", care: "Ensure light irrigation without waterlogging; keep soil pH 6.5–7.5." },
  bollworm: { cropId: 'cotton', title: "Cotton Pink Bollworm", symptoms: "Rosetted flowers, bore holes plugged with excreta in young cotton bolls.", organic: "Pheromone traps @ 5/acre, Neem Seed Kernel Extract (NSKE 5%) @ 5ml/L, Trichogramma @ 60,000/acre.", chemical: "Emamectin Benzoate 5% SG @ 0.5g/L or Chlorantraniliprole 18.5% SC @ 0.3ml/L in evening.", care: "Irrigate moderately during boll development on well-drained Black Cotton soil." },
  nitrogen_def: { cropId: 'wheat', title: "Nitrogen (N) Deficiency", symptoms: "Pale yellowing of older bottom leaves progressing upwards, stunted tillering.", organic: "Well-decomposed Vermicompost (800 kg/acre) + Jeevamrutha foliar spray (10%).", chemical: "Top dress Urea @ 30–40 kg/acre or 2% Urea foliar spray in evening.", care: "Apply nitrogen only when soil has adequate moisture." },
  rice_blast: { cropId: 'paddy', title: "Paddy Leaf & Neck Blast", symptoms: "Spindle-shaped spots with grey centers and brown margins; blackened panicle neck.", organic: "Pseudomonas fluorescens @ 10g/L + Neem Oil 1500 ppm @ 3ml/L.", chemical: "Tricyclazole 75% WP @ 0.6g/L or Azoxystrobin 23% SC @ 1ml/L.", care: "Maintain shallow water (2–5 cm) and split nitrogen doses." },
  tomato_blight: { cropId: 'tomato', title: "Tomato Early Blight", symptoms: "Dark brown concentric target-board rings on older leaves.", organic: "Trichoderma viride @ 5g/L + Neem Oil @ 3ml/L at 10-day intervals.", chemical: "Mancozeb 75% WP @ 2.5g/L or Azoxystrobin + Difenoconazole @ 1ml/L.", care: "Use drip irrigation at root zone instead of overhead watering; mulch soil." },
  sugarcane_rot: { cropId: 'sugarcane', title: "Sugarcane Red Rot", symptoms: "Drying top leaves; split stalks show red tissue with white cross-bands.", organic: "Sett treatment with Trichoderma harzianum @ 10g/L.", chemical: "Carbendazim 50% WP @ 1g/L sett dip before planting; rogue infected clumps.", care: "Ensure strict field drainage and avoid ratooning infected fields." },
  mustard_aphid: { cropId: 'mustard', title: "Mustard Aphid (Chepa)", symptoms: "Dense green aphid colonies on tender shoots/buds; sticky honeydew.", organic: "Yellow sticky traps @ 6/acre + Neem Oil 1500 ppm @ 5ml/L.", chemical: "Imidacloprid 17.8% SL @ 0.3ml/L after 4 PM to protect honeybees.", care: "Timely sowing and light irrigation at flowering reduces aphid buildup." }
};

function runDiagnosticDemo(key) {
  const d = diagnosticDemos[key];
  if (!d) return;
  currentDiagnosticCropId = d.cropId || 'paddy';
  document.getElementById('diag-warning-banner')?.classList.add('hidden');
  document.getElementById('diag-badge').textContent = 'Reference Pathology Case';
  document.getElementById('diag-badge').className = 'px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-100 text-amber-800';
  document.getElementById('diag-title').innerText = d.title;
  document.getElementById('diag-confidence').innerText = 'Reference Guide';
  document.getElementById('diag-symptoms').innerText = d.symptoms;
  document.getElementById('diag-organic').innerText = d.organic;
  document.getElementById('diag-chemical').innerText = d.chemical;
  document.getElementById('diag-care').innerText = d.care;
}

function openCropGuideFromDiag() {
  switchTab('crops');
  selectCropGuide(currentDiagnosticCropId || 'paddy');
}

async function analyzeLeafDataUrl(dataUrl, fileName) {
  const previewBox = document.getElementById('leaf-upload-preview');
  const previewImg = document.getElementById('leaf-preview-img');
  const previewName = document.getElementById('leaf-preview-name');
  const statusEl = document.getElementById('leaf-analysis-status');
  if (previewImg) previewImg.src = dataUrl;
  if (previewName) previewName.textContent = fileName;
  if (previewBox) previewBox.classList.remove('hidden');
  if (statusEl) statusEl.textContent = 'Analyzing image via Vision AI backend...';

  const warnBox = document.getElementById('diag-warning-banner');
  try {
    const res = await fetch('/api/crop-disease', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image: dataUrl, lang: document.getElementById('ai-lang-select')?.value || 'en' })
    });
    const d = await res.json();

    if (!res.ok) {
      if (statusEl) statusEl.textContent = res.status === 400 ? 'Invalid image file' : 'Live Vision AI unconfigured';
      if (warnBox) {
        warnBox.textContent = `⚠️ ${d.error} ${d.expert_guidance || ''}`;
        warnBox.classList.remove('hidden');
      }
      document.getElementById('diag-badge').textContent = res.status === 400 ? 'Invalid Image' : 'AI Key Required';
      document.getElementById('diag-confidence').innerText = 'Not Predicted';
      showToast(d.error || 'Image analysis unavailable', true);
      return;
    }

    if (warnBox) warnBox.classList.add('hidden');
    if (statusEl) statusEl.textContent = 'Vision AI diagnosis complete';
    document.getElementById('diag-badge').textContent = 'Live Vision AI Diagnosis';
    document.getElementById('diag-badge').className = 'px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-emerald-100 text-emerald-800';

    const st = d.structured;
    if (st) {
      document.getElementById('diag-title').innerText = `${st.crop_type || 'Crop'} — ${st.disease_or_issue || 'Analysis'}`;
      document.getElementById('diag-confidence').innerText = st.uncertain ? 'Uncertain — Verify' : (st.confidence_note || 'AI Analyzed');
      document.getElementById('diag-symptoms').innerText = st.symptoms || d.result;
      document.getElementById('diag-organic').innerText = st.organic_remedy || 'Consult local KVK';
      document.getElementById('diag-chemical').innerText = st.chemical_treatment || 'Verify dosage with expert';
      document.getElementById('diag-care').innerText = `${st.prevention || ''} ${st.expert_verification_note || d.expert_guidance || ''}`;
    } else {
      document.getElementById('diag-title').innerText = 'Vision AI Analysis';
      document.getElementById('diag-confidence').innerText = 'AI Result';
      document.getElementById('diag-symptoms').innerText = d.result;
      document.getElementById('diag-care').innerText = d.expert_guidance || 'Confirm with local KVK agronomist.';
    }
    showToast('Leaf photo analyzed!');
  } catch (err) {
    if (statusEl) statusEl.textContent = 'Backend unreachable';
    showToast('Could not connect to Vision AI backend', true);
  }
}

function handleLeafUpload(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  if (!file.type.startsWith('image/')) {
    showToast('Please select a valid image file (JPG, PNG, WEBP).', true);
    return;
  }
  const reader = new FileReader();
  reader.onload = (e) => analyzeLeafDataUrl(e.target.result, file.name);
  reader.readAsDataURL(file);
}

async function openCameraCapture() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    showToast('Camera capture is not supported in this browser.', true);
    return;
  }
  try {
    cameraStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
    const box = document.getElementById('camera-capture-box');
    const video = document.getElementById('camera-video');
    video.srcObject = cameraStream;
    box.classList.remove('hidden');
  } catch (e) {
    showToast('Camera permission denied or no camera available.', true);
  }
}

function closeCameraCapture() {
  if (cameraStream) {
    cameraStream.getTracks().forEach(t => t.stop());
    cameraStream = null;
  }
  document.getElementById('camera-capture-box')?.classList.add('hidden');
}

function captureCameraFrame() {
  const video = document.getElementById('camera-video');
  if (!video || !video.videoWidth) return;
  const canvas = document.createElement('canvas');
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  canvas.getContext('2d').drawImage(video, 0, 0);
  const dataUrl = canvas.toDataURL('image/jpeg', 0.9);
  closeCameraCapture();
  analyzeLeafDataUrl(dataUrl, 'camera-leaf-capture.jpg');
}

// ─── Feature 2: Farm Finance Tracker ─────────────────────────
function syncFinanceCategories() {
  const type = document.getElementById('fin-type')?.value || 'expense';
  const sel = document.getElementById('fin-category');
  if (!sel) return;
  const opts = type === 'income'
    ? [['crop_sale', 'Crop Sale Income'], ['residue_sale', 'Waste / Residue Income'], ['other', 'Other Income']]
    : [['seed', 'Seeds & Planting Material'], ['fertilizer_pesticide', 'Fertilizers & Pesticides'], ['labour', 'Farm Labour & Harvesting'], ['irrigation_transport', 'Irrigation & Transportation'], ['other', 'Other Farm Expense']];
  sel.innerHTML = opts.map(([v, l]) => `<option value="${v}">${escapeHtml(l)}</option>`).join('');
}

async function loadFinanceData() {
  syncFinanceCategories();
  const dateInput = document.getElementById('fin-date');
  if (dateInput && !dateInput.value) dateInput.value = new Date().toISOString().slice(0, 10);

  const gate = document.getElementById('finance-auth-gate');
  const main = document.getElementById('finance-main-area');
  if (!getAuthSession()) {
    gate?.classList.remove('hidden');
    main?.classList.add('hidden');
    return;
  }
  gate?.classList.add('hidden');
  main?.classList.remove('hidden');

  const season = document.getElementById('finance-season-filter')?.value || 'All';
  try {
    const [rRec, rSum] = await Promise.all([
      fetch(`/api/finance/records?season=${encodeURIComponent(season)}`, { headers: authHeaders() }),
      fetch(`/api/finance/summary?season=${encodeURIComponent(season)}`, { headers: authHeaders() })
    ]);
    if (!rRec.ok || !rSum.ok) return;
    const recData = await rRec.json();
    const sumData = await rSum.json();

    document.getElementById('fin-total-expense').textContent = `₹${Number(sumData.totalInvestment || 0).toLocaleString('en-IN')}`;
    document.getElementById('fin-total-income').textContent = `₹${Number(sumData.totalRevenue || 0).toLocaleString('en-IN')}`;
    const netEl = document.getElementById('fin-net-profit');
    const net = Number(sumData.netProfitLoss || 0);
    netEl.textContent = `${net < 0 ? '-' : ''}₹${Math.abs(net).toLocaleString('en-IN')}`;
    netEl.className = `text-2xl font-extrabold mt-1 ${net >= 0 ? 'text-emerald-700' : 'text-rose-600'}`;

    const tbody = document.getElementById('fin-records-tbody');
    const rows = recData.records || [];
    const catLabels = recData.categories || {};
    tbody.innerHTML = rows.length
      ? rows.map(r => `
          <tr class="hover:bg-slate-50">
            <td class="py-2.5 px-4 text-slate-600">${escapeHtml(r.record_date)}</td>
            <td class="py-2.5 px-4"><span class="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${r.record_type === 'income' ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}">${escapeHtml(r.record_type)}</span></td>
            <td class="py-2.5 px-4 font-bold text-slate-800">${escapeHtml(catLabels[r.category] || r.category)}</td>
            <td class="py-2.5 px-4 text-slate-600">${escapeHtml(r.crop_name || '—')} (${escapeHtml(r.season)})</td>
            <td class="py-2.5 px-4 text-slate-500">${escapeHtml(r.notes || '—')}</td>
            <td class="py-2.5 px-4 text-right font-extrabold ${r.record_type === 'income' ? 'text-emerald-700' : 'text-rose-600'}">${r.record_type === 'income' ? '+' : '-'}₹${Number(r.amount).toLocaleString('en-IN')}</td>
            <td class="py-2.5 px-4 text-right"><button type="button" onclick="deleteFinanceRecord(${r.id})" class="text-red-500 hover:underline font-bold">Delete</button></td>
          </tr>
        `).join('')
      : `<tr><td colspan="7" class="py-6 text-center text-slate-400">No financial entries recorded for this filter yet.</td></tr>`;

    const monthly = sumData.monthly || [];
    renderChart('fin-monthly-chart', {
      type: 'bar',
      data: {
        labels: monthly.map(m => m.month),
        datasets: [
          { label: 'Income (₹)', data: monthly.map(m => m.income), backgroundColor: '#16a34a' },
          { label: 'Expense (₹)', data: monthly.map(m => m.expense), backgroundColor: '#e11d48' }
        ]
      },
      options: { responsive: true, maintainAspectRatio: false }
    });

    const byCat = sumData.byCategory || [];
    renderChart('fin-category-chart', {
      type: 'doughnut',
      data: {
        labels: byCat.map(c => c.label),
        datasets: [{ data: byCat.map(c => c.expense + c.income), backgroundColor: ['#16a34a', '#e11d48', '#d97706', '#2563eb', '#7c3aed', '#0d9488'] }]
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, font: { size: 10 } } } } }
    });
  } catch (e) { }
}

async function addFinanceRecord(e) {
  e.preventDefault();
  try {
    const res = await fetch('/api/finance/records', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        record_type: document.getElementById('fin-type').value,
        season: document.getElementById('fin-season').value,
        category: document.getElementById('fin-category').value,
        crop_name: document.getElementById('fin-crop').value.trim(),
        amount: parseFloat(document.getElementById('fin-amount').value),
        record_date: document.getElementById('fin-date').value,
        notes: document.getElementById('fin-notes').value.trim()
      })
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error);
    document.getElementById('fin-amount').value = '';
    document.getElementById('fin-notes').value = '';
    showToast(d.message);
    loadFinanceData();
  } catch (err) {
    showToast(err.message || 'Failed to save entry', true);
  }
}

async function deleteFinanceRecord(id) {
  if (!confirm('Delete this financial entry?')) return;
  try {
    const res = await fetch(`/api/finance/records/${id}`, { method: 'DELETE', headers: authHeaders() });
    if (res.ok) {
      showToast('Record deleted.');
      loadFinanceData();
    }
  } catch (e) { }
}

async function downloadFinanceCsv() {
  if (!getAuthSession()) {
    showToast('Sign in to download your finance report.', true);
    return;
  }
  try {
    const res = await fetch('/api/finance/export', { headers: authHeaders() });
    if (!res.ok) throw new Error('Export failed');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'FarmEase_Finance_Report.csv';
    a.click();
    URL.revokeObjectURL(url);
    showToast('Financial CSV report downloaded!');
  } catch (err) {
    showToast('Unable to export CSV report', true);
  }
}

// ─── Feature 4: Farmer Community ─────────────────────────────
function toggleCommunityPostForm() {
  if (!getAuthSession()) {
    showToast('Please sign in via User Login to post in the community.', true);
    return;
  }
  document.getElementById('community-create-form')?.classList.toggle('hidden');
}

let communityPage = 1;

function changeCommunityPage(delta) {
  communityPage = Math.max(1, communityPage + delta);
  loadCommunityPosts();
}

async function loadCommunityPosts() {
  const box = document.getElementById('community-posts-list');
  const pag = document.getElementById('community-pagination');
  if (!box) return;
  const search = document.getElementById('comm-search')?.value || '';
  const cat = document.getElementById('comm-cat-filter')?.value || 'All';
  try {
    const res = await fetch(`/api/community/posts?search=${encodeURIComponent(search)}&category=${encodeURIComponent(cat)}&page=${communityPage}&limit=6`, { headers: authHeaders() });
    const d = await res.json();
    const posts = d.posts || [];
    const totalPages = d.totalPages || 1;
    if (pag) {
      pag.innerHTML = totalPages > 1
        ? `<button type="button" ${communityPage <= 1 ? 'disabled' : ''} onclick="changeCommunityPage(-1)" class="px-3 py-1.5 rounded-lg border bg-white disabled:opacity-40 font-bold">← Prev</button>
           <span class="font-semibold text-slate-600">Page ${communityPage} of ${totalPages}</span>
           <button type="button" ${communityPage >= totalPages ? 'disabled' : ''} onclick="changeCommunityPage(1)" class="px-3 py-1.5 rounded-lg border bg-white disabled:opacity-40 font-bold">Next →</button>`
        : '';
    }
    if (posts.length === 0) {
      box.innerHTML = `<div class="bg-white p-8 rounded-2xl border border-slate-200 text-center text-xs text-slate-400">No community discussions match your search.</div>`;
      return;
    }
    box.innerHTML = posts.map(p => `
      <div class="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm space-y-3">
        <div class="flex justify-between items-start gap-2">
          <div class="flex items-center gap-2.5">
            <div class="w-9 h-9 rounded-full bg-emerald-100 text-emerald-800 flex items-center justify-center font-extrabold text-sm">👨‍🌾</div>
            <div>
              <div class="font-bold text-slate-900 text-xs flex items-center gap-1.5">
                <span>${escapeHtml(p.author_name)}</span>
                ${p.author_verified === 'VERIFIED' ? '<span class="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[10px]">✓ Verified</span>' : ''}
              </div>
              <div class="text-[11px] text-slate-500">${escapeHtml(p.author_village || p.author_district || 'India')} ${p.author_crops ? `• Grows: ${escapeHtml(p.author_crops)}` : ''}</div>
            </div>
          </div>
          <div class="flex items-center gap-1.5">
            <span class="px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[10px] font-bold">${escapeHtml(p.category)}</span>
            <span class="px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 text-[10px] font-bold">${escapeHtml(p.crop_tag)}</span>
          </div>
        </div>
        <div>
          <h3 class="font-extrabold text-slate-900 text-base">${escapeHtml(p.title)}</h3>
          <p class="text-xs text-slate-700 mt-1 leading-relaxed">${escapeHtml(p.content)}</p>
        </div>
        <div class="pt-2.5 border-t border-slate-100 flex flex-wrap justify-between items-center gap-2 text-xs">
          <div class="flex items-center gap-3">
            <button type="button" onclick="toggleCommunityLike(${p.id})" class="px-3 py-1 rounded-lg border ${p.liked_by_me ? 'bg-emerald-50 border-emerald-300 text-emerald-800' : 'bg-slate-50 border-slate-200 text-slate-700'} font-bold">👍 ${p.likes_count}</button>
            <button type="button" onclick="toggleCommentsDrawer(${p.id})" class="px-3 py-1 rounded-lg bg-slate-50 border border-slate-200 text-slate-700 font-bold">💬 Comments (${p.comments_count})</button>
          </div>
          <button type="button" onclick="reportCommunityPost(${p.id})" class="text-[11px] text-slate-400 hover:text-red-600 font-semibold">🚩 Report</button>
        </div>
        <div id="comments-drawer-${p.id}" class="hidden bg-slate-50 border border-slate-200 rounded-xl p-3 space-y-2.5 text-xs"></div>
      </div>
    `).join('');
  } catch (e) { }
}

async function createCommunityPost(e) {
  e.preventDefault();
  try {
    const res = await fetch('/api/community/posts', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        title: document.getElementById('comm-title').value.trim(),
        category: document.getElementById('comm-category').value,
        crop_tag: document.getElementById('comm-crop').value.trim() || 'General',
        content: document.getElementById('comm-content').value.trim()
      })
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error);
    e.target.reset();
    document.getElementById('community-create-form').classList.add('hidden');
    showToast(d.message);
    loadCommunityPosts();
  } catch (err) {
    showToast(err.message || 'Could not publish post', true);
  }
}

async function toggleCommunityLike(postId) {
  if (!getAuthSession()) {
    showToast('Sign in to like community posts.', true);
    return;
  }
  const res = await fetch(`/api/community/posts/${postId}/like`, { method: 'POST', headers: authHeaders() });
  if (res.ok) loadCommunityPosts();
}

async function toggleCommentsDrawer(postId) {
  const drawer = document.getElementById(`comments-drawer-${postId}`);
  if (!drawer) return;
  if (!drawer.classList.contains('hidden')) {
    drawer.classList.add('hidden');
    return;
  }
  drawer.classList.remove('hidden');
  drawer.innerHTML = 'Loading comments...';
  const res = await fetch(`/api/community/posts/${postId}/comments`);
  const d = await res.json();
  const comments = d.comments || [];
  drawer.innerHTML = `
    <div class="space-y-1.5">
      ${comments.length ? comments.map(c => `<div class="bg-white border border-slate-200 rounded-lg p-2"><strong>${escapeHtml(c.author_name)}:</strong> ${escapeHtml(c.content)}</div>`).join('') : '<div class="text-slate-400">No comments yet. Be the first to reply!</div>'}
    </div>
    <form onsubmit="submitCommunityComment(event, ${postId})" class="flex gap-2 pt-1">
      <input type="text" id="comment-input-${postId}" required placeholder="Write a helpful reply..." class="flex-1 border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs bg-white" />
      <button type="submit" class="bg-emerald-600 text-white font-bold px-3 py-1.5 rounded-lg text-xs">Reply</button>
    </form>
  `;
}

async function submitCommunityComment(e, postId) {
  e.preventDefault();
  if (!getAuthSession()) {
    showToast('Please sign in to post comments.', true);
    return;
  }
  const content = document.getElementById(`comment-input-${postId}`).value.trim();
  const res = await fetch(`/api/community/posts/${postId}/comments`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ content })
  });
  const d = await res.json();
  if (!res.ok) { showToast(d.error, true); return; }
  showToast('Reply posted!');
  loadCommunityPosts();
}

async function reportCommunityPost(postId) {
  if (!getAuthSession()) {
    showToast('Please sign in to report inappropriate content.', true);
    return;
  }
  const reason = prompt('Reason for reporting this post (e.g., spam, unsafe chemical claim):');
  if (!reason) return;
  const res = await fetch(`/api/community/posts/${postId}/report`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ reason })
  });
  const d = await res.json();
  showToast(d.message || 'Post reported.', !res.ok);
}

// ─── Government Schemes & Eligibility Checker ────────────────
async function loadSchemes() {
  try {
    const res = await fetch('/api/schemes');
    const d = await res.json();
    allSchemesList = d.schemes || [];
    renderSchemesList();
  } catch (e) { }
}

function setSchemeCategory(cat) {
  selectedSchemeCategory = cat;
  renderSchemesList();
}

function renderSchemesList() {
  const catBox = document.getElementById('schemes-category-filters');
  const grid = document.getElementById('schemes-grid');
  if (!grid) return;

  const cats = ['All', ...new Set(allSchemesList.map(s => s.category))];
  if (catBox) {
    catBox.innerHTML = cats.map(c => `
      <button type="button" onclick="setSchemeCategory('${c}')" class="px-3 py-1.5 rounded-full text-xs font-bold border ${selectedSchemeCategory === c ? 'bg-emerald-600 text-white border-emerald-600' : 'bg-white text-slate-600 border-slate-200 hover:bg-emerald-50'}">${escapeHtml(c)}</button>
    `).join('');
  }

  const q = (document.getElementById('schemes-search')?.value || '').trim().toLowerCase();
  const filtered = allSchemesList.filter(s => {
    if (selectedSchemeCategory !== 'All' && s.category !== selectedSchemeCategory) return false;
    return !q || [s.name, s.short_desc, s.benefits, s.category].join(' ').toLowerCase().includes(q);
  });

  grid.innerHTML = filtered.map(s => {
    const elig = schemeEligibilityMap[s.id];
    return `
      <div class="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-col justify-between space-y-3 text-xs">
        <div class="space-y-2">
          <div class="flex justify-between items-start gap-2">
            <span class="px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-bold">${escapeHtml(s.category)}</span>
            ${elig ? `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold ${elig.eligible ? 'bg-emerald-600 text-white' : 'bg-slate-200 text-slate-700'}">${elig.eligible ? '✓ Likely Eligible' : 'Not Matched'}</span>` : ''}
          </div>
          <h3 class="font-extrabold text-slate-900 text-base">${escapeHtml(s.name)}</h3>
          <p class="text-slate-600">${escapeHtml(s.short_desc)}</p>
          ${elig ? `<div class="p-2 rounded-lg ${elig.eligible ? 'bg-emerald-50 text-emerald-900' : 'bg-slate-50 text-slate-600'} font-semibold">${escapeHtml(elig.assessment_note)}</div>` : ''}
          <div><strong>Benefits:</strong> ${escapeHtml(s.benefits)}</div>
          <div><strong>Eligibility:</strong> ${escapeHtml(s.eligibility_rules)}</div>
          <div><strong>Required Documents:</strong> ${escapeHtml(s.documents)}</div>
          <div class="whitespace-pre-line"><strong>How to Apply:</strong>\n${escapeHtml(s.apply_steps)}</div>
        </div>
        <div class="pt-3 border-t border-slate-100 flex justify-between items-center gap-2">
          <span class="text-[10px] text-slate-400">Source: ${escapeHtml(s.verified_source)}</span>
          <a href="${escapeHtml(s.official_url)}" target="_blank" rel="noopener noreferrer" class="bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-3 py-1.5 rounded-lg text-[11px] shrink-0">Official Portal ↗</a>
        </div>
      </div>
    `;
  }).join('');
}

async function runSchemeEligibility(e) {
  e.preventDefault();
  try {
    const res = await fetch('/api/schemes/eligibility', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        land_acres: parseFloat(document.getElementById('elig-acres').value || 0),
        needs_irrigation: document.getElementById('elig-irrigation').checked,
        needs_loan: document.getElementById('elig-loan').checked,
        grows_notified_crop: document.getElementById('elig-crop').checked,
        is_income_tax_payer: document.getElementById('elig-tax').checked
      })
    });
    const d = await res.json();
    schemeEligibilityMap = {};
    (d.results || []).forEach(r => { schemeEligibilityMap[r.id] = r; });
    const disc = document.getElementById('elig-disclaimer');
    if (disc && d.disclaimer) {
      disc.textContent = `ℹ️ ${d.disclaimer}`;
      disc.classList.remove('hidden');
    }
    renderSchemesList();
    showToast('Scheme eligibility checked!');
  } catch (e) { }
}

// ─── Feature 5: Notification Center ──────────────────────────
async function loadNotifications() {
  const list = document.getElementById('notifications-list');
  const badge = document.getElementById('notif-unread-badge');
  try {
    const res = await fetch('/api/notifications/center', { headers: authHeaders() });
    const d = await res.json();
    const notifs = d.notifications || [];
    const unread = d.unreadCount || 0;
    if (badge) {
      badge.textContent = String(unread);
      badge.classList.toggle('hidden', unread === 0);
    }
    if (!list) return;
    if (notifs.length === 0) {
      list.innerHTML = `<div class="bg-white p-8 rounded-2xl border border-slate-200 text-center text-xs text-slate-400">No notifications yet.</div>`;
      return;
    }
    list.innerHTML = notifs.map(n => `
      <div class="bg-white p-4 rounded-2xl border ${n.read_flag ? 'border-slate-200' : 'border-emerald-400 bg-emerald-50/30'} shadow-sm flex justify-between items-start gap-3 text-xs">
        <div>
          <div class="flex items-center gap-2">
            <span class="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[10px] font-bold uppercase">${escapeHtml(n.category)}</span>
            <h4 class="font-extrabold text-slate-900 text-sm">${escapeHtml(n.title)}</h4>
            ${!n.read_flag ? '<span class="w-2 h-2 rounded-full bg-emerald-600"></span>' : ''}
          </div>
          <p class="text-slate-600 mt-1">${escapeHtml(n.message)}</p>
          <span class="text-[10px] text-slate-400 mt-1 block">${escapeHtml(n.created_at)}</span>
        </div>
        ${!n.read_flag && getAuthSession() ? `<button type="button" onclick="markNotificationRead(${n.id})" class="text-emerald-700 font-bold hover:underline shrink-0">Mark Read</button>` : ''}
      </div>
    `).join('');
  } catch (e) { }
}

async function markNotificationRead(id) {
  await fetch(`/api/notifications/${id}/read`, { method: 'POST', headers: authHeaders() });
  loadNotifications();
}

async function markAllNotificationsRead() {
  if (!getAuthSession()) {
    showToast('Sign in to mark notifications as read.', true);
    return;
  }
  await fetch('/api/notifications/read-all', { method: 'POST', headers: authHeaders() });
  loadNotifications();
  showToast('All notifications marked as read.');
}

// ─── User Dashboard (My Hub) ─────────────────────────────────
async function loadUserDashboard() {
  if (!getAuthSession()) return;
  try {
    const res = await fetch('/api/user/dashboard', { headers: authHeaders() });
    if (!res.ok) return;
    const d = await res.json();
    const p = d.profile || {};
    document.getElementById('user-hub-heading').textContent = `Welcome, ${p.name || 'Farmer'}`;
    document.getElementById('user-hub-sub').textContent = `Email: ${p.email || ''} • Phone: ${p.phone || 'Not set'} • Role: ${(p.role || 'farmer').toUpperCase()}`;
    document.getElementById('prof-name').value = p.name || '';
    document.getElementById('prof-phone').value = p.phone || '';
    document.getElementById('prof-village').value = p.village || '';
    document.getElementById('prof-district').value = p.district || '';
    document.getElementById('prof-state').value = p.state || '';
    document.getElementById('prof-farm-size').value = p.farm_size || '';

    const recsBox = document.getElementById('user-saved-recs');
    const recs = d.savedRecommendations || [];
    recsBox.innerHTML = recs.length
      ? recs.map(r => `
          <div class="p-3 rounded-xl bg-slate-50 border border-slate-200 flex justify-between items-center gap-2">
            <div><strong class="text-slate-900">${escapeHtml(r.crop_name)}</strong> (${escapeHtml(r.season)})<div class="text-[11px] text-slate-600">${escapeHtml(r.summary)}</div></div>
            <button type="button" onclick="deleteSavedRec(${r.id})" class="text-red-600 font-bold">Remove</button>
          </div>
        `).join('')
      : '<div class="text-slate-500">No saved crop recommendations yet. Click "Save Selected Crop Guide" in Crop & Soil.</div>';

    const ordersBox = document.getElementById('user-hub-orders');
    const orders = d.orders || [];
    if (ordersBox) {
      ordersBox.innerHTML = orders.length
        ? orders.slice(0, 5).map(o => `
            <div class="p-2.5 rounded-xl bg-slate-50 border border-slate-200 flex justify-between items-center gap-2">
              <div><strong class="text-slate-900">${escapeHtml(o.item_title)}</strong> <span class="text-slate-500">(${o.requested_qty} ${escapeHtml(o.unit)})</span></div>
              <span class="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-bold">${escapeHtml(o.status)}</span>
            </div>
          `).join('')
        : '<div class="text-slate-500">No marketplace orders placed or received yet.</div>';
    }

    const f = d.financeSummary || {};
    document.getElementById('user-hub-summary').innerHTML = `
      <div class="p-3 rounded-xl bg-emerald-50 border border-emerald-200"><span class="text-slate-600 block">Net Profit</span><strong class="text-base text-emerald-800">₹${Number(f.netProfit || 0).toLocaleString('en-IN')}</strong></div>
      <div class="p-3 rounded-xl bg-amber-50 border border-amber-200"><span class="text-slate-600 block">Waste Orders</span><strong class="text-base text-amber-900">${orders.length}</strong></div>
      <div class="p-3 rounded-xl bg-blue-50 border border-blue-200"><span class="text-slate-600 block">My Posts</span><strong class="text-base text-blue-900">${(d.communityPosts || []).length}</strong></div>
    `;
  } catch (e) { }
}

async function changeUserPassword(e) {
  e.preventDefault();
  try {
    const res = await fetch('/api/auth/change-password', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        current_password: document.getElementById('chg-cur-pwd').value,
        new_password: document.getElementById('chg-new-pwd').value
      })
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error);
    e.target.reset();
    showToast(d.message);
  } catch (err) {
    showToast(err.message || 'Password update failed', true);
  }
}

async function saveUserProfile(e) {
  e.preventDefault();
  try {
    const res = await fetch('/api/auth/profile', {
      method: 'PUT',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        name: document.getElementById('prof-name').value.trim(),
        phone: document.getElementById('prof-phone').value.trim(),
        village: document.getElementById('prof-village').value.trim(),
        district: document.getElementById('prof-district').value.trim(),
        state: document.getElementById('prof-state').value.trim(),
        farm_size: document.getElementById('prof-farm-size').value.trim()
      })
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error);
    showToast('Profile updated!');
    loadUserDashboard();
  } catch (err) {
    showToast(err.message || 'Could not update profile', true);
  }
}

async function deleteSavedRec(id) {
  await fetch(`/api/saved-recommendations/${id}`, { method: 'DELETE', headers: authHeaders() });
  loadUserDashboard();
}

// ─── Admin Control Dashboard (RBAC Protected) ────────────────
async function loadAdminOverview() {
  const session = getAuthSession();
  const tbody = document.getElementById('admin-audit-tbody');
  if (!session || session.role !== 'admin' || !tbody) return;

  try {
    const res = await fetch('/api/admin/overview', { headers: authHeaders() });
    if (!res.ok) {
      tbody.innerHTML = `<tr><td colspan="6" class="py-6 text-center text-amber-700 font-semibold">Admin session expired or unauthorized. Please <a href="/admin-login" class="underline">sign in again</a>.</td></tr>`;
      return;
    }
    const d = await res.json();
    const st = d.stats || {};
    document.getElementById('admin-stat-total').textContent = st.totalUsers ?? 0;
    document.getElementById('admin-stat-listings').textContent = st.activeListings ?? 0;
    document.getElementById('admin-stat-reports').textContent = st.openReports ?? 0;
    document.getElementById('admin-stat-orders').textContent = st.wasteOrders ?? 0;

    const users = d.users || [];
    tbody.innerHTML = users.map(u => `
      <tr class="hover:bg-slate-50">
        <td class="py-2.5 px-4"><span class="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${u.role === 'admin' ? 'bg-indigo-100 text-indigo-800' : 'bg-emerald-100 text-emerald-800'}">${escapeHtml(u.role)}</span></td>
        <td class="py-2.5 px-4 font-bold text-slate-900">${escapeHtml(u.name)}</td>
        <td class="py-2.5 px-4 text-slate-600">${escapeHtml(u.email || '—')}</td>
        <td class="py-2.5 px-4 font-mono text-slate-600">${escapeHtml(u.phone || '—')}</td>
        <td class="py-2.5 px-4 text-slate-600">${escapeHtml(u.village || u.department || u.state || '—')}</td>
        <td class="py-2.5 px-4"><span class="px-2 py-0.5 rounded-full text-[10px] font-bold ${u.verification_status === 'VERIFIED' ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}">${escapeHtml(u.verification_status || 'UNVERIFIED')}</span></td>
        <td class="py-2.5 px-4 text-right">
          ${u.id !== session.userId ? `<button type="button" onclick="adminSetUserVerification(${u.id}, '${u.verification_status === 'VERIFIED' ? 'PENDING' : 'VERIFIED'}')" class="text-indigo-700 font-bold hover:underline">${u.verification_status === 'VERIFIED' ? 'Set Pending' : 'Verify'}</button>` : '<span class="text-slate-400">You</span>'}
        </td>
      </tr>
    `).join('');

    const schBox = document.getElementById('admin-schemes-list');
    if (schBox) {
      schBox.innerHTML = (d.schemes || []).map(s => `
        <div class="p-2.5 rounded-xl border border-slate-200 flex justify-between items-center gap-2">
          <div class="min-w-0"><strong class="text-slate-900 truncate block">${escapeHtml(s.name)}</strong><span class="text-slate-500">${escapeHtml(s.category)}</span></div>
          <button type="button" onclick="adminDeactivateScheme(${s.id})" class="text-red-600 font-bold hover:underline shrink-0">Deactivate</button>
        </div>
      `).join('') || '<div class="text-slate-500">No active schemes.</div>';
    }

    const repBox = document.getElementById('admin-reports-list');
    const reps = d.reports || [];
    repBox.innerHTML = reps.length
      ? reps.map(rp => `
          <div class="p-3 rounded-xl border border-slate-200 bg-slate-50 flex flex-col sm:flex-row justify-between gap-2">
            <div>
              <div class="font-bold text-slate-900">${escapeHtml(rp.post_title)} <span class="text-[10px] px-2 py-0.5 rounded bg-rose-100 text-rose-800">${escapeHtml(rp.status)}</span></div>
              <div class="text-slate-600">Reason: ${escapeHtml(rp.reason)} • By ${escapeHtml(rp.reporter_name)}</div>
            </div>
            <div class="flex gap-1.5 shrink-0">
              <button onclick="moderateReport(${rp.id}, 'HIDE_POST')" class="bg-red-600 text-white px-2.5 py-1 rounded-lg font-bold">Hide Post</button>
              <button onclick="moderateReport(${rp.id}, 'DISMISS')" class="bg-slate-200 text-slate-700 px-2.5 py-1 rounded-lg font-bold">Dismiss</button>
            </div>
          </div>
        `).join('')
      : '<div class="text-slate-400">No reported community posts.</div>';

    const listBox = document.getElementById('admin-listings-list');
    listBox.innerHTML = (d.listings || []).map(l => `
      <div class="p-2.5 rounded-xl border border-slate-200 flex justify-between items-center gap-2">
        <div><strong>${escapeHtml(l.crop)}</strong> <span class="text-slate-500">(${escapeHtml(l.location)})</span></div>
        <button onclick="adminDeleteListing(${l.id})" class="text-red-600 font-bold hover:underline">Remove</button>
      </div>
    `).join('') || '<div class="text-slate-400">No active listings.</div>';

    const actBox = document.getElementById('admin-activity-list');
    actBox.innerHTML = (d.activities || []).map(a => `
      <div class="p-2 rounded-lg bg-slate-50 border border-slate-100 flex justify-between gap-2">
        <span><strong>${escapeHtml(a.actor_name)}</strong> [${escapeHtml(a.action)}] ${escapeHtml(a.details)}</span>
        <span class="text-slate-400 shrink-0">${escapeHtml((a.created_at || '').slice(11, 16))}</span>
      </div>
    `).join('') || '<div class="text-slate-400">No activities logged.</div>';
  } catch (e) { }
}

async function moderateReport(reportId, action) {
  const res = await fetch(`/api/admin/community/reports/${reportId}/action`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ action })
  });
  if (res.ok) {
    showToast(`Report updated (${action}).`);
    loadAdminOverview();
  }
}

async function adminDeleteListing(id) {
  await deleteWasteListing(id);
  loadAdminOverview();
}

async function adminBroadcastNotif(e) {
  e.preventDefault();
  const res = await fetch('/api/admin/notifications', {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({
      category: document.getElementById('adm-notif-cat').value,
      title: document.getElementById('adm-notif-title').value.trim(),
      message: document.getElementById('adm-notif-msg').value.trim()
    })
  });
  const d = await res.json();
  if (!res.ok) { showToast(d.error, true); return; }
  e.target.reset();
  showToast(d.message);
  loadNotifications();
}

async function adminAddScheme(e) {
  e.preventDefault();
  const res = await fetch('/api/admin/schemes', {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({
      name: document.getElementById('adm-sch-name').value.trim(),
      category: document.getElementById('adm-sch-cat').value.trim(),
      short_desc: document.getElementById('adm-sch-desc').value.trim(),
      benefits: document.getElementById('adm-sch-ben').value.trim(),
      official_url: document.getElementById('adm-sch-url').value.trim()
    })
  });
  const d = await res.json();
  if (!res.ok) { showToast(d.error, true); return; }
  e.target.reset();
  showToast(d.message);
  loadSchemes();
  loadAdminOverview();
}

async function adminSetUserVerification(userId, verification_status) {
  const res = await fetch(`/api/admin/users/${userId}/verify`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ verification_status })
  });
  const d = await res.json();
  if (!res.ok) { showToast(d.error, true); return; }
  showToast(d.message);
  loadAdminOverview();
}

async function adminDeactivateScheme(id) {
  if (!confirm('Deactivate this government scheme?')) return;
  const res = await fetch(`/api/admin/schemes/${id}`, { method: 'DELETE', headers: authHeaders() });
  if (res.ok) {
    showToast('Scheme deactivated.');
    loadSchemes();
    loadAdminOverview();
  }
}

// ─── Initialization ──────────────────────────────────────────
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    closeWasteModal();
    closeContactModal();
    closeCameraCapture();
  }
});

document.addEventListener('DOMContentLoaded', () => {
  if (typeof lucide !== 'undefined') lucide.createIcons();
  renderAuthUI();
  loadAiChatHistory();
  renderCropSelector();
  renderSoilBasics();
  loadDashboardStats();
  loadNotifications();

  const params = new URLSearchParams(window.location.search);
  const session = getAuthSession();
  if (params.get('tab') === 'admin' && session?.role === 'admin') {
    switchTab('admin');
    showToast(`Welcome Admin ${session.name}!`);
  } else if (params.get('welcome') === 'user' && session) {
    showToast(`Welcome ${session.name}! Signed in securely.`);
  }
});
