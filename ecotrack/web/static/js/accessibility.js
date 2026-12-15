(() => {
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const syncMotion = () => document.documentElement.classList.toggle('reduce-motion', reducedMotion.matches);
  syncMotion();
  reducedMotion.addEventListener?.('change', syncMotion);
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(entries => entries.forEach(entry => {
      entry.target.classList.toggle('offscreen-animation', !entry.isIntersecting);
    }), { rootMargin: '80px' });
    const watch = node => {
      if (node.matches?.('[data-pause-offscreen], .confetti, .badge-unlocked, .contributor-track i, .sim-difference strong, .dashboard-skeleton div, .waste-bin.reward, .saved')) observer.observe(node);
      node.querySelectorAll?.('[data-pause-offscreen], .confetti, .badge-unlocked, .contributor-track i, .sim-difference strong, .dashboard-skeleton div, .waste-bin.reward, .saved').forEach(child => observer.observe(child));
    };
    document.querySelectorAll('body *').forEach(watch);
    new MutationObserver(records => records.forEach(record => {
      if (record.type === 'attributes') watch(record.target);
      record.addedNodes.forEach(node => { if (node.nodeType === Node.ELEMENT_NODE) watch(node); });
    })).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
  }
})();
