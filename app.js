(() => {
  'use strict';

  document.documentElement.classList.add('js-enabled');

  const DEFAULT_CONFIG = {
    siteUrl: 'https://stikamafia.co.ke',
    gaMeasurementId: '',
    whatsappNumber: '254714929896',
    links: {
      mapDirections: "https://www.google.com/maps/place/Plugshop/@-0.4425862,37.43635,17z/data=!3m1!4b1!4m6!3m5!1s0x1827d3606cf2620f:0xae8dcb54687e589a!8m2!3d-0.4425862!4d37.43635!16s%2Fg%2F11zgt4tr0d?hl=en&entry=ttu&g_ep=EgoyMDI2MTEyMy4wIKXMDSoASAFQAw%3D%3D",
      mapEmbed: "https://www.google.com/maps?q=-0.4425862,37.43635&z=17&output=embed",
      facebook: 'https://web.facebook.com/profile.php?id=61593673655466',
      instagram: 'https://www.instagram.com/stika_mafia/',
      tiktok: 'https://www.tiktok.com/@stikamafia',
      whatsappChannel: 'https://whatsapp.com/channel/0029Vb7lYCg77qVXRjonda1z',
      googleReviews: 'https://g.page/r/CZpYfmhUy42uECE/review'
    }
  };
  const config = {
    ...DEFAULT_CONFIG,
    ...(window.STIKAMAFIA_CONFIG || {}),
    links: { ...DEFAULT_CONFIG.links, ...((window.STIKAMAFIA_CONFIG && window.STIKAMAFIA_CONFIG.links) || {}) }
  };
  const whatsappNumber = String(config.whatsappNumber || DEFAULT_CONFIG.whatsappNumber).replace(/[^0-9]/g, '');
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const GENERAL_MESSAGE = "Hello StikaMafia, I'd like to make an inquiry.";

  function whatsappLink(message) {
    return `https://wa.me/${whatsappNumber}?text=${encodeURIComponent(message)}`;
  }
  window.whatsappLink = whatsappLink;

  function trim(value, max) {
    return String(value == null ? '' : value).trim().slice(0, max);
  }

  function safeHostFromUrl(value) {
    try { return new URL(value).hostname; } catch (_) { return ''; }
  }

  function attribution() {
    const params = new URLSearchParams(window.location.search);
    const referrer = trim(document.referrer, 300);
    const utmSource = trim(params.get('utm_source'), 120);
    return {
      source: utmSource || safeHostFromUrl(referrer) || 'direct',
      utmSource,
      utmMedium: trim(params.get('utm_medium'), 120),
      utmCampaign: trim(params.get('utm_campaign'), 120),
      referrer,
      pageUrl: trim(window.location.href, 300)
    };
  }

  function initAnalytics() {
    const measurementId = trim(config.gaMeasurementId, 40);
    if (!measurementId) return;
    window.dataLayer = window.dataLayer || [];
    window.gtag = window.gtag || function gtag() { window.dataLayer.push(arguments); };
    const script = document.createElement('script');
    script.async = true;
    script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(measurementId)}`;
    document.head.appendChild(script);
    window.gtag('js', new Date());
    window.gtag('config', measurementId, { send_page_view: true });
  }

  function trackEvent(label, details = {}) {
    const isWhatsapp = Boolean(details.whatsapp);
    const payload = {
      label: trim(label || 'site_click', 80),
      category: trim(details.category || '', 80),
      whatsapp: isWhatsapp,
      source: attribution().source,
      path: trim(window.location.pathname, 160),
      timestamp: Date.now()
    };
    const body = JSON.stringify(payload);
    try {
      const sent = navigator.sendBeacon && navigator.sendBeacon('/api/events', new Blob([body], { type: 'application/json' }));
      if (!sent) throw new Error('beacon unavailable');
    } catch (_) {
      fetch('/api/events', { method: 'POST', body, headers: { 'Content-Type': 'application/json' }, keepalive: true }).catch(() => {});
    }
    if (typeof window.gtag === 'function') {
      const gaEvent = payload.label === 'quote_form_success' ? 'generate_lead' : (isWhatsapp ? 'whatsapp_click' : 'select_content');
      window.gtag('event', gaEvent, {
        event_label: payload.label,
        content_type: payload.category || 'website',
        source: payload.source
      });
    }
  }

  function showToast(message) {
    const toast = document.getElementById('toast');
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add('is-visible');
    window.clearTimeout(showToast.timer);
    showToast.timer = window.setTimeout(() => toast.classList.remove('is-visible'), 3600);
  }

  function isSafeHttpUrl(value) {
    try {
      const url = new URL(value);
      return url.protocol === 'https:' || url.protocol === 'http:';
    } catch (_) {
      return false;
    }
  }

  function replacePendingText(element) {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      if (/pending/i.test(node.nodeValue)) {
        node.nodeValue = node.nodeValue
          .replace(/WHATSAPP CHANNEL LINK PENDING/gi, 'JOIN WHATSAPP CHANNEL')
          .replace(/GOOGLE REVIEWS LINK PENDING/gi, 'VIEW GOOGLE REVIEWS')
          .replace(/\s*·\s*link pending/gi, '')
          .replace(/LINK PENDING/gi, 'OPEN LINK');
        break;
      }
    }
  }

  function configureExternalLinks() {
    document.querySelectorAll('[data-config-link]').forEach((link) => {
      const key = link.getAttribute('data-config-link');
      const url = trim(config.links[key], 500);
      if (isSafeHttpUrl(url)) {
        link.href = url;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.removeAttribute('data-pending');
        link.classList.remove('is-pending');
        replacePendingText(link);
        return;
      }
      if (key === 'mapDirections') return; // keep the configured map pin fallback
      link.href = 'setup.html#links';
      link.target = '_self';
      link.rel = '';
      link.dataset.pending = 'true';
      link.classList.add('is-pending');
      link.addEventListener('click', () => {
        const label = link.getAttribute('data-pending-label') || 'This';
        showToast(`${label} URL has not been supplied yet. See the pre-launch setup page.`);
      });
    });
  }

  function configureWhatsAppLinks() {
    document.querySelectorAll('a[data-wa-message]').forEach((link) => {
      const core = trim(link.getAttribute('data-wa-message') || GENERAL_MESSAGE, 260);
      const source = trim(link.getAttribute('data-source'), 80);
      const message = source ? `${core} (Website source: ${source})` : core;
      link.href = whatsappLink(message);
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
    });
  }

  function initHeaderAndMenu() {
    const header = document.getElementById('site-header');
    const toggle = document.getElementById('menu-toggle');
    const menu = document.getElementById('mobile-menu');
    const onScroll = () => { if (header) header.classList.toggle('is-scrolled', window.scrollY > 12); };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });

    if (!toggle || !menu) return;
    const close = () => {
      toggle.setAttribute('aria-expanded', 'false');
      toggle.setAttribute('aria-label', 'Open menu');
      toggle.classList.remove('is-open');
      menu.hidden = true;
      document.body.classList.remove('menu-open');
    };
    toggle.addEventListener('click', () => {
      const open = toggle.getAttribute('aria-expanded') === 'true';
      if (open) { close(); return; }
      toggle.setAttribute('aria-expanded', 'true');
      toggle.setAttribute('aria-label', 'Close menu');
      toggle.classList.add('is-open');
      menu.hidden = false;
      document.body.classList.add('menu-open');
    });
    menu.querySelectorAll('a').forEach((link) => link.addEventListener('click', close));
    document.addEventListener('keydown', (event) => { if (event.key === 'Escape') close(); });
    document.addEventListener('click', (event) => {
      if (!header.contains(event.target)) close();
    });
  }

  function initAnnouncement() {
    const target = document.getElementById('announcement-text');
    if (!target || reduceMotion) return;
    const messages = [
      '🔥 STIKAMAFIA — The Sticker Plug | Custom orders now open',
      'Custom stickers made to order.',
      'Bulk and reseller inquiries welcome.',
      'Based in Embu, Kenya.'
    ];
    let index = 0;
    window.setInterval(() => {
      index = (index + 1) % messages.length;
      target.textContent = messages[index];
    }, 4600);
  }

  function initReveals() {
    const items = Array.from(document.querySelectorAll('.reveal'));
    if (reduceMotion || !('IntersectionObserver' in window)) {
      items.forEach((item) => item.classList.add('is-visible'));
      return;
    }
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08, rootMargin: '0px 0px -35px 0px' });
    items.forEach((item) => observer.observe(item));
  }

  function initFilters() {
    const buttons = Array.from(document.querySelectorAll('[data-filter]'));
    const cards = Array.from(document.querySelectorAll('#gallery-grid [data-category]'));
    if (!buttons.length || !cards.length) return;
    buttons.forEach((button) => {
      button.addEventListener('click', () => {
        const filter = button.getAttribute('data-filter');
        buttons.forEach((item) => {
          const active = item === button;
          item.classList.toggle('is-active', active);
          item.setAttribute('aria-pressed', String(active));
        });
        cards.forEach((card) => {
          const visible = filter === 'all' || card.getAttribute('data-category') === filter;
          card.hidden = !visible;
          if (visible) card.classList.add('is-visible');
        });
      });
    });
  }

  function normalizeKePhone(value) {
    let raw = String(value || '').replace(/[\s\-()]/g, '');
    if (raw.startsWith('+')) raw = raw.slice(1);
    if (raw.startsWith('254')) raw = `0${raw.slice(3)}`;
    if (!/^0(?:7|1)\d{8}$/.test(raw)) return null;
    return `254${raw.slice(1)}`;
  }

  const SERVICE_LABELS = {
    'custom-stickers': 'custom print and cut stickers',
    'business-branding': 'business branding stickers',
    'event-stickers': 'event stickers',
    'reseller': 'a reseller bundle',
    'fabric-applications': 'a custom fabric application project',
    'other': 'a custom sticker project'
  };

  function isValidService(value) {
    return Object.prototype.hasOwnProperty.call(SERVICE_LABELS, value);
  }

  function serviceLabel(value) {
    return SERVICE_LABELS[value] || 'a sticker project';
  }

  function initQuoteForm() {
    const form = document.getElementById('quote-form');
    if (!form) return;
    const submit = document.getElementById('quote-submit');
    const submitLabel = submit ? submit.querySelector('.submit-label') : null;
    const success = document.getElementById('form-success');
    const errorBox = document.getElementById('form-error');
    const successReference = document.getElementById('success-reference');
    const successMessage = document.getElementById('success-message');
    const successWhatsapp = document.getElementById('success-whatsapp');
    const errorWhatsapp = document.getElementById('error-whatsapp');
    const another = document.getElementById('another-request');

    const setFieldError = (name, message) => {
      const error = form.querySelector(`[data-error-for="${name}"]`);
      if (error) error.textContent = message;
      const control = form.elements.namedItem(name);
      if (!control) return;
      if (typeof control.setAttribute === 'function') control.setAttribute('aria-invalid', message ? 'true' : 'false');
      else if (typeof control.forEach === 'function') control.forEach((item) => item.setAttribute('aria-invalid', message ? 'true' : 'false'));
    };

    const clearErrors = () => {
      form.querySelectorAll('[data-error-for]').forEach((node) => { node.textContent = ''; });
      form.querySelectorAll('[aria-invalid]').forEach((node) => node.setAttribute('aria-invalid', 'false'));
      if (errorBox) errorBox.hidden = true;
    };

    const collect = () => {
      const data = new FormData(form);
      return {
        fullName: trim(data.get('fullName'), 80),
        whatsappNumber: trim(data.get('whatsappNumber'), 30),
        service: trim(data.get('service'), 60),
        quantity: trim(data.get('quantity'), 40),
        description: trim(data.get('description'), 1000),
        preferredContact: trim(data.get('preferredContact'), 20),
        consent: data.get('consent') === 'on',
        companyWebsite: trim(data.get('companyWebsite'), 100)
      };
    };

    const validate = (payload) => {
      clearErrors();
      const errors = [];
      if (payload.fullName.length < 2) errors.push(['fullName', 'Enter your name using at least 2 characters.']);
      if (!normalizeKePhone(payload.whatsappNumber)) errors.push(['whatsappNumber', 'Enter a valid Kenyan number, e.g. 0714 929 896.']);
      if (!isValidService(payload.service)) errors.push(['service', 'Select the product or service you need.']);
      if (payload.quantity.length > 40) errors.push(['quantity', 'Keep the quantity under 40 characters.']);
      if (payload.description.length < 10) errors.push(['description', 'Describe your project in at least 10 characters.']);
      if (!['whatsapp', 'call'].includes(payload.preferredContact)) errors.push(['preferredContact', 'Choose how we should contact you.']);
      if (!payload.consent) errors.push(['consent', 'Please agree before submitting.']);
      errors.forEach(([name, message]) => setFieldError(name, message));
      if (errors.length) {
        const first = form.elements.namedItem(errors[0][0]);
        const focusTarget = first && typeof first.focus === 'function' ? first : (first && first[0]) || null;
        if (focusTarget && typeof focusTarget.focus === 'function') focusTarget.focus();
        return false;
      }
      return true;
    };

    const continuationMessage = (payload, reference) => {
      const quantity = payload.quantity ? `, estimated quantity ${payload.quantity}` : '';
      const ref = reference ? ` Request reference: ${reference}.` : '';
      return `Hello StikaMafia, I submitted a quotation request on the website${quantity}. It's for ${serviceLabel(payload.service)}.${ref} (Website source: quote_form)`;
    };

    const showSuccess = (result, payload) => {
      const reference = trim(result.reference, 40) || 'PENDING';
      if (successReference) successReference.textContent = reference;
      if (successMessage) {
        successMessage.textContent = result.duplicate
          ? 'We already received this request. No duplicate was created.'
          : 'Thanks. Your inquiry has been saved. We’ll get back to you with the next steps and a quotation.';
      }
      if (successWhatsapp) successWhatsapp.href = whatsappLink(continuationMessage(payload, reference));
      form.hidden = true;
      if (errorBox) errorBox.hidden = true;
      if (success) success.hidden = false;
      trackEvent('quote_form_success', { category: payload.service, whatsapp: false });
    };

    const showError = (payload, message) => {
      if (errorWhatsapp) errorWhatsapp.href = whatsappLink(continuationMessage(payload, ''));
      if (errorBox) {
        const paragraph = errorBox.querySelector('p');
        if (paragraph && message) paragraph.textContent = `${message} You can also continue on WhatsApp so the inquiry is not lost.`;
        errorBox.hidden = false;
      }
      showToast('Form submission failed. WhatsApp continuation is available.');
    };

    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const payload = collect();
      if (payload.companyWebsite) return;
      if (!validate(payload)) return;
      if (submit) {
        submit.disabled = true;
        if (submitLabel) submitLabel.textContent = 'SAVING YOUR REQUEST…';
      }
      trackEvent('quote_form_submit', { category: payload.service, whatsapp: false });
      const idempotencyKey = (window.crypto && typeof window.crypto.randomUUID === 'function')
        ? window.crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
      const body = { ...payload, ...attribution(), idempotencyKey, submittedAt: new Date().toISOString() };
      try {
        const response = await fetch('/api/leads', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body)
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(result.error || `Submission failed (${response.status})`);
        form.reset();
        showSuccess(result, payload);
      } catch (error) {
        showError(payload, error instanceof Error ? error.message : 'Please try again.');
      } finally {
        if (submit) {
          submit.disabled = false;
          if (submitLabel) submitLabel.textContent = 'REQUEST A QUOTE';
        }
      }
    });

    if (another) {
      another.addEventListener('click', () => {
        form.reset();
        clearErrors();
        if (success) success.hidden = true;
        form.hidden = false;
        const name = document.getElementById('fullName');
        if (name) name.focus();
      });
    }
  }

  function initGlobalTracking() {
    document.addEventListener('click', (event) => {
      const target = event.target && typeof event.target.closest === 'function' ? event.target.closest('[data-track]') : null;
      if (!target) return;
      const label = target.getAttribute('data-track') || 'site_click';
      const href = target.getAttribute('href') || '';
      trackEvent(label, {
        category: target.getAttribute('data-track-category') || '',
        whatsapp: target.hasAttribute('data-wa-message') || href.includes('wa.me') || label.includes('whatsapp')
      });
    });
  }

  function initYears() {
    const year = String(new Date().getFullYear());
    document.querySelectorAll('.js-year').forEach((node) => { node.textContent = year; });
  }

  initAnalytics();
  configureWhatsAppLinks();
  configureExternalLinks();
  initHeaderAndMenu();
  initAnnouncement();
  initReveals();
  initFilters();
  initQuoteForm();
  initGlobalTracking();
  initYears();
})();
