# OI Buildup Dashboard UI Design Templates

This directory contains standalone, production-ready design templates and a zero-dependency responsive charting engine for the **Upstox Options OI Buildup Dashboard**.

Every chart, metric, futures analytic, and option table feature originally in Streamlit has been translated into pure HTML5, CSS3, and modern Vanilla ES Modules.

---

## Architecture & Directory Structure

```text
design-templates/
├── index.html                      # Template Showcase Hub & Component Parity Audit
├── README.md                       # This technical documentation
├── shared/
│   ├── theme-tokens.css            # Dark terminal color variables, elevations, & typography
│   ├── mock-data.js                # Full market datasets (NIFTY 50, BANK NIFTY, ALKEM)
│   └── responsive-charts.js        # Zero-dependency, ultra-responsive SVG chart engine
├── template-pro-terminal/          # Template 1: Bloomberg / TradingView Quant Terminal
│   ├── index.html
│   ├── style.css
│   └── app.js
├── template-modern-fintech/        # Template 2: Modern FinTech Glass & Cards
│   ├── index.html
│   ├── style.css
│   └── app.js
└── template-buildup-focus/         # Template 3: Derivatives Regime & Strike Deep-Dive
    ├── index.html
    ├── style.css
    └── app.js
```

---

## 100% Streamlit Component Parity

| Feature / Streamlit Component | Original File | Template Implementation |
| :--- | :--- | :--- |
| **Change in OI Bar Chart** | `components/charts.py` | `renderChangeOiBarChart` with zero baseline & ATM dotted line |
| **Open Interest Bar Chart** | `components/charts.py` | `renderOiBarChart` with Call/Put side-by-side comparison |
| **Option LTP Line Chart** | `components/charts.py` | `renderPriceLtpChart` with Call & Put premium curves |
| **Spot Price vs Time** | `components/futures_time_charts.py` | `renderTimeSeriesChart` with secondary y-axis volume |
| **Futures Price vs Time** | `components/futures_time_charts.py` | `renderTimeSeriesChart` with premium/discount in tooltip |
| **Futures OI vs Time** | `components/futures_time_charts.py` | `renderTimeSeriesChart` with secondary y-axis volume |
| **Futures Daily Change OI** | `components/oi_time_charts.py` | `renderTimeSeriesChart` with zero horizontal reference |
| **Call Multi-Strike Daily Chg** | `components/oi_time_charts.py` | `renderMultiStrikeTimeSeriesChart` (ATM strike highlighted) |
| **Put Multi-Strike Daily Chg** | `components/oi_time_charts.py` | `renderMultiStrikeTimeSeriesChart` (ATM strike highlighted) |
| **Dual-Axis Buildup Chart** | `components/futures_chart.py` | `renderFuturesBuildupDualAxisChart` (Price + OI + Regimes) |
| **Summary Metrics Grid (6 cards)**| `components/metric_cards.py` | Total Call/Put OI, Total Call/Put Chg, PCR OI, PCR Chg |
| **Important Strikes (4 cards)** | `components/metric_cards.py` | Max Call/Put OI (Walls) & Max Call/Put Additions |
| **Futures Current State** | `components/futures.py` | Futures Price, Premium, OI, Volume, Expiry, Updated |
| **Daily Change Snapshot** | `components/daily_snapshot.py` | Snapshot cards for Futures, ATM Call, and ATM Put |
| **Option Chain Table** | `components/option_table.py` | 7-column table with color-coded deltas & ATM row badge |

---

## Ultra-Responsive Charting Engine (`shared/responsive-charts.js`)

Why the charts are **responsive as hell**:
1. **Dynamic `ResizeObserver` Loop**: Every chart container observes its own bounding box and recalculates scales using `requestAnimationFrame`, reacting immediately to window resize, sidebar toggling, or mobile viewport rotations with zero jitter.
2. **Adaptive X-Axis & Y-Axis Ticks**: Tick counts adjust automatically based on screen width so numbers never overlap on small screens (<450px) or look sparse on 4K displays.
3. **Smart Floating Crosshair Tooltips**: Tooltips detect screen edge collisions and auto-flip coordinates so they never clip beyond the viewport edge. Touch drag events are supported for mobile devices.
4. **Zero External Dependencies**: Renders high-precision native SVG with CSS gradients and hardware-accelerated transforms—no bloated external chart libraries needed.

---

## Previewing the Templates

### Option 1: Direct Browser Inspection
Open `design-templates/index.html` in any web browser to view the template gallery, switch between templates, and test responsiveness.

### Option 2: Live Server via FastAPI
When running the FastAPI server:
```powershell
.\.venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8501
```
The design templates can be served statically by mounting `/templates` in `api/server.py`.
