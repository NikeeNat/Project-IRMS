// Home page: load real anonymized counts from /api/reports/public-summary with reduced-motion-safe count-up
document.addEventListener('layout:ready', async () => {
  const els = {
    total: document.getElementById('homeStatTotal'),
    open: document.getElementById('homeStatOpen'),
    resolved: document.getElementById('homeStatResolved')
  };
  if (!els.total) return;

  let summary;
  try {
    summary = await API.getPublicSummary();
  } catch {
    els.total.textContent = '—';
    els.open.textContent = '—';
    els.resolved.textContent = '—';
    return;
  }

  const targets = {
    total: summary.total ?? 0,
    open: summary.open ?? 0,
    resolved: summary.resolved ?? 0
  };

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const setFinal = () => {
    els.total.textContent = targets.total;
    els.open.textContent = targets.open;
    els.resolved.textContent = targets.resolved;
  };

  if (reduceMotion || !('IntersectionObserver' in window)) {
    setFinal();
    return;
  }

  // Show real final values until scrolled into view only if animating once
  setFinal();
  let animated = false;
  const section = document.getElementById('homeAboutStats');
  if (!section) return;

  const observer = new IntersectionObserver((entries) => {
    if (animated || !entries.some(e => e.isIntersecting)) return;
    animated = true;
    observer.disconnect();

    const duration = 900;
    const start = performance.now();
    const tick = (now) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      els.total.textContent = Math.round(targets.total * eased);
      els.open.textContent = Math.round(targets.open * eased);
      els.resolved.textContent = Math.round(targets.resolved * eased);
      if (t < 1) requestAnimationFrame(tick);
      else setFinal();
    };
    requestAnimationFrame(tick);
  }, { threshold: 0.45 });

  observer.observe(section);
});
