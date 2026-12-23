/**
 * High-Performance Responsive Chart Engine (Zero Dependencies)
 * Replicates 100% of Streamlit Plotly charts with instant responsiveness & ResizeObserver
 */

const CALL_COLOR = '#27d17f';
const PUT_COLOR = '#ff5567';
const ATM_COLOR = '#f5b942';
const BLUE_COLOR = '#58a6ff';
const PURPLE_COLOR = '#a78bfa';
const VOLUME_COLOR = 'rgba(148, 163, 184, 0.22)';
const ZERO_LINE_COLOR = '#475569';
const GRID_COLOR = '#1e293b';

const STRIKE_PALETTE = ['#58a6ff', '#27d17f', '#f5b942', '#ff5567', '#a78bfa', '#22d3ee', '#fb923c'];

const REGIME_COLORS = {
  'Long Buildup': '#10b981',
  'Short Buildup': '#ef4444',
  'Short Covering': '#06b6d4',
  'Long Unwinding': '#f59e0b'
};

const numberFmt = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
const priceFmt = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const signFmt = (n) => (n == null ? '—' : `${n > 0 ? '+' : ''}${numberFmt.format(n)}`);

function formatTime(isoStr) {
  if (!isoStr) return '';
  const d = new Date(isoStr);
  return d.toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit' }) + ' IST';
}

function shortTime(isoStr) {
  if (!isoStr) return '';
  const d = new Date(isoStr);
  return d.toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit' });
}

// Global registry to prevent duplicate observers on containers
const observerMap = new WeakMap();

function attachResizeObserver(container, renderFn) {
  if (observerMap.has(container)) {
    observerMap.get(container).disconnect();
  }
  let rafId = null;
  const ro = new ResizeObserver(() => {
    cancelAnimationFrame(rafId);
    rafId = requestAnimationFrame(() => {
      renderFn();
    });
  });
  ro.observe(container);
  observerMap.set(container, ro);
}

/**
 * 1. Strike-based Grouped Bar Chart for Open Interest
 */
