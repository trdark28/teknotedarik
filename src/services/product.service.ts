import { createSupabaseAdminClient } from "@/lib/supabase/server";
import { calculateUnitProfit, toMoney } from "@/lib/decimal";
import type { AdminProductDTO, PublicProductDTO } from "@/types/database.types";

export class ProductService {
  /**
   * Public and Customer-safe catalog query.
   * Reads from public_catalog_products view which strictly excludes purchase_cost.
   */
  static async listPublicProducts(params: {
    search?: string;
    categoryId?: string;
    page?: number;
    pageSize?: number;
  }): Promise<{ items: PublicProductDTO[]; total: number }> {
    const adminDb = createSupabaseAdminClient();
    const page = Math.max(1, params.page || 1);
    const pageSize = Math.min(100, Math.max(1, params.pageSize || 24));
    const from = (page - 1) * pageSize;
    const to = from + pageSize - 1;

    let query = adminDb
      .from("public_catalog_products")
      .select(
        "id, category_id, name, slug, sku, barcode, brand, description, main_image_url, wholesale_price, currency, min_order_qty, max_order_qty, low_stock_threshold, available_stock, is_featured, status",
        { count: "exact" }
      );

    if (params.categoryId) {
      query = query.eq("category_id", params.categoryId);
    }
    if (params.search) {
      const q = params.search.trim();
      query = query.or(`name.ilike.%${q}%,sku.ilike.%${q}%,brand.ilike.%${q}%`);
    }

    const { data, count, error } = await query
      .order("is_featured", { ascending: false })
      .order("created_at", { ascending: false })
      .range(from, to);

    if (error) throw new Error(error.message);
    return {
      items: (data || []) as PublicProductDTO[],
      total: count || 0,
    };
  }

  /**
   * Admin-only catalog listing with purchase costs and Decimal profit margins.
   */
  static async listAdminProducts(includeCosts: boolean): Promise<AdminProductDTO[]> {
    const adminDb = createSupabaseAdminClient();
    const { data, error } = await adminDb
      .from("products")
      .select("*, inventory(available_stock, weighted_avg_cost)")
      .order("created_at", { ascending: false });

    if (error) throw new Error(error.message);

    return (data || []).map((row) => {
      const invArr = Array.isArray(row.inventory) ? row.inventory : [];
      const avail = invArr.reduce((acc, i) => acc + Number(i.available_stock || 0), 0);
      const cost = includeCosts ? toMoney(row.purchase_cost) : toMoney(0);
      const price = toMoney(row.wholesale_price);
      const { unitProfit, marginPct } = calculateUnitProfit(price, cost);
      return {
        id: row.id,
        category_id: row.category_id,
        name: row.name,
        slug: row.slug,
        sku: row.sku,
        barcode: row.barcode,
        brand: row.brand,
        description: row.description,
        main_image_url: row.main_image_url,
        wholesale_price: price.toFixed(2),
        currency: "TRY",
        min_order_qty: row.min_order_qty,
        max_order_qty: row.max_order_qty,
        low_stock_threshold: row.low_stock_threshold,
        available_stock: avail,
        is_featured: row.is_featured,
        status: row.status,
        purchase_cost: includeCosts ? cost.toFixed(2) : "0.00",
        unit_gross_profit: includeCosts ? unitProfit.toFixed(2) : "0.00",
        profit_margin_pct: includeCosts ? marginPct.toFixed(2) : "0.00",
        weighted_avg_cost: includeCosts ? cost.toFixed(2) : "0.00",
        inventory_purchase_value: includeCosts ? cost.times(avail).toFixed(2) : "0.00",
      };
    });
  }
}
