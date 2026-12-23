/**
 * Mock Data Engine for OI Buildup Dashboard UI Templates
 * Realistic market states across NIFTY 50, BANK NIFTY, and ALKEM
 */

export const MOCK_DATASETS = {
  'NIFTY 50': generateNiftyDataset(),
  'BANK NIFTY': generateBankNiftyDataset(),
  'ALKEM': generateAlkemDataset()
};

function generateNiftyDataset() {
  const spot = 24862.40;
  const atm = 24850;
  const interval = 50;
  const strikes = [24700, 24750, 24800, 24850, 24900, 24950, 25000];

  const rows = [
    { strike_price: 24700, call_oi: 2845150, call_daily_change_oi: -425100, call_ltp: 234.10, put_ltp: 48.50, put_daily_change_oi: 1250400, put_oi: 5120300 },
    { strike_price: 24750, call_oi: 3410200, call_daily_change_oi: -180200, call_ltp: 195.40, put_ltp: 64.20, put_daily_change_oi: 890100, put_oi: 4210600 },
    { strike_price: 24800, call_oi: 6120500, call_daily_change_oi: 320400, call_ltp: 158.80, put_ltp: 86.10, put_daily_change_oi: 1845000, put_oi: 7420100 },
    { strike_price: 24850, call_oi: 5890400, call_daily_change_oi: 840200, call_ltp: 124.50, put_ltp: 112.40, put_daily_change_oi: 610300, put_oi: 6050200 },
    { strike_price: 24900, call_oi: 8950100, call_daily_change_oi: 2150300, call_ltp: 94.20, put_ltp: 145.80, put_daily_change_oi: -240100, put_oi: 3890400 },
    { strike_price: 24950, call_oi: 4520300, call_daily_change_oi: 1120000, call_ltp: 68.60, put_ltp: 184.20, put_daily_change_oi: -150200, put_oi: 1940100 },
    { strike_price: 25000, call_oi: 11420800, call_daily_change_oi: 3420500, call_ltp: 48.10, put_ltp: 228.60, put_daily_change_oi: -310400, put_oi: 2180500 },
  ];

  const total_call_oi = rows.reduce((s, r) => s + r.call_oi, 0);
  const total_put_oi = rows.reduce((s, r) => s + r.put_oi, 0);
  const total_call_chg = rows.reduce((s, r) => s + r.call_daily_change_oi, 0);
  const total_put_chg = rows.reduce((s, r) => s + r.put_daily_change_oi, 0);
  const pcr_oi = total_call_oi > 0 ? (total_put_oi / total_call_oi) : 1;
  const pcr_chg = total_call_chg !== 0 ? (total_put_chg / total_call_chg) : 1;

  // Generate intraday time series points (from 09:15 to 15:30 IST)
  const timestamps = [
    '2026-10-22T09:15:00+05:30', '2026-10-22T09:30:00+05:30', '2026-10-22T10:00:00+05:30',
    '2026-10-22T10:30:00+05:30', '2026-10-22T11:00:00+05:30', '2026-10-22T11:30:00+05:30',
    '2026-10-22T12:00:00+05:30', '2026-10-22T12:30:00+05:30', '2026-10-22T13:00:00+05:30',
    '2026-10-22T13:30:00+05:30', '2026-10-22T14:00:00+05:30', '2026-10-22T14:30:00+05:30',
    '2026-10-22T15:00:00+05:30', '2026-10-22T15:30:00+05:30'
  ];

  const futures = [
    { timestamp: timestamps[0], spot_price: 24780.1, spot_volume: 480200, futures_price: 24825.0, futures_volume: 980100, futures_oi: 12540000, futures_daily_change_oi: 150000, futures_premium: 44.9, classification: 'Long Buildup' },
    { timestamp: timestamps[1], spot_price: 24795.5, spot_volume: 720400, futures_price: 24840.2, futures_volume: 1450200, futures_oi: 12690000, futures_daily_change_oi: 300000, futures_premium: 44.7, classification: 'Long Buildup' },
    { timestamp: timestamps[2], spot_price: 24820.0, spot_volume: 680100, futures_price: 24868.5, futures_volume: 1210400, futures_oi: 12850000, futures_daily_change_oi: 460000, futures_premium: 48.5, classification: 'Long Buildup' },
    { timestamp: timestamps[3], spot_price: 24810.2, spot_volume: 510300, futures_price: 24855.0, futures_volume: 890200, futures_oi: 12820000, futures_daily_change_oi: 430000, futures_premium: 44.8, classification: 'Long Unwinding' },
    { timestamp: timestamps[4], spot_price: 24835.8, spot_volume: 490600, futures_price: 24882.1, futures_volume: 920500, futures_oi: 12940000, futures_daily_change_oi: 550000, futures_premium: 46.3, classification: 'Long Buildup' },
    { timestamp: timestamps[5], spot_price: 24845.0, spot_volume: 430200, futures_price: 24890.0, futures_volume: 780400, futures_oi: 13020000, futures_daily_change_oi: 630000, futures_premium: 45.0, classification: 'Long Buildup' },
    { timestamp: timestamps[6], spot_price: 24838.2, spot_volume: 380500, futures_price: 24881.5, futures_volume: 690100, futures_oi: 13010000, futures_daily_change_oi: 620000, futures_premium: 43.3, classification: 'Long Unwinding' },
    { timestamp: timestamps[7], spot_price: 24852.4, spot_volume: 410200, futures_price: 24898.0, futures_volume: 740200, futures_oi: 13150000, futures_daily_change_oi: 760000, futures_premium: 45.6, classification: 'Long Buildup' },
    { timestamp: timestamps[8], spot_price: 24840.0, spot_volume: 450100, futures_price: 24884.2, futures_volume: 810400, futures_oi: 13120000, futures_daily_change_oi: 730000, futures_premium: 44.2, classification: 'Long Unwinding' },
    { timestamp: timestamps[9], spot_price: 24858.6, spot_volume: 620400, futures_price: 24905.0, futures_volume: 1120400, futures_oi: 13290000, futures_daily_change_oi: 900000, futures_premium: 46.4, classification: 'Long Buildup' },
    { timestamp: timestamps[10], spot_price: 24872.0, spot_volume: 840500, futures_price: 24920.4, futures_volume: 1650300, futures_oi: 13480000, futures_daily_change_oi: 1090000, futures_premium: 48.4, classification: 'Long Buildup' },
    { timestamp: timestamps[11], spot_price: 24865.1, spot_volume: 910200, futures_price: 24912.0, futures_volume: 1820400, futures_oi: 13420000, futures_daily_change_oi: 1030000, futures_premium: 46.9, classification: 'Long Unwinding' },
    { timestamp: timestamps[12], spot_price: 24860.5, spot_volume: 1150400, futures_price: 24906.5, futures_volume: 2100500, futures_oi: 13390000, futures_daily_change_oi: 1000000, futures_premium: 46.0, classification: 'Long Unwinding' },
    { timestamp: timestamps[13], spot_price: 24862.4, spot_volume: 1420600, futures_price: 24908.2, futures_volume: 2540200, futures_oi: 13380000, futures_daily_change_oi: 990000, futures_premium: 45.8, classification: 'Long Buildup' },
  ];

  // Generate options time series for selected strikes
  const options = { CE: {}, PE: {} };
  strikes.forEach((stk, sIdx) => {
    const isAtm = stk === atm;
    const baseCallChg = rows[sIdx].call_daily_change_oi;
    const basePutChg = rows[sIdx].put_daily_change_oi;
    const baseCallLtp = rows[sIdx].call_ltp;
    const basePutLtp = rows[sIdx].put_ltp;

    options.CE[stk] = timestamps.map((t, idx) => {
      const frac = (idx + 1) / timestamps.length;
      return {
        timestamp: t,
        strike_price: stk,
        option_type: 'CE',
        daily_change_oi: Math.round(baseCallChg * frac * (0.85 + Math.sin(idx * 0.7) * 0.15)),
        oi: Math.round(rows[sIdx].call_oi * (0.7 + frac * 0.3)),
        ltp: Number((baseCallLtp * (1 + (idx - 7) * 0.02)).toFixed(2)),
        volume: Math.round(500000 * frac * (sIdx + 1))
      };
    });

    options.PE[stk] = timestamps.map((t, idx) => {
      const frac = (idx + 1) / timestamps.length;
      return {
        timestamp: t,
        strike_price: stk,
        option_type: 'PE',
        daily_change_oi: Math.round(basePutChg * frac * (0.85 + Math.cos(idx * 0.6) * 0.15)),
        oi: Math.round(rows[sIdx].put_oi * (0.7 + frac * 0.3)),
        ltp: Number((basePutLtp * (1 - (idx - 7) * 0.02)).toFixed(2)),
        volume: Math.round(450000 * frac * (sIdx + 1))
      };
    });
  });

  return {
    instrument: { symbol: 'NIFTY 50', name: 'Nifty 50 Index', kind: 'index' },
    spot,
    atm,
    interval,
    expiry: '2026-10-29',
    expiry_kind: 'Weekly',
    as_of: timestamps[timestamps.length - 1],
    market_open: true,
    rows,
    summary: {
      total_call_oi,
      total_put_oi,
      total_call_chg,
      total_put_chg,
      pcr_oi,
      pcr_chg,
      max_call_oi_strike: 25000,
      max_put_oi_strike: 24800,
      max_call_change_strike: 25000,
      max_put_change_strike: 24800,
      interpretation: {
        call_resistance: 'Strong Resistance at 25,000 (1.14 Cr OI & +34.2L Call Addition)',
        put_support: 'Strong Support at 24,800 (74.2L OI & +18.4L Put Addition)',
        trend: 'Neutral to Bullish Consolidation above 24,800. Put addition outpaces call addition below ATM.'
      }
    },
    futures,
    options
  };
}