export function renderOiBarChart(containerId, rows, atm, options = {}) {
  const container = document.getElementById(containerId);
  if (!container || !rows || !rows.length) return;

  function draw() {
    const width = Math.max(container.clientWidth || 320, 280);
    const height = options.height || 260;
    const margin = { top: 38, right: 18, bottom: 38, left: width < 420 ? 45 : 62 };
    const chartW = width - margin.left - margin.right;
    const chartH = height - margin.top - margin.bottom;

    const strikes = rows.map(r => r.strike_price);
    const maxVal = Math.max(...rows.flatMap(r => [r.call_oi || 0, r.put_oi || 0]), 100);

    const yScale = (v) => margin.top + chartH - (v / maxVal) * chartH;
    const groupW = chartW / strikes.length;
    const barW = Math.max(Math.min((groupW - 6) / 2, 24), 4);

    let svg = `<svg viewBox="0 0 ${width} ${height}" class="chart-svg" style="width:100%;height:${height}px;display:block;">
      <defs>
        <linearGradient id="callGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#27d17f" stop-opacity="0.95"/>
          <stop offset="100%" stop-color="#15803d" stop-opacity="0.75"/>
        </linearGradient>
        <linearGradient id="putGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#ff5567" stop-opacity="0.95"/>
          <stop offset="100%" stop-color="#b91c1c" stop-opacity="0.75"/>
        </linearGradient>
      </defs>`;

    // Y Grid lines (4 intervals)
    for (let i = 0; i <= 4; i++) {
      const v = (maxVal / 4) * i;
      const y = yScale(v);
      svg += `<line x1="${margin.left}" y1="${y}" x2="${width - margin.right}" y2="${y}" stroke="${GRID_COLOR}" stroke-dasharray="2 3"/>
        <text x="${margin.left - 8}" y="${y + 4}" fill="#94a3b8" font-size="10" text-anchor="end" font-family="monospace">${numberFmt.format(v)}</text>`;
    }

    // Bars & X labels
    rows.forEach((r, idx) => {
      const groupX = margin.left + idx * groupW + groupW / 2;
      const callX = groupX - barW - 1;
      const putX = groupX + 1;

      const callH = (r.call_oi / maxVal) * chartH;
      const putH = (r.put_oi / maxVal) * chartH;

      const isAtm = r.strike_price === atm;

      // Group highlight if ATM
      if (isAtm) {
        svg += `<rect x="${groupX - groupW/2 + 2}" y="${margin.top}" width="${groupW - 4}" height="${chartH}" fill="rgba(245, 185, 66, 0.07)" rx="4"/>
          <line x1="${groupX}" y1="${margin.top - 12}" x2="${groupX}" y2="${margin.top + chartH}" stroke="${ATM_COLOR}" stroke-width="1.8" stroke-dasharray="3 3"/>
          <text x="${groupX}" y="${margin.top - 16}" fill="${ATM_COLOR}" font-size="10" font-weight="700" text-anchor="middle">ATM</text>`;
      }

      svg += `<rect x="${callX}" y="${yScale(r.call_oi)}" width="${barW}" height="${callH}" fill="url(#callGrad)" rx="3" class="chart-bar" data-tip="Call OI: ${numberFmt.format(r.call_oi)} | Strike ${r.strike_price}"/>`;
      svg += `<rect x="${putX}" y="${yScale(r.put_oi)}" width="${barW}" height="${putH}" fill="url(#putGrad)" rx="3" class="chart-bar" data-tip="Put OI: ${numberFmt.format(r.put_oi)} | Strike ${r.strike_price}"/>`;

      // X Label
      svg += `<text x="${groupX}" y="${height - 12}" fill="${isAtm ? ATM_COLOR : '#cbd5e1'}" font-size="${width < 450 ? '9' : '11'}" font-weight="${isAtm ? '700' : '500'}" text-anchor="middle" font-family="monospace">${r.strike_price}</text>`;
    });

    // Zero baseline
    svg += `<line x1="${margin.left}" y1="${margin.top + chartH}" x2="${width - margin.right}" y2="${margin.top + chartH}" stroke="${ZERO_LINE_COLOR}" stroke-width="1.2"/>`;
    svg += `</svg>`;

    container.innerHTML = `
      <div class="chart-card-header">
        <div class="chart-title">${options.title || 'OPEN INTEREST (ATM ±3)'}</div>
        <div class="chart-legend">
          <span class="legend-item"><i style="background:${CALL_COLOR}"></i>Call OI</span>
          <span class="legend-item"><i style="background:${PUT_COLOR}"></i>Put OI</span>
          <span class="legend-item"><i style="background:${ATM_COLOR}"></i>ATM</span>
        </div>
      </div>
      <div class="chart-stage" style="position:relative;">${svg}<div class="chart-tooltip"></div></div>
    `;

    setupTooltipEvents(container);
  }

  draw();
  attachResizeObserver(container, draw);
}

/**
 * 2. Strike-based Grouped Bar Chart for Change in Open Interest
 */
