/* RetroStore frontend — strictly ES5 / XMLHttpRequest for iOS 9 Safari.
   No arrow functions, let/const, template literals, Promises, fetch, classList,
   closest(), dataset, URLSearchParams or other APIs missing from Safari 9. */
(function () {
  'use strict';

  var PER_PAGE = 9;
  var ACTIVE_STATUSES = ['queued', 'downloading', 'verifying', 'transferring', 'installing'];
  var JOB_LABELS = {
    queued: 'En attente',
    downloading: 'Téléchargement',
    verifying: 'Vérification',
    installing: 'Installation',
    transferring: 'Transfert',
    completed: 'Installé',
    transferred: 'Transféré',
    failed: 'Échec',
    cancelled: 'Annulé'
  };
  var FALLBACK_PROVIDERS = [
    { id: 'demo', name: 'Démo (hors ligne)', offline: true, supports_compatibility_filter: true },
    { id: 'legacystore', name: 'Legacy Store', offline: false, supports_compatibility_filter: true },
    { id: 'internetarchive', name: 'Internet Archive', offline: false, supports_compatibility_filter: false }
  ];
  var MONTHS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];

  var state = {
    providers: [],
    providerMap: {},
    targetIos: '9.3.5',
    route: null,
    filters: { q: '', provider: 'all', compatible: '1', page: 1 },
    search: null,
    searchKey: '',
    searchError: null,
    searchSeq: 0,
    detail: null,
    detailSeq: 0,
    jobs: [],
    jobsLoaded: false,
    jobsError: null,
    activeJobs: 0,
    jobsTimer: null,
    jobsRefreshing: false,
    deviceConfig: null,
    deviceStatus: null,
    deviceSeq: 0,
    toastTimer: null
  };

  function byId(id) {
    return document.getElementById(id);
  }

  function trim(value) {
    return String(value === null || typeof value === 'undefined' ? '' : value).replace(/^\s+|\s+$/g, '');
  }

  function escapeHtml(value) {
    return String(value === null || typeof value === 'undefined' ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function addClass(el, name) {
    if (!el) { return; }
    var current = ' ' + (el.className || '') + ' ';
    if (current.indexOf(' ' + name + ' ') === -1) {
      el.className = trim((el.className || '') + ' ' + name);
    }
  }

  function removeClass(el, name) {
    if (!el) { return; }
    var parts = String(el.className || '').split(/\s+/);
    var kept = [];
    var i;
    for (i = 0; i < parts.length; i += 1) {
      if (parts[i] && parts[i] !== name) { kept.push(parts[i]); }
    }
    el.className = kept.join(' ');
  }

  function hasClass(el, name) {
    if (!el) { return false; }
    return (' ' + (el.className || '') + ' ').indexOf(' ' + name + ' ') !== -1;
  }

  function each(list, fn) {
    var i;
    for (i = 0; i < list.length; i += 1) { fn(list[i], i); }
  }

  function map(list, fn) {
    var out = [];
    var i;
    for (i = 0; i < list.length; i += 1) { out.push(fn(list[i], i)); }
    return out;
  }

  function indexOf(list, value) {
    var i;
    for (i = 0; i < list.length; i += 1) {
      if (list[i] === value) { return i; }
    }
    return -1;
  }

  function selectedAttr(value, expected) {
    return String(value) === String(expected) ? ' selected="selected"' : '';
  }

  function safeDecode(value) {
    try { return decodeURIComponent(value); } catch (err) { return value; }
  }

  function formatBytes(value) {
    var n = Number(value);
    if (value === null || typeof value === 'undefined' || isNaN(n) || n <= 0) { return '—'; }
    if (n < 1024) { return n + ' o'; }
    if (n < 1024 * 1024) { return Math.round(n / 1024) + ' Ko'; }
    if (n < 1024 * 1024 * 1024) { return (n / (1024 * 1024)).toFixed(1).replace('.', ',') + ' Mo'; }
    return (n / (1024 * 1024 * 1024)).toFixed(2).replace('.', ',') + ' Go';
  }

  function formatDate(iso) {
    if (!iso) { return ''; }
    var d = new Date(iso);
    if (isNaN(d.getTime())) { return ''; }
    var minutes = d.getMinutes();
    var hours = d.getHours();
    return d.getDate() + ' ' + MONTHS[d.getMonth()] + ' ' + d.getFullYear() + ' à ' + hours + 'h' + (minutes < 10 ? '0' + minutes : minutes);
  }

  function yesNo(value) {
    if (value === true) { return 'Oui'; }
    if (value === false) { return 'Non'; }
    return 'Inconnu';
  }

  function providerName(id) {
    var info = state.providerMap[id];
    return info && info.name ? info.name : id;
  }

  function shortText(text, limit) {
    var clean = String(text || '').replace(/\s+/g, ' ').replace(/^\s+|\s+$/g, '');
    if (clean.length > limit) { clean = clean.substring(0, limit - 1) + '…'; }
    return clean;
  }

  function paragraphs(text) {
    var raw = String(text || '').replace(/\r\n/g, '\n');
    var blocks = raw.split(/\n\s*\n/);
    var out = [];
    var i;
    for (i = 0; i < blocks.length; i += 1) {
      var block = trim(blocks[i]);
      if (block) {
        out.push('<p>' + escapeHtml(block).replace(/\n/g, '<br>') + '</p>');
      }
    }
    if (!out.length) { out.push('<p>Aucune description fournie pour cette application.</p>'); }
    return out.join('');
  }

  function showToast(message) {
    var toast = byId('toast');
    if (!toast) { return; }
    toast.textContent = String(message || '');
    addClass(toast, 'show');
    if (state.toastTimer) { clearTimeout(state.toastTimer); }
    state.toastTimer = setTimeout(function () {
      removeClass(toast, 'show');
      state.toastTimer = null;
    }, 3400);
  }

  function loadingCard(text) {
    return '<div class="loading-card"><span class="pixel-spinner"></span><p>' + escapeHtml(text) + '</p></div>';
  }

  function alertBox(kind, html) {
    return '<div class="alert alert-' + kind + '">' + html + '</div>';
  }

  /* --------------------------------------------------------------- XHR API */

  function api(method, url, body, callback, timeoutMs) {
    var xhr = new XMLHttpRequest();
    var done = false;
    var timer = null;
    var hasBody = body !== null && typeof body !== 'undefined';

    function finish(err, data, status) {
      if (done) { return; }
      done = true;
      if (timer) { clearTimeout(timer); timer = null; }
      callback(err, data, status);
    }

    try {
      xhr.open(method, url, true);
    } catch (openErr) {
      finish('Requête invalide : ' + openErr.message, null, 0);
      return;
    }
    if (hasBody) {
      try { xhr.setRequestHeader('Content-Type', 'application/json'); } catch (e0) { /* ignore */ }
    }
    timer = setTimeout(function () {
      if (done) { return; }
      try { xhr.abort(); } catch (e1) { /* ignore */ }
      finish('Le serveur RetroStore met trop de temps à répondre. Vérifie le Wi-Fi puis réessaie.', null, 0);
    }, timeoutMs || 25000);

    xhr.onreadystatechange = function () {
      if (xhr.readyState !== 4) { return; }
      var data = null;
      var text = '';
      try { text = xhr.responseText || ''; } catch (e2) { text = ''; }
      if (text) {
        try { data = JSON.parse(text); } catch (e3) { data = null; }
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        finish(null, data, xhr.status);
        return;
      }
      var message = 'Erreur du serveur (HTTP ' + xhr.status + ').';
      if (xhr.status === 0) {
        message = 'Le serveur RetroStore ne répond pas. Vérifie le Wi-Fi et que le serveur est lancé.';
      }
      if (data && data.detail) {
        if (typeof data.detail === 'string') {
          message = data.detail;
        } else if (data.detail.length && data.detail[0] && data.detail[0].msg) {
          message = data.detail[0].msg;
        }
      }
      finish(message, data, xhr.status);
    };
    xhr.onerror = function () {
      finish('Le serveur RetroStore ne répond pas. Vérifie le Wi-Fi et que le serveur est lancé.', null, 0);
    };
    xhr.ontimeout = function () {
      finish('Le serveur RetroStore met trop de temps à répondre. Vérifie le Wi-Fi puis réessaie.', null, 0);
    };
    try {
      xhr.send(hasBody ? JSON.stringify(body) : null);
    } catch (sendErr) {
      finish('Envoi de la requête impossible : ' + sendErr.message, null, 0);
    }
  }

  /* --------------------------------------------------------------- providers */

  function loadProviders(callback) {
    api('GET', '/api/providers', null, function (err, data) {
      if (!err && data && data.providers && data.providers.length) {
        state.providers = data.providers;
        state.targetIos = data.target_ios || '9.3.5';
      } else {
        state.providers = FALLBACK_PROVIDERS;
      }
      state.providerMap = {};
      each(state.providers, function (provider) {
        state.providerMap[provider.id] = provider;
      });
      callback();
    }, 12000);
  }

  function renderProviderOptions(selected) {
    var html = '<option value="all"' + selectedAttr(selected, 'all') + '>Tous les fournisseurs</option>';
    each(state.providers, function (provider) {
      html += '<option value="' + escapeHtml(provider.id) + '"' + selectedAttr(selected, provider.id) + '>' + escapeHtml(provider.name) + '</option>';
    });
    return html;
  }

  /* -------------------------------------------------------------- store view */

  function filtersKey() {
    return [state.filters.q, state.filters.provider, state.filters.compatible, state.filters.page, state.targetIos].join('|');
  }

  function renderHero() {
    return '<section class="hero"><div class="hero-content">' +
      '<span class="hero-kicker">Boutique rétro · iOS ' + escapeHtml(state.targetIos) + ' · 32 bits</span>' +
      '<h1>Le magasin qui refuse de <span>mourir.</span></h1>' +
      '<p>Retrouve des jeux et applications d\'époque compatibles avec ton iPad mini ou ton iPod touch, puis installe-les directement sur l\'appareil par SSH.</p>' +
      '<div class="hero-pills">' +
      '<span class="pill"><strong>32-bit</strong> tranche armv7 vérifiée</span>' +
      '<span class="pill"><strong>SSH</strong> transfert &amp; ipainstaller</span>' +
      '<span class="pill"><strong>Démo</strong> hors ligne incluse</span>' +
      '</div></div></section>';
  }

  function renderFilters() {
    var f = state.filters;
    return '<section class="filter-card" aria-label="Filtres de recherche">' +
      '<div class="filter-row">' +
      '<div class="filter-field filter-field-provider">' +
      '<label class="field-label" for="providerFilter">Fournisseur</label>' +
      '<select class="select" id="providerFilter">' + renderProviderOptions(f.provider) + '</select>' +
      '</div>' +
      '<div class="filter-field filter-field-compat">' +
      '<label class="field-label" for="compatFilter">Compatibilité</label>' +
      '<select class="select" id="compatFilter">' +
      '<option value="1"' + selectedAttr(f.compatible, '1') + '>Compatibles iOS 9 (32-bit)</option>' +
      '<option value="0"' + selectedAttr(f.compatible, '0') + '>Toutes compatibilités</option>' +
      '</select>' +
      '</div>' +
      '</div></section>';
  }

  function compatBadges(app, detailed) {
    var html = '';
    if (app.compatible === true) {
      html += detailed
        ? '<span class="badge badge-ok">Compatible iOS 9 (32-bit)</span>'
        : '<span class="badge badge-ok">Compatible iOS 9</span><span class="badge badge-dark">32-bit</span>';
    } else if (app.compatible === false) {
      html += '<span class="badge badge-bad">Incompatible iOS 9</span>';
    } else {
      html += '<span class="badge badge-warn">Compatibilité à vérifier</span>';
    }
    return html;
  }

  function renderCard(app) {
    var href = '#/app/' + encodeURIComponent(app.provider) + '/' + encodeURIComponent(app.id);
    var meta = [];
    if (app.version) { meta.push('<span>v' + escapeHtml(app.version) + '</span>'); }
    if (app.size) { meta.push('<span>' + escapeHtml(formatBytes(app.size)) + '</span>'); }
    if (app.min_ios) { meta.push('<span>iOS ' + escapeHtml(app.min_ios) + '+</span>'); }
    var classes = 'app-card' + (app.compatible === false ? ' is-incompatible' : '');
    return '<div class="app-card-wrap"><a class="' + classes + '" href="' + href + '">' +
      '<div class="card-top">' +
      '<img class="app-icon" src="' + escapeHtml(app.icon_url) + '" width="74" height="74" alt="">' +
      '<div class="card-main">' +
      '<h3 class="app-title">' + escapeHtml(app.title) + '</h3>' +
      '<p class="app-dev">' + escapeHtml(app.developer || 'Développeur inconnu') + '</p>' +
      '<span class="source-tag source-' + escapeHtml(app.provider) + '">' + escapeHtml(providerName(app.provider)) + '</span>' +
      '</div></div>' +
      (meta.length ? '<div class="app-meta">' + meta.join('') + '</div>' : '') +
      '<p class="app-desc">' + escapeHtml(shortText(app.description, 190)) + '</p>' +
      '<div class="badges">' + compatBadges(app, false) +
      (app.genre ? '<span class="badge badge-soft">' + escapeHtml(app.genre) + '</span>' : '') +
      (app.installable === false && app.compatible !== false ? '<span class="badge badge-bad">Non installable</span>' : '') +
      '</div></a></div>';
  }

  function renderNotices(data) {
    var html = '';
    if (data.errors && data.errors.length) {
      html += alertBox('warning', '<strong>Certains fournisseurs n\'ont pas répondu :</strong><ul>' +
        map(data.errors, function (item) {
          return '<li><strong>' + escapeHtml(providerName(item.provider)) + '</strong> : ' + escapeHtml(item.message) + '</li>';
        }).join('') + '</ul>');
    }
    if (data.notes && data.notes.length) {
      html += alertBox('info', '<ul>' + map(data.notes, function (note) {
        return '<li>' + escapeHtml(note) + '</li>';
      }).join('') + '</ul>');
    }
    return html;
  }

  function renderEmptyState() {
    var f = state.filters;
    var hint = 'Essaie un autre mot-clé, change de fournisseur ou élargis la compatibilité.';
    if (f.compatible === '1' && f.provider === 'internetarchive') {
      hint = 'Internet Archive ne connaît la compatibilité qu\'après téléchargement de l\'IPA. Choisis « Toutes compatibilités » pour afficher ses résultats.';
    } else if (f.q && f.compatible === '1') {
      hint = 'Aucune application compatible iOS 9 trouvée pour « ' + f.q + ' ». Essaie « Toutes compatibilités » ou un autre fournisseur.';
    }
    return '<div class="empty-state"><span class="empty-pixel">?</span><h2>Rien ici… pour l\'instant</h2>' +
      '<p>' + escapeHtml(hint) + '</p>' +
      '<button type="button" class="btn btn-small btn-ghost" data-action="reset-filters">Réinitialiser la recherche</button></div>';
  }

  function renderStore() {
    var view = byId('view');
    var f = state.filters;
    var data = state.search;
    var html = '';
    if (f.q === '' && f.page === 1) { html += renderHero(); }
    html += renderFilters();
    if (state.searchError) {
      html += alertBox('error', '<strong>Recherche impossible.</strong> ' + escapeHtml(state.searchError) +
        ' <button type="button" class="btn btn-small btn-ghost" data-action="retry-search">Réessayer</button>');
    }
    if (data) {
      html += renderNotices(data);
      html += '<div class="results-bar"><div class="results-count"><strong>' + escapeHtml(data.total) + '</strong> ' +
        (data.total > 1 ? 'applications trouvées' : 'application trouvée') +
        (f.q ? ' pour « ' + escapeHtml(f.q) + ' »' : '') +
        ' · page ' + escapeHtml(data.page) + '</div>' +
        '<span class="results-target">Cible iOS ' + escapeHtml(state.targetIos) + ' · 32 bits</span></div>';
      if (data.results && data.results.length) {
        html += '<div class="app-grid">' + map(data.results, renderCard).join('') + '</div>';
        var pager = '<div class="pager">' +
          '<button type="button" class="btn btn-small btn-ghost" data-action="page-prev"' + (data.page <= 1 ? ' disabled="disabled"' : '') + '>‹ Précédent</button>' +
          '<span class="pager-info">Page ' + escapeHtml(data.page) + '</span>' +
          '<button type="button" class="btn btn-small btn-ghost" data-action="page-next"' + (!data.has_more ? ' disabled="disabled"' : '') + '>Suivant ›</button>' +
          '</div>';
        html += pager;
      } else {
        html += renderEmptyState();
      }
    }
    view.innerHTML = html;
    bindStoreEvents();
    bindImageFallbacks(view);
  }

  function renderStoreSearching() {
    var view = byId('view');
    var f = state.filters;
    var html = '';
    if (f.q === '' && f.page === 1) { html += renderHero(); }
    html += renderFilters();
    html += loadingCard('Recherche dans les archives et vérification des compatibilités…');
    view.innerHTML = html;
    bindStoreEvents();
  }

  function bindStoreEvents() {
    var providerFilter = byId('providerFilter');
    var compatFilter = byId('compatFilter');
    if (providerFilter) {
      providerFilter.onchange = function () {
        state.filters.provider = providerFilter.value;
        state.filters.page = 1;
        loadSearch();
      };
    }
    if (compatFilter) {
      compatFilter.onchange = function () {
        state.filters.compatible = compatFilter.value;
        state.filters.page = 1;
        loadSearch();
      };
    }
  }

  function bindImageFallbacks(root) {
    if (!root) { return; }
    var images = root.getElementsByTagName('img');
    var i;
    for (i = 0; i < images.length; i += 1) {
      images[i].onerror = function () {
        this.onerror = null;
        this.src = '/static/img/placeholder.png';
      };
    }
  }

  function loadSearch() {
    var f = state.filters;
    var seq = state.searchSeq + 1;
    var url;
    state.searchSeq = seq;
    state.searchError = null;
    renderStoreSearching();
    url = '/api/search?q=' + encodeURIComponent(f.q) +
      '&provider=' + encodeURIComponent(f.provider) +
      '&page=' + encodeURIComponent(f.page) +
      '&per_page=' + PER_PAGE +
      '&compatible=' + (f.compatible === '1' ? '1' : '0');
    api('GET', url, null, function (err, data) {
      if (seq !== state.searchSeq) { return; }
      if (err) {
        state.searchError = err;
        state.search = { query: f.q, provider: f.provider, page: f.page, per_page: PER_PAGE, total: 0, has_more: false, results: [], errors: [], notes: [], providers_used: [] };
        state.searchKey = filtersKey();
        if (state.route && state.route.name === 'store') { renderStore(); }
        return;
      }
      state.search = data;
      state.searchError = null;
      state.searchKey = filtersKey();
      if (state.route && state.route.name === 'store') { renderStore(); }
    }, 30000);
  }

  function showStore() {
    var input = byId('searchInput');
    if (input) { input.value = state.filters.q; }
    if (state.search && state.searchKey === filtersKey()) {
      renderStore();
    } else {
      loadSearch();
    }
  }

  function submitSearch() {
    var input = byId('searchInput');
    state.filters.q = input ? trim(input.value) : '';
    state.filters.page = 1;
    if (state.route && state.route.name === 'store') {
      loadSearch();
    } else {
      window.location.hash = '#/';
    }
  }

  /* ------------------------------------------------------------- detail view */

  function loadDetail(provider, appId) {
    var seq = state.detailSeq + 1;
    state.detailSeq = seq;
    state.detail = null;
    byId('view').innerHTML = '<a class="back-link" href="#/">‹ Retour à la boutique</a>' + loadingCard('Chargement de la fiche et des métadonnées…');
    api('GET', '/api/apps/' + encodeURIComponent(provider) + '/' + encodeURIComponent(appId), null, function (err, data) {
      if (seq !== state.detailSeq) { return; }
      if (!state.route || state.route.name !== 'app' || state.route.provider !== provider || state.route.appId !== appId) { return; }
      if (err) {
        var view = byId('view');
        view.innerHTML = '<a class="back-link" href="#/">‹ Retour à la boutique</a>' +
          alertBox('error', '<strong>Impossible de charger cette fiche.</strong> ' + escapeHtml(err) +
            ' <button type="button" class="btn btn-small btn-ghost" data-action="retry-detail">Réessayer</button>');
        return;
      }
      state.detail = data;
      document.title = data.title + ' — RetroStore';
      renderDetail(data);
    }, 25000);
  }

  function infoRow(label, valueHtml) {
    if (valueHtml === null || typeof valueHtml === 'undefined' || valueHtml === '') { return ''; }
    return '<div class="info-row"><dt>' + escapeHtml(label) + '</dt><dd>' + valueHtml + '</dd></div>';
  }

  function renderDetail(app) {
    var view = byId('view');
    var provider = app.provider;
    var eyebrow = providerName(provider) + (app.genre ? ' · ' + app.genre : '');
    var canInstall = app.compatible !== false && app.installable !== false;
    var buttonLabel;
    var note;
    var noteClass = 'install-note';
    var badges = '';
    var html = '';
    var compatClass = app.compatible === true ? 'ok' : (app.compatible === false ? 'bad' : 'warn');
    var rows = '';
    var sourceHtml = '';

    if (app.compatible === false) {
      buttonLabel = 'Incompatible avec iOS 9';
      note = 'Installation désactivée : ' + (app.compatibility_note || 'cette application n\'est pas compatible avec iOS 9 32 bits.');
    } else if (app.compatible === true) {
      buttonLabel = 'Installer sur l\'appareil';
      note = 'Le paquet IPA est téléchargé, vérifié (ZIP, Info.plist, Mach-O) puis transféré à l\'appareil configuré. Il est supprimé de l\'appareil après installation réussie.';
    } else {
      buttonLabel = 'Télécharger, analyser et installer';
      note = 'Compatibilité inconnue avant analyse : RetroStore vérifie la présence d\'une tranche armv7 et un iOS minimum ≤ ' + state.targetIos + ', et refuse l\'installation si l\'IPA est incompatible. Rien n\'est transféré dans ce cas.';
    }
    if (app.installable === false && app.compatible !== false) {
      canInstall = false;
      buttonLabel = 'Copie non installable';
      note = app.compatibility_note || 'Cette copie archivée n\'est pas installable.';
      noteClass = 'install-note error';
    }

    badges += compatBadges(app, true);
    if (app.version) { badges += '<span class="badge badge-soft">v' + escapeHtml(app.version) + '</span>'; }
    if (app.size) { badges += '<span class="badge badge-soft">' + escapeHtml(formatBytes(app.size)) + '</span>'; }
    if (app.min_ios) { badges += '<span class="badge badge-soft">iOS ' + escapeHtml(app.min_ios) + '+</span>'; }
    if (app.architectures && app.architectures.length) {
      badges += '<span class="badge badge-soft">' + escapeHtml(app.architectures.join(' / ')) + '</span>';
    }

    if (app.source_url && /^https?:\/\//.test(app.source_url)) {
      sourceHtml = '<a href="' + escapeHtml(app.source_url) + '" target="_blank" rel="noopener">Voir la fiche source ↗</a>';
    }

    html += '<a class="back-link" href="#/">‹ Retour à la boutique</a>';
    html += '<section class="detail-hero">' +
      '<div class="detail-icon-wrap"><img class="detail-icon" src="' + escapeHtml(app.icon_url) + '" width="116" height="116" alt=""></div>' +
      '<div class="detail-head">' +
      '<div class="eyebrow">' + escapeHtml(eyebrow) + '</div>' +
      '<h1>' + escapeHtml(app.title) + '</h1>' +
      '<p class="detail-dev">' + escapeHtml(app.developer || 'Développeur inconnu') + '</p>' +
      '<div class="badges">' + badges + '</div>' +
      '<div class="detail-actions">' +
      '<button type="button" id="installButton" class="btn btn-install' + (canInstall ? '' : ' disabled') + '" data-action="install-app" data-provider="' + escapeHtml(provider) + '" data-app-id="' + escapeHtml(app.id) + '" data-note-id="installNote"' + (canInstall ? '' : ' disabled="disabled"') + '>' + escapeHtml(buttonLabel) + '</button>' +
      (sourceHtml ? '<a class="btn btn-ghost" href="' + escapeHtml(app.source_url) + '" target="_blank" rel="noopener">Voir la source ↗</a>' : '') +
      '</div>' +
      '<p id="installNote" class="' + noteClass + '">' + escapeHtml(note) + '</p>' +
      '</div></section>';

    rows += infoRow('Fournisseur', escapeHtml(providerName(provider)));
    rows += infoRow('Développeur', escapeHtml(app.developer || '—'));
    rows += infoRow('Genre', escapeHtml(app.genre || '—'));
    rows += infoRow('Identifiant', app.bundle_id ? '<span>' + escapeHtml(app.bundle_id) + '</span>' : '—');
    rows += infoRow('Version', escapeHtml(app.version || '—'));
    rows += infoRow('Taille', escapeHtml(formatBytes(app.size)));
    rows += infoRow('iOS minimum', app.min_ios ? 'iOS ' + escapeHtml(app.min_ios) : 'Inconnu');
    rows += infoRow('Architectures', app.architectures && app.architectures.length ? escapeHtml(app.architectures.join(', ')) : 'Inconnues avant analyse');
    rows += infoRow('Source', sourceHtml || '—');

    html += '<div class="detail-grid">' +
      '<section class="panel panel-desc"><h2>À propos</h2><div class="description">' + paragraphs(app.description) + '</div></section>' +
      '<aside class="panel panel-info"><h2>Fiche technique</h2>' + rows +
      '<div class="compat-box ' + compatClass + '">' + escapeHtml(app.compatibility_note || '') + '</div>' +
      '</aside></div>';

    if (app.screenshots && app.screenshots.length) {
      html += '<section class="panel shots-panel"><h2>Captures d\'écran</h2><div class="shots-scroller">' +
        map(app.screenshots, function (shotUrl) {
          return '<span class="shot"><img src="' + escapeHtml(shotUrl) + '" alt="Capture d\'écran de ' + escapeHtml(app.title) + '"></span>';
        }).join('') + '</div></section>';
    }

    view.innerHTML = html;
    bindImageFallbacks(view);
  }

  function installFromButton(button) {
    var provider = button.getAttribute('data-provider');
    var appId = button.getAttribute('data-app-id');
    var note = byId(button.getAttribute('data-note-id') || 'installNote');
    var original = button.innerHTML;
    button.disabled = true;
    button.innerHTML = 'Envoi de la demande…';
    api('POST', '/api/install', { provider: provider, app_id: appId }, function (err, data) {
      if (err) {
        button.disabled = false;
        button.innerHTML = 'Réessayer l\'installation';
        if (note) {
          note.className = 'install-note error';
          note.textContent = err;
        }
        showToast(err);
        return;
      }
      showToast(data && data.deduplicated ? 'Cette installation est déjà dans la file.' : 'Installation ajoutée à la file.');
      state.jobsLoaded = false;
      refreshJobs();
      window.location.hash = '#/jobs';
    }, 35000);
  }

  /* --------------------------------------------------------------- jobs view */

  function updateQueueBadge() {
    var badge = byId('queueBadge');
    if (!badge) { return; }
    badge.textContent = String(state.activeJobs);
    if (state.activeJobs > 0) { removeClass(badge, 'zero'); } else { addClass(badge, 'zero'); }
  }

  function manageJobPolling() {
    if (state.activeJobs > 0) {
      if (!state.jobsTimer) {
        state.jobsTimer = setInterval(pollJobs, 1100);
      }
    } else if (state.jobsTimer) {
      clearInterval(state.jobsTimer);
      state.jobsTimer = null;
    }
  }

  function refreshJobs(callback) {
    if (state.jobsRefreshing) { return; }
    state.jobsRefreshing = true;
    api('GET', '/api/jobs?limit=60', null, function (err, data) {
      state.jobsRefreshing = false;
      if (!err && data && data.jobs) {
        state.jobs = data.jobs;
        state.activeJobs = Number(data.active) || 0;
        state.jobsError = null;
      } else {
        state.jobsError = err || 'Impossible de charger la file d\'installation.';
      }
      state.jobsLoaded = true;
      updateQueueBadge();
      manageJobPolling();
      if (state.route && state.route.name === 'jobs') { renderJobs(); }
      if (callback) { callback(); }
    }, 15000);
  }

  function pollJobs() {
    if (state.jobsRefreshing) { return; }
    state.jobsRefreshing = true;
    api('GET', '/api/jobs?limit=60', null, function (err, data) {
      state.jobsRefreshing = false;
      if (!err && data && data.jobs) {
        state.jobs = data.jobs;
        state.activeJobs = Number(data.active) || 0;
        state.jobsError = null;
        state.jobsLoaded = true;
        updateQueueBadge();
      } else if (err) {
        state.jobsError = err;
      }
      manageJobPolling();
      if (state.route && state.route.name === 'jobs') { renderJobs(); }
    }, 12000);
  }

  function jobStatusClass(status) {
    if (status === 'completed') { return 'status-ok'; }
    if (status === 'transferred') { return 'status-transferred'; }
    if (status === 'failed') { return 'status-bad'; }
    if (status === 'cancelled') { return 'status-muted'; }
    return 'status-active';
  }

  function jobFillClass(status) {
    if (status === 'completed' || status === 'transferred') { return 'ok'; }
    if (status === 'failed') { return 'bad'; }
    if (status === 'cancelled') { return 'muted'; }
    return 'active';
  }

  function renderJob(job) {
    var progress = Math.max(0, Math.min(100, Number(job.progress) || 0));
    var statusLabel = JOB_LABELS[job.status] || job.status;
    var html = '<article class="job-card" id="job-' + escapeHtml(job.job_id) + '">' +
      '<div class="job-top">' +
      '<img class="job-icon" src="' + escapeHtml(job.app_icon_url) + '" width="56" height="56" alt="">' +
      '<div class="job-title-wrap">' +
      '<div class="job-title">' + escapeHtml(job.app_title) + (job.app_version ? ' <span class="job-version">v' + escapeHtml(job.app_version) + '</span>' : '') + '</div>' +
      '<p class="job-sub">' + escapeHtml(providerName(job.provider)) + ' · ' + escapeHtml(formatDate(job.created_at)) + '</p>' +
      '</div>' +
      '<span class="job-status ' + jobStatusClass(job.status) + '">' + escapeHtml(statusLabel) + '</span>' +
      '</div>' +
      '<div class="progress"><div class="progress-fill ' + jobFillClass(job.status) + '" style="width:' + progress + '%;"></div></div>' +
      '<p class="job-message">' + escapeHtml(job.message || '') + '</p>';

    if (job.error) {
      html += '<div class="job-error">' + escapeHtml(job.error) + '</div>';
    }
    if (job.inspection) {
      var ins = job.inspection;
      var bits = [];
      if (ins.architectures && ins.architectures.length) { bits.push('architectures : ' + ins.architectures.join(', ')); } else { bits.push('architectures : aucune détectée'); }
      if (ins.min_ios) { bits.push('iOS min : ' + ins.min_ios); }
      if (ins.bundle_id) { bits.push('bundle : ' + ins.bundle_id); }
      if (ins.version) { bits.push('version : ' + ins.version); }
      bits.push(ins.icon_found ? 'icône extraite' : 'icône non trouvée');
      html += '<div class="job-inspection"><strong>Analyse IPA :</strong> ' + escapeHtml(bits.join(' · ')) + '</div>';
    }
    if (job.result && job.result.status === 'transferred') {
      html += '<p class="job-meta"><b>Fichier transféré :</b> ' + escapeHtml(job.result.remote_path || '') +
        '<br>Ouvre Filza sur l\'appareil, va dans /var/mobile/Documents puis installe le fichier IPA.</p>';
    } else if (job.result && job.result.status === 'installed') {
      html += '<p class="job-meta"><b>Installé sur :</b> ' + escapeHtml(job.result.device_label || job.result.device_backend || 'appareil') + '</p>';
    }

    var metaBits = [];
    if (job.file_size) { metaBits.push('paquet : ' + formatBytes(job.file_size)); }
    if (job.cache_hit) { metaBits.push('paquet réutilisé depuis le cache'); }
    if (job.filename) { metaBits.push('fichier : ' + job.filename); }
    if (job.finished_at) { metaBits.push('terminé le ' + formatDate(job.finished_at)); }
    if (metaBits.length) {
      html += '<p class="job-meta">' + escapeHtml(metaBits.join(' · ')) + '</p>';
    }

    if (job.can_cancel || (job.status === 'failed' && job.error_code !== 'incompatible_ipa') || job.status === 'cancelled') {
      html += '<div class="job-actions">';
      if (job.can_cancel) {
        html += '<button type="button" class="btn btn-small btn-ghost" data-action="cancel-job" data-job-id="' + escapeHtml(job.job_id) + '">Annuler</button>';
      }
      if ((job.status === 'failed' && job.error_code !== 'incompatible_ipa') || job.status === 'cancelled') {
        html += '<button type="button" class="btn btn-small btn-primary" data-action="retry-job" data-provider="' + escapeHtml(job.provider) + '" data-app-id="' + escapeHtml(job.app_id) + '">Relancer</button>';
      }
      html += '</div>';
    }
    html += '</article>';
    return html;
  }

  function renderJobs() {
    var view = byId('view');
    var html = '<div class="view-head"><h1>File d\'installation</h1>' +
      '<p>Suivi en direct du téléchargement, de l\'analyse de l\'IPA et du transfert vers l\'appareil. Les tâches s\'exécutent l\'une après l\'autre.</p></div>';
    if (state.jobsError) {
      html += alertBox('error', '<strong>File momentanément indisponible.</strong> ' + escapeHtml(state.jobsError));
    }
    if (!state.jobsLoaded) {
      view.innerHTML = html + loadingCard('Chargement de la file d\'installation…');
      return;
    }
    if (!state.jobs.length) {
      view.innerHTML = html + '<div class="empty-state"><span class="empty-pixel">↓</span><h2>Aucune installation</h2>' +
        '<p>Choisis une application dans la boutique puis appuie sur « Installer sur l\'appareil ». Elle apparaîtra ici avec sa progression.</p>' +
        '<a class="btn btn-small btn-primary" href="#/">Parcourir la boutique</a></div>';
      return;
    }
    html += map(state.jobs, renderJob).join('');
    view.innerHTML = html;
    bindImageFallbacks(view);
  }

  /* -------------------------------------------------------------- device view */

  function deviceChipText(status) {
    if (!status) { return 'Statut indisponible'; }
    if (status.backend === 'mock') {
      if (status.state === 'ready') { return 'Simulé prêt'; }
      if (status.state === 'transferred_only') { return 'Simulé · transfert'; }
      return 'Simulé · erreur';
    }
    if (status.state === 'ready') { return 'SSH prêt'; }
    if (status.state === 'transferred_only') { return 'SSH · transfert'; }
    if (status.state === 'auth_failed') { return 'Auth refusée'; }
    if (status.state === 'offline') { return 'Hors ligne'; }
    if (status.state === 'error') { return 'Erreur SSH'; }
    return 'SSH ?';
  }

  function setDeviceChip(status, errorMessage) {
    var chip = byId('deviceChip');
    var value = byId('deviceChipValue');
    var label = chip ? chip.getElementsByTagName('span') : [];
    var i;
    if (!chip) { return; }
    var known = ['device-chip-unknown', 'device-chip-ready', 'device-chip-transferred_only', 'device-chip-offline', 'device-chip-auth_failed', 'device-chip-error', 'device-chip-mock'];
    for (i = 0; i < known.length; i += 1) { removeClass(chip, known[i]); }
    if (errorMessage && !status) {
      addClass(chip, 'device-chip-offline');
      if (value) { value.textContent = 'Statut indisponible'; }
      return;
    }
    addClass(chip, 'device-chip-' + (status.state || 'unknown'));
    if (status.backend === 'mock') { addClass(chip, 'device-chip-mock'); }
    if (value) { value.textContent = deviceChipText(status); }
    for (i = 0; i < label.length; i += 1) {
      if (hasClass(label[i], 'chip-label')) {
        label[i].textContent = status.backend === 'mock' ? 'Appareil démo' : 'Appareil SSH';
      }
    }
  }

  function refreshDeviceChip(force) {
    api('GET', '/api/device/status' + (force ? '?refresh=1' : ''), null, function (err, status) {
      if (err) {
        setDeviceChip(null, err);
        return;
      }
      state.deviceStatus = status;
      setDeviceChip(status, null);
    }, 20000);
  }

  function kvCell(label, value, cls) {
    return '<div class="kv"><div class="kv-inner"><span class="kv-label">' + escapeHtml(label) + '</span>' +
      '<span class="kv-value ' + (cls || '') + '">' + escapeHtml(value) + '</span></div></div>';
  }

  function boolCell(label, value) {
    var cls = value === true ? 'kv-ok' : (value === false ? 'kv-bad' : '');
    return kvCell(label, yesNo(value), cls);
  }

  function renderDeviceStatusCard(status, statusError) {
    var html = '<section class="card-panel">';
    if (statusError && !status) {
      html += '<h2>État de l\'appareil</h2>' + alertBox('error', '<strong>Test impossible.</strong> ' + escapeHtml(statusError) +
        ' <button type="button" class="btn btn-small btn-ghost" data-action="device-retry">Réessayer</button>');
      html += '</section>';
      return html;
    }
    html += '<h2>État de l\'appareil</h2>' +
      '<div class="status-head"><span class="status-led led-' + escapeHtml(status.state || 'unknown') + '"></span>' +
      '<p class="status-label">' + escapeHtml(status.label || 'État inconnu') +
      '<span class="status-backend">' + (status.backend === 'mock' ? 'Simulé' : 'SSH réel') + '</span></p></div>' +
      '<p class="status-message">' + escapeHtml(status.message || '') + '</p>' +
      '<div class="kv-grid">' +
      kvCell('Architecture', status.arch || '—') +
      kvCell('Version iOS', status.ios_version || '—') +
      boolCell('Jailbreak', status.jailbreak) +
      boolCell('Cydia', status.cydia) +
      boolCell('Filza', status.filza) +
      kvCell('ipainstaller', status.ipainstaller_path || (status.ipainstaller === false ? 'Absent' : 'Inconnu'), status.ipainstaller === true ? 'kv-ok' : (status.ipainstaller === false ? 'kv-bad' : '')) +
      boolCell('AppSync Unified', status.appsync) +
      kvCell('Espace libre', formatBytes(status.free_bytes)) +
      kvCell('Documents accessible', yesNo(status.docs_writable), status.docs_writable === true ? 'kv-ok' : (status.docs_writable === false ? 'kv-bad' : '')) +
      kvCell('Dernière vérification', formatDate(status.checked_at) || '—') +
      '</div>';
    if (status.error_code) {
      html += '<p class="job-meta"><b>Code d\'erreur :</b> ' + escapeHtml(status.error_code) + '</p>';
    }
    if (status.notes && status.notes.length) {
      html += '<ul class="status-notes">' + map(status.notes, function (note) { return '<li>' + escapeHtml(note) + '</li>'; }).join('') + '</ul>';
    }
    html += '</section>';
    return html;
  }

  function renderTestResult(status, err) {
    var box = byId('deviceTestResult');
    if (!box) { return; }
    if (err) {
      box.innerHTML = alertBox('error', '<strong>Test impossible.</strong> ' + escapeHtml(err));
      return;
    }
    var good = status.state === 'ready' || status.state === 'transferred_only';
    var detail = [];
    if (status.arch) { detail.push('architecture : ' + status.arch); }
    if (status.ios_version) { detail.push('iOS : ' + status.ios_version); }
    if (typeof status.ipainstaller !== 'undefined' && status.ipainstaller !== null) { detail.push('ipainstaller : ' + yesNo(status.ipainstaller)); }
    if (typeof status.appsync !== 'undefined' && status.appsync !== null) { detail.push('AppSync : ' + yesNo(status.appsync)); }
    box.innerHTML = alertBox(good ? 'info' : 'error', '<strong>' + escapeHtml(good ? 'Test réussi · ' : 'Test en échec · ') + escapeHtml(status.label || '') + '</strong><br>' +
      escapeHtml(status.message || '') + (detail.length ? '<br>' + escapeHtml(detail.join(' · ')) : ''));
  }

  function deviceModeHelp(backend) {
    if (backend === 'mock') {
      return 'Mode simulé : aucun appareil n\'est contacté. Le transfert et l\'installation via ipainstaller sont simulés, ce qui permet de tester toute la boutique hors ligne.';
    }
    return 'Mode SSH réel : connexion à OpenSSH sur l\'appareil (root / alpine par défaut), algorithmes legacy activés automatiquement (ssh-rsa, diffie-hellman-group14-sha1, aes128-cbc, hmac-sha1). Le mot de passe reste en mémoire du serveur, n\'est jamais écrit sur disque ni renvoyé par l\'API.';
  }

  function renderDeviceView(config, status, statusError) {
    var view = byId('view');
    var backend = config.backend || 'mock';
    var disabledAttr = backend === 'ssh' ? '' : ' disabled="disabled"';
    var html = '<div class="view-head"><h1>Appareil &amp; connexion SSH</h1>' +
      '<p>Configure l\'iPad mini ou l\'iPod touch jailbreaké (OpenSSH + AppSync Unified) qui recevra les IPA. En cas d\'absence d\'ipainstaller, l\'IPA est simplement déposé dans /var/mobile/Documents.</p></div>' +
      '<div class="device-grid">' +
      '<div class="device-col device-col-status">' + renderDeviceStatusCard(status, statusError) + '</div>' +
      '<div class="device-col device-col-config">' +
      '<section class="card-panel">' +
      '<h2>Réglages de l\'appareil</h2>' +
      '<div class="form-row">' +
      '<div class="form-field"><label class="field-label" for="deviceBackend">Mode de connexion</label>' +
      '<select class="select" id="deviceBackend">' +
      '<option value="mock"' + selectedAttr(backend, 'mock') + '>Appareil simulé (démo / tests)</option>' +
      '<option value="ssh"' + selectedAttr(backend, 'ssh') + '>Appareil réel (SSH + ipainstaller)</option>' +
      '</select></div>' +
      '<div class="form-field"><label class="field-label" for="deviceHost">Adresse IP de l\'appareil</label>' +
      '<input class="input" id="deviceHost" type="text" inputmode="decimal" placeholder="192.168.1.50" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" maxlength="255" value="' + escapeHtml(config.host || '') + '"' + disabledAttr + '></div>' +
      '<div class="form-field form-field-half"><label class="field-label" for="devicePort">Port SSH</label>' +
      '<input class="input" id="devicePort" type="number" inputmode="numeric" min="1" max="65535" value="' + escapeHtml(config.port || 22) + '"' + disabledAttr + '></div>' +
      '<div class="form-field form-field-half"><label class="field-label" for="deviceUser">Utilisateur SSH</label>' +
      '<input class="input" id="deviceUser" type="text" placeholder="root" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" maxlength="64" value="' + escapeHtml(config.username || 'root') + '"' + disabledAttr + '></div>' +
      '<div class="form-field"><label class="field-label" for="devicePassword">Mot de passe SSH</label>' +
      '<input class="input" id="devicePassword" type="password" placeholder="Laisser vide pour conserver (alpine par défaut)" autocomplete="off" maxlength="256" value=""' + disabledAttr + '></div>' +
      '</div>' +
      '<p class="form-help" id="deviceModeHelp">' + escapeHtml(deviceModeHelp(backend)) + '</p>' +
      '<p class="form-help">Sur l\'appareil : active OpenSSH et AppSync Unified, règle <strong>Réglages &gt; Général &gt; Verrouillage auto</strong> sur <strong>Jamais</strong> pendant les installations, et garde l\'écran allumé. Algorithmes legacy : <code>ssh-rsa</code>, <code>diffie-hellman-group14-sha1</code>, <code>aes128-cbc</code>, <code>hmac-sha1</code>.</p>' +
      '<div class="form-actions">' +
      '<button type="button" class="btn btn-primary" id="deviceTestBtn" data-action="device-test">Tester la connexion</button>' +
      '<button type="button" class="btn btn-dark" id="deviceSaveBtn" data-action="device-save">Enregistrer</button>' +
      '</div>' +
      '<div class="test-result" id="deviceTestResult"></div>' +
      '</section></div></div>';
    view.innerHTML = html;
    bindDeviceForm();
  }

  function toggleDeviceFields() {
    var backendEl = byId('deviceBackend');
    var help = byId('deviceModeHelp');
    if (!backendEl) { return; }
    var enabled = backendEl.value === 'ssh';
    var ids = ['deviceHost', 'devicePort', 'deviceUser', 'devicePassword'];
    each(ids, function (id) {
      var el = byId(id);
      if (el) { el.disabled = !enabled; }
    });
    if (help) { help.textContent = deviceModeHelp(backendEl.value); }
  }

  function bindDeviceForm() {
    var backendEl = byId('deviceBackend');
    if (backendEl) { backendEl.onchange = toggleDeviceFields; }
    toggleDeviceFields();
  }

  function loadDeviceView() {
    var seq = state.deviceSeq + 1;
    state.deviceSeq = seq;
    byId('view').innerHTML = '<div class="view-head"><h1>Appareil &amp; connexion SSH</h1>' +
      '<p>Lecture de la configuration et test de l\'appareil en cours…</p></div>' +
      loadingCard('Connexion à l\'appareil (jusqu\'à quelques secondes en SSH)…');
    api('GET', '/api/device/config', null, function (err, config) {
      if (seq !== state.deviceSeq) { return; }
      if (err) {
        byId('view').innerHTML = '<div class="view-head"><h1>Appareil &amp; connexion SSH</h1></div>' +
          alertBox('error', '<strong>Configuration illisible.</strong> ' + escapeHtml(err) +
            ' <button type="button" class="btn btn-small btn-ghost" data-action="device-retry">Réessayer</button>');
        return;
      }
      state.deviceConfig = config;
      api('GET', '/api/device/status?refresh=1', null, function (statusErr, status) {
        if (seq !== state.deviceSeq) { return; }
        if (statusErr) {
          state.deviceStatus = null;
          renderDeviceView(config, null, statusErr);
        } else {
          state.deviceStatus = status;
          setDeviceChip(status, null);
          renderDeviceView(config, status, null);
        }
      }, 30000);
    }, 12000);
  }

  function readDeviceForm() {
    var backendEl = byId('deviceBackend');
    var hostEl = byId('deviceHost');
    var portEl = byId('devicePort');
    var userEl = byId('deviceUser');
    var passwordEl = byId('devicePassword');
    var port = parseInt(portEl ? portEl.value : '22', 10);
    var payload = {
      backend: backendEl ? backendEl.value : 'mock',
      host: hostEl ? trim(hostEl.value) : '',
      port: isNaN(port) ? 22 : port,
      username: userEl ? (trim(userEl.value) || 'root') : 'root'
    };
    var password = passwordEl ? passwordEl.value : '';
    if (password !== '') { payload.password = password; }
    return payload;
  }

  function validateDevicePayload(payload) {
    if (payload.backend === 'ssh' && !payload.host) {
      return 'Adresse IP ou nom d\'hôte requis pour le mode SSH.';
    }
    if (isNaN(payload.port) || payload.port < 1 || payload.port > 65535) {
      return 'Le port SSH doit être compris entre 1 et 65535.';
    }
    if (!payload.username) { return 'Nom d\'utilisateur SSH requis.'; }
    return '';
  }

  function setDeviceButtonsDisabled(disabled) {
    var testBtn = byId('deviceTestBtn');
    var saveBtn = byId('deviceSaveBtn');
    if (testBtn) { testBtn.disabled = disabled; }
    if (saveBtn) { saveBtn.disabled = disabled; }
  }

  function testDeviceFromForm(button) {
    var payload = readDeviceForm();
    var error = validateDevicePayload(payload);
    if (error) {
      renderTestResult(null, error);
      showToast(error);
      return;
    }
    setDeviceButtonsDisabled(true);
    var box = byId('deviceTestResult');
    if (box) { box.innerHTML = alertBox('info', 'Test de connexion en cours…'); }
    api('POST', '/api/device/test', payload, function (err, status) {
      setDeviceButtonsDisabled(false);
      if (err) {
        renderTestResult(null, err);
        showToast(err);
        return;
      }
      renderTestResult(status, null);
      showToast(status.state === 'ready' || status.state === 'transferred_only' ? 'Connexion testée avec succès.' : 'Test terminé : ' + (status.label || 'échec'));
    }, 40000);
  }

  function saveDeviceFromForm() {
    var payload = readDeviceForm();
    var error = validateDevicePayload(payload);
    if (error) {
      renderTestResult(null, error);
      showToast(error);
      return;
    }
    setDeviceButtonsDisabled(true);
    var box = byId('deviceTestResult');
    if (box) { box.innerHTML = alertBox('info', 'Enregistrement des réglages…'); }
    api('PUT', '/api/device/config', payload, function (err, config) {
      setDeviceButtonsDisabled(false);
      if (err) {
        renderTestResult(null, err);
        showToast(err);
        return;
      }
      state.deviceConfig = config;
      showToast('Réglages enregistrés. Test de l\'appareil…');
      loadDeviceView();
    }, 15000);
  }

  /* --------------------------------------------------------- event handling */

  function updateNav(name) {
    var activeId = name === 'jobs' ? 'navJobs' : (name === 'device' ? 'navDevice' : 'navStore');
    var ids = ['navStore', 'navJobs', 'navDevice'];
    each(ids, function (id) {
      var el = byId(id);
      if (!el) { return; }
      if (id === activeId) { addClass(el, 'active'); } else { removeClass(el, 'active'); }
    });
  }

  function parseRoute() {
    var hash = window.location.hash || '#/';
    var rest;
    var slash;
    if (hash === '#/device') { return { name: 'device' }; }
    if (hash === '#/jobs') { return { name: 'jobs' }; }
    if (hash.indexOf('#/app/') === 0) {
      rest = hash.substring(6);
      slash = rest.indexOf('/');
      if (slash > 0) {
        var provider = safeDecode(rest.substring(0, slash));
        var appId = safeDecode(rest.substring(slash + 1));
        if (provider && appId) { return { name: 'app', provider: provider, appId: appId }; }
      }
    }
    return { name: 'store' };
  }

  function handleRoute() {
    var route = parseRoute();
    state.route = route;
    updateNav(route.name);
    if (route.name === 'store') {
      document.title = 'RetroStore — La boutique rétro pour iOS 9';
      showStore();
    } else if (route.name === 'app') {
      loadDetail(route.provider, route.appId);
    } else if (route.name === 'jobs') {
      document.title = 'File d\'installation — RetroStore';
      renderJobs();
      refreshJobs();
    } else if (route.name === 'device') {
      document.title = 'Appareil — RetroStore';
      loadDeviceView();
    }
    window.scrollTo(0, 0);
  }

  function cancelJob(button) {
    var jobId = button.getAttribute('data-job-id');
    button.disabled = true;
    button.innerHTML = 'Annulation…';
    api('POST', '/api/jobs/' + encodeURIComponent(jobId) + '/cancel', {}, function (err, job) {
      if (err) {
        button.disabled = false;
        button.innerHTML = 'Annuler';
        showToast(err);
        return;
      }
      showToast('Annulation demandée.');
      updateQueueBadge();
      refreshJobs();
    }, 15000);
  }

  function retryJob(button) {
    var provider = button.getAttribute('data-provider');
    var appId = button.getAttribute('data-app-id');
    button.disabled = true;
    button.innerHTML = 'Relance…';
    api('POST', '/api/install', { provider: provider, app_id: appId }, function (err, data) {
      if (err) {
        button.disabled = false;
        button.innerHTML = 'Relancer';
        showToast(err);
        return;
      }
      showToast(data && data.deduplicated ? 'Installation déjà en cours.' : 'Installation relancée.');
      refreshJobs();
    }, 30000);
  }

  function findActionNode(target, root) {
    var node = target;
    while (node && node !== root) {
      if (node.getAttribute && node.getAttribute('data-action')) { return node; }
      node = node.parentNode;
    }
    return null;
  }

  function handleViewClick(ev) {
    var event = ev || window.event;
    var view = byId('view');
    var node = findActionNode(event.target || event.srcElement, view);
    if (!node) { return; }
    var action = node.getAttribute('data-action');
    if (action === 'install-app') {
      if (event.preventDefault) { event.preventDefault(); }
      installFromButton(node);
    } else if (action === 'cancel-job') {
      if (event.preventDefault) { event.preventDefault(); }
      cancelJob(node);
    } else if (action === 'retry-job') {
      if (event.preventDefault) { event.preventDefault(); }
      retryJob(node);
    } else if (action === 'retry-detail') {
      if (state.route && state.route.name === 'app') { loadDetail(state.route.provider, state.route.appId); }
    } else if (action === 'reset-filters') {
      state.filters = { q: '', provider: 'all', compatible: '1', page: 1 };
      var input = byId('searchInput');
      if (input) { input.value = ''; }
      loadSearch();
    } else if (action === 'retry-search') {
      loadSearch();
    } else if (action === 'page-prev') {
      if (state.filters.page > 1) {
        state.filters.page -= 1;
        window.scrollTo(0, 0);
        loadSearch();
      }
    } else if (action === 'page-next') {
      state.filters.page += 1;
      window.scrollTo(0, 0);
      loadSearch();
    } else if (action === 'device-test') {
      testDeviceFromForm(node);
    } else if (action === 'device-save') {
      saveDeviceFromForm();
    } else if (action === 'device-retry') {
      loadDeviceView();
    }
  }

  /* --------------------------------------------------------------- bootstrap */

  function init() {
    if (window.navigator && window.navigator.standalone) {
      addClass(document.body, 'standalone');
    }
    var form = byId('searchForm');
    if (form) {
      form.onsubmit = function (ev) {
        if (ev && ev.preventDefault) { ev.preventDefault(); }
        submitSearch();
        return false;
      };
    }
    var view = byId('view');
    if (view && view.addEventListener) {
      view.addEventListener('click', handleViewClick, false);
    }
    if (window.addEventListener) {
      window.addEventListener('hashchange', handleRoute, false);
    } else if (window.attachEvent) {
      window.attachEvent('onhashchange', handleRoute);
    }
    var input = byId('searchInput');
    if (input) { input.value = state.filters.q; }
    loadProviders(function () {
      var inputEl = byId('searchInput');
      if (inputEl) { inputEl.value = state.filters.q; }
      refreshDeviceChip(false);
      refreshJobs();
      handleRoute();
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, false);
  } else {
    init();
  }
})();
