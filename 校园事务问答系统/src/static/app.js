/* 校园事务问答系统 · 前端逻辑（原生 JS，无构建） */
const state = {
  user: null,
  categories: [],
  pane: 'ask',
  lastAsk: null,
  activeCat: null,
  ticketFilter: 'all',
  kbFilter: 'all',
  kbSearch: '',
  pendingReview: 0,
  pendingTickets: 0,
};

const STATUS_TEXT = { pending: '待受理', processing: '处理中', answered: '已答复', closed: '已关闭', cancelled: '已撤销' };
const STATUS_CLASS = { pending: 'warn', processing: 'info', answered: 'ok', closed: 'muted', cancelled: 'muted' };
const STATUS_TONE = { pending: 'warn', processing: 'info', answered: 'ok', closed: 'muted', cancelled: 'muted' };
const STATUS_COLOR = { pending: '#d79a2c', processing: '#3f7ba6', answered: '#17845f', closed: '#c8d3ce', cancelled: '#e7ecea' };
const KB_TEXT = { draft: '草稿', pending_review: '待审核', published: '已发布', archived: '已下线' };
const KB_CLASS = { draft: 'muted', pending_review: 'warn', published: 'ok', archived: 'muted' };
const ACTION_TEXT = {
  create: '创建', update: '编辑草稿', submit: '提交审核', approve: '审核通过', reject: '驳回',
  archive: '下线', restore: '恢复为草稿', accept: '受理', answer: '答复',
  follow_up: '追问', close: '关闭', cancel: '撤销',
};
const STATUS_CN = Object.assign({}, STATUS_TEXT, KB_TEXT);
const CAT_HUES = [152, 199, 168, 32, 214, 268, 132, 348, 184, 16, 240, 62];

const NAV = {
  student: [
    ['学生服务', [['ask', '智能问答', '◎'], ['tickets', '我的工单', '▤']]],
    ['其他', [['help', '系统说明', 'ⓘ']]],
  ],
  staff: [
    ['事务处理', [['tickets', '工单处理', '▤'], ['kb', '知识库维护', '▦']]],
    ['数据与说明', [['stats', '运行数据', '◫'], ['help', '系统说明', 'ⓘ']]],
  ],
  expert: [
    ['审核与知识', [['review', '待审核', '✓'], ['kb', '知识库浏览', '▦']]],
    ['其他', [['stats', '运行数据', '◫'], ['help', '系统说明', 'ⓘ']]],
  ],
};

/* ---------------------------------------------------------------- 工具 */
const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;').replace(/'/g, '&#39;');

function toast(msg, isErr = false) {
  const el = $('#toast');
  el.textContent = msg;
  el.className = 'toast' + (isErr ? ' err' : '');
  el.hidden = false;
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.hidden = true; }, 2800);
}

async function api(path, options = {}) {
  const res = await fetch('/api' + path, { headers: { 'Content-Type': 'application/json' }, ...options });
  let data = {};
  try { data = await res.json(); } catch (e) { data = { ok: false, message: '服务返回异常（' + res.status + '）' }; }
  if (res.status === 401) { location.href = '/login'; throw new Error('未登录'); }
  return data;
}
const post = (path, body) => api(path, { method: 'POST', body: JSON.stringify(body || {}) });
const put = (path, body) => api(path, { method: 'PUT', body: JSON.stringify(body || {}) });

function openModal(html) {
  $('#modalBox').innerHTML = html;
  $('#modalMask').hidden = false;
}
function closeModal() {
  $('#modalMask').hidden = true;
  $('#modalBox').innerHTML = '';
}
function modalHead(title, sub) {
  return `<div class="modal-head">
    <div><h3>${esc(title)}</h3>${sub ? `<p class="sub">${sub}</p>` : ''}</div>
    <button class="modal-close" data-close="1" aria-label="关闭">✕</button>
  </div>`;
}
function bindClose() {
  document.querySelectorAll('[data-close]').forEach((b) => { b.onclick = closeModal; });
}
$('#modalMask').addEventListener('click', (e) => { if (e.target.id === 'modalMask') closeModal(); });
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !$('#modalMask').hidden) closeModal();
});

function catColor(id) {
  const i = state.categories.findIndex((c) => c.id === id);
  return `hsl(${CAT_HUES[(i < 0 ? 0 : i) % CAT_HUES.length]} 34% 36%)`;
}
function catBadge(name, id) {
  return `<span class="cat-badge" style="color:${catColor(id)}"><i style="width:7px;height:7px;border-radius:50%;background:currentColor;display:inline-block"></i>${esc(name)}</span>`;
}
function statusPill(status) { return `<span class="pill ${STATUS_CLASS[status] || 'muted'}">${STATUS_TEXT[status] || status}</span>`; }
function kbPill(status) { return `<span class="pill ${KB_CLASS[status] || 'muted'}">${KB_TEXT[status] || status}</span>`; }
function catOptions(selected) {
  return state.categories.map((c) => `<option value="${c.id}" ${String(c.id) === String(selected) ? 'selected' : ''}>${esc(c.name)}</option>`).join('');
}
function parseSteps(text) {
  return (text || '').split(/\n+/).map((s) => s.replace(/^\s*\d+\s*[.、)]\s*/, '').trim()).filter(Boolean);
}
function short(text, n = 46) {
  const s = (text || '').replace(/\s+/g, ' ');
  return s.length > n ? s.slice(0, n) + '…' : s;
}

/* ---------------------------------------------------------------- 初始化 */
async function init() {
  const me = await api('/me');
  if (!me.ok || !me.user) { location.href = '/login'; return; }
  state.user = me.user;
  const cats = await api('/kb/categories');
  state.categories = cats.items || [];

  renderUser();
  renderCatRow();
  await refreshBadges();
  await loadHot();
  await loadPublishedCount();
  showPane(NAV[state.user.role][0][1][0][0]);
}

