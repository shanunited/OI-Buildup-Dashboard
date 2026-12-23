/**
 * Template 3: Buildup Focus Controller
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

let selectedSym = 'NIFTY 50';

function updateBuildupDashboard() {
  const data = MOCK_DATASETS[selectedSym];
  const { spot, atm, rows, summary, futures, options } = data;
  const latestFut = futures[futures.length - 1];

  // Update regime pill
  const pill = document.getElementById('live-regime-pill');
  const regText = document.getElementById('regime-text');
  regText.textContent = latestFut.classification.toUpperCase();

  pill.className = 'regime-pill ' + latestFut.classification.toLowerCase().replace(/\s+/g, '-');

  // Mini Key metrics
  document.getElementById('mini-key-metrics').innerHTML = `
    <div class="mini-tile"><span>Spot Price</span><b>₹${priceFmt.format(spot)}</b></div>
    <div class="mini-tile"><span>Futures OI</span><b>${numFmt.format(latestFut.futures_oi)}</b></div>
    <div class="mini-tile"><span>PCR (OI)</span><b style="color:${summary.pcr_oi >= 1 ? '#10b981' : '#ef4444'}">${summary.pcr_oi.toFixed(2)}</b></div>
    <div class="mini-tile"><span>Daily Chg OI</span><b style="color:#f5b942">${signFmt(latestFut.futures_daily_change_oi)}</b></div>
  `;

  // Option Chain
  document.getElementById('buildup-table-rows').innerHTML = rows.map((r) => {
    const isAtm = r.strike_price === atm;
    const callCss = r.call_daily_change_oi > 0 ? '#10b981' : '#ef4444';
    const putCss = r.put_daily_change_oi > 0 ? '#10b981' : '#ef4444';

    return `
      <tr style="border-bottom:1px solid #162032; ${isAtm ? 'background:rgba(245,185,66,0.08);' : ''}">
        <td style="padding:7px 8px;">${numFmt.format(r.call_oi)}</td>
        <td style="padding:7px 8px; color:${callCss};">${signFmt(r.call_daily_change_oi)}</td>
        <td style="padding:7px 8px;">₹${priceFmt.format(r.call_ltp)}</td>
        <td style="padding:7px 8px; text-align:center; color:${isAtm ? '#f5b942' : '#58a6ff'}; font-weight:700;">${numFmt.format(r.strike_price)}${isAtm ? ' ATM' : ''}</td>
        <td style="padding:7px 8px;">₹${priceFmt.format(r.put_ltp)}</td>
        <td style="padding:7px 8px; color:${putCss};">${signFmt(r.put_daily_change_oi)}</td>
        <td style="padding:7px 8px;">${numFmt.format(r.put_oi)}</td>
      </tr>
    `;
  }).join('');

  // Left column charts
  renderOiBarChart('strike-oi-container', rows, atm, { title: 'TOTAL OPEN INTEREST (STRIKE COMPARISON)' });
  renderChangeOiBarChart('strike-change-oi-container', rows, atm, { title: 'DAILY CHANGE IN OI (WRITING vs UNWINDING)' });
  renderPriceLtpChart('strike-ltp-container', rows, atm, { title: 'OPTION STRIKE PREMIUMS (LTP)' });

  // Right column charts
  renderFuturesBuildupDualAxisChart('dual-axis-box', futures, selectedSym);

  renderTimeSeriesChart('futures-daily-change-box', futures, {
    title: 'FUTURES DAILY CHANGE OI TRAJECTORY',
    valueKey: 'futures_daily_change_oi',
    isPrice: false,
    isDailyChange: true,
    color: '#f5b942',
    label: 'Daily Chg OI'
  });

  renderMultiStrikeTimeSeriesChart('call-overlay-box', options.CE, atm, 'CALL DAILY CHANGE OVER TIME (STRIKES)', true);
  renderMultiStrikeTimeSeriesChart('put-overlay-box', options.PE, atm, 'PUT DAILY CHANGE OVER TIME (STRIKES)', false);

  renderTimeSeriesChart('spot-time-box', futures, {
    title: 'SPOT INTRADAY TIME SERIES',
    valueKey: 'spot_price',
    volumeKey: 'spot_volume',
    isPrice: true,
    hasVolume: true,
    color: '#58a6ff',
    label: 'Spot'
  });

  renderTimeSeriesChart('futures-time-box', futures, {
    title: 'FUTURES INTRADAY TIME SERIES',
    valueKey: 'futures_price',
    volumeKey: 'futures_volume',
    isPrice: true,
    hasVolume: true,
    color: '#27d17f',
    label: 'Futures'
  });
}

document.getElementById('buildup-symbol').addEventListener('change', (e) => {
  selectedSym = e.target.value;
  updateBuildupDashboard();
});

// Init
updateBuildupDashboard();
