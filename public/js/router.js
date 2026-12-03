import { fetchPortalConfig } from './config.js';

const hash = (location.hash || '').replace(/^#/, '').split('?')[0];
const deepLink = ['overview', 'deploy', 'settings'].includes(hash);

// 在任何异步 import 之前固定初始面板，避免 hash 竞态把 #deploy 冲成 #overview
window.__CONSOLE_INITIAL_PANEL__ = deepLink ? hash : 'overview';

try {
  if (!deepLink) {
    const config = await fetchPortalConfig();
    if (config.defaultHome === 'marketing') {
      window.location.replace('/marketing.html');
    } else {
      await import('./console.js');
    }
  } else {
    await import('./console.js');
  }
} catch (err) {
  const fallback = document.getElementById('fallback');
  if (fallback) {
    fallback.textContent = `配置加载失败：${err.message}，已进入主控台。`;
  }
  await import('./console.js');
}