function renderUser() {
  const u = state.user;
  $('#userbox').innerHTML = `
    <div class="avatar">${esc((u.display_name || '?').slice(0, 1))}</div>
    <div class="user-meta"><b>${esc(u.display_name)}</b><span>${esc(u.department || u.username)}</span></div>
    <span class="role-pill">${esc(u.role_label)}</span>
    <button class="icon-btn" id="logoutBtn" title="退出登录">⎋</button>`;
  $('#logoutBtn').onclick = async () => { await post('/logout'); location.href = '/login'; };
}

function renderNav() {
  const groups = NAV[state.user.role];
  $('#nav').innerHTML = groups.map(([label, items]) => `
    <div class="nav-group-label">${esc(label)}</div>
    ${items.map(([key, text, ico]) => {
      let badge = '';
      if (key === 'review' && state.pendingReview) badge = `<span class="count">${state.pendingReview}</span>`;
      if (key === 'tickets' && state.user.role === 'staff' && state.pendingTickets) badge = `<span class="count">${state.pendingTickets}</span>`;
      return `<button class="nav-item" data-pane="${key}">
        <span class="ico">${ico}</span><span>${esc(text)}</span>${badge}</button>`;
    }).join('')}`).join('');
  $('#nav').querySelectorAll('.nav-item').forEach((btn) => {
    btn.onclick = () => showPane(btn.dataset.pane);
  });
  document.querySelectorAll('.nav-item').forEach((b) => b.classList.toggle('active', b.dataset.pane === state.pane));
}

async function refreshBadges() {
  if (state.user.role === 'expert') {
    const d = await api('/kb/items?status=pending_review');
    state.pendingReview = (d.items || []).length;
  }
  if (state.user.role === 'staff') {
    const d = await api('/tickets?status=pending');
    state.pendingTickets = (d.items || []).length;
  }
  renderNav();
}

function showPane(pane) {
  state.pane = pane;
  document.querySelectorAll('.pane').forEach((p) => { p.hidden = true; });
  const el = $('#pane-' + pane);
  if (el) el.hidden = false;
  document.querySelectorAll('.nav-item').forEach((b) => b.classList.toggle('active', b.dataset.pane === pane));
  if (pane === 'tickets') loadTickets();
  if (pane === 'kb') loadKb();
  if (pane === 'review') loadReview();
  if (pane === 'stats') loadStats();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

/* ---------------------------------------------------------------- 问答 */
function renderCatRow() {
  const chips = [`<button class="cat-chip ${state.activeCat ? '' : 'on'}" data-cat="">全部事务</button>`]
    .concat(state.categories.map((c) => `
      <button class="cat-chip ${state.activeCat === c.id ? 'on' : ''}" data-cat="${c.id}">
        <i class="dot" style="color:${catColor(c.id)}"></i>${esc(c.name)}</button>`));
  $('#catRow').innerHTML = chips.join('');
  $('#catRow').querySelectorAll('.cat-chip').forEach((chip) => {
    chip.onclick = () => {
      state.activeCat = chip.dataset.cat ? Number(chip.dataset.cat) : null;
      renderCatRow();
      if ($('#questionInput').value.trim()) ask();
    };
  });
}

async function loadHot() {
  const data = await api('/faq/hot?limit=8');
  const list = data.items || [];
  $('#hotList').innerHTML = `<span class="label">大家常问</span>` + list.map((h) =>
    `<button class="chip" data-q="${esc(h.question)}">${esc(h.question)}</button>`).join('');
  $('#hotList').querySelectorAll('.chip').forEach((c) => {
    c.onclick = () => { $('#questionInput').value = c.dataset.q; updateCounter(); ask(); };
  });
}

async function loadPublishedCount() {
  const data = await api('/kb/items?status=published');
  const n = (data.items || []).length;
  $('#askSub').textContent = `答案来自 ${n} 条经审核发布的办事口径；命中不了会引导转人工工单。`;
}

function updateCounter() {
  const v = $('#questionInput').value;
  $('#charCount').textContent = `${v.length} / 500`;
}
$('#questionInput').addEventListener('input', updateCounter);
$('#questionInput').addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); ask(); }
});
$('#askBtn').onclick = () => ask();

async function ask(preset) {
  const question = (typeof preset === 'string' ? preset : $('#questionInput').value).trim();
  if (question.length < 2) { toast('请先输入问题', true); return; }
  $('#askBtn').disabled = true;
  $('#askBtn').textContent = '检索中…';
  try {
    const data = await post('/ask', { question, category_id: state.activeCat });
    if (!data.ok) { toast(data.message || '提问失败', true); return; }
    state.lastAsk = data;
    renderAnswer(data, question);
  } finally {
    $('#askBtn').disabled = false;
    $('#askBtn').textContent = '提问';
  }
}

