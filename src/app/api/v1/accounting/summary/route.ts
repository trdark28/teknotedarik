import { NextRequest, NextResponse } from "next/server";
import { assertPermission, requireServerAuth } from "@/services/auth.service";
import { AccountingService } from "@/services/accounting.service";

export async function GET(req: NextRequest) {
  try {
    const ctx = await requireServerAuth();
    assertPermission(ctx, "accounting.view");

    const { searchParams } = new URL(req.url);
    const today = new Date().toISOString().slice(0, 10);
    const startDate = searchParams.get("start") || `${today.slice(0, 7)}-01`;
    const endDate = searchParams.get("end") || today;

    const summary = await AccountingService.getFinancialSummary(startDate, endDate);
    return NextResponse.json(summary);
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Yetkisiz erişim.";
    const status = msg === "UNAUTHORIZED" ? 401 : msg.startsWith("FORBIDDEN") ? 403 : 400;
    return NextResponse.json({ error: msg }, { status });
  }
}
