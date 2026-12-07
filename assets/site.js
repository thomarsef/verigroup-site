/* VeriGroup site — shared runtime (no framework, no build).
   1) Renders the Veri tick mark into any <span class="verimark" data-product data-size>.
   2) Toggles the mobile nav menu.
   3) Loads Cloudflare Web Analytics (cookieless visitor statistics) on every page,
      unless the visitor has switched it off on the Cookie Policy page. */
(function () {
  var TRIADS = {
    group: ['#20D0BF', '#4444FC', '#3434D1'],
    play:  ['#FF8B70', '#EF4F91', '#C53F78'],
    lens:  ['#C8F455', '#28C76F', '#1F9B58'],
    pitch: ['#B39CFF', '#6A33FF', '#5228CC'],
    sight: ['#FFC155', '#FF8A35', '#CC6E2A'],
    light: ['#FFFFFF', '#8C8C8C', '#ADADAD']
  };
  var P = [
    'M70.27,1.32l-33.09,25.29,3.78.87c7.79,1.79,9.77,11.96,3.23,16.54l-17.28,12.12c-4.17,2.93-9.89,1.88-12.8-2.24l16.52,24.55c2.59,3.84,8.32,3.6,10.57-.45L79.46,9.27c3.27-5.88-3.84-12.04-9.19-7.95Z',
    'M14.46,43.97l22.72-17.36-25.85-5.94c-8.09-1.86-14.33,7.08-9.79,14.03l12.36,18.93c.06.1.15.17.22.27l-1.03-1.53c-1.83-2.72-1.23-6.4,1.38-8.4Z',
    'M26.91,56.14l17.28-12.12c6.54-4.59,4.56-14.75-3.23-16.54l-3.78-.87-22.72,17.36c-2.61,1.99-3.21,5.67-1.38,8.4l1.03,1.53c2.92,4.13,8.63,5.17,12.8,2.24Z'
  ];
  function drawMark(el) {
    var p = el.getAttribute('data-product') || 'group';
    var s = parseFloat(el.getAttribute('data-size') || '48');
    var t = TRIADS[p] || TRIADS.group;
    el.style.display = 'inline-flex';
    el.innerHTML = '<svg viewBox="0 0 80.29 81.19" width="' + s + '" height="' + (s * 81.19 / 80.29) +
      '" role="img" aria-label="Veri mark"><g opacity=".97">' +
      '<path fill="' + t[0] + '" d="' + P[0] + '"/>' +
      '<path fill="' + t[1] + '" d="' + P[1] + '"/>' +
      '<path fill="' + t[2] + '" d="' + P[2] + '"/></g></svg>';
  }
  function init() {
    document.querySelectorAll('.verimark').forEach(drawMark);
    var toggle = document.querySelector('.nav__toggle');
    var links = document.querySelector('.nav__links');
    if (toggle && links) {
      toggle.addEventListener('click', function () {
        var open = links.classList.toggle('nav__links--open');
        toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
      });
    }
    // Nav dropdowns (Solutions / Who it's for)
    var groups = Array.prototype.slice.call(document.querySelectorAll('.nav__group'));
    function closeAll(except) {
      groups.forEach(function (g) {
        if (g === except) return;
        g.classList.remove('is-open');
        var t = g.querySelector('.nav__link--trigger');
        if (t) t.setAttribute('aria-expanded', 'false');
      });
    }
    groups.forEach(function (g) {
      var trigger = g.querySelector('.nav__link--trigger');
      if (!trigger) return;
      trigger.addEventListener('click', function (e) {
        e.preventDefault();
        var open = !g.classList.contains('is-open');
        closeAll(g);
        g.classList.toggle('is-open', open);
        trigger.setAttribute('aria-expanded', open ? 'true' : 'false');
      });
    });
    document.addEventListener('click', function (e) {
      if (!e.target.closest('.nav__group')) closeAll(null);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') closeAll(null);
    });
  }
  if (document.readyState !== 'loading') init();
  else document.addEventListener('DOMContentLoaded', init);
})();

/* ---- Visitor statistics (Cloudflare Web Analytics) ---------------------------------
   No cookies are set. The only thing stored in the browser is the visitor's own
   opt-out choice (localStorage key below), and only if they switch statistics off.
   To change the Cloudflare site token, edit CF_TOKEN. To remove analytics from the
   whole site, delete this block. */
(function () {
  var CF_TOKEN = '7b6207b36907494db0e275ffbd8226b1';
  var OPT_OUT_KEY = 'vg-analytics-optout';

  function isOptedOut() {
    try { return window.localStorage.getItem(OPT_OUT_KEY) === '1'; }
    catch (e) { return false; }
  }
  // Returns true if the choice was saved, false if the browser blocked storage.
  function setOptedOut(off) {
    try {
      if (off) window.localStorage.setItem(OPT_OUT_KEY, '1');
      else window.localStorage.removeItem(OPT_OUT_KEY);
      return true;
    } catch (e) { return false; }
  }
  function loadBeacon() {
    var host = window.location.hostname;
    // Only count the live site, not local previews or copies of the files.
    if (host !== 'veri-group.com' && host !== 'www.veri-group.com') return;
    if (document.querySelector('script[data-cf-beacon]')) return;
    var s = document.createElement('script');
    s.type = 'module';
    s.src = 'https://static.cloudflareinsights.com/beacon.min.js';
    s.setAttribute('data-cf-beacon', JSON.stringify({ token: CF_TOKEN }));
    document.body.appendChild(s);
  }

  // The on/off control on the Cookie Policy page (ignored on every other page).
  function initToggle() {
    var btn = document.querySelector('[data-analytics-toggle]');
    var status = document.querySelector('[data-analytics-status]');
    if (!btn || !status) return;
    function render(note) {
      var off = isOptedOut();
      status.textContent = (off ? 'Visitor statistics are switched off in this browser.'
                                : 'Visitor statistics are switched on.') + (note ? ' ' + note : '');
      btn.textContent = off ? 'Switch visitor statistics on' : 'Switch visitor statistics off';
      btn.setAttribute('aria-pressed', off ? 'true' : 'false');
    }
    btn.addEventListener('click', function () {
      var turningOff = !isOptedOut();
      if (!setOptedOut(turningOff)) {
        render('Your browser is blocking storage, so we could not save this choice.');
        return;
      }
      render(turningOff ? 'This applies from the next page you open.' : '');
    });
    btn.hidden = false;
    render('');
  }

  function start() {
    if (!isOptedOut()) loadBeacon();
    initToggle();
  }
  if (document.readyState !== 'loading') start();
  else document.addEventListener('DOMContentLoaded', start);
})();
