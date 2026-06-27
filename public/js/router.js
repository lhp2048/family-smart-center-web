import { fetchPortalConfig, setActiveNav } from './config.js';

setActiveNav('home');

try {
  const config = await fetchPortalConfig();
  const target = config.defaultHome === 'portal' ? '/portal.html' : '/marketing.html';
  window.location.replace(target);
} catch (err) {
  document.getElementById('fallback').textContent = `配置加载失败：${err.message}，已进入产品中心。`;
  window.location.replace('/marketing.html');
}
