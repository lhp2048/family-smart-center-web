import { resolveHost, esc, showToast } from './config.js';
import { authHeaders } from './token.js';
import { initDeployPage, refreshDeployAuth } from './deploy.js';
import { initSettingsPage } from './settings.js';

const PANELS = ['overview', 'deploy', 'settings'];

let products = [];
let filter = 'all';
let selectedId = null;
let deployReady = false;
let settingsReady = false;

const listEl = document.getElementById('serviceList');
const drawerEl = document.getElementById('serviceDrawer');
const drawerBody = document.getElementById('drawerBody');
const drawerBackdrop = document.getElementById('drawerBackdrop');
const hostStatusEl = document.getElementById('hostStatus');

const HOST_POLL_MS = 5000;
let hostPollTimer = null;
let hostClockTimer = null;
let lastHostStatus = null;
let serviceStatCounts = { running: 0, stopped: 0, pending: 0 };

function currentHash() {
  const raw = (location.hash || '').replace(/^#/, '').split('?')[0];
  return PANELS.includes(raw) ? raw : 'overview';
}

export function showPanel(id, { updateHash = true } = {}) {
  const panel = PANELS.includes(id) ? id : 'overview';
  document.querySelectorAll('.console-panel').forEach((el) => {
    el.hidden = el.dataset.panel !== panel;
  });
  document.querySelectorAll('[data-nav-panel]').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.navPanel === panel);
  });
  if (updateHash && location.hash.replace(/^#/, '') !== panel) {
    history.replaceState(null, '', `#${panel}`);
  }
  if (panel === 'deploy') {
    ensureDeploy();
  }
  if (panel === 'settings') {
    ensureSettings();
  }
  if (panel === 'overview') {
    startHostPolling();
  } else {
    stopHostPolling();
  }
  if (panel !== 'overview') {
    closeMobileDrawer();
  }
}

async function ensureDeploy() {
  if (deployReady) {
    await refreshDeployAuth();
    return;
  }
  await initDeployPage();
  deployReady = true;
}

async function ensureSettings() {
  if (settingsReady) return;
  await initSettingsPage();
  settingsReady = true;
}

function statusKind(product) {
  if (product.source === 'pending' && product.running !== true) return 'pending';
  if (product.running === true) return 'running';
  if (product.source === 'pending') return 'pending';
  // 已安装但未在跑，或尚未探测到 running（兼容旧数据）
  if (product.installed || product.running === false || product.source === 'installed') {
    return 'stopped';
  }
  return 'other';
}

function primaryBadge(product) {
  const kind = statusKind(product);
  if (kind === 'running') return { cls: 'ok', text: '运行中' };
  if (kind === 'pending') return { cls: 'warn', text: '未安装' };
  if (kind === 'stopped') {
    if (product.running === false) return { cls: 'off', text: '未运行' };
    return { cls: 'ok', text: '已安装' };
  }
  if (product.installed) return { cls: 'ok', text: '已安装' };
  return { cls: 'warn', text: '目录异常' };
}

function iconClass(product) {
  const kind = statusKind(product);
  if (kind === 'running') return 'ok';
  if (kind === 'pending') return 'warn';
  return 'off';
}

function iconLabel(product) {
  const title = product.title || product.id || '?';
  const parts = title.replace(/Family\s*/i, '').trim().split(/\s+/);
  const raw = (parts[0] || title).slice(0, 4);
  return raw;
}

function productKey(product) {
  return product.installProductId || product.id;
}

function subLine(product) {
  const bits = [];
  if (product.subtitle) bits.push(product.subtitle);
  if (product.port) bits.push(`:${product.port}`);
  if (product.version) bits.push(`v${product.version}`);
  if (!bits.length && product.notInstalledHint) bits.push(product.notInstalledHint);
  return bits.join(' · ') || '—';
}

function matchesFilter(product) {
  if (filter === 'all') return true;
  if (filter === 'running') return product.running === true;
  if (filter === 'pending') return statusKind(product) === 'pending';
  return true;
}

