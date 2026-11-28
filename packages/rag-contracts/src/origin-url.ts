/** Accept both an origin and the legacy `.../rag` value used in current .env files. */
export function toOriginBaseUrl(url: string): string {
  return url.replace(/\/rag\/?$/, "").replace(/\/$/, "");
}
