/* Shared API client, Turkish formatters, SVG icon library, studio product artwork, drawer & modal helpers */
window.TeknoApp = window.TeknoApp || {};

(function (ns) {
  ns.state = {
    cms: {},
    categories: [],
    products: [],
    user: null,
    needsAdminSetup: false,
    cart: JSON.parse(localStorage.getItem("tekno_cart_v1") || "[]"),
    view: "public",
    publicSection: "home",
    customerTab: "overview",
    adminTab: "overview",
    sidebarCollapsed: false,
    mobileSidebarOpen: false,
    searchQuery: "",
    selectedCategory: "",
    sortBy: "featured",
    adminData: {},
    notifications: [],
  };

  const ICONS = {
    dashboard: '<path d="M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z"/>',
    box: '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/>',
    layers: '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>',
    warehouse: '<path d="M22 8.35V20a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8.35A2 2 0 0 1 3.26 6.5l8-3.2a2 2 0 0 1 1.48 0l8 3.2A2 2 0 0 1 22 8.35Z"/><path d="M6 18h12"/><path d="M6 14h12"/>',
    cart: '<circle cx="9" cy="21" r="1"/><circle cx="20" cy="21" r="1"/><path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6"/>',
    store: '<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
    wallet: '<rect x="2" y="5" width="20" height="14" rx="2"/><line x1="2" y1="10" x2="22" y2="10"/>',
    truck: '<rect x="1" y="3" width="15" height="13"/><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/>',
    receipt: '<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M8 7h8"/><path d="M8 11h8"/><path d="M8 15h5"/>',
    chart: '<line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/>',
    users: '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    bell: '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
    globe: '<circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09c-.66 0-1.25.4-1.51 1z"/>',
    shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>',
    search: '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
    eye: '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>',
    check: '<polyline points="20 6 9 17 4 12"/>',
    star: '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
    phone: '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.127.96.361 1.903.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.907.339 1.85.573 2.81.7A2 2 0 0 1 22 16.92z"/>',
    zap: '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    battery: '<rect x="1" y="6" width="18" height="12" rx="2"/><line x1="23" y1="13" x2="23" y2="11"/>',
    headphones: '<path d="M3 18v-6a9 9 0 0 1 18 0v6"/><path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3zM3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z"/>',
    speaker: '<rect x="4" y="2" width="16" height="20" rx="2"/><circle cx="12" cy="14" r="4"/><line x1="12" y1="6" x2="12.01" y2="6"/>',
    watch: '<circle cx="12" cy="12" r="7"/><polyline points="12 9 12 12 13.5 13.5"/><path d="M16.51 17.35l-.35 3.83a2 2 0 0 1-2 1.82H9.83a2 2 0 0 1-2-1.82l-.35-3.83m.01-10.7l.35-3.83A2 2 0 0 1 9.83 1h4.35a2 2 0 0 1 2 1.82l.35 3.83"/>',
    laptop: '<rect x="2" y="3" width="20" height="14" rx="2"/><line x1="2" y1="20" x2="22" y2="20"/>',
    smartphone: '<rect x="5" y="2" width="14" height="20" rx="2"/><line x1="12" y1="18" x2="12.01" y2="18"/>',
    gamepad: '<rect x="2" y="6" width="20" height="12" rx="4"/><line x1="6" y1="12" x2="10" y2="12"/><line x1="8" y1="10" x2="8" y2="14"/><line x1="15" y1="13" x2="15.01" y2="13"/><line x1="18" y1="11" x2="18.01" y2="11"/>',
    cable: '<path d="M4 9a2 2 0 0 1-2-2V5h6v2a2 2 0 0 1-2 2Z"/><path d="M5 9v5a4 4 0 0 0 8 0V9a4 4 0 0 1 8 0v6"/><path d="M18 15h6v2a2 2 0 0 1-2 2h-2a2 2 0 0 1-2-2Z"/>',
    cpu: '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><line x1="9" y1="1" x2="9" y2="4"/><line x1="15" y1="1" x2="15" y2="4"/><line x1="9" y1="20" x2="9" y2="23"/><line x1="15" y1="20" x2="15" y2="23"/>',
    menu: '<line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="18" x2="21" y2="18"/>',
    plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
    download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
  };

  ns.icon = function (name, size = 18) {
    const inner = ICONS[name] || ICONS.box;
    return `<span class="ico" style="width:${size}px;height:${size}px;"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${inner}</svg></span>`;
  };

  ns.categoryIconName = function (catNameOrSlug) {
    const s = String(catNameOrSlug || "").toLowerCase();
    if (s.includes("kablo")) return "cable";
    if (s.includes("adapt")) return "zap";
    if (s.includes("power")) return "battery";
    if (s.includes("kulakl")) return "headphones";
    if (s.includes("hoparl")) return "speaker";
    if (s.includes("saat")) return "watch";
    if (s.includes("bilgisayar")) return "laptop";
    if (s.includes("telefon")) return "smartphone";
    if (s.includes("oyun")) return "gamepad";
    return "cpu";
  };

  ns.productArtwork = function (p) {
    if (p.main_image_url && !p.main_image_url.startsWith("data:image/svg+xml")) {
      return `<img class="product-thumb" loading="lazy" src="${ns.esc(p.main_image_url)}" alt="${ns.esc(p.name)}" />`;
    }
    const icoKey = ns.categoryIconName(p.category_name || p.name);
    const palettes = {
      cable: ["#0f172a", "#0066FF", "#38bdf8"],
      zap: ["#0a1128", "#2563eb", "#60a5fa"],
      battery: ["#0b132b", "#059669", "#34d399"],
      headphones: ["#111827", "#4f46e5", "#818cf8"],
      speaker: ["#0f172a", "#0284c7", "#38bdf8"],
      watch: ["#0a1128", "#0ea5e9", "#7dd3fc"],
      laptop: ["#111827", "#3b82f6", "#93c5fd"],
      smartphone: ["#0c152e", "#0066FF", "#60a5fa"],
      gamepad: ["#13112c", "#7c3aed", "#a78bfa"],
      cpu: ["#0a1128", "#0066FF", "#38bdf8"],
    };
    const [bg, c1, c2] = palettes[icoKey] || palettes.cpu;
    const svgPath = ICONS[icoKey] || ICONS.box;
    return `
      <div class="product-thumb" style="background:radial-gradient(circle at 75% 22%, ${c1}55, transparent 52%), radial-gradient(circle at 20% 85%, ${c2}33, transparent 50%), linear-gradient(155deg, ${bg}, #162447);display:flex;flex-direction:column;align-items:center;justify-content:center;padding:24px;position:relative;">
        <div style="width:76px;height:76px;border-radius:22px;background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.18);display:flex;align-items:center;justify-content:center;color:#fff;box-shadow:0 14px 32px rgba(0,0,0,0.35);">
          <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${svgPath}</svg>
        </div>
        <div style="margin-top:14px;font-family:var(--font-mono);font-size:11px;letter-spacing:0.08em;color:#cbd5e1;background:rgba(255,255,255,0.08);padding:4px 10px;border-radius:999px;">${ns.esc(p.brand)} • ${ns.esc(p.sku)}</div>
      </div>`;
  };

  ns.esc = function (str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  };

  ns.formatTRY = function (val) {
    const num = Number(val || 0);
    return (
      new Intl.NumberFormat("tr-TR", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }).format(num) + " ₺"
    );
  };

  ns.formatDateTR = function (isoStr) {
    if (!isoStr) return "-";
    try {
      const d = new Date(isoStr.length === 10 ? isoStr + "T12:00:00+03:00" : isoStr);
      return new Intl.DateTimeFormat("tr-TR", {
        timeZone: "Europe/Istanbul",
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
      }).format(d);
    } catch {
      return isoStr;
    }
  };

  ns.formatDateTimeTR = function (isoStr) {
    if (!isoStr) return "-";
    try {
      const d = new Date(isoStr);
      return new Intl.DateTimeFormat("tr-TR", {
        timeZone: "Europe/Istanbul",
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      }).format(d);
    } catch {
      return isoStr;
    }
  };

  ns.toast = function (message, type = "info") {
    const root = document.getElementById("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    root.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  };

  ns.openModal = function (title, htmlContent) {
    const root = document.getElementById("modal-root");
    if (!root) return;
    root.innerHTML = `
      <div class="modal-backdrop" onclick="if(event.target===this) TeknoApp.closeModal()">
        <div class="modal-card">
          <div class="modal-head">
            <h3 style="margin:0;color:#0A1128;font-size:18px;">${ns.esc(title)}</h3>
            <button class="btn btn-ghost btn-sm" onclick="TeknoApp.closeModal()">✕ Kapat</button>
          </div>
          <div>${htmlContent}</div>
        </div>
      </div>
    `;
  };

  ns.closeModal = function () {
    const root = document.getElementById("modal-root");
    if (root) root.innerHTML = "";
  };

  ns.openDrawer = function (title, bodyHtml, footHtml = "") {
    const root = document.getElementById("drawer-root");
    if (!root) return;
    root.innerHTML = `
      <div class="drawer-backdrop" onclick="if(event.target===this) TeknoApp.closeDrawer()">
        <div class="drawer-panel">
          <div class="drawer-head">
            <h3 style="margin:0;font-size:18px;color:#0A1128;">${ns.esc(title)}</h3>
            <button class="btn btn-ghost btn-sm" onclick="TeknoApp.closeDrawer()">✕ Kapat</button>
          </div>
          <div class="drawer-body">${bodyHtml}</div>
          ${footHtml ? `<div class="drawer-foot">${footHtml}</div>` : ""}
        </div>
      </div>
    `;
  };

  ns.closeDrawer = function () {
    const root = document.getElementById("drawer-root");
    if (root) root.innerHTML = "";
  };

  ns.api = async function (path, options = {}) {
    const opts = {
      method: options.method || "GET",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      credentials: "same-origin",
    };
    if (options.body !== undefined) {
      opts.body = typeof options.body === "string" ? options.body : JSON.stringify(options.body);
    }
    const res = await fetch(path, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `İstek başarısız (${res.status})`);
    }
    return data;
  };

  ns.saveCart = function () {
    localStorage.setItem("tekno_cart_v1", JSON.stringify(ns.state.cart));
  };

  ns.addToCart = function (productId, qty, variantId = "") {
    const prod = ns.state.products.find((p) => p.id === productId);
    if (!prod) return;
    const quantity = Math.max(prod.min_order_qty || 1, Number(qty || prod.min_order_qty || 1));
    const idx = ns.state.cart.findIndex((c) => c.product_id === productId && (c.variant_id || "") === (variantId || ""));
    if (idx >= 0) {
      ns.state.cart[idx].quantity += quantity;
    } else {
      ns.state.cart.push({
        product_id: productId,
        variant_id: variantId || "",
        name: prod.name,
        sku: prod.sku,
        wholesale_price: prod.wholesale_price,
        min_order_qty: prod.min_order_qty,
        max_order_qty: prod.max_order_qty,
        available_stock: prod.available_stock,
        quantity,
      });
    }
    ns.saveCart();
    ns.toast(`${prod.name} (${quantity} adet) sepete eklendi.`, "success");
    ns.render();
  };

  ns.hasPerm = function (perm) {
    const u = ns.state.user;
    if (!u || !u.is_staff) return false;
    if (u.is_super_admin) return true;
    return (u.permissions || []).includes(perm);
  };

  ns.statusBadge = function (status) {
    const map = {
      new: ["Yeni", "badge-blue"],
      confirmed: ["Onaylandı", "badge-blue"],
      preparing: ["Hazırlanıyor", "badge-amber"],
      ready_for_pickup: ["Teslime Hazır", "badge-blue"],
      meeting_scheduled: ["Randevu Planlandı", "badge-amber"],
      delivered: ["Teslim Edildi", "badge-green"],
      cancelled: ["İptal Edildi", "badge-red"],
      return_requested: ["İade Talebi", "badge-amber"],
      returned: ["İade Edildi", "badge-gray"],
      pending: ["Onay Bekliyor", "badge-amber"],
      approved: ["Onaylı", "badge-green"],
      rejected: ["Reddedildi", "badge-red"],
      suspended: ["Askıda", "badge-red"],
      active: ["Aktif", "badge-green"],
      draft: ["Taslak", "badge-gray"],
      archived: ["Arşiv", "badge-gray"],
    };
    const [label, cls] = map[status] || [status, "badge-gray"];
    return `<span class="badge badge-dot ${cls}">${ns.esc(label)}</span>`;
  };
})(window.TeknoApp);
