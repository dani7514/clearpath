/** The signed-in session token, kept on this device. The API is on another site, so it is sent as a header. */

const KEY = "clearpath.session";
const CHANGED = "clearpath:session";

export function getToken(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(KEY, token);
    else localStorage.removeItem(KEY);
  } catch {
    // private mode: signed in until the page is closed
  }
  window.dispatchEvent(new Event(CHANGED));
}

export function onTokenChange(callback: () => void): () => void {
  window.addEventListener(CHANGED, callback);
  window.addEventListener("storage", callback); // signed in or out in another tab
  return () => {
    window.removeEventListener(CHANGED, callback);
    window.removeEventListener("storage", callback);
  };
}

/** The request options with the session token added, when signed in. */
export function withAuth(init: RequestInit = {}): RequestInit {
  const token = typeof window === "undefined" ? null : getToken();
  if (!token) return init;
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  return { ...init, headers };
}
