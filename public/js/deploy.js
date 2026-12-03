import { esc, setActiveNav, showToast } from './config.js';
import { authHeaders } from './token.js';

const isConsoleShell = document.body?.dataset?.shell === 'console';
if (!isConsoleShell) {
  setActiveNav('deploy');
}

const JOB_KEY = 'deployActiveJobId';
const POLL_MS = 1500;

const installedList = document.getElementById('installedList');
const installedSummary = document.getElementById('installedSummary');
const zipFileInput = document.getElementById('zipFile');
const zipFileName = document.getElementById('zipFileName');
const zipFileZone = document.querySelector('.deploy-file-zone');
const localPathInput = document.getElementById('localPath');
const installDirOverride = document.getElementById('installDirOverride');
const previewPanel = document.getElementById('previewPanel');
const previewBody = document.getElementById('previewBody');
const confirmBtn = document.getElementById('confirmBtn');
const cancelPreviewBtn = document.getElementById('cancelPreviewBtn');
const deployLog = document.getElementById('deployLog');
const deployLogSection = document.getElementById('deployLogSection');
const jobStatusEl = document.getElementById('jobStatus');
const portalRuntimeHint = document.getElementById('portalRuntimeHint');
const activeJobPanel = document.getElementById('activeJobPanel');
const activeJobSummary = document.getElementById('activeJobSummary');
const scrollToLogBtn = document.getElementById('scrollToLogBtn');
const deployTabButtons = Array.from(document.querySelectorAll('.deploy-tab'));
const panelInstall = document.getElementById('panelInstall');
const panelInstalled = document.getElementById('panelInstalled');
const installedCountEl = document.getElementById('installedCount');
const installedRestartLog = document.getElementById('installedRestartLog');
const deployAuthGate = document.getElementById('deployAuthGate');

const TAB_KEY = 'deployActiveTab';

let previewState = null;
let portalMeta = null;
let activeJobSummaryState = null;
let activeJobId = sessionStorage.getItem(JOB_KEY) || '';
let logOffset = 0;
let pollTimer = null;

function resetForNewPackage() {
  setInstallDirValue('');
  clearPreview();
}

zipFileInput?.addEventListener('change', () => {
  const file = zipFileInput.files?.[0];
  if (zipFileName) {
    zipFileName.textContent = file ? file.name : '未选择文件';
  }
  zipFileZone?.classList.toggle('has-file', Boolean(file));
  if (file && localPathInput) {
    localPathInput.value = '';
  }
  resetForNewPackage();
  if (file) {
    runAnalyze();
  }
});

localPathInput?.addEventListener('change', () => {
  if (localPathInput?.value.trim() && zipFileInput) {
    zipFileInput.value = '';
    if (zipFileName) zipFileName.textContent = '未选择文件';
    zipFileZone?.classList.remove('has-file');
  }
  resetForNewPackage();
  if (localPathInput?.value.trim()) {
    runAnalyze();
  }
});

function setInstallDirValue(value) {
  if (installDirOverride) {
    installDirOverride.value = value;
  }
}

const PACKAGE_TYPE_LABELS = {
  'static-web': '静态 Web',
  'python-service': 'Python 服务',
  'node-service': 'Node 服务',
};

function formatDateTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function packageTypeLabel(value) {
  if (!value) return '—';
  return PACKAGE_TYPE_LABELS[value] || value;
}

function serviceUrl(item) {
  if (!item.port) return '';
  const host = window.location.hostname;
  return `http://${host}:${item.port}/`;
}

function setJobBusy(busy) {
  if (confirmBtn) confirmBtn.disabled = busy;
  if (zipFileInput) zipFileInput.disabled = busy;
  if (localPathInput) localPathInput.disabled = busy;
}

function setJobStatus(text, tone = '') {
  if (!jobStatusEl) return;
  jobStatusEl.textContent = text || '';
  jobStatusEl.classList.remove('is-running', 'is-done', 'is-failed');
  if (tone) jobStatusEl.classList.add(tone);
}