export function renderChangeOiBarChart(containerId, rows, atm, options = {}) {
  const container = document.getElementById(containerId);
  if (!container || !rows || !rows.length) return;

  function draw() {
    const width = Math.max(container.clientWidth || 320, 280);
    const height = options.height || 260;
    const margin = { top: 38, right: 18, bottom: 38, left: width < 420 ? 45 : 62 };
    const chartW = width - margin.left - margin.right;
    const chartH = height - margin.top - margin.bottom;

    const strikes = rows.map(r => r.strike_price);
    const vals = rows.flatMap(r => [r.call_daily_change_oi || 0, r.put_daily_change_oi || 0]);
    const maxVal = Math.max(...vals, 10);
    const minVal = Math.min(...vals, -10);
    const absMax = Math.max(Math.abs(maxVal), Math.abs(minVal)) * 1.15;

    const zeroY = margin.top + chartH / 2;
    const yScale = (v) => zeroY - (v / absMax) * (chartH / 2);
    const groupW = chartW / strikes.length;
    const barW = Math.max(Math.min((groupW - 6) / 2, 24), 4);

    let svg = `<svg viewBox="0 0 ${width} ${height}" class="chart-svg" style="width:100%;height:${height}px;display:block;">`;

    // Horizontal grid ticks
    [-1, -0.5, 0, 0.5, 1].forEach((factor) => {
      const v = absMax * factor;
      const y = yScale(v);
      const isZero = factor === 0;
      svg += `<line x1="${margin.left}" y1="${y}" x2="${width - margin.right}" y2="${y}" stroke="${isZero ? ZERO_LINE_COLOR : GRID_COLOR}" stroke-width="${isZero ? 1.5 : 1}" stroke-dasharray="${isZero ? 'none' : '2 3'}"/>
        <text x="${margin.left - 8}" y="${y + 4}" fill="#94a3b8" font-size="10" text-anchor="end" font-family="monospace">${signFmt(v)}</text>`;
    });

    // Bars
    rows.forEach((r, idx) => {
      const groupX = margin.left + idx * groupW + groupW / 2;
      const callX = groupX - barW - 1;
      const putX = groupX + 1;

      const callVal = r.call_daily_change_oi || 0;
      const putVal = r.put_daily_change_oi || 0;

      const callY = callVal >= 0 ? yScale(callVal) : zeroY;
      const callH = Math.abs(yScale(callVal) - zeroY);

      const putY = putVal >= 0 ? yScale(putVal) : zeroY;
      const putH = Math.abs(yScale(putVal) - zeroY);

      const isAtm = r.strike_price === atm;

      if (isAtm) {
        svg += `<line x1="${groupX}" y1="${margin.top - 12}" x2="${groupX}" y2="${margin.top + chartH}" stroke="${ATM_COLOR}" stroke-width="1.8" stroke-dasharray="3 3"/>
          <text x="${groupX}" y="${margin.top - 16}" fill="${ATM_COLOR}" font-size="10" font-weight="700" text-anchor="middle">ATM</text>`;
      }

      svg += `<rect x="${callX}" y="${callY}" width="${barW}" height="${callH}" fill="${CALL_COLOR}" opacity="0.9" rx="2" class="chart-bar" data-tip="Call Chg OI: ${signFmt(callVal)} | Strike ${r.strike_price}"/>`;
      svg += `<rect x="${putX}" y="${putY}" width="${barW}" height="${putH}" fill="${PUT_COLOR}" opacity="0.9" rx="2" class="chart-bar" data-tip="Put Chg OI: ${signFmt(putVal)} | Strike ${r.strike_price}"/>`;

      svg += `<text x="${groupX}" y="${height - 12}" fill="${isAtm ? ATM_COLOR : '#cbd5e1'}" font-size="${width < 450 ? '9' : '11'}" font-weight="${isAtm ? '700' : '500'}" text-anchor="middle" font-family="monospace">${r.strike_price}</text>`;
    });

    svg += `</svg>`;

    container.innerHTML = `
      <div class="chart-card-header">
        <div class="chart-title">${options.title || 'CHANGE IN OI (ATM ±3)'}</div>
        <div class="chart-legend">
          <span class="legend-item"><i style="background:${CALL_COLOR}"></i>Call Chg</span>
          <span class="legend-item"><i style="background:${PUT_COLOR}"></i>Put Chg</span>
          <span class="legend-item"><i style="background:${ATM_COLOR}"></i>ATM</span>
        </div>
      </div>
      <div class="chart-stage" style="position:relative;">${svg}<div class="chart-tooltip"></div></div>
    `;

    setupTooltipEvents(container);
  }

  draw();
  attachResizeObserver(container, draw);
}

/**
 * 3. Strike-based Option LTP Line / Scatter Chart
 */
