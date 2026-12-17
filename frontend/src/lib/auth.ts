/** Sign-in routing helpers (pure, so they can be tested without a browser or a server). */

export const SIGN_IN_PATH = "/sign-in";

/** Paths a signed-out visitor may open: the sign-in page and Django's own sign-in steps. */
// "/s/" is the password-protected share page: the password, not a sign-in, is its gate (F11).
// "/admin/" is Django's own admin (development only), which has its own sign-in; "/static/" is
// its public stylesheets and scripts. "/fonts/" lets the sign-in page use the app's own fonts.
const OPEN_PREFIXES = [SIGN_IN_PATH, "/api/", "/_next/", "/s/", "/admin/", "/static/", "/fonts/"];

export function needsSignIn(pathname: string, hasSession: boolean): boolean {
  if (hasSession) return false;
  if (pathname === "/favicon.ico") return false;
  return !OPEN_PREFIXES.some((prefix) => pathname === prefix || pathname.startsWith(prefix));
}

/** Only follow `next` to a page on this site: a path starting with one "/" (never "//host"). */
export function safeNext(next: string | null | undefined): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return "/";
  return next.startsWith(SIGN_IN_PATH) ? "/" : next;
}

export function signInUrl(from: string): string {
  const target = safeNext(from);
  return target === "/" ? SIGN_IN_PATH : `${SIGN_IN_PATH}?next=${encodeURIComponent(target)}`;
}