const RESTORE_DIR_MARKER = '已恢复原目录';

function actionLabelFrom(data) {
  if (data?.actionLabel) return data.actionLabel;
  if (data?.action === 'upgrade') return '更新';
  if (data?.action === 'install') return '安装';
  return '';
}

function textMentionsRestore(...parts) {
  return parts.some((part) => {
    if (typeof part === 'string') return part.includes(RESTORE_DIR_MARKER);
    if (Array.isArray(part)) return part.some((line) => String(line || '').includes(RESTORE_DIR_MARKER));
    return false;
  });
}

function failureMentionsRestore(body) {
  return textMentionsRestore(
    body?.error,
    body?.result?.error,
    body?.logLines,
    body?.result?.logs,
    deployLog?.textContent,
  );
}

function formatJobSummary(summary) {
  if (!summary) return '安装任务进行中…';
  const parts = [];
  const title = summary.productTitle || summary.productId;
  if (title) parts.push(title);
  if (summary.version) parts.push(`v${summary.version}`);
  if (summary.actionLabel) parts.push(summary.actionLabel);
  let text = parts.length ? parts.join(' · ') : '安装任务进行中';
  if (summary.installDir) {
    text += ` → ${summary.installDir}`;
  }
  return text;
}

function showActiveJobPanel(summary) {
  activeJobSummaryState = summary || activeJobSummaryState;
  if (activeJobSummary) {
    activeJobSummary.textContent = formatJobSummary(activeJobSummaryState);
  }
  activeJobPanel?.classList.remove('hidden');
}

function hideActiveJobPanel() {
  activeJobSummaryState = null;
  activeJobPanel?.classList.add('hidden');
}

scrollToLogBtn?.addEventListener('click', () => {
  switchDeployTab('install');
  setDeployLogExpanded(true);
  deployLogSection?.scrollIntoView({ behavior: 'smooth', block: 'start' });
});

function switchDeployTab(tabId, { persist = true } = {}) {
  const isInstall = tabId === 'install';
  deployTabButtons.forEach((btn) => {
    const active = btn.dataset.tab === tabId;
    btn.classList.toggle('is-active', active);
    btn.setAttribute('aria-selected', active ? 'true' : 'false');
  });
  panelInstall?.classList.toggle('hidden', !isInstall);
  panelInstalled?.classList.toggle('hidden', isInstall);
  if (panelInstall) panelInstall.hidden = !isInstall;
  if (panelInstalled) panelInstalled.hidden = isInstall;
  if (persist) {
    sessionStorage.setItem(TAB_KEY, tabId);
  }
}

deployTabButtons.forEach((btn) => {
  btn.addEventListener('click', () => {
    switchDeployTab(btn.dataset.tab || 'install');
  });
});

function appendLogLines(lines, { replace = false } = {}) {
  if (!deployLog) return;
  if (replace) {
    deployLog.textContent = Array.isArray(lines) ? lines.join('\n') : String(lines || '');
  } else if (Array.isArray(lines) && lines.length) {
    const prefix = deployLog.textContent && deployLog.textContent !== '等待操作…'
      ? `${deployLog.textContent}\n`
      : '';
    deployLog.textContent = prefix + lines.join('\n');
  }
  deployLog.scrollTop = deployLog.scrollHeight;
}