function renderAnswer(data, question) {
  const area = $('#answerArea');
  const catName = state.activeCat ? (state.categories.find((c) => c.id === state.activeCat) || {}).name : '';

  if (data.safety && data.safety.triggered) {
    area.innerHTML = `
      <div class="answer-card">
        <div class="safety-card">
          <h3>这类问题需要人工帮助（${esc(data.safety.label)}）</h3>
          <p>${esc(data.safety.advice)}</p>
        </div>
        <div class="answer-actions">
          <button class="primary-btn" id="toTicketBtn">提交紧急工单</button>
          <span class="hint-line">系统已标注「${esc(data.safety.label)}」，会优先分派给事务老师</span>
        </div>
      </div>`;
    $('#toTicketBtn').onclick = () => openTicketModal(question, 'urgent');
    return;
  }

  if (!data.hit || !data.answer) {
    area.innerHTML = `
      <div class="answer-card">
        <div class="answer-top">
          <h3>暂时没有可直接回答的口径</h3>
          <span class="pill warn">未命中 · 相似度 ${Math.round((data.confidence || 0) * 100)}%</span>
          ${catName ? `<span class="pill">已按「${esc(catName)}」筛选</span>` : ''}
        </div>
        <p class="answer-text">${esc(data.tips || '')}</p>
        <p class="hint-line">可以换个说法再问一次${catName ? '，或切回"全部事务"试试' : ''}；也可以直接交给事务老师，生成工单后能在「我的工单」里跟踪进度。</p>
        <div class="answer-actions">
          <button class="primary-btn" id="toTicketBtn">转人工工单</button>
          ${catName ? '<button class="ghost-btn" id="resetCatBtn">切回全部事务</button>' : ''}
        </div>
      </div>`;
    $('#toTicketBtn').onclick = () => openTicketModal(question, 'normal');
    if ($('#resetCatBtn')) {
      $('#resetCatBtn').onclick = () => { state.activeCat = null; renderCatRow(); ask(question); };
    }
    return;
  }

  const a = data.answer;
  const steps = parseSteps(a.steps);
  const pct = Math.round((data.confidence || 0) * 100);
  area.innerHTML = `
    <div class="answer-card">
      <div class="answer-top">
        <span class="pill ok">已命中</span>
        ${catBadge(a.category, a.category_id)}
        <span class="pill">v${a.version}</span>
      </div>
      <h3 style="margin:6px 0 2px">${esc(a.title)}</h3>
      <div class="confidence">
        <div class="track"><div class="fill" style="width:${Math.max(4, pct)}%"></div></div>
        <span>匹配度 ${pct}% · 基于已发布口径</span>
      </div>
      <div class="answer-text"><p>${esc(a.answer)}</p></div>
      ${steps.length ? `<div class="timeline"><h4>办理步骤</h4>
        ${steps.map((s, i) => `<div class="step"><span class="n">${i + 1}</span><span class="t">${esc(s)}</span></div>`).join('')}
      </div>` : ''}
      <div class="meta-grid">
        <div class="meta-item"><span class="k">责任部门</span><span class="v">${esc(a.department || '—')}</span></div>
        <div class="meta-item"><span class="k">咨询渠道</span><span class="v">${esc(a.contact || '—')}</span></div>
        <div class="meta-item"><span class="k">更新时间</span><span class="v">${esc(a.updated_at)}</span></div>
      </div>
      ${(data.related || []).length ? `<div class="related"><h4>相关口径</h4>
        ${data.related.map((r) => `<a href="javascript:void(0)" data-id="${r.id}">
          <span class="arrow">›</span><span>${esc(r.title)}</span><span class="hint-line">${esc(r.category)}</span></a>`).join('')}
      </div>` : ''}
      <div class="answer-actions">
        <button class="mini-btn" id="fbYes">👍 有帮助</button>
        <button class="mini-btn" id="fbNo">没解决，转人工</button>
        <button class="mini-btn" id="copyBtn">复制答复</button>
        <span class="spacer"></span>
        <span class="hint-line">最终以责任部门最新通知为准</span>
      </div>
    </div>`;

  $('#fbYes').onclick = async () => {
    await post('/ask/feedback', { log_id: data.log_id, helpful: true });
    toast('已记录，谢谢反馈');
  };
  $('#fbNo').onclick = () => openTicketModal(question, 'normal', data.log_id);
  $('#copyBtn').onclick = () => {
    const text = [a.title, a.answer, steps.map((s, i) => `${i + 1}. ${s}`).join('\n'),
      `责任部门：${a.department || '—'}`, `更新时间：${a.updated_at}`].filter(Boolean).join('\n');
    navigator.clipboard.writeText(text).then(() => toast('已复制到剪贴板'));
  };
  area.querySelectorAll('[data-id]').forEach((link) => {
    link.onclick = () => showKbDetail(link.dataset.id);
  });
}

/* ---------------------------------------------------------------- 工单 */
function ticketFilters() {
  const opts = state.user.role === 'student'
    ? [['all', '全部'], ['processing', '处理中'], ['answered', '已答复'], ['closed', '已关闭'], ['cancelled', '已撤销']]
    : [['all', '全部'], ['pending', '待受理'], ['processing', '处理中'], ['answered', '已答复'], ['closed', '已关闭']];
  $('#ticketFilters').innerHTML = opts.map(([k, v]) =>
    `<button data-f="${k}" class="${state.ticketFilter === k ? 'on' : ''}">${v}</button>`).join('');
  $('#ticketFilters').querySelectorAll('button').forEach((b) => {
    b.onclick = () => { state.ticketFilter = b.dataset.f; loadTickets(); };
  });
  $('#ticketTitle').textContent = state.user.role === 'student' ? '我的工单' : '工单处理';
  $('#ticketSub').textContent = state.user.role === 'student'
    ? '从提交到答复、确认，每一步都可追溯'
    : '受理后答复，答复可沉淀为知识条目（仍需审核）';
}

