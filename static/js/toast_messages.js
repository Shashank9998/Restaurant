(function () {
  function showToast(text, kind) {
    if (!text || typeof window.Toastify !== 'function') return;
    const palette = {
      success: 'linear-gradient(135deg,#163b2d,#285b43)',
      error: 'linear-gradient(135deg,#9f3e32,#bc6038)',
      warning: 'linear-gradient(135deg,#a96422,#c78336)',
      info: 'linear-gradient(135deg,#355e75,#477f91)'
    };
    window.Toastify({
      text,
      duration: 5200,
      close: true,
      gravity: 'top',
      position: 'right',
      stopOnFocus: true,
      className: 'cc-toast cc-toast-' + kind,
      style: { background: palette[kind] || palette.info },
      ariaLive: kind === 'error' || kind === 'warning' ? 'assertive' : 'polite'
    }).showToast();
  }

  function kindFor(el) {
    if (el.classList.contains('alert-success')) return 'success';
    if (el.classList.contains('alert-danger') || el.classList.contains('alert-error')) return 'error';
    if (el.classList.contains('alert-warning')) return 'warning';
    return 'info';
  }

  function init() {
    if (typeof window.Toastify !== 'function') return;
    document.querySelectorAll('.alert[role="alert"], .alert:not([role]), .field-error[role="alert"]').forEach(function (el) {
      const copy = el.cloneNode(true);
      copy.querySelectorAll('button, .btn-close').forEach(function (button) { button.remove(); });
      const text = copy.textContent.replace(/\s+/g, ' ').trim();
      if (text) showToast(text, kindFor(el));
      el.remove();
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
})();
