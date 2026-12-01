/* RelayVault Frontend Application — Zero-dependency ES6+ SPA */

const CATEGORIES = [
  "All",
  "Cameras & Film",
  "Power Tools",
  "Audio & DJ",
  "Tech & Drones",
  "Outdoor & Gear",
  "Gaming & VR",
  "Kitchen & Party",
  "Fitness & Mobility",
  "Musical Instruments",
  "Everyday & Other",
];

const state = {
  view: "explore",
  users: [],
  activeUserId: "usr_maya",
  presets: { neighborhoods: {}, damage_tiers: {} },
  originLat: 12.9716,
  originLng: 77.6412,
  originName: "Indiranagar Central",
  radiusKm: 10,
  category: "All",
  searchQuery: "",
  availableOnly: false,
  items: [],
  bookings: [],
  vault: null,
  modalItemId: null,
  bookingDurationUnit: "hours",
  bookingDurationValue: 4,
  activeQuote: null,
};

const ICON_PATHS = {
  camera:
    '<path d="M4 8h3l2-2h6l2 2h3a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2z"/><circle cx="12" cy="14" r="3.5"/>',
  tool:
    '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17l3 3 5.3-5.3a4 4 0 0 0 5.4-5.4l-2.3 2.3-2-2 2.3-2.3z"/>',
  audio:
    '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="8.5" cy="12" r="3"/><circle cx="16.5" cy="12" r="2"/><path d="M12 8v8"/>',
  drone:
    '<circle cx="6" cy="6" r="2.5"/><circle cx="18" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8 8l8 8M16 8l-8 8"/><rect x="10" y="10" width="4" height="4" rx="1"/>',
  outdoor:
    '<path d="M3 20L12 4l9 16H3z"/><path d="M12 4v16M8.5 20l3.5-6 3.5 6"/>',
  vr:
    '<rect x="2" y="7" width="20" height="10" rx="4"/><path d="M9 17c1-2 5-2 6 0"/><circle cx="8" cy="12" r="1.5"/><circle cx="16" cy="12" r="1.5"/>',
  kitchen:
    '<path d="M5 4h14v4H5zM6 8h12v7a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8z"/><path d="M18 10h2a2 2 0 0 1 0 4h-2"/>',
  mobility:
    '<circle cx="6" cy="17" r="3"/><circle cx="18" cy="17" r="3"/><path d="M6 17h7l3-10h3M10 17l-2-7h4"/>',
  box:
    '<path d="M21 8l-9-5-9 5v8l9 5 9-5V8z"/><path d="M3.3 8.2L12 13l8.7-4.8M12 13v8"/>',
};

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getActiveUser() {
  return state.users.find((u) => u.id === state.activeUserId) || state.users[0] || null;
}

function showToast(message, isError = false) {
  const container = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = `toast ${isError ? "error" : ""}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 4600);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function renderItemSvg(iconKey, accentColor) {
  const paths = ICON_PATHS[iconKey] || ICON_PATHS.box;
  return `<svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="${escapeHtml(
    accentColor || "#10b981"
  )}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${paths}</svg>`;
}

function formatRemaining(dueIso) {
  if (!dueIso) return "—";
  const diffSec = Math.floor((new Date(dueIso).getTime() - Date.now()) / 1000);
  const abs = Math.abs(diffSec);
  const days = Math.floor(abs / 86400);
  const hrs = Math.floor((abs % 86400) / 3600);
  const mins = Math.floor((abs % 3600) / 60);
  const secs = abs % 60;
  const pad = (n) => String(n).padStart(2, "0");
  const text = days > 0 ? `${days}d ${pad(hrs)}h ${pad(mins)}m` : `${pad(hrs)}h ${pad(mins)}m ${pad(secs)}s`;
  return diffSec >= 0 ? `${text} left` : `OVERDUE +${text}`;
}

function updateCountdowns() {
  document.querySelectorAll("[data-countdown-due]").forEach((el) => {
    el.textContent = formatRemaining(el.getAttribute("data-countdown-due"));
  });
}

function readImageAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    if (!file) return resolve(null);
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || "");
      if (result.length > 550000) {
        reject(new Error("Please pick a lighter image (< 400 KB)."));
      } else {
        resolve(result);
      }
    };
    reader.onerror = () => reject(new Error("Could not read uploaded image."));
    reader.readAsDataURL(file);
  });
}

/* ==================== DATA LOADERS ==================== */

async function refreshAll() {
  const [boot, itemsResp] = await Promise.all([
    api("/api/bootstrap"),
    api(
      `/api/items?lat=${encodeURIComponent(state.originLat)}&lng=${encodeURIComponent(
        state.originLng
      )}&radius_km=${encodeURIComponent(state.radiusKm)}&category=${encodeURIComponent(
        state.category
      )}&q=${encodeURIComponent(state.searchQuery)}&available_only=${state.availableOnly}`
    ),
  ]);
  state.users = boot.users;
  state.presets = boot.presets;
  state.bookings = boot.bookings;
  state.vault = boot.vault;
  state.items = itemsResp.items;
  renderAll();
}

async function refreshItemsOnly() {
  const itemsResp = await api(
    `/api/items?lat=${encodeURIComponent(state.originLat)}&lng=${encodeURIComponent(
      state.originLng
    )}&radius_km=${encodeURIComponent(state.radiusKm)}&category=${encodeURIComponent(
      state.category
    )}&q=${encodeURIComponent(state.searchQuery)}&available_only=${state.availableOnly}`
  );
  state.items = itemsResp.items;
  renderExplore();
  renderHeaderBadges();
}

/* ==================== RENDERING ==================== */

function renderAll() {
  renderTopBar();
  renderHeaderBadges();
  renderHubPresets();
  renderCategoryChips();
  renderExplore();
  renderLendView();
  renderPorterView();
  renderVaultView();
}

function renderTopBar() {
  const select = document.getElementById("persona-select");
  const current = state.activeUserId;
  select.innerHTML = state.users
    .map((u) => {
      const roleLabel = u.role === "porter" ? "Certified Porter" : `Trust ${u.trust_score}`;
      return `<option value="${escapeHtml(u.id)}" ${
        u.id === current ? "selected" : ""
      }>${escapeHtml(u.name)} (${roleLabel})</option>`;
    })
    .join("");

  const user = getActiveUser();
  if (user) {
    document.getElementById("wallet-balance").textContent = `${user.token_balance} VT`;
    document.getElementById("wallet-locked").textContent = `${user.escrow_locked} VT locked`;
  }
}

function renderHeaderBadges() {
  document.getElementById("badge-items-count").textContent = String(state.items.length);
  const owned = state.items.filter((i) => i.owner_id === state.activeUserId).length;
  document.getElementById("badge-owned-count").textContent = String(owned);

  const porterJobs = state.bookings.filter((b) =>
    ["ESCROW_LOCKED", "PORTER_ASSIGNED", "IN_TRANSIT_TO_BORROWER", "ACTIVE_RENTAL", "RETURN_REQUESTED"].includes(
      b.status
    )
  ).length;
  document.getElementById("badge-porter-count").textContent = String(porterJobs);

  const valid = state.vault?.chain_integrity?.valid;
  const badge = document.getElementById("badge-vault-valid");
  badge.textContent = valid ? "SHA-256 OK" : "ALERT";
  badge.className = `tab-pill ${valid ? "mint" : "warn"}`;
}

function renderHubPresets() {
  const hubSelect = document.getElementById("hub-select");
  const hubs = state.presets.neighborhoods || {};
  const entries = Object.entries(hubs);
  if (!entries.length) return;
  hubSelect.innerHTML =
    entries
      .map(
        ([key, val]) =>
          `<option value="${escapeHtml(key)}" ${
            val.name === state.originName ? "selected" : ""
          }>${escapeHtml(val.name)}</option>`
      )
      .join("") +
    (Object.values(hubs).some((h) => h.name === state.originName)
      ? ""
      : `<option value="custom" selected>${escapeHtml(state.originName)}</option>`);
}

function renderCategoryChips() {
  const wrap = document.getElementById("category-chips");
  wrap.innerHTML = CATEGORIES.map(
    (cat) =>
      `<button class="cat-chip ${state.category === cat ? "active" : ""}" data-cat="${escapeHtml(
        cat
      )}">${escapeHtml(cat)}</button>`
  ).join("");
}

