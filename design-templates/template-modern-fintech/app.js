/**
 * Template 2: Modern FinTech Glass & Cards Controller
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

let activeSymbol = 'NIFTY 50';

function updateFinTechUI() {
  const data = MOCK_DATASETS[activeSymbol];
  const { instrument, spot, atm, interval, expiry, expiry_kind, rows, summary, futures, options } = data;

  // Banner
  document.getElementById('hero-symbol').textContent = activeSymbol;
  document.getElementById('hero-price').textContent = `₹${priceFmt.format(spot)}`;

  // Overview 6 Cards
  document.getElementById('market-overview-cards').innerHTML = `
    <div class="fintech-metric-card"><div class="metric-kicker">Spot Quote</div><div class="metric-big">₹${priceFmt.format(spot)}</div><div class="metric-subtext">Underlying Spot</div></div>
    <div class="fintech-metric-card atm-glow"><div class="metric-kicker">ATM Strike</div><div class="metric-big">${numFmt.format(atm)}</div><div class="metric-subtext">Nearest Pin</div></div>
    <div class="fintech-metric-card"><div class="metric-kicker">Expiry</div><div class="metric-big">${expiry}</div><div class="metric-subtext">${expiry_kind} Contract</div></div>
    <div class="fintech-metric-card"><div class="metric-kicker">Interval</div><div class="metric-big">${interval} pts</div><div class="metric-subtext">Strike Spacing</div></div>
    <div class="fintech-metric-card blue-glow"><div class="metric-kicker">Type</div><div class="metric-big">${instrument.kind.toUpperCase()}</div><div class="metric-subtext">${instrument.name}</div></div>
    <div class="fintech-metric-card"><div class="metric-kicker">Session</div><div class="metric-big" style="color:#10b981;">OPEN</div><div class="metric-subtext">09:15 - 15:30 IST</div></div>
  `;

  // Summary Metrics 6 Cards
  document.getElementById('summary-metrics-cards').innerHTML = `
    <div class="fintech-metric-card call-glow"><div class="metric-kicker">Total Call OI</div><div class="metric-big">${numFmt.format(summary.total_call_oi)}</div><div class="metric-subtext">Accumulated calls</div></div>
    <div class="fintech-metric-card put-glow"><div class="metric-kicker">Total Put OI</div><div class="metric-big">${numFmt.format(summary.total_put_oi)}</div><div class="metric-subtext">Accumulated puts</div></div>
    <div class="fintech-metric-card call-glow"><div class="metric-kicker">Total Call Chg</div><div class="metric-big">${signFmt(summary.total_call_chg)}</div><div class="metric-subtext">Net intraday call shift</div></div>
    <div class="fintech-metric-card put-glow"><div class="metric-kicker">Total Put Chg</div><div class="metric-big">${signFmt(summary.total_put_chg)}</div><div class="metric-subtext">Net intraday put shift</div></div>
    <div class="fintech-metric-card blue-glow"><div class="metric-kicker">PCR (Total OI)</div><div class="metric-big">${summary.pcr_oi.toFixed(2)}</div><div class="metric-subtext">${summary.pcr_oi >= 1 ? 'Bullish sentiment' : 'Bearish sentiment'}</div></div>
    <div class="fintech-metric-card blue-glow"><div class="metric-kicker">PCR (Day Chg)</div><div class="metric-big">${summary.pcr_chg.toFixed(2)}</div><div class="metric-subtext">Fresh additions ratio</div></div>
  `;

  // Key Levels 4 Cards
  document.getElementById('key-levels-cards').innerHTML = `
    <div class="fintech-metric-card call-glow"><div class="metric-kicker">Max Call OI (Wall)</div><div class="metric-big">${numFmt.format(summary.max_call_oi_strike)}</div><div class="metric-subtext">Major Resistance Zone</div></div>
    <div class="fintech-metric-card put-glow"><div class="metric-kicker">Max Put OI (Floor)</div><div class="metric-big">${numFmt.format(summary.max_put_oi_strike)}</div><div class="metric-subtext">Major Support Zone</div></div>
    <div class="fintech-metric-card call-glow"><div class="metric-kicker">Max Call Addition</div><div class="metric-big">${numFmt.format(summary.max_call_change_strike)}</div><div class="metric-subtext">Active writing above ATM</div></div>
    <div class="fintech-metric-card put-glow"><div class="metric-kicker">Max Put Addition</div><div class="metric-big">${numFmt.format(summary.max_put_change_strike)}</div><div class="metric-subtext">Active writing below ATM</div></div>
  `;

  // Sentiment Callout
  document.getElementById('sentiment-callout').innerHTML = `
    <div style="font-size:12px;"><b style="color:var(--call-color);">RESISTANCE:</b> ${summary.interpretation.call_resistance}</div>
    <div style="font-size:12px;"><b style="color:var(--put-color);">SUPPORT:</b> ${summary.interpretation.put_support}</div>
    <div style="font-size:12px;"><b style="color:var(--atm-color);">OUTLOOK:</b> ${summary.interpretation.trend}</div>
  `;

  // Option Chain Rows
  document.getElementById('fintech-table-rows').innerHTML = rows.map((r) => {
    const isAtm = r.strike_price === atm;
    const callCss = r.call_daily_change_oi > 0 ? 'pos-val' : r.call_daily_change_oi < 0 ? 'neg-val' : 'zero-val';
    const putCss = r.put_daily_change_oi > 0 ? 'pos-val' : r.put_daily_change_oi < 0 ? 'neg-val' : 'zero-val';

    return `
      <tr class="${isAtm ? 'atm-row' : ''}">
        <td>${numFmt.format(r.call_oi)}</td>
        <td class="${callCss}">${signFmt(r.call_daily_change_oi)}</td>
        <td>₹${priceFmt.format(r.call_ltp)}</td>
        <td class="strike-col">${numFmt.format(r.strike_price)}${isAtm ? ' <span class="atm-pill">ATM</span>' : ''}</td>
        <td>₹${priceFmt.format(r.put_ltp)}</td>
        <td class="${putCss}">${signFmt(r.put_daily_change_oi)}</td>
        <td>${numFmt.format(r.put_oi)}</td>
      </tr>
    `;
  }).join('');

  // Charts
  renderOiBarChart('card-oi-bar', rows, atm, { title: 'OPEN INTEREST BY STRIKE (CALL vs PUT)' });
  renderChangeOiBarChart('card-change-oi-bar', rows, atm, { title: 'CHANGE IN OI (DAILY NET ADDITIONS)' });
  renderPriceLtpChart('card-ltp-scatter', rows, atm, { title: 'OPTION PREMIUM (LTP) BY STRIKE' });

  renderTimeSeriesChart('card-spot-time', futures, {
    title: 'SPOT INTRADAY PRICE & VOLUME',
    valueKey: 'spot_price',
    volumeKey: 'spot_volume',
    isPrice: true,
    hasVolume: true,
    color: '#58a6ff',
    label: 'Spot Price'
  });

  renderTimeSeriesChart('card-futures-price-time', futures, {
    title: 'FUTURES INTRADAY PRICE & VOLUME',
    valueKey: 'futures_price',
    volumeKey: 'futures_volume',
    isPrice: true,
    hasVolume: true,
    color: '#27d17f',
    label: 'Futures Price'
  });

  renderTimeSeriesChart('card-futures-oi-time', futures, {
    title: 'FUTURES OPEN INTEREST & VOLUME',
    valueKey: 'futures_oi',
    volumeKey: 'futures_volume',
    isPrice: false,
    hasVolume: true,
    color: '#a78bfa',
    label: 'Futures OI'
  });

  renderTimeSeriesChart('card-futures-daily-change', futures, {
    title: 'FUTURES DAILY CHANGE IN OI vs TIME',
    valueKey: 'futures_daily_change_oi',
    isPrice: false,
    isDailyChange: true,
    color: '#f5b942',
    label: 'Futures Daily Chg OI'
  });

  renderMultiStrikeTimeSeriesChart('card-call-strikes-time', options.CE, atm, 'CALL DAILY CHANGE IN OI (ALL STRIKES)', true);
  renderMultiStrikeTimeSeriesChart('card-put-strikes-time', options.PE, atm, 'PUT DAILY CHANGE IN OI (ALL STRIKES)', false);

  renderFuturesBuildupDualAxisChart('card-dual-axis-buildup', futures, activeSymbol);
}

document.getElementById('fintech-symbol').addEventListener('change', (e) => {
  activeSymbol = e.target.value;
  updateFinTechUI();
});

document.getElementById('btn-live-capture').addEventListener('click', () => {
  const btn = document.getElementById('btn-live-capture');
  btn.disabled = true;
  btn.textContent = 'Capturing...';
  setTimeout(() => {
    btn.disabled = false;
    btn.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="3"/></svg> Capture Live`;
    updateFinTechUI();
  }, 600);
});

// Init
updateFinTechUI();
