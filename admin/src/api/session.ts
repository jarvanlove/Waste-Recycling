const SESSION_KEY = "admin_session";
const EXPIRES_KEY = "admin_session_expires_at";

function store(): Storage | null {
  try {
    return typeof sessionStorage !== "undefined" ? sessionStorage : null;
  } catch {
    return null;
  }
}

export function getToken(): string {
  const s = store();
  if (!s) return "";
  const token = s.getItem(SESSION_KEY) || "";
  if (!token) return "";
  const exp = Number(s.getItem(EXPIRES_KEY) || "0");
  if (exp > 0 && Date.now() >= exp) {
    clearSession();
    return "";
  }
  return token;
}

export function setSession(token: string, expiresInSec: number): void {
  const s = store();
  if (!s) return;
  s.setItem(SESSION_KEY, token);
  if (expiresInSec > 0) s.setItem(EXPIRES_KEY, String(Date.now() + expiresInSec * 1000));
  else s.removeItem(EXPIRES_KEY);
}

export function clearSession(): void {
  const s = store();
  if (!s) return;
  s.removeItem(SESSION_KEY);
  s.removeItem(EXPIRES_KEY);
}