function renderActiveCustodyStrip() {
  const strip = document.getElementById("active-custody-strip");
  const user = getActiveUser();
  if (!user) return;

  const activeStatuses = [
    "ESCROW_LOCKED",
    "PORTER_ASSIGNED",
    "IN_TRANSIT_TO_BORROWER",
    "ACTIVE_RENTAL",
    "RETURN_REQUESTED",
  ];
  const relevant = state.bookings.filter(
    (b) =>
      activeStatuses.includes(b.status) &&
      (b.borrower_id === user.id || b.owner_id === user.id || user.role === "porter")
  );

  if (!relevant.length) {
    strip.classList.add("hidden");
    strip.innerHTML = "";
    return;
  }

  strip.classList.remove("hidden");
  const stageIdxMap = {
    ESCROW_LOCKED: 0,
    PORTER_ASSIGNED: 1,
    IN_TRANSIT_TO_BORROWER: 2,
    ACTIVE_RENTAL: 3,
    RETURN_REQUESTED: 4,
  };
  const stepNames = ["Escrow", "Pickup DNA", "Transit", "Active", "Return"];

  strip.innerHTML = relevant
    .map((b) => {
      const idx = stageIdxMap[b.status] ?? 0;
      const stepsHtml = stepNames
        .map((lbl, i) => {
          const cls = i < idx ? "done" : i === idx ? "current" : "";
          return `<div class="step-seg ${cls}">${lbl}</div>`;
        })
        .join("");

      let actionHtml = "";
      if (b.status === "IN_TRANSIT_TO_BORROWER" && b.borrower_id === user.id) {
        actionHtml = `
          <div class="inline-row">
            <span class="chip-tag sky mono">Delivery PIN: ${escapeHtml(b.delivery_pin)}</span>
            <span class="chip-tag mint mono">Seal: ${escapeHtml(b.seal_tag || "SEALED")}</span>
            <button class="btn btn-primary btn-sm" data-confirm-delivery="${escapeHtml(b.id)}" data-pin="${escapeHtml(b.delivery_pin)}">Verify Seal &amp; Start Rental</button>
          </div>
        `;
      } else if (b.status === "ACTIVE_RENTAL" && b.borrower_id === user.id) {
        actionHtml = `
          <div class="inline-row" style="flex-wrap:wrap">
            <span class="chip-tag mint mono countdown-clock" data-countdown-due="${escapeHtml(b.due_at || "")}">${formatRemaining(b.due_at)}</span>
            <button class="btn btn-secondary btn-sm" data-extend-booking="${escapeHtml(b.id)}" data-unit="hours" data-val="2">+2h Extend</button>
            <button class="btn btn-amber btn-sm" data-request-return="${escapeHtml(b.id)}">Request Porter Return</button>
          </div>
        `;
      } else if (b.status === "PORTER_ASSIGNED") {
        actionHtml = `
          <div class="inline-row" style="flex-wrap:wrap">
            <span class="chip-tag amber mono">Owner Pickup PIN: ${escapeHtml(b.pickup_pin)}</span>
            <button class="btn btn-secondary btn-sm" data-jump-porter="true">Open Porter Verification →</button>
          </div>
        `;
      } else if (b.status === "RETURN_REQUESTED") {
        actionHtml = `
          <div class="inline-row">
            <span class="chip-tag amber">Porter Return Inspection Pending</span>
            <button class="btn btn-secondary btn-sm" data-jump-porter="true">Inspect &amp; Settle →</button>
          </div>
        `;
      }

      return `
        <div class="custody-card">
          <div class="custody-head">
            <div>
              <div class="inline-row">
                <span class="chip-tag sky">${escapeHtml(b.status.replace(/_/g, " "))}</span>
                <span class="chip-tag amber mono">${b.escrow_token_held} VT Stored Escrow</span>
              </div>
              <h3 style="margin:6px 0 2px;font-size:15px">${escapeHtml(b.item_title)}</h3>
              <p class="muted" style="font-size:12px">
                Owner: ${escapeHtml(b.owner_name)} · Borrower: ${escapeHtml(b.borrower_name)} · ${b.duration_value} ${b.duration_unit}
              </p>
            </div>
            <div class="mono" style="font-size:11px;color:var(--text-muted)">${escapeHtml(b.id)}</div>
          </div>
          <div class="stepper">${stepsHtml}</div>
          ${actionHtml}
        </div>
      `;
    })
    .join("");
}

function renderRadar() {
  const svg = document.getElementById("radar-svg");
  const rMax = Math.max(1, Number(state.radiusKm));
  document.getElementById("radar-subtitle").textContent = `${state.items.length} items within ${rMax} km · Porter pickup & return`;
  document.getElementById("radar-origin-name").textContent = state.originName;

  const rings = [28, 55, 82, 108];
  const ringLabels = rings.map((r, i) => {
    const km = ((rMax * (i + 1)) / 4).toFixed(1);
    return `
      <circle cx="0" cy="0" r="${r}" fill="none" stroke="rgba(148,163,184,0.16)" stroke-dasharray="${
      i === 3 ? "none" : "3 3"
    }" />
      <text x="3" y="${-r + 9}" fill="#64748b" font-size="7" font-family="monospace">${km}km</text>
    `;
  });

  const axes = `
    <line x1="-112" y1="0" x2="112" y2="0" stroke="rgba(148,163,184,0.1)" />
    <line x1="0" y1="-112" x2="0" y2="112" stroke="rgba(148,163,184,0.1)" />
  `;

  const sweep = `
    <g class="radar-sweep">
      <path d="M 0 0 L 0 -108 A 108 108 0 0 1 76 -76 Z" fill="url(#radarGrad)" opacity="0.28" />
    </g>
    <defs>
      <radialGradient id="radarGrad" cx="0%" cy="0%" r="100%">
        <stop offset="0%" stop-color="#10b981" stop-opacity="0.7" />
        <stop offset="100%" stop-color="#10b981" stop-opacity="0" />
      </radialGradient>
    </defs>
  `;

  const pins = state.items
    .map((item) => {
      const scale = 104 / rMax;
      const x = Math.max(-104, Math.min(104, item.dx_km * scale));
      const y = Math.max(-104, Math.min(104, -item.dy_km * scale));
      const fill = item.is_available ? "#10b981" : "#f59e0b";
      return `
        <g class="radar-pin" data-open-item="${escapeHtml(item.id)}" transform="translate(${x.toFixed(1)}, ${y.toFixed(1)})">
          <title>${escapeHtml(item.title)} (${item.distance_km} km · ${item.hourly_rate} VT/hr)</title>
          <circle cx="0" cy="0" r="8" fill="${fill}" opacity="0.22" />
          <circle cx="0" cy="0" r="4.5" fill="${fill}" stroke="#080b12" stroke-width="1.3" />
        </g>
      `;
    })
    .join("");

  const center = `
    <circle cx="0" cy="0" r="6" fill="#38bdf8" stroke="#080b12" stroke-width="1.8" />
  `;

  svg.innerHTML = ringLabels.join("") + axes + sweep + pins + center;
}