export function renderPriceLtpChart(containerId, rows, atm, options = {}) {
  const container = document.getElementById(containerId);
  if (!container || !rows || !rows.length) return;

  function draw() {
    const width = Math.max(container.clientWidth || 320, 280);
    const height = options.height || 260;
    const margin = { top: 38, right: 18, bottom: 38, left: width < 420 ? 45 : 55 };
    const chartW = width - margin.left - margin.right;
    const chartH = height - margin.top - margin.bottom;

    const strikes = rows.map(r => r.strike_price);
    const maxPrice = Math.max(...rows.flatMap(r => [r.call_ltp || 0, r.put_ltp || 0]), 10) * 1.1;

    const yScale = (v) => margin.top + chartH - (v / maxPrice) * chartH;
    const groupW = chartW / (strikes.length - 1 || 1);

    const callCoords = rows.map((r, i) => `${margin.left + i * groupW},${yScale(r.call_ltp || 0)}`).join(' ');
    const putCoords = rows.map((r, i) => `${margin.left + i * groupW},${yScale(r.put_ltp || 0)}`).join(' ');

    let svg = `<svg viewBox="0 0 ${width} ${height}" class="chart-svg" style="width:100%;height:${height}px;display:block;">`;

    for (let i = 0; i <= 4; i++) {
      const v = (maxPrice / 4) * i;
      const y = yScale(v);
      svg += `<line x1="${margin.left}" y1="${y}" x2="${width - margin.right}" y2="${y}" stroke="${GRID_COLOR}" stroke-dasharray="2 3"/>
        <text x="${margin.left - 8}" y="${y + 4}" fill="#94a3b8" font-size="10" text-anchor="end" font-family="monospace">₹${v.toFixed(0)}</text>`;
    }

    // Call line & Put line
    svg += `<polyline points="${callCoords}" fill="none" stroke="${CALL_COLOR}" stroke-width="2.5" stroke-linejoin="round"/>`;
    svg += `<polyline points="${putCoords}" fill="none" stroke="${PUT_COLOR}" stroke-width="2.5" stroke-linejoin="round"/>`;

    // Markers & ATM line
    rows.forEach((r, idx) => {
      const x = margin.left + idx * groupW;
      const isAtm = r.strike_price === atm;

      if (isAtm) {
        svg += `<line x1="${x}" y1="${margin.top - 12}" x2="${x}" y2="${margin.top + chartH}" stroke="${ATM_COLOR}" stroke-width="1.8" stroke-dasharray="3 3"/>
          <text x="${x}" y="${margin.top - 16}" fill="${ATM_COLOR}" font-size="10" font-weight="700" text-anchor="middle">ATM</text>`;
      }

      svg += `<circle cx="${x}" cy="${yScale(r.call_ltp)}" r="4.5" fill="${CALL_COLOR}" stroke="#0b111e" stroke-width="1.5" class="chart-point" data-tip="Call LTP: ₹${r.call_ltp.toFixed(2)} | Strike ${r.strike_price}"/>`;
      svg += `<circle cx="${x}" cy="${yScale(r.put_ltp)}" r="4.5" fill="${PUT_COLOR}" stroke="#0b111e" stroke-width="1.5" class="chart-point" data-tip="Put LTP: ₹${r.put_ltp.toFixed(2)} | Strike ${r.strike_price}"/>`;

      svg += `<text x="${x}" y="${height - 12}" fill="${isAtm ? ATM_COLOR : '#cbd5e1'}" font-size="${width < 450 ? '9' : '11'}" font-weight="${isAtm ? '700' : '500'}" text-anchor="middle" font-family="monospace">${r.strike_price}</text>`;
    });

    svg += `</svg>`;

    container.innerHTML = `
      <div class="chart-card-header">
        <div class="chart-title">${options.title || 'OPTION PRICE (LTP) (ATM ±3)'}</div>
        <div class="chart-legend">
          <span class="legend-item"><i style="background:${CALL_COLOR}"></i>Call LTP</span>
          <span class="legend-item"><i style="background:${PUT_COLOR}"></i>Put LTP</span>
        </div>
      </div>
      <div class="chart-stage" style="position:relative;">${svg}<div class="chart-tooltip"></div></div>
    `;

    setupTooltipEvents(container);
  }

  draw();
  attachResizeObserver(container, draw);
}

/**
 * 4. Time Series Chart with Volume Secondary Axis (Spot / Futures Price / OI)
 */
