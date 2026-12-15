/** The per-person switch for the new design (specs/026 US2). Off unless the cookie says `new`. */
export const UX_FLAG_COOKIE = "ts-ux";
export const UX_FLAG_ON = "new";

export function isUxFlagOn(cookieValue: string | undefined): boolean {
  return cookieValue === UX_FLAG_ON;
}