function renderExplore() {
  renderActiveCustodyStrip();
  renderRadar();

  const grid = document.getElementById("items-grid");
  if (!state.items.length) {
    grid.innerHTML = `
      <div class="empty-state" style="grid-column:1/-1">
        <strong>No items within ${state.radiusKm} km</strong> matching your filters.<br />
        Try expanding the search range slider or switching categories.
      </div>
    `;
    return;
  }

  grid.innerHTML = state.items
    .map((item) => {
      const thumb = item.photo_data
        ? `<img src="${escapeHtml(item.photo_data)}" alt="${escapeHtml(item.title)}" />`
        : renderItemSvg(item.icon_key, item.accent_color);
      const availBadge = item.is_available
        ? `<span class="chip-tag mint">Ready · ${item.eta_minutes}m Porter ETA</span>`
        : `<span class="chip-tag amber">Out on Rental</span>`;

      return `
        <article class="item-card ${item.is_available ? "" : "unavailable"}">
          <div class="item-top">
            <div class="item-thumb">${thumb}</div>
            <div style="min-width:0;flex:1">
              <div class="item-meta-row">
                <span class="chip-tag">${escapeHtml(item.category)}</span>
                <span class="chip-tag sky mono">${item.distance_km} km</span>
              </div>
              <h3 class="item-title">${escapeHtml(item.title)}</h3>
            </div>
          </div>

          <p class="item-desc">${escapeHtml(item.description)}</p>

          <div class="item-dna-row">
            <span class="mono" title="Porter-checked Item DNA fingerprint">DNA #${escapeHtml(item.item_dna_hash.slice(0, 8))} · ${escapeHtml(item.serial_masked)}</span>
            <span class="chip-tag mint mono">${item.baseline_health_score}/100</span>
          </div>

          <div class="rate-strip">
            <div class="rate-box">
              <div class="lbl">Hourly</div>
              <div class="val mono">${item.hourly_rate} VT</div>
            </div>
            <div class="rate-box">
              <div class="lbl">Daily</div>
              <div class="val mono">${item.daily_rate} VT</div>
            </div>
            <div class="rate-box escrow">
              <div class="lbl">Token Escrow</div>
              <div class="val mono">${item.security_token_deposit} VT</div>
            </div>
          </div>

          <div class="item-foot">
            <div>
              ${availBadge}
              <div class="muted" style="font-size:11.5px;margin-top:4px">${escapeHtml(item.owner_name)} · ${escapeHtml(item.neighborhood)}</div>
            </div>
            <button class="btn ${item.is_available ? "btn-primary" : "btn-secondary"} btn-sm" data-open-item="${escapeHtml(item.id)}">
              ${item.is_available ? "Borrow Now" : "Inspect Kit"}
            </button>
          </div>
        </article>
      `;
    })
    .join("");
}

/* ==================== BOOKING MODAL ==================== */

async function openBookingModal(itemId) {
  const item = state.items.find((i) => i.id === itemId);
  if (!item) return;

  state.modalItemId = itemId;
  state.bookingDurationUnit = "hours";
  state.bookingDurationValue = Math.max(item.min_hours || 1, 4);

  document.getElementById("modal-item-cat").textContent = `${item.category} · ${item.distance_km} km away`;
  document.getElementById("modal-item-title").textContent = item.title;
  document.getElementById("booking-modal").classList.remove("hidden");

  await renderModalBody();
}

async function renderModalBody() {
  const item = state.items.find((i) => i.id === state.modalItemId);
  if (!item) return;
  const user = getActiveUser();
  const body = document.getElementById("modal-body");

  let quote = null;
  if (user) {
    try {
      const qResp = await api(
        `/api/quote?item_id=${encodeURIComponent(item.id)}&borrower_id=${encodeURIComponent(
          user.id
        )}&duration_unit=${encodeURIComponent(state.bookingDurationUnit)}&duration_value=${encodeURIComponent(
          state.bookingDurationValue
        )}&lat=${encodeURIComponent(state.originLat)}&lng=${encodeURIComponent(state.originLng)}`
      );
      quote = qResp.quote;
    } catch (err) {
      quote = null;
    }
  }

  const unit = state.bookingDurationUnit;
  const val = state.bookingDurationValue;
  const maxSlider = unit === "hours" ? 48 : item.max_days || 14;
  const minSlider = unit === "hours" ? item.min_hours || 1 : 1;
  const quickVals = unit === "hours" ? [2, 4, 8, 12, 24].filter((v) => v >= minSlider) : [1, 2, 3, 5, 7].filter((v) => v <= maxSlider);

  const isOwnItem = user && user.id === item.owner_id;
  const isPorter = user && user.role === "porter";

  body.innerHTML = `
    <p class="muted" style="margin-bottom:10px">${escapeHtml(item.description)}</p>
    <div class="item-dna-row" style="margin-bottom:12px">
      <span class="mono">DNA #${escapeHtml(item.item_dna_hash)} · Serial ${escapeHtml(item.serial_masked)}</span>
      <span class="chip-tag mint">${escapeHtml(item.condition_grade)} (${item.baseline_health_score}/100)</span>
    </div>

    <div style="margin-bottom:14px">
      <div class="field-label">Porter Verification Kit Checklist (${item.checklist.length} parts)</div>
      <div class="checklist-pills">
        ${item.checklist.map((c) => `<span class="chip-tag">✓ ${escapeHtml(c)}</span>`).join("")}
      </div>
    </div>

    <div class="duration-toggle">
      <button type="button" class="seg-btn ${unit === "hours" ? "active" : ""}" data-set-unit="hours">Rent by Hours (${item.hourly_rate} VT/hr)</button>
      <button type="button" class="seg-btn ${unit === "days" ? "active" : ""}" data-set-unit="days">Rent by Days (${item.daily_rate} VT/day)</button>
    </div>

    <div class="range-header">
      <span class="field-label" style="margin:0">Duration</span>
      <span class="mono highlight-mint">${val} ${unit}</span>
    </div>
    <input id="modal-duration-slider" type="range" min="${minSlider}" max="${maxSlider}" value="${val}" class="slider" />

    <div class="quick-pills">
      ${quickVals
        .map(
          (qv) =>
            `<button type="button" class="quick-pill ${val === qv ? "active" : ""}" data-set-dur="${qv}">${qv}${
              unit === "hours" ? "h" : "d"
            }</button>`
        )
        .join("")}
    </div>

    ${
      quote
        ? `
      <div class="quote-box">
        <div class="quote-line">
          <span>Rental Fee (${quote.duration_value} ${quote.duration_unit})</span>
          <span class="mono">${quote.rental_fee_vt} VT</span>
        </div>
        <div class="quote-line">
          <span>Porter 2-Way Delivery &amp; DNA Audit (${quote.distance_km} km · ~${quote.eta_minutes}m)</span>
          <span class="mono">${quote.porter_fee_vt} VT</span>
        </div>
        <div class="quote-line" style="color:#fcd34d">
          <span>Stored Damage Token Escrow ${quote.trust_discount_applied ? "(Trusted -15%)" : ""}</span>
          <span class="mono">${quote.escrow_token_vt} VT</span>
        </div>
        <div class="quote-line total">
          <span>Total Upfront Vault Lock</span>
          <span class="mono">${quote.total_upfront_vt} VT</span>
        </div>
      </div>
      ${
        quote.smart_cap_applied
          ? `<div class="smart-callout" style="margin-bottom:10px">Smart Day Cap Applied! Capped at the daily rate — saved you ${quote.smart_savings_vt} VT.</div>`
          : ""
      }
      <div class="escrow-callout" style="margin-bottom:12px">
        <strong>Token Protection Guarantee:</strong> ${quote.escrow_token_vt} VT stays safely inside RelayVault Escrow.
        If Porter verifies zero damage on return, 100% (${quote.escrow_token_vt} VT) refunds to your wallet.
        If damage occurs, compensation up to ${quote.escrow_token_vt} VT is awarded to ${escapeHtml(item.owner_name)}.
      </div>
    `
        : ""
    }

    <div class="inline-row" style="justify-content:space-between">
      <span class="muted" style="font-size:12px">
        ${
          isOwnItem
            ? "You own this listing."
            : isPorter
            ? "Switch to a member persona (e.g., Maya Chen) to borrow."
            : !item.is_available
            ? "Currently checked out by another borrower."
            : quote && !quote.sufficient_balance
            ? `Need ${quote.total_upfront_vt - quote.borrower_balance_vt} more VT — click + VT above.`
            : "Instant Porter dispatch after escrow lock."
        }
      </span>
      <button id="btn-confirm-book" class="btn btn-primary" ${
        !item.is_available || isOwnItem || isPorter || (quote && !quote.sufficient_balance) ? "disabled" : ""
      }>
        Lock ${quote ? quote.total_upfront_vt : ""} VT &amp; Dispatch Porter
      </button>
    </div>
  `;
}

