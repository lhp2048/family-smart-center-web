import { resolveHost, setActiveNav, esc } from './config.js';

setActiveNav('marketing');

const PRODUCT_ALIASES = {
  family_smart_apps_web: ['family_smart_apps_web', 'family-smart-center', 'family-smart-apps'],
  family_smart_datacenter: ['family_smart_datacenter', 'family-smart-datacenter', 'family-datacenter'],
  family_mediacenter: ['family_mediacenter', 'family-mediacenter'],
  family_cart: ['family_cart', 'family-cart'],
  family_game_box: ['family_game_box', 'family-game-box'],
  family_guard: ['family_guard', 'family-guard'],
};

function pickEntryUrl(product) {
  if (!product?.entries?.length) return '';
  const primary = product.entries.find((entry) => entry.primary) || product.entries[0];
  return primary?.url || '';
}

function findProduct(products, cardId) {
  const aliases = PRODUCT_ALIASES[cardId] || [cardId];
  return products.find((product) => {
    const ids = [
      product.id,
      product.installProductId,
      product.productId,
    ].filter(Boolean);
    return ids.some((id) => aliases.includes(id));
  });
}

function bindOpenLink(card, product, host) {
  const url = pickEntryUrl(product);
  const link = card.querySelector('.product-open-link');
  if (!link || !url) return;
  link.href = resolveHost(url, host);
  link.classList.remove('hidden');
}

function staticCardIds() {
  return [...document.querySelectorAll('#productShowcaseGrid .product-showcase-card[data-product-id]')]
    .map((card) => card.dataset.productId)
    .filter(Boolean);
}

function isCoveredByStaticCard(product) {
  return staticCardIds().some((cardId) => findProduct([product], cardId));
}

function renderInstalledCard(product, host) {
  const card = document.createElement('article');
  const productId = product.installProductId || product.id || '';
  const url = pickEntryUrl(product);
  const resolved = url ? resolveHost(url, host) : '';
  const port = product.port ? `端口 :${product.port}` : '';

  card.className = 'product-showcase-card';
  card.dataset.productId = productId;
  const mark = (product.title || productId || '?').replace(/Family\s*/i, '').trim().slice(0, 4) || 'App';
  card.innerHTML = `
    <div class="product-showcase-top">
      <span class="product-showcase-icon" aria-hidden="true">${esc(mark)}</span>
      <div class="product-showcase-title">
        <h3>${esc(product.title || productId)}</h3>
        ${port ? `<span class="product-showcase-port">${esc(port)}</span>` : ''}
      </div>
    </div>
    <p class="product-showcase-lead">${esc(product.subtitle || '已安装的家庭服务')}</p>
    <div class="product-showcase-foot">
      <span class="muted">已安装</span>
      ${resolved
        ? `<a class="product-open-link btn btn-secondary btn-sm" href="${esc(resolved)}" target="_blank" rel="noopener">打开服务</a>`
        : '<span class="muted">暂无入口</span>'}
    </div>
  `;
  return card;
}

function appendInstalledExtras(products, host) {
  const grid = document.getElementById('productShowcaseGrid');
  if (!grid) return;

  products
    .filter((product) => !isCoveredByStaticCard(product))
    .forEach((product) => {
      grid.appendChild(renderInstalledCard(product, host));
    });
}

async function attachProductLinks() {
  try {
    const res = await fetch('/api/v1/portal/products', { cache: 'no-store' });
    const body = await res.json();
    if (!res.ok || !body.ok) return;

    const host = window.location.hostname;
    const products = body.data || [];

    document.querySelectorAll('.product-showcase-card[data-product-id]').forEach((card) => {
      const product = findProduct(products, card.dataset.productId);
      bindOpenLink(card, product, host);
    });

    appendInstalledExtras(products, host);
  } catch {
    // 静态页仍可浏览，仅隐藏「打开」链接、不追加额外卡片
  }
}

attachProductLinks();
