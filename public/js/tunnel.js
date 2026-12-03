import { esc, showToast } from './config.js';
import { authHeaders } from './token.js';

const STORAGE = 'familyTunnelConfig';
const statusEl = document.getElementById('tunnelStatus');
const configEl = document.getElementById('tunnelConfig');
const pickerEl = document.getElementById('tunnelPicker');
const listEl = document.getElementById('tunnelList');
const createForm = document.getElementById('tunnelCreate');
const pending = new Set();
let currentConfig = '';

function runningLabel(running) {
  if (running === true) return '本机在听';
  if (running === false) return '本机未听';
  return '本机状态未知';
}

async function readJson(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data.detail || data.error || response.statusText;
    throw new Error(typeof detail === 'string' ? detail : '操作失败');
  }
  return data;
}

const authGate = document.getElementById('tunnelAuthGate');
const tunnelBody = document.getElementById('tunnelBody');
const tunnelServices = document.getElementById('tunnelServices');

function setAuthGate(visible) {
  authGate?.classList.toggle('hidden', !visible);
  authGate?.setAttribute('aria-hidden', visible ? 'false' : 'true');
  tunnelBody?.classList.toggle('hidden', visible);
  tunnelServices?.classList.toggle('hidden', visible);
}

async function ensureAuth() {
  const response = await fetch('/api/v1/portal/auth-status', {
    headers: authHeaders(),
    cache: 'no-store',
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok || !body.ok || body.needsPassword) {
    setAuthGate(true);
    statusEl.textContent = '需要管理员密码';
    if (configEl) configEl.textContent = '';
    return false;
  }
  setAuthGate(false);
  return true;
}

async function load(configPath, allowFallback = true) {
  const selected = configPath || sessionStorage.getItem(STORAGE) || '';
  const query = selected ? `?config=${encodeURIComponent(selected)}` : '';
  try {
    const data = await readJson(await fetch(`/api/v1/tunnel/services${query}`, {
      headers: authHeaders(),
      cache: 'no-store',
    }));
    const tunnels = data.data.tunnels || [];
    if (!data.data.configPath && tunnels.length && allowFallback) {
      return load(tunnels[0].configPath, false);
    }
    if (data.data.configPath) sessionStorage.setItem(STORAGE, data.data.configPath);
    render(data.data);
  } catch (err) {
    if (selected && allowFallback) {
      sessionStorage.removeItem(STORAGE);
      return load('', false);
    }
    throw err;
  }
}

function render(data) {
  const tunnels = data.tunnels || [];
  currentConfig = data.configPath || '';
  const selected = tunnels.find((item) => item.configPath === currentConfig);
  const state = data.connectorRunning ? '运行中' : '未连接';
  statusEl.textContent = currentConfig
    ? `${data.tunnelName || '未命名隧道'} · ${state}`
    : '还没有选中的隧道';
  if (configEl) configEl.textContent = selected ? selected.fileName : '';
  renderPicker(tunnels);
  if (!tunnels.length || !currentConfig) {
    listEl.innerHTML = '<p class="muted">先新建一条隧道，再为已安装服务填写域名。</p>';
    return;
  }
  if (!data.services.length) {
    listEl.innerHTML = '<p class="muted">还没有已安装的服务。</p>';
    return;
  }
  listEl.innerHTML = data.services.map((item) => {
    const busy = pending.has(item.productId);
    const disabled = busy || !item.port;
    const link = item.published && item.publicUrl
      ? `<a href="${esc(item.publicUrl)}" target="_blank" rel="noopener">${esc(item.publicUrl)}</a>`
      : '';
    return `
      <article class="tunnel-row" data-product="${esc(item.productId)}">
        <div class="tunnel-copy">
          <strong>${esc(item.title)}</strong>
          <p class="muted">${esc(runningLabel(item.running))} · 端口 ${esc(item.port ?? '—')} ${link}</p>
        </div>
        <input class="tunnel-host" type="text" value="${esc(item.hostname || '')}" placeholder="photo.mx1024.com" ${disabled ? 'disabled' : ''} />
        <label class="tunnel-switch">
          <input type="checkbox" ${item.published ? 'checked' : ''} ${disabled ? 'disabled' : ''} />
          <span>${item.published ? '已公布' : '未公布'}</span>
        </label>
      </article>`;
  }).join('');
}

function renderPicker(tunnels) {
  if (!tunnels.length) {
    pickerEl.innerHTML = '<p class="muted">还没有可配置的隧道。</p>';
    return;
  }
  pickerEl.innerHTML = tunnels.map((item) => `
    <label class="tunnel-choice">
      <input type="radio" name="tunnelChoice" value="${esc(item.configPath)}" ${item.configPath === currentConfig ? 'checked' : ''} />
      <span>
        <strong>${esc(item.name || '未命名')}</strong>
        <span class="muted">${esc(item.fileName)} · ${item.running ? '运行中' : '未连接'}</span>
      </span>
    </label>`).join('');
}

async function toggle(row, checkbox) {
  const productId = row.dataset.product;
  const hostname = row.querySelector('.tunnel-host').value.trim();
  const turningOn = checkbox.checked;
  pending.add(productId);
  checkbox.disabled = true;
  try {
    const response = await fetch(`/api/v1/tunnel/services/${encodeURIComponent(productId)}/${turningOn ? 'enable' : 'disable'}`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(turningOn
        ? { hostname, configPath: currentConfig }
        : { configPath: currentConfig }),
    });
    const data = await readJson(response);
    pending.delete(productId);
    if (data.dnsWarning) showToast(data.dnsWarning, 'err');
    else showToast(turningOn ? '已公布' : '已关闭公网转发');
    render(data.data);
  } catch (err) {
    pending.delete(productId);
    checkbox.checked = !turningOn;
    checkbox.disabled = false;
    showToast(err.message || '操作失败', 'err');
  }
}

pickerEl.addEventListener('change', (event) => {
  const input = event.target;
  if (!(input instanceof HTMLInputElement) || input.name !== 'tunnelChoice') return;
  sessionStorage.setItem(STORAGE, input.value);
  load(input.value).catch((err) => {
    statusEl.textContent = err.message || '读取失败';
  });
});

listEl.addEventListener('change', (event) => {
  const checkbox = event.target;
  if (!(checkbox instanceof HTMLInputElement) || checkbox.type !== 'checkbox') return;
  const row = checkbox.closest('.tunnel-row');
  if (row) toggle(row, checkbox);
});

createForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const input = document.getElementById('tunnelName');
  const name = input.value.trim();
  const button = createForm.querySelector('button');
  button.disabled = true;
  try {
    const response = await fetch('/api/v1/tunnel/tunnels', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ name }),
    });
    const data = await readJson(response);
    input.value = '';
    if (data.data.configPath) sessionStorage.setItem(STORAGE, data.data.configPath);
    if (data.startWarning) showToast(data.startWarning, 'err');
    else showToast('已新建隧道');
    render(data.data);
  } catch (err) {
    showToast(err.message || '创建失败', 'err');
  } finally {
    button.disabled = false;
  }
});

ensureAuth()
  .then((allowed) => {
    if (!allowed) return;
    return load();
  })
  .catch((err) => {
    if (String(err.message || '').includes('403') || String(err.message || '').includes('password')) {
      setAuthGate(true);
      statusEl.textContent = '需要管理员密码';
      return;
    }
    statusEl.textContent = err.message || '读取失败';
  });
