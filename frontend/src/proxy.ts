import { NextResponse, type NextRequest } from "next/server";

import { needsSignIn, signInUrl } from "@/lib/auth";

/**
 * Sends signed-out visitors to the sign-in page instead of a screen full of errors. It only checks
 * that a session cookie exists; Django still decides whether the session is valid (an expired one
 * is caught in lib/bff.ts).
 */
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (needsSignIn(pathname, request.cookies.has("sessionid"))) {
    return NextResponse.redirect(new URL(signInUrl(pathname + search), request.url));
  }
  return NextResponse.next();
}

export const config = { matcher: ["/((?!_next/static|_next/image).*)"] };