function renderStats() {
  serviceStatCounts = {
    running: products.filter((p) => statusKind(p) === 'running').length,
    stopped: products.filter((p) => statusKind(p) === 'stopped').length,
    pending: products.filter((p) => statusKind(p) === 'pending').length,
  };
  const statsEl = document.getElementById('consoleStats');
  if (!statsEl) return;
  const { running, stopped, pending } = serviceStatCounts;
  statsEl.innerHTML = `
    <div class="console-stat"><b>${running}</b><span>运行中</span></div>
    <div class="console-stat"><b>${stopped}</b><span>未运行</span></div>
    <div class="console-stat"><b>${pending}</b><span>未安装</span></div>
  `;
}

function serviceStatsHtml() {
  const { running, stopped, pending } = serviceStatCounts;
  return `
    <div class="summary-services">
      <div class="summary-services-label">家庭服务</div>
      <div id="consoleStats" class="console-stats" aria-live="polite">
        <div class="console-stat"><b>${running}</b><span>运行中</span></div>
        <div class="console-stat"><b>${stopped}</b><span>未运行</span></div>
        <div class="console-stat"><b>${pending}</b><span>未安装</span></div>
      </div>
    </div>
  `;
}

function formatBytes(n) {
  if (n == null || Number.isNaN(n)) return '—';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let value = Number(n);
  let i = 0;
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024;
    i += 1;
  }
  const digits = value >= 100 || i === 0 ? 0 : value >= 10 ? 1 : 2;
  return `${value.toFixed(digits)} ${units[i]}`;
}

function formatUptime(sec) {
  const s = Math.max(0, Number(sec) || 0);
  const days = Math.floor(s / 86400);
  const hours = Math.floor((s % 86400) / 3600);
  const mins = Math.floor((s % 3600) / 60);
  if (days > 0) return `${days} 天 ${hours} 小时`;
  if (hours > 0) return `${hours} 小时 ${mins} 分`;
  if (mins > 0) return `${mins} 分钟`;
  return `${s} 秒`;
}

function formatLocalClock(iso) {
  try {
    const date = iso ? new Date(iso) : new Date();
    if (Number.isNaN(date.getTime())) return '—';
    return date.toLocaleString('zh-CN', {
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    });
  } catch {
    return '—';
  }
}

function meterTone(percent) {
  if (percent == null) return '';
  if (percent >= 90) return ' is-danger';
  if (percent >= 75) return ' is-warn';
  return '';
}

function renderMeter(label, percent, detail) {
  const pct = percent == null ? null : Math.max(0, Math.min(100, Number(percent)));
  const width = pct == null ? 0 : pct;
  const valueText = pct == null ? '—' : `${pct.toFixed(pct >= 10 ? 0 : 1)}%`;
  return `
    <div class="host-meter${meterTone(pct)}">
      <div class="host-meter-head">
        <span>${esc(label)}</span>
        <strong>${esc(valueText)}</strong>
      </div>
      <div class="host-meter-track" aria-hidden="true">
        <span style="width:${width}%"></span>
      </div>
      <p class="host-meter-detail">${esc(detail || '')}</p>
    </div>
  `;
}

function renderHostStatus(data) {
  if (!hostStatusEl) return;
  if (!data) {
    hostStatusEl.innerHTML = `
      <div class="host-status-loading muted">本机状态暂不可用</div>
      ${serviceStatsHtml()}
    `;
    return;
  }
  const cpu = data.cpu || {};
  const memory = data.memory || {};
  const disk = data.disk || {};
  const cpuDetail = cpu.load1 != null
    ? `负载 ${cpu.load1} / ${cpu.cores || '?'} 核`
    : `${cpu.cores || '—'} 核`;
  const memDetail = memory.usedBytes != null
    ? `${formatBytes(memory.usedBytes)} / ${formatBytes(memory.totalBytes)}`
    : '—';
  const diskDetail = disk.usedBytes != null
    ? `${formatBytes(disk.usedBytes)} / ${formatBytes(disk.totalBytes)} · ${disk.path || ''}`
    : '—';

  hostStatusEl.innerHTML = `
    <div class="host-status-top">
      <div>
        <div class="host-kicker">本机</div>
        <h2 class="host-title">${esc(data.hostname || '本机')}</h2>
        <p class="host-sub muted">${esc(data.system || data.platform || '—')}${data.arch ? ` · ${esc(data.arch)}` : ''}</p>
      </div>
      <div class="host-meta">
        <div><span>本机时间</span><strong id="hostLocalClock">${esc(formatLocalClock(data.localTime))}</strong></div>
        <div><span>门户运行</span><strong>${esc(formatUptime(data.portalUptimeSec))}</strong></div>
      </div>
    </div>
    <div class="host-meters">
      ${renderMeter('CPU', cpu.percent, cpuDetail)}
      ${renderMeter('内存', memory.percent, memDetail)}
      ${renderMeter('磁盘', disk.percent, diskDetail)}
    </div>
    ${serviceStatsHtml()}
  `;
}

