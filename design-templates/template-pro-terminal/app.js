/**
 * Template 1: Pro Terminal Controller
 */
import { MOCK_DATASETS } from '../shared/mock-data.js';
import {
  renderOiBarChart,
  renderChangeOiBarChart,
  renderPriceLtpChart,
  renderTimeSeriesChart,
  renderMultiStrikeTimeSeriesChart,
  renderFuturesBuildupDualAxisChart
} from '../shared/responsive-charts.js';

const numFmt = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
const priceFmt = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const signFmt = (n) => (n == null ? '—' : `${n > 0 ? '+' : ''}${numFmt.format(n)}`);

let currentSymbol = 'NIFTY 50';
let currentData = MOCK_DATASETS[currentSymbol];

function renderDashboard() {
  currentData = MOCK_DATASETS[currentSymbol];
  const { instrument, spot, atm, interval, expiry, expiry_kind, rows, summary, futures, options } = currentData;

  // Header
  document.getElementById('disp-title').textContent = currentSymbol;
  document.getElementById('disp-badge').textContent = instrument.kind.toUpperCase();

  // 1. Market Overview Grid (6 cards)
  document.getElementById('market-overview-grid').innerHTML = `
    <div class="info-tile"><div class="tile-label">Spot Price</div><div class="tile-value">₹${priceFmt.format(spot)}</div><div class="tile-sub">Live Market Quote</div></div>
    <div class="info-tile atm-accent"><div class="tile-label">ATM Strike</div><div class="tile-value">${numFmt.format(atm)}</div><div class="tile-sub">Nearest ATM strike</div></div>
    <div class="info-tile"><div class="tile-label">Expiry</div><div class="tile-value">${expiry}</div><div class="tile-sub">${expiry_kind} Expiry</div></div>
    <div class="info-tile"><div class="tile-label">Strike Interval</div><div class="tile-value">${interval} pts</div><div class="tile-sub">Standard spacing</div></div>
    <div class="info-tile"><div class="tile-label">Instrument</div><div class="tile-value">${currentSymbol}</div><div class="tile-sub">${instrument.name}</div></div>
    <div class="info-tile"><div class="tile-label">Status</div><div class="tile-value" style="color:#10b981;">MARKET OPEN</div><div class="tile-sub">09:15 - 15:30 IST</div></div>
  `;

  // 2. Summary Metric Grid (6 cards)
  document.getElementById('metric-summary-grid').innerHTML = `
    <div class="info-tile call-accent"><div class="tile-label">Total Call OI</div><div class="tile-value">${numFmt.format(summary.total_call_oi)}</div><div class="tile-sub">Visible range sum</div></div>
    <div class="info-tile put-accent"><div class="tile-label">Total Put OI</div><div class="tile-value">${numFmt.format(summary.total_put_oi)}</div><div class="tile-sub">Visible range sum</div></div>
    <div class="info-tile call-accent"><div class="tile-label">Total Call Chg OI</div><div class="tile-value">${signFmt(summary.total_call_chg)}</div><div class="tile-sub">Net call addition</div></div>
    <div class="info-tile put-accent"><div class="tile-label">Total Put Chg OI</div><div class="tile-value">${signFmt(summary.total_put_chg)}</div><div class="tile-sub">Net put addition</div></div>
    <div class="info-tile blue-accent"><div class="tile-label">PCR (Total OI)</div><div class="tile-value">${summary.pcr_oi.toFixed(2)}</div><div class="tile-sub">${summary.pcr_oi >= 1 ? 'Bullish bias' : 'Bearish bias'}</div></div>
    <div class="info-tile blue-accent"><div class="tile-label">PCR (Change OI)</div><div class="tile-value">${summary.pcr_chg.toFixed(2)}</div><div class="tile-sub">Fresh flow sentiment</div></div>
  `;

  // 3. Important Strike Cards (4 cards)
  document.getElementById('important-strikes-grid').innerHTML = `
    <div class="info-tile call-accent"><div class="tile-label">Max Call OI Strike</div><div class="tile-value">${numFmt.format(summary.max_call_oi_strike)}</div><div class="tile-sub">Major Resistance Wall</div></div>
    <div class="info-tile put-accent"><div class="tile-label">Max Put OI Strike</div><div class="tile-value">${numFmt.format(summary.max_put_oi_strike)}</div><div class="tile-sub">Major Support Floor</div></div>
    <div class="info-tile call-accent"><div class="tile-label">Max Call Addition</div><div class="tile-value">${numFmt.format(summary.max_call_change_strike)}</div><div class="tile-sub">Call writing buildup</div></div>
    <div class="info-tile put-accent"><div class="tile-label">Max Put Addition</div><div class="tile-value">${numFmt.format(summary.max_put_change_strike)}</div><div class="tile-sub">Put writing buildup</div></div>
  `;

  // 4. Interpretation Banner
  document.getElementById('interpretation-banner').innerHTML = `
    <div class="interp-signal"><span class="interp-tag res">RESISTANCE</span><span>${summary.interpretation.call_resistance}</span></div>
    <div class="interp-signal"><span class="interp-tag sup">SUPPORT</span><span>${summary.interpretation.put_support}</span></div>
    <div class="interp-signal"><span class="interp-tag trend">SENTIMENT</span><span>${summary.interpretation.trend}</span></div>
  `;

  // 5. Futures Panel & Daily Snapshot
  const latestFut = futures[futures.length - 1];
  document.getElementById('futures-panel').innerHTML = `
    <div class="panel-header-kicker">
      <span>FUTURES CURRENT STATE</span>
      <span style="color:#10b981; font-weight:700;">${latestFut.classification}</span>
    </div>
    <div class="futures-stat-row">
      <div class="futures-stat-box"><span class="tile-label">Futures Price</span><b class="tile-value" style="font-size:14px;">₹${priceFmt.format(latestFut.futures_price)}</b></div>
      <div class="futures-stat-box"><span class="tile-label">Premium / Disc</span><b class="tile-value" style="font-size:14px; color:${latestFut.futures_premium >= 0 ? '#10b981' : '#ef4444'};">${signFmt(latestFut.futures_premium)}</b></div>
      <div class="futures-stat-box"><span class="tile-label">Futures OI</span><b class="tile-value" style="font-size:14px;">${numFmt.format(latestFut.futures_oi)}</b></div>
      <div class="futures-stat-box"><span class="tile-label">Daily Change OI</span><b class="tile-value" style="font-size:14px; color:#f5b942;">${signFmt(latestFut.futures_daily_change_oi)}</b></div>
    </div>
  `;

  const atmCall = options.CE[atm]?.[options.CE[atm].length - 1];
  const atmPut = options.PE[atm]?.[options.PE[atm].length - 1];

  document.getElementById('snapshot-panel').innerHTML = `
    <div class="panel-header-kicker"><span>LATEST DAILY CHANGE SNAPSHOT</span></div>
    <div class="snapshot-stat-row">
      <div class="futures-stat-box"><span class="tile-label">FUTURES</span><b class="tile-value" style="font-size:14px;">${signFmt(latestFut.futures_daily_change_oi)}</b><small style="color:#94a3b8;font-size:9px;">OI ${numFmt.format(latestFut.futures_oi)}</small></div>
      <div class="futures-stat-box"><span class="tile-label">ATM CALL (${atm} CE)</span><b class="tile-value" style="font-size:14px; color:${atmCall?.daily_change_oi >= 0 ? '#10b981' : '#ef4444'};">${signFmt(atmCall?.daily_change_oi)}</b><small style="color:#94a3b8;font-size:9px;">LTP ₹${atmCall?.ltp}</small></div>
      <div class="futures-stat-box"><span class="tile-label">ATM PUT (${atm} PE)</span><b class="tile-value" style="font-size:14px; color:${atmPut?.daily_change_oi >= 0 ? '#10b981' : '#ef4444'};">${signFmt(atmPut?.daily_change_oi)}</b><small style="color:#94a3b8;font-size:9px;">LTP ₹${atmPut?.ltp}</small></div>
    </div>
  `;

  // 6. Option Chain Table
  document.getElementById('table-title').textContent = `${rows.length} STRIKES OPTION DATA`;
  document.getElementById('option-rows').innerHTML = rows.map((r) => {
    const isAtm = r.strike_price === atm;
    const callChgCss = r.call_daily_change_oi > 0 ? 'pos-val' : r.call_daily_change_oi < 0 ? 'neg-val' : 'zero-val';
    const putChgCss = r.put_daily_change_oi > 0 ? 'pos-val' : r.put_daily_change_oi < 0 ? 'neg-val' : 'zero-val';

    return `
      <tr class="${isAtm ? 'atm-row' : ''}">
        <td>${numFmt.format(r.call_oi)}</td>
        <td class="${callChgCss}">${signFmt(r.call_daily_change_oi)}</td>
        <td>₹${priceFmt.format(r.call_ltp)}</td>
        <td class="strike-cell">${numFmt.format(r.strike_price)}${isAtm ? ' <span class="atm-pill">ATM</span>' : ''}</td>
        <td>₹${priceFmt.format(r.put_ltp)}</td>
        <td class="${putChgCss}">${signFmt(r.put_daily_change_oi)}</td>
        <td>${numFmt.format(r.put_oi)}</td>
      </tr>
    `;
  }).join('');

  // 7. Render All 10 Responsive Charts
  renderOiBarChart('chart-oi-bar', rows, atm, { title: 'OPEN INTEREST BY STRIKE (ATM ±3)' });
  renderChangeOiBarChart('chart-change-oi-bar', rows, atm, { title: 'CHANGE IN OI BY STRIKE (ATM ±3)' });
  renderPriceLtpChart('chart-ltp-scatter', rows, atm, { title: 'OPTION PRICE (LTP) BY STRIKE' });

  renderTimeSeriesChart('chart-spot-time', futures, {
    title: 'SPOT PRICE vs TIME',
    valueKey: 'spot_price',
    volumeKey: 'spot_volume',
    isPrice: true,
    hasVolume: true,
    color: '#58a6ff',
    label: 'Spot'
  });

  renderTimeSeriesChart('chart-futures-price-time', futures, {
    title: 'FUTURES PRICE vs TIME',
    valueKey: 'futures_price',
    volumeKey: 'futures_volume',
    isPrice: true,
    hasVolume: true,
    color: '#27d17f',
    label: 'Futures Price'
  });

  renderTimeSeriesChart('chart-futures-oi-time', futures, {
    title: 'FUTURES OPEN INTEREST vs TIME',
    valueKey: 'futures_oi',
    volumeKey: 'futures_volume',
    isPrice: false,
    hasVolume: true,
    color: '#a78bfa',
    label: 'Futures OI'
  });

  renderTimeSeriesChart('chart-futures-daily-change', futures, {
    title: 'FUTURES DAILY CHANGE IN OI vs TIME',
    valueKey: 'futures_daily_change_oi',
    isPrice: false,
    isDailyChange: true,
    color: '#f5b942',
    label: 'Daily Chg OI'
  });

  renderMultiStrikeTimeSeriesChart('chart-call-daily-change-time', options.CE, atm, 'CALL DAILY CHANGE IN OI vs TIME', true);
  renderMultiStrikeTimeSeriesChart('chart-put-daily-change-time', options.PE, atm, 'PUT DAILY CHANGE IN OI vs TIME', false);

  renderFuturesBuildupDualAxisChart('chart-buildup-dual-axis', futures, currentSymbol);
}

