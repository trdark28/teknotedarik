import { createSupabaseAdminClient } from "@/lib/supabase/server";
import { OrderSubmitSchema } from "@/lib/validation/schemas";

export class OrderService {
  /**
   * Submits a B2B order atomically via Supabase PostgreSQL RPC `submit_b2b_order`.
   * Rejects unapproved businesses and validates stock/quantities server-side.
   */
  static async submitOrder(businessId: string, payload: unknown) {
    const parsed = OrderSubmitSchema.parse(payload);
    const adminDb = createSupabaseAdminClient();

    let warehouseId = parsed.warehouse_id;
    if (!warehouseId) {
      const { data: wh, error: whErr } = await adminDb
        .from("warehouses")
        .select("id")
        .eq("is_default", true)
        .single();
      if (whErr || !wh) throw new Error("Varsayılan depo bulunamadı.");
      warehouseId = wh.id;
    }

    const { data: orderId, error } = await adminDb.rpc("submit_b2b_order", {
      p_business_id: businessId,
      p_warehouse_id: warehouseId,
      p_items: parsed.items,
      p_customer_note: parsed.customer_note,
    });

    if (error) throw new Error(error.message);
    return { orderId };
  }
}