export function renderTimeSeriesChart(containerId, points, config) {
  const container = document.getElementById(containerId);
  if (!container || !points || !points.length) return;

  function draw() {
    const width = Math.max(container.clientWidth || 320, 280);
    const height = config.height || 270;
    const margin = { top: 34, right: config.hasVolume ? 48 : 20, bottom: 32, left: width < 420 ? 45 : 58 };
    const chartW = width - margin.left - margin.right;
    const chartH = height - margin.top - margin.bottom;

    const values = points.map(p => Number(p[config.valueKey]));
    const volumes = config.volumeKey ? points.map(p => Number(p[config.volumeKey] || 0)) : [];
    const maxVal = Math.max(...values);
    const minVal = Math.min(...values);
    const padding = (maxVal - minVal || Math.abs(maxVal) * 0.05 || 10) * 0.12;
    const yTop = maxVal + padding;
    const yBottom = Math.max(minVal - padding, config.includeZero ? 0 : -Infinity);

    const maxVol = volumes.length ? Math.max(...volumes, 1) : 1;

    const yScale = (v) => margin.top + (1 - (v - yBottom) / (yTop - yBottom || 1)) * chartH;
    const yVolScale = (v) => margin.top + chartH - (v / maxVol) * (chartH * 0.38); // max 38% height for volume
    const xScale = (i) => margin.left + (i / (points.length - 1 || 1)) * chartW;

    let svg = `<svg viewBox="0 0 ${width} ${height}" class="chart-svg" style="width:100%;height:${height}px;display:block;">`;

    // Background horizontal ticks (Left axis)
    [0, 0.5, 1].forEach((factor) => {
      const v = yBottom + factor * (yTop - yBottom);
      const y = yScale(v);
      svg += `<line x1="${margin.left}" y1="${y}" x2="${width - margin.right}" y2="${y}" stroke="${GRID_COLOR}" stroke-dasharray="2 3"/>
        <text x="${margin.left - 8}" y="${y + 4}" fill="#94a3b8" font-size="10" text-anchor="end" font-family="monospace">${config.isPrice ? '₹' + priceFmt.format(v) : numberFmt.format(v)}</text>`;
    });

    // Volume bars on secondary axis
    if (config.hasVolume && volumes.length) {
      const barW = Math.max(chartW / points.length - 2, 3);
      points.forEach((p, i) => {
        const vol = Number(p[config.volumeKey] || 0);
        const barH = (vol / maxVol) * (chartH * 0.38);
        const x = xScale(i) - barW / 2;
        svg += `<rect x="${x}" y="${margin.top + chartH - barH}" width="${barW}" height="${barH}" fill="${VOLUME_COLOR}" rx="1"/>`;
      });
    }

    // Zero line if daily change
    if (config.isDailyChange) {
      const zeroY = yScale(0);
      svg += `<line x1="${margin.left}" y1="${zeroY}" x2="${width - margin.right}" y2="${zeroY}" stroke="${ZERO_LINE_COLOR}" stroke-width="1.2"/>`;
    }

    // Primary line
    const coords = points.map((p, i) => `${xScale(i)},${yScale(p[config.valueKey])}`).join(' ');
    svg += `<polyline points="${coords}" fill="none" stroke="${config.color || BLUE_COLOR}" stroke-width="2.4" stroke-linejoin="round"/>`;

    // Regime markers if applicable
    points.forEach((p, i) => {
      const x = xScale(i);
      const y = yScale(p[config.valueKey]);

      if (config.showRegime && p.classification) {
        const regimeColor = REGIME_COLORS[p.classification] || ATM_COLOR;
        svg += `<polygon points="${x},${y-7} ${x+6},${y} ${x},${y+7} ${x-6},${y}" fill="${regimeColor}" stroke="#0b111e" stroke-width="1.5" class="chart-point" data-tip="${p.classification} @ ${shortTime(p.timestamp)} | Price ₹${p.futures_price}"/>`;
      } else {
        svg += `<circle cx="${x}" cy="${y}" r="3.5" fill="${config.color || BLUE_COLOR}" stroke="#0b111e" stroke-width="1" class="chart-point" data-tip="${shortTime(p.timestamp)}: ${config.isPrice ? '₹' + priceFmt.format(p[config.valueKey]) : numberFmt.format(p[config.valueKey])}"/>`;
      }
    });

    // Time Ticks (Start, Mid, End)
    const tickIndices = [0, Math.floor(points.length / 2), points.length - 1];
    tickIndices.forEach((idx) => {
      const x = xScale(idx);
      const anchor = idx === 0 ? 'start' : idx === points.length - 1 ? 'end' : 'middle';
      svg += `<text x="${x}" y="${height - 10}" fill="#94a3b8" font-size="10" text-anchor="${anchor}" font-family="monospace">${shortTime(points[idx].timestamp)}</text>`;
    });

    svg += `</svg>`;

    container.innerHTML = `
      <div class="chart-card-header">
        <div class="chart-title">${config.title}</div>
        <div class="chart-legend">
          <span class="legend-item"><i style="background:${config.color || BLUE_COLOR}"></i>${config.label || 'Value'}</span>
          ${config.hasVolume ? `<span class="legend-item"><i style="background:${VOLUME_COLOR}"></i>Volume</span>` : ''}
        </div>
      </div>
      <div class="chart-stage" style="position:relative;">${svg}<div class="chart-tooltip"></div></div>
    `;

    setupTooltipEvents(container);
  }

  draw();
  attachResizeObserver(container, draw);
}

