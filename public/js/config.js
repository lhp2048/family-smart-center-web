import { authHeaders } from './token.js';

const CONFIG_API = '/api/portal-config';

export function resolveHost(url, hostname) {
  if (!url || typeof url !== 'string') return url;
  return url.replaceAll('{host}', hostname || window.location.hostname);
}

export async function fetchPortalConfig() {
  const res = await fetch(CONFIG_API, { cache: 'no-store' });
  const body = await res.json();
  if (!res.ok || !body.ok) {
    throw new Error(body.error || `加载配置失败 (${res.status})`);
  }
  return body.data;
}

export async function savePortalConfig(config) {
  const res = await fetch(CONFIG_API, {
    method: 'PUT',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(config),
  });
  const body = await res.json();
  if (!res.ok || !body.ok) {
    throw new Error(body.error || `保存失败 (${res.status})`);
  }
  return body.data;
}

export function expandConfigUrls(config) {
  const host = window.location.hostname;
  const clone = structuredClone(config);
  clone.products = (clone.products || []).map((product) => ({
    ...product,
    entries: (product.entries || [])
      .filter((entry) => entry.enabled !== false)
      .map((entry) => ({
        ...entry,
        url: resolveHost(entry.url, host),
      })),
  }));
  return clone;
}

export function showToast(message, type = 'ok') {
  let el = document.getElementById('portalToast');
  if (!el) {
    el = document.createElement('div');
    el.id = 'portalToast';
    el.className = 'toast';
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.className = `toast show ${type}`;
  clearTimeout(el._timer);
  el._timer = setTimeout(() => {
    el.classList.remove('show');
  }, 2800);
}

export function setActiveNav(page) {
  document.querySelectorAll('[data-nav]').forEach((link) => {
    link.classList.toggle('active', link.dataset.nav === page);
  });
}

export function esc(text) {
  return String(text ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}