async function loadTickets() {
  ticketFilters();
  const q = state.ticketFilter === 'all' ? '' : `?status=${state.ticketFilter}`;
  const data = await api('/tickets' + q);
  const items = data.items || [];

  if (state.user.role === 'student' && items.length) {
    const waiting = items.filter((t) => t.status === 'answered').length;
    $('#ticketBanner').innerHTML = waiting
      ? `<div class="banner">你有 <b>${waiting}</b> 张工单已答复，确认后即可关闭并评价。<span class="spacer"></span>
          <button class="mini-btn" id="bannerBtn">只看已答复</button></div>`
      : '';
    if ($('#bannerBtn')) $('#bannerBtn').onclick = () => { state.ticketFilter = 'answered'; loadTickets(); };
  } else {
    $('#ticketBanner').innerHTML = '';
  }

  if (!items.length) {
    $('#ticketList').innerHTML = `<div class="empty"><span class="big">▤</span>${
      state.user.role === 'student'
        ? '还没有工单。问答没命中或没解决时，可以一键转人工。'
        : '当前筛选下没有工单。'}</div>`;
    return;
  }

  $('#ticketList').innerHTML = items.map((t) => {
    const actions = [];
    if (state.user.role === 'staff') {
      if (t.status === 'pending') actions.push(`<button class="mini-btn primary" data-act="accept" data-id="${t.id}">受理</button>`);
      if (t.status === 'processing') actions.push(`<button class="mini-btn primary" data-act="answer" data-id="${t.id}">答复</button>`);
      if (['answered', 'closed'].includes(t.status)) actions.push(`<button class="mini-btn" data-act="to-kb" data-id="${t.id}">沉淀知识</button>`);
    }
    if (state.user.role === 'student') {
      if (t.status === 'answered') {
        actions.push(`<button class="mini-btn primary" data-act="close" data-id="${t.id}">确认解决</button>`);
        actions.push(`<button class="mini-btn" data-act="follow" data-id="${t.id}">追问</button>`);
      }
      if (['pending', 'processing'].includes(t.status)) {
        actions.push(`<button class="mini-btn danger" data-act="cancel" data-id="${t.id}">撤销</button>`);
      }
    }
    actions.push(`<button class="mini-btn" data-act="detail" data-id="${t.id}">详情</button>`);
    return `<div class="row-card tone-${STATUS_TONE[t.status]}">
      <div class="row-main">
        <div class="row-title">
          <span>${esc(t.question)}</span>
          ${statusPill(t.status)}
          ${t.priority === 'urgent' ? '<span class="pill danger">紧急</span>' : ''}
        </div>
        <div class="row-meta">
          <span>${esc(t.ticket_no)}</span><span class="sep">·</span>
          <span>${esc(t.student_name)}</span><span class="sep">·</span>
          <span>${esc(t.category_name || '未分类')}</span><span class="sep">·</span>
          <span>${esc(t.created_at)}</span>
          ${t.staff_name ? `<span class="sep">·</span><span>受理人 ${esc(t.staff_name)}</span>` : ''}
          ${t.follow_up_count ? `<span class="sep">·</span><span>追问 ${t.follow_up_count} 次</span>` : ''}
        </div>
      </div>
      <div class="row-actions">${actions.join('')}</div>
    </div>`;
  }).join('');

  $('#ticketList').querySelectorAll('[data-act]').forEach((btn) => {
    btn.onclick = () => ticketAction(btn.dataset.act, Number(btn.dataset.id));
  });
}

async function ticketAction(act, id) {
  if (act === 'detail') return showTicketDetail(id);
  if (act === 'accept') {
    const data = await post(`/tickets/${id}/accept`);
    if (data.ok) { toast('已受理，可以开始答复'); loadTickets(); refreshBadges(); }
    else toast(data.message, true);
    return;
  }
  if (act === 'answer') return openAnswerModal(id);
  if (act === 'close') return openCloseModal(id);
  if (act === 'follow') return openFollowModal(id);
  if (act === 'cancel') {
    const reason = prompt('撤销原因（会记入处理记录）', '问题已自行解决');
    if (reason === null) return;
    const data = await post(`/tickets/${id}/cancel`, { reason });
    if (data.ok) { toast('已撤销'); loadTickets(); refreshBadges(); } else toast(data.message, true);
    return;
  }
  if (act === 'to-kb') {
    const data = await post(`/tickets/${id}/to-kb`, {});
    if (data.ok) { toast('已生成知识条目草稿，需审核后才能发布'); loadTickets(); refreshBadges(); }
    else toast(data.message, true);
  }
}

function eventTimeline(events) {
  return `<div class="tl">${events.map((e, i) => {
    const flow = e.from_status
      ? `${STATUS_CN[e.from_status] || e.from_status} → ${STATUS_CN[e.to_status] || e.to_status}`
      : '';
    return `<div class="tl-item ${i === 0 ? 'strong' : ''}">
      <span class="who">${esc(e.actor_name)}</span><span class="when">${esc(e.created_at)}</span>
      <span class="what">${ACTION_TEXT[e.action] || e.action}${flow ? '（' + flow + '）' : ''}${e.note ? '：' + esc(e.note) : ''}</span>
    </div>`;
  }).join('')}</div>`;
}

async function showTicketDetail(id) {
  const data = await api(`/tickets/${id}`);
  if (!data.ok) { toast(data.message, true); return; }
  const t = data.ticket;
  openModal(`
    ${modalHead(t.question, `${esc(t.ticket_no)} · ${esc(t.student_name)} · ${esc(t.category_name || '未分类')}
      ${statusPill(t.status)} ${t.priority === 'urgent' ? '<span class="pill danger">紧急</span>' : ''}`)}
    <div class="kv" style="margin:14px 0 6px">
      <span class="k">提交时间</span><span>${esc(t.created_at)}</span>
      <span class="k">受理人</span><span>${esc(t.staff_name || '尚未受理')}</span>
      <span class="k">追问次数</span><span>${t.follow_up_count} 次</span>
      ${t.rating ? `<span class="k">满意度</span><span>${'★'.repeat(t.rating)}${'☆'.repeat(5 - t.rating)} ${esc(t.rating_comment || '')}</span>` : ''}
    </div>
    ${t.answer ? `<div class="ticket-answer"><b>事务老师答复</b><p>${esc(t.answer)}</p>
      <div class="hint-line">答复于 ${esc(t.answered_at || '')}</div></div>`
    : '<p class="hint-line" style="margin:12px 0">暂无答复，等待事务老师处理。</p>'}
    <h4 style="margin-top:18px;font-size:12.5px;color:#84938d">处理记录</h4>
    ${eventTimeline(t.events)}
    <div class="modal-foot"><button class="ghost-btn" data-close="1">关闭</button></div>`);
  bindClose();
}

