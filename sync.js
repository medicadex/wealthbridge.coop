/**
 * WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED
 * Background Synchronisation Engine
 *
 * Responsibilities:
 * - Online / Offline detection with navigator.onLine + server heartbeat.
 * - Status pill UI: ONLINE | OFFLINE | SYNCING | SYNC COMPLETED | SYNC FAILED.
 * - Processes sync_queue items with exponential backoff and idempotency keys.
 * - Re-authenticates on 401 without wiping queued drafts.
 * - Triggers an incremental pull of dashboard/statement/transactions on reconnect.
 */
(function (global) {
  'use strict';

  const MAX_RETRIES = 5;
  const BASE_BACKOFF_MS = 2000;
  const HEARTBEAT_INTERVAL_MS = 30000; // 30s network check while online
  const RECONNECT_CHECK_MS = 5000;     // 5s retry interval when offline

  let _isOnline = navigator.onLine;
  let _isSyncing = false;
  let _heartbeatTimer = null;
  let _reconnectTimer = null;
  let _statusPillEl = null;
  let _pendingCountEl = null;

  // ── Offline read cache (generic GET interceptor) ──────────────────────
  // Network-first. Every successful JSON GET under /api/ is persisted to the
  // member-scoped module_cache (IndexedDB). When a request fails because the
  // device is offline, the last cached body is served instead, so dashboards,
  // dues, loans, targets and admin views stay usable without a bespoke cache
  // per module. Non-GET, blob/PDF and auth/handshake routes pass straight
  // through untouched.
  const CACHE_SKIP_PREFIXES = ['/api/auth/', '/api/health', '/api/squad/', '/api/upload'];
  let _offlineReadCacheInstalled = false;

  function _cacheMemberId() {
    const u = global.currentUser;
    return (u && u.id != null) ? String(u.id) : null;
  }

  function _cacheKeyForUrl(url) {
    try {
      const base = (global.location && global.location.origin) || 'http://localhost';
      const u = new URL(url, base);
      return u.pathname + (u.search || '');
    } catch (_) {
      return String(url);
    }
  }

  function installOfflineReadCache() {
    if (_offlineReadCacheInstalled || typeof global.fetch !== 'function') return;
    _offlineReadCacheInstalled = true;
    const nativeFetch = global.fetch.bind(global);

    global.fetch = function (input, init) {
      const url = (typeof input === 'string') ? input : (input && input.url);
      const method = String((init && init.method) || (input && input.method) || 'GET').toUpperCase();
      if (method !== 'GET' || typeof url !== 'string' || url.indexOf('/api/') === -1) {
        return nativeFetch(input, init);
      }

      const key = _cacheKeyForUrl(url);
      for (let i = 0; i < CACHE_SKIP_PREFIXES.length; i++) {
        if (key.indexOf(CACHE_SKIP_PREFIXES[i]) === 0) return nativeFetch(input, init);
      }

      const memberId = _cacheMemberId();

      return nativeFetch(input, init).then(function (res) {
        if (res && res.ok && memberId) {
          try {
            const ct = res.headers.get('content-type') || '';
            if (ct.indexOf('application/json') !== -1) {
              res.clone().json().then(function (body) {
                const LDB = global.WealthbridgeLocalDB;
                if (LDB && typeof LDB.saveModuleCache === 'function') {
                  LDB.saveModuleCache(memberId, key, body).catch(function () {});
                }
              }).catch(function () {});
            }
          } catch (_) {}
        }
        return res;
      }).catch(function (err) {
        const LDB = global.WealthbridgeLocalDB;
        if (!memberId || !LDB || typeof LDB.getModuleCache !== 'function') throw err;
        return LDB.getModuleCache(memberId, key).then(function (row) {
          if (row && row.data != null) {
            const headers = new Headers({ 'Content-Type': 'application/json' });
            headers.set('X-WB-Offline', '1');
            return new Response(JSON.stringify(row.data), { status: 200, statusText: 'OK (offline cache)', headers: headers });
          }
          throw err;
        });
      });
    };
  }

  // ── Status Pill ───────────────────────────────────────────────────────
  const STATUS_STYLES = {
    ONLINE:         { text: '🟢 ONLINE',          bg: 'bg-emerald-100', fg: 'text-emerald-800', border: 'border-emerald-300' },
    OFFLINE:        { text: '🔴 OFFLINE',          bg: 'bg-red-100',     fg: 'text-red-800',     border: 'border-red-300' },
    SYNCING:        { text: '🔄 SYNCING…',         bg: 'bg-blue-100',    fg: 'text-blue-800',    border: 'border-blue-300' },
    SYNC_COMPLETED: { text: '✅ SYNC COMPLETED',   bg: 'bg-emerald-100', fg: 'text-emerald-800', border: 'border-emerald-300' },
    SYNC_FAILED:    { text: '⚠️ SYNC FAILED',      bg: 'bg-amber-100',   fg: 'text-amber-800',   border: 'border-amber-300' },
  };

  function ensureStatusPill() {
    if (_statusPillEl) return;
    _statusPillEl = document.getElementById('wmc-sync-status-pill');
    if (!_statusPillEl) {
      _statusPillEl = document.createElement('div');
      _statusPillEl.id = 'wmc-sync-status-pill';
      _statusPillEl.className = 'fixed bottom-4 right-4 z-[9999] px-3 py-1.5 rounded-full text-[11px] font-bold border shadow-lg cursor-pointer transition-all duration-300';
      _statusPillEl.title = 'Network & sync status';
      _statusPillEl.addEventListener('click', () => {
        if (_isOnline && !_isSyncing) processQueue();
      });
      document.body.appendChild(_statusPillEl);
    }
    _pendingCountEl = document.getElementById('wmc-sync-pending-count');
    if (!_pendingCountEl) {
      _pendingCountEl = document.createElement('span');
      _pendingCountEl.id = 'wmc-sync-pending-count';
      _pendingCountEl.className = 'ml-1.5';
      _statusPillEl.appendChild(_pendingCountEl);
    }
  }

  function setStatus(statusKey) {
    ensureStatusPill();
    const s = STATUS_STYLES[statusKey] || STATUS_STYLES.ONLINE;
    _statusPillEl.className = `fixed bottom-4 right-4 z-[9999] px-3 py-1.5 rounded-full text-[11px] font-bold border shadow-lg cursor-pointer transition-all duration-300 ${s.bg} ${s.fg} ${s.border}`;
    // Update text node (before the pending-count span)
    const textNode = _statusPillEl.firstChild;
    if (textNode && textNode.nodeType === Node.TEXT_NODE) {
      textNode.textContent = s.text + ' ';
    } else {
      _statusPillEl.insertBefore(document.createTextNode(s.text + ' '), _statusPillEl.firstChild);
    }
  }

  async function updatePendingBadge() {
    const LDB = global.WealthbridgeLocalDB;
    if (!LDB || !_pendingCountEl) return;
    try {
      const pending = await LDB.getPendingSyncOperations();
      if (pending.length > 0) {
        _pendingCountEl.textContent = `(${pending.length} pending)`;
      } else {
        _pendingCountEl.textContent = '';
      }
    } catch (_) {
      _pendingCountEl.textContent = '';
    }
  }

  // ── Online / Offline Detection ────────────────────────────────────────
  function goOnline() {
    if (_isOnline) return;
    _isOnline = true;
    console.log('[WealthbridgeSync] Connectivity restored.');
    setStatus('ONLINE');
    stopReconnectTimer();
    startHeartbeat();
    // Trigger sync + incremental pull on reconnect
    processQueue().then(() => {
      pullIncrementalData();
    });
  }

  function goOffline() {
    if (!_isOnline) return;
    _isOnline = false;
    console.log('[WealthbridgeSync] Connectivity lost.');
    setStatus('OFFLINE');
    stopHeartbeat();
    startReconnectTimer();
    // Show offline banner on dashboard
    const banner = document.getElementById('wmc-offline-sync-banner');
    if (banner && !banner.classList.contains('hidden')) {
      // already showing cached data
    } else if (banner) {
      banner.textContent = '📡 You are currently offline. Data shown was last synchronised earlier.';
      banner.className = 'w-full text-center text-xs font-bold py-1.5 bg-amber-100 text-amber-800 border-b border-amber-300 rounded-lg';
      banner.classList.remove('hidden');
    }
  }

  async function heartbeat() {
    if (!global.API_BASE_URL) return;
    // The liveness probe is served at /health (not /api/health).
    const healthUrl = String(global.API_BASE_URL).replace(/\/api\/?$/, '') + '/health';
    try {
      const res = await fetch(healthUrl, {
        method: 'GET',
        cache: 'no-store',
        signal: AbortSignal.timeout(8000),
      });
      if (!res.ok) throw new Error('unhealthy');
      if (!_isOnline) goOnline();
    } catch (_) {
      if (_isOnline) goOffline();
    }
  }

  function startHeartbeat() {
    stopHeartbeat();
    _heartbeatTimer = setInterval(heartbeat, HEARTBEAT_INTERVAL_MS);
  }

  function stopHeartbeat() {
    if (_heartbeatTimer) { clearInterval(_heartbeatTimer); _heartbeatTimer = null; }
  }

  function startReconnectTimer() {
    stopReconnectTimer();
    _reconnectTimer = setInterval(async () => {
      if (navigator.onLine) {
        await heartbeat();
      }
    }, RECONNECT_CHECK_MS);
  }

  function stopReconnectTimer() {
    if (_reconnectTimer) { clearInterval(_reconnectTimer); _reconnectTimer = null; }
  }

  // ── Queue Processing ──────────────────────────────────────────────────
  async function processQueue() {
    const LDB = global.WealthbridgeLocalDB;
    if (!LDB || _isSyncing || !_isOnline) return;

    const pending = await LDB.getPendingSyncOperations();
    if (pending.length === 0) {
      await updatePendingBadge();
      return;
    }

    _isSyncing = true;
    setStatus('SYNCING');
    let allOk = true;

    for (const item of pending) {
      if (!_isOnline) { allOk = false; break; }

      try {
        const result = await dispatchSyncOperation(item);
        if (result.success) {
          await LDB.removeSyncQueueItem(item.id);
        } else if (result.authExpired) {
          // 401 — stop sync, prompt re-login but do NOT wipe queue
          console.warn('[WealthbridgeSync] Session expired during sync. Queue preserved.');
          allOk = false;
          break;
        } else {
          const retries = (item.retry_count || 0) + 1;
          if (retries >= MAX_RETRIES) {
            await LDB.updateSyncQueueItem(item.id, { status: 'PERMANENTLY_FAILED', retry_count: retries, last_error: result.error || 'Max retries exceeded' });
          } else {
            await LDB.updateSyncQueueItem(item.id, { status: 'FAILED', retry_count: retries, last_error: result.error || 'Unknown error' });
          }
          allOk = false;
        }
      } catch (err) {
        console.error('[WealthbridgeSync] Queue item error:', err);
        const retries = (item.retry_count || 0) + 1;
        await LDB.updateSyncQueueItem(item.id, { status: 'FAILED', retry_count: retries, last_error: String(err) });
        allOk = false;
      }
      await updatePendingBadge();
    }

    _isSyncing = false;
    setStatus(allOk ? 'SYNC_COMPLETED' : 'SYNC_FAILED');

    // Fade back to ONLINE after 4s if completed
    if (allOk) {
      setTimeout(() => { if (_isOnline && !_isSyncing) setStatus('ONLINE'); }, 4000);
    }
    await updatePendingBadge();
  }

  async function dispatchSyncOperation(item) {
    const token = localStorage.getItem('wmc_token') || localStorage.getItem('token');
    if (!token) return { success: false, authExpired: true };

    const headers = {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
      'Idempotency-Key': item.idempotency_key,
    };

    let url = '';
    let method = 'POST';
    let body = item.payload;

    switch (item.operation_type) {
      case 'LOAN_APPLICATION':
        // Route to the correct member-scoped endpoint and embed idempotency_key in body for redundancy
        url = `${global.API_BASE_URL}/members/${item.member_id}/loans`;
        body = { ...item.payload, idempotency_key: item.idempotency_key };
        break;
      case 'MARKETPLACE_PURCHASE_REQUEST':
        url = `${global.API_BASE_URL}/marketplace/orders`;
        break;
      case 'MEMBER_CONTRIBUTION':
        // Member self-reported monthly remittance. The backend de-duplicates on
        // the channel reference (unique lock), so reuse the idempotency key as a
        // stable reference to keep offline retries idempotent.
        url = `${global.API_BASE_URL}/contributions`;
        body = { ...item.payload };
        if (!body.channel_reference) body.channel_reference = item.idempotency_key;
        break;
      case 'MANUAL_PAYMENT':
        // Member-logged bank transfer with proof. De-duplicated on the bank
        // reference; fall back to the idempotency key when none was supplied.
        url = `${global.API_BASE_URL}/members/${item.member_id}/manual-payments`;
        body = { ...item.payload };
        if (!body.payment_reference) body.payment_reference = item.idempotency_key;
        break;
      default:
        console.warn('[WealthbridgeSync] Unknown operation_type:', item.operation_type);
        return { success: false, error: `Unknown operation type: ${item.operation_type}` };
    }

    const backoffMs = BASE_BACKOFF_MS * Math.pow(2, item.retry_count || 0);
    if (item.retry_count > 0) {
      await new Promise((r) => setTimeout(r, Math.min(backoffMs, 30000)));
    }

    try {
      const res = await fetch(url, { method, headers, body: JSON.stringify(body) });
      if (res.status === 401) {
        return { success: false, authExpired: true };
      }
      if (res.ok || res.status === 409) {
        // 409 Conflict = idempotency duplicate, treat as success
        return { success: true };
      }
      const errText = await res.text().catch(() => res.statusText);
      // Some endpoints report an idempotency duplicate as HTTP 400 with a
      // "duplicate"/"already submitted" message — treat that as de-duped success
      // so the outbox item is cleared instead of retrying forever.
      if (res.status === 400 && /duplicate|already been submitted|already exists/i.test(errText)) {
        return { success: true };
      }
      return { success: false, error: `HTTP ${res.status}: ${errText}` };
    } catch (err) {
      return { success: false, error: String(err) };
    }
  }

  // ── Incremental Data Pull on Reconnect ────────────────────────────────
  async function pullIncrementalData() {
    if (!global.currentUser) return;
    const memberId = global.currentUser.id;
    if (!memberId) return;

    // Re-fetch statement (dashboard)
    try {
      const res = await fetch(`${global.API_BASE_URL}/members/${memberId}/statement`);
      if (res.ok) {
        const stmt = await res.json();
        global.cachedStatement = stmt;
        if (typeof global.renderMemberStatement === 'function') {
          global.renderMemberStatement(stmt);
        }
        const LDB = global.WealthbridgeLocalDB;
        if (LDB) LDB.saveDashboardCache(memberId, stmt).catch(() => {});
        // Hide offline banner
        const banner = document.getElementById('wmc-offline-sync-banner');
        if (banner) banner.classList.add('hidden');
      }
    } catch (_) {}

    // Re-fetch recent transactions — delta since the last successful sync so a
    // reconnect only transfers rows that changed, then render the merged cache.
    try {
      const LDB = global.WealthbridgeLocalDB;
      const meta = LDB && typeof LDB.getSyncMeta === 'function' ? await LDB.getSyncMeta(memberId) : null;
      const txSince = meta && meta.last_tx_sync;
      const txUrl = txSince
        ? `${global.API_BASE_URL}/transactions?limit=15&consolidated=true&since=${encodeURIComponent(txSince)}`
        : `${global.API_BASE_URL}/transactions?limit=15&consolidated=true`;
      const res = await fetch(txUrl);
      if (res.ok) {
        const txns = await res.json();
        let rows = txns;
        if (LDB) {
          await LDB.upsertTransactions(memberId, txns);
          if (txSince) {
            const cached = await LDB.getTransactions(memberId, { offset: 0, limit: 15 });
            if (cached && cached.items && cached.items.length) rows = cached.items;
          }
        }
        if (typeof global.renderTransactionsTable === 'function') {
          global.renderTransactionsTable(rows);
        }
      }
    } catch (_) {}

    // Incremental marketplace catalogue delta pull using ?since=
    try {
      const LDB = global.WealthbridgeLocalDB;
      const lastMpSync = LDB && typeof LDB.getLastMarketplaceSync === 'function'
        ? await LDB.getLastMarketplaceSync()
        : null;
      const mpUrl = lastMpSync
        ? `${global.API_BASE_URL}/marketplace/catalogue?since=${encodeURIComponent(lastMpSync)}`
        : `${global.API_BASE_URL}/marketplace/catalogue`;
      const res = await fetch(mpUrl);
      if (res.ok) {
        const data = await res.json();
        const products = data.products || [];
        if (LDB) await LDB.saveMarketplaceCache(products, !lastMpSync);
      }
    } catch (_) {}
  }

  // ── Init ──────────────────────────────────────────────────────────────
  function init() {
    installOfflineReadCache();
    window.addEventListener('online', goOnline);
    window.addEventListener('offline', goOffline);

    // Initial state
    if (navigator.onLine) {
      _isOnline = true;
      startHeartbeat();
    } else {
      _isOnline = false;
    }

    // Build the pill once DOM is ready
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', () => {
        ensureStatusPill();
        setStatus(_isOnline ? 'ONLINE' : 'OFFLINE');
        updatePendingBadge();
      });
    } else {
      ensureStatusPill();
      setStatus(_isOnline ? 'ONLINE' : 'OFFLINE');
      updatePendingBadge();
    }
  }

  global.WealthbridgeSync = {
    init,
    processQueue,
    pullIncrementalData,
    installOfflineReadCache,
    isOnline: () => _isOnline,
    isSyncing: () => _isSyncing,
    goOnline,
    goOffline,
  };

  // Auto-init
  init();
})(window);