/* ==================== LEND VIEW ==================== */

function renderLendView() {
  const user = getActiveUser();
  if (!user) return;
  document.getElementById("owner-panel-sub").textContent = `Showing listings & loans for ${user.name} (${user.neighborhood})`;

  const myBookings = state.bookings.filter((b) => b.owner_id === user.id);
  const bList = document.getElementById("owner-bookings-list");
  if (!myBookings.length) {
    bList.innerHTML = `<div class="empty-state">No incoming bookings yet for ${escapeHtml(user.name)}.</div>`;
  } else {
    bList.innerHTML = myBookings
      .map((b) => {
        const dmgBadge =
          b.damage_token_award > 0
            ? `<span class="chip-tag amber mono">+${b.damage_token_award} VT Damage Award</span>`
            : "";
        return `
          <div class="subcard">
            <div class="inline-row" style="justify-content:space-between">
              <strong>${escapeHtml(b.item_title)}</strong>
              <span class="chip-tag sky">${escapeHtml(b.status.replace(/_/g, " "))}</span>
            </div>
            <div class="muted" style="font-size:12px">
              Borrower: ${escapeHtml(b.borrower_name)} · Duration: ${b.duration_value} ${b.duration_unit} ·
              Rental: <span class="mono">${b.rental_fee_vt} VT</span> · Stored Escrow: <span class="mono">${b.escrow_token_held} VT</span>
            </div>
            <div class="inline-row" style="flex-wrap:wrap">
              ${
                ["ESCROW_LOCKED", "PORTER_ASSIGNED"].includes(b.status)
                  ? `<span class="chip-tag amber mono">Give Porter Pickup PIN: ${escapeHtml(b.pickup_pin)}</span>`
                  : ""
              }
              ${b.seal_tag ? `<span class="chip-tag mint mono">Seal: ${escapeHtml(b.seal_tag)}</span>` : ""}
              ${dmgBadge}
            </div>
            ${b.damage_notes ? `<div class="muted" style="font-size:12px">${escapeHtml(b.damage_notes)}</div>` : ""}
          </div>
        `;
      })
      .join("");
  }

  const myItems = state.items.filter((i) => i.owner_id === user.id);
  const iList = document.getElementById("owner-items-list");
  if (!myItems.length) {
    iList.innerHTML = `<div class="empty-state">You haven't listed any items within current range. Publish one on the left!</div>`;
  } else {
    iList.innerHTML = myItems
      .map(
        (it) => `
        <div class="subcard">
          <div class="inline-row" style="justify-content:space-between">
            <strong>${escapeHtml(it.title)}</strong>
            <span class="chip-tag ${it.is_available ? "mint" : "amber"}">${
          it.is_available ? "Available" : "In Rental"
        }</span>
          </div>
          <div class="muted" style="font-size:12px">
            ${it.hourly_rate} VT/hr · ${it.daily_rate} VT/day · ${it.security_token_deposit} VT Escrow · DNA #${escapeHtml(it.item_dna_hash.slice(0, 8))}
          </div>
        </div>
      `
      )
      .join("");
  }
}

/* ==================== PORTER CONSOLE ==================== */

function renderPorterView() {
  const user = getActiveUser();
  const isPorter = user && user.role === "porter";
  document.getElementById("porter-role-banner").classList.toggle("hidden", Boolean(isPorter));

  const pickupJobs = state.bookings.filter((b) => ["ESCROW_LOCKED", "PORTER_ASSIGNED"].includes(b.status));
  const transitJobs = state.bookings.filter((b) => b.status === "IN_TRANSIT_TO_BORROWER");
  const returnJobs = state.bookings.filter((b) => ["ACTIVE_RENTAL", "RETURN_REQUESTED"].includes(b.status));

  const pickupEl = document.getElementById("porter-pickup-queue");
  pickupEl.innerHTML = pickupJobs.length
    ? pickupJobs.map((b) => renderPickupJobCard(b, isPorter)).join("")
    : `<div class="empty-state">No items awaiting Porter pickup verification. Book an item in Explore to dispatch a pickup!</div>`;

  const transitEl = document.getElementById("porter-transit-queue");
  transitEl.innerHTML = transitJobs.length
    ? transitJobs
        .map(
          (b) => `
        <div class="subcard">
          <div class="inline-row" style="justify-content:space-between">
            <strong>${escapeHtml(b.item_title)}</strong>
            <span class="chip-tag sky mono">${escapeHtml(b.seal_tag || "SEALED")}</span>
          </div>
          <div class="muted" style="font-size:12px">
            From ${escapeHtml(b.owner_name)} → ${escapeHtml(b.borrower_name)} (${b.distance_km} km)<br/>
            Pickup Health Verified: <strong class="mono">${b.pickup_health_score}/100</strong> · Delivery PIN: <span class="mono">${escapeHtml(b.delivery_pin)}</span>
          </div>
          <div class="inline-row">
            <button class="btn btn-secondary btn-sm" data-sim-delivery="${escapeHtml(b.id)}" data-borrower="${escapeHtml(b.borrower_id)}" data-pin="${escapeHtml(b.delivery_pin)}">
              Confirm Borrower Delivery (${escapeHtml(b.borrower_name)})
            </button>
          </div>
        </div>
      `
        )
        .join("")
    : `<div class="empty-state">No sealed deliveries currently in transit.</div>`;

  const returnEl = document.getElementById("porter-return-queue");
  returnEl.innerHTML = returnJobs.length
    ? returnJobs.map((b) => renderReturnAuditCard(b, isPorter)).join("")
    : `<div class="empty-state">No active rentals awaiting return inspection.</div>`;
}