function openTicketModal(question, priority = 'normal', logId = null) {
  openModal(`
    ${modalHead('转人工工单', '事务老师会在工作时间内受理，请补充便于一次性答复的信息')}
    <div class="field" style="margin-top:16px"><label>问题描述</label>
      <textarea id="tkQuestion" rows="4">${esc(question || '')}</textarea>
      <div class="help">写清时间、地点、专业年级等关键信息；不要填写身份证号等敏感信息。</div></div>
    <div class="grid-2">
      <div class="field"><label>事务分类</label><select id="tkCat"><option value="">不确定</option>${catOptions(state.activeCat)}</select></div>
      <div class="field"><label>紧急程度</label>
        <select id="tkPriority">
          <option value="normal" ${priority === 'normal' ? 'selected' : ''}>普通</option>
          <option value="urgent" ${priority === 'urgent' ? 'selected' : ''}>紧急（安全 / 危机类）</option>
        </select></div>
    </div>
    <div class="modal-foot">
      <button class="ghost-btn" data-close="1">取消</button>
      <button class="primary-btn" id="tkSubmit">提交工单</button>
    </div>`);
  bindClose();
  $('#tkSubmit').onclick = async () => {
    const data = await post('/tickets', {
      question: $('#tkQuestion').value.trim(),
      category_id: $('#tkCat').value ? Number($('#tkCat').value) : null,
      priority: $('#tkPriority').value,
      source_ask_id: logId,
    });
    if (data.ok) {
      toast('工单已提交：' + data.ticket.ticket_no);
      closeModal();
      if (state.user.role === 'student') showPane('tickets');
      refreshBadges();
    } else {
      toast(data.message, true);
    }
  };
}

async function openAnswerModal(id) {
  const data = await api(`/tickets/${id}`);
  if (!data.ok) { toast(data.message, true); return; }
  const t = data.ticket;
  openModal(`
    ${modalHead('答复工单', `${esc(t.ticket_no)} · ${esc(t.student_name)} · ${esc(t.category_name || '未分类')}`)}
    <div class="field" style="margin-top:16px"><label>学生问题</label>
      <div style="background:#f7faf9;border:1px solid #e6eeea;border-radius:10px;padding:12px 14px;font-size:13px">${esc(t.question)}</div></div>
    <div class="field"><label>答复内容</label>
      <textarea id="ansText" rows="5" placeholder="写清处理结论、依据、下一步需要学生做什么；不要承诺无法确认的结果。"></textarea>
      <div class="help">提交后学生端立即可见；若学生追问，工单会退回处理中。</div></div>
    <div class="modal-foot">
      <button class="ghost-btn" data-close="1">取消</button>
      <button class="primary-btn" id="ansSubmit">提交答复</button>
    </div>`);
  bindClose();
  $('#ansSubmit').onclick = async () => {
    const res = await post(`/tickets/${id}/answer`, { answer: $('#ansText').value.trim(), expected_status: t.status });
    if (res.ok) { toast('答复已提交，等待学生确认'); closeModal(); loadTickets(); }
    else { toast(res.message, true); if (res.current_status) loadTickets(); }
  };
}

async function openCloseModal(id) {
  let rating = 5;
  openModal(`
    ${modalHead('确认问题已解决', '确认后工单关闭，并对本次答复作出评价')}
    <div class="field" style="margin-top:16px"><label>满意度</label>
      <div class="stars" id="starRow">
        ${[1, 2, 3, 4, 5].map((n) => `<button class="star ${n <= rating ? 'on' : ''}" data-n="${n}">★</button>`).join('')}
      </div>
      <div class="help" id="starText">5 分 · 很满意，一次说清</div>
    </div>
    <div class="field"><label>补充说明（可选）</label>
      <textarea id="ratingComment" rows="3" maxlength="200" placeholder="例如：答复很快，材料清单很清楚"></textarea></div>
    <div class="modal-foot">
      <button class="ghost-btn" data-close="1">取消</button>
      <button class="primary-btn" id="closeSubmit">确认关闭</button>
    </div>`);
  bindClose();
  const texts = { 5: '5 分 · 很满意，一次说清', 4: '4 分 · 满意', 3: '3 分 · 一般', 2: '2 分 · 不太满意', 1: '1 分 · 未解决问题' };
  const paint = () => {
    document.querySelectorAll('#starRow .star').forEach((s) => s.classList.toggle('on', Number(s.dataset.n) <= rating));
    $('#starText').textContent = texts[rating];
  };
  document.querySelectorAll('#starRow .star').forEach((s) => {
    s.onclick = () => { rating = Number(s.dataset.n); paint(); };
  });
  $('#closeSubmit').onclick = async () => {
    const data = await post(`/tickets/${id}/close`, { rating, comment: $('#ratingComment').value.trim() });
    if (data.ok) { toast('已关闭，感谢评价'); closeModal(); loadTickets(); refreshBadges(); }
    else toast(data.message, true);
  };
}

function openFollowModal(id) {
  openModal(`
    ${modalHead('继续追问', '追问后工单退回「处理中」，事务老师会重新答复')}
    <div class="field" style="margin-top:16px"><label>还想补充或追问什么？</label>
      <textarea id="followText" rows="4" placeholder="例如：按你说的地点去了，窗口说要另带一张表"></textarea></div>
    <div class="modal-foot">
      <button class="ghost-btn" data-close="1">取消</button>
      <button class="primary-btn" id="followSubmit">提交追问</button>
    </div>`);
  bindClose();
  $('#followSubmit').onclick = async () => {
    const data = await post(`/tickets/${id}/follow-up`, { question: $('#followText').value.trim() });
    if (data.ok) { toast('已提交追问'); closeModal(); loadTickets(); } else toast(data.message, true);
  };
}

/* ---------------------------------------------------------------- 知识库 */
function kbFilters() {
  const opts = [['all', '全部'], ['draft', '草稿'], ['pending_review', '待审核'], ['published', '已发布'], ['archived', '已下线']];
  $('#kbFilters').innerHTML = opts.map(([k, v]) =>
    `<button data-f="${k}" class="${state.kbFilter === k ? 'on' : ''}">${v}</button>`).join('');
  $('#kbFilters').querySelectorAll('button').forEach((b) => {
    b.onclick = () => { state.kbFilter = b.dataset.f; loadKb(); };
  });
}
$('#kbSearch').addEventListener('input', (e) => {
  state.kbSearch = e.target.value.trim();
  clearTimeout(state._st);
  state._st = setTimeout(loadKb, 260);
});
$('#kbNewBtn').onclick = () => openEditor(null);

