import { cookies } from "next/headers";

import { UX_FLAG_COOKIE, UX_FLAG_OFF, UX_FLAG_ON } from "@/lib/nav/uxFlag";

/** Turns the new design on or off for this browser (specs/026 contracts). Sets one cookie; changes no data. */
export async function POST(request: Request) {
  const body = (await request.json().catch(() => null)) as { on?: unknown } | null;
  if (!body || typeof body.on !== "boolean") return new Response(null, { status: 400 });
  const jar = await cookies();
  // The new design is the default, so going back to the old one has to be remembered with a cookie of its own.
  jar.set(UX_FLAG_COOKIE, body.on ? UX_FLAG_ON : UX_FLAG_OFF, {
    path: "/",
    sameSite: "lax",
    maxAge: 60 * 60 * 24 * 365,
  });
  return new Response(null, { status: 204 });
}
