/* Main Application Controller, Event Actions, Modals & PWA Registration */
(function (ns) {
  ns.render = function () {
    const root = document.getElementById("app-root");
    if (!root) return;
    if (ns.state.view === "admin" && ns.state.user?.is_staff) {
      root.innerHTML = ns.renderAdmin();
      if (ns.state.adminTab === "accounting") ns.recalcProfitBox();
    } else if (ns.state.view === "customer" && ns.state.user && !ns.state.user.is_staff) {
      root.innerHTML = ns.renderCustomer();
    } else {
      root.innerHTML = ns.renderPublic();
    }
  };

  ns.bootstrap = async function () {
    try {
      const data = await ns.api("/api/v1/public/bootstrap");
      ns.state.cms = data.cms || {};
      ns.state.categories = data.categories || [];
      ns.state.products = data.products?.items || [];
      ns.state.user = data.user || null;
      ns.state.needsAdminSetup = Boolean(data.needs_admin_setup);
      if (ns.state.user) {
        await ns.loadUserInitialData();
      }
    } catch (err) {
      ns.toast(err.message, "error");
    }
    ns.render();
  };

  ns.loadUserInitialData = async function () {
    try {
      const notifRes = await ns.api("/api/v1/notifications");
      ns.state.notifications = notifRes.notifications || [];
      if (ns.state.user.is_staff) {
        ns.state.view = "admin";
        await ns.loadAdminTabData(ns.state.adminTab);
      } else {
        ns.state.view = "customer";
        const ordRes = await ns.api("/api/v1/customer/orders");
        ns.state.customerOrders = ordRes.orders || [];
      }
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.toggleSidebar = function () {
    ns.state.sidebarCollapsed = !ns.state.sidebarCollapsed;
    ns.render();
  };

  ns.goToCustomer = async function (tab = "overview") {
    ns.state.view = "customer";
    ns.state.customerTab = tab;
    const ordRes = await ns.api("/api/v1/customer/orders");
    ns.state.customerOrders = ordRes.orders || [];
    ns.render();
  };

  ns.goToAdmin = async function (tab = "overview") {
    ns.state.view = "admin";
    await ns.setAdminTab(tab);
  };

  ns.setCustomerTab = async function (tab) {
    ns.state.customerTab = tab;
    ns.state.mobileSidebarOpen = false;
    if (tab === "orders" || tab === "overview") {
      const ordRes = await ns.api("/api/v1/customer/orders");
      ns.state.customerOrders = ordRes.orders || [];
    }
    ns.render();
  };

  ns.setAdminTab = async function (tab) {
    ns.state.adminTab = tab;
    ns.state.mobileSidebarOpen = false;
    await ns.loadAdminTabData(tab);
    ns.render();
  };

  ns.loadAdminTabData = async function (tab) {
    try {
      const d = ns.state.adminData;
      if (tab === "overview") {
        d.overview = await ns.api("/api/v1/admin/overview");
      } else if (tab === "products") {
        const [pRes, cRes] = await Promise.all([
          ns.api("/api/v1/admin/products?page_size=200"),
          ns.api("/api/v1/admin/categories"),
        ]);
        d.products = pRes.items || [];
        d.categories = cRes.categories || [];
      } else if (tab === "categories") {
        d.categories = (await ns.api("/api/v1/admin/categories")).categories || [];
      } else if (tab === "inventory") {
        const [iRes, mRes, wRes] = await Promise.all([
          ns.api("/api/v1/admin/inventory"),
          ns.api("/api/v1/admin/inventory/movements"),
          ns.api("/api/v1/admin/warehouses"),
        ]);
        d.inventory = iRes.inventory || [];
        d.movements = mRes.movements || [];
        d.warehouses = wRes.warehouses || [];
      } else if (tab === "warehouses") {
        const [wRes, pRes] = await Promise.all([
          ns.api("/api/v1/admin/warehouses"),
          ns.api("/api/v1/admin/products?page_size=200"),
        ]);
        d.warehouses = wRes.warehouses || [];
        d.products = pRes.items || [];
      } else if (tab === "orders") {
        d.orders = (await ns.api("/api/v1/admin/orders")).orders || [];
        if (ns.hasPerm("staff.manage")) {
          d.staff = (await ns.api("/api/v1/admin/staff")).staff || [];
        }
      } else if (tab === "businesses") {
        d.businesses = (await ns.api("/api/v1/admin/businesses")).businesses || [];
      } else if (tab === "accounting") {
        const [accRes, notesRes] = await Promise.all([
          ns.api("/api/v1/admin/accounting/summary?preset=this_month"),
          ns.api("/api/v1/admin/profit-calculator/notes"),
        ]);
        d.accounting = accRes;
        d.profitNotes = notesRes.notes || [];
      } else if (tab === "purchasing") {
        const [sRes, puRes, pRes, wRes] = await Promise.all([
          ns.api("/api/v1/admin/suppliers"),
          ns.api("/api/v1/admin/purchases"),
          ns.api("/api/v1/admin/products?page_size=200"),
          ns.api("/api/v1/admin/warehouses"),
        ]);
        d.suppliers = sRes.suppliers || [];
        d.purchases = puRes.purchases || [];
        d.products = pRes.items || [];
        d.warehouses = wRes.warehouses || [];
      } else if (tab === "expenses") {
        const [eRes, ecRes] = await Promise.all([
          ns.api("/api/v1/admin/expenses"),
          ns.api("/api/v1/admin/expenses/categories"),
        ]);
        d.expenses = eRes.expenses || [];
        d.expenseCategories = ecRes.categories || [];
      } else if (tab === "payments") {
        const [payRes, bizRes, ordRes] = await Promise.all([
          ns.api("/api/v1/admin/payments"),
          ns.api("/api/v1/admin/businesses"),
          ns.api("/api/v1/admin/orders"),
        ]);
        d.payments = payRes.payments || [];
        d.businesses = bizRes.businesses || [];
        d.orders = ordRes.orders || [];
      } else if (tab === "reports") {
        d.reports = await ns.api("/api/v1/admin/reports?preset=this_year");
      } else if (tab === "staff") {
        const [stRes, rRes] = await Promise.all([
          ns.api("/api/v1/admin/staff"),
          ns.api("/api/v1/admin/roles"),
        ]);
        d.staff = stRes.staff || [];
        d.roles = rRes;
      } else if (tab === "notifications") {
        ns.state.notifications = (await ns.api("/api/v1/notifications")).notifications || [];
      } else if (tab === "settings") {
        d.settings = (await ns.api("/api/v1/admin/settings")).settings || {};
      } else if (tab === "audit") {
        d.auditLogs = (await ns.api("/api/v1/admin/audit-logs")).logs || [];
      }
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  // Auth Actions
  ns.handleAdminSetupSubmit = async function (e) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    try {
      const res = await ns.api("/api/v1/auth/setup-admin", { method: "POST", body: fd });
      ns.state.user = res.user;
      ns.state.needsAdminSetup = false;
      ns.closeModal();
      ns.toast("Süper Yönetici hesabı oluşturuldu.", "success");
      await ns.loadUserInitialData();
      ns.render();
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.handleLoginSubmit = async function (e, staffOnly) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    try {
      const res = await ns.api("/api/v1/auth/login", { method: "POST", body: { ...fd, staff_only: staffOnly } });
      ns.state.user = res.user;
      ns.closeModal();
      ns.toast("Giriş başarılı.", "success");
      await ns.loadUserInitialData();
      ns.render();
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.handleRegisterSubmit = async function (e) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    try {
      const res = await ns.api("/api/v1/auth/register", { method: "POST", body: fd });
      ns.state.user = res.user;
      ns.closeModal();
      ns.toast(res.message || "Başvurunuz alındı.", "success");
      await ns.loadUserInitialData();
      ns.render();
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.handleForgotSubmit = async function (e) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    try {
      const res = await ns.api("/api/v1/auth/forgot-password", { method: "POST", body: fd });
      ns.toast(res.message + (res.reset_token_preview ? ` Kod: ${res.reset_token_preview}` : ""), "success");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.handleResetConfirmSubmit = async function (e) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    try {
      const res = await ns.api("/api/v1/auth/reset-password", { method: "POST", body: fd });
      ns.toast(res.message, "success");
      ns.openAuthModal("login");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.logout = async function () {
    await ns.api("/api/v1/auth/logout", { method: "POST" });
    ns.state.user = null;
    ns.state.view = "public";
    ns.toast("Çıkış yapıldı.");
    ns.render();
  };

  // Cart & Customer Actions
  ns.updateCartQty = function (idx, val) {
    if (!ns.state.cart[idx]) return;
    ns.state.cart[idx].quantity = Math.max(1, Number(val || 1));
    ns.saveCart();
    ns.render();
  };

  ns.removeCartItem = function (idx) {
    ns.state.cart.splice(idx, 1);
    ns.saveCart();
    ns.render();
  };

  ns.toggleFavorite = async function (pid) {
    try {
      const res = await ns.api(`/api/v1/customer/favorites/${pid}`, { method: "POST" });
      const p = ns.state.products.find((x) => x.id === pid);
      if (p) p.is_favorite = res.is_favorite;
      ns.render();
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.submitCustomerOrder = async function () {
    try {
      const note = document.getElementById("order-customer-note")?.value || "";
      const items = ns.state.cart.map((c) => ({ product_id: c.product_id, variant_id: c.variant_id || null, quantity: c.quantity }));
      const res = await ns.api("/api/v1/customer/orders", { method: "POST", body: { items, customer_note: note } });
      ns.state.cart = [];
      ns.saveCart();
      ns.toast(`Siparişiniz oluşturuldu: ${res.order.order_number}`, "success");
      await ns.setCustomerTab("orders");
      const pub = await ns.api("/api/v1/public/products?page_size=50");
      ns.state.products = pub.items || [];
      ns.render();
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.cancelCustomerOrder = async function (orderId) {
    const reason = prompt("İptal nedeni giriniz:") || "Müşteri iptal talebi";
    try {
      await ns.api(`/api/v1/customer/orders/${orderId}/cancel`, { method: "POST", body: { reason } });
      ns.toast("İptal işlemi/talebi kaydedildi.", "success");
      await ns.setCustomerTab("orders");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.returnCustomerOrder = async function (orderId) {
    const reason = prompt("İade talebi nedenini yazınız:") || "Ürün iade talebi";
    try {
      await ns.api(`/api/v1/customer/orders/${orderId}/return`, { method: "POST", body: { reason } });
      ns.toast("İade talebiniz yönetime iletildi.", "success");
      await ns.setCustomerTab("orders");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.saveCustomerProfile = async function (e) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    try {
      const res = await ns.api("/api/v1/customer/profile", { method: "PUT", body: fd });
      ns.state.user = res.user;
      ns.toast("Profil ve dükkân bilgileriniz güncellendi.", "success");
      ns.render();
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.changePasswordSubmit = async function (e) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    try {
      const res = await ns.api("/api/v1/auth/change-password", { method: "POST", body: fd });
      e.target.reset();
      ns.toast(res.message, "success");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  // Admin Modals & Mutations
  ns.openProductFormModal = function (productId = "") {
    const p = productId ? (ns.state.adminData.products || []).find((x) => x.id === productId) : null;
    const cats = ns.state.adminData.categories || ns.state.categories || [];
    const showCost = ns.hasPerm("products.view_cost");
    ns.openModal(
      p ? `Ürün Düzenle: ${p.sku}` : "Yeni Ürün Oluştur",
      `
      <form onsubmit="TeknoApp.saveProductSubmit(event, '${productId}')">
        <div class="form-grid">
          <div class="field"><label>Ürün Adı *</label><input name="name" class="input" value="${ns.esc(p?.name || "")}" required /></div>
          <div class="field"><label>SKU *</label><input name="sku" class="input" value="${ns.esc(p?.sku || "")}" ${p ? "readonly" : "required"} /></div>
          <div class="field"><label>Kategori *</label>
            <select name="category_id" class="select">${cats.map((c) => `<option value="${c.id}" ${p?.category_id === c.id ? "selected" : ""}>${ns.esc(c.name)}</option>`).join("")}</select>
          </div>
          <div class="field"><label>Marka *</label><input name="brand" class="input" value="${ns.esc(p?.brand || "")}" required /></div>
          <div class="field"><label>Barkod</label><input name="barcode" class="input" value="${ns.esc(p?.barcode || "")}" /></div>
          <div class="field"><label>Toptan Satış Fiyatı (₺) *</label><input name="wholesale_price" type="number" step="0.01" class="input" value="${ns.esc(p?.wholesale_price || "0.00")}" required /></div>
          ${showCost ? `<div class="field"><label>Alış Maliyeti (₺) *</label><input name="purchase_cost" type="number" step="0.01" class="input" value="${ns.esc(p?.purchase_cost || "0.00")}" required /></div>` : ""}
          ${!p ? `<div class="field"><label>Başlangıç Stoğu</label><input name="initial_stock" type="number" class="input" value="0" /></div>` : ""}
          <div class="field"><label>Min. Sipariş Adedi</label><input name="min_order_qty" type="number" min="1" class="input" value="${p?.min_order_qty || 1}" /></div>
          <div class="field"><label>Maks. Sipariş Adedi</label><input name="max_order_qty" type="number" min="1" class="input" value="${p?.max_order_qty || 1000}" /></div>
          <div class="field"><label>Düşük Stok Eşiği</label><input name="low_stock_threshold" type="number" min="0" class="input" value="${p?.low_stock_threshold || 10}" /></div>
          <div class="field"><label>Durum</label>
            <select name="status" class="select">
              <option value="active" ${p?.status === "active" ? "selected" : ""}>Aktif</option>
              <option value="draft" ${p?.status === "draft" ? "selected" : ""}>Taslak</option>
              <option value="archived" ${p?.status === "archived" ? "selected" : ""}>Arşiv</option>
            </select>
          </div>
        </div>
        <div class="field"><label>Açıklama</label><textarea name="description" class="textarea">${ns.esc(p?.description || "")}</textarea></div>
        <button class="btn btn-primary" style="width:100%;" type="submit">${p ? "Ürünü Güncelle" : "Ürünü Kaydet"}</button>
      </form>`
    );
  };

  ns.saveProductSubmit = async function (e, productId) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    try {
      if (productId) {
        await ns.api(`/api/v1/admin/products/${productId}`, { method: "PUT", body: fd });
        ns.toast("Ürün güncellendi.", "success");
      } else {
        await ns.api("/api/v1/admin/products", { method: "POST", body: fd });
        ns.toast("Yeni ürün oluşturuldu.", "success");
      }
      ns.closeModal();
      await ns.setAdminTab("products");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.duplicateProduct = async function (pid) {
    await ns.api(`/api/v1/admin/products/${pid}/duplicate`, { method: "POST" });
    ns.toast("Ürün kopyalandı.", "success");
    await ns.setAdminTab("products");
  };

  ns.toggleArchiveProduct = async function (pid, curStatus) {
    const status = curStatus === "archived" ? "active" : "archived";
    await ns.api(`/api/v1/admin/products/${pid}`, { method: "PUT", body: { status } });
    ns.toast("Ürün durumu güncellendi.", "success");
    await ns.setAdminTab("products");
  };

  ns.openBulkPriceModal = function () {
    const prods = ns.state.adminData.products || [];
    ns.openModal(
      "Toplu Fiyat Güncelleme",
      `
      <form onsubmit="TeknoApp.submitBulkPrice(event)">
        <div class="field"><label>İşlem Tipi</label>
          <select name="mode" class="select">
            <option value="percent_increase">Yüzde (%) Artır</option>
            <option value="percent_decrease">Yüzde (%) İndir</option>
            <option value="fixed_add">Sabit Tutar (₺) Ekle</option>
          </select>
        </div>
        <div class="field"><label>Değer</label><input name="value" type="number" step="0.01" class="input" value="10" required /></div>
        <p style="font-size:12.5px;color:#64748b;">Tüm aktif ürünler (${prods.length} adet) güncellenecektir.</p>
        <button class="btn btn-primary" type="submit">Uygula</button>
      </form>`
    );
  };

  ns.submitBulkPrice = async function (e) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    const ids = (ns.state.adminData.products || []).map((p) => p.id);
    const res = await ns.api("/api/v1/admin/products/bulk-price", { method: "POST", body: { ...fd, product_ids: ids } });
    ns.closeModal();
    ns.toast(`${res.updated_count} ürünün fiyatı güncellendi.`, "success");
    await ns.setAdminTab("products");
  };

  ns.openCsvImportModal = function () {
    ns.openModal(
      "CSV ile Toplu Ürün İçe Aktarma",
      `
      <p style="font-size:12.5px;color:#475569;">Başlıklar: <code>urun_adi,sku,barkod,kategori,marka,alis_maliyeti,toptan_fiyat,stok</code></p>
      <form onsubmit="TeknoApp.submitCsvImport(event)">
        <textarea name="csv_text" class="textarea" style="min-height:150px;" placeholder="urun_adi,sku,barkod,kategori,marka,alis_maliyeti,toptan_fiyat,stok&#10;Örnek Kablo,TT-CSV-01,868001,Şarj Kabloları,Baseus,50,95,40"></textarea>
        <button class="btn btn-primary" style="margin-top:10px;" type="submit">İçe Aktar</button>
      </form>`
    );
  };

  ns.submitCsvImport = async function (e) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    const res = await ns.api("/api/v1/admin/products/import-csv", { method: "POST", body: fd });
    ns.closeModal();
    ns.toast(`${res.created} ürün içe aktarıldı.`, "success");
    await ns.setAdminTab("products");
  };

  ns.openNewCategoryModal = function () {
    ns.openModal(
      "Yeni Kategori Ekle",
      `<form onsubmit="TeknoApp.submitNewCategory(event)">
        <div class="field"><label>Kategori Adı *</label><input name="name" class="input" required /></div>
        <div class="field"><label>Açıklama</label><textarea name="description" class="textarea"></textarea></div>
        <button class="btn btn-primary" type="submit">Kategoriyi Kaydet</button>
      </form>`
    );
  };

  ns.submitNewCategory = async function (e) {
    e.preventDefault();
    await ns.api("/api/v1/admin/categories", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
    ns.closeModal();
    ns.toast("Kategori eklendi.", "success");
    await ns.setAdminTab("categories");
  };

  ns.openAdjustStockModal = function () {
    const inv = ns.state.adminData.inventory || [];
    const whs = ns.state.adminData.warehouses || [];
    ns.openModal(
      "Stok Hareketi / Manuel Düzeltme",
      `<form onsubmit="TeknoApp.submitStockAdjust(event)">
        <div class="field"><label>Ürün</label><select name="product_id" class="select">${inv.map((i) => `<option value="${i.product_id}">${ns.esc(i.product_name)} (${ns.esc(i.sku)}) - Mevcut: ${i.current_stock}</option>`).join("")}</select></div>
        <div class="field"><label>Depo</label><select name="warehouse_id" class="select">${whs.map((w) => `<option value="${w.id}">${ns.esc(w.name)}</option>`).join("")}</select></div>
        <div class="form-grid">
          <div class="field"><label>Hareket Tipi</label>
            <select name="movement_type" class="select">
              <option value="manual_increase">Manuel Stok Artışı</option>
              <option value="manual_decrease">Manuel Stok Azaltma</option>
              <option value="damaged_stock">Hasarlı Ürün Kaydı</option>
              <option value="inventory_correction">Sayım Düzeltmesi (+/-)</option>
            </select>
          </div>
          <div class="field"><label>Adet</label><input name="quantity" type="number" class="input" value="1" required /></div>
        </div>
        <div class="field"><label>Açıklama *</label><input name="explanation" class="input" required placeholder="Örn: Sayım farkı düzeltmesi" /></div>
        <button class="btn btn-primary" type="submit">Stok Hareketini Kaydet</button>
      </form>`
    );
  };

  ns.submitStockAdjust = async function (e) {
    e.preventDefault();
    try {
      await ns.api("/api/v1/admin/inventory/adjust", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
      ns.closeModal();
      ns.toast("Stok hareketi kaydedildi.", "success");
      await ns.setAdminTab("inventory");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.openNewWarehouseModal = function () {
    ns.openModal(
      "Yeni Depo Oluştur",
      `<form onsubmit="TeknoApp.submitNewWarehouse(event)">
        <div class="form-grid">
          <div class="field"><label>Depo Kodu *</label><input name="code" class="input" placeholder="WH-ANK-01" required /></div>
          <div class="field"><label>Depo Adı *</label><input name="name" class="input" required /></div>
          <div class="field"><label>İl</label><input name="city" class="input" value="Ankara" /></div>
          <div class="field"><label>Şube</label><input name="branch_name" class="input" value="Ankara Şube" /></div>
        </div>
        <div class="field"><label>Adres</label><input name="address" class="input" /></div>
        <button class="btn btn-primary" type="submit">Depoyu Oluştur</button>
      </form>`
    );
  };

  ns.submitNewWarehouse = async function (e) {
    e.preventDefault();
    try {
      await ns.api("/api/v1/admin/warehouses", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
      ns.closeModal();
      ns.toast("Depo oluşturuldu.", "success");
      await ns.setAdminTab("warehouses");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.openTransferWarehouseModal = function () {
    const whs = ns.state.adminData.warehouses || [];
    const prods = ns.state.adminData.products || [];
    ns.openModal(
      "Depolar Arası Stok Transferi",
      `<form onsubmit="TeknoApp.submitWarehouseTransfer(event)">
        <div class="field"><label>Ürün</label><select name="product_id" class="select">${prods.map((p) => `<option value="${p.id}">${ns.esc(p.name)} (${ns.esc(p.sku)})</option>`).join("")}</select></div>
        <div class="form-grid">
          <div class="field"><label>Kaynak Depo</label><select name="from_warehouse_id" class="select">${whs.map((w) => `<option value="${w.id}">${ns.esc(w.name)}</option>`).join("")}</select></div>
          <div class="field"><label>Hedef Depo</label><select name="to_warehouse_id" class="select">${whs.map((w) => `<option value="${w.id}">${ns.esc(w.name)}</option>`).join("")}</select></div>
        </div>
        <div class="field"><label>Miktar</label><input name="quantity" type="number" min="1" class="input" value="1" required /></div>
        <div class="field"><label>Açıklama</label><input name="explanation" class="input" /></div>
        <button class="btn btn-primary" type="submit">Transferi Gerçekleştir</button>
      </form>`
    );
  };

  ns.submitWarehouseTransfer = async function (e) {
    e.preventDefault();
    try {
      await ns.api("/api/v1/admin/warehouses/transfer", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
      ns.closeModal();
      ns.toast("Stok transferi tamamlandı.", "success");
      await ns.setAdminTab("warehouses");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.openAdminOrderModal = function (orderId) {
    const o = (ns.state.adminData.orders || []).find((x) => x.id === orderId);
    if (!o) return;
    const staff = ns.state.adminData.staff || [];
    const rows = o.items.map((it) => `<tr><td>${ns.esc(it.product_name)} (${ns.esc(it.sku)})</td><td>${it.quantity}</td><td>${ns.formatTRY(it.unit_price)}</td><td><strong>${ns.formatTRY(it.line_total)}</strong></td></tr>`).join("");
    ns.openModal(
      `Sipariş Yönetimi: ${o.order_number}`,
      `
      <div style="margin-bottom:12px;">
        <strong>Dükkân:</strong> ${ns.esc(o.business?.shop_name)} (${ns.esc(o.business?.phone)})<br/>
        <strong>Durum:</strong> ${ns.statusBadge(o.status)} • <strong>Toplam:</strong> ${ns.formatTRY(o.total_amount)} • <strong>Kalan:</strong> ${ns.formatTRY(o.remaining_balance)}
      </div>
      <div class="table-wrap" style="margin-bottom:14px;"><table><thead><tr><th>Ürün</th><th>Adet</th><th>Fiyat</th><th>Toplam</th></tr></thead><tbody>${rows}</tbody></table></div>
      <div class="card" style="background:#f8fafc;margin-bottom:14px;">
        <h4 style="margin:0 0 10px;">Sipariş Durumunu Güncelle</h4>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          ${["confirmed", "preparing", "ready_for_pickup", "delivered", "cancelled", "returned"]
            .map((st) => `<button class="btn btn-sm ${st === "delivered" ? "btn-success" : st === "cancelled" ? "btn-danger" : "btn-outline"}" onclick="TeknoApp.changeOrderStatus('${o.id}', '${st}')">${st}</button>`)
            .join("")}
        </div>
      </div>
      <form onsubmit="TeknoApp.saveDeliveryUpdate(event, '${o.id}')" class="card">
        <h4 style="margin:0 0 10px;">Yüz Yüze Teslimat / Elden Teslim Planı</h4>
        <div class="form-grid">
          <div class="field"><label>Teslimat Tipi</label>
            <select name="delivery_method" class="select">
              <option value="in_person_pickup" ${o.delivery?.delivery_method === "in_person_pickup" ? "selected" : ""}>Depodan Elden Teslim</option>
              <option value="hand_delivery" ${o.delivery?.delivery_method === "hand_delivery" ? "selected" : ""}>Yüz Yüze Randevulu Teslimat</option>
            </select>
          </div>
          <div class="field"><label>Teslimat Noktası</label><input name="pickup_location" class="input" value="${ns.esc(o.delivery?.pickup_location || "")}" /></div>
          <div class="field"><label>Randevu Tarihi</label><input name="meeting_date" type="date" class="input" value="${ns.esc(o.delivery?.meeting_date || "")}" /></div>
          <div class="field"><label>Randevu Saati</label><input name="meeting_time" class="input" placeholder="14:30" value="${ns.esc(o.delivery?.meeting_time || "")}" /></div>
          <div class="field"><label>Görevli Personel</label>
            <select name="assigned_employee_id" class="select">
              <option value="">Seçiniz</option>
              ${staff.map((st) => `<option value="${st.id}" ${o.delivery?.assigned_employee_id === st.id ? "selected" : ""}>${ns.esc(st.first_name)} ${ns.esc(st.last_name)}</option>`).join("")}
            </select>
          </div>
          <div class="field"><label>Teslimat Talimatı</label><input name="delivery_instructions" class="input" value="${ns.esc(o.delivery?.delivery_instructions || "")}" /></div>
        </div>
        <div class="field"><label>İç Yönetim Notu (Müşteri Görmez)</label><input name="internal_admin_note" class="input" value="${ns.esc(o.internal_admin_note || "")}" /></div>
        <div style="display:flex;gap:8px;justify-content:space-between;flex-wrap:wrap;">
          <button class="btn btn-primary btn-sm" type="submit">Teslimat Planını Kaydet</button>
          <button class="btn btn-outline btn-sm" type="button" onclick="window.print()">Sipariş Belgesi Yazdır</button>
        </div>
      </form>`
    );
  };

  ns.changeOrderStatus = async function (oid, status) {
    try {
      await ns.api(`/api/v1/admin/orders/${oid}/status`, { method: "POST", body: { status } });
      ns.closeModal();
      ns.toast("Sipariş durumu güncellendi.", "success");
      await ns.setAdminTab("orders");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.saveDeliveryUpdate = async function (e, oid) {
    e.preventDefault();
    try {
      await ns.api(`/api/v1/admin/orders/${oid}/delivery`, { method: "PUT", body: Object.fromEntries(new FormData(e.target)) });
      ns.closeModal();
      ns.toast("Teslimat detayları güncellendi.", "success");
      await ns.setAdminTab("orders");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.changeBusinessStatus = async function (bid, status) {
    const reason = status === "rejected" || status === "suspended" ? prompt("Açıklama giriniz:") || "" : "";
    try {
      await ns.api(`/api/v1/admin/businesses/${bid}/status`, { method: "POST", body: { status, reason } });
      ns.toast("Dükkân durumu güncellendi.", "success");
      await ns.setAdminTab("businesses");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.openShopStatementModal = async function (bid) {
    try {
      const [stmt, notesRes] = await Promise.all([
        ns.api(`/api/v1/admin/businesses/${bid}/statement`),
        ns.api(`/api/v1/admin/businesses/${bid}/notes`),
      ]);
      const sum = stmt.summary;
      ns.openModal(
        `Dükkân Cari Hesabı & Notlar: ${stmt.business.shop_name}`,
        `
        <div class="kpi-grid" style="grid-template-columns:repeat(2,1fr);">
          <div class="kpi-card"><div class="kpi-label">Teslim Edilen Satış</div><div class="kpi-value blue">${ns.formatTRY(sum.total_delivered_sales)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Toplam Tahsilat</div><div class="kpi-value green">${ns.formatTRY(sum.total_payments)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Açık Bakiye</div><div class="kpi-value red">${ns.formatTRY(sum.outstanding_balance)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Mağaza Kârlılığı</div><div class="kpi-value green">${ns.formatTRY(sum.shop_gross_profit)} (%${ns.esc(sum.shop_profit_margin_pct)})</div></div>
        </div>
        <h4>Özel Yönetim Notları (Müşteri Görmez)</h4>
        <div style="max-height:150px;overflow-y:auto;margin-bottom:10px;">
          ${(notesRes.notes || []).map((n) => `<div style="padding:8px;border-bottom:1px solid #e2e8f0;font-size:13px;"><strong>${ns.esc(n.author_name)}:</strong> ${ns.esc(n.note)}</div>`).join("") || "<p>Not yok.</p>"}
        </div>
        <form onsubmit="TeknoApp.addShopNote(event, '${bid}')" style="display:flex;gap:8px;">
          <input name="note" class="input" placeholder="Yeni özel müşteri notu..." required />
          <button class="btn btn-navy btn-sm" type="submit">Ekle</button>
        </form>`
      );
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.addShopNote = async function (e, bid) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    await ns.api(`/api/v1/admin/businesses/${bid}/notes`, { method: "POST", body: fd });
    ns.toast("Not kaydedildi.", "success");
    await ns.openShopStatementModal(bid);
  };

  // Finance Modals & Helpers
  ns.loadAccountingPreset = async function (preset) {
    ns.state.adminData.accounting = await ns.api(`/api/v1/admin/accounting/summary?preset=${preset}`);
    ns.render();
  };

  ns.loadAccountingCustom = async function () {
    const s = document.getElementById("acc-start")?.value || "";
    const e = document.getElementById("acc-end")?.value || "";
    ns.state.adminData.accounting = await ns.api(`/api/v1/admin/accounting/summary?preset=custom&start_date=${s}&end_date=${e}`);
    ns.render();
  };

  ns.recalcProfitBox = function () {
    const buy = Number(document.getElementById("pc-buy")?.value || 0);
    const sell = Number(document.getElementById("pc-sell")?.value || 0);
    const qty = Math.max(1, Number(document.getElementById("pc-qty")?.value || 1));
    const extra = Number(document.getElementById("pc-extra")?.value || 0);
    const rev = sell * qty;
    const cost = buy * qty + extra;
    const gross = rev - buy * qty;
    const net = rev - cost;
    const margin = rev > 0 ? (net / rev) * 100 : 0;
    const perItem = net / qty;
    const el = document.getElementById("pc-output");
    if (el) {
      const clampPct = Math.max(0, Math.min(100, margin));
      el.innerHTML = `
        <div><strong>Toplam Ciro:</strong> ${ns.formatTRY(rev)} • <strong>Toplam Maliyet:</strong> ${ns.formatTRY(cost)}</div>
        <div style="margin-top:6px;"><strong>Brüt Kâr:</strong> ${ns.formatTRY(gross)} • <strong style="color:${net >= 0 ? "#059669" : "#dc2626"};">Net Kâr: ${ns.formatTRY(net)}</strong></div>
        <div style="margin-top:6px;"><strong>Kâr Marjı:</strong> %${margin.toFixed(2)} • <strong>Adet Başı Net Kâr:</strong> ${ns.formatTRY(perItem)}</div>
        <div class="margin-meter"><div class="margin-meter-fill" style="width:${clampPct}%;"></div></div>
      `;
    }
  };

  ns.saveProfitNote = async function () {
    try {
      await ns.api("/api/v1/admin/profit-calculator/notes", {
        method: "POST",
        body: {
          title: document.getElementById("pc-title")?.value || "Kâr Hesaplama Notu",
          purchase_price: document.getElementById("pc-buy")?.value || 0,
          selling_price: document.getElementById("pc-sell")?.value || 0,
          quantity: document.getElementById("pc-qty")?.value || 1,
          additional_costs: document.getElementById("pc-extra")?.value || 0,
        },
      });
      ns.toast("Kâr hesaplama notu kaydedildi.", "success");
      await ns.setAdminTab("accounting");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.openNewSupplierModal = function () {
    ns.openModal(
      "Yeni Özel Tedarikçi Ekle",
      `<form onsubmit="TeknoApp.submitNewSupplier(event)">
        <div class="field"><label>Tedarikçi / Toptancı Adı *</label><input name="supplier_name" class="input" required /></div>
        <div class="form-grid">
          <div class="field"><label>Yetkili Kişi</label><input name="contact_person" class="input" /></div>
          <div class="field"><label>Telefon</label><input name="phone" class="input" /></div>
        </div>
        <div class="field"><label>Notlar</label><textarea name="notes" class="textarea"></textarea></div>
        <button class="btn btn-primary" type="submit">Tedarikçiyi Kaydet</button>
      </form>`
    );
  };

  ns.submitNewSupplier = async function (e) {
    e.preventDefault();
    await ns.api("/api/v1/admin/suppliers", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
    ns.closeModal();
    ns.toast("Tedarikçi kaydedildi.", "success");
    await ns.setAdminTab("purchasing");
  };

  ns.openNewPurchaseModal = function () {
    const suppliers = ns.state.adminData.suppliers || [];
    const prods = ns.state.adminData.products || [];
    const whs = ns.state.adminData.warehouses || [];
    if (!suppliers.length) {
      ns.toast("Önce bir tedarikçi kaydı oluşturunuz.", "error");
      return;
    }
    ns.openModal(
      "Yeni Ürün Alımı Kaydet (Stok & Maliyet Girişi)",
      `<form onsubmit="TeknoApp.submitNewPurchase(event)">
        <div class="form-grid">
          <div class="field"><label>Tedarikçi *</label><select name="supplier_id" class="select">${suppliers.map((s) => `<option value="${s.id}">${ns.esc(s.supplier_name)}</option>`).join("")}</select></div>
          <div class="field"><label>Hedef Depo *</label><select name="warehouse_id" class="select">${whs.map((w) => `<option value="${w.id}">${ns.esc(w.name)}</option>`).join("")}</select></div>
          <div class="field"><label>Fatura Ref</label><input name="invoice_reference" class="input" /></div>
          <div class="field"><label>Ödeme Durumu</label><select name="payment_status" class="select"><option value="unpaid">Ödenmedi</option><option value="partial">Kısmi</option><option value="paid">Ödendi</option></select></div>
        </div>
        <div class="form-grid">
          <div class="field"><label>Ürün *</label><select name="product_id" class="select">${prods.map((p) => `<option value="${p.id}">${ns.esc(p.name)} (${ns.esc(p.sku)})</option>`).join("")}</select></div>
          <div class="field"><label>Alınan Adet *</label><input name="quantity" type="number" min="1" class="input" value="10" required /></div>
          <div class="field"><label>Birim Alış Maliyeti (₺) *</label><input name="unit_purchase_cost" type="number" step="0.01" class="input" value="100" required /></div>
        </div>
        <div class="field"><label>Alım Notu</label><input name="notes" class="input" /></div>
        <button class="btn btn-primary" type="submit">Alımı Kaydet ve Stoğa Ekle</button>
      </form>`
    );
  };

  ns.submitNewPurchase = async function (e) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    try {
      await ns.api("/api/v1/admin/purchases", {
        method: "POST",
        body: {
          supplier_id: fd.supplier_id,
          warehouse_id: fd.warehouse_id,
          invoice_reference: fd.invoice_reference,
          payment_status: fd.payment_status,
          notes: fd.notes,
          items: [{ product_id: fd.product_id, quantity: Number(fd.quantity), unit_purchase_cost: fd.unit_purchase_cost }],
        },
      });
      ns.closeModal();
      ns.toast("Ürün alımı kaydedildi ve stok güncellendi.", "success");
      await ns.setAdminTab("purchasing");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.openNewExpenseModal = function () {
    const cats = ns.state.adminData.expenseCategories || [];
    ns.openModal(
      "Yeni İşletme Gideri Ekle",
      `<form onsubmit="TeknoApp.submitNewExpense(event)">
        <div class="field"><label>Gider Başlığı *</label><input name="title" class="input" required /></div>
        <div class="form-grid">
          <div class="field"><label>Gider Kategorisi *</label><select name="expense_category_id" class="select">${cats.map((c) => `<option value="${c.id}">${ns.esc(c.name)}</option>`).join("")}</select></div>
          <div class="field"><label>Tutar (₺) *</label><input name="amount" type="number" step="0.01" class="input" required /></div>
          <div class="field"><label>Tarih</label><input name="expense_date" type="date" class="input" value="${new Date().toISOString().slice(0, 10)}" /></div>
        </div>
        <div class="field"><label>Açıklama</label><textarea name="description" class="textarea"></textarea></div>
        <button class="btn btn-primary" type="submit">Gideri Kaydet</button>
      </form>`
    );
  };

  ns.submitNewExpense = async function (e) {
    e.preventDefault();
    await ns.api("/api/v1/admin/expenses", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
    ns.closeModal();
    ns.toast("Gider kaydedildi.", "success");
    await ns.setAdminTab("expenses");
  };

  ns.openNewPaymentModal = function () {
    const bizs = ns.state.adminData.businesses || [];
    const ords = ns.state.adminData.orders || [];
    ns.openModal(
      "Müşteri Ödemesi / Kısmi Tahsilat Kaydet",
      `<form onsubmit="TeknoApp.submitNewPayment(event)">
        <div class="field"><label>Müşteri Dükkân *</label><select name="business_id" class="select">${bizs.map((b) => `<option value="${b.id}">${ns.esc(b.shop_name)}</option>`).join("")}</select></div>
        <div class="field"><label>İlgili Sipariş (Opsiyonel)</label><select name="order_id" class="select"><option value="">Genel Cari Tahsilat</option>${ords.map((o) => `<option value="${o.id}">${ns.esc(o.order_number)} - Kalan: ${ns.formatTRY(o.remaining_balance)}</option>`).join("")}</select></div>
        <div class="form-grid">
          <div class="field"><label>Tutar (₺) *</label><input name="amount" type="number" step="0.01" class="input" required /></div>
          <div class="field"><label>Ödeme Yöntemi</label><select name="payment_method" class="select"><option value="bank_transfer">Banka Havalesi</option><option value="cash">Nakit</option><option value="other">Diğer</option></select></div>
          <div class="field"><label>Ödeme Tarihi</label><input name="payment_date" type="date" class="input" value="${new Date().toISOString().slice(0, 10)}" /></div>
          <div class="field"><label>Dekont / Referans No</label><input name="reference_no" class="input" /></div>
        </div>
        <div class="field"><label>Not</label><input name="notes" class="input" /></div>
        <button class="btn btn-success" type="submit">Ödemeyi Kaydet</button>
      </form>`
    );
  };

  ns.submitNewPayment = async function (e) {
    e.preventDefault();
    try {
      await ns.api("/api/v1/admin/payments", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
      ns.closeModal();
      ns.toast("Tahsilat kaydedildi.", "success");
      await ns.setAdminTab("payments");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  // Staff & Roles
  ns.openNewStaffModal = function () {
    const roles = (ns.state.adminData.roles?.roles || []).filter((r) => r.code !== "customer");
    ns.openModal(
      "Yeni Personel Hesabı Oluştur",
      `<form onsubmit="TeknoApp.submitNewStaff(event)">
        <div class="form-grid">
          <div class="field"><label>Ad *</label><input name="first_name" class="input" required /></div>
          <div class="field"><label>Soyad *</label><input name="last_name" class="input" required /></div>
          <div class="field"><label>E-posta *</label><input name="email" type="email" class="input" required /></div>
          <div class="field"><label>Şifre *</label><input name="password" type="password" minlength="8" class="input" required /></div>
          <div class="field"><label>Telefon</label><input name="phone" class="input" /></div>
          <div class="field"><label>Rol *</label><select name="role_code" class="select">${roles.map((r) => `<option value="${r.code}">${ns.esc(r.name)}</option>`).join("")}</select></div>
        </div>
        <button class="btn btn-primary" type="submit">Personeli Oluştur</button>
      </form>`
    );
  };

  ns.submitNewStaff = async function (e) {
    e.preventDefault();
    try {
      await ns.api("/api/v1/admin/staff", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
      ns.closeModal();
      ns.toast("Personel hesabı oluşturuldu.", "success");
      await ns.setAdminTab("staff");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.toggleStaffActive = async function (sid, isActive) {
    try {
      await ns.api(`/api/v1/admin/staff/${sid}`, { method: "PUT", body: { is_active: Boolean(isActive) } });
      ns.toast("Personel durumu güncellendi.", "success");
      await ns.setAdminTab("staff");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.openNewRoleModal = function () {
    const perms = ns.state.adminData.roles?.permissions || [];
    ns.openModal(
      "Yeni Özel Rol Tanımla",
      `<form onsubmit="TeknoApp.submitNewRole(event)">
        <div class="form-grid">
          <div class="field"><label>Rol Kodu (ingilizce) *</label><input name="code" class="input" placeholder="depo_yardimcisi" required /></div>
          <div class="field"><label>Rol Adı *</label><input name="name" class="input" required /></div>
        </div>
        <div class="field"><label>Yetkiler</label>
          <div style="max-height:200px;overflow-y:auto;border:1px solid #e2e8f0;padding:10px;border-radius:8px;">
            ${perms.map((p) => `<label style="display:flex;gap:8px;align-items:center;margin-bottom:6px;font-weight:400;"><input type="checkbox" name="perm" value="${p.code}" /> <strong>${ns.esc(p.module)}:</strong> ${ns.esc(p.name)}</label>`).join("")}
          </div>
        </div>
        <button class="btn btn-primary" type="submit">Rolü Oluştur</button>
      </form>`
    );
  };

  ns.submitNewRole = async function (e) {
    e.preventDefault();
    const form = e.target;
    const perms = Array.from(form.querySelectorAll('input[name="perm"]:checked')).map((el) => el.value);
    await ns.api("/api/v1/admin/roles", {
      method: "POST",
      body: { code: form.code.value, name: form.name.value, permissions: perms },
    });
    ns.closeModal();
    ns.toast("Yeni rol oluşturuldu.", "success");
    await ns.setAdminTab("staff");
  };

  ns.openEditRolePermsModal = function (roleId) {
    const rolesObj = ns.state.adminData.roles;
    const role = rolesObj.roles.find((r) => r.id === roleId);
    if (!role) return;
    ns.openModal(
      `Yetki Düzenle: ${role.name}`,
      `<form onsubmit="TeknoApp.submitEditRolePerms(event, '${roleId}')">
        <div style="max-height:300px;overflow-y:auto;border:1px solid #e2e8f0;padding:12px;border-radius:8px;margin-bottom:14px;">
          ${rolesObj.permissions
            .map(
              (p) => `<label style="display:flex;gap:8px;align-items:center;margin-bottom:6px;font-size:13.5px;">
                <input type="checkbox" name="perm" value="${p.code}" ${role.permissions.includes(p.code) ? "checked" : ""} />
                <span><strong>${ns.esc(p.module)}:</strong> ${ns.esc(p.name)}</span>
              </label>`
            )
            .join("")}
        </div>
        <button class="btn btn-primary" type="submit">Yetkileri Kaydet</button>
      </form>`
    );
  };

  ns.submitEditRolePerms = async function (e, roleId) {
    e.preventDefault();
    const perms = Array.from(e.target.querySelectorAll('input[name="perm"]:checked')).map((el) => el.value);
    await ns.api(`/api/v1/admin/roles/${roleId}/permissions`, { method: "PUT", body: { permissions: perms } });
    ns.closeModal();
    ns.toast("Rol yetkileri güncellendi.", "success");
    await ns.setAdminTab("staff");
  };

  // CMS, Settings, Notifications
  ns.saveCmsSection = async function (e, key) {
    e.preventDefault();
    const form = e.target;
    try {
      const bodyObj = JSON.parse(form.body_json.value || "{}");
      const updated = await ns.api(`/api/v1/admin/cms/${key}`, {
        method: "PUT",
        body: { title: form.title.value, subtitle: form.subtitle.value, body_content: bodyObj },
      });
      ns.state.cms[key] = updated.section;
      ns.toast("Web sitesi içeriği güncellendi.", "success");
    } catch (err) {
      ns.toast(err.message, "error");
    }
  };

  ns.saveCompanySettings = async function (e) {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    await ns.api("/api/v1/admin/settings", { method: "PUT", body: fd });
    ns.toast("Şirket ayarları kaydedildi.", "success");
  };

  ns.createSystemBackup = async function () {
    const res = await ns.api("/api/v1/admin/backups", { method: "POST" });
    ns.toast(`Yedek oluşturuldu: ${res.backup.filename}`, "success");
  };

  ns.openNotificationsModal = function () {
    const list = ns.state.notifications || [];
    ns.openModal(
      "Bildirimlerim",
      `${list.length ? list.map((n) => `<div style="padding:10px;border-bottom:1px solid #e2e8f0;"><strong>${ns.esc(n.title)}</strong><p style="margin:4px 0 0;font-size:13px;">${ns.esc(n.message)}</p></div>`).join("") : "<p>Bildirim bulunmuyor.</p>"}
       <button class="btn btn-primary btn-sm" style="margin-top:12px;" onclick="TeknoApp.markAllNotificationsRead();TeknoApp.closeModal();">Tümünü Okundu İşaretle</button>`
    );
  };

  ns.markAllNotificationsRead = async function () {
    await ns.api("/api/v1/notifications/read", { method: "POST", body: {} });
    ns.state.notifications = (ns.state.notifications || []).map((n) => ({ ...n, is_read: 1 }));
    ns.render();
  };

  ns.enableBrowserPush = async function () {
    if (!("Notification" in window)) {
      ns.toast("Bu tarayıcı masaüstü bildirimlerini desteklemiyor.", "error");
      return;
    }
    const perm = await Notification.requestPermission();
    ns.toast(perm === "granted" ? "Tarayıcı bildirim izni verildi." : "Bildirim izni verilmedi.");
  };

  // Register PWA Service Worker
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    });
  }

  document.addEventListener("DOMContentLoaded", () => ns.bootstrap());
})(window.TeknoApp);
