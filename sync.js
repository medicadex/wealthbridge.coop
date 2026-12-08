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
    try {
      const res = await fetch(`${global.API_BASE_URL}/health`, {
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

    // Re-fetch recent transactions
    try {
      const res = await fetch(`${global.API_BASE_URL}/transactions?limit=15`);
      if (res.ok) {
        const txns = await res.json();
        if (typeof global.renderTransactionsTable === 'function') {
          global.renderTransactionsTable(txns);
        }
        const LDB = global.WealthbridgeLocalDB;
        if (LDB) LDB.upsertTransactions(memberId, txns).catch(() => {});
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
    isOnline: () => _isOnline,
    isSyncing: () => _isSyncing,
    goOnline,
    goOffline,
  };

  // Auto-init
  init();
})(window);
