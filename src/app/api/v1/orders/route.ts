import { NextRequest, NextResponse } from "next/server";
import { requireServerAuth } from "@/services/auth.service";
import { OrderService } from "@/services/order.service";

export async function POST(req: NextRequest) {
  try {
    const ctx = await requireServerAuth();
    if (ctx.isStaff || !ctx.businessId || ctx.businessStatus !== "approved") {
      return NextResponse.json(
        { error: "Sipariş vermek için onaylı bayi hesabına sahip olmalısınız." },
        { status: 403 }
      );
    }
    const body = await req.json();
    const result = await OrderService.submitOrder(ctx.businessId, body);
    return NextResponse.json(result, { status: 201 });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Sipariş oluşturulamadı.";
    const status = msg === "UNAUTHORIZED" ? 401 : 400;
    return NextResponse.json({ error: msg }, { status });
  }
}