function generateBankNiftyDataset() {
  const spot = 51240.80;
  const atm = 51200;
  const interval = 100;
  const strikes = [50900, 51000, 51100, 51200, 51300, 51400, 51500];

  const rows = [
    { strike_price: 50900, call_oi: 840100, call_daily_change_oi: -140200, call_ltp: 480.20, put_ltp: 95.10, put_daily_change_oi: 620400, put_oi: 2150300 },
    { strike_price: 51000, call_oi: 1450200, call_daily_change_oi: -80100, call_ltp: 395.40, put_ltp: 135.20, put_daily_change_oi: 1420500, put_oi: 3840200 },
    { strike_price: 51100, call_oi: 1890300, call_daily_change_oi: 110400, call_ltp: 315.00, put_ltp: 185.00, put_daily_change_oi: 980300, put_oi: 2450100 },
    { strike_price: 51200, call_oi: 3120400, call_daily_change_oi: 890200, call_ltp: 245.50, put_ltp: 250.30, put_daily_change_oi: 810400, put_oi: 2980400 },
    { strike_price: 51300, call_oi: 3450600, call_daily_change_oi: 1250100, call_ltp: 185.20, put_ltp: 335.80, put_daily_change_oi: -120300, put_oi: 1650200 },
    { strike_price: 51400, call_oi: 2890100, call_daily_change_oi: 940300, call_ltp: 135.00, put_ltp: 430.40, put_daily_change_oi: -210100, put_oi: 980100 },
    { strike_price: 51500, call_oi: 4850200, call_daily_change_oi: 1650400, call_ltp: 95.80, put_ltp: 540.00, put_daily_change_oi: -350200, put_oi: 1240300 },
  ];

  const total_call_oi = rows.reduce((s, r) => s + r.call_oi, 0);
  const total_put_oi = rows.reduce((s, r) => s + r.put_oi, 0);
  const total_call_chg = rows.reduce((s, r) => s + r.call_daily_change_oi, 0);
  const total_put_chg = rows.reduce((s, r) => s + r.put_daily_change_oi, 0);
  const pcr_oi = total_call_oi > 0 ? (total_put_oi / total_call_oi) : 1;
  const pcr_chg = total_call_chg !== 0 ? (total_put_chg / total_call_chg) : 1;

  const timestamps = [
    '2026-10-22T09:15:00+05:30', '2026-10-22T10:00:00+05:30', '2026-10-22T11:00:00+05:30',
    '2026-10-22T12:00:00+05:30', '2026-10-22T13:00:00+05:30', '2026-10-22T14:00:00+05:30',
    '2026-10-22T15:30:00+05:30'
  ];

  const futures = [
    { timestamp: timestamps[0], spot_price: 51100.5, spot_volume: 320100, futures_price: 51190.0, futures_volume: 580200, futures_oi: 4890000, futures_daily_change_oi: 80000, futures_premium: 89.5, classification: 'Long Buildup' },
    { timestamp: timestamps[1], spot_price: 51160.0, spot_volume: 450300, futures_price: 51255.0, futures_volume: 810400, futures_oi: 5020000, futures_daily_change_oi: 210000, futures_premium: 95.0, classification: 'Long Buildup' },
    { timestamp: timestamps[2], spot_price: 51220.4, spot_volume: 510200, futures_price: 51315.2, futures_volume: 920500, futures_oi: 5150000, futures_daily_change_oi: 340000, futures_premium: 94.8, classification: 'Long Buildup' },
    { timestamp: timestamps[3], spot_price: 51190.2, spot_volume: 380400, futures_price: 51280.0, futures_volume: 690200, futures_oi: 5120000, futures_daily_change_oi: 310000, futures_premium: 89.8, classification: 'Long Unwinding' },
    { timestamp: timestamps[4], spot_price: 51210.8, spot_volume: 420100, futures_price: 51302.5, futures_volume: 750300, futures_oi: 5210000, futures_daily_change_oi: 400000, futures_premium: 91.7, classification: 'Long Buildup' },
    { timestamp: timestamps[5], spot_price: 51260.0, spot_volume: 680400, futures_price: 51355.0, futures_volume: 1150200, futures_oi: 5380000, futures_daily_change_oi: 570000, futures_premium: 95.0, classification: 'Long Buildup' },
    { timestamp: timestamps[6], spot_price: 51240.8, spot_volume: 920500, futures_price: 51332.0, futures_volume: 1540300, futures_oi: 5350000, futures_daily_change_oi: 540000, futures_premium: 91.2, classification: 'Long Buildup' }
  ];

  const options = { CE: {}, PE: {} };
  strikes.forEach((stk, sIdx) => {
    options.CE[stk] = timestamps.map((t, idx) => ({
      timestamp: t,
      strike_price: stk,
      option_type: 'CE',
      daily_change_oi: Math.round(rows[sIdx].call_daily_change_oi * ((idx + 1) / timestamps.length)),
      oi: rows[sIdx].call_oi,
      ltp: rows[sIdx].call_ltp,
      volume: 350000 * (idx + 1)
    }));
    options.PE[stk] = timestamps.map((t, idx) => ({
      timestamp: t,
      strike_price: stk,
      option_type: 'PE',
      daily_change_oi: Math.round(rows[sIdx].put_daily_change_oi * ((idx + 1) / timestamps.length)),
      oi: rows[sIdx].put_oi,
      ltp: rows[sIdx].put_ltp,
      volume: 310000 * (idx + 1)
    }));
  });

  return {
    instrument: { symbol: 'BANK NIFTY', name: 'Nifty Bank Index', kind: 'index' },
    spot,
    atm,
    interval,
    expiry: '2026-10-28',
    expiry_kind: 'Weekly',
    as_of: timestamps[timestamps.length - 1],
    market_open: true,
    rows,
    summary: {
      total_call_oi,
      total_put_oi,
      total_call_chg,
      total_put_chg,
      pcr_oi,
      pcr_chg,
      max_call_oi_strike: 51500,
      max_put_oi_strike: 51000,
      max_call_change_strike: 51500,
      max_put_change_strike: 51000,
      interpretation: {
        call_resistance: 'Max Call Resistance at 51,500 (+16.5L Call Addition)',
        put_support: 'Max Put Support Base at 51,000 (+14.2L Put Addition)',
        trend: 'Bullish Range-Bound (51,000 - 51,500). Immediate hurdle at 51,300.'
      }
    },
    futures,
    options
  };
}