function renderPickupJobCard(b, isPorter) {
  const defaultSeal = `RV-SEAL-${Math.floor(1000 + Math.random() * 9000)}`;
  return `
    <div class="subcard" data-pickup-card="${escapeHtml(b.id)}">
      <div class="inline-row" style="justify-content:space-between">
        <div>
          <strong>${escapeHtml(b.item_title)}</strong>
          <div class="muted" style="font-size:12px">Owner: ${escapeHtml(b.owner_name)} (${escapeHtml(b.owner_neighborhood)}) → Borrower: ${escapeHtml(b.borrower_name)}</div>
        </div>
        <span class="chip-tag amber mono">${b.escrow_token_held} VT Locked</span>
      </div>

      <div class="item-dna-row">
        <span class="mono">Expected DNA: #${escapeHtml(b.item_dna_hash.slice(0, 10))} · Serial: ${escapeHtml(b.item_serial_masked)}</span>
        <span class="chip-tag sky mono">Demo Owner PIN: ${escapeHtml(b.pickup_pin)}</span>
      </div>

      <div class="form-row-3">
        <div>
          <label class="field-label">Owner Handover PIN</label>
          <input type="text" class="input mono" data-p-pin value="${escapeHtml(b.pickup_pin)}" maxlength="6" />
        </div>
        <div>
          <label class="field-label">Tamper Seal ID</label>
          <input type="text" class="input mono" data-p-seal value="${defaultSeal}" />
        </div>
        <div>
          <label class="field-label">Pickup Health (0-100)</label>
          <input type="number" class="input mono" data-p-health min="0" max="100" value="${b.item_baseline_health}" />
        </div>
      </div>

      <div class="stack-list" style="gap:6px">
        ${b.item_checklist
          .map(
            (part) => `
          <div class="checklist-toggle-row">
            <span>${escapeHtml(part)}</span>
            <select data-p-check="${escapeHtml(part)}">
              <option value="INTACT" selected>✓ Exact Match / Intact</option>
              <option value="MISSING">✕ Missing / Wrong Part</option>
            </select>
          </div>
        `
          )
          .join("")}
      </div>

      <div class="form-row-2">
        <input type="text" class="input" data-p-notes placeholder="Porter pickup verification notes..." />
        <input type="file" accept="image/*" class="input" data-p-photo />
      </div>

      <div class="inline-row" style="justify-content:space-between;flex-wrap:wrap">
        <button class="btn btn-danger btn-sm" ${isPorter ? "" : "disabled"} data-reject-mismatch="${escapeHtml(b.id)}">
          Reject Item Mismatch (100% Refund)
        </button>
        <button class="btn btn-primary btn-sm" ${isPorter ? "" : "disabled"} data-verify-pickup="${escapeHtml(b.id)}">
          Verify Exact Item &amp; Seal Delivery
        </button>
      </div>
    </div>
  `;
}

function renderReturnAuditCard(b, isPorter) {
  const pickupIns = (b.inspections || []).find((ins) => ins.stage === "PICKUP");
  const tiers = state.presets.damage_tiers || {};
  const tierOpts = Object.entries(tiers)
    .map(
      ([k, v]) =>
        `<option value="${escapeHtml(k)}" data-ratio="${v.ratio}">${escapeHtml(v.label)} (~${Math.round(
          v.ratio * 100
        )}%)</option>`
    )
    .join("");

  return `
    <div class="subcard" data-return-card="${escapeHtml(b.id)}" data-escrow="${b.escrow_token_held}">
      <div class="inline-row" style="justify-content:space-between;flex-wrap:wrap">
        <div>
          <strong style="font-size:15px">${escapeHtml(b.item_title)}</strong>
          <div class="muted" style="font-size:12px">
            Borrower: ${escapeHtml(b.borrower_name)} → Owner: ${escapeHtml(b.owner_name)} ·
            Status: <b>${escapeHtml(b.status.replace(/_/g, " "))}</b>
          </div>
        </div>
        <div class="inline-row">
          <span class="chip-tag mint mono countdown-clock" data-countdown-due="${escapeHtml(b.due_at || "")}">${formatRemaining(b.due_at)}</span>
          <span class="chip-tag amber mono">${b.escrow_token_held} VT Stored Escrow</span>
        </div>
      </div>

      <div class="diff-grid">
        <div class="baseline-box">
          <div class="field-label" style="margin:0">Pickup Baseline (Truth Anchor)</div>
          <div class="mono" style="font-size:12px">
            Seal: <b>${escapeHtml(b.seal_tag || "RV-SEAL")}</b><br/>
            Baseline Health: <b>${b.pickup_health_score ?? b.item_baseline_health}/100</b><br/>
            DNA: #${escapeHtml(b.item_dna_hash.slice(0, 10))} (${escapeHtml(b.item_serial_masked)})
          </div>
          <div class="muted" style="font-size:12px">${escapeHtml(
            pickupIns?.notes || "Exact item verified & sealed at pickup."
          )}</div>
          ${
            pickupIns?.evidence_photo_data
              ? `<img src="${escapeHtml(pickupIns.evidence_photo_data)}" alt="Pickup evidence" style="max-height:110px;border-radius:8px;object-fit:cover" />`
              : ""
          }
        </div>

        <div class="audit-box">
          <div class="field-label" style="margin:0">Return Diff Inspection &amp; Token Split</div>

          <div class="stack-list" style="gap:5px">
            ${b.item_checklist
              .map(
                (part) => `
              <div class="checklist-toggle-row">
                <span>${escapeHtml(part)}</span>
                <select data-r-check="${escapeHtml(part)}">
                  <option value="INTACT" selected>✓ Intact</option>
                  <option value="DAMAGED">⚠ Damaged</option>
                  <option value="MISSING">✕ Missing</option>
                </select>
              </div>
            `
              )
              .join("")}
          </div>

          <div class="form-row-2">
            <div>
              <label class="field-label">Damage Assessment Tier</label>
              <select class="input" data-r-tier>${tierOpts}</select>
            </div>
            <div>
              <label class="field-label">Return Health Score (<span data-r-health-val>${b.pickup_health_score ?? 98}</span>/100)</label>
              <input type="range" class="slider" min="0" max="100" value="${b.pickup_health_score ?? 98}" data-r-health />
            </div>
          </div>

          <div>
            <div class="range-header">
              <label class="field-label" style="margin:0">Token Award to Owner (from ${b.escrow_token_held} VT stored)</label>
              <span class="mono" style="color:var(--amber);font-weight:700" data-r-award-label>0 VT</span>
            </div>
            <input type="range" class="slider" min="0" max="${b.escrow_token_held}" value="0" data-r-award />
            <div class="split-meter" style="margin-top:6px">
              <div class="split-owner" data-split-owner style="width:0%"></div>
              <div class="split-borrower" data-split-borrower style="width:100%"></div>
            </div>
            <div class="split-labels" style="margin-top:5px">
              <span style="color:#fcd34d" data-split-owner-txt>Owner Damage Claim: 0 VT</span>
              <span style="color:#6ee7b7" data-split-borrower-txt>Borrower Refund: ${b.escrow_token_held} VT</span>
            </div>
          </div>

          <div class="form-row-2">
            <input type="text" class="input" data-r-notes placeholder="Inspect notes (e.g., lens scratch, missing battery)..." />
            <input type="file" accept="image/*" class="input" data-r-photo />
          </div>

          <div class="inline-row" style="justify-content:flex-end">
            <button class="btn btn-primary btn-sm" ${isPorter ? "" : "disabled"} data-settle-return="${escapeHtml(b.id)}">
              Finalize Inspection &amp; Settle Tokens
            </button>
          </div>
        </div>
      </div>
    </div>
  `;
}

