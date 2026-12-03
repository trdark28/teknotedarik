/* Admin Private Accounting, Purchasing, Expenses, Payments, Profit Calculator & Reports UI */
(function (ns) {
  ns.renderAdminFinanceTab = function (tab) {
    const s = ns.state;
    const d = s.adminData;

    if (tab === "accounting") {
      const acc = d.accounting || { kpis: {}, ledger: [], date_range: { preset: "this_month" } };
      const k = acc.kpis || {};
      const notes = d.profitNotes || [];
      return `
        <div class="card" style="margin-bottom:18px;">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
            <div>
              <h3 style="margin:0;">Muhasebe ve Finans Merkezi (Gizli)</h3>
              <small style="color:#64748b;">Dönem: ${ns.formatDateTR(acc.date_range?.start_date)} – ${ns.formatDateTR(acc.date_range?.end_date)}</small>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
              <select class="select" style="width:auto;" onchange="TeknoApp.loadAccountingPreset(this.value)">
                ${[
                  ["today", "Bugün"],
                  ["yesterday", "Dün"],
                  ["this_week", "Bu Hafta"],
                  ["this_month", "Bu Ay"],
                  ["last_month", "Geçen Ay"],
                  ["this_year", "Bu Yıl"],
                  ["all", "Tüm Zamanlar"],
                ]
                  .map(([v, lbl]) => `<option value="${v}" ${acc.date_range?.preset === v ? "selected" : ""}>${lbl}</option>`)
                  .join("")}
              </select>
              <input id="acc-start" type="date" class="input" style="width:auto;" value="${ns.esc(acc.date_range?.start_date || "")}" />
              <input id="acc-end" type="date" class="input" style="width:auto;" value="${ns.esc(acc.date_range?.end_date || "")}" />
              <button class="btn btn-primary btn-sm" onclick="TeknoApp.loadAccountingCustom()">Filtrele</button>
              <a class="btn btn-outline btn-sm" href="/api/v1/admin/export/financial?format=csv">CSV İndir</a>
              <a class="btn btn-outline btn-sm" href="/api/v1/admin/export/financial?format=excel">Excel İndir</a>
            </div>
          </div>
        </div>

        <div class="kpi-grid">
          <div class="kpi-card"><div class="kpi-label">Teslim Edilen Satışlar</div><div class="kpi-value blue">${ns.formatTRY(k.total_delivered_sales)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Satılan Malın Maliyeti</div><div class="kpi-value">${ns.formatTRY(k.total_purchase_costs)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Brüt Kâr (%${ns.esc(k.gross_margin_pct || "0")})</div><div class="kpi-value green">${ns.formatTRY(k.gross_profit)}</div></div>
          <div class="kpi-card"><div class="kpi-label">İşletme Giderleri</div><div class="kpi-value red">${ns.formatTRY(k.operating_expenses)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Net Kâr</div><div class="kpi-value ${Number(k.net_profit || 0) >= 0 ? "green" : "red"}">${ns.formatTRY(k.net_profit)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Tahsil Edilen Ödemeler</div><div class="kpi-value green">${ns.formatTRY(k.total_collected_payments)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Bekleyen Müşteri Bakiyesi</div><div class="kpi-value red">${ns.formatTRY(k.outstanding_customer_balances)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Stok Alış Değeri</div><div class="kpi-value">${ns.formatTRY(k.inventory_purchase_value)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Potansiyel Stok Satış Değeri</div><div class="kpi-value blue">${ns.formatTRY(k.potential_inventory_sales_value)}</div></div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:20px;margin-bottom:20px;">
          <div class="card">
            <h3 style="margin-top:0;">Anlık Kâr Hesaplayıcı (Simülasyon)</h3>
            <p style="font-size:12.5px;color:#64748b;margin-top:0;">Bu araç yalnızca hesaplama yapar ve not olarak kaydedebilir; gerçek satış kaydı oluşturmaz.</p>
            <div class="form-grid">
              <div class="field"><label>Alış Fiyatı (₺)</label><input id="pc-buy" type="number" step="0.01" class="input" value="100" oninput="TeknoApp.recalcProfitBox()" /></div>
              <div class="field"><label>Satış Fiyatı (₺)</label><input id="pc-sell" type="number" step="0.01" class="input" value="160" oninput="TeknoApp.recalcProfitBox()" /></div>
              <div class="field"><label>Adet</label><input id="pc-qty" type="number" min="1" class="input" value="50" oninput="TeknoApp.recalcProfitBox()" /></div>
              <div class="field"><label>Ek Masraf (₺)</label><input id="pc-extra" type="number" step="0.01" class="input" value="250" oninput="TeknoApp.recalcProfitBox()" /></div>
            </div>
            <div id="pc-output" style="background:#f8fafc;padding:14px;border-radius:10px;border:1px solid #e2e8f0;font-size:13.5px;margin-bottom:12px;"></div>
            <div style="display:flex;gap:8px;">
              <input id="pc-title" class="input" placeholder="Hesaplama başlığı..." />
              <button class="btn btn-navy btn-sm" onclick="TeknoApp.saveProfitNote()">Not Olarak Kaydet</button>
            </div>
          </div>

          <div class="card">
            <h3 style="margin-top:0;">Kayıtlı Kâr Hesaplama Notları</h3>
            <div class="table-wrap" style="max-height:320px;overflow-y:auto;">
              <table>
                <thead><tr><th>Başlık</th><th>Adet</th><th>Ciro</th><th>Net Kâr</th><th>Marj</th></tr></thead>
                <tbody>
                  ${notes.length ? notes.map((n) => `<tr><td><strong>${ns.esc(n.title)}</strong><br/><small>${ns.formatDateTR(n.created_at)}</small></td><td>${n.quantity}</td><td>${ns.formatTRY(n.total_revenue)}</td><td style="color:#059669;font-weight:700;">${ns.formatTRY(n.net_profit)}</td><td>%${ns.esc(n.profit_margin_pct)}</td></tr>`).join("") : `<tr><td colspan="5">Kayıtlı hesaplama notu yok.</td></tr>`}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div class="card">
          <h3 style="margin-top:0;">Muhasebe Defter Kayıtları</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Tarih</th><th>Tip</th><th>Yön</th><th>Tutar</th><th>Dükkân</th><th>Açıklama</th></tr></thead>
              <tbody>
                ${(acc.ledger || [])
                  .map(
                    (l) => `<tr>
                      <td>${ns.formatDateTR(l.transaction_date)}</td>
                      <td><span class="badge badge-gray">${ns.esc(l.transaction_type)}</span></td>
                      <td>${l.direction === "credit" ? '<span class="badge badge-green">Alacak (+)</span>' : '<span class="badge badge-red">Borç (-)</span>'}</td>
                      <td><strong>${ns.formatTRY(l.amount)}</strong></td>
                      <td>${ns.esc(l.shop_name || "-")}</td>
                      <td>${ns.esc(l.description)}</td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    if (tab === "purchasing") {
      const suppliers = d.suppliers || [];
      const purchases = d.purchases || [];
      return `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <h2 style="margin:0;">Ürün Alımları ve Özel Tedarikçi Kayıtları (Gizli)</h2>
          <div style="display:flex;gap:8px;">
            <button class="btn btn-outline" onclick="TeknoApp.openNewSupplierModal()">+ Yeni Tedarikçi</button>
            <button class="btn btn-primary" onclick="TeknoApp.openNewPurchaseModal()">+ Yeni Ürün Alımı Kaydet</button>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:20px;margin-bottom:20px;">
          <div class="card">
            <h3 style="margin-top:0;">Kayıtlı Dış Tedarikçiler (Özel)</h3>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Tedarikçi</th><th>Yetkili / Tel</th><th>Alım Sayısı</th><th>Toplam Tutar</th></tr></thead>
                <tbody>
                  ${suppliers.map((sp) => `<tr><td><strong>${ns.esc(sp.supplier_name)}</strong></td><td>${ns.esc(sp.contact_person)}<br/><small>${ns.esc(sp.phone)}</small></td><td>${sp.purchase_count}</td><td><strong>${ns.formatTRY(sp.total_purchased)}</strong></td></tr>`).join("") || `<tr><td colspan="4">Henüz tedarikçi eklenmedi.</td></tr>`}
                </tbody>
              </table>
            </div>
          </div>
          <div class="card">
            <h3 style="margin-top:0;">Son Alım Faturaları</h3>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Alım No</th><th>Tarih</th><th>Tedarikçi</th><th>Fatura Ref</th><th>Toplam</th><th>Ödeme</th></tr></thead>
                <tbody>
                  ${purchases.map((p) => `<tr><td><strong>${ns.esc(p.purchase_number)}</strong></td><td>${ns.formatDateTR(p.purchase_date)}</td><td>${ns.esc(p.supplier_name)}</td><td>${ns.esc(p.invoice_reference || "-")}</td><td><strong>${ns.formatTRY(p.total_cost)}</strong></td><td>${ns.statusBadge(p.payment_status)}</td></tr>`).join("") || `<tr><td colspan="6">Alım kaydı bulunmuyor.</td></tr>`}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
    }

    if (tab === "expenses") {
      const expenses = d.expenses || [];
      return `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <h2 style="margin:0;">İşletme Gider Yönetimi</h2>
          <button class="btn btn-primary" onclick="TeknoApp.openNewExpenseModal()">+ Yeni Gider Ekle</button>
        </div>
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead><tr><th>Tarih</th><th>Başlık</th><th>Kategori</th><th>Tutar</th><th>Açıklama</th><th>Kaydeden</th></tr></thead>
              <tbody>
                ${expenses.map((e) => `<tr><td>${ns.formatDateTR(e.expense_date)}</td><td><strong>${ns.esc(e.title)}</strong></td><td><span class="badge badge-amber">${ns.esc(e.category_name)}</span></td><td style="color:#dc2626;font-weight:700;">${ns.formatTRY(e.amount)}</td><td>${ns.esc(e.description)}</td><td>${ns.esc(e.created_by_name)}</td></tr>`).join("") || `<tr><td colspan="6">Henüz gider kaydı yok.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    if (tab === "payments") {
      const payments = d.payments || [];
      const methodMap = { cash: "Nakit", bank_transfer: "Banka Havalesi", other: "Diğer" };
      return `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <h2 style="margin:0;">Müşteri Ödemeleri ve Kısmi Tahsilatlar</h2>
          <button class="btn btn-success" onclick="TeknoApp.openNewPaymentModal()">+ Yeni Ödeme / Tahsilat Kaydet</button>
        </div>
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead><tr><th>Tarih</th><th>Dükkân</th><th>İlgili Sipariş</th><th>Yöntem</th><th>Tutar</th><th>Referans / Not</th><th>Kaydeden</th></tr></thead>
              <tbody>
                ${payments.map((p) => `<tr><td>${ns.formatDateTR(p.payment_date)}</td><td><strong>${ns.esc(p.shop_name)}</strong></td><td>${ns.esc(p.order_number)}</td><td><span class="badge badge-blue">${methodMap[p.payment_method] || p.payment_method}</span></td><td style="color:#059669;font-weight:700;">${ns.formatTRY(p.amount)}</td><td>${ns.esc(p.reference_no)} ${ns.esc(p.notes)}</td><td>${ns.esc(p.recorded_by_name)}</td></tr>`).join("") || `<tr><td colspan="7">Henüz ödeme kaydı yok.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    if (tab === "reports") {
      const r = d.reports || {};
      const monthly = r.monthly_sales || [];
      const maxRev = Math.max(1, ...monthly.map((m) => Number(m.revenue || 0)));
      const bars = monthly.length
        ? monthly
            .map((m) => {
              const pct = Math.max(4, Math.round((Number(m.revenue || 0) / maxRev) * 100));
              return `<div class="chart-col"><div style="font-size:11px;font-weight:700;">${ns.formatTRY(m.revenue)}</div><div class="chart-bar" style="height:${pct}%;"></div><div class="chart-label">${ns.esc(m.period)}</div></div>`;
            })
            .join("")
        : `<p style="color:#64748b;">Grafik için henüz teslim edilmiş satış verisi yok.</p>`;

      return `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <h2 style="margin:0;">İş Raporları ve Analiz Merkezi (15 Canlı Rapor)</h2>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <a class="btn btn-outline btn-sm" href="/api/v1/admin/export/orders?format=csv">Siparişler CSV</a>
            <a class="btn btn-outline btn-sm" href="/api/v1/admin/export/orders?format=excel">Siparişler Excel</a>
            <a class="btn btn-outline btn-sm" href="/api/v1/admin/export/inventory?format=excel">Stok Değerleme Excel</a>
            <button class="btn btn-navy btn-sm" onclick="window.print()">PDF / Yazdır</button>
          </div>
        </div>

        <div class="card" style="margin-bottom:20px;">
          <h3 style="margin-top:0;">Aylık Satış Geliri Grafiği</h3>
          <div class="chart-bars">${bars}</div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:20px;">
          <div class="card">
            <h3 style="margin-top:0;">En Çok Satan ve En Kârlı Ürünler</h3>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Ürün</th><th>Satış Adedi</th><th>Ciro</th><th>Brüt Kâr</th></tr></thead>
                <tbody>
                  ${(r.best_selling || []).map((x) => `<tr><td>${ns.esc(x.name)}<br/><small>${ns.esc(x.sku)}</small></td><td>${x.qty_sold}</td><td>${ns.formatTRY(x.revenue)}</td><td style="color:#059669;font-weight:700;">${ns.formatTRY(x.gross_profit)}</td></tr>`).join("")}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <h3 style="margin-top:0;">Müşteri Kârlılığı ve Açık Bakiyeler</h3>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Dükkân</th><th>Satış</th><th>Tahsilat</th><th>Kalan Bakiye</th><th>Kâr</th></tr></thead>
                <tbody>
                  ${(r.customer_profitability || []).map((c) => `<tr><td><strong>${ns.esc(c.shop_name)}</strong></td><td>${ns.formatTRY(c.delivered_sales)}</td><td>${ns.formatTRY(c.total_paid)}</td><td style="color:#dc2626;font-weight:700;">${ns.formatTRY(c.outstanding_balance)}</td><td style="color:#059669;">${ns.formatTRY(c.gross_profit)}</td></tr>`).join("") || `<tr><td colspan="5">Veri yok.</td></tr>`}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <h3 style="margin-top:0;">Gider Dağılım Raporu</h3>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Kategori</th><th>Adet</th><th>Toplam</th></tr></thead>
                <tbody>
                  ${(r.expenses_by_category || []).map((e) => `<tr><td>${ns.esc(e.category_name)}</td><td>${e.count}</td><td><strong>${ns.formatTRY(e.total_amount)}</strong></td></tr>`).join("") || `<tr><td colspan="3">Gider verisi yok.</td></tr>`}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <h3 style="margin-top:0;">Yavaş Hareket Eden Ürünler</h3>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Ürün</th><th>Mevcut Stok</th><th>Satılan</th></tr></thead>
                <tbody>
                  ${(r.slow_moving || []).slice(0, 8).map((x) => `<tr><td>${ns.esc(x.name)}</td><td>${x.current_stock}</td><td>${x.qty_sold}</td></tr>`).join("")}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
    }

    return "";
  };
})(window.TeknoApp);
