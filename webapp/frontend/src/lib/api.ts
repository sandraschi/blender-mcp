/** Backend origin for production builds. Dev goes through the Vite proxy instead.
 * The native (Tauri) build sets VITE_API_BASE to its own operator port. */
export const PROD_API_BASE: string = import.meta.env.VITE_API_BASE || "http://127.0.0.1:10849";

export const API_BASE = import.meta.env.DEV ? "" : PROD_API_BASE;
