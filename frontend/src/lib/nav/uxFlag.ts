/** The per-person switch for the new design (specs/026 US2). On unless the cookie says `old`. */
export const UX_FLAG_COOKIE = "ts-ux";
export const UX_FLAG_ON = "new";
export const UX_FLAG_OFF = "old";

export function isUxFlagOn(cookieValue: string | undefined): boolean {
  return cookieValue !== UX_FLAG_OFF;
}