/* ==================== VAULT & LEDGER ==================== */

function renderVaultView() {
  const v = state.vault;
  if (!v) return;
  const m = v.metrics;

  document.getElementById("vault-kpis").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Tokens Locked in Escrow</div>
      <div class="kpi-value mono" style="color:var(--amber)">${m.active_escrow_tokens_vt} VT</div>
      <div class="muted" style="font-size:12px">${m.active_escrow_bookings} active protected rentals</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Damage Claims Paid to Owners</div>
      <div class="kpi-value mono" style="color:var(--rose)">${m.total_damage_paid_vt} VT</div>
      <div class="muted" style="font-size:12px">Released upon Porter verification</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Clean Escrow Refunds</div>
      <div class="kpi-value mono" style="color:var(--mint)">${m.total_escrow_refunded_vt} VT</div>
      <div class="muted" style="font-size:12px">Returned safely to borrowers</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Settled Audits</div>
      <div class="kpi-value mono" style="color:var(--sky)">${m.settled_bookings}</div>
      <div class="muted" style="font-size:12px">${v.chain_integrity.checked_entries} hash-chained events</div>
    </div>
  `;

  const chainBadge = document.getElementById("chain-badge");
  const ok = v.chain_integrity.valid;
  chainBadge.className = `chain-badge ${ok ? "" : "invalid"}`;
  chainBadge.textContent = ok
    ? `CHAIN VERIFIED · ${v.chain_integrity.checked_entries} Entries · Head #${(
        v.chain_integrity.head_hash || ""
      ).slice(0, 10)}`
    : `TAMPER DETECTED AT #${v.chain_integrity.broken_seq_id}`;

  document.getElementById("ledger-tbody").innerHTML = v.entries
    .map(
      (e) => `
      <tr>
        <td class="mono">${e.seq_id}</td>
        <td><span class="chip-tag ${
          e.event_type.includes("DAMAGE")
            ? "amber"
            : e.event_type.includes("REFUND")
            ? "mint"
            : "sky"
        }">${escapeHtml(e.event_type)}</span></td>
        <td class="mono">${escapeHtml(e.booking_id || "—")}</td>
        <td>${escapeHtml(e.from_user_name)} → <b>${escapeHtml(e.to_user_name)}</b></td>
        <td class="mono"><b>${e.amount_vt} VT</b></td>
        <td>${escapeHtml(e.description)}</td>
        <td><span class="hash-pill mono" title="Prev: ${escapeHtml(e.prev_hash)}">${escapeHtml(
        e.entry_hash.slice(0, 12)
      )}...</span></td>
      </tr>
    `
    )
    .join("");

  const settled = state.bookings.filter((b) =>
    ["SETTLED", "SETTLED_WITH_DAMAGE_CLAIM", "MISMATCH_REJECTED"].includes(b.status)
  );
  const archEl = document.getElementById("settled-archive-list");
  archEl.innerHTML = settled.length
    ? settled
        .map(
          (b) => `
        <div class="subcard">
          <div class="inline-row" style="justify-content:space-between;flex-wrap:wrap">
            <div>
              <strong>${escapeHtml(b.item_title)}</strong>
              <span class="muted" style="font-size:12px"> (${escapeHtml(b.borrower_name)} ← ${escapeHtml(b.owner_name)})</span>
            </div>
            <div class="inline-row">
              <span class="chip-tag ${
                b.status === "SETTLED" ? "mint" : b.status === "MISMATCH_REJECTED" ? "rose" : "amber"
              }">${escapeHtml(b.status.replace(/_/g, " "))}</span>
              ${
                b.damage_token_award > 0
                  ? `<span class="chip-tag amber mono">${b.damage_token_award} VT → Owner</span>`
                  : ""
              }
              <span class="chip-tag mint mono">${b.refund_token_amount} VT → Borrower</span>
            </div>
          </div>
          <div class="muted" style="font-size:12px">
            Pickup Health: <b>${b.pickup_health_score ?? "—"}</b> → Return Health: <b>${
            b.return_health_score ?? "—"
          }</b> · ${escapeHtml(b.damage_notes || "Verified settlement complete.")}
          </div>
        </div>
      `
        )
        .join("")
    : `<div class="empty-state">No settled rentals yet.</div>`;
}

/* ==================== EVENT WIRING ==================== */