function clearPollTimer() {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

function rememberJob(jobId) {
  activeJobId = jobId || '';
  if (activeJobId) {
    sessionStorage.setItem(JOB_KEY, activeJobId);
  } else {
    sessionStorage.removeItem(JOB_KEY);
  }
}

async function pollJobOnce(jobId, { resetLog = false } = {}) {
  const res = await fetch(`/api/v1/deploy/jobs/${encodeURIComponent(jobId)}?logOffset=${logOffset}`, {
    headers: authHeaders(),
    cache: 'no-store',
  });
  const body = await res.json();
  if (!res.ok || !body.ok) {
    throw new Error(body.error || `任务查询失败 (${res.status})`);
  }

  if (body.logLines?.length) {
    appendLogLines(body.logLines, { replace: resetLog });
  } else if (resetLog) {
    appendLogLines(['（暂无日志输出）'], { replace: true });
  }
  logOffset = body.logOffset ?? logOffset;

  if (body.status === 'running') {
    if (body.summary) showActiveJobPanel(body.summary);
    setJobStatus('安装进行中…', 'is-running');
    setJobBusy(true);
    return false;
  }

  clearPollTimer();
  setJobBusy(false);
  rememberJob('');
  hideActiveJobPanel();

  if (body.status === 'done') {
    const result = body.result || {};
    const doneLabel = actionLabelFrom(result) || '操作';
    setJobStatus(`${doneLabel}完成`, 'is-done');
    const doneMsg = result.selfUpgrade
      ? `${doneLabel}完成，约 3 秒后自动重启…`
      : `${doneLabel}完成`;
    showToast(doneMsg, 'ok');
    clearPreview();
    await loadInstalled();
    return true;
  }

  const baseError = body.error || body.result?.error || '操作失败';
  const restored = failureMentionsRestore(body);
  if (restored) {
    setJobStatus(`更新失败，${RESTORE_DIR_MARKER}`, 'is-failed');
    const toastMsg = baseError.includes(RESTORE_DIR_MARKER)
      ? baseError
      : `${baseError}（${RESTORE_DIR_MARKER}）`;
    showToast(toastMsg, 'err');
  } else {
    setJobStatus('安装失败', 'is-failed');
    showToast(baseError, 'err');
  }
  return true;
}

function scrollToDeploySection(el) {
  if (!el) return;
  requestAnimationFrame(() => {
    el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
}

function setDeployLogExpanded(expanded) {
  deployLogSection?.classList.toggle('deploy-log-collapsed', !expanded);
  deployLogSection?.classList.toggle('deploy-log-open', expanded);
}

function openDeployAdvanced() {
  const advanced = document.getElementById('deployAdvanced');
  if (advanced) advanced.open = true;
}

function startJobPolling(jobId, { resume = false, summary = null } = {}) {
  rememberJob(jobId);
  logOffset = 0;
  clearPollTimer();
  setJobBusy(true);
  setJobStatus('安装进行中…', 'is-running');
  if (summary) {
    showActiveJobPanel(summary);
  } else {
    showActiveJobPanel({ productTitle: resume ? '正在恢复安装任务…' : '安装任务已提交' });
  }
  switchDeployTab('install', { persist: false });
  setDeployLogExpanded(true);
  if (!resume) {
    appendLogLines(['已提交安装任务，等待执行…'], { replace: true });
  } else {
    appendLogLines(['正在恢复进行中的安装任务…'], { replace: true });
  }
  scrollToDeploySection(deployLogSection);

  const runPoll = (resetLog) => {
    pollJobOnce(jobId, { resetLog }).catch((err) => {
      appendLogLines(String(err.message || err));
      showToast('任务查询失败', 'err');
    });
  };

  runPoll(resume);
  pollTimer = setInterval(() => runPoll(false), POLL_MS);
}

async function resumeActiveJob() {
  let jobSummary = null;
  let jobId = activeJobId;

  try {
    const res = await fetch('/api/v1/deploy/jobs/active', { headers: authHeaders(), cache: 'no-store' });
    const body = await res.json();
    if (res.status === 403) {
      setDeployAuthGate(true);
      showToast('需要管理员密码，请前往「设置」页保存', 'err');
      return;
    }
    if (body.ok && body.job?.jobId) {
      jobId = body.job.jobId;
      jobSummary = body.job;
    } else if (body.ok && !body.job) {
      rememberJob('');
      return;
    }
  } catch {
    if (!jobId) return;
  }

  if (!jobId) return;

  showToast('检测到进行中的安装任务，已恢复日志跟踪', 'ok');
  startJobPolling(jobId, { resume: true, summary: jobSummary });
}

function runtimeBadges(item) {
  const parts = [];
  if (item.installed) parts.push('<span class="badge ok">目录就绪</span>');
  else parts.push('<span class="badge warn">目录缺失</span>');
  if (item.running) parts.push('<span class="badge ok">运行中</span>');
  else if (item.port) parts.push('<span class="badge muted">未运行</span>');
  const skillCount = item.skillSummary?.count || 0;
  if (skillCount) parts.push(`<span class="badge ok">Skill ×${skillCount}</span>`);
  return parts.join(' ');
}

function renderSkillSummary(item) {
  const summary = item.skillSummary;
  if (!summary?.count) return '';
  const names = (summary.items || [])
    .map((skill) => {
      const ver = skill.version ? ` v${skill.version}` : '';
      return `${skill.title || skill.id}${ver}`;
    })
    .join('、');
  const targetLabels = (summary.targets || []).map((t) => t.label).join(' / ');
  return `
    <div class="meta-grid skill-summary-row">
      <div><dt>Agent Skill</dt><dd>${esc(names)}</dd></div>
      <div><dt>安装目标</dt><dd>${targetLabels ? esc(targetLabels) : '—'}</dd></div>
    </div>
    <p class="muted skill-install-hint">可在 <a href="/#overview">主控台总览</a> 一键安装到 WorkBuddy / Cursor。</p>
  `;
}

function renderMissingFiles(item) {
  const missing = item.missingFiles || [];
  if (!missing.length || item.installed) return '';
  return `<p class="missing-files-hint">缺失文件：${missing.map((name) => esc(name)).join('、')}</p>`;
}

let deployAuthBlocked = false;
let deployDataLoaded = false;

function clearDeployData() {
  deployDataLoaded = false;
  if (installedSummary) installedSummary.textContent = '';
  if (installedList) {
    installedList.innerHTML = '<p class="empty-hint muted">请先前往「设置」页保存管理员密码</p>';
  }
  updateInstalledCount(0);
  if (portalRuntimeHint) {
    portalRuntimeHint.textContent = '门户运行目录：—';
  }
}

function setDeployAuthGate(visible) {
  deployAuthBlocked = visible;
  if (!deployAuthGate) return;
  deployAuthGate.classList.toggle('hidden', !visible);
  deployAuthGate.setAttribute('aria-hidden', visible ? 'false' : 'true');
  document.body.classList.toggle('deploy-auth-locked', visible);
}

async function checkDeployAuth() {
  try {
    const res = await fetch('/api/v1/portal/auth-status', {
      headers: authHeaders(),
      cache: 'no-store',
    });
    const body = await res.json();
    if (!res.ok || !body.ok) {
      setDeployAuthGate(true);
      clearDeployData();
      return false;
    }
    const blocked = Boolean(body.needsPassword);
    setDeployAuthGate(blocked);
    if (blocked) {
      clearDeployData();
    }
    return !blocked;
  } catch {
    setDeployAuthGate(false);
    return true;
  }
}

async function loadDeployData() {
  if (deployDataLoaded || deployAuthBlocked) return;
  await loadPortalMeta();
  try {
    await loadInstalled();
  } catch (err) {
    if (installedSummary) installedSummary.textContent = '';
    installedList.innerHTML = `<p class="muted">加载失败：${esc(err.message)}</p>`;
  }
  if (!deployAuthBlocked) {
    resumeActiveJob();
  }
  deployDataLoaded = true;
}

function serviceActionHint(item) {
  if (item.devMode) return '开发模式请手动管理 service 脚本';
  if (!item.canRestart && !item.canStop) return '未找到 service 脚本或安装目录异常';
  if (item.isPortal) return '重启/停止 Web 门户后页面可能短暂断开';
  return '执行 service 停止 / 重启脚本';
}

function renderServiceActions(item) {
  if (item.devMode) {
    return `<p class="muted service-restart-hint">${esc(serviceActionHint(item))}</p>`;
  }
  const stopDisabled = item.canStop ? '' : ' disabled';
  const restartDisabled = item.canRestart ? '' : ' disabled';
  const portalFlag = item.isPortal ? '1' : '0';
  return `
    <div class="installed-card-actions installed-restart-row">
      <button type="button" class="btn btn-danger stop-service-btn" data-product-id="${esc(item.productId)}" data-is-portal="${portalFlag}"${stopDisabled}>停止服务</button>
      <button type="button" class="btn btn-secondary restart-service-btn" data-product-id="${esc(item.productId)}" data-is-portal="${portalFlag}"${restartDisabled}>重启服务</button>
      <span class="muted service-restart-hint">${esc(serviceActionHint(item))}</span>
    </div>
  `;
}

function showInstalledRestartLog(lines, { replace = true } = {}) {
  if (!installedRestartLog) return;
  installedRestartLog.classList.remove('hidden');
  const text = Array.isArray(lines) ? lines.join('\n') : String(lines || '');
  installedRestartLog.textContent = replace ? text : `${installedRestartLog.textContent}\n${text}`;
  installedRestartLog.scrollTop = installedRestartLog.scrollHeight;
}

async function callProductServiceAction(productId, action, { isPortal = false } = {}) {
  if (deployAuthBlocked) {
    setDeployAuthGate(true);
    return;
  }

  const actionLabel = action === 'stop' ? '停止' : '重启';
  const portalNote = isPortal ? '，页面可能短暂断开' : '';
  if (!window.confirm(`确定${actionLabel}「${productId}」服务${portalNote}？`)) return;

  const btnSelector = action === 'stop'
    ? `.stop-service-btn[data-product-id="${CSS.escape(productId)}"]`
    : `.restart-service-btn[data-product-id="${CSS.escape(productId)}"]`;
  const btn = installedList?.querySelector(btnSelector);
  if (btn) btn.disabled = true;
  showInstalledRestartLog([`正在提交${actionLabel}…`], { replace: true });

  try {
    const res = await fetch(
      `/api/v1/portal/services/${encodeURIComponent(productId)}/${action}`,
      { method: 'POST', headers: authHeaders() },
    );
    const body = await res.json();
    if (body.logs?.length) {
      showInstalledRestartLog(body.logs, { replace: true });
    }
    if (!res.ok || !body.ok) {
      const isAuthError = res.status === 403;
      const errMsg = body.detail || body.error || (isAuthError ? '管理员密码错误' : `${actionLabel}失败`);
      showToast(errMsg, 'err');
      if (isAuthError) {
        setDeployAuthGate(true);
        clearDeployData();
      }
      if (btn) btn.disabled = false;
      return;
    }
    showToast(body.message || `服务已${actionLabel}`, 'ok');
    if (body.restartScheduled || body.stopScheduled) {
      return;
    }
    await loadInstalled();
  } catch (err) {
    showInstalledRestartLog(String(err.message || err));
    showToast(`${actionLabel}请求失败`, 'err');
    if (btn) btn.disabled = false;
  }
}

async function stopProductService(productId, { isPortal = false } = {}) {
  return callProductServiceAction(productId, 'stop', { isPortal });
}

async function restartProductService(productId, { isPortal = false } = {}) {
  return callProductServiceAction(productId, 'restart', { isPortal });
}

installedList?.addEventListener('click', (event) => {
  const stopBtn = event.target.closest('.stop-service-btn');
  if (stopBtn && !stopBtn.disabled) {
    stopProductService(stopBtn.dataset.productId, { isPortal: stopBtn.dataset.isPortal === '1' });
    return;
  }
  const restartBtn = event.target.closest('.restart-service-btn');
  if (restartBtn && !restartBtn.disabled) {
    restartProductService(restartBtn.dataset.productId, { isPortal: restartBtn.dataset.isPortal === '1' });
    return;
  }
  const toggle = event.target.closest('[data-toggle-installed]');
  if (toggle) {
    const card = toggle.closest('.installed-card');
    card?.classList.toggle('is-expanded');
    toggle.setAttribute('aria-expanded', card?.classList.contains('is-expanded') ? 'true' : 'false');
  }
});

function renderInstalledItem(item) {
  const url = serviceUrl(item);
  const portLink = item.port
    ? `<a href="${esc(url)}" target="_blank" rel="noopener">:${item.port}</a>`
    : '—';
  const cardClass = [
    'panel',
    'deploy-card',
    'installed-card',
    item.running ? 'is-running' : '',
    !item.installed ? 'is-warning' : '',
  ]
    .filter(Boolean)
    .join(' ');
  const healthPath = item.healthPath || '/';
  const actions = url
    ? `<div class="installed-card-actions">
        <a class="btn btn-primary btn-sm" href="${esc(url)}" target="_blank" rel="noopener">打开</a>
        <a class="btn btn-secondary btn-sm" href="/#overview">主控台</a>
      </div>`
    : '';
  return `
    <article class="${cardClass}">
      <button type="button" class="installed-card-summary" data-toggle-installed aria-expanded="false">
        <div class="deploy-card-head">
          <div>
            <h3>${esc(item.title || item.productId)}</h3>
            <p class="muted">${esc(item.subtitle || '—')} · v${esc(item.version || '?')}${item.port ? ` · :${esc(String(item.port))}` : ''}</p>
          </div>
          <div class="deploy-badges">${runtimeBadges(item)}</div>
        </div>
      </button>
      <div class="installed-card-detail">
        <dl class="meta-grid">
          <div><dt>产品 ID</dt><dd><code>${esc(item.productId)}</code></dd></div>
          <div><dt>包类型</dt><dd>${esc(packageTypeLabel(item.packageType))}</dd></div>
          <div><dt>安装目录</dt><dd><code>${esc(item.installDirResolved || item.installDir || '—')}</code></dd></div>
          <div><dt>端口</dt><dd>${portLink}</dd></div>
          <div><dt>健康检查</dt><dd><code>${esc(healthPath)}</code></dd></div>
          <div><dt>服务地址</dt><dd>${url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(url)}</a>` : '—'}</dd></div>
          <div><dt>首次安装</dt><dd>${esc(formatDateTime(item.installedAt))}</dd></div>
          <div><dt>最近更新</dt><dd>${esc(formatDateTime(item.updatedAt))}</dd></div>
          <div><dt>最近安装包</dt><dd>${item.lastZipName ? esc(item.lastZipName) : '—'}</dd></div>
        </dl>
        ${renderMissingFiles(item)}
        ${renderSkillSummary(item)}
        ${renderServiceActions(item)}
        ${actions}
      </div>
    </article>
  `;
}

function updateInstalledSummary(items) {
  if (!installedSummary) return;
  if (!items.length) {
    installedSummary.innerHTML = '';
    return;
  }
  const running = items.filter((item) => item.running).length;
  const ready = items.filter((item) => item.installed).length;
  installedSummary.innerHTML = `
    <span class="installed-stat">共 <strong>${items.length}</strong> 个产品</span>
    <span class="installed-stat">目录就绪 <strong>${ready}</strong></span>
    <span class="installed-stat">运行中 <strong>${running}</strong></span>
  `;
}

function updateInstalledCount(count) {
  if (!installedCountEl) return;
  if (count > 0) {
    installedCountEl.textContent = String(count);
    installedCountEl.classList.remove('hidden');
  } else {
    installedCountEl.classList.add('hidden');
  }
}

async function loadInstalled() {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10000);
  try {
    const res = await fetch('/api/v1/deploy/installed', {
      cache: 'no-store',
      signal: controller.signal,
    });
    const body = await res.json();
    if (!res.ok || !body.ok) {
      throw new Error(body.error || body.detail || `加载失败 (${res.status})`);
    }
    updateInstalledCount(body.data.length);
    updateInstalledSummary(body.data);
    if (!body.data.length) {
      installedList.innerHTML = '<p class="empty-hint muted">暂无安装记录，请切换到「安装」页面上传 zip。</p>';
      return;
    }
    installedList.innerHTML = body.data.map(renderInstalledItem).join('');
  } catch (err) {
    const message = err.name === 'AbortError'
      ? '加载超时，请确认门户后端已更新并重启服务'
      : (err.message || String(err));
    throw new Error(message);
  } finally {
    clearTimeout(timer);
  }
}

function buildPreviewHtml(data) {
  const m = data.manifest || {};
  const skillCount = m.skills?.items?.length || 0;
  const portalRoot = data.portalRoot || portalMeta?.portalRoot;
  const existing = data.existingRecord || null;
  const pkgVer = m.version || '?';
  const localVer = existing?.version || '';
  const versionLine = existing
    ? `安装包 <strong>v${esc(pkgVer)}</strong> · 本机已装 <strong>v${esc(localVer || '未知')}</strong>`
    : `安装包 <strong>v${esc(pkgVer)}</strong> · 本机未安装`;
  const selfUpgradeHtml = m.selfUpgrade
    ? `<p class="warn-text preview-note">门户自升级 → <code>${esc(data.installDir)}</code>${
        portalRoot ? `（当前 <code>${esc(portalRoot)}</code>）` : ''
      }，完成后约 3 秒自动重启。</p>${
        data.selfUpgradeDirHint?.warning
          ? `<p class="warn-text"><strong>路径不一致：</strong>${esc(data.selfUpgradeDirHint.warning)}</p>`
          : ''
      }`
    : '';
  if (m.selfUpgrade) openDeployAdvanced();
  const actionLabel = actionLabelFrom(data) || '安装';
  return `
    <div class="preview-compact-card">
      <div class="preview-compact-main">
        <span class="action-banner ${data.action === 'upgrade' ? 'upgrade' : 'install'}">${esc(actionLabel)}</span>
        <div>
          <strong class="preview-product">${esc(m.title || m.id)}</strong>
          <p class="preview-version-line">${versionLine}</p>
          <p class="muted preview-meta-line">
            ${esc(packageTypeLabel(m.packageType))}
            · 端口 ${esc(String(data.port || m.port || '—'))}
            ${skillCount ? ` · Skill ×${skillCount}` : ''}
          </p>
        </div>
      </div>
      <p class="preview-dir muted">安装到 <code>${esc(data.installDir)}</code></p>
      ${selfUpgradeHtml}
    </div>
  `;
}

async function loadPortalMeta() {
  try {
    const res = await fetch('/api/v1/portal/meta', { cache: 'no-store' });
    const body = await res.json();
    if (!body.ok || !body.data) return;
    portalMeta = body.data;
    if (portalRuntimeHint) {
      const ver = portalMeta.portalVersion ? portalMeta.portalVersion : '';
      portalRuntimeHint.innerHTML = `
        <span>门户运行目录</span>
        <code>${esc(portalMeta.portalRoot)}</code>
        ${ver ? `<span class="deploy-runtime-version">v${esc(ver)}</span>` : ''}
      `;
    }
  } catch {
    if (portalRuntimeHint) {
      portalRuntimeHint.textContent = '门户运行目录：无法获取';
    }
  }
}

function buildAnalyzeForm() {
  const form = new FormData();
  const file = zipFileInput?.files?.[0];
  const localPath = localPathInput?.value.trim();
  if (!file && !localPath) {
    throw new Error('请选择 zip 或填写服务器本地路径');
  }
  // 二选一：本地路径非空时优先，避免 file input 残留导致仍解析旧包
  if (localPath) {
    form.append('localPath', localPath);
  } else if (file) {
    form.append('file', file, file.name);
  }
  return form;
}

function clearPreview() {
  previewState = null;
  previewPanel?.classList.add('hidden');
  if (previewBody) previewBody.innerHTML = '';
}

async function runAnalyze() {
  if (deployAuthBlocked) {
    setDeployAuthGate(true);
    return;
  }
  try {
    setInstallDirValue('');
    clearPreview();
    const form = buildAnalyzeForm();
    const sourceLabel = zipFileInput?.files?.[0]?.name
      || localPathInput?.value.trim()
      || '安装包';
    setDeployLogExpanded(false);
    appendLogLines([`正在解析: ${sourceLabel}`], { replace: true });
    setJobBusy(true);
    const res = await fetch('/api/v1/deploy/analyze', {
      method: 'POST',
      headers: authHeaders(),
      cache: 'no-store',
      body: form,
    });
    const body = await res.json();
    if (body.logs?.length) appendLogLines(body.logs, { replace: true });
    if (!body.ok) {
      showToast(body.error || '解析失败', 'err');
      setDeployLogExpanded(true);
      clearPreview();
      return;
    }
    previewState = body;
    setInstallDirValue(body.installDir || '');
    previewBody.innerHTML = buildPreviewHtml(body);
    previewPanel.classList.remove('hidden');
    scrollToDeploySection(previewPanel);
    const product = body.manifest?.title || body.manifest?.id || '产品';
    const version = body.manifest?.version ? ` v${body.manifest.version}` : '';
    const local = body.existingRecord?.version ? `（本机 v${body.existingRecord.version}）` : '';
    const label = actionLabelFrom(body) || '安装';
    showToast(`已解析：${product}${version}${local} · ${label}`, 'ok');
  } catch (err) {
    setDeployLogExpanded(true);
    appendLogLines(String(err.message || err), { replace: true });
    showToast(err.message || '解析失败', 'err');
  } finally {
    setJobBusy(false);
  }
}

cancelPreviewBtn?.addEventListener('click', () => {
  clearPreview();
});

confirmBtn?.addEventListener('click', async () => {
  if (deployAuthBlocked) {
    setDeployAuthGate(true);
    return;
  }
  if (!previewState?.stagingId) {
    showToast('请先解析安装包', 'err');
    return;
  }
  const form = new FormData();
  form.append('stagingId', previewState.stagingId);
  form.append('action', previewState.action);
  form.append('installDir', installDirOverride?.value.trim() || previewState.installDir);
  if (previewState.port) form.append('port', String(previewState.port));

  try {
    const res = await fetch('/api/v1/deploy/apply', {
      method: 'POST',
      headers: authHeaders(),
      body: form,
    });
    const body = await res.json();
    if (!body.ok) {
      showToast(body.error || '提交失败', 'err');
      return;
    }
    if (body.resumed) {
      showToast('已有安装任务进行中，继续跟踪日志', 'ok');
    } else {
      showToast('安装任务已提交', 'ok');
    }
    const summary = previewState?.manifest
      ? {
          productId: previewState.manifest.id,
          productTitle: previewState.manifest.title,
          version: previewState.manifest.version,
          action: previewState.action,
          actionLabel: actionLabelFrom(previewState),
          installDir: installDirOverride?.value.trim() || previewState.installDir,
        }
      : null;
    startJobPolling(body.jobId, { summary });
  } catch (err) {
    appendLogLines(String(err.message || err));
    showToast('请求失败', 'err');
  }
});

function restoreDeployTab() {
  const savedTab = sessionStorage.getItem(TAB_KEY);
  if (savedTab === 'installed' || savedTab === 'install') {
    switchDeployTab(savedTab);
  } else {
    switchDeployTab('install');
  }
}

export async function initDeployPage() {
  restoreDeployTab();
  const ok = await checkDeployAuth();
  if (ok) {
    await loadDeployData();
  }
}

export async function refreshDeployAuth() {
  const ok = await checkDeployAuth();
  if (ok && !deployDataLoaded) {
    await loadDeployData();
  }
}

if (!isConsoleShell) {
  initDeployPage();
  window.addEventListener('pageshow', async () => {
    const ok = await checkDeployAuth();
    if (ok && !deployDataLoaded) {
      await loadDeployData();
    }
  });
}
