/**
 * WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED
 * Local IndexedDB Storage Layer (Dexie.js)
 * Database Name: wealthbridge_local
 *
 * Security & Integrity Rules:
 * - PostgreSQL remains the single authoritative financial ledger.
 * - Never store passwords, BVN, NIN, PINs, or session/service-role tokens.
 * - All member-specific caches are isolated by member_id and purged on manual
 *   logout or account switching.
 */
(function (global) {
  'use strict';

  const DB_NAME = 'wealthbridge_local';
  const APP_CACHE_VERSION = 'wealthbridge-v6';
  const DEFAULT_CACHE_TTL_MS = 24 * 60 * 60 * 1000; // 24 hours soft staleness indicator

  const SENSITIVE_KEYS = new Set([
    'password',
    'password_hash',
    'bvn',
    'nin',
    'pin',
    'transaction_pin',
    'secret',
    'token',
    'session_token',
    'wmc_token',
    'service_role_key',
    'id_number',
    'bank_bvn',
    'means_of_id_number',
  ]);

  let db = null;
  let storageAvailable = true;

  function initDb() {
    if (db) return db;
    if (typeof global.Dexie === 'undefined') {
      console.warn('[WealthbridgeLocalDB] Dexie.js not loaded; offline cache disabled.');
      storageAvailable = false;
      return null;
    }
    try {
      db = new global.Dexie(DB_NAME);
      db.version(1).stores({
        member_profile: 'member_id, updated_at',
        dashboard_cache: 'member_id, updated_at',
        savings_cache: 'member_id, updated_at',
        transactions_cache: '[member_id+id], member_id, created_at, category, type',
        loan_drafts: '++local_id, member_id, idempotency_key, status, updated_at',
        marketplace_cache: 'id, category, status, updated_at',
        notification_cache: '[member_id+id], member_id, created_at, is_read',
        sync_queue: '++id, member_id, operation_type, status, idempotency_key, created_at, updated_at',
        sync_metadata: 'key',
      });
      // v2 adds a generic per-member module cache so any read endpoint (dues,
      // loans, admin, targets, banks, health, reports…) can be served offline
      // from IndexedDB without a bespoke table per module.
      db.version(2).stores({
        member_profile: 'member_id, updated_at',
        dashboard_cache: 'member_id, updated_at',
        savings_cache: 'member_id, updated_at',
        transactions_cache: '[member_id+id], member_id, created_at, category, type',
        loan_drafts: '++local_id, member_id, idempotency_key, status, updated_at',
        marketplace_cache: 'id, category, status, updated_at',
        notification_cache: '[member_id+id], member_id, created_at, is_read',
        sync_queue: '++id, member_id, operation_type, status, idempotency_key, created_at, updated_at',
        sync_metadata: 'key',
        module_cache: '[member_id+key], member_id, updated_at',
      });
      return db;
    } catch (err) {
      console.warn('[WealthbridgeLocalDB] Failed to initialize IndexedDB:', err);
      storageAvailable = false;
      return null;
    }
  }

  function resolveMemberId(userOrId) {
    if (!userOrId) return null;
    if (typeof userOrId === 'string' || typeof userOrId === 'number') {
      return String(userOrId);
    }
    const id = userOrId.id ?? userOrId.member_id ?? userOrId.member_code;
    return id != null ? String(id) : null;
  }

  function stripSensitiveFields(obj) {
    if (!obj || typeof obj !== 'object') return obj;
    if (Array.isArray(obj)) return obj.map(stripSensitiveFields);
    const clean = {};
    for (const [key, val] of Object.entries(obj)) {
      if (SENSITIVE_KEYS.has(key.toLowerCase())) continue;
      if (val && typeof val === 'object') {
        clean[key] = stripSensitiveFields(val);
      } else {
        clean[key] = val;
      }
    }
    return clean;
  }

  function sanitizeProfile(user) {
    if (!user || typeof user !== 'object') return null;
    const member_id = resolveMemberId(user);
    if (!member_id) return null;
    const clean = stripSensitiveFields({
      member_id,
      id: user.id ?? null,
      member_code: user.member_code ?? null,
      full_name: user.full_name ?? '',
      email: user.email ?? '',
      phone: user.phone ?? '',
      membership_tier: user.membership_tier ?? user.tier ?? null,
      status: user.status ?? null,
      primary_role: user.primary_role ?? null,
      is_executive: Boolean(user.is_executive),
      is_admin_only: Boolean(user.is_admin_only),
      updated_at: new Date().toISOString(),
    });
    return clean;
  }

  async function safeRun(fn, fallback = null) {
    const instance = initDb();
    if (!instance || !storageAvailable) return fallback;
    try {
      return await fn(instance);
    } catch (err) {
      console.warn('[WealthbridgeLocalDB] Storage operation failed:', err);
      return fallback;
    }
  }

  async function ensureActiveAccount(memberId) {
    const id = resolveMemberId(memberId);
    if (!id) return false;
    return safeRun(async (instance) => {
      const activeMeta = await instance.sync_metadata.get('active_member_id');
      if (activeMeta && activeMeta.value && activeMeta.value !== id) {
        await clearAllSensitiveData({ keepQueueForOtherMembers: false });
      }
      await instance.sync_metadata.put({
        key: 'active_member_id',
        value: id,
        updated_at: new Date().toISOString(),
      });
      await instance.sync_metadata.put({
        key: 'app_cache_version',
        value: APP_CACHE_VERSION,
        updated_at: new Date().toISOString(),
      });
      return true;
    }, false);
  }

  async function clearAllSensitiveData(options = {}) {
    const { keepDrafts = false } = options;
    return safeRun(async (instance) => {
      await instance.member_profile.clear();
      await instance.dashboard_cache.clear();
      await instance.savings_cache.clear();
      await instance.transactions_cache.clear();
      await instance.notification_cache.clear();
      await instance.module_cache.clear();
      if (!keepDrafts) {
        await instance.loan_drafts.clear();
        await instance.sync_queue.clear();
      }
      await instance.sync_metadata.delete('active_member_id');
      return true;
    }, false);
  }

  async function clearMemberData(memberId) {
    const id = resolveMemberId(memberId);
    if (!id) return false;
    return safeRun(async (instance) => {
      await instance.member_profile.where('member_id').equals(id).delete();
      await instance.dashboard_cache.where('member_id').equals(id).delete();
      await instance.savings_cache.where('member_id').equals(id).delete();
      await instance.transactions_cache.where('member_id').equals(id).delete();
      await instance.notification_cache.where('member_id').equals(id).delete();
      await instance.module_cache.where('member_id').equals(id).delete();
      await instance.loan_drafts.where('member_id').equals(id).delete();
      await instance.sync_queue.where('member_id').equals(id).delete();
      await instance.sync_metadata.delete(`sync:${id}`);
      return true;
    }, false);
  }

  async function saveMemberProfile(user) {
    const clean = sanitizeProfile(user);
    if (!clean) return false;
    await ensureActiveAccount(clean.member_id);
    return safeRun((instance) => instance.member_profile.put(clean), false);
  }

  async function getMemberProfile(memberId) {
    const id = resolveMemberId(memberId);
    if (!id) return null;
    return safeRun((instance) => instance.member_profile.get(id), null);
  }

  async function saveDashboardCache(memberId, payload) {
    const id = resolveMemberId(memberId);
    if (!id || !payload) return false;
    const now = new Date().toISOString();
    const record = {
      member_id: id,
      data: stripSensitiveFields(payload),
      updated_at: now,
    };
    return safeRun(async (instance) => {
      await instance.dashboard_cache.put(record);
      await updateSyncMeta(id, { last_successful_sync: now });
      return true;
    }, false);
  }

  async function getDashboardCache(memberId) {
    const id = resolveMemberId(memberId);
    if (!id) return null;
    return safeRun((instance) => instance.dashboard_cache.get(id), null);
  }

  async function saveSavingsCache(memberId, payload) {
    const id = resolveMemberId(memberId);
    if (!id || !payload) return false;
    const now = new Date().toISOString();
    return safeRun(
      (instance) =>
        instance.savings_cache.put({
          member_id: id,
          data: stripSensitiveFields(payload),
          updated_at: now,
        }),
      false
    );
  }

  async function getSavingsCache(memberId) {
    const id = resolveMemberId(memberId);
    if (!id) return null;
    return safeRun((instance) => instance.savings_cache.get(id), null);
  }

  // ── Generic module cache (offline-first reads for any endpoint) ────────────
  // Lets the sync engine persist and replay any JSON GET response (dues, loans,
  // admin, targets, banks, health, reports…) without a bespoke table per module.
  async function saveModuleCache(memberId, key, payload) {
    const id = resolveMemberId(memberId);
    if (!id || !key) return false;
    const now = new Date().toISOString();
    return safeRun(
      (instance) =>
        instance.module_cache.put({
          member_id: id,
          key: String(key),
          data: stripSensitiveFields(payload),
          updated_at: now,
        }),
      false
    );
  }

  async function getModuleCache(memberId, key) {
    const id = resolveMemberId(memberId);
    if (!id || !key) return null;
    return safeRun(
      (instance) => instance.module_cache.get([id, String(key)]),
      null
    );
  }

  async function clearModuleCache(memberId = null) {
    const id = resolveMemberId(memberId);
    return safeRun(async (instance) => {
      if (id) {
        await instance.module_cache.where('member_id').equals(id).delete();
      } else {
        await instance.module_cache.clear();
      }
      return true;
    }, false);
  }

  async function upsertTransactions(memberId, items) {
    const id = resolveMemberId(memberId);
    if (!id || !Array.isArray(items) || items.length === 0) return 0;
    const now = new Date().toISOString();
    const rows = items
      .filter((tx) => tx && (tx.id != null || tx.reference || tx.tx_ref))
      .map((tx) => {
        const clean = stripSensitiveFields(tx);
        const txId = String(tx.id ?? tx.reference ?? tx.tx_ref);
        return {
          ...clean,
          member_id: id,
          id: txId,
          created_at: tx.created_at || tx.payment_date || tx.date || now,
          category: tx.category || tx.contribution_type || 'general',
          type: tx.type || tx.direction || 'credit',
          cached_at: now,
        };
      });
    if (rows.length === 0) return 0;
    return safeRun(async (instance) => {
      await instance.transactions_cache.bulkPut(rows);
      await updateSyncMeta(id, { last_tx_sync: now });
      return rows.length;
    }, 0);
  }

  async function getTransactions(memberId, options = {}) {
    const id = resolveMemberId(memberId);
    if (!id) return { items: [], total: 0 };
    const { offset = 0, limit = 25 } = options;
    return safeRun(async (instance) => {
      const all = await instance.transactions_cache
        .where('member_id')
        .equals(id)
        .toArray();
      all.sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
      return {
        items: all.slice(offset, offset + limit),
        total: all.length,
      };
    }, { items: [], total: 0 });
  }

  async function upsertNotifications(memberId, items) {
    const id = resolveMemberId(memberId);
    if (!id || !Array.isArray(items)) return 0;
    const now = new Date().toISOString();
    const rows = items
      .filter((n) => n && n.id != null)
      .map((n) => ({
        ...stripSensitiveFields(n),
        member_id: id,
        id: String(n.id),
        created_at: n.created_at || now,
        is_read: Boolean(n.is_read),
        cached_at: now,
      }));
    return safeRun(async (instance) => {
      if (rows.length > 0) {
        await instance.notification_cache.bulkPut(rows);
      }
      await updateSyncMeta(id, { last_notif_sync: now });
      return rows.length;
    }, 0);
  }

  async function getNotifications(memberId) {
    const id = resolveMemberId(memberId);
    if (!id) return [];
    return safeRun(async (instance) => {
      const list = await instance.notification_cache.where('member_id').equals(id).toArray();
      list.sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
      return list;
    }, []);
  }

  async function saveMarketplaceCache(items, replace = false) {
    if (!Array.isArray(items)) return 0;
    const now = new Date().toISOString();
    const rows = items
      .filter((item) => item && item.id != null)
      .map((item) => ({
        ...stripSensitiveFields(item),
        id: String(item.id),
        category: item.category || item.category_name || 'general',
        status: item.status || 'approved',
        updated_at: item.updated_at || now,
        cached_at: now,
      }));
    return safeRun(async (instance) => {
      if (replace) {
        await instance.marketplace_cache.clear();
      }
      if (rows.length > 0) {
        await instance.marketplace_cache.bulkPut(rows);
      }
      await instance.sync_metadata.put({
        key: 'last_marketplace_sync',
        value: now,
        updated_at: now,
      });
      return rows.length;
    }, 0);
  }

  async function getLastMarketplaceSync() {
    return safeRun(async (instance) => {
      const row = await instance.sync_metadata.get('last_marketplace_sync');
      return row ? row.value : null;
    }, null);
  }

  async function getMarketplaceCache(filter = {}) {
    return safeRun(async (instance) => {
      let list = await instance.marketplace_cache.toArray();
      if (filter.category && filter.category !== 'all') {
        list = list.filter((i) => String(i.category).toLowerCase() === String(filter.category).toLowerCase());
      }
      if (filter.search) {
        const q = String(filter.search).toLowerCase();
        list = list.filter(
          (i) =>
            String(i.title || i.name || '').toLowerCase().includes(q) ||
            String(i.description || '').toLowerCase().includes(q)
        );
      }
      return list;
    }, []);
  }

  function generateIdempotencyKey(prefix = 'wb') {
    if (global.crypto && typeof global.crypto.randomUUID === 'function') {
      return `${prefix}_${global.crypto.randomUUID()}`;
    }
    return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
  }

  async function saveLoanDraft(memberId, draftPayload) {
    const id = resolveMemberId(memberId);
    if (!id) return null;
    const now = new Date().toISOString();
    const record = {
      member_id: id,
      idempotency_key: draftPayload.idempotency_key || generateIdempotencyKey('loan'),
      status: draftPayload.status || 'DRAFT - NOT SUBMITTED',
      payload: stripSensitiveFields(draftPayload),
      created_at: draftPayload.created_at || now,
      updated_at: now,
    };
    return safeRun(async (instance) => {
      if (draftPayload.local_id) {
        record.local_id = draftPayload.local_id;
        await instance.loan_drafts.put(record);
        return record.local_id;
      }
      return await instance.loan_drafts.add(record);
    }, null);
  }

  async function getLoanDrafts(memberId) {
    const id = resolveMemberId(memberId);
    if (!id) return [];
    return safeRun(async (instance) => {
      const list = await instance.loan_drafts.where('member_id').equals(id).toArray();
      list.sort((a, b) => String(b.updated_at || '').localeCompare(String(a.updated_at || '')));
      return list;
    }, []);
  }

  async function deleteLoanDraft(localId) {
    return safeRun((instance) => instance.loan_drafts.delete(localId), false);
  }

  async function enqueueSyncOperation(memberId, operationType, payload, idempotencyKey = null) {
    const id = resolveMemberId(memberId);
    if (!id || !operationType) return null;
    const now = new Date().toISOString();
    const key = idempotencyKey || generateIdempotencyKey(operationType.toLowerCase());
    return safeRun(async (instance) => {
      const existing = await instance.sync_queue
        .where('idempotency_key')
        .equals(key)
        .first();
      if (existing) {
        return existing.id;
      }
      return await instance.sync_queue.add({
        member_id: id,
        operation_type: operationType,
        payload: stripSensitiveFields(payload),
        created_at: now,
        updated_at: now,
        status: 'PENDING',
        retry_count: 0,
        idempotency_key: key,
        last_error: null,
      });
    }, null);
  }

  async function getPendingSyncOperations(memberId = null) {
    return safeRun(async (instance) => {
      let items = await instance.sync_queue
        .where('status')
        .anyOf(['PENDING', 'FAILED'])
        .toArray();
      if (memberId) {
        const id = resolveMemberId(memberId);
        items = items.filter((item) => item.member_id === id);
      }
      items.sort((a, b) => String(a.created_at).localeCompare(String(b.created_at)));
      return items;
    }, []);
  }

  async function updateSyncQueueItem(id, patch) {
    return safeRun(
      (instance) =>
        instance.sync_queue.update(id, {
          ...patch,
          updated_at: new Date().toISOString(),
        }),
      false
    );
  }

  async function removeSyncQueueItem(id) {
    return safeRun((instance) => instance.sync_queue.delete(id), false);
  }

  async function getSyncMeta(memberId) {
    const id = resolveMemberId(memberId);
    if (!id) return null;
    return safeRun((instance) => instance.sync_metadata.get(`sync:${id}`), null);
  }

  async function updateSyncMeta(memberId, patch) {
    const id = resolveMemberId(memberId);
    if (!id) return false;
    const key = `sync:${id}`;
    return safeRun(async (instance) => {
      const current = (await instance.sync_metadata.get(key)) || {
        key,
        member_id: id,
        data_version: 1,
        app_cache_version: APP_CACHE_VERSION,
      };
      await instance.sync_metadata.put({
        ...current,
        ...patch,
        updated_at: new Date().toISOString(),
      });
      return true;
    }, false);
  }

  function isStale(isoTimestamp, ttlMs = DEFAULT_CACHE_TTL_MS) {
    if (!isoTimestamp) return true;
    const ts = Date.parse(isoTimestamp);
    if (Number.isNaN(ts)) return true;
    return Date.now() - ts > ttlMs;
  }

  global.WealthbridgeLocalDB = {
    DB_NAME,
    APP_CACHE_VERSION,
    DEFAULT_CACHE_TTL_MS,
    initDb,
    resolveMemberId,
    sanitizeProfile,
    stripSensitiveFields,
    ensureActiveAccount,
    clearAllSensitiveData,
    clearMemberData,
    saveMemberProfile,
    getMemberProfile,
    saveDashboardCache,
    getDashboardCache,
    saveSavingsCache,
    getSavingsCache,
    saveModuleCache,
    getModuleCache,
    clearModuleCache,
    upsertTransactions,
    getTransactions,
    upsertNotifications,
    getNotifications,
    saveMarketplaceCache,
    getMarketplaceCache,
    getLastMarketplaceSync,
    generateIdempotencyKey,
    saveLoanDraft,
    getLoanDrafts,
    deleteLoanDraft,
    enqueueSyncOperation,
    getPendingSyncOperations,
    updateSyncQueueItem,
    removeSyncQueueItem,
    getSyncMeta,
    updateSyncMeta,
    isStale,
  };
})(window);