async function loadKb() {
  kbFilters();
  const params = [];
  if (state.kbFilter !== 'all') params.push('status=' + state.kbFilter);
  if (state.kbSearch) params.push('q=' + encodeURIComponent(state.kbSearch));
  const data = await api('/kb/items' + (params.length ? '?' + params.join('&') : ''));
  const items = data.items || [];
  if (!items.length) {
    $('#kbList').innerHTML = `<div class="empty"><span class="big">▦</span>没有符合条件的知识条目。</div>`;
    return;
  }
  $('#kbList').innerHTML = items.map((k) => {
    const actions = [`<button class="mini-btn" data-act="view" data-id="${k.id}">查看</button>`];
    const canWrite = state.user.role === 'staff' || state.user.role === 'expert';
    if (canWrite && k.status === 'draft') {
      actions.push(`<button class="mini-btn" data-act="edit" data-id="${k.id}">编辑</button>`);
      actions.push(`<button class="mini-btn primary" data-act="submit" data-id="${k.id}">提交审核</button>`);
    }
    if (state.user.role === 'expert' && k.status === 'pending_review') {
      actions.push(`<button class="mini-btn primary" data-act="review" data-id="${k.id}">审核</button>`);
    }
    if (canWrite && k.status === 'published') actions.push(`<button class="mini-btn danger" data-act="archive" data-id="${k.id}">下线</button>`);
    if (canWrite && k.status === 'archived') actions.push(`<button class="mini-btn" data-act="restore" data-id="${k.id}">恢复草稿</button>`);
    return `<div class="row-card tone-${k.status === 'published' ? 'ok' : k.status === 'pending_review' ? 'warn' : 'muted'}">
      <div class="row-main">
        <div class="row-title">
          <span>${esc(k.title)}</span>${kbPill(k.status)}
          <span class="pill">v${k.version}</span>
        </div>
        <div class="row-meta">
          <span>${esc(k.category_name)}</span><span class="sep">·</span>
          <span>创建人 ${esc(k.creator_name)}</span><span class="sep">·</span>
          <span>更新 ${esc(k.updated_at)}</span><span class="sep">·</span>
          <span>被问 ${k.asked_count} 次</span>
        </div>
      </div>
      <div class="row-actions">${actions.join('')}</div>
    </div>`;
  }).join('');
  $('#kbList').querySelectorAll('[data-act]').forEach((btn) => {
    btn.onclick = () => kbAction(btn.dataset.act, Number(btn.dataset.id));
  });
}

async function kbAction(act, id) {
  if (act === 'view') return showKbDetail(id);
  if (act === 'edit') return openEditor(id);
  if (act === 'submit') {
    const data = await post(`/kb/items/${id}/submit`, {});
    if (data.ok) { toast('已提交审核，等待业务审核员处理'); loadKb(); refreshBadges(); }
    else toast(data.message, true);
    return;
  }
  if (act === 'archive') {
    const note = prompt('下线原因（会记入条目变更记录）', '口径已更新，旧条目下线');
    if (note === null) return;
    const data = await post(`/kb/items/${id}/archive`, { note });
    if (data.ok) { toast('已下线，不再对外检索'); loadKb(); loadPublishedCount(); }
    else toast(data.message, true);
    return;
  }
  if (act === 'restore') {
    const data = await post(`/kb/items/${id}/restore`, { note: '恢复为草稿重新走审核' });
    if (data.ok) { toast('已恢复为草稿'); loadKb(); } else toast(data.message, true);
    return;
  }
  if (act === 'review') return openReviewModal(id);
}

async function showKbDetail(id) {
  const data = await api(`/kb/items/${id}`);
  if (!data.ok) { toast(data.message, true); return; }
  const k = data.item;
  openModal(`
    ${modalHead(k.title, `${esc(k.category_name)} ${kbPill(k.status)} <span class="pill">v${k.version}</span>
      <span class="hint-line">更新于 ${esc(k.updated_at)}</span>`)}
    ${k.answer ? `<div class="answer-text" style="margin-top:14px"><p>${esc(k.answer)}</p></div>` : ''}
    ${parseSteps(k.steps).length ? `<div class="timeline"><h4>办理步骤</h4>
      ${parseSteps(k.steps).map((s, i) => `<div class="step"><span class="n">${i + 1}</span><span class="t">${esc(s)}</span></div>`).join('')}
    </div>` : ''}
    <div class="kv" style="margin-top:14px">
      <span class="k">检索关键词</span><span>${esc(k.keywords || '—')}</span>
      <span class="k">常见问法</span><span>${esc((k.question_patterns || '').replace(/\n/g, '；') || '—')}</span>
      <span class="k">责任部门</span><span>${esc(k.department || '—')}</span>
      <span class="k">咨询渠道</span><span>${esc(k.contact || '—')}</span>
      <span class="k">依据说明</span><span>${esc(k.source_note || '—')}</span>
      ${k.review_note ? `<span class="k">审核意见</span><span>${esc(k.review_note)}</span>` : ''}
    </div>
    ${(k.events || []).length ? `<h4 style="margin-top:18px;font-size:12.5px;color:#84938d">变更记录</h4>
      ${eventTimeline(k.events)}` : ''}
    <div class="modal-foot"><button class="ghost-btn" data-close="1">关闭</button></div>`);
  bindClose();
}

