import { resolveHost, setActiveNav } from './config.js';

setActiveNav('marketing');

const PRODUCT_ALIASES = {
  family_smart_apps_web: ['family_smart_apps_web', 'family-smart-center'],
  family_smart_datacenter: ['family_smart_datacenter', 'family-smart-datacenter'],
  family_mediacenter: ['family_mediacenter', 'family-mediacenter'],
  family_cart: ['family_cart', 'family-cart'],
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

async function attachProductLinks() {
  try {
    const res = await fetch('/api/v1/portal/products', { cache: 'no-store' });
    const body = await res.json();
    if (!res.ok || !body.ok) return;

    const host = window.location.hostname;
    const products = body.data || [];

    document.querySelectorAll('.product-showcase-card[data-product-id]').forEach((card) => {
      const cardId = card.dataset.productId;
      const product = findProduct(products, cardId);
      const url = pickEntryUrl(product);
      const link = card.querySelector('.product-open-link');
      if (!link || !url) return;

      link.href = resolveHost(url, host);
      link.classList.remove('hidden');
    });
  } catch {
    // 静态页仍可浏览，仅隐藏「打开」链接
  }
}

attachProductLinks();
