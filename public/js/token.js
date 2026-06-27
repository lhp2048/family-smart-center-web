export const ADMIN_PASSWORD_KEY = 'portalAdminPassword';

export function getAdminPassword() {
  return sessionStorage.getItem(ADMIN_PASSWORD_KEY) || '';
}

export function setAdminPassword(password) {
  const value = String(password ?? '').trim();
  if (value) {
    sessionStorage.setItem(ADMIN_PASSWORD_KEY, value);
  } else {
    sessionStorage.removeItem(ADMIN_PASSWORD_KEY);
  }
}

/** 写操作与重启服务共用管理员密码（默认 admin，对应 PORTAL_ADMIN_PASSWORD） */
export function authHeaders(extra = {}) {
  const headers = { ...extra };
  headers['X-Portal-Admin-Password'] = getAdminPassword() || 'admin';
  return headers;
}

export const restartAuthHeaders = authHeaders;