async function openEditor(id) {
  let item = {
    title: '', category_id: (state.categories[0] || {}).id, question_patterns: '', keywords: '',
    answer: '', steps: '', department: '', contact: '', source_note: '',
  };
  if (id) {
    const data = await api(`/kb/items/${id}`);
    if (!data.ok) { toast(data.message, true); return; }
    item = data.item;
  }
  openModal(`
    ${modalHead(id ? '编辑知识条目' : '新建知识条目', '保存后为草稿；提交审核并通过才会对外生效')}
    <div class="grid-2" style="margin-top:16px">
      <div class="field"><label>标题</label>
        <input type="text" id="edTitle" value="${esc(item.title)}" placeholder="例如：转专业申请的流程与时间窗口"></div>
      <div class="field"><label>事务分类</label><select id="edCat">${catOptions(item.category_id)}</select></div>
    </div>
    <div class="field"><label>检索关键词（空格分隔）</label>
      <input type="text" id="edKeywords" value="${esc(item.keywords)}" placeholder="转专业 换专业 时间">
      <div class="help">关键词直接命中会显著提高匹配度，建议 3–8 个；提交审核前必填。</div></div>
    <div class="field"><label>常见问法（每行一条）</label>
      <textarea id="edPatterns" rows="3" placeholder="转专业什么时候能申请&#10;想换个专业">${esc(item.question_patterns)}</textarea></div>
    <div class="field"><label>答复内容</label>
      <textarea id="edAnswer" rows="5" placeholder="写清条件、期限、办理方式；不确定的不要编造电话与金额">${esc(item.answer)}</textarea>
      <div class="help">至少 20 字，提交审核时校验。</div></div>
    <div class="field"><label>办理步骤（可选，每条一行）</label>
      <textarea id="edSteps" rows="4">${esc(item.steps)}</textarea></div>
    <div class="grid-2">
      <div class="field"><label>责任部门</label><input type="text" id="edDept" value="${esc(item.department)}"></div>
      <div class="field"><label>咨询渠道</label><input type="text" id="edContact" value="${esc(item.contact)}"></div>
    </div>
    <div class="field"><label>依据说明</label>
      <input type="text" id="edSource" value="${esc(item.source_note)}" placeholder="例如：依据《本科教学管理规定》第三章（教学模拟整理）"></div>
    <div class="modal-foot">
      <button class="ghost-btn" data-close="1">取消</button>
      <button class="primary-btn" id="edSave">保存草稿</button>
    </div>`);
  bindClose();
  $('#edSave').onclick = async () => {
    const payload = {
      title: $('#edTitle').value.trim(),
      category_id: Number($('#edCat').value),
      keywords: $('#edKeywords').value.trim(),
      question_patterns: $('#edPatterns').value.trim(),
      answer: $('#edAnswer').value.trim(),
      steps: $('#edSteps').value.trim(),
      department: $('#edDept').value.trim(),
      contact: $('#edContact').value.trim(),
      source_note: $('#edSource').value.trim(),
    };
    const data = id ? await put(`/kb/items/${id}`, payload) : await post('/kb/items', payload);
    if (data.ok) {
      toast(id ? '草稿已更新' : '已创建草稿');
      closeModal(); loadKb(); loadPublishedCount(); refreshBadges();
    } else toast(data.message, true);
  };
}

/* ---------------------------------------------------------------- 审核 */
async function loadReview() {
  const data = await api('/kb/items?status=pending_review');
  const items = data.items || [];
  state.pendingReview = items.length;
  renderNav();
  if (!items.length) {
    $('#reviewList').innerHTML = `<div class="empty"><span class="big">✓</span>没有待审核条目。管理员提交后会出现在这里。</div>`;
    return;
  }
  $('#reviewList').innerHTML = items.map((k) => `
    <div class="row-card tone-warn">
      <div class="row-main">
        <div class="row-title"><span>${esc(k.title)}</span>${kbPill(k.status)}<span class="pill">v${k.version}</span></div>
        <div class="row-meta">
          <span>${esc(k.category_name)}</span><span class="sep">·</span>
          <span>提交人 ${esc(k.creator_name)}</span><span class="sep">·</span>
          <span>提交于 ${esc(k.updated_at)}</span>
          ${k.created_by === state.user.id ? '<span class="sep">·</span><span>本人提交，需他人审核</span>' : ''}
        </div>
      </div>
      <div class="row-actions">
        <button class="mini-btn" data-act="view" data-id="${k.id}">查看</button>
        <button class="mini-btn primary" data-act="review" data-id="${k.id}">审核</button>
      </div>
    </div>`).join('');
  $('#reviewList').querySelectorAll('[data-act]').forEach((btn) => {
    btn.onclick = () => btn.dataset.act === 'view'
      ? showKbDetail(Number(btn.dataset.id))
      : openReviewModal(Number(btn.dataset.id));
  });
}

async function openReviewModal(id) {
  const data = await api(`/kb/items/${id}`);
  if (!data.ok) { toast(data.message, true); return; }
  const k = data.item;
  openModal(`
    ${modalHead('审核：' + k.title, `${esc(k.category_name)} · 提交人 ${esc(k.creator_name)} · ${esc(k.updated_at)}`)}
    <div class="answer-text" style="margin-top:14px"><p>${esc(k.answer)}</p></div>
    ${parseSteps(k.steps).length ? `<div class="timeline"><h4>办理步骤</h4>
      ${parseSteps(k.steps).map((s, i) => `<div class="step"><span class="n">${i + 1}</span><span class="t">${esc(s)}</span></div>`).join('')}
    </div>` : ''}
    <div class="kv" style="margin-top:14px">
      <span class="k">关键词</span><span>${esc(k.keywords || '—')}</span>
      <span class="k">责任部门</span><span>${esc(k.department || '—')}</span>
      <span class="k">依据说明</span><span>${esc(k.source_note || '—')}</span>
    </div>
    <div class="field" style="margin-top:16px"><label>审核意见</label>
      <textarea id="rvNote" rows="3" placeholder="通过可不填；驳回必须写明修改要求。"></textarea></div>
    <div class="modal-foot">
      <button class="ghost-btn" data-close="1">取消</button>
      <button class="ghost-btn" id="rvReject">驳回</button>
      <button class="primary-btn" id="rvApprove">通过并发布</button>
    </div>`);
  bindClose();
  const submit = async (decision) => {
    const res = await post(`/kb/items/${id}/review`, { decision, note: $('#rvNote').value.trim() });
    if (res.ok) {
      toast(decision === 'approve' ? '已发布，学生可检索到该口径' : '已驳回，条目退回草稿');
      closeModal(); loadReview(); loadPublishedCount(); refreshBadges();
      if (state.pane === 'kb') loadKb();
    } else toast(res.message, true);
  };
  $('#rvApprove').onclick = () => submit('approve');
  $('#rvReject').onclick = () => submit('reject');
}