/**
 * 5. Multi-Strike Daily Change OI Time Chart (One line per strike with ATM highlighted)
 */
export function renderMultiStrikeTimeSeriesChart(containerId, seriesByStrike, atm, title, isCall = true) {
  const container = document.getElementById(containerId);
  if (!container || !seriesByStrike) return;

  function draw() {
    const width = Math.max(container.clientWidth || 320, 280);
    const height = 310;
    const margin = { top: 38, right: 20, bottom: 32, left: width < 420 ? 45 : 62 };
    const chartW = width - margin.left - margin.right;
    const chartH = height - margin.top - margin.bottom;

    const strikes = Object.keys(seriesByStrike).map(Number).sort((a, b) => a - b);
    if (!strikes.length) {
      container.innerHTML = `<div class="chart-empty">No series data available</div>`;
      return;
    }

    const allPoints = strikes.flatMap(s => seriesByStrike[s] || []);
    const vals = allPoints.map(p => Number(p.daily_change_oi || 0));
    const maxVal = Math.max(...vals, 100);
    const minVal = Math.min(...vals, -100);
    const absMax = Math.max(Math.abs(maxVal), Math.abs(minVal)) * 1.15;

    const zeroY = margin.top + chartH / 2;
    const yScale = (v) => zeroY - (v / absMax) * (chartH / 2);

    const refSeries = seriesByStrike[strikes[0]] || [];
    const xScale = (i) => margin.left + (i / (refSeries.length - 1 || 1)) * chartW;

    let svg = `<svg viewBox="0 0 ${width} ${height}" class="chart-svg" style="width:100%;height:${height}px;display:block;">`;

    // Horizontal grid & zero line
    [-1, -0.5, 0, 0.5, 1].forEach((factor) => {
      const v = absMax * factor;
      const y = yScale(v);
      const isZero = factor === 0;
      svg += `<line x1="${margin.left}" y1="${y}" x2="${width - margin.right}" y2="${y}" stroke="${isZero ? ZERO_LINE_COLOR : GRID_COLOR}" stroke-width="${isZero ? 1.5 : 1}" stroke-dasharray="${isZero ? 'none' : '2 3'}"/>
        <text x="${margin.left - 8}" y="${y + 4}" fill="#94a3b8" font-size="10" text-anchor="end" font-family="monospace">${signFmt(v)}</text>`;
    });

    // Strike lines
    strikes.forEach((stk, sIdx) => {
      const points = seriesByStrike[stk] || [];
      if (!points.length) return;
      const isAtm = stk === Number(atm);
      const color = STRIKE_PALETTE[sIdx % STRIKE_PALETTE.length];
      const strokeW = isAtm ? 3.4 : 1.8;

      const coords = points.map((p, i) => `${xScale(i)},${yScale(p.daily_change_oi || 0)}`).join(' ');
      svg += `<polyline points="${coords}" fill="none" stroke="${color}" stroke-width="${strokeW}" stroke-linejoin="round" opacity="${isAtm ? '1' : '0.85'}"/>`;

      // Marker points
      points.forEach((p, i) => {
        const x = xScale(i);
        const y = yScale(p.daily_change_oi || 0);
        svg += `<circle cx="${x}" cy="${y}" r="${isAtm ? 4.5 : 3}" fill="${color}" stroke="#0b111e" stroke-width="1.2" class="chart-point" data-tip="${shortTime(p.timestamp)} | Strike ${stk} ${isCall ? 'CE' : 'PE'}: ${signFmt(p.daily_change_oi)}"/>`;
      });
    });

    // Time ticks
    if (refSeries.length) {
      [0, Math.floor(refSeries.length / 2), refSeries.length - 1].forEach((idx) => {
        const x = xScale(idx);
        const anchor = idx === 0 ? 'start' : idx === refSeries.length - 1 ? 'end' : 'middle';
        svg += `<text x="${x}" y="${height - 10}" fill="#94a3b8" font-size="10" text-anchor="${anchor}" font-family="monospace">${shortTime(refSeries[idx].timestamp)}</text>`;
      });
    }

    svg += `</svg>`;

    // Legend
    const legendItems = strikes.map((stk, sIdx) => {
      const isAtm = stk === Number(atm);
      const color = STRIKE_PALETTE[sIdx % STRIKE_PALETTE.length];
      return `<span class="legend-item" style="${isAtm ? 'font-weight:700;color:' + ATM_COLOR : ''}"><i style="background:${color}"></i>${stk}${isAtm ? ' (ATM)' : ''}</span>`;
    }).join('');

    container.innerHTML = `
      <div class="chart-card-header">
        <div class="chart-title">${title}</div>
        <div class="chart-legend">${legendItems}</div>
      </div>
      <div class="chart-stage" style="position:relative;">${svg}<div class="chart-tooltip"></div></div>
    `;

    setupTooltipEvents(container);
  }

  draw();
  attachResizeObserver(container, draw);
}