async function loadHostStatus() {
  try {
    const res = await fetch('/api/v1/portal/host-status', { cache: 'no-store' });
    const body = await res.json();
    if (!res.ok || !body.ok) {
      throw new Error(body.error || `加载失败 (${res.status})`);
    }
    lastHostStatus = body.data;
    renderHostStatus(lastHostStatus);
  } catch (err) {
    if (!lastHostStatus && hostStatusEl) {
      hostStatusEl.innerHTML = `<div class="host-status-loading muted">本机状态加载失败：${esc(err.message)}</div>`;
    }
  }
}

function tickHostClock() {
  const el = document.getElementById('hostLocalClock');
  if (!el) return;
  el.textContent = formatLocalClock(new Date().toISOString());
}

function stopHostPolling() {
  if (hostPollTimer) {
    clearInterval(hostPollTimer);
    hostPollTimer = null;
  }
  if (hostClockTimer) {
    clearInterval(hostClockTimer);
    hostClockTimer = null;
  }
}

function startHostPolling() {
  stopHostPolling();
  loadHostStatus();
  hostPollTimer = setInterval(loadHostStatus, HOST_POLL_MS);
  hostClockTimer = setInterval(tickHostClock, 1000);
}

function renderList() {
  if (!listEl) return;
  const visible = products.filter(matchesFilter);
  if (!visible.length) {
    listEl.innerHTML = '<p class="empty-hint muted" style="padding:18px">没有符合筛选的服务。可切换筛选，或前往「安装升级」导入 zip。</p>';
    return;
  }
  listEl.innerHTML = visible
    .map((product) => {
      const id = productKey(product);
      const badge = primaryBadge(product);
      const selected = id === selectedId ? ' selected' : '';
      return `
        <button type="button" class="service-row${selected}" data-id="${esc(id)}">
          <span class="service-icon ${iconClass(product)}">${esc(iconLabel(product))}</span>
          <span class="service-meta">
            <span class="name">${esc(product.title || id)}</span>
            <span class="sub">${esc(subLine(product))}</span>
          </span>
          <span class="badge ${badge.cls}">${esc(badge.text)}</span>
        </button>
      `;
    })
    .join('');
}

function renderEntries(product) {
  const entries = (product.entries || []).filter((e) => e.enabled !== false);
  if (!entries.length) {
    if (statusKind(product) === 'pending') {
      return `<button type="button" class="btn btn-primary" data-goto-deploy>去安装升级</button>
        <a class="btn btn-secondary" href="/marketing.html">查看产品介绍</a>`;
    }
    return '<p class="muted">暂无入口</p>';
  }
  return entries
    .map((entry, index) => {
      const cls = entry.primary || index === 0 ? 'btn btn-primary' : 'btn btn-secondary';
      const target = entry.internal ? '_self' : '_blank';
      return `<a class="${cls}" href="${esc(entry.url)}" target="${target}" rel="noopener">${esc(entry.label)}</a>`;
    })
    .join('');
}