function generateAlkemDataset() {
  const spot = 5342.15;
  const atm = 5350;
  const interval = 50;
  const strikes = [5200, 5250, 5300, 5350, 5400, 5450, 5500];

  const rows = [
    { strike_price: 5200, call_oi: 24200, call_daily_change_oi: -5400, call_ltp: 182.40, put_ltp: 35.10, put_daily_change_oi: 18200, put_oi: 98400 },
    { strike_price: 5250, call_oi: 38500, call_daily_change_oi: -2100, call_ltp: 145.00, put_ltp: 52.30, put_daily_change_oi: 22400, put_oi: 84200 },
    { strike_price: 5300, call_oi: 64200, call_daily_change_oi: 4200, call_ltp: 108.50, put_ltp: 78.40, put_daily_change_oi: 41200, put_oi: 142000 },
    { strike_price: 5350, call_oi: 112400, call_daily_change_oi: 34100, call_ltp: 79.20, put_ltp: 115.00, put_daily_change_oi: 19800, put_oi: 95100 },
    { strike_price: 5400, call_oi: 184500, call_daily_change_oi: 52400, call_ltp: 54.10, put_ltp: 162.30, put_daily_change_oi: -8400, put_oi: 42100 },
    { strike_price: 5450, call_oi: 92100, call_daily_change_oi: 18900, call_ltp: 36.80, put_ltp: 218.40, put_daily_change_oi: -4200, put_oi: 18400 },
    { strike_price: 5500, call_oi: 214000, call_daily_change_oi: 64100, call_ltp: 24.50, put_ltp: 285.00, put_daily_change_oi: -12100, put_oi: 28500 },
  ];

  const total_call_oi = rows.reduce((s, r) => s + r.call_oi, 0);
  const total_put_oi = rows.reduce((s, r) => s + r.put_oi, 0);
  const total_call_chg = rows.reduce((s, r) => s + r.call_daily_change_oi, 0);
  const total_put_chg = rows.reduce((s, r) => s + r.put_daily_change_oi, 0);
  const pcr_oi = total_call_oi > 0 ? (total_put_oi / total_call_oi) : 1;
  const pcr_chg = total_call_chg !== 0 ? (total_put_chg / total_call_chg) : 1;

  const timestamps = [
    '2026-10-22T09:15:00+05:30', '2026-10-22T10:30:00+05:30', '2026-10-22T12:00:00+05:30',
    '2026-10-22T13:30:00+05:30', '2026-10-22T15:30:00+05:30'
  ];

  const futures = [
    { timestamp: timestamps[0], spot_price: 5310.0, spot_volume: 18200, futures_price: 5328.0, futures_volume: 42100, futures_oi: 685000, futures_daily_change_oi: 12000, futures_premium: 18.0, classification: 'Long Buildup' },
    { timestamp: timestamps[1], spot_price: 5325.4, spot_volume: 24100, futures_price: 5345.5, futures_volume: 68400, futures_oi: 712000, futures_daily_change_oi: 39000, futures_premium: 20.1, classification: 'Long Buildup' },
    { timestamp: timestamps[2], spot_price: 5350.2, spot_volume: 38400, futures_price: 5372.0, futures_volume: 95100, futures_oi: 748000, futures_daily_change_oi: 75000, futures_premium: 21.8, classification: 'Long Buildup' },
    { timestamp: timestamps[3], spot_price: 5338.0, spot_volume: 29500, futures_price: 5358.5, futures_volume: 72400, futures_oi: 741000, futures_daily_change_oi: 68000, futures_premium: 20.5, classification: 'Long Unwinding' },
    { timestamp: timestamps[4], spot_price: 5342.15, spot_volume: 45200, futures_price: 5364.0, futures_volume: 112000, futures_oi: 754000, futures_daily_change_oi: 81000, futures_premium: 21.85, classification: 'Long Buildup' }
  ];

  const options = { CE: {}, PE: {} };
  strikes.forEach((stk, sIdx) => {
    options.CE[stk] = timestamps.map((t, idx) => ({
      timestamp: t,
      strike_price: stk,
      option_type: 'CE',
      daily_change_oi: Math.round(rows[sIdx].call_daily_change_oi * ((idx + 1) / timestamps.length)),
      oi: rows[sIdx].call_oi,
      ltp: rows[sIdx].call_ltp,
      volume: 12000 * (idx + 1)
    }));
    options.PE[stk] = timestamps.map((t, idx) => ({
      timestamp: t,
      strike_price: stk,
      option_type: 'PE',
      daily_change_oi: Math.round(rows[sIdx].put_daily_change_oi * ((idx + 1) / timestamps.length)),
      oi: rows[sIdx].put_oi,
      ltp: rows[sIdx].put_ltp,
      volume: 11000 * (idx + 1)
    }));
  });

  return {
    instrument: { symbol: 'ALKEM', name: 'Alkem Laboratories Ltd', kind: 'stock' },
    spot,
    atm,
    interval,
    expiry: '2026-10-29',
    expiry_kind: 'Monthly',
    as_of: timestamps[timestamps.length - 1],
    market_open: true,
    rows,
    summary: {
      total_call_oi,
      total_put_oi,
      total_call_chg,
      total_put_chg,
      pcr_oi,
      pcr_chg,
      max_call_oi_strike: 5500,
      max_put_oi_strike: 5300,
      max_call_change_strike: 5500,
      max_put_change_strike: 5300,
      interpretation: {
        call_resistance: 'Major Resistance ceiling at 5,500 (+64.1k addition)',
        put_support: 'Primary Base & Support at 5,300 (+41.2k addition)',
        trend: 'Stock holding above 5,300. Fresh call writing noticed at 5,400-5,500.'
      }
    },
    futures,
    options
  };
}
