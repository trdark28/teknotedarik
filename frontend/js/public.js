/* Modernized Public Storefront: Tech Hero, Vector Categories, Studio Cards, Sort/Filter Bar & Slide-Over Cart Drawer */
(function (ns) {
  ns.renderPublic = function () {
    const s = ns.state;
    const cms = s.cms || {};
    const ann = cms.announcement_banner || {};
    const hero = cms.hero_banner || {};
    const adv = cms.wholesale_advantages || {};
    const how = cms.how_ordering_works || {};
    const about = cms.about_company || {};
    const contact = cms.contact_details || {};
    const faq = cms.faq_content || {};

    const cartCount = s.cart.reduce((acc, i) => acc + Number(i.quantity || 0), 0);

    let filteredProducts = s.products.filter((p) => {
      const catOk = !s.selectedCategory || p.category_id === s.selectedCategory;
      const q = s.searchQuery.trim().toLowerCase();
      const qOk =
        !q ||
        p.name.toLowerCase().includes(q) ||
        p.sku.toLowerCase().includes(q) ||
        p.brand.toLowerCase().includes(q);
      return catOk && qOk;
    });

    if (s.sortBy === "price_asc") {
      filteredProducts = [...filteredProducts].sort((a, b) => Number(a.wholesale_price) - Number(b.wholesale_price));
    } else if (s.sortBy === "price_desc") {
      filteredProducts = [...filteredProducts].sort((a, b) => Number(b.wholesale_price) - Number(a.wholesale_price));
    } else if (s.sortBy === "newest") {
      filteredProducts = [...filteredProducts].sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
    }

    const featured = s.products.filter((p) => p.is_featured).slice(0, 4);
    const latest = s.products.slice(0, 4);

    const productCardHtml = (p) => `
      <article class="product-card">
        <div class="product-media">
          ${ns.productArtwork(p)}
          <div class="product-media-overlay">
            <span class="badge badge-dot ${p.available_stock > p.low_stock_threshold ? "badge-green" : p.available_stock > 0 ? "badge-amber" : "badge-red"}">
              ${p.available_stock > 0 ? `${p.available_stock} Adet` : "Tükendi"}
            </span>
            <button class="quick-eye-btn" title="Hızlı İncele" onclick="TeknoApp.showProductDetailModal('${p.id}')">${ns.icon("eye", 16)}</button>
          </div>
        </div>
        <div class="product-body">
          <div class="product-meta-row">
            <span class="badge badge-blue">${ns.esc(p.brand)}</span>
            <span class="sku-tag">${ns.esc(p.sku)}</span>
          </div>
          <h3 class="product-title">${ns.esc(p.name)}</h3>
          <div style="font-size:12.5px;color:#64748b;">${ns.esc(p.category_name)}</div>
          <div class="product-price-row">
            <div>
              <div class="product-price">${ns.formatTRY(p.wholesale_price)}</div>
              <div class="product-moq">Min. Sipariş: ${p.min_order_qty} adet</div>
            </div>
            <button class="btn btn-primary btn-sm" ${p.available_stock <= 0 ? "disabled" : ""} onclick="TeknoApp.addToCart('${p.id}', ${p.min_order_qty})">
              ${ns.icon("cart", 15)} Ekle
            </button>
          </div>
        </div>
      </article>
    `;

    const annHtml =
      ann.body_content && ann.body_content.enabled !== false
        ? `<div class="announcement-bar">
             <span class="badge" style="background:rgba(10,17,40,0.85);color:#fff;">${ns.esc(ann.body_content.badge || "DUYURU")}</span>
             <span><strong>${ns.esc(ann.title)}</strong> — ${ns.esc(ann.subtitle)}</span>
             <button class="btn btn-sm" style="background:#fff;color:#0A1128;padding:4px 12px;border-radius:999px;" onclick="TeknoApp.scrollToPublic('catalog-section')">${ns.esc(ann.body_content.link_text || "Kataloğa Git")} →</button>
           </div>`
        : "";

    const userButtons = s.user
      ? s.user.is_staff
        ? `<button class="btn btn-primary btn-sm" onclick="TeknoApp.goToAdmin()">${ns.icon("dashboard", 15)} Yönetim Paneli</button>`
        : `<button class="btn btn-primary btn-sm" onclick="TeknoApp.goToCustomer()">${ns.icon("store", 15)} ${ns.esc(s.user.business?.shop_name || s.user.first_name)}</button>`
      : `<button class="nav-link" onclick="TeknoApp.openAuthModal('login')">Giriş Yap</button>
         <button class="btn btn-primary btn-sm" onclick="TeknoApp.openAuthModal('register')">Bayi Kaydı</button>`;

    const advIcons = ["warehouse", "zap", "truck", "shield"];

    return `
      ${annHtml}
      <header class="pub-header">
        <div class="container nav-inner">
          <a href="#" onclick="TeknoApp.scrollToPublic('top');return false;" style="display:flex;align-items:center;">
            <img src="/assets/logo.svg" alt="TeknoTedarik" style="height:40px;" />
          </a>
          <button class="mobile-menu-btn" onclick="document.getElementById('pub-nav-links').classList.toggle('open')">${ns.icon("menu", 18)} Menü</button>
          <nav id="pub-nav-links" class="nav-links">
            <button class="nav-link" onclick="TeknoApp.scrollToPublic('top')">Ana Sayfa</button>
            <button class="nav-link" onclick="TeknoApp.scrollToPublic('catalog-section')">Ürünler</button>
            <button class="nav-link" onclick="TeknoApp.scrollToPublic('categories-section')">Kategoriler</button>
            <button class="nav-link" onclick="TeknoApp.scrollToPublic('about-section')">Hakkımızda</button>
            <button class="nav-link" onclick="TeknoApp.scrollToPublic('contact-section')">İletişim</button>
            ${userButtons}
            <button class="btn btn-glass btn-sm" onclick="TeknoApp.openPublicCartModal()">
              ${ns.icon("cart", 16)} Sepetim
              ${cartCount > 0 ? `<span class="badge" style="background:#0066FF;color:#fff;padding:2px 7px;">${cartCount}</span>` : `(0)`}
            </button>
          </nav>
        </div>
      </header>

      <section id="top" class="hero-section">
        <div class="container hero-grid">
          <div>
            <span class="badge badge-glass">${ns.icon("zap", 13)} ${ns.esc(hero.body_content?.highlight_badge || "B2B TOPTAN ELEKTRONİK TEDARİK PLATFORMU")}</span>
            <h1 class="hero-title">${ns.esc(hero.title || "Elektronik Ürünlerde Güvenilir Toptan Tedarikçiniz.")}</h1>
            <p class="hero-sub">${ns.esc(hero.subtitle || "")}</p>
            <div style="display:flex;gap:12px;flex-wrap:wrap;">
              <button class="btn btn-primary btn-lg" onclick="TeknoApp.scrollToPublic('catalog-section')">${ns.icon("box", 18)} ${ns.esc(hero.body_content?.cta_primary || "Toptan Kataloğu İncele")}</button>
              <button class="btn btn-glass btn-lg" onclick="TeknoApp.openAuthModal('register')">${ns.esc(hero.body_content?.cta_secondary || "Bayi Başvurusu Yap")}</button>
            </div>
            <div class="hero-trust-strip">
              <span class="hero-trust-item">${ns.icon("check", 16)} %100 Orijinal Ürünler</span>
              <span class="hero-trust-item">${ns.icon("check", 16)} Şeffaf TRY (₺) Toptan Fiyat</span>
              <span class="hero-trust-item">${ns.icon("check", 16)} Canlı Depo Stoğu</span>
              <span class="hero-trust-item">${ns.icon("check", 16)} Randevulu Elden Teslimat</span>
            </div>
          </div>

          <div class="hero-glass-panel">
            <div class="hero-panel-head">
              <strong style="color:#fff;font-size:14px;">Canlı Tedarik Özeti</strong>
              <span class="badge badge-dot badge-green">Depo Aktif</span>
            </div>
            <div class="hero-stats-grid">
              <div class="hero-stat-box"><strong>${s.categories.length}</strong><span>Elektronik Kategori</span></div>
              <div class="hero-stat-box"><strong>${s.products.length}</strong><span>Stoklu Ürün Çeşidi</span></div>
              <div class="hero-stat-box"><strong>₺ TRY</strong><span>Anlık Toptan Fiyat</span></div>
              <div class="hero-stat-box"><strong>İstanbul</strong><span>Merkez Depo Teslim</span></div>
            </div>
            <div style="margin-top:16px;padding:13px 15px;border-radius:12px;background:rgba(0,102,255,0.16);border:1px solid rgba(56,189,248,0.22);font-size:12.5px;color:#e0f2fe;">
              <strong>Tek Satıcılı B2B Güvencesi:</strong> Tüm ürünler doğrudan TeknoTedarik kendi stoğundan kontrol edilerek teslim edilir.
            </div>
          </div>
        </div>
      </section>

      <section class="section">
        <div class="container">
          <div class="section-head">
            <div>
              <span class="section-kicker">Seçkin Toptan Serisi</span>
              <h2>Öne Çıkan Ürünler</h2>
              <p>Perakende mağazaların en yüksek dönüşüm sağlayan garantili elektronik aksesuarları.</p>
            </div>
            <button class="btn btn-outline btn-sm" onclick="TeknoApp.scrollToPublic('catalog-section')">Tüm Kataloğu Gör →</button>
          </div>
          <div class="product-grid">${featured.map(productCardHtml).join("")}</div>
        </div>
      </section>

      <section id="categories-section" class="section section-alt">
        <div class="container">
          <div class="section-head">
            <div>
              <span class="section-kicker">Ürün Grupları</span>
              <h2>Popüler Kategoriler</h2>
              <p>İhtiyacınız olan elektronik aksesuar grubunu tek tıkla filtreleyin.</p>
            </div>
            ${s.selectedCategory ? `<button class="btn btn-outline btn-sm" onclick="TeknoApp.filterCategory('')">✕ Filtreyi Temizle</button>` : ""}
          </div>
          <div class="cat-grid">
            ${s.categories
              .map(
                (c) => `
              <div class="cat-card ${s.selectedCategory === c.id ? "active" : ""}" onclick="TeknoApp.filterCategory('${c.id}')">
                <div class="cat-icon-box">${ns.icon(ns.categoryIconName(c.name), 20)}</div>
                <div>
                  <strong style="display:block;color:#0A1128;font-size:14px;">${ns.esc(c.name)}</strong>
                  <span style="font-size:12px;color:#64748b;">${c.product_count} Aktif Ürün</span>
                </div>
              </div>`
              )
              .join("")}
          </div>
        </div>
      </section>

      <section id="catalog-section" class="section">
        <div class="container">
          <div class="section-head">
            <div>
              <span class="section-kicker">Canlı Toptan Fiyat Listesi</span>
              <h2>Tüm Ürünler</h2>
              <p>Fiyatlar üye olmadan görüntülenebilir; sipariş vermek için onaylı bayi girişi gereklidir.</p>
            </div>
            <span class="badge badge-blue">${filteredProducts.length} Ürün Listeleniyor</span>
          </div>

          <div class="filter-bar">
            <div class="search-wrap">
              ${ns.icon("search", 17)}
              <input class="input" placeholder="Ürün adı, SKU kodu veya marka ile arayın..." value="${ns.esc(s.searchQuery)}" oninput="TeknoApp.onPublicSearch(this.value)" />
            </div>
            <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
              <select class="select" style="width:auto;" onchange="TeknoApp.filterCategory(this.value)">
                <option value="">Tüm Kategoriler</option>
                ${s.categories.map((c) => `<option value="${c.id}" ${s.selectedCategory === c.id ? "selected" : ""}>${ns.esc(c.name)}</option>`).join("")}
              </select>
              <select class="select" style="width:auto;" onchange="TeknoApp.state.sortBy=this.value;TeknoApp.render();">
                <option value="featured" ${s.sortBy === "featured" ? "selected" : ""}>Sırala: Öne Çıkanlar</option>
                <option value="price_asc" ${s.sortBy === "price_asc" ? "selected" : ""}>Fiyat: Düşükten Yükseğe</option>
                <option value="price_desc" ${s.sortBy === "price_desc" ? "selected" : ""}>Fiyat: Yüksekten Düşüğe</option>
                <option value="newest" ${s.sortBy === "newest" ? "selected" : ""}>En Yeni Eklenenler</option>
              </select>
            </div>
          </div>

          <div class="product-grid">
            ${filteredProducts.length ? filteredProducts.map(productCardHtml).join("") : `<div class="card" style="grid-column:1/-1;text-align:center;padding:42px;">Arama kriterlerinize uygun ürün bulunamadı.</div>`}
          </div>
        </div>
      </section>

      <section class="section section-alt">
        <div class="container">
          <div class="section-head">
            <div><span class="section-kicker">Yeni Gelenler</span><h2>En Yeni Ürünler</h2><p>Depomuza en son giriş yapan yüksek talep gören modeller.</p></div>
          </div>
          <div class="product-grid">${latest.map(productCardHtml).join("")}</div>
        </div>
      </section>

      <section class="section">
        <div class="container">
          <div class="section-head">
            <div><span class="section-kicker">B2B Avantajlar</span><h2>${ns.esc(adv.title || "Neden TeknoTedarik?")}</h2><p>${ns.esc(adv.subtitle || "")}</p></div>
          </div>
          <div class="adv-grid">
            ${(adv.body_content?.items || [])
              .map(
                (it, i) => `
              <div class="bento-card">
                <div class="bento-icon">${ns.icon(advIcons[i % advIcons.length], 22)}</div>
                <h3 style="margin:0 0 8px;color:#0A1128;font-size:17px;">${ns.esc(it.title)}</h3>
                <p style="margin:0;color:#475569;font-size:14px;">${ns.esc(it.desc)}</p>
              </div>`
              )
              .join("")}
          </div>
        </div>
      </section>

      <section class="section section-alt">
        <div class="container">
          <div class="section-head">
            <div><span class="section-kicker">4 Adımda Toptan Tedarik</span><h2>${ns.esc(how.title || "Sipariş Süreci Nasıl İşler?")}</h2><p>${ns.esc(how.subtitle || "")}</p></div>
          </div>
          <div class="timeline-grid">
            ${(how.body_content?.steps || [])
              .map(
                (st) => `
              <div class="timeline-step">
                <div class="step-num">${ns.esc(st.step)}</div>
                <h3 style="margin:0 0 8px;color:#0A1128;font-size:16.5px;">${ns.esc(st.title)}</h3>
                <p style="margin:0;color:#475569;font-size:14px;">${ns.esc(st.desc)}</p>
              </div>`
              )
              .join("")}
          </div>
        </div>
      </section>

      <section id="about-section" class="section">
        <div class="container" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:24px;">
          <div class="card">
            <span class="section-kicker">Kurumsal</span>
            <h2 style="margin:4px 0 12px;color:#0A1128;">${ns.esc(about.title || "Hakkımızda")}</h2>
            <p style="color:#475569;font-size:14.5px;line-height:1.7;">${ns.esc(about.body_content?.body || "")}</p>
            <h4 style="margin:22px 0 12px;color:#0A1128;">Sıkça Sorulan Sorular</h4>
            ${(faq.body_content?.items || [])
              .map(
                (f) => `<details style="margin-bottom:10px;padding:12px 14px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;font-size:13.5px;"><summary style="font-weight:600;cursor:pointer;color:#0A1128;">${ns.esc(f.q)}</summary><p style="color:#475569;margin:8px 0 0;">${ns.esc(f.a)}</p></details>`
              )
              .join("")}
          </div>
          <div id="contact-section" class="card" style="background:linear-gradient(155deg,#050914,#0f1a38);color:#fff;border-color:rgba(255,255,255,0.1);">
            <span class="badge badge-glass">Bize Ulaşın</span>
            <h2 style="margin:12px 0 8px;">${ns.esc(contact.title || "İletişim ve Merkez Depo")}</h2>
            <p style="color:#cbd5e1;font-size:14px;">${ns.esc(contact.subtitle || "")}</p>
            <div style="display:flex;flex-direction:column;gap:14px;margin-top:20px;font-size:14.5px;">
              <div style="display:flex;gap:10px;align-items:center;">${ns.icon("phone", 18)} <span><strong>Telefon:</strong> ${ns.esc(contact.body_content?.phone || "-")}</span></div>
              <div style="display:flex;gap:10px;align-items:center;">${ns.icon("globe", 18)} <span><strong>E-posta:</strong> ${ns.esc(contact.body_content?.email || "-")}</span></div>
              <div style="display:flex;gap:10px;align-items:flex-start;">${ns.icon("warehouse", 18)} <span><strong>Adres:</strong> ${ns.esc(contact.body_content?.address || "-")}</span></div>
              <div style="display:flex;gap:10px;align-items:center;">${ns.icon("watch", 18)} <span><strong>Saatler:</strong> ${ns.esc(contact.body_content?.working_hours || "-")}</span></div>
            </div>
            <div style="margin-top:26px;">
              <button class="btn btn-primary btn-lg" style="width:100%;" onclick="TeknoApp.openAuthModal('register')">Ücretsiz Bayi Başvurusu Yap</button>
            </div>
          </div>
        </div>
      </section>

      <footer class="pub-footer">
        <div class="container">
          <div class="footer-grid">
            <div>
              <img src="/assets/logo.svg" alt="TeknoTedarik" style="height:36px;margin-bottom:12px;" />
              <p style="font-size:13.5px;margin:0;line-height:1.65;">Elektronik Ürünlerde Güvenilir Toptan Tedarikçiniz. TeknoTedarik, kendi deposundan perakende mağazalara doğrudan toptan tedarik sağlar.</p>
            </div>
            <div>
              <strong style="color:#fff;display:block;margin-bottom:12px;">Hızlı Erişim</strong>
              <div style="display:flex;flex-direction:column;gap:8px;font-size:13.5px;">
                <a href="#" onclick="TeknoApp.scrollToPublic('catalog-section');return false;">Ürün Kataloğu</a>
                <a href="#" onclick="TeknoApp.scrollToPublic('categories-section');return false;">Kategoriler</a>
                <a href="#" onclick="TeknoApp.openAuthModal('register');return false;">Bayi Başvurusu</a>
              </div>
            </div>
            <div>
              <strong style="color:#fff;display:block;margin-bottom:12px;">Yasal &amp; Politikalar</strong>
              <div style="display:flex;flex-direction:column;gap:8px;font-size:13.5px;">
                <a href="#" onclick="TeknoApp.showCmsLegal('legal_terms');return false;">Kullanım Koşulları</a>
                <a href="#" onclick="TeknoApp.showCmsLegal('legal_privacy');return false;">Gizlilik ve KVKK</a>
              </div>
            </div>
            <div>
              <strong style="color:#fff;display:block;margin-bottom:12px;">İletişim</strong>
              <div style="font-size:13.5px;line-height:1.7;">${ns.esc(contact.body_content?.phone || "")}<br/>${ns.esc(contact.body_content?.email || "")}</div>
            </div>
          </div>
          <div class="footer-bottom">
            <span>© 2026 TeknoTedarik Elektronik Toptan Ticaret. Tüm hakları saklıdır.</span>
            <a class="admin-discreet-link" onclick="TeknoApp.openAuthModal('admin_login');return false;">Yönetici Girişi</a>
          </div>
        </div>
      </footer>
    `;
  };

  ns.scrollToPublic = function (id) {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: "smooth" });
  };

  ns.filterCategory = function (cid) {
    ns.state.selectedCategory = cid;
    ns.render();
    setTimeout(() => ns.scrollToPublic("catalog-section"), 40);
  };

  ns.onPublicSearch = function (val) {
    ns.state.searchQuery = val;
    ns.render();
  };

  ns.showCmsLegal = function (key) {
    const sec = ns.state.cms[key] || {};
    ns.openModal(sec.title || "Bilgilendirme", `<p style="color:#334155;line-height:1.7;">${ns.esc(sec.body_content?.text || "")}</p>`);
  };

  ns.showProductDetailModal = function (productId) {
    const p = ns.state.products.find((x) => x.id === productId);
    if (!p) return;
    const varSelect =
      p.variants && p.variants.length
        ? `<div class="field"><label>Varyasyon Seçimi</label>
             <select id="modal-var-id" class="select">
               ${p.variants
                 .map((v) => {
                   const lbl = [v.color, v.size, v.model, v.connector_type, v.capacity].filter(Boolean).join(" / ") || v.sku_suffix;
                   return `<option value="${v.id}">${ns.esc(lbl)}</option>`;
                 })
                 .join("")}
             </select>
           </div>`
        : `<input type="hidden" id="modal-var-id" value="" />`;

    ns.openModal(
      p.name,
      `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:20px;">
        <div class="product-media" style="border-radius:16px;">${ns.productArtwork(p)}</div>
        <div>
          <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px;">
            <span class="badge badge-blue">${ns.esc(p.brand)}</span>
            <span class="sku-tag">${ns.esc(p.sku)}</span>
          </div>
          <p style="font-size:13.5px;color:#475569;margin:8px 0 14px;">${ns.esc(p.description)}</p>
          <div style="font-family:var(--font-display);font-size:26px;font-weight:800;color:#0A1128;margin-bottom:8px;">${ns.formatTRY(p.wholesale_price)}</div>
          <p style="font-size:12.5px;color:#64748b;margin:0 0 14px;">Min: ${p.min_order_qty} • Maks: ${p.max_order_qty} • Stok: <strong>${p.available_stock} Adet</strong></p>
          ${varSelect}
          <div class="field"><label>Sipariş Adedi</label><input id="modal-prod-qty" type="number" class="input" value="${p.min_order_qty}" min="${p.min_order_qty}" max="${p.max_order_qty}" /></div>
          <button class="btn btn-primary" style="width:100%;" ${p.available_stock <= 0 ? "disabled" : ""} onclick="TeknoApp.addToCart('${p.id}', document.getElementById('modal-prod-qty').value, document.getElementById('modal-var-id').value); TeknoApp.closeModal();">${ns.icon("cart", 16)} Sepete Ekle</button>
        </div>
      </div>`
    );
  };

  ns.openPublicCartModal = function () {
    const cart = ns.state.cart;
    if (!cart.length) {
      ns.openDrawer(
        "Sepetim (0)",
        `<div style="text-align:center;padding:48px 16px;color:#64748b;">
           <div style="margin-bottom:12px;">${ns.icon("cart", 40)}</div>
           <p>Sepetinizde henüz ürün bulunmuyor.</p>
           <button class="btn btn-primary btn-sm" onclick="TeknoApp.closeDrawer();TeknoApp.scrollToPublic('catalog-section');">Kataloğu Keşfet</button>
         </div>`
      );
      return;
    }
    const total = cart.reduce((acc, c) => acc + Number(c.wholesale_price) * Number(c.quantity), 0);
    const itemsHtml = cart
      .map(
        (c, idx) => `
      <div style="padding:14px;border:1px solid #e2e8f0;border-radius:14px;margin-bottom:12px;">
        <div style="display:flex;justify-content:space-between;gap:10px;align-items:flex-start;">
          <div>
            <strong style="font-size:14px;color:#0A1128;">${ns.esc(c.name)}</strong>
            <div style="margin-top:3px;"><span class="sku-tag">${ns.esc(c.sku)}</span></div>
          </div>
          <button class="btn btn-ghost btn-sm" style="color:#dc2626;" onclick="TeknoApp.removeCartItem(${idx});TeknoApp.openPublicCartModal();">Sil</button>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:12px;">
          <div style="display:flex;align-items:center;gap:8px;">
            <input type="number" class="input" style="width:82px;padding:6px 10px;" min="${c.min_order_qty}" max="${c.max_order_qty}" value="${c.quantity}" onchange="TeknoApp.updateCartQty(${idx}, this.value);TeknoApp.openPublicCartModal();" />
            <span style="font-size:12px;color:#64748b;">× ${ns.formatTRY(c.wholesale_price)}</span>
          </div>
          <strong style="color:#0052CC;">${ns.formatTRY(Number(c.wholesale_price) * Number(c.quantity))}</strong>
        </div>
      </div>`
      )
      .join("");

    const actionBtn = ns.state.user
      ? ns.state.user.is_staff
        ? `<span class="badge badge-amber">Personel hesapları sipariş veremez.</span>`
        : ns.state.user.business?.status === "approved"
        ? `<button class="btn btn-success btn-lg" style="width:100%;" onclick="TeknoApp.closeDrawer(); TeknoApp.goToCustomer('cart');">Bayi Panelinde Siparişi Onayla →</button>`
        : `<span class="badge badge-amber">Hesabınız onay bekliyor. Onay sonrası sipariş verebilirsiniz.</span>`
      : `<button class="btn btn-primary btn-lg" style="width:100%;" onclick="TeknoApp.closeDrawer(); TeknoApp.openAuthModal('login')">Sipariş Vermek İçin Giriş Yapın</button>`;

    ns.openDrawer(
      `Sepetim (${cart.reduce((a, b) => a + Number(b.quantity), 0)} Adet)`,
      itemsHtml,
      `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
         <span style="font-size:14px;color:#475569;">Genel Toplam</span>
         <strong style="font-family:var(--font-display);font-size:22px;color:#0A1128;">${ns.formatTRY(total)}</strong>
       </div>
       ${actionBtn}`
    );
  };

  ns.openAuthModal = function (mode = "login") {
    if (mode === "admin_login" && ns.state.needsAdminSetup) {
      ns.openModal(
        "İlk Süper Yönetici Kurulumu (Ücretsiz & Güvenli)",
        `
        <p style="font-size:13.5px;color:#475569;margin-top:0;">Sistemde henüz yönetici hesabı tanımlı değildir. Terminal ekranında veya <code>data/.admin_setup_token</code> dosyasında yer alan güvenlik kodunu girerek kendi Süper Yönetici hesabınızı oluşturun.</p>
        <form onsubmit="TeknoApp.handleAdminSetupSubmit(event)">
          <div class="field"><label>Kurulum Güvenlik Kodu (Setup Token)</label><input name="setup_token" class="input" required /></div>
          <div class="form-grid">
            <div class="field"><label>Ad</label><input name="first_name" class="input" required /></div>
            <div class="field"><label>Soyad</label><input name="last_name" class="input" required /></div>
          </div>
          <div class="field"><label>Yönetici E-posta</label><input name="email" type="email" class="input" required /></div>
          <div class="field"><label>Güçlü Şifre (En az 8 karakter)</label><input name="password" type="password" minlength="8" class="input" required /></div>
          <button class="btn btn-navy btn-lg" style="width:100%;" type="submit">Süper Yönetici Hesabını Oluştur</button>
        </form>`
      );
      return;
    }

    if (mode === "admin_login") {
      ns.openModal(
        "Yetkili Personel / Yönetici Girişi",
        `
        <p style="font-size:13px;color:#64748b;margin-top:0;">Bu alan yalnızca yetkili TeknoTedarik personeli içindir. Kamuya açık yönetici kaydı bulunmaz.</p>
        <form onsubmit="TeknoApp.handleLoginSubmit(event, true)">
          <div class="field"><label>Kurumsal E-posta</label><input name="email" type="email" class="input" required /></div>
          <div class="field"><label>Şifre</label><input name="password" type="password" class="input" required /></div>
          <button class="btn btn-navy btn-lg" style="width:100%;" type="submit">Yönetim Paneline Giriş Yap</button>
        </form>`
      );
      return;
    }

    if (mode === "forgot") {
      ns.openModal(
        "Şifre Sıfırlama",
        `
        <form onsubmit="TeknoApp.handleForgotSubmit(event)">
          <div class="field"><label>Kayıtlı E-posta Adresiniz</label><input name="email" type="email" class="input" required /></div>
          <button class="btn btn-primary" style="width:100%;" type="submit">Sıfırlama Kodu Oluştur</button>
        </form>
        <hr style="margin:18px 0;border:none;border-top:1px solid #e2e8f0;" />
        <form onsubmit="TeknoApp.handleResetConfirmSubmit(event)">
          <div class="field"><label>E-posta</label><input name="email" type="email" class="input" required /></div>
          <div class="field"><label>Sıfırlama Kodu</label><input name="token" class="input" required /></div>
          <div class="field"><label>Yeni Şifre</label><input name="new_password" type="password" minlength="8" class="input" required /></div>
          <button class="btn btn-success" style="width:100%;" type="submit">Yeni Şifreyi Kaydet</button>
        </form>`
      );
      return;
    }

    if (mode === "register") {
      ns.openModal(
        "Bayi / Perakende Dükkân Başvurusu",
        `
        <form onsubmit="TeknoApp.handleRegisterSubmit(event)">
          <div class="form-grid">
            <div class="field"><label>Ad *</label><input name="first_name" class="input" required /></div>
            <div class="field"><label>Soyad *</label><input name="last_name" class="input" required /></div>
            <div class="field"><label>E-posta *</label><input name="email" type="email" class="input" required /></div>
            <div class="field"><label>Şifre (En az 8 karakter) *</label><input name="password" type="password" minlength="8" class="input" required /></div>
            <div class="field"><label>Telefon *</label><input name="phone" class="input" required placeholder="05XX XXX XX XX" /></div>
            <div class="field"><label>Dükkân / İşletme Adı *</label><input name="shop_name" class="input" required /></div>
            <div class="field"><label>İl *</label><input name="city" class="input" required /></div>
            <div class="field"><label>İlçe *</label><input name="district" class="input" required /></div>
          </div>
          <div class="field"><label>Dükkân Açık Adresi *</label><input name="shop_address" class="input" required /></div>
          <div class="form-grid">
            <div class="field"><label>Vergi Dairesi (Opsiyonel)</label><input name="tax_office" class="input" /></div>
            <div class="field"><label>Vergi Numarası (Opsiyonel)</label><input name="tax_number" class="input" /></div>
          </div>
          <div class="field"><label>İşletme Açıklaması (Opsiyonel)</label><textarea name="business_description" class="textarea"></textarea></div>
          <button class="btn btn-primary btn-lg" style="width:100%;" type="submit">Bayi Başvurusunu Gönder</button>
        </form>`
      );
      return;
    }

    ns.openModal(
      "Bayi Girişi",
      `
      <form onsubmit="TeknoApp.handleLoginSubmit(event, false)">
        <div class="field"><label>E-posta</label><input name="email" type="email" class="input" required /></div>
        <div class="field"><label>Şifre</label><input name="password" type="password" class="input" required /></div>
        <button class="btn btn-primary btn-lg" style="width:100%;" type="submit">Giriş Yap</button>
      </form>
      <div style="display:flex;justify-content:space-between;margin-top:14px;font-size:13px;">
        <a href="#" style="color:#0066FF;" onclick="TeknoApp.openAuthModal('forgot');return false;">Şifremi Unuttum</a>
        <a href="#" style="color:#0066FF;" onclick="TeknoApp.openAuthModal('register');return false;">Yeni Bayi Başvurusu</a>
      </div>`
    );
  };
})(window.TeknoApp);
