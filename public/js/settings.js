import {
  fetchPortalConfig,
  savePortalConfig,
  setActiveNav,
  showToast,
} from './config.js';
import {
  authHeaders,
  getAdminPassword,
  setAdminPassword,
} from './token.js';

const isConsoleShell = document.body?.dataset?.shell === 'console';
if (!isConsoleShell) {
  setActiveNav('settings');
}

const form = document.getElementById('settingsForm');
const resetBtn = document.getElementById('resetBtn');
const adminPasswordInput = document.getElementById('adminPassword');
const toggleAdminPasswordBtn = document.getElementById('toggleAdminPasswordBtn');
const saveAdminPasswordBtn = document.getElementById('saveAdminPasswordBtn');
const clearAdminPasswordBtn = document.getElementById('clearAdminPasswordBtn');

async function loadConfig() {
  return fetchPortalConfig();
}

function renderForm(config) {
  if (!form) return;
  form.querySelectorAll('input[name="defaultHome"]').forEach((input) => {
    input.checked = input.value === (config.defaultHome || 'marketing');
  });
}

function renderAdminPassword() {
  if (adminPasswordInput) {
    adminPasswordInput.value = getAdminPassword();
  }
}

async function verifySavedPassword() {
  const res = await fetch('/api/v1/portal/auth-status', {
    headers: authHeaders(),
    cache: 'no-store',
  });
  const body = await res.json();
  if (!res.ok || !body.ok) {
    throw new Error(body.error || body.detail || '密码校验失败');
  }
  if (body.needsPassword) {
    throw new Error('密码不正确，请检查 .env 中的 PORTAL_ADMIN_PASSWORD');
  }
}

function bindSettingsOnce() {
  if (bindSettingsOnce.done) return;
  bindSettingsOnce.done = true;

  toggleAdminPasswordBtn?.addEventListener('click', () => {
    if (!adminPasswordInput) return;
    const show = adminPasswordInput.type === 'password';
    adminPasswordInput.type = show ? 'text' : 'password';
    toggleAdminPasswordBtn.textContent = show ? '隐藏' : '显示';
    toggleAdminPasswordBtn.setAttribute('aria-pressed', show ? 'true' : 'false');
  });

  saveAdminPasswordBtn?.addEventListener('click', async () => {
    setAdminPassword(adminPasswordInput?.value || '');
    try {
      await verifySavedPassword();
      showToast('管理员密码已保存', 'ok');
      if (isConsoleShell && typeof window.__consoleShowPanel === 'function') {
        /* stay on settings; deploy will refresh auth when opened */
      }
    } catch (err) {
      setAdminPassword('');
      if (adminPasswordInput) adminPasswordInput.value = '';
      showToast(err.message || '密码不正确', 'err');
    }
  });

  clearAdminPasswordBtn?.addEventListener('click', () => {
    if (adminPasswordInput) adminPasswordInput.value = '';
    setAdminPassword('');
    showToast('管理员密码已清除', 'ok');
  });

  form?.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      const defaultHome = form.querySelector('input[name="defaultHome"]:checked')?.value || 'marketing';
      const saved = await savePortalConfig({ defaultHome });
      renderForm(saved);
      showToast('已保存', 'ok');
    } catch (err) {
      showToast(err.message, 'err');
    }
  });

  resetBtn?.addEventListener('click', async () => {
    if (!window.confirm('确定恢复为默认首页（产品中心）？')) return;
    try {
      await savePortalConfig({ defaultHome: 'marketing' });
      renderForm({ defaultHome: 'marketing' });
      showToast('已恢复默认', 'ok');
    } catch (err) {
      showToast(err.message, 'err');
    }
  });
}

export async function initSettingsPage() {
  bindSettingsOnce();
  renderAdminPassword();
  try {
    const config = await loadConfig();
    renderForm(config);
  } catch (err) {
    showToast(`配置加载失败：${err.message}`, 'err');
  }
}

if (!isConsoleShell) {
  initSettingsPage();
}
