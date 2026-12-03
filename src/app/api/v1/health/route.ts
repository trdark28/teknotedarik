import { NextResponse } from "next/server";

export async function GET() {
  return NextResponse.json({
    status: "ok",
    service: "teknotedarik-nextjs-api",
    timezone: "Europe/Istanbul",
    currency: "TRY",
  });
}
