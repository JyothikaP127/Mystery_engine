/**
 * Builds API URLs from VITE_API_BASE_URL.
 *
 * Empty (the default) means "same origin": in development the Vite dev server
 * proxies /api to FastAPI. In production it is set to the API's origin.
 */
export function apiUrl(path: string, baseUrl: string = import.meta.env.VITE_API_BASE_URL ?? ""): string {
  const base = baseUrl.trim().replace(/\/+$/, "");
  const suffix = path.startsWith("/") ? path : `/${path}`;
  return `${base}${suffix}`;
}
