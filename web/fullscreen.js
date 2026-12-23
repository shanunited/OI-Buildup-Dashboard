// Move the existing card into a modal so its chart, zoom and live updates survive.
let active = null;
let modal = null;
const expandIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5"/></svg>';
const closeIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg>';

export function enableChartFullscreen(host) {
  if (!host) return;
  const heading = host.querySelector('.chart-title');
  if (!heading) return;
  heading.id = `${host.id}-title`;
  let button = host.querySelector('.chart-expand');
  if (!button) {
    button = document.createElement('button');
    button.type = 'button';
    button.className = 'chart-expand';
    button.addEventListener('click', () => active?.host === host ? closeChartFullscreen() : openChartFullscreen(host));
    host.append(button);
  }
  const expanded = active?.host === host;
  button.innerHTML = expanded ? closeIcon : expandIcon;
  button.title = expanded ? 'Exit full screen (Esc)' : 'Full screen';
  button.setAttribute('aria-label', expanded ? 'Close full screen' : `Expand ${heading.textContent} to full screen`);
  button.setAttribute('aria-expanded', String(expanded));
  if (expanded) modal.setAttribute('aria-labelledby', heading.id);
}

function openChartFullscreen(host) {
  closeChartFullscreen();
  if (!modal) {
    modal = document.createElement('dialog');
    modal.className = 'chart-fullscreen';
    modal.addEventListener('cancel', (event) => { event.preventDefault(); closeChartFullscreen(); });
    document.body.append(modal);
  }
  const placeholder = document.createElement('div');
  placeholder.className = 'chart-fullscreen-placeholder';
  placeholder.style.height = `${host.getBoundingClientRect().height}px`;
  placeholder.setAttribute('aria-hidden', 'true');
  host.before(placeholder);
  active = { host, placeholder, overflow: document.body.style.overflow };
  host.classList.add('is-fullscreen');
  modal.append(host);
  document.body.style.overflow = 'hidden';
  enableChartFullscreen(host);
  modal.showModal();
  host.querySelector('.chart-expand').focus({ preventScroll: true });
}

export function closeChartFullscreen() {
  if (!active) return;
  const { host, placeholder, overflow } = active;
  active = null;
  modal.close();
  placeholder.replaceWith(host);
  host.classList.remove('is-fullscreen');
  document.body.style.overflow = overflow;
  enableChartFullscreen(host);
  host.querySelector('.chart-expand')?.focus({ preventScroll: true });
}
