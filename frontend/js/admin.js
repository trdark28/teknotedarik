/* Admin ERP Shell (All 17 Navigation Modules) */
(function (ns) {
  ns.adminNav = [
    ["overview", "Genel Bakış", "dashboard", null, "GENEL"],
    ["products", "Ürün Yönetimi", "box", "products.view", "KATALOG VE STOK"],
    ["categories", "Kategoriler", "layers", "products.view", null],
    ["inventory", "Stok Yönetimi", "warehouse", "inventory.view", null],
    ["warehouses", "Depolar", "store", "inventory.view", null],
    ["orders", "Siparişler", "cart", "orders.view", "SATIŞ VE BAYİLER"],
    ["businesses", "Dükkânlar", "users", "customers.view", null],
    ["accounting", "Muhasebe ve Finans", "wallet", "accounting.view", "FİNANS VE MUHASEBE"],
    ["purchasing", "Ürün Alımları", "truck", "purchasing.view", null],
    ["expenses", "Giderler", "receipt", "accounting.view", null],
    ["payments", "Ödemeler", "wallet", "accounting.view", null],
    ["reports", "Raporlar", "chart", "reports.view", null],
    ["staff", "Personel Yönetimi", "users", "staff.manage", "YÖNETİM VE GÜVENLİK"],
    ["notifications", "Bildirimler", "bell", null, null],
    ["cms", "Web Sitesi Yönetimi", "globe", "cms.manage", null],
    ["settings", "Ayarlar", "settings", "settings.manage", null],
    ["audit", "Güvenlik ve İşlem Geçmişi", "shield", "audit.view", null],
  ];

  ns.renderAdmin = function () {
    const s = ns.state;
    const u = s.user;
    const d = s.adminData;

    const visibleNav = ns.adminNav.filter(([, , , perm]) => !perm || ns.hasPerm(perm));

    const sidebarHtml = `
      <aside class="erp-sidebar ${s.sidebarCollapsed ? "collapsed" : ""} ${s.mobileSidebarOpen ? "mobile-open" : ""}">
        <div class="sb-header">
          <span class="sb-text" style="font-family:var(--font-display);font-weight:800;letter-spacing:0.4px;">TEKNOTEDARİK ERP</span>
          <button class="btn btn-ghost btn-sm" style="color:#fff;" onclick="TeknoApp.toggleSidebar()">${ns.icon("menu", 17)}</button>
        </div>
        <nav class="sb-nav">
          ${visibleNav
            .map(
              ([key, label, ico, , groupLabel]) => `
            ${groupLabel ? `<div class="sb-group-label">${groupLabel}</div>` : ""}
            <button class="sb-item ${s.adminTab === key ? "active" : ""}" onclick="TeknoApp.setAdminTab('${key}')">
              ${ns.icon(ico, 17)}
              <span class="sb-text">${label}</span>
            </button>`
            )
            .join("")}
          <hr style="border:none;border-top:1px solid rgba(255,255,255,0.08);margin:12px 0;" />
          <button class="sb-item" onclick="TeknoApp.state.view='public';TeknoApp.render();">${ns.icon("globe", 17)}<span class="sb-text">Kamuya Açık Site</span></button>
          <button class="sb-item" onclick="TeknoApp.logout()">${ns.icon("logout", 17)}<span class="sb-text">Güvenli Çıkış</span></button>
        </nav>
      </aside>
    `;

    let bodyHtml = "";
    if (["accounting", "purchasing", "expenses", "payments", "reports"].includes(s.adminTab)) {
      bodyHtml = ns.renderAdminFinanceTab(s.adminTab);
    } else if (s.adminTab === "overview") {
      const ov = d.overview || { counts: {} };
      const c = ov.counts || {};
      const fin = ov.financials;
      bodyHtml = `
        <h2 style="margin-top:0;">Yönetim Özeti</h2>
        <div class="kpi-grid">
          <div class="kpi-card"><div class="kpi-label">Onay Bekleyen Dükkân</div><div class="kpi-value ${c.pending_businesses > 0 ? "red" : ""}">${c.pending_businesses || 0}</div></div>
          <div class="kpi-card"><div class="kpi-label">Onaylı Bayiler</div><div class="kpi-value green">${c.approved_businesses || 0}</div></div>
          <div class="kpi-card"><div class="kpi-label">Aktif Siparişler</div><div class="kpi-value blue">${c.active_orders || 0}</div></div>
          <div class="kpi-card"><div class="kpi-label">Teslim Edilen Sipariş</div><div class="kpi-value green">${c.delivered_orders || 0}</div></div>
          <div class="kpi-card"><div class="kpi-label">Aktif Ürün Sayısı</div><div class="kpi-value">${c.active_products || 0}</div></div>
          <div class="kpi-card"><div class="kpi-label">Kritik Stok Uyarıları</div><div class="kpi-value ${c.low_stock_alerts > 0 ? "red" : ""}">${c.low_stock_alerts || 0}</div></div>
        </div>
        ${
          fin
            ? `<div class="card">
                 <h3 style="margin-top:0;">Bu Ay Finansal Özet</h3>
                 <div class="kpi-grid" style="margin-bottom:0;">
                   <div class="kpi-card"><div class="kpi-label">Teslim Edilen Ciro</div><div class="kpi-value blue">${ns.formatTRY(fin.total_delivered_sales)}</div></div>
                   <div class="kpi-card"><div class="kpi-label">Brüt Kâr</div><div class="kpi-value green">${ns.formatTRY(fin.gross_profit)}</div></div>
                   <div class="kpi-card"><div class="kpi-label">İşletme Giderleri</div><div class="kpi-value red">${ns.formatTRY(fin.operating_expenses)}</div></div>
                   <div class="kpi-card"><div class="kpi-label">Net Kâr</div><div class="kpi-value green">${ns.formatTRY(fin.net_profit)}</div></div>
                 </div>
               </div>`
            : ""
        }
      `;
    } else if (s.adminTab === "products") {
      const items = d.products || [];
      const showCost = ns.hasPerm("products.view_cost");
      bodyHtml = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <h2 style="margin:0;">Ürün Yönetimi</h2>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            ${ns.hasPerm("products.manage") ? `<button class="btn btn-primary btn-sm" onclick="TeknoApp.openProductFormModal()">+ Yeni Ürün</button>` : ""}
            ${ns.hasPerm("products.manage") ? `<button class="btn btn-outline btn-sm" onclick="TeknoApp.openBulkPriceModal()">Toplu Fiyat Güncelle</button>` : ""}
            ${ns.hasPerm("products.manage") ? `<button class="btn btn-outline btn-sm" onclick="TeknoApp.openCsvImportModal()">CSV İçe Aktar</button>` : ""}
            <a class="btn btn-outline btn-sm" href="/api/v1/admin/export/products?format=csv">CSV Dışa Aktar</a>
          </div>
        </div>
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>SKU</th><th>Ürün Adı</th><th>Kategori</th>
                  ${showCost ? "<th>Alış Maliyeti</th>" : ""}
                  <th>Toptan Fiyat</th>
                  ${showCost ? "<th>Birim Kâr / Marj</th>" : ""}
                  <th>Kullanılabilir Stok</th><th>Durum</th><th>İşlemler</th>
                </tr>
              </thead>
              <tbody>
                ${items
                  .map(
                    (p) => `
                  <tr>
                    <td><strong>${ns.esc(p.sku)}</strong></td>
                    <td><strong>${ns.esc(p.name)}</strong><br/><small>${ns.esc(p.brand)}</small></td>
                    <td>${ns.esc(p.category_name)}</td>
                    ${showCost ? `<td>${ns.formatTRY(p.purchase_cost)}</td>` : ""}
                    <td><strong>${ns.formatTRY(p.wholesale_price)}</strong></td>
                    ${showCost ? `<td style="color:#059669;">${ns.formatTRY(p.unit_gross_profit)} (%${ns.esc(p.profit_margin_pct)})</td>` : ""}
                    <td>${p.available_stock <= p.low_stock_threshold ? `<span class="badge badge-red">${p.available_stock} (Kritik)</span>` : p.available_stock}</td>
                    <td>${ns.statusBadge(p.status)}</td>
                    <td style="display:flex;gap:6px;flex-wrap:wrap;">
                      ${ns.hasPerm("products.manage") ? `<button class="btn btn-outline btn-sm" onclick="TeknoApp.openProductFormModal('${p.id}')">Düzenle</button>` : ""}
                      ${ns.hasPerm("products.manage") ? `<button class="btn btn-outline btn-sm" onclick="TeknoApp.duplicateProduct('${p.id}')">Kopyala</button>` : ""}
                      ${ns.hasPerm("products.manage") ? `<button class="btn btn-outline btn-sm" onclick="TeknoApp.toggleArchiveProduct('${p.id}', '${p.status}')">${p.status === "archived" ? "Geri Yükle" : "Arşivle"}</button>` : ""}
                    </td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (s.adminTab === "categories") {
      const cats = d.categories || [];
      bodyHtml = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
          <h2 style="margin:0;">Dinamik Kategori Yönetimi</h2>
          ${ns.hasPerm("categories.manage") ? `<button class="btn btn-primary" onclick="TeknoApp.openNewCategoryModal()">+ Yeni Kategori Ekle</button>` : ""}
        </div>
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead><tr><th>Sıra</th><th>Kategori Adı</th><th>Açıklama</th><th>Aktif Ürün</th><th>Durum</th></tr></thead>
              <tbody>
                ${cats.map((c) => `<tr><td>${c.sort_order}</td><td><strong>${ns.esc(c.name)}</strong></td><td>${ns.esc(c.description)}</td><td>${c.product_count}</td><td>${c.is_active ? '<span class="badge badge-green">Aktif</span>' : '<span class="badge badge-gray">Pasif</span>'}</td></tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (s.adminTab === "inventory") {
      const inv = d.inventory || [];
      const movs = d.movements || [];
      const lowAlerts = inv.filter((i) => i.is_low_stock);
      bodyHtml = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <h2 style="margin:0;">Stok ve Hareket Yönetimi</h2>
          ${ns.hasPerm("inventory.manage") ? `<button class="btn btn-primary" onclick="TeknoApp.openAdjustStockModal()">+ Stok Hareketi / Düzeltme</button>` : ""}
        </div>
        ${
          lowAlerts.length
            ? `<div class="card" style="border-left:4px solid #EF4444;margin-bottom:16px;background:#fef2f2;">
                 <strong>Düşük Stok Uyarıları (${lowAlerts.length} Ürün):</strong>
                 <div style="margin-top:6px;font-size:13px;">${lowAlerts.map((x) => `${ns.esc(x.product_name)} (${x.available_stock} adet)`).join(" • ")}</div>
               </div>`
            : ""
        }
        <div class="card" style="margin-bottom:20px;">
          <h3 style="margin-top:0;">Depo Bazlı Stok Durumu</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Depo</th><th>SKU</th><th>Ürün</th><th>Mevcut</th><th>Rezerve</th><th>Kullanılabilir</th><th>Hasarlı</th><th>İade</th></tr></thead>
              <tbody>
                ${inv.map((i) => `<tr><td>${ns.esc(i.warehouse_name)}</td><td>${ns.esc(i.sku)}</td><td><strong>${ns.esc(i.product_name)}</strong></td><td>${i.current_stock}</td><td>${i.reserved_stock}</td><td><strong>${i.available_stock}</strong></td><td>${i.damaged_stock}</td><td>${i.returned_stock}</td></tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>
        <div class="card">
          <h3 style="margin-top:0;">Son Stok Hareket Geçmişi</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Tarih</th><th>Ürün</th><th>Depo</th><th>Hareket</th><th>Miktar</th><th>Önce → Sonra</th><th>Sorumlu</th><th>Açıklama</th></tr></thead>
              <tbody>
                ${movs.map((m) => `<tr><td>${ns.formatDateTimeTR(m.created_at)}</td><td>${ns.esc(m.product_name)}</td><td>${ns.esc(m.warehouse_name)}</td><td><span class="badge badge-blue">${ns.esc(m.movement_type)}</span></td><td><strong>${m.quantity > 0 ? "+" + m.quantity : m.quantity}</strong></td><td>${m.stock_before} → ${m.stock_after}</td><td>${ns.esc(m.admin_name)}</td><td>${ns.esc(m.explanation)}</td></tr>`).join("") || `<tr><td colspan="8">Hareket kaydı yok.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (s.adminTab === "warehouses") {
      const whs = d.warehouses || [];
      bodyHtml = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <h2 style="margin:0;">Depolar ve Çoklu Depo Altyapısı</h2>
          ${ns.hasPerm("warehouses.manage") ? `<div style="display:flex;gap:8px;"><button class="btn btn-outline" onclick="TeknoApp.openTransferWarehouseModal()">Depolar Arası Transfer</button><button class="btn btn-primary" onclick="TeknoApp.openNewWarehouseModal()">+ Yeni Depo Ekle</button></div>` : ""}
        </div>
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead><tr><th>Kod</th><th>Depo Adı</th><th>İl / Şube</th><th>Toplam Ürün Stoğu</th><th>Rezerve</th><th>Durum</th></tr></thead>
              <tbody>
                ${whs.map((w) => `<tr><td><strong>${ns.esc(w.code)}</strong></td><td>${ns.esc(w.name)} ${w.is_default ? '<span class="badge badge-blue">Varsayılan</span>' : ""}</td><td>${ns.esc(w.city)} / ${ns.esc(w.branch_name)}</td><td>${w.total_units}</td><td>${w.reserved_units}</td><td><span class="badge badge-green">Aktif</span></td></tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (s.adminTab === "orders") {
      const orders = d.orders || [];
      bodyHtml = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <h2 style="margin:0;">Siparişler ve Yüz Yüze Teslimat Yönetimi</h2>
          <a class="btn btn-outline btn-sm" href="/api/v1/admin/export/orders?format=csv">Siparişleri Dışa Aktar (CSV)</a>
        </div>
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead><tr><th>Sipariş No</th><th>Dükkân</th><th>Tutar</th><th>Ödenen / Kalan</th><th>Durum</th><th>Teslimat Randevusu</th><th>İşlemler</th></tr></thead>
              <tbody>
                ${orders
                  .map(
                    (o) => `<tr>
                      <td><strong>${ns.esc(o.order_number)}</strong><br/><small>${ns.formatDateTimeTR(o.created_at)}</small></td>
                      <td><strong>${ns.esc(o.business?.shop_name || "-")}</strong><br/><small>${ns.esc(o.business?.city || "")}</small></td>
                      <td><strong>${ns.formatTRY(o.total_amount)}</strong>${o.gross_profit_snapshot !== undefined ? `<br/><small style="color:#059669;">Kâr: ${ns.formatTRY(o.gross_profit_snapshot)}</small>` : ""}</td>
                      <td>${ns.formatTRY(o.paid_amount)} / <span style="color:#dc2626;">${ns.formatTRY(o.remaining_balance)}</span></td>
                      <td>${ns.statusBadge(o.status)}</td>
                      <td><small>${ns.esc(o.delivery?.pickup_location || "-")}<br/>${ns.esc(o.delivery?.meeting_date || "-")} ${ns.esc(o.delivery?.meeting_time || "")}</small></td>
                      <td><button class="btn btn-primary btn-sm" onclick="TeknoApp.openAdminOrderModal('${o.id}')">Yönet / Teslimat</button></td>
                    </tr>`
                  )
                  .join("") || `<tr><td colspan="7">Henüz sipariş yok.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (s.adminTab === "businesses") {
      const bizs = d.businesses || [];
      bodyHtml = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <h2 style="margin:0;">Müşteri Dükkânlar ve Bayi CRM</h2>
          <a class="btn btn-outline btn-sm" href="/api/v1/admin/export/customers?format=csv">Müşterileri Dışa Aktar (CSV)</a>
        </div>
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead><tr><th>Dükkân Adı</th><th>Yetkili</th><th>Konum</th><th>Sipariş</th><th>Teslim Ciro</th><th>Tahsilat</th><th>Durum</th><th>İşlemler</th></tr></thead>
              <tbody>
                ${bizs
                  .map(
                    (b) => `<tr>
                      <td><strong>${ns.esc(b.shop_name)}</strong><br/><small>${ns.esc(b.tax_office)} ${ns.esc(b.tax_number)}</small></td>
                      <td>${ns.esc(b.first_name)} ${ns.esc(b.last_name)}<br/><small>${ns.esc(b.email)} • ${ns.esc(b.phone)}</small></td>
                      <td>${ns.esc(b.city)} / ${ns.esc(b.district)}</td>
                      <td>${b.order_count}</td>
                      <td>${ns.formatTRY(b.total_delivered)}</td>
                      <td>${ns.formatTRY(b.total_paid)}</td>
                      <td>${ns.statusBadge(b.status)}</td>
                      <td style="display:flex;gap:6px;flex-wrap:wrap;">
                        ${b.status !== "approved" ? `<button class="btn btn-success btn-sm" onclick="TeknoApp.changeBusinessStatus('${b.id}','approved')">Onayla</button>` : ""}
                        ${b.status === "pending" ? `<button class="btn btn-danger btn-sm" onclick="TeknoApp.changeBusinessStatus('${b.id}','rejected')">Reddet</button>` : ""}
                        ${b.status === "approved" ? `<button class="btn btn-danger btn-sm" onclick="TeknoApp.changeBusinessStatus('${b.id}','suspended')">Askıya Al</button>` : ""}
                        ${ns.hasPerm("accounting.view") ? `<button class="btn btn-outline btn-sm" onclick="TeknoApp.openShopStatementModal('${b.id}')">Cari / Notlar</button>` : ""}
                      </td>
                    </tr>`
                  )
                  .join("") || `<tr><td colspan="8">Kayıtlı dükkân yok.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (s.adminTab === "staff") {
      const staff = d.staff || [];
      const rolesObj = d.roles || { roles: [], permissions: [] };
      bodyHtml = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <h2 style="margin:0;">Personel ve Esnek Rol Yetki Sistemi</h2>
          <div style="display:flex;gap:8px;">
            <button class="btn btn-outline" onclick="TeknoApp.openNewRoleModal()">+ Yeni Rol Oluştur</button>
            <button class="btn btn-primary" onclick="TeknoApp.openNewStaffModal()">+ Yeni Personel Ekle</button>
          </div>
        </div>
        <div class="card" style="margin-bottom:20px;">
          <h3 style="margin-top:0;">Personel Hesapları</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Ad Soyad</th><th>E-posta</th><th>Rol</th><th>Durum</th><th>İşlem</th></tr></thead>
              <tbody>
                ${staff
                  .map(
                    (st) => `<tr>
                      <td><strong>${ns.esc(st.first_name)} ${ns.esc(st.last_name)}</strong></td>
                      <td>${ns.esc(st.email)}</td>
                      <td><span class="badge badge-blue">${ns.esc(st.role_name)}</span></td>
                      <td>${st.is_active ? '<span class="badge badge-green">Aktif</span>' : '<span class="badge badge-red">Pasif</span>'}</td>
                      <td><button class="btn btn-outline btn-sm" onclick="TeknoApp.toggleStaffActive('${st.id}', ${st.is_active ? 0 : 1})">${st.is_active ? "Pasifleştir" : "Aktifleştir"}</button></td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
        <div class="card">
          <h3 style="margin-top:0;">Roller ve İzin Matrisi</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Rol</th><th>Açıklama</th><th>Yetki Sayısı</th><th>Düzenle</th></tr></thead>
              <tbody>
                ${rolesObj.roles
                  .filter((r) => r.code !== "customer")
                  .map(
                    (r) => `<tr>
                      <td><strong>${ns.esc(r.name)}</strong><br/><small>${ns.esc(r.code)}</small></td>
                      <td>${ns.esc(r.description)}</td>
                      <td>${r.is_super_admin ? "Tüm Yetkiler" : `${r.permissions.length} Yetki`}</td>
                      <td>${r.is_super_admin ? '<span class="badge badge-gray">Korumalı</span>' : `<button class="btn btn-outline btn-sm" onclick="TeknoApp.openEditRolePermsModal('${r.id}')">Yetkileri Düzenle</button>`}</td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (s.adminTab === "notifications") {
      const notifs = s.notifications || [];
      bodyHtml = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
          <h2 style="margin:0;">Bildirim Merkezi</h2>
          <div style="display:flex;gap:8px;">
            <button class="btn btn-outline btn-sm" onclick="TeknoApp.enableBrowserPush()">Tarayıcı Bildirimlerini Aç</button>
            <button class="btn btn-primary btn-sm" onclick="TeknoApp.markAllNotificationsRead()">Tümünü Okundu İşaretle</button>
          </div>
        </div>
        <div class="card">
          ${notifs.length ? notifs.map((n) => `<div style="padding:12px;border-bottom:1px solid #e2e8f0;background:${n.is_read ? "#fff" : "#f0f6ff"};"><strong>${ns.esc(n.title)}</strong> <small style="color:#64748b;">(${ns.formatDateTimeTR(n.created_at)})</small><p style="margin:4px 0 0;font-size:13.5px;">${ns.esc(n.message)}</p></div>`).join("") : "<p>Bildirim bulunmuyor.</p>"}
        </div>
      `;
    } else if (s.adminTab === "cms") {
      const cms = s.cms || {};
      const editable = [
        ["announcement_banner", "Üst Duyuru Bandı"],
        ["hero_banner", "Ana Sayfa Hero Banner"],
        ["about_company", "Hakkımızda"],
        ["contact_details", "İletişim Bilgileri"],
      ];
      bodyHtml = `
        <h2 style="margin-top:0;">Web Sitesi İçerik Yönetimi (CMS)</h2>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:18px;">
          ${editable
            .map(([key, lbl]) => {
              const sec = cms[key] || {};
              return `
              <form class="card" onsubmit="TeknoApp.saveCmsSection(event, '${key}')">
                <h3 style="margin-top:0;">${lbl}</h3>
                <div class="field"><label>Başlık</label><input name="title" class="input" value="${ns.esc(sec.title || "")}" required /></div>
                <div class="field"><label>Alt Başlık</label><input name="subtitle" class="input" value="${ns.esc(sec.subtitle || "")}" /></div>
                <div class="field"><label>İçerik JSON</label><textarea name="body_json" class="textarea" style="font-family:monospace;font-size:12px;">${ns.esc(JSON.stringify(sec.body_content || {}, null, 2))}</textarea></div>
                <button class="btn btn-primary btn-sm" type="submit">Değişiklikleri Yayınla</button>
              </form>`;
            })
            .join("")}
        </div>
      `;
    } else if (s.adminTab === "settings") {
      const st = d.settings || {};
      bodyHtml = `
        <h2 style="margin-top:0;">Şirket Ayarları ve Yedekleme</h2>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:20px;">
          <form class="card" onsubmit="TeknoApp.saveCompanySettings(event)">
            <h3 style="margin-top:0;">Genel Sistem Yapılandırması</h3>
            <div class="field"><label>Şirket Unvanı</label><input name="company_name" class="input" value="${ns.esc(st.company_name || "")}" /></div>
            <div class="field"><label>Varsayılan Elden Teslimat Noktası</label><input name="default_pickup_location" class="input" value="${ns.esc(st.default_pickup_location || "")}" /></div>
            <div class="field"><label>Maliyetleme Yöntemi</label>
              <select name="costing_method" class="select">
                <option value="weighted_average" ${st.costing_method === "weighted_average" ? "selected" : ""}>Ağırlıklı Ortalama Maliyet</option>
                <option value="fifo" ${st.costing_method === "fifo" ? "selected" : ""}>FIFO (İlk Giren İlk Çıkar)</option>
              </select>
            </div>
            <button class="btn btn-primary" type="submit">Ayarları Kaydet</button>
          </form>
          <div class="card">
            <h3 style="margin-top:0;">Veritabanı Yedekleme ve Kurtarma</h3>
            <p style="font-size:13.5px;color:#475569;">Tüm tabloları kapsayan anlık JSON yedekleme dosyası oluşturur ve <code>data/backups/</code> klasörüne kaydeder.</p>
            <button class="btn btn-navy" onclick="TeknoApp.createSystemBackup()">Anlık Veritabanı Yedeği Al</button>
            <div style="margin-top:16px;display:flex;gap:8px;flex-wrap:wrap;">
              <a class="btn btn-outline btn-sm" href="/api/v1/admin/export/products?format=csv">Ürün Yedeği (CSV)</a>
              <a class="btn btn-outline btn-sm" href="/api/v1/admin/export/customers?format=csv">Müşteri Yedeği (CSV)</a>
              <a class="btn btn-outline btn-sm" href="/api/v1/admin/export/orders?format=csv">Sipariş Yedeği (CSV)</a>
            </div>
          </div>
        </div>
      `;
    } else if (s.adminTab === "audit") {
      const logs = d.auditLogs || [];
      bodyHtml = `
        <h2 style="margin-top:0;">Güvenlik ve İşlem Geçmişi (Denetim Kayıtları)</h2>
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead><tr><th>Zaman</th><th>Kullanıcı</th><th>İşlem</th><th>Varlık</th><th>Eski / Yeni Değer</th></tr></thead>
              <tbody>
                ${logs
                  .map(
                    (l) => `<tr>
                      <td>${ns.formatDateTimeTR(l.created_at)}</td>
                      <td>${ns.esc(l.actor_email || "-")}</td>
                      <td><span class="badge badge-navy" style="background:#0A1128;color:#fff;">${ns.esc(l.action)}</span></td>
                      <td>${ns.esc(l.entity_type)}<br/><small>${ns.esc(l.entity_id)}</small></td>
                      <td><small>Eski: ${ns.esc(JSON.stringify(l.old_data || "-"))}<br/>Yeni: ${ns.esc(JSON.stringify(l.new_data || "-"))}</small></td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    return `
      <div class="erp-shell">
        ${sidebarHtml}
        <div class="erp-main">
          <header class="erp-topbar">
            <div style="display:flex;align-items:center;gap:10px;">
              <button class="btn btn-outline btn-sm mobile-menu-btn" style="color:#0A1128;" onclick="TeknoApp.state.mobileSidebarOpen=!TeknoApp.state.mobileSidebarOpen;TeknoApp.render();">${ns.icon("menu", 16)}</button>
              <strong>${ns.esc(u.first_name)} ${ns.esc(u.last_name)}</strong>
              <span class="badge badge-blue">${ns.esc(u.role_name)}</span>
            </div>
            <div style="display:flex;align-items:center;gap:10px;">
              <button class="btn btn-outline btn-sm" onclick="TeknoApp.setAdminTab('notifications')">${ns.icon("bell", 15)} (${(s.notifications || []).filter((n) => !n.is_read).length})</button>
            </div>
          </header>
          <main class="erp-content">${bodyHtml}</main>
        </div>
      </div>
    `;
  };
})(window.TeknoApp);
