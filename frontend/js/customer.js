/* Customer Portal: 8 Navigation Modules with crisp SVG icons, studio product artwork & bulk B2B table */
(function (ns) {
  ns.customerNav = [
    ["overview", "Genel Bakış", "dashboard"],
    ["products", "Ürünler", "box"],
    ["categories", "Kategoriler", "layers"],
    ["cart", "Sepetim", "cart"],
    ["orders", "Siparişlerim", "receipt"],
    ["favorites", "Favorilerim", "star"],
    ["account", "Hesabım", "store"],
    ["contact", "İletişim", "phone"],
  ];

  ns.renderCustomer = function () {
    const s = ns.state;
    const u = s.user;
    const biz = u.business || {};
    const orders = s.customerOrders || [];
    const totalOrders = orders.length;
    const pendingOrders = orders.filter((o) => !["delivered", "cancelled", "returned"].includes(o.status)).length;
    const completedOrders = orders.filter((o) => o.status === "delivered").length;
    const cartCount = s.cart.reduce((acc, i) => acc + Number(i.quantity || 0), 0);

    const sidebarHtml = `
      <aside class="erp-sidebar ${s.sidebarCollapsed ? "collapsed" : ""} ${s.mobileSidebarOpen ? "mobile-open" : ""}">
        <div class="sb-header">
          <span class="sb-text" style="font-family:var(--font-display);font-weight:800;letter-spacing:0.4px;">TEKNOTEDARİK BAYİ</span>
          <button class="btn btn-ghost btn-sm" style="color:#fff;" onclick="TeknoApp.toggleSidebar()">${ns.icon("menu", 17)}</button>
        </div>
        <nav class="sb-nav">
          <div class="sb-group-label">Bayi İşlemleri</div>
          ${ns.customerNav
            .map(
              ([key, label, ico]) => `
            <button class="sb-item ${s.customerTab === key ? "active" : ""}" onclick="TeknoApp.setCustomerTab('${key}')">
              ${ns.icon(ico, 17)}
              <span class="sb-text">${label}${key === "cart" ? ` (${cartCount})` : ""}</span>
            </button>`
            )
            .join("")}
          <hr style="border:none;border-top:1px solid rgba(255,255,255,0.08);margin:12px 0;" />
          <button class="sb-item" onclick="TeknoApp.state.view='public';TeknoApp.render();">${ns.icon("globe", 17)}<span class="sb-text">Vitrin Sitesi</span></button>
          <button class="sb-item" onclick="TeknoApp.logout()">${ns.icon("logout", 17)}<span class="sb-text">Çıkış Yap</span></button>
        </nav>
      </aside>
    `;

    const approvalBanner =
      biz.status !== "approved"
        ? `<div class="card" style="border-left:4px solid #EF4444;background:#fef2f2;margin-bottom:20px;">
             <strong>Hesap Durumu: ${ns.statusBadge(biz.status)}</strong>
             <p style="margin:6px 0 0;font-size:13.5px;">Sipariş oluşturabilmek için işletme başvurunuzun yönetici tarafından onaylanması gerekmektedir.</p>
           </div>`
        : "";

    let bodyHtml = "";
    if (s.customerTab === "overview") {
      bodyHtml = `
        <div class="kpi-grid">
          <div class="kpi-card"><div class="kpi-label">Toplam Sipariş</div><div class="kpi-value">${totalOrders}</div></div>
          <div class="kpi-card"><div class="kpi-label">Bekleyen Sipariş</div><div class="kpi-value blue">${pendingOrders}</div></div>
          <div class="kpi-card"><div class="kpi-label">Tamamlanan Sipariş</div><div class="kpi-value green">${completedOrders}</div></div>
          <div class="kpi-card"><div class="kpi-label">Bayi Durumu</div><div class="kpi-value" style="font-size:18px;">${ns.statusBadge(biz.status)}</div></div>
        </div>
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
            <h3 style="margin:0;">Son Siparişler</h3>
            <button class="btn btn-primary btn-sm" onclick="TeknoApp.setCustomerTab('products')">${ns.icon("plus", 15)} Yeni Sipariş Oluştur</button>
          </div>
          ${ns.renderCustomerOrdersTable(orders.slice(0, 5))}
        </div>
      `;
    } else if (s.customerTab === "products" || s.customerTab === "categories" || s.customerTab === "favorites") {
      let list = s.products;
      if (s.customerTab === "favorites") list = list.filter((p) => p.is_favorite);
      if (s.selectedCategory) list = list.filter((p) => p.category_id === s.selectedCategory);
      if (s.searchQuery.trim()) {
        const q = s.searchQuery.toLowerCase();
        list = list.filter((p) => p.name.toLowerCase().includes(q) || p.sku.toLowerCase().includes(q) || p.brand.toLowerCase().includes(q));
      }

      const catChips = `
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;">
          <button class="btn btn-sm ${!s.selectedCategory ? "btn-primary" : "btn-outline"}" onclick="TeknoApp.state.selectedCategory='';TeknoApp.render();">Tümü</button>
          ${s.categories
            .map(
              (c) => `<button class="btn btn-sm ${s.selectedCategory === c.id ? "btn-primary" : "btn-outline"}" onclick="TeknoApp.state.selectedCategory='${c.id}';TeknoApp.render();">${ns.esc(c.name)}</button>`
            )
            .join("")}
        </div>
      `;

      bodyHtml = `
        <div class="card" style="margin-bottom:18px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
            <div class="search-wrap">
              ${ns.icon("search", 16)}
              <input class="input" placeholder="Ürün adı, SKU veya marka ara..." value="${ns.esc(s.searchQuery)}" oninput="TeknoApp.state.searchQuery=this.value;TeknoApp.render();" />
            </div>
            <button class="btn btn-outline btn-sm" onclick="TeknoApp.state.bulkTableMode=!TeknoApp.state.bulkTableMode;TeknoApp.render();">
              ${s.bulkTableMode ? "Kart Görünümü" : "Hızlı Toplu Sipariş Tablosu"}
            </button>
          </div>
          ${catChips}
        </div>
        ${
          s.bulkTableMode
            ? `<div class="table-wrap"><table>
                 <thead><tr><th>SKU</th><th>Ürün</th><th>Kategori</th><th>Birim Toptan Fiyat</th><th>Stok</th><th>Adet</th><th>İşlem</th></tr></thead>
                 <tbody>
                   ${list
                     .map(
                       (p) => `<tr>
                         <td><span class="sku-tag">${ns.esc(p.sku)}</span></td>
                         <td><strong>${ns.esc(p.name)}</strong><br/><small>${ns.esc(p.brand)}</small></td>
                         <td>${ns.esc(p.category_name)}</td>
                         <td><strong>${ns.formatTRY(p.wholesale_price)}</strong></td>
                         <td>${p.available_stock} (Min: ${p.min_order_qty})</td>
                         <td><input id="bulk-q-${p.id}" type="number" class="input" style="width:88px;" value="${p.min_order_qty}" min="${p.min_order_qty}" max="${p.max_order_qty}" /></td>
                         <td><button class="btn btn-primary btn-sm" ${p.available_stock <= 0 ? "disabled" : ""} onclick="TeknoApp.addToCart('${p.id}', document.getElementById('bulk-q-${p.id}').value)">Ekle</button></td>
                       </tr>`
                     )
                     .join("")}
                 </tbody>
               </table></div>`
            : `<div class="product-grid">
                 ${list
                   .map(
                     (p) => `
                   <div class="product-card">
                     <div class="product-media">
                       ${ns.productArtwork(p)}
                       <div class="product-media-overlay">
                         <span class="badge badge-dot ${p.available_stock > 0 ? "badge-green" : "badge-red"}">${p.available_stock} Adet</span>
                         <button class="quick-eye-btn" onclick="TeknoApp.toggleFavorite('${p.id}')" title="Favori">${ns.icon("star", 15)}</button>
                       </div>
                     </div>
                     <div class="product-body">
                       <div class="product-meta-row">
                         <span class="badge badge-blue">${ns.esc(p.brand)}</span>
                         <span class="sku-tag">${ns.esc(p.sku)}</span>
                       </div>
                       <h4 class="product-title">${ns.esc(p.name)}</h4>
                       <div style="font-size:12px;color:#64748b;">Min: ${p.min_order_qty} • Maks: ${p.max_order_qty}</div>
                       <div class="product-price-row">
                         <div class="product-price">${ns.formatTRY(p.wholesale_price)}</div>
                         <div style="display:flex;gap:6px;align-items:center;">
                           <input id="cust-q-${p.id}" type="number" class="input" style="width:68px;padding:7px 8px;" value="${p.min_order_qty}" min="${p.min_order_qty}" max="${p.max_order_qty}" />
                           <button class="btn btn-primary btn-sm" ${p.available_stock <= 0 ? "disabled" : ""} onclick="TeknoApp.addToCart('${p.id}', document.getElementById('cust-q-${p.id}').value)">Ekle</button>
                         </div>
                       </div>
                     </div>
                   </div>`
                   )
                   .join("")}
               </div>`
        }
      `;
    } else if (s.customerTab === "cart") {
      const total = s.cart.reduce((acc, c) => acc + Number(c.wholesale_price) * Number(c.quantity), 0);
      bodyHtml = `
        <div class="card">
          <h3 style="margin-top:0;">Sepetim ve Sipariş Onayı</h3>
          ${
            !s.cart.length
              ? `<p style="color:#64748b;">Sepetiniz boş. Ürünler sekmesinden toptan ürün ekleyebilirsiniz.</p>`
              : `<div class="table-wrap"><table>
                   <thead><tr><th>Ürün</th><th>Birim Toptan Fiyat</th><th>Adet</th><th>Ara Toplam</th><th></th></tr></thead>
                   <tbody>
                     ${s.cart
                       .map(
                         (c, idx) => `<tr>
                           <td><strong>${ns.esc(c.name)}</strong><br/><span class="sku-tag">${ns.esc(c.sku)}</span> <small>Min: ${c.min_order_qty} / Maks: ${c.max_order_qty}</small></td>
                           <td>${ns.formatTRY(c.wholesale_price)}</td>
                           <td><input type="number" class="input" style="width:90px;" min="${c.min_order_qty}" max="${c.max_order_qty}" value="${c.quantity}" onchange="TeknoApp.updateCartQty(${idx}, this.value)" /></td>
                           <td><strong>${ns.formatTRY(Number(c.wholesale_price) * Number(c.quantity))}</strong></td>
                           <td><button class="btn btn-danger btn-sm" onclick="TeknoApp.removeCartItem(${idx})">Kaldır</button></td>
                         </tr>`
                       )
                       .join("")}
                   </tbody>
                 </table></div>
                 <div class="field" style="margin-top:16px;">
                   <label>Sipariş &amp; Teslimat Notu (Opsiyonel)</label>
                   <textarea id="order-customer-note" class="textarea" placeholder="Teslimat saati tercihi veya paketleme notunuzu yazabilirsiniz..."></textarea>
                 </div>
                 <div style="display:flex;justify-content:space-between;align-items:center;margin-top:14px;flex-wrap:wrap;gap:12px;">
                   <div style="font-family:var(--font-display);font-size:22px;font-weight:800;color:#0A1128;">Sipariş Toplamı: ${ns.formatTRY(total)}</div>
                   <button class="btn btn-success btn-lg" ${biz.status !== "approved" ? "disabled" : ""} onclick="TeknoApp.submitCustomerOrder()">Siparişi Onayla ve Gönder</button>
                 </div>`
          }
        </div>
      `;
    } else if (s.customerTab === "orders") {
      bodyHtml = `
        <div class="card">
          <h3 style="margin-top:0;">Siparişlerim ve Teslimat Takibi</h3>
          ${ns.renderCustomerOrdersTable(orders)}
        </div>
      `;
    } else if (s.customerTab === "account") {
      bodyHtml = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:20px;">
          <div class="card">
            <h3 style="margin-top:0;">Dükkân ve Profil Bilgilerim</h3>
            <form onsubmit="TeknoApp.saveCustomerProfile(event)">
              <div class="form-grid">
                <div class="field"><label>Ad</label><input name="first_name" class="input" value="${ns.esc(u.first_name)}" required /></div>
                <div class="field"><label>Soyad</label><input name="last_name" class="input" value="${ns.esc(u.last_name)}" required /></div>
                <div class="field"><label>Telefon</label><input name="phone" class="input" value="${ns.esc(u.phone)}" required /></div>
                <div class="field"><label>Dükkân Adı</label><input name="shop_name" class="input" value="${ns.esc(biz.shop_name || "")}" required /></div>
                <div class="field"><label>İl</label><input name="city" class="input" value="${ns.esc(biz.city || "")}" required /></div>
                <div class="field"><label>İlçe</label><input name="district" class="input" value="${ns.esc(biz.district || "")}" required /></div>
                <div class="field"><label>Vergi Dairesi</label><input name="tax_office" class="input" value="${ns.esc(biz.tax_office || "")}" /></div>
                <div class="field"><label>Vergi No</label><input name="tax_number" class="input" value="${ns.esc(biz.tax_number || "")}" /></div>
              </div>
              <div class="field"><label>Dükkân Adresi</label><input name="shop_address" class="input" value="${ns.esc(biz.shop_address || "")}" required /></div>
              <div class="field"><label>Teslimat Tercihleri</label><input name="delivery_preferences" class="input" value="${ns.esc(biz.delivery_preferences || "")}" /></div>
              <button class="btn btn-primary" type="submit">Bilgileri Güncelle</button>
            </form>
          </div>
          <div class="card">
            <h3 style="margin-top:0;">Şifre Değiştir</h3>
            <form onsubmit="TeknoApp.changePasswordSubmit(event)">
              <div class="field"><label>Mevcut Şifre</label><input name="current_password" type="password" class="input" required /></div>
              <div class="field"><label>Yeni Şifre (En az 8 karakter)</label><input name="new_password" type="password" minlength="8" class="input" required /></div>
              <button class="btn btn-navy" type="submit">Şifreyi Güncelle</button>
            </form>
          </div>
        </div>
      `;
    } else if (s.customerTab === "contact") {
      const c = s.cms.contact_details?.body_content || {};
      bodyHtml = `
        <div class="card">
          <h3 style="margin-top:0;">TeknoTedarik İletişim ve Elden Teslimat Noktası</h3>
          <p><strong>Telefon:</strong> ${ns.esc(c.phone || "-")}</p>
          <p><strong>E-posta:</strong> ${ns.esc(c.email || "-")}</p>
          <p><strong>Merkez Depo Adresi:</strong> ${ns.esc(c.address || "-")}</p>
          <p><strong>Çalışma Saatleri:</strong> ${ns.esc(c.working_hours || "-")}</p>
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
              <strong>${ns.esc(biz.shop_name || "Bayi Paneli")}</strong>
              ${ns.statusBadge(biz.status)}
            </div>
            <div style="display:flex;align-items:center;gap:10px;">
              <button class="btn btn-outline btn-sm" onclick="TeknoApp.openNotificationsModal()">${ns.icon("bell", 15)} Bildirimler (${(s.notifications || []).filter((n) => !n.is_read).length})</button>
              <button class="btn btn-primary btn-sm" onclick="TeknoApp.setCustomerTab('cart')">${ns.icon("cart", 15)} Sepet (${cartCount})</button>
            </div>
          </header>
          <main class="erp-content">
            ${approvalBanner}
            ${bodyHtml}
          </main>
        </div>
      </div>
    `;
  };

  ns.renderCustomerOrdersTable = function (orders) {
    if (!orders.length) return `<p style="color:#64748b;">Henüz siparişiniz bulunmuyor.</p>`;
    return `
      <div class="table-wrap">
        <table>
          <thead><tr><th>Sipariş No</th><th>Tarih</th><th>Tutar</th><th>Ödenen / Kalan</th><th>Durum</th><th>Teslimat Bilgisi</th><th>İşlemler</th></tr></thead>
          <tbody>
            ${orders
              .map(
                (o) => `
              <tr>
                <td><strong>${ns.esc(o.order_number)}</strong><br/><small>${o.items.length} kalem ürün</small></td>
                <td>${ns.formatDateTimeTR(o.created_at)}</td>
                <td><strong>${ns.formatTRY(o.total_amount)}</strong></td>
                <td>${ns.formatTRY(o.paid_amount)} / <span style="color:#dc2626;">${ns.formatTRY(o.remaining_balance)}</span></td>
                <td>${ns.statusBadge(o.status)}</td>
                <td>
                  ${
                    o.delivery
                      ? `<small>${ns.esc(o.delivery.pickup_location || "-")}<br/>${ns.esc(o.delivery.meeting_date || "Tarih bekleniyor")} ${ns.esc(o.delivery.meeting_time || "")}</small>`
                      : "-"
                  }
                </td>
                <td style="display:flex;gap:6px;flex-wrap:wrap;">
                  <button class="btn btn-outline btn-sm" onclick="TeknoApp.viewCustomerOrderDetail('${o.id}')">Detay</button>
                  ${
                    !["delivered", "cancelled", "returned"].includes(o.status)
                      ? `<button class="btn btn-danger btn-sm" onclick="TeknoApp.cancelCustomerOrder('${o.id}')">İptal Talebi</button>`
                      : ""
                  }
                  ${
                    o.status === "delivered"
                      ? `<button class="btn btn-outline btn-sm" onclick="TeknoApp.returnCustomerOrder('${o.id}')">İade Talebi</button>`
                      : ""
                  }
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `;
  };

  ns.viewCustomerOrderDetail = function (orderId) {
    const o = (ns.state.customerOrders || []).find((x) => x.id === orderId);
    if (!o) return;
    const rows = o.items
      .map(
        (it) => `<tr><td>${ns.esc(it.product_name)} <span class="sku-tag">${ns.esc(it.sku)}</span> ${ns.esc(it.variant_label)}</td><td>${it.quantity}</td><td>${ns.formatTRY(it.unit_price)}</td><td><strong>${ns.formatTRY(it.line_total)}</strong></td></tr>`
      )
      .join("");
    ns.openModal(
      `Sipariş Detayı: ${o.order_number}`,
      `
      <p><strong>Durum:</strong> ${ns.statusBadge(o.status)} • <strong>Tarih:</strong> ${ns.formatDateTimeTR(o.created_at)}</p>
      <div class="table-wrap"><table><thead><tr><th>Ürün</th><th>Adet</th><th>Birim</th><th>Toplam</th></tr></thead><tbody>${rows}</tbody></table></div>
      <div style="margin-top:14px;background:#f8fafc;padding:14px;border-radius:12px;font-size:13.5px;border:1px solid #e2e8f0;">
        <strong>Yüz Yüze Teslimat Detayları:</strong><br/>
        Konum: ${ns.esc(o.delivery?.pickup_location || "-")}<br/>
        Randevu: ${ns.esc(o.delivery?.meeting_date || "-")} ${ns.esc(o.delivery?.meeting_time || "")}<br/>
        Talimat: ${ns.esc(o.delivery?.delivery_instructions || "-")}
      </div>`
    );
  };
})(window.TeknoApp);
