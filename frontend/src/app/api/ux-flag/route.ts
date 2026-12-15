import { cookies } from "next/headers";

import { UX_FLAG_COOKIE, UX_FLAG_ON } from "@/lib/nav/uxFlag";

/** Turns the new design on or off for this browser (specs/026 contracts). Sets one cookie; changes no data. */
export async function POST(request: Request) {
  const body = (await request.json().catch(() => null)) as { on?: unknown } | null;
  if (!body || typeof body.on !== "boolean") return new Response(null, { status: 400 });
  const jar = await cookies();
  if (body.on) {
    jar.set(UX_FLAG_COOKIE, UX_FLAG_ON, { path: "/", sameSite: "lax", maxAge: 60 * 60 * 24 * 365 });
  } else {
    jar.delete(UX_FLAG_COOKIE);
  }
  return new Response(null, { status: 204 });
}