/**
 * 6. Dual-Axis Futures Price & OI Buildup Regime Chart
 */
export function renderFuturesBuildupDualAxisChart(containerId, points, symbol = 'NIFTY') {
  const container = document.getElementById(containerId);
  if (!container || !points || !points.length) return;

  function draw() {
    const width = Math.max(container.clientWidth || 320, 280);
    const height = 330;
    const margin = { top: 40, right: width < 450 ? 55 : 68, bottom: 36, left: width < 450 ? 52 : 65 };
    const chartW = width - margin.left - margin.right;
    const chartH = height - margin.top - margin.bottom;

    const prices = points.map(p => p.futures_price);
    const ois = points.map(p => p.futures_oi);

    const minP = Math.min(...prices), maxP = Math.max(...prices);
    const padP = (maxP - minP || 10) * 0.15;
    const topP = maxP + padP, btmP = minP - padP;

    const minOI = Math.min(...ois), maxOI = Math.max(...ois);
    const padOI = (maxOI - minOI || 1000) * 0.15;
    const topOI = maxOI + padOI, btmOI = minOI - padOI;

    const yPriceScale = (p) => margin.top + (1 - (p - btmP) / (topP - btmP || 1)) * chartH;
    const yOiScale = (oi) => margin.top + (1 - (oi - btmOI) / (topOI - btmOI || 1)) * chartH;
    const xScale = (i) => margin.left + (i / (points.length - 1 || 1)) * chartW;

    let svg = `<svg viewBox="0 0 ${width} ${height}" class="chart-svg" style="width:100%;height:${height}px;display:block;">`;

    // Left Axis ticks (Price)
    [0, 0.5, 1].forEach((factor) => {
      const p = btmP + factor * (topP - btmP);
      const y = yPriceScale(p);
      svg += `<line x1="${margin.left}" y1="${y}" x2="${width - margin.right}" y2="${y}" stroke="${GRID_COLOR}" stroke-dasharray="2 3"/>
        <text x="${margin.left - 8}" y="${y + 4}" fill="${BLUE_COLOR}" font-size="10" text-anchor="end" font-family="monospace">₹${p.toFixed(0)}</text>`;
    });

    // Right Axis ticks (OI)
    [0, 0.5, 1].forEach((factor) => {
      const oi = btmOI + factor * (topOI - btmOI);
      const y = yOiScale(oi);
      svg += `<text x="${width - margin.right + 8}" y="${y + 4}" fill="${PURPLE_COLOR}" font-size="10" text-anchor="start" font-family="monospace">${numberFmt.format(oi)}</text>`;
    });

    // Price Line (Blue)
    const priceCoords = points.map((p, i) => `${xScale(i)},${yPriceScale(p.futures_price)}`).join(' ');
    svg += `<polyline points="${priceCoords}" fill="none" stroke="${BLUE_COLOR}" stroke-width="2.5" stroke-linejoin="round"/>`;

    // OI Line (Purple)
    const oiCoords = points.map((p, i) => `${xScale(i)},${yOiScale(p.futures_oi)}`).join(' ');
    svg += `<polyline points="${oiCoords}" fill="none" stroke="${PURPLE_COLOR}" stroke-width="2.2" stroke-dasharray="4 2" stroke-linejoin="round"/>`;

    // Regime Markers
    points.forEach((p, i) => {
      const x = xScale(i);
      const yP = yPriceScale(p.futures_price);
      const yOI = yOiScale(p.futures_oi);

      const regimeColor = REGIME_COLORS[p.classification] || ATM_COLOR;
      svg += `<polygon points="${x},${yP-7} ${x+6},${yP} ${x},${yP+7} ${x-6},${yP}" fill="${regimeColor}" stroke="#0b111e" stroke-width="1.5" class="chart-point" data-tip="[${p.classification}] Time: ${shortTime(p.timestamp)} | Fut Price: ₹${p.futures_price} | Fut OI: ${numberFmt.format(p.futures_oi)}"/>`;
      svg += `<circle cx="${x}" cy="${yOI}" r="3" fill="${PURPLE_COLOR}" stroke="#0b111e" stroke-width="1"/>`;
    });

    // Time ticks
    [0, Math.floor(points.length / 2), points.length - 1].forEach((idx) => {
      const x = xScale(idx);
      const anchor = idx === 0 ? 'start' : idx === points.length - 1 ? 'end' : 'middle';
      svg += `<text x="${x}" y="${height - 10}" fill="#94a3b8" font-size="10" text-anchor="${anchor}" font-family="monospace">${shortTime(points[idx].timestamp)}</text>`;
    });

    svg += `</svg>`;

    container.innerHTML = `
      <div class="chart-card-header">
        <div class="chart-title">${symbol} FUTURES — DUAL-AXIS PRICE & OI BUILDUP</div>
        <div class="chart-legend">
          <span class="legend-item"><i style="background:${BLUE_COLOR}"></i>Futures Price</span>
          <span class="legend-item"><i style="background:${PURPLE_COLOR}"></i>Futures OI</span>
          <span class="legend-item"><i style="background:#10b981"></i>Long Buildup</span>
          <span class="legend-item"><i style="background:#ef4444"></i>Short Buildup</span>
          <span class="legend-item"><i style="background:#f59e0b"></i>Unwinding</span>
        </div>
      </div>
      <div class="chart-stage" style="position:relative;">${svg}<div class="chart-tooltip"></div></div>
    `;

    setupTooltipEvents(container);
  }

  draw();
  attachResizeObserver(container, draw);
}

