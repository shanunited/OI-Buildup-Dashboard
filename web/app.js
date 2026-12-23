import { timeChart, strikeChart, regimeChart, resetChartZoom } from './charts.js?v=20261223-theme-1';
import { enableChartFullscreen, closeChartFullscreen } from './fullscreen.js?v=20261027-fullscreen-1';
import { initializeTheme, themeColor } from './theme.js?v=1';

const $ = (id) => document.getElementById(id);
const state = { authorization: null, overview: null, history: null, timer: null, generation: 0, selection: null };
let instruments = [];
const number = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
const price = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const num = (v) => v == null || !Number.isFinite(Number(v)) ? '—' : number.format(v);
const px = (v) => v == null || !Number.isFinite(Number(v)) ? '—' : price.format(v);
const signed = (v) => v == null || !Number.isFinite(Number(v)) ? '—' : `${Number(v) > 0 ? '+' : ''}${number.format(v)}`;
const ist = (v) => v ? new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit' }).format(new Date(v)) + ' IST' : '—';

function setStatus(message, error = false) { $('status').textContent = message; $('status').classList.toggle('error', error); }
function option(label, value) { const item = document.createElement('option'); item.value = value; item.textContent = label; return item; }
async function api(path, params = {}, method = 'GET', body = null) {
  const url = new URL(path, location.origin);
  Object.entries(params).forEach(([key, value]) => Array.isArray(value) ? value.forEach((item) => url.searchParams.append(key, item)) : value != null && url.searchParams.set(key, value));
  const response = await fetch(url, { method, cache: 'no-store', headers: { Authorization: `Basic ${state.authorization}`, ...(body ? { 'Content-Type': 'application/json' } : {}) }, body: body ? JSON.stringify(body) : null });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) { if (response.status === 401) logout(); throw new Error(typeof data.detail === 'string' ? data.detail : `Request failed (HTTP ${response.status}).`); }
  return data;
}
function logout() { closeChartFullscreen(); state.generation += 1; state.authorization = state.overview = state.history = state.selection = null; clearInterval(state.timer); $('dashboard').hidden = true; $('login-view').hidden = false; $('password').value = ''; }
function filterStocks() {
  const select = $('symbol');
  const selected = select.value;
  const query = $('stock-search').value.trim().toLocaleLowerCase();
  const matches = instruments.filter((item) => `${item.symbol} ${item.name || ''}`.toLocaleLowerCase().includes(query));
  const current = instruments.find((item) => item.symbol === selected);
  const shown = current && !matches.includes(current) ? [current, ...matches] : matches;
  select.replaceChildren(...shown.map((item) => option(item.name && item.name !== item.symbol ? `${item.symbol} — ${item.name}` : item.symbol, item.symbol)));
  if (current) select.value = selected;
  $('stock-search-status').textContent = query ? `${matches.length} matching stock${matches.length === 1 ? '' : 's'}${current && !matches.includes(current) ? '; current selection retained' : ''}` : '';
}
async function loadInstruments(preferred = null) {
  const generation = ++state.generation; setStatus('Loading instruments…');
  const stock = $('kind').value === 'stock';
  $('stock-search').hidden = $('stock-search-status').hidden = !stock;
  $('stock-search').value = ''; $('stock-search-status').textContent = '';
  const { items } = await api('/api/instruments', { kind: $('kind').value }); if (generation !== state.generation) return;
  instruments = items;
  $('symbol').replaceChildren(...items.map((item) => option(item.name || item.symbol, item.symbol)));
  if (preferred && items.some((item) => item.symbol === preferred)) $('symbol').value = preferred;
  if (stock) filterStocks();
  if (!items.length) throw new Error('No instruments are available.'); await loadExpiries();
}
async function loadExpiries() {
  const generation = ++state.generation; setStatus('Loading expiries…');
  const { expiries } = await api('/api/expiries', { kind: $('kind').value, symbol: $('symbol').value }); if (generation !== state.generation) return;
  $('expiry').replaceChildren(...expiries.map((value) => option(value, value)));
  try { const saved = JSON.parse(localStorage.getItem('oi-dashboard-selection')); if (saved?.kind === $('kind').value && saved?.symbol === $('symbol').value && expiries.includes(saved.expiry)) $('expiry').value = saved.expiry; } catch {}
  if (!expiries.length) throw new Error('No current option expiry is available.'); await loadDashboard();
}
async function loadDashboard() {
  if (!state.authorization || !$('expiry').value) return; const generation = ++state.generation;
  try {
    setStatus('Refreshing live market data…');
    const overview = await api('/api/market/overview', { kind: $('kind').value, symbol: $('symbol').value, expiry: $('expiry').value, strikes: $('range').value });
    if (generation !== state.generation) return;
    const selection = `${overview.instrument.symbol}|${overview.expiry}|${$('range').value}|${$('sampling').value}`;
    if (state.selection !== selection) resetChartZoom(); state.selection = selection;
    state.overview = overview; try { localStorage.setItem('oi-dashboard-selection', JSON.stringify({ kind: $('kind').value, symbol: overview.instrument.symbol, expiry: overview.expiry })); } catch {} renderOverview(overview);
    if (state.history?.symbol !== overview.instrument.symbol || state.history?.expiry !== overview.expiry) state.history = null;
    renderHistory(state.history || { symbol: overview.instrument.symbol, expiry: overview.expiry, trading_date: overview.oi_trading_date, futures: [], options: { CE: {}, PE: {} } }, overview.atm);
    setStatus('Loading PostgreSQL history…');
    const history = await api('/api/history', { symbol: overview.instrument.symbol, expiry: overview.expiry, strikes: overview.rows.map((row) => row.strike_price), sampling_minutes: $('sampling').value });
    if (generation !== state.generation) return;
    if (history.symbol !== overview.instrument.symbol || history.expiry !== overview.expiry) throw new Error('The history response did not match the selected instrument. Please refresh.');
    state.history = history; renderHistory(history, overview.atm); if ($('analysis-archive').open) renderArchive(); setStatus('');
  } catch (error) { if (generation === state.generation) setStatus(error.message, true); }
}
function card(label, value, note = '') { return `<div class="info-card"><span>${esc(label)}</span><strong>${esc(value)}</strong><small>${esc(note)}</small></div>`; }
function metric(label, value, kind = '') { return `<div class="analytics-metric ${kind}"><span title="${esc(label)}">${esc(label)}</span><b>${esc(value)}</b></div>`; }
function renderOverview(data) {
  $('page-title').textContent = data.instrument.name || data.instrument.symbol; $('updated-at').textContent = `Updated ${ist(data.as_of)} · ${data.instrument.symbol}`;
  $('market-note').textContent = data.market_note || (data.market_open ? 'Market open. Live capture is available.' : 'Market closed. Stored snapshots remain available.'); $('capture').disabled = !data.market_open;
  $('market-cards').innerHTML = [card('Spot price', px(data.spot), data.market_open ? 'Live market price' : `Last quote · ${data.oi_trading_date || ''}`), card('ATM strike', num(data.atm), 'Nearest to spot'), card('Options expiry', data.expiry, data.expiry_kind), card('Strike interval', num(data.strike_interval), 'Points'), card('Instrument', data.instrument.symbol, data.instrument.name), card('Data retrieved', ist(data.as_of), data.market_open ? 'Live broker quote' : `OI session: ${data.oi_trading_date}`)].join('');
  const sizes = [...new Set(data.rows.flatMap((row) => [row.call_lot_size, row.put_lot_size]).filter((size) => size > 0))];
  const modeLabel = data.market_open ? 'LIVE OPTION CHAIN' : data.oi_mode === 'published_close' ? 'UPSTOX PUBLISHED CLOSING OI' : 'CLOSING OI WHERE AVAILABLE · * PROVISIONAL QUOTE';
  $('table-title').textContent = `${data.rows.length} STRIKES · ${modeLabel} · ${data.oi_trading_date} · LOTS${sizes.length === 1 ? ` · 1 lot = ${num(sizes[0])} units` : ''}`;
  $('option-rows').innerHTML = data.rows.map((row) => { const mark = (side) => !data.market_open && row[side + '_oi_mode'] !== 'published_close' ? '*' : ''; const change = (v, side) => `<span class="${v > 0 ? 'positive' : v < 0 ? 'negative' : 'muted'}">${signed(v)}${mark(side)}</span>`; return `<tr class="${row.strike_price === data.atm ? 'atm-row' : ''}"><td>${num(row.call_oi_lots)}${mark('call')}</td><td>${change(row.call_daily_change_oi_lots, 'call')}</td><td>${px(row.call_ltp)}</td><td class="strike">${num(row.strike_price)}${row.strike_price === data.atm ? ' <span class="atm-badge">ATM</span>' : ''}</td><td>${px(row.put_ltp)}</td><td>${change(row.put_daily_change_oi_lots, 'put')}</td><td>${num(row.put_oi_lots)}${mark('put')}</td></tr>`; }).join('');
}
function latestOption(series, atm) { return (series?.[String(atm)] || []).at(-1) || null; }
function renderHistory(data, atm) {
  $('updated-at').textContent = `Data checked ${ist(state.overview?.as_of)} · ${data.symbol} · Intraday charts: ${data.trading_date} IST`;
  const issues = (data.oi_conversion_issue_count || 0) + (state.overview?.oi_conversion_issue_count || 0);
  $('oi-unit-note').textContent = `All OI and OI changes are shown in lots. During trading, change uses the broker quote's previous-session OI. After trading, published Upstox closing records take priority. Intraday charts retain the observed snapshots.${issues ? ' Some OI values are unavailable because their contract lot size or source quantity could not be verified.' : ''}`;
  const broker = state.overview?.futures_display || state.overview?.futures_quote;
  const quote = broker?.symbol === data.symbol ? broker : null;
  const latest = quote || data.futures_latest || data.futures.at(-1);
  const oiValue = latest?.futures_oi_lots;
  const changeValue = latest?.futures_daily_change_oi_lots;
  const published = quote?.oi_mode === 'published_close';
  const sourceNote = published ? `Upstox published daily close for ${quote.trading_date}. Daily change = closing OI minus the previous published close (${num(quote.previous_close_oi_lots)} lots).` : quote ? `${state.overview?.market_open ? 'Live' : 'Provisional last'} Upstox quote for ${quote.trading_date}. Daily change uses broker previous-session OI (${num(quote.previous_close_oi_lots)} lots).${!state.overview?.market_open ? ' Published daily close pending.' : ''}${quote.status !== 'available' ? ' The broker quote or its previous OI is unavailable for this session.' : ''}` : 'Stored intraday snapshot. Daily change uses its recorded broker baseline.';
  const metrics = latest ? [['Spot (last quote)', px(latest.spot_price)], [published ? 'Futures closing price' : 'Futures price', px(latest.futures_price)], ['Premium / discount', px(latest.futures_premium)], [published ? 'Closing futures OI (lots)' : 'Upstox futures OI (lots)', num(oiValue)], ['Daily change OI (lots)', signed(changeValue)], [latest.data_source === 'BACKFILL' ? 'Futures volume (5 min)' : 'Futures volume (day total)', num(latest.futures_volume)], ['Futures expiry', latest.expiry], [published ? 'Closing OI date' : quote ? 'Quote retrieved' : 'Last snapshot', published ? quote.trading_date : ist(latest.timestamp)]] : [];
  $('futures-summary').innerHTML = `<div class="section-kicker">${esc(data.symbol)} · FUTURES ${published ? 'CLOSING' : 'CURRENT'} STATE${quote?.contract_symbol ? ` · ${esc(quote.contract_symbol)}` : ''}</div>${metrics.length ? `<div class="futures-metrics">${metrics.map(([label, value]) => `<div class="futures-metric"><span>${esc(label)}</span><b>${esc(value)}</b></div>`).join('')}</div>` : '<p class="muted">No stored futures snapshot for this selection yet.</p>'}<small>${esc(sourceNote)}${latest?.lot_size ? ` One futures lot = ${num(latest.lot_size)} units.` : ''}</small>`;
  const currentRow = state.overview?.instrument.symbol === data.symbol ? state.overview.rows.find((row) => Number(row.strike_price) === Number(atm)) : null;
  const optionSnapshots = [['ATM call', 'CE', 'call'], ['ATM put', 'PE', 'put']].map(([label, side, field]) => {
    if (currentRow) return [label, signed(currentRow[field + '_daily_change_oi_lots']), `${num(atm)} ${side} · ${state.overview.expiry} · ${currentRow[field + '_oi_mode'] === 'published_close' ? `Upstox closing OI ${state.overview.oi_trading_date}` : state.overview.market_open ? 'Live Upstox option chain' : 'Provisional last option quote'} · OI ${num(currentRow[field + '_oi_lots'])} lots`];
    const point = latestOption(data.options[side], atm);
    return [label, point ? signed(point.daily_change_oi_lots) : 'Unavailable', point ? `${num(point.strike_price)} ${point.option_type} · ${ist(point.timestamp)}` : 'No stored option snapshot'];
  });
  const snapshots = [['Futures', signed(changeValue), latest ? `${quote?.contract_symbol || data.symbol} · ${latest.expiry} · OI ${num(oiValue)} lots · ${published ? `Upstox published close ${quote.trading_date}` : quote ? 'Upstox quote' : 'stored snapshot'}` : 'Waiting for a valid snapshot'], ...optionSnapshots];
  $('daily-snapshot').innerHTML = `<div class="section-kicker">LATEST DAILY CHANGE OI (LOTS) · ${esc(data.symbol)}</div><div class="snapshot-grid">${snapshots.map(([label, value, note]) => `<div class="snapshot-item"><span>${esc(label)}</span><b>${esc(value)}</b><small>${esc(note)}</small></div>`).join('')}</div>`;
  const f = data.futures || [];
  timeChart('price-chart', 'SPOT & FUTURES PRICE vs TIME', [
    { label: 'Spot', color: '#58a6ff', field: 'spot_price' },
    { label: 'Futures', color: '#27d17f', field: 'futures_price' },
  ], f);
  timeChart('futures-change-chart', 'INTRADAY FUTURES DAILY CHANGE IN OI (LOTS)', [{ label: 'Daily change OI', color: '#f5b942', field: 'futures_daily_change_oi_lots' }], f, { zero: true });
  [['CE', 'call-chart', 'INTRADAY CALL DAILY CHANGE IN OI (LOTS)'], ['PE', 'put-chart', 'INTRADAY PUT DAILY CHANGE IN OI (LOTS)']].forEach(([side, id, title]) => {
    const palette = ['#58a6ff', '#27d17f', '#f5b942', '#ff6675', '#a78bfa', '#22d3ee', '#fb923c'];
    const series = Object.entries(data.options[side] || {}).sort((a, b) => Number(a[0]) - Number(b[0])).map(([strike, points], index) => ({ label: `${strike} ${side}${Number(strike) === atm ? ' · ATM' : ''}`, color: palette[index % palette.length], field: 'daily_change_oi_lots', points }));
    timeChart(id, title, series, null, { zero: true, legendContext: `${$('kind').value}|${$('symbol').value}|${$('expiry').value}|${side}` });
  });
}
function renderArchive() {
  if (!$('analysis-archive').open || !state.overview) return;
  const { rows, atm, analytics_lots: a = {} } = state.overview;
  const oiLabel = state.overview.market_open ? 'LIVE' : state.overview.oi_mode === 'published_close' ? 'PUBLISHED CLOSING' : 'AFTER-MARKET';
  $('live-analytics').innerHTML = `<div class="section-kicker">${oiLabel} OPTION ANALYTICS · OI IN LOTS</div><div class="analytics-grid">${[
    metric('Call OI', num(a.call_oi), 'call'), metric('Put OI', num(a.put_oi), 'put'), metric('Call Δ OI', signed(a.call_daily_change_oi), 'call'), metric('Put Δ OI', signed(a.put_daily_change_oi), 'put'), metric('PCR · OI', a.pcr_oi == null ? '—' : Number(a.pcr_oi).toFixed(2)), metric('PCR · change OI', a.pcr_change_oi == null ? '—' : Number(a.pcr_change_oi).toFixed(2)),
    metric('Max call OI strike', num(a.max_call_oi_strike), 'call'), metric('Max put OI strike', num(a.max_put_oi_strike), 'put'), metric('Max call Δ OI strike', num(a.max_call_change_strike), 'call'), metric('Max put Δ OI strike', num(a.max_put_change_strike), 'put'),
  ].join('')}</div>`;
  strikeChart('change-profile-chart', `${oiLabel} CHANGE IN OI (LOTS) BY STRIKE`, rows, atm, [{ label: 'Call', field: 'call_daily_change_oi_lots', color: '#27d17f' }, { label: 'Put', field: 'put_daily_change_oi_lots', color: '#ff6675' }]);
  strikeChart('oi-profile-chart', `${oiLabel} OPEN INTEREST (LOTS) BY STRIKE`, rows, atm, [{ label: 'Call', field: 'call_oi_lots', color: '#27d17f' }, { label: 'Put', field: 'put_oi_lots', color: '#ff6675' }]);
  strikeChart('price-profile-chart', 'LIVE OPTION PRICE BY STRIKE', rows, atm, [{ label: 'Call LTP', field: 'call_ltp', color: '#58a6ff' }, { label: 'Put LTP', field: 'put_ltp', color: '#ff6675' }], 'line');
  if (state.history) {
    regimeChart(state.history.futures_history || []);
    const rolling = state.history.futures_rolling || [];
    timeChart('futures-rolling-chart', `FUTURES ${$('sampling').value}-MIN ROLLING Δ OI (LOTS)`, [{ label: 'Rolling Δ OI', color: '#a78bfa', field: 'delta_oi_lots' }], rolling, { zero: true });
    const target = $('option-positioning'); target.innerHTML = '<div class="chart-title">OPTION POSITIONING · LATEST WINDOW · OI IN LOTS</div>';
    const latest = Object.values(state.history.options_rolling || {}).flatMap((byStrike) => Object.values(byStrike)).map((series) => series.at(-1)).filter(Boolean).sort((x, y) => Math.abs(y.delta_oi_lots || 0) - Math.abs(x.delta_oi_lots || 0));
    target.insertAdjacentHTML('beforeend', latest.length ? `<div class="positioning-grid">${latest.map((p) => `<div class="positioning-card ${Number(p.strike_price) === atm ? 'atm-position' : ''}"><b style="color:${esc(themeColor(p.positioning_color || '#cbd5e1'))}">${esc(p.positioning || 'Unclassified')}</b><span>${esc(`${num(p.strike_price)} ${p.option_type}`)}</span><small>Δ OI ${esc(signed(p.delta_oi_lots))} lots · price ${esc(signed(p.price_change))}</small></div>`).join('')}</div>` : '<div class="chart-empty">No stored data available for this selection</div>');
    enableChartFullscreen(target);
  }
}
function updateTimer() { clearInterval(state.timer); const seconds = Number($('refresh-rate').value); if (seconds) state.timer = setInterval(loadDashboard, seconds * 1000); }
initializeTheme(() => {
  if (state.overview) {
    renderHistory(state.history || { symbol: state.overview.instrument.symbol, expiry: state.overview.expiry, trading_date: state.overview.oi_trading_date, futures: [], options: { CE: {}, PE: {} } }, state.overview.atm);
    renderArchive();
  }
});
$('login-form').addEventListener('submit', async (event) => { event.preventDefault(); $('login-error').textContent = ''; const credentials = new TextEncoder().encode(`${$('username').value}:${$('password').value}`); state.authorization = btoa(Array.from(credentials, (byte) => String.fromCharCode(byte)).join('')); try { let saved = null; try { saved = JSON.parse(localStorage.getItem('oi-dashboard-selection')); } catch {} if (saved?.kind === 'stock' || saved?.kind === 'index') $('kind').value = saved.kind; await loadInstruments(saved?.symbol || 'NIFTY 50'); $('login-view').hidden = true; $('dashboard').hidden = false; if (state.overview) renderOverview(state.overview); if (state.history && state.overview) renderHistory(state.history, state.overview.atm); updateTimer(); } catch (error) { $('login-error').textContent = error.message; state.authorization = null; } });
$('kind').addEventListener('change', () => loadInstruments().catch((error) => setStatus(error.message, true)));
$('stock-search').addEventListener('input', filterStocks);
$('symbol').addEventListener('change', () => loadExpiries().catch((error) => setStatus(error.message, true)));
$('expiry').addEventListener('change', loadDashboard); $('range').addEventListener('change', loadDashboard); $('sampling').addEventListener('change', loadDashboard); $('refresh-rate').addEventListener('change', updateTimer); $('reload').addEventListener('click', loadDashboard); $('logout').addEventListener('click', logout);
$('toggle-filters').addEventListener('click', () => { const open = document.querySelector('.sidebar').classList.toggle('filters-open'); $('toggle-filters').setAttribute('aria-expanded', String(open)); $('toggle-filters').textContent = open ? 'Hide filters' : 'Show filters'; });
$('analysis-archive').addEventListener('toggle', () => { if ($('analysis-archive').open) requestAnimationFrame(renderArchive); });
$('backfill-today').addEventListener('click', async () => {
  const button = $('backfill-today'); button.disabled = true; setStatus('Pulling today’s missing 5-minute candles from Upstox…');
  try {
    const result = await api('/api/backfill/today', {}, 'POST', {
      kind: $('kind').value,
      symbol: $('symbol').value,
      expiry: $('expiry').value,
      strikes: Number($('range').value),
    });
    await loadDashboard();
    setStatus(result.futures_rows || result.option_rows
      ? `Pulled ${result.trading_date}: ${result.futures_rows} futures and ${result.option_rows} option snapshots stored (${result.attempted_missing_slots} missing time slots checked).`
      : `No new snapshots were added for ${result.trading_date}; today’s available slots were already filled or Upstox had no candles.`);
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    button.disabled = false;
  }
});
$('capture').addEventListener('click', async () => { $('capture').disabled = true; setStatus('Capturing live data…'); try { const result = await api('/api/capture', {}, 'POST', { kind: $('kind').value, symbol: $('symbol').value }); setStatus(`Captured ${result.futures_rows} futures and ${result.option_rows} option records.`); await loadDashboard(); } catch (error) { setStatus(error.message, true); if (state.overview?.market_open) $('capture').disabled = false; } });
