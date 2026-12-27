// Injects shared header, optional CTA band, and footer in parallel with Auth.init()
(function () {
  async function loadPartial(path, targetId) {
    const el = document.getElementById(targetId);
    if (!el) return;
    try {
      const res = await fetch(path);
      if (!res.ok) throw new Error(res.statusText);
      el.innerHTML = await res.text();
    } catch (err) {
      console.warn('Could not load', path, err);
    }
  }

  function wireDialog(dialogId, triggerIds) {
    const dialog = document.getElementById(dialogId);
    if (!dialog) return;

    triggerIds.forEach(tid => {
      document.getElementById(tid)?.addEventListener('click', (e) => {
        e.preventDefault();
        if (!dialog.open) dialog.showModal();
      });
    });

    dialog.querySelectorAll('[data-close-dialog]').forEach(btn => {
      btn.addEventListener('click', () => dialog.close());
    });

    dialog.addEventListener('click', (e) => {
      if (e.target === dialog) dialog.close();
    });
  }

  function wireHeaderScroll() {
    const header = document.getElementById('mainHeader');
    if (!header || document.documentElement.dataset.header !== 'overlay') return;

    const getThreshold = () => {
      const hero = document.querySelector('[data-hero]');
      const vh = window.innerHeight || 800;
      if (hero) {
        return Math.max(hero.offsetHeight * 0.70, vh * 0.55);
      }
      return Math.max(vh * 0.60, 360);
    };

    let ticking = false;
    const update = () => {
      ticking = false;
      header.classList.toggle('is-scrolled', window.scrollY >= getThreshold());
    };

    window.addEventListener('scroll', () => {
      if (!ticking) {
        ticking = true;
        requestAnimationFrame(update);
      }
    }, { passive: true });
    window.addEventListener('resize', update, { passive: true });
    update();
  }

  document.addEventListener('DOMContentLoaded', async () => {
    const layoutMode = document.documentElement.dataset.layout || '';
    const isAuthLayout = layoutMode === 'auth';
    const isWorkspaceLayout = layoutMode === 'workspace';

    const authPromise = window.Auth && Auth.init ? Auth.init() : Promise.resolve(null);
    const tasks = [authPromise];
    if (!isAuthLayout) {
      tasks.push(loadPartial('components/header.html', 'site-header'));
      if (!isWorkspaceLayout) {
        tasks.push(loadPartial('components/cta-band.html', 'site-cta'));
        tasks.push(loadPartial('components/footer.html', 'site-footer'));
      }
    }
    await Promise.all(tasks);

    const y = document.getElementById('year');
    if (y) y.textContent = new Date().getFullYear();

    document.querySelectorAll('.brand-logo, .footer-logo').forEach(img => {
      img.addEventListener('error', () => { img.hidden = true; });
    });

    const toggle = document.getElementById('menuToggle');
    const nav = document.getElementById('mainNav');
    function closeDrawer() {
      if (!toggle || !nav) return;
      nav.classList.remove('open');
      toggle.setAttribute('aria-expanded', 'false');
    }
    if (toggle && nav) {
      toggle.addEventListener('click', () => {
        const isOpen = nav.classList.toggle('open');
        toggle.setAttribute('aria-expanded', String(isOpen));
      });
      nav.addEventListener('click', (e) => {
        if (e.target.closest('a, button') && window.innerWidth < 1200) {
          closeDrawer();
        }
      });
      document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && nav.classList.contains('open')) {
          closeDrawer();
          toggle.focus();
        }
      });
    }

    wireDialog('faqsDialog', ['openFaqs', 'openFaqsFooter']);
    wireHeaderScroll();

    if (window.Auth && Auth.renderAuthState) {
      Auth.renderAuthState();
    }

    const here = location.pathname.split('/').pop() || 'index.html';
    document.querySelectorAll('.main-nav a').forEach(a => {
      if (a.getAttribute('href') === here) {
        a.classList.add('active');
        a.setAttribute('aria-current', 'page');
      }
    });

    if (window.App && App.wirePasswordToggles) {
      App.wirePasswordToggles(document);
    }

    document.dispatchEvent(new Event('layout:ready'));
    wireScrollReveals();
  });

  function wireScrollReveals() {
    if (
      !('IntersectionObserver' in window) ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    ) {
      return;
    }

    const revealGroups = [
      {
        cls: 'reveal-left',
        selectors: [
          '.section-head',
          '.about-copy',
          '.quote-media',
          '.cta-content',
          '.process-showcase figure:first-child',
          '.gallery-top .project-card:first-child',
          '.dir-grid > .dir-card:nth-child(odd)',
          '.tip-grid > .tip-card:nth-child(odd)',
          '.home-faq .faq-item:nth-child(odd)',
          '.dashboard-grid > .card:first-child'
        ]
      },
      {
        cls: 'reveal-right',
        selectors: [
          '.about-media',
          '.quote-panel',
          '.process-showcase figure:last-child',
          '.gallery-top .project-card:last-child',
          '.dir-grid > .dir-card:nth-child(even)',
          '.tip-grid > .tip-card:nth-child(even)',
          '.home-faq .faq-item:nth-child(even)',
          '.dashboard-grid > .card:last-child'
        ]
      },
      {
        cls: '',
        selectors: [
          '.service-summary-card',
          '.process-step',
          '.gallery-bottom .project-card',
          '.info-tile',
          '.level-card',
          '.ta-stat',
          '.status-item',
          '.notice-band',
          '.lifecycle',
          '.stat-card',
          '.page-container > .card',
          '.policy-card'
        ]
      }
    ];

    const targets = [];
    const seen = new Set();
    revealGroups.forEach(({ cls, selectors }) => {
      document.querySelectorAll(selectors.join(', ')).forEach((el) => {
        if (seen.has(el)) return;
        seen.add(el);
        targets.push({ el, cls });
      });
    });
    if (!targets.length) return;

    document.documentElement.classList.add('js-motion');

    const showElement = (el) => {
      if (!el.classList.contains('reveal') || el.classList.contains('is-visible')) return;
      el.classList.add('is-visible');
      observer.unobserve(el);
      // Drop reveal classes once transition completes so card :hover rules keep full snappy specificity
      window.setTimeout(() => {
        el.classList.remove('reveal', 'reveal-left', 'reveal-right', 'is-visible');
      }, 1100);
    };

    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting || entry.boundingClientRect.top < window.innerHeight) {
          showElement(entry.target);
        }
      });
    }, { threshold: 0.06, rootMargin: '0px 0px -32px 0px' });

    const revealVisibleOrAbove = () => {
      const vh = window.innerHeight || 800;
      targets.forEach(({ el }) => {
        if (!el.classList.contains('reveal') || el.classList.contains('is-visible')) return;
        const rect = el.getBoundingClientRect();
        if (rect.top < vh * 0.98) {
          showElement(el);
        }
      });
    };

    const vh = window.innerHeight || 800;
    targets.forEach(({ el, cls }) => {
      // Leave elements already in/above the viewport untouched (no flash, instant hover)
      if (el.getBoundingClientRect().top < vh * 0.98) return;
      el.classList.add('reveal');
      if (cls) el.classList.add(cls);
      observer.observe(el);
    });

    window.addEventListener('hashchange', revealVisibleOrAbove, { passive: true });
    window.addEventListener('load', revealVisibleOrAbove, { once: true });
  }

  // Reload workspace pages restored from bfcache after logout
  window.addEventListener('pageshow', (e) => {
    if (e.persisted && document.documentElement.dataset.layout === 'workspace') {
      location.reload();
    }
  });
})();