// Event Listeners
document.getElementById('sel-instrument').addEventListener('change', (e) => {
  currentSymbol = e.target.value;
  renderDashboard();
});

document.getElementById('btn-reload').addEventListener('click', () => {
  renderDashboard();
});

document.getElementById('btn-capture').addEventListener('click', () => {
  const btn = document.getElementById('btn-capture');
  btn.disabled = true;
  btn.textContent = 'Capturing live...';
  setTimeout(() => {
    btn.disabled = false;
    btn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/></svg> Capture Live Data`;
    renderDashboard();
  }, 600);
});

// View Tab Filtering
document.querySelectorAll('#view-tabs .tab-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('#view-tabs .tab-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    const view = btn.dataset.view;

    const gStrike = document.getElementById('group-strike-charts');
    const gTime = document.getElementById('group-time-charts');
    const gFutChange = document.getElementById('group-futures-change');
    const gCallPutTime = document.getElementById('group-call-put-time');
    const gBuildup = document.getElementById('group-buildup-chart');

    if (view === 'all') {
      gStrike.style.display = 'grid';
      gTime.style.display = 'grid';
      gFutChange.style.display = 'grid';
      gCallPutTime.style.display = 'grid';
      gBuildup.style.display = 'grid';
    } else if (view === 'strike') {
      gStrike.style.display = 'grid';
      gTime.style.display = 'none';
      gFutChange.style.display = 'none';
      gCallPutTime.style.display = 'none';
      gBuildup.style.display = 'none';
    } else if (view === 'time') {
      gStrike.style.display = 'none';
      gTime.style.display = 'grid';
      gFutChange.style.display = 'grid';
      gCallPutTime.style.display = 'none';
      gBuildup.style.display = 'none';
    } else if (view === 'strikes-time') {
      gStrike.style.display = 'none';
      gTime.style.display = 'none';
      gFutChange.style.display = 'none';
      gCallPutTime.style.display = 'grid';
      gBuildup.style.display = 'none';
    } else if (view === 'buildup') {
      gStrike.style.display = 'none';
      gTime.style.display = 'none';
      gFutChange.style.display = 'none';
      gCallPutTime.style.display = 'none';
      gBuildup.style.display = 'grid';
    }
  });
});

// Initial boot
renderDashboard();