function renderSkillPanel(product) {
  const skills = product.skills;
  if (!skills || !(skills.items || []).length) return '';
  const productId = productKey(product);
  const items = skills.items;
  const targets = skills.targets || [];
  const selectId = `skill-select-${esc(productId)}`;
  const options = items
    .map((item) => {
      const label = item.version
        ? `${item.title || item.id} v${item.version}`
        : (item.title || item.id);
      return `<option value="${esc(item.id)}">${esc(label)}</option>`;
    })
    .join('');
  const targetButtons = targets
    .map(
      (target) => `
      <button type="button" class="btn btn-secondary skill-install-btn"
        data-product-id="${esc(productId)}"
        data-target="${esc(target.id)}"
        data-select-id="${esc(selectId)}"
      >安装到 ${esc(target.label)}</button>`,
    )
    .join('');
  const desc =
    items.length === 1 && items[0].description
      ? `<p class="skill-desc muted">${esc(items[0].description)}</p>`
      : '';
  return `
    <section class="skill-panel" aria-label="Skill 安装">
      <div class="skill-panel-head">
        <span class="skill-panel-title">Agent Skill</span>
        <span class="badge muted">${items.length} 个</span>
      </div>
      ${desc}
      ${
        items.length > 1
          ? `<label class="skill-select-label" for="${selectId}">选择 Skill</label>
             <select id="${selectId}" class="skill-select">${options}</select>`
          : `<input type="hidden" id="${selectId}" value="${esc(items[0].id)}" />`
      }
      <div class="skill-actions drawer-actions">${targetButtons}</div>
      <p class="skill-hint muted">安装后请重启 WorkBuddy 或 Cursor。若需密码，请到「设置」填写。</p>
      <pre class="skill-log hidden" aria-live="polite"></pre>
    </section>
  `;
}

function lanUrl(product) {
  if (!product.port) return '';
  return `http://${window.location.hostname}:${product.port}/`;
}

function renderDrawer(product) {
  if (!drawerBody) return;
  if (!product) {
    drawerBody.innerHTML = '<p class="drawer-empty">选择左侧一项服务，查看入口与操作。</p>';
    return;
  }
  const badge = primaryBadge(product);
  const url = lanUrl(product);
  drawerBody.innerHTML = `
    <button type="button" class="drawer-close" data-close-drawer>关闭</button>
    <div class="drawer-kicker">已选服务</div>
    <h3>${esc(product.title || productKey(product))}</h3>
    <p class="drawer-desc">${esc(product.subtitle || product.notInstalledHint || '局域网家庭服务')}</p>
    <div class="drawer-badges">
      <span class="badge ${badge.cls}">${esc(badge.text)}</span>
      ${product.port ? `<span class="badge muted">端口 ${esc(String(product.port))}</span>` : ''}
      ${product.version ? `<span class="badge muted">v${esc(product.version)}</span>` : ''}
    </div>
    <div class="drawer-actions">
      ${renderEntries(product)}
      ${url ? `<button type="button" class="btn btn-ghost" data-copy-url="${esc(url)}">复制局域网地址</button>` : ''}
      ${statusKind(product) === 'stopped' ? '<button type="button" class="btn btn-ghost" data-goto-deploy>去安装升级</button>' : ''}
    </div>
    ${renderSkillPanel(product)}
  `;
  bindDrawerActions(drawerBody);
}

function bindDrawerActions(root) {
  root.querySelector('[data-goto-deploy]')?.addEventListener('click', () => showPanel('deploy'));
  root.querySelector('[data-close-drawer]')?.addEventListener('click', closeMobileDrawer);
  root.querySelector('[data-copy-url]')?.addEventListener('click', async (event) => {
    const url = event.currentTarget.dataset.copyUrl;
    try {
      await navigator.clipboard.writeText(url);
      showToast('已复制局域网地址', 'ok');
    } catch {
      showToast(url, 'ok');
    }
  });
  root.querySelectorAll('.skill-install-btn').forEach((button) => {
    button.addEventListener('click', async () => {
      const productId = button.dataset.productId;
      const target = button.dataset.target;
      const select = document.getElementById(button.dataset.selectId);
      const skillId = select?.value || '';
      const logEl = button.closest('.skill-panel')?.querySelector('.skill-log');
      if (!productId || !target || !logEl) return;
      await installSkill(productId, target, skillId, logEl, button);
    });
  });
}

