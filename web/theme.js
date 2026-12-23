const lightColors = {
  '#c8d1df': '#334155', '#a8b8cf': '#52657b', '#eef2ff': '#182333',
  '#101a2b': '#ffffff', '#344154': '#b9c5d4', '#8392aa': '#64748b',
  '#506078': '#8392aa', '#9facbd': '#506075', '#263244': '#dce3ec',
  '#0d1523': '#edf2f7', '#58a6ff36': '#195caf24', '#cbd5e1': '#506075',
  '#58a6ff': '#195caf', '#27d17f': '#08783e', '#f5b942': '#986700',
  '#ff6675': '#bd293e', '#a78bfa': '#7043c4', '#22d3ee': '#087e91',
  '#fb923c': '#b65b13', '#64748b70': '#64748b70',
  green: '#08783e', red: '#bd293e', blue: '#195caf', orange: '#b65b13', muted: '#506075',
};

function isLight() { return document.documentElement.dataset.theme === 'light'; }

export function themeColor(color) {
  return isLight() ? (lightColors[color] || color) : color;
}

export function initializeTheme(onChange) {
  const buttons = document.querySelectorAll('[data-theme-toggle]');
  function updateButtons() {
    for (const button of buttons) {
      button.textContent = isLight() ? 'Dark mode' : 'Light mode';
      button.setAttribute('aria-label', `Switch to ${isLight() ? 'dark' : 'light'} mode`);
    }
    document.querySelector('meta[name="theme-color"]').content = isLight() ? '#f5f7fa' : '#080d17';
  }
  for (const button of buttons) {
    button.addEventListener('click', () => {
      const theme = isLight() ? 'dark' : 'light';
      document.documentElement.dataset.theme = theme;
      try { localStorage.setItem('oi-dashboard-theme', theme); } catch {}
      updateButtons();
      onChange();
    });
  }
  updateButtons();
}