/* ---------------------------------------------------------------- 统计 */
function donutStyle(byStatus) {
  const total = Object.values(byStatus || {}).reduce((a, b) => a + b, 0);
  if (!total) return 'background:#edf2ef';
  let acc = 0;
  const stops = [];
  Object.entries(byStatus).forEach(([k, v]) => {
    if (!v) return;
    const from = acc / total * 100;
    acc += v;
    const to = acc / total * 100;
    stops.push(`${STATUS_COLOR[k] || '#c8d3ce'} ${from.toFixed(2)}% ${to.toFixed(2)}%`);
  });
  return `background:conic-gradient(${stops.join(',')})`;
}

function trendChart(trend) {
  const items = trend || [];
  if (!items.length) return '<p class="hint-line">暂无问答记录</p>';
  const max = Math.max(...items.map((d) => d.asks), 1);
  return `<div class="trend">${items.map((d) => {
    const h = Math.round(d.asks / max * 100);
    const hh = Math.round(d.hits / max * 100);
    return `<div class="col" title="${d.date}：提问 ${d.asks}，命中 ${d.hits}">
      <span class="val">${d.asks}</span>
      <div class="bars">
        <div class="b" style="height:${Math.max(h, 3)}%"></div>
        <div class="b hit" style="height:${Math.max(hh, 2)}%"></div>
      </div>
      <span class="lbl">${d.date.slice(5)}</span>
    </div>`;
  }).join('')}</div>
  <div class="legend" style="flex-direction:row;gap:14px;margin-top:8px;font-size:11px">
    <div><i style="background:#e3ece7"></i>提问量</div>
    <div><i style="background:#17845f"></i>命中量</div>
  </div>`;
}

async function loadStats() {
  const data = await api('/stats/overview');
  if (!data.ok) { toast(data.message, true); return; }
  const s = data.stats;
  const byStatus = s.tickets.by_status || {};
  const total = s.tickets.total || 0;
  const open = (byStatus.pending || 0) + (byStatus.processing || 0) + (byStatus.answered || 0);

  const legendRows = ['pending', 'processing', 'answered', 'closed', 'cancelled']
    .filter((k) => byStatus[k])
    .map((k) => `<div><i style="background:${STATUS_COLOR[k]}"></i>${STATUS_TEXT[k]}<span class="n">${byStatus[k]}</span></div>`)
    .join('') || '<div class="hint-line">暂无工单</div>';

  const topCats = s.top_categories || [];
  const catMax = Math.max(...topCats.map((c) => c.n), 1);
  const topItems = s.top_items || [];
  const itemMax = Math.max(...topItems.map((c) => c.asked_count), 1);

  $('#statsArea').innerHTML = `
    <div class="stat-cards">
      <div class="stat-card">
        <div class="top"><span class="k">累计提问</span><span class="ico-circle">◎</span></div>
        <div class="v">${s.asks}</div>
        <div class="note">命中率 ${(s.hit_rate * 100).toFixed(1)}%（${s.hits} 条直接答复）</div>
      </div>
      <div class="stat-card">
        <div class="top"><span class="k">工单总量</span><span class="ico-circle">▤</span></div>
        <div class="v">${total}</div>
        <div class="note">未结 ${open} 张，待受理 ${byStatus.pending || 0} 张</div>
      </div>
      <div class="stat-card">
        <div class="top"><span class="k">平均答复时长</span><span class="ico-circle">◷</span></div>
        <div class="v">${s.avg_answer_hours == null ? '—' : s.avg_answer_hours}<small>${s.avg_answer_hours == null ? '' : '小时'}</small></div>
        <div class="note">从提交到首次答复</div>
      </div>
      <div class="stat-card">
        <div class="top"><span class="k">工单满意度</span><span class="ico-circle">★</span></div>
        <div class="v">${s.avg_rating == null ? '—' : s.avg_rating}<small>${s.avg_rating == null ? '' : '/ 5'}</small></div>
        <div class="note">${s.feedback_total} 次问答反馈中 ${s.feedback_positive} 次认为有帮助</div>
      </div>
    </div>

    <div class="dash-grid">
      <div class="panel">
        <h3>工单状态分布</h3>
        <div class="donut-wrap">
          <div class="donut" style="${donutStyle(byStatus)}">
            <div class="center"><b>${total}</b><span>工单总量</span></div>
          </div>
          <div class="legend">${legendRows}</div>
        </div>
      </div>
      <div class="panel">
        <h3>近 7 天提问与命中<span class="tag">每天 0 点切分</span></h3>
        ${trendChart(s.trend)}
      </div>
    </div>

    <div class="panel" style="margin-bottom:14px">
      <h3>问答命中最多的事务分类</h3>
      ${topCats.length ? topCats.map((c) => `
        <div class="bar-row"><span class="name">${esc(c.name)}</span>
          <div class="bar-track"><div class="bar-fill" style="width:${Math.round(c.n / catMax * 100)}%"></div></div>
          <span class="bar-num">${c.n}</span></div>`).join('')
      : '<p class="hint-line">暂无命中的分类记录</p>'}
    </div>

    <div class="panel" style="margin-bottom:14px">
      <h3>被问最多的知识条目</h3>
      ${topItems.length ? topItems.map((k) => `
        <div class="bar-row"><span class="name" title="${esc(k.title)}">${esc(k.title)}</span>
          <div class="bar-track"><div class="bar-fill" style="width:${Math.round(k.asked_count / itemMax * 100)}%"></div></div>
          <span class="bar-num">${k.asked_count}</span></div>`).join('')
      : '<p class="hint-line">暂无记录</p>'}
    </div>

    <div class="panel">
      <h3>未命中问题<span class="tag">知识库补录线索</span></h3>
      ${(s.unmatched || []).length ? `<div class="issue-list">${s.unmatched.map((q) => `
        <div class="issue"><span>${esc(q.question)}</span><span class="n">出现 ${q.n} 次</span></div>`).join('')}</div>`
      : '<p class="hint-line">当前没有未命中记录</p>'}
    </div>`;
}

/* ---------------------------------------------------------------- 启动 */
init().catch((e) => {
  console.error(e);
  if (e && e.message === '未登录') return;
  toast('加载失败：' + (e && e.message ? e.message : e), true);
});