function switchView(viewName) {
  state.view = viewName;
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-view") === viewName);
  });
  document.querySelectorAll(".view-section").forEach((sec) => {
    sec.classList.toggle("active", sec.id === `view-${viewName}`);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  // Navigation tabs
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.getAttribute("data-view")));
  });

  // Persona switcher
  document.getElementById("persona-select").addEventListener("change", (e) => {
    state.activeUserId = e.target.value;
    const u = getActiveUser();
    if (u && u.role !== "porter") {
      state.originLat = u.lat;
      state.originLng = u.lng;
      state.originName = u.neighborhood;
    }
    renderTopBar();
    renderHubPresets();
    refreshItemsOnly().then(() => {
      renderLendView();
      renderPorterView();
    });
  });

  // Top-up VT
  document.getElementById("btn-topup").addEventListener("click", async () => {
    try {
      const resp = await api(`/api/users/${encodeURIComponent(state.activeUserId)}/topup`, {
        method: "POST",
        body: JSON.stringify({ amount_vt: 500 }),
      });
      showToast(`Added +500 VT to ${resp.user.name}. New balance: ${resp.user.token_balance} VT`);
      await refreshAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Reset Demo
  document.getElementById("btn-reset-demo").addEventListener("click", async () => {
    try {
      await api("/api/demo/reset", { method: "POST", body: "{}" });
      state.activeUserId = "usr_maya";
      state.originLat = 12.9716;
      state.originLng = 77.6412;
      state.originName = "Indiranagar Central";
      state.radiusKm = 10;
      state.category = "All";
      state.searchQuery = "";
      state.availableOnly = false;
      document.getElementById("radius-slider").value = "10";
      document.getElementById("radius-value").textContent = "10 km";
      document.getElementById("search-input").value = "";
      document.getElementById("available-only-toggle").checked = false;
      showToast("Demo database and filters reset to clean initial state.");
      await refreshAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Hub selector & GPS
  document.getElementById("hub-select").addEventListener("change", (e) => {
    const hub = state.presets.neighborhoods?.[e.target.value];
    if (!hub) return;
    state.originLat = hub.lat;
    state.originLng = hub.lng;
    state.originName = hub.name;
    refreshItemsOnly();
  });

  document.getElementById("btn-geolocate").addEventListener("click", () => {
    if (!navigator.geolocation) {
      showToast("Geolocation is not supported in this browser.", true);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        state.originLat = pos.coords.latitude;
        state.originLng = pos.coords.longitude;
        state.originName = "Live GPS Location";
        renderHubPresets();
        await refreshItemsOnly();
        showToast("Updated origin to your live GPS coordinates.");
      },
      () => showToast("Location permission denied or unavailable; using neighborhood hub.", true),
      { enableHighAccuracy: false, timeout: 5000 }
    );
  });

  // Range slider, Search, Available toggle
  document.getElementById("radius-slider").addEventListener("input", (e) => {
    state.radiusKm = Number(e.target.value);
    document.getElementById("radius-value").textContent = `${state.radiusKm} km`;
    refreshItemsOnly();
  });

  document.getElementById("search-input").addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    refreshItemsOnly();
  });

  document.getElementById("available-only-toggle").addEventListener("change", (e) => {
    state.availableOnly = e.target.checked;
    refreshItemsOnly();
  });

  document.getElementById("category-chips").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-cat]");
    if (!btn) return;
    state.category = btn.getAttribute("data-cat");
    renderCategoryChips();
    refreshItemsOnly();
  });

  // Switch to Porter button
  document.getElementById("btn-switch-porter").addEventListener("click", () => {
    const porter = state.users.find((u) => u.role === "porter");
    if (!porter) return;
    state.activeUserId = porter.id;
    renderAll();
    showToast(`Switched to ${porter.name} (Certified Porter).`);
  });

  // Smart deposit suggester in Create Item form
  document.getElementById("item-value").addEventListener("input", (e) => {
    const val = Number(e.target.value || 0);
    const suggested = Math.max(10, Math.round(val * 0.32));
    document.getElementById("deposit-suggestion").textContent = `Suggested: ${suggested} VT (~32% of replacement value)`;
  });

  // Create Item submit
  document.getElementById("create-item-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const user = getActiveUser();
    if (!user) return;
    const [grade, healthStr] = document.getElementById("item-grade").value.split("|");
    const fileInput = document.getElementById("item-photo");
    try {
      const photoData = fileInput.files[0] ? await readImageAsDataUrl(fileInput.files[0]) : null;
      const resp = await api("/api/items", {
        method: "POST",
        body: JSON.stringify({
          owner_id: user.id,
          title: document.getElementById("item-title").value,
          category: document.getElementById("item-category").value,
          description: document.getElementById("item-desc").value,
          hourly_rate: Number(document.getElementById("item-hourly").value),
          daily_rate: Number(document.getElementById("item-daily").value),
          replacement_value: Number(document.getElementById("item-value").value),
          security_token_deposit: Number(document.getElementById("item-deposit").value),
          serial_masked: document.getElementById("item-serial").value,
          condition_grade: grade,
          baseline_health_score: Number(healthStr),
          checklist: document.getElementById("item-checklist").value,
          photo_data: photoData,
        }),
      });
      showToast(`Published "${resp.item.title}" with DNA #${resp.item.item_dna_hash.slice(0, 8)}!`);
      e.target.reset();
      await refreshAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Modal close
  document.getElementById("modal-close").addEventListener("click", () => {
    document.getElementById("booking-modal").classList.add("hidden");
  });
  document.getElementById("booking-modal").addEventListener("click", (e) => {
    if (e.target.id === "booking-modal") {
      document.getElementById("booking-modal").classList.add("hidden");
    }
  });

  // Delegated clicks & inputs across dynamic views
  document.body.addEventListener("click", async (e) => {
    const openItem = e.target.closest("[data-open-item]");
    if (openItem) {
      await openBookingModal(openItem.getAttribute("data-open-item"));
      return;
    }

    const setUnit = e.target.closest("[data-set-unit]");
    if (setUnit) {
      state.bookingDurationUnit = setUnit.getAttribute("data-set-unit");
      state.bookingDurationValue = state.bookingDurationUnit === "hours" ? 4 : 2;
      await renderModalBody();
      return;
    }

    const setDur = e.target.closest("[data-set-dur]");
    if (setDur) {
      state.bookingDurationValue = Number(setDur.getAttribute("data-set-dur"));
      await renderModalBody();
      return;
    }

    if (e.target.id === "btn-confirm-book") {
      const user = getActiveUser();
      if (!user || !state.modalItemId) return;
      try {
        const resp = await api("/api/bookings", {
          method: "POST",
          body: JSON.stringify({
            item_id: state.modalItemId,
            borrower_id: user.id,
            duration_unit: state.bookingDurationUnit,
            duration_value: state.bookingDurationValue,
            origin_lat: state.originLat,
            origin_lng: state.originLng,
          }),
        });
        document.getElementById("booking-modal").classList.add("hidden");
        showToast(
          `Escrow locked (${resp.booking.escrow_token_held} VT deposit)! Porter dispatched for DNA verification.`
        );
        await refreshAll();
      } catch (err) {
        showToast(err.message, true);
      }
      return;
    }

    const jumpPorter = e.target.closest("[data-jump-porter]");
    if (jumpPorter) {
      switchView("porter");
      return;
    }

    const confirmDeliv = e.target.closest("[data-confirm-delivery]");
    if (confirmDeliv) {
      const id = confirmDeliv.getAttribute("data-confirm-delivery");
      const pin = confirmDeliv.getAttribute("data-pin");
      try {
        await api(`/api/bookings/${encodeURIComponent(id)}/confirm-delivery`, {
          method: "POST",
          body: JSON.stringify({ borrower_id: state.activeUserId, delivery_pin: pin }),
        });
        showToast("Seal verified! Rental timer is now live.");
        await refreshAll();
      } catch (err) {
        showToast(err.message, true);
      }
      return;
    }

    const simDeliv = e.target.closest("[data-sim-delivery]");
    if (simDeliv) {
      try {
        await api(`/api/bookings/${encodeURIComponent(simDeliv.getAttribute("data-sim-delivery"))}/confirm-delivery`, {
          method: "POST",
          body: JSON.stringify({
            borrower_id: simDeliv.getAttribute("data-borrower"),
            delivery_pin: simDeliv.getAttribute("data-pin"),
          }),
        });
        showToast("Delivery confirmed with intact tamper seal. Rental is now ACTIVE!");
        await refreshAll();
      } catch (err) {
        showToast(err.message, true);
      }
      return;
    }

    const extendBtn = e.target.closest("[data-extend-booking]");
    if (extendBtn) {
      const id = extendBtn.getAttribute("data-extend-booking");
      try {
        await api(`/api/bookings/${encodeURIComponent(id)}/extend`, {
          method: "POST",
          body: JSON.stringify({
            borrower_id: state.activeUserId,
            extra_unit: extendBtn.getAttribute("data-unit"),
            extra_value: Number(extendBtn.getAttribute("data-val")),
          }),
        });
        showToast("Rental extended by +2 hours!");
        await refreshAll();
      } catch (err) {
        showToast(err.message, true);
      }
      return;
    }

    const reqRetBtn = e.target.closest("[data-request-return]");
    if (reqRetBtn) {
      const id = reqRetBtn.getAttribute("data-request-return");
      try {
        await api(`/api/bookings/${encodeURIComponent(id)}/request-return`, {
          method: "POST",
          body: JSON.stringify({ actor_id: state.activeUserId }),
        });
        showToast("Porter return pickup requested! Switch to Porter Console to inspect & settle.");
        await refreshAll();
      } catch (err) {
        showToast(err.message, true);
      }
      return;
    }

    // Porter pickup verify OR mismatch reject
    const verifyBtn = e.target.closest("[data-verify-pickup], [data-reject-mismatch]");
    if (verifyBtn) {
      const isVerify = verifyBtn.hasAttribute("data-verify-pickup");
      const bookingId = verifyBtn.getAttribute(isVerify ? "data-verify-pickup" : "data-reject-mismatch");
      const card = verifyBtn.closest("[data-pickup-card]");
      const checklist = Array.from(card.querySelectorAll("[data-p-check]")).map((sel) => ({
        label: sel.getAttribute("data-p-check"),
        status: sel.value,
      }));
      const photoEl = card.querySelector("[data-p-photo]");
      try {
        const photoData = photoEl?.files?.[0] ? await readImageAsDataUrl(photoEl.files[0]) : null;
        const resp = await api(`/api/bookings/${encodeURIComponent(bookingId)}/porter-pickup`, {
          method: "POST",
          body: JSON.stringify({
            porter_id: state.activeUserId,
            exact_item_match: isVerify,
            pickup_pin: card.querySelector("[data-p-pin]").value,
            seal_tag: card.querySelector("[data-p-seal]").value,
            health_score: Number(card.querySelector("[data-p-health]").value),
            notes: card.querySelector("[data-p-notes]").value,
            checklist_results: checklist,
            evidence_photo_data: photoData,
          }),
        });
        if (isVerify) {
          showToast(`Verified exact item & locked seal ${resp.booking.seal_tag}. En route!`);
        } else {
          showToast(`Item mismatch rejected! Refunded ${resp.booking.refund_token_amount} VT 100% to borrower.`);
        }
        await refreshAll();
      } catch (err) {
        showToast(err.message, true);
      }
      return;
    }

    // Porter return audit & token settlement
    const settleBtn = e.target.closest("[data-settle-return]");
    if (settleBtn) {
      const bookingId = settleBtn.getAttribute("data-settle-return");
      const card = settleBtn.closest("[data-return-card]");
      const checklist = Array.from(card.querySelectorAll("[data-r-check]")).map((sel) => ({
        label: sel.getAttribute("data-r-check"),
        status: sel.value,
      }));
      const photoEl = card.querySelector("[data-r-photo]");
      const severity = card.querySelector("[data-r-tier]").value;
      const award = Number(card.querySelector("[data-r-award]").value);
      const returnHealth = Number(card.querySelector("[data-r-health]").value);

      try {
        const photoData = photoEl?.files?.[0] ? await readImageAsDataUrl(photoEl.files[0]) : null;
        const resp = await api(`/api/bookings/${encodeURIComponent(bookingId)}/porter-return`, {
          method: "POST",
          body: JSON.stringify({
            porter_id: state.activeUserId,
            damage_severity: severity,
            damage_token_award: award,
            return_health_score: returnHealth,
            checklist_results: checklist,
            notes: card.querySelector("[data-r-notes]").value,
            evidence_photo_data: photoData,
          }),
        });
        const b = resp.booking;
        if (b.damage_token_award > 0) {
          showToast(
            `Settled! Awarded ${b.damage_token_award} VT to ${b.owner_name} for damage; refunded ${b.refund_token_amount} VT to ${b.borrower_name}.`
          );
        } else {
          showToast(`Spotless return! Refunded 100% (${b.refund_token_amount} VT) to ${b.borrower_name}.`);
        }
        await refreshAll();
      } catch (err) {
        showToast(err.message, true);
      }
    }
  });

  // Live modal slider & Porter return split slider updates
  document.body.addEventListener("input", (e) => {
    if (e.target.id === "modal-duration-slider") {
      state.bookingDurationValue = Number(e.target.value);
      renderModalBody();
      return;
    }

    if (e.target.hasAttribute("data-r-health")) {
      const card = e.target.closest("[data-return-card]");
      card.querySelector("[data-r-health-val]").textContent = e.target.value;
      return;
    }

    if (e.target.hasAttribute("data-r-award")) {
      const card = e.target.closest("[data-return-card]");
      updateSplitUI(card, Number(e.target.value));
    }
  });

  document.body.addEventListener("change", (e) => {
    if (e.target.hasAttribute("data-r-tier")) {
      const card = e.target.closest("[data-return-card]");
      const escrow = Number(card.getAttribute("data-escrow"));
      const opt = e.target.options[e.target.selectedIndex];
      const ratio = Number(opt.getAttribute("data-ratio") || 0);
      const award = ratio <= 0 ? 0 : Math.min(escrow, Math.max(1, Math.round(escrow * ratio)));
      card.querySelector("[data-r-award]").value = String(award);
      const healthEl = card.querySelector("[data-r-health]");
      const suggestedHealth = Math.max(10, Math.round(98 - ratio * 75));
      healthEl.value = String(suggestedHealth);
      card.querySelector("[data-r-health-val]").textContent = String(suggestedHealth);
      updateSplitUI(card, award);
    }
  });

  function updateSplitUI(card, award) {
    const escrow = Math.max(1, Number(card.getAttribute("data-escrow")));
    const refund = Math.max(0, escrow - award);
    const ownerPct = Math.round((award / escrow) * 100);
    const borrowerPct = 100 - ownerPct;
    card.querySelector("[data-r-award-label]").textContent = `${award} VT`;
    card.querySelector("[data-split-owner]").style.width = `${ownerPct}%`;
    card.querySelector("[data-split-borrower]").style.width = `${borrowerPct}%`;
    card.querySelector("[data-split-owner-txt]").textContent = `Owner Damage Claim: ${award} VT`;
    card.querySelector("[data-split-borrower-txt]").textContent = `Borrower Refund: ${refund} VT`;
  }

  // Initial load + countdown tick
  refreshAll().catch((err) => showToast(err.message, true));
  setInterval(updateCountdowns, 1000);
});
