/* Apache ECharts is vendored locally so charts also work without a CDN. */
import { enableChartFullscreen } from './fullscreen.js?v=20261027-fullscreen-1';
import { themeColor } from './theme.js?v=1';
const instances = new Map();
const observers = new Map();
const legendStates = new Map();
const colors = ['#58a6ff', '#27d17f', '#f5b942', '#ff6675', '#a78bfa', '#22d3ee', '#fb923c'];
const fmt = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
const money = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const number = (v) => v == null ? '—' : fmt.format(v);
const stamp = (v) => new Date(v).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit' });
const point = (p, field) => [Date.parse(p.timestamp), p[field] == null ? null : Number(p[field])];

function shell(id, title) {
  const host = document.getElementById(id);
  if (!host) return null;
  let heading = host.querySelector('.chart-title');
  if (!heading) { heading = document.createElement('div'); heading.className = 'chart-title'; host.append(heading); }
  heading.textContent = title;
  enableChartFullscreen(host);
  let canvas = host.querySelector('.chart-canvas');
  if (!canvas) { canvas = document.createElement('div'); canvas.className = 'chart-canvas'; canvas.setAttribute('role', 'img'); canvas.setAttribute('aria-label', title); host.append(canvas); }
  return canvas;
}
function showEmpty(canvas, message = 'No stored data available for this selection') {
  const chart = instances.get(canvas);
  if (chart) { chart.dispose(); instances.delete(canvas); observers.get(canvas)?.disconnect(); observers.delete(canvas); }
  canvas.innerHTML = '<div class="chart-empty"></div>';
  canvas.querySelector('.chart-empty').textContent = message;
}
function resizeChart(chart, canvas) {
  const legend = chart.getOption().legend?.some((item) => item.show !== false);
  const narrow = canvas.clientWidth < 520;
  chart.setOption({
    legend: { right: narrow ? 0 : 82 },
    toolbox: { top: narrow && legend ? 26 : 0 },
    grid: { top: legend ? (narrow ? 72 : 42) : 38 },
  }, { silent: true });
  chart.resize();
}
function optionsBase({ category = false, legend = false, secondAxis = false, zero = false } = {}) {
  const c = themeColor;
  return {
    animation: false,
    backgroundColor: 'transparent',
    textStyle: { color: c('#c8d1df'), fontFamily: 'Inter, system-ui, sans-serif' },
    color: colors.map(c),
    legend: legend ? { type: 'scroll', top: 1, left: 3, right: 82, textStyle: { color: c('#c8d1df'), fontSize: 11 } } : { show: false },
    toolbox: { show: true, top: 0, right: 0, itemSize: 15, iconStyle: { borderColor: c('#a8b8cf') }, emphasis: { iconStyle: { borderColor: c('#eef2ff') } }, feature: { dataZoom: { yAxisIndex: 'none', title: { zoom: 'Drag to zoom', back: 'Undo zoom' } }, restore: { title: 'Restore full range' } } },
    grid: { left: 54, right: secondAxis ? 54 : 18, top: legend ? 42 : 38, bottom: 66, containLabel: false },
    tooltip: { trigger: 'axis', confine: true, backgroundColor: c('#101a2b'), borderColor: c('#344154'), textStyle: { color: c('#eef2ff'), fontSize: 12 }, axisPointer: { type: 'cross', crossStyle: { color: c('#8392aa') } } },
    xAxis: { type: category ? 'category' : 'time', boundaryGap: category, axisLine: { lineStyle: { color: c('#506078') } }, axisTick: { show: false }, axisLabel: { color: c('#9facbd'), fontSize: 10, hideOverlap: true, formatter: category ? (v) => fmt.format(Number(v)) : (v) => stamp(v) }, splitLine: { show: false } },
    yAxis: [{ type: 'value', scale: !zero, axisLabel: { color: c('#9facbd'), fontSize: 10, formatter: number }, splitLine: { lineStyle: { color: c('#263244') } } }],
    dataZoom: [
      { type: 'inside', xAxisIndex: 0, filterMode: 'none', zoomOnMouseWheel: true, moveOnMouseMove: true, moveOnMouseWheel: false },
      { type: 'slider', xAxisIndex: 0, filterMode: 'none', height: 19, bottom: 14, borderColor: c('#344154'), backgroundColor: c('#0d1523'), fillerColor: c('#58a6ff36'), handleStyle: { color: c('#58a6ff') }, textStyle: { color: c('#9facbd'), fontSize: 10 }, showDetail: false },
    ],
    series: [],
  };
}
function render(id, title, option, hasData, emptyMessage, legendContext = null) {
  const canvas = shell(id, title);
  if (!canvas) return;
  if (!hasData) return showEmpty(canvas, emptyMessage);
  // Closed archives have no measurable width. Draw them when the user opens the archive.
  if (!canvas.offsetWidth) return;
  let chart = instances.get(canvas);
  if (!chart) {
    canvas.innerHTML = '';
    chart = window.echarts.init(canvas, null, { renderer: 'canvas' }); instances.set(canvas, chart);
    chart.on('legendselectchanged', (event) => {
      const state = legendStates.get(canvas);
      if (!state) return;
      if (!state.active) {
        state.active = true;
        state.selected = Object.fromEntries(Object.keys(event.selected).map((name) => [name, name === event.name]));
        chart.setOption({ legend: { selected: state.selected } });
      } else {
        state.selected = { ...event.selected };
      }
    });
    chart.on('restore', () => {
      const state = legendStates.get(canvas);
      if (state) { state.active = false; state.selected = {}; }
    });
    const observer = new ResizeObserver(() => resizeChart(chart, canvas)); observer.observe(canvas); observers.set(canvas, observer);
  }
  if (legendContext !== null) {
    let state = legendStates.get(canvas);
    if (!state || state.context !== legendContext) {
      state = { context: legendContext, active: false, selected: {} };
      legendStates.set(canvas, state);
    }
    if (state.active) {
      option.legend.selected = Object.fromEntries(option.series.map((series) => [series.name, state.selected[series.name] === true]));
    }
  } else {
    legendStates.delete(canvas);
  }
  const oldZoom = chart.getOption()?.dataZoom?.find((z) => z.type === 'slider');
  if (oldZoom) option.dataZoom.forEach((z) => { z.start = oldZoom.start; z.end = oldZoom.end; });
  chart.setOption(option, { notMerge: true });
  resizeChart(chart, canvas);
}
export function resetChartZoom() {
  for (const chart of instances.values()) chart.dispatchAction({ type: 'dataZoom', start: 0, end: 100 });
}
export function timeChart(id, title, definitions, source = null, { zero = false, volumeField = null, legendContext = null } = {}) {
  const groups = definitions.map((d) => ({ ...d, source: d.points || source || [] })).filter((d) => d.source.some((p) => p[d.field] != null));
  const option = optionsBase({ legend: groups.length > 1, secondAxis: Boolean(volumeField), zero });
  const priceAxis = groups.length > 0 && groups.every((group) => ['spot_price', 'futures_price'].includes(group.field));
  if (priceAxis) option.yAxis[0].axisLabel.formatter = (v) => money.format(v);
  const lotsAxis = definitions.length > 0 && definitions.every((d) => d.field.endsWith('_lots'));
  if (lotsAxis) option.yAxis[0].name = 'Lots';
  option.series = groups.map((d) => ({ name: d.label, type: 'line', data: d.source.map((p) => point(p, d.field)), smooth: false, showSymbol: false, connectNulls: false, lineStyle: { width: 2.3, color: themeColor(d.color) }, itemStyle: { color: themeColor(d.color) }, tooltip: { valueFormatter: (v) => priceAxis ? money.format(v) : lotsAxis ? `${number(v)} lots` : number(v) }, emphasis: { focus: 'series' } }));
  if (volumeField && source?.some((p) => p[volumeField] != null)) {
    option.yAxis.push({ type: 'value', show: false, scale: true });
    option.series.push({ name: 'Volume', type: 'bar', yAxisIndex: 1, barMaxWidth: 7, data: source.map((p) => point(p, volumeField)), itemStyle: { color: '#64748b70' }, z: 0 });
  }
  const hasSnapshots = definitions.some((d) => (d.points || source || []).length > 0);
  render(id, title, option, groups.length > 0, lotsAxis && hasSnapshots ? 'OI in lots unavailable for these snapshots' : undefined, legendContext);
}
export function strikeChart(id, title, rows, atm, fields, type = 'bar') {
  const valid = rows.filter((r) => fields.some((f) => r[f.field] != null));
  const option = optionsBase({ category: true, legend: true, zero: type === 'bar' });
  const lotsAxis = fields.every((f) => f.field.endsWith('_lots'));
  if (lotsAxis) option.yAxis[0].name = 'Lots';
  option.xAxis.data = valid.map((r) => String(r.strike_price));
  if (type === 'line') option.yAxis[0].axisLabel.formatter = (v) => money.format(v);
  option.xAxis.axisLabel.color = (value) => themeColor(Number(value) === Number(atm) ? '#f5b942' : '#9facbd');
  option.series = fields.map((f) => ({ name: f.label, type, tooltip: { valueFormatter: (v) => lotsAxis ? `${number(v)} lots` : type === 'line' ? money.format(v) : number(v) }, data: valid.map((r) => r[f.field]), barMaxWidth: 26, showSymbol: true, symbolSize: 6, lineStyle: { width: 2.3 }, itemStyle: { color: themeColor(f.color) }, markLine: f === fields[0] ? { silent: true, symbol: 'none', label: { formatter: 'ATM', color: themeColor('#f5b942') }, lineStyle: { color: themeColor('#f5b942'), type: 'dashed', opacity: .6 }, data: [{ xAxis: String(atm) }] } : undefined }));
  render(id, title, option, valid.length > 0, lotsAxis && rows.length ? 'OI in lots unavailable for these snapshots' : undefined);
}
export function regimeChart(points) {
  const valid = points.filter((p) => p.futures_price != null || p.futures_oi_lots != null);
  const option = optionsBase({ legend: true, secondAxis: true });
  option.yAxis[0].axisLabel.formatter = (v) => money.format(v);
  option.yAxis.push({ type: 'value', name: 'Lots', scale: true, position: 'right', axisLabel: { color: themeColor('#a78bfa'), fontSize: 10, formatter: number }, splitLine: { show: false } });
  option.series = [
    { name: 'Futures price', type: 'line', showSymbol: false, data: valid.map((p) => point(p, 'futures_price')), lineStyle: { color: themeColor('#58a6ff'), width: 2.3 }, itemStyle: { color: themeColor('#58a6ff') } },
    { name: 'Futures OI (lots)', type: 'line', yAxisIndex: 1, showSymbol: false, data: valid.map((p) => point(p, 'futures_oi_lots')), lineStyle: { color: themeColor('#a78bfa'), width: 2.3 }, itemStyle: { color: themeColor('#a78bfa') } },
  ];
  render('futures-regime-chart', 'FUTURES PRICE / OI BUILD-UP REGIME', option, valid.length > 0);
  const host = document.getElementById('futures-regime-chart');
  host.querySelector('.regime-note')?.remove();
  const latest = valid.at(-1);
  if (latest) {
    const note = document.createElement('div'); note.className = 'regime-note';
    const label = document.createElement('b'); label.textContent = latest.classification || 'No regime'; label.style.color = themeColor(latest.classification_color || '#cbd5e1');
    const context = document.createElement('span'); context.textContent = latest.oi_change_lots == null ? 'Awaiting a comparison window.' : `Δ price ${latest.price_change == null ? '—' : money.format(latest.price_change)} · Δ OI ${number(latest.oi_change_lots)} lots · ${stamp(latest.timestamp)}`;
    note.append(label, context); host.append(note);
  }
}
