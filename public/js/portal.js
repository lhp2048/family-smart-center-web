import { resolveHost, setActiveNav, esc, showToast } from './config.js';
import { authHeaders } from './token.js';

setActiveNav('portal');

const grid = document.getElementById('productGrid');

function statusBadges(product) {
  if (product.source === 'pending') {
    const parts = ['<span class="badge warn">未安装</span>'];
    if (product.running) parts.push('<span class="badge ok">运行中</span>');
    else parts.push('<span class="badge muted">未运行</span>');
    return parts.join(' ');
  }
  const parts = [];
  if (product.installed) parts.push('<span class="badge ok">已安装</span>');
  else parts.push('<span class="badge warn">目录异常</span>');
  if (product.running === true) parts.push('<span class="badge ok">运行中</span>');
  else if (product.running === false && product.port) parts.push('<span class="badge muted">未运行</span>');
  const skillCount = product.skills?.items?.length || 0;
  if (skillCount) parts.push(`<span class="badge ok">Skill ×${skillCount}</span>`);
  return parts.join(' ');
}

function renderEntries(product) {
  const entries = (product.entries || []).filter((e) => e.enabled !== false);
  if (!entries.length) {
    if (product.notInstalledHint) {
      return `<p class="muted warn-text">${esc(product.notInstalledHint)} · <a href="/deploy.html">去安装</a></p>`;
    }
    return '<div class="empty-hint muted">暂无入口</div>';
  }

  return entries
    .map((entry) => {
      const cls = entry.primary ? 'btn btn-primary' : 'btn btn-secondary';
      const target = entry.internal ? '_self' : '_blank';
      return `<a class="${cls}" href="${esc(entry.url)}" target="${target}" rel="noopener">${esc(entry.label)}</a>`;
    })
    .join('');
}

function renderSkillPanel(product) {
  const skills = product.skills;
  if (!skills || !(skills.items || []).length) return '';

  const productId = product.installProductId || product.id;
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
        <button
          type="button"
          class="btn btn-secondary skill-install-btn"
          data-product-id="${esc(productId)}"
          data-target="${esc(target.id)}"
          data-select-id="${esc(selectId)}"
        >安装到 ${esc(target.label)}</button>`
    )
    .join('');

  const desc = items.length === 1 && items[0].description
    ? `<p class="skill-desc muted">${esc(items[0].description)}</p>`
    : '';

  return `
    <section class="skill-panel" aria-label="Skill 安装">
      <div class="skill-panel-head">
        <span class="skill-panel-title">Agent Skill</span>
        <span class="badge muted">${items.length} 个</span>
      </div>
      ${desc}
      ${items.length > 1 ? `
        <label class="skill-select-label" for="${selectId}">选择 Skill</label>
        <select id="${selectId}" class="skill-select">${options}</select>
      ` : `<input type="hidden" id="${selectId}" value="${esc(items[0].id)}" />`}
      <div class="skill-actions">${targetButtons}</div>
      <p class="skill-hint muted">安装后请重启 WorkBuddy 或 Cursor。若门户启用了 Token，需先在<a href="/settings.html">设置</a>页填写。</p>
      <pre class="skill-log hidden" aria-live="polite"></pre>
    </section>
  `;
}

function cardStatusClass(product) {
  if (product.source === 'pending' && !product.running) return ' product-card--pending';
  if (product.running === true) return ' product-card--running';
  return '';
}

function renderProduct(product) {
  const card = document.createElement('article');
  const disabled = product.source === 'pending' && !product.running && !(product.entries || []).length;
  card.className = `product-card${cardStatusClass(product)}${disabled ? ' disabled' : ''}`;

  const meta = [];
  if (product.version) meta.push(`v${product.version}`);
  if (product.port) meta.push(`:${product.port}`);
  if (product.installDir) meta.push(esc(product.installDir));

  card.innerHTML = `
    <div class="deploy-card-head">
      <div>
        <h2>${esc(product.title)}</h2>
        <p class="muted">${esc(product.subtitle || '')}</p>
      </div>
      <div class="deploy-badges">${statusBadges(product)}</div>
    </div>
    ${meta.length ? `<p class="product-meta muted">${meta.join(' · ')}</p>` : ''}
    <div class="entry-list">${renderEntries(product)}</div>
    ${renderSkillPanel(product)}
  `;
  return card;
}

function renderSectionLabel(text) {
  const label = document.createElement('div');
  label.className = 'product-section-label';
  label.textContent = text;
  return label;
}

function expandProductUrls(products) {
  const host = window.location.hostname;
  return products.map((product) => ({
    ...product,
    entries: (product.entries || []).map((entry) => ({
      ...entry,
      url: resolveHost(entry.url, host),
    })),
  }));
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
      throw new Error(
        [body.error || `安装失败 (${res.status})`, ...lines].filter(Boolean).join('\n'),
      );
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

function bindSkillActions(root) {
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

async function loadPortalProducts() {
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

try {
  if (!grid) {
    throw new Error('页面结构异常：未找到 productGrid');
  }
  const products = await loadPortalProducts();
  grid.innerHTML = '';
  if (!products.length) {
    grid.innerHTML = '<p class="empty-hint muted">暂无已安装产品。请前往 <a href="/deploy.html">安装升级</a> 页安装服务。</p>';
  } else {
    let otherStarted = false;
    products.forEach((product) => {
      if (product.group === 'other' && !otherStarted) {
        grid.appendChild(renderSectionLabel('其他产品'));
        otherStarted = true;
      }
      const card = renderProduct(product);
      grid.appendChild(card);
      bindSkillActions(card);
    });
  }
} catch (err) {
  grid.innerHTML = `<p class="muted">加载失败：${esc(err.message)}</p>`;
}