async function installSkill(productId, target, skillId, logEl, button) {
  const form = new FormData();
  form.append('target', target);
  if (skillId) form.append('skillId', skillId);
  button.disabled = true;
  logEl.classList.remove('hidden');
  logEl.textContent = '正在安装 Skill…';
  try {
    const res = await fetch(`/api/v1/portal/products/${encodeURIComponent(productId)}/skills/install`, {
      method: 'POST',
      headers: authHeaders(),
      body: form,
    });
    const body = await res.json();
    if (!res.ok || !body.ok) {
      const lines = body.logs || [];
      throw new Error([body.error || `安装失败 (${res.status})`, ...lines].filter(Boolean).join('\n'));
    }
    const lines = body.logs || [];
    logEl.textContent = [
      `已安装 ${body.skillTitle || body.skillId}${body.skillVersion ? ` v${body.skillVersion}` : ''} → ${body.targetLabel}`,
      `目标: ${body.destHint || ''}`,
      ...lines,
    ].join('\n');
    showToast(`Skill 已安装到 ${body.targetLabel}`, 'ok');
  } catch (err) {
    logEl.textContent = String(err.message || err);
    showToast('Skill 安装失败', 'err');
  } finally {
    button.disabled = false;
  }
}

function selectProduct(id, { openDrawer = true } = {}) {
  selectedId = id;
  const product = products.find((p) => productKey(p) === id) || null;
  renderList();
  renderDrawer(product);
  if (openDrawer && window.matchMedia('(max-width: 860px)').matches) {
    openMobileDrawer();
  }
}

function openMobileDrawer() {
  drawerEl?.classList.add('is-open');
  drawerBackdrop?.classList.add('is-open');
}

function closeMobileDrawer() {
  drawerEl?.classList.remove('is-open');
  drawerBackdrop?.classList.remove('is-open');
}

function expandProductUrls(list) {
  const host = window.location.hostname;
  return list.map((product) => ({
    ...product,
    entries: (product.entries || []).map((entry) => ({
      ...entry,
      url: resolveHost(entry.url, host),
    })),
  }));
}

async function loadProducts() {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10000);
  try {
    const res = await fetch('/api/v1/portal/products', {
      cache: 'no-store',
      signal: controller.signal,
    });
    const body = await res.json();
    if (!res.ok || !body.ok) {
      throw new Error(body.error || body.detail || `加载失败 (${res.status})`);
    }
    return expandProductUrls(body.data || []);
  } catch (err) {
    if (err.name === 'AbortError') {
      throw new Error('加载超时，请确认门户后端已更新并重启服务');
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

function bindShell() {
  document.querySelectorAll('[data-nav-panel]').forEach((btn) => {
    btn.addEventListener('click', () => showPanel(btn.dataset.navPanel));
  });
  document.querySelectorAll('.service-filters button').forEach((btn) => {
    btn.addEventListener('click', () => {
      filter = btn.dataset.filter || 'all';
      document.querySelectorAll('.service-filters button').forEach((b) => {
        b.classList.toggle('active', b === btn);
      });
      renderList();
    });
  });
  listEl?.addEventListener('click', (event) => {
    const row = event.target.closest('.service-row');
    if (!row) return;
    selectProduct(row.dataset.id);
  });
  drawerBackdrop?.addEventListener('click', closeMobileDrawer);
  window.addEventListener('hashchange', () => showPanel(currentHash(), { updateHash: false }));
  document.getElementById('deployAuthGate')?.querySelector('[data-goto-settings]')?.addEventListener('click', (event) => {
    event.preventDefault();
    showPanel('settings');
  });
}

async function bootOverview() {
  if (!listEl) return;
  listEl.innerHTML = '<div class="loading-state">加载服务列表…</div>';
  try {
    products = await loadProducts();
    renderStats();
    if (!products.length) {
      listEl.innerHTML =
        '<p class="empty-hint muted" style="padding:18px">暂无产品。请切换到「安装升级」导入 zip。</p>';
      renderDrawer(null);
      return;
    }
    if (!selectedId || !products.some((p) => productKey(p) === selectedId)) {
      selectedId = productKey(products[0]);
    }
    renderList();
    renderDrawer(products.find((p) => productKey(p) === selectedId) || null);
  } catch (err) {
    listEl.innerHTML = `<p class="muted" style="padding:18px">加载失败：${esc(err.message)}</p>`;
  }
}

bindShell();

const bootPanel = ['overview', 'deploy', 'settings'].includes(window.__CONSOLE_INITIAL_PANEL__)
  ? window.__CONSOLE_INITIAL_PANEL__
  : currentHash();
showPanel(bootPanel, { updateHash: true });
bootOverview();

window.__consoleShowPanel = showPanel;