/**
 * Universal Tooltip Handler with Edge Collision Detection
 */
function setupTooltipEvents(container) {
  const stage = container.querySelector('.chart-stage');
  const tip = container.querySelector('.chart-tooltip');
  if (!stage || !tip) return;

  const points = stage.querySelectorAll('.chart-bar, .chart-point');

  points.forEach((el) => {
    const showTip = (evt) => {
      const text = el.getAttribute('data-tip');
      if (!text) return;

      tip.innerHTML = text.replace(/ \| /g, '<br>');
      tip.style.display = 'block';

      const rect = stage.getBoundingClientRect();
      const clientX = evt.touches ? evt.touches[0].clientX : evt.clientX;
      const clientY = evt.touches ? evt.touches[0].clientY : evt.clientY;

      let left = clientX - rect.left + 14;
      let top = clientY - rect.top - 28;

      // Prevent overflow
      if (left + 180 > rect.width) {
        left = clientX - rect.left - 190;
      }
      if (top < 10) top = 10;

      tip.style.left = `${left}px`;
      tip.style.top = `${top}px`;
    };

    el.addEventListener('mouseenter', showTip);
    el.addEventListener('mousemove', showTip);
    el.addEventListener('mouseleave', () => { tip.style.display = 'none'; });

    el.addEventListener('touchstart', showTip, { passive: true });
    el.addEventListener('touchend', () => { tip.style.display = 'none'; });
  });
}
