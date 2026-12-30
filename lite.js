/* =============================================================================
   WEALTHBRIDGE LITE (v2.0) — lightweight member app
   -----------------------------------------------------------------------------
   Served at /lite and loaded by the mobile shell (server.url -> /lite).
   Flow:  password sign-in  ->  create 4-digit PIN (sealed on-device)
          ->  PIN / fingerprint unlock  ->  dashboard / payments / settings
   Reuses the existing backend contracts and the native WealthbridgeBiometric
   plugin (Keystore-backed vault) — no new secrets leave the device.
   ============================================================================= */
(function () {
  "use strict";

  var MAIN_APP_URL = "https://wealthbridge-app.onrender.com";
  var K_DEVICE_TOKEN = "wmc_device_token";
  var K_PIN_HASH = "wmc_login_pin_hash";
  var K_PIN_SALT = "wmc_login_pin_salt";
  var K_PIN_FAILS = "wmc_login_pin_fails";
  var K_FP_ENABLED = "wmc_fingerprint_enabled";
  var MAX_PIN_ATTEMPTS = 5;

  var state = {
    token: null,
    user: null,
    fpEnabled: false,
    busy: false,
    notifications: [],
    pwFrom: "password"
  };

  // ── tiny DOM helpers ──────────────────────────────────────────────────────
  function $(id) { return document.getElementById(id); }
  function val(id) { var el = $(id); return el ? String(el.value || "").trim() : ""; }
  function setText(id, t) { var el = $(id); if (el) el.textContent = t; }
  function show(id, on) { var el = $(id); if (el) el.classList.toggle("hidden", !on); }

  var _toastTimer = null;
  function toast(msg) {
    var t = $("toast");
    if (!t) return;
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(_toastTimer);
    _toastTimer = setTimeout(function () { t.classList.remove("show"); }, 3200);
  }

  function copyText(text, label) {
    var valStr = String(text || "").trim();
    if (!valStr) return;
    var okMsg = (label || "Text") + " copied.";
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(valStr).then(function () { toast(okMsg); }).catch(function () {
        fallbackCopy(valStr, okMsg);
      });
    } else {
      fallbackCopy(valStr, okMsg);
    }
  }
  function fallbackCopy(valStr, okMsg) {
    try {
      var ta = document.createElement("textarea");
      ta.value = valStr;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      toast(okMsg);
    } catch (_) {
      toast(valStr);
    }
  }

  function ngn(v) {
    var n = Number(v || 0);
    if (!isFinite(n)) n = 0;
    return "\u20A6" + n.toLocaleString("en-NG", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function isoDate(d) {
    var m = ("0" + (d.getMonth() + 1)).slice(-2);
    var day = ("0" + d.getDate()).slice(-2);
    return d.getFullYear() + "-" + m + "-" + day;
  }

  function extractErr(data, fallback) {
    if (!data) return fallback || "Something went wrong. Please try again.";
    var d = data.detail || data.message || data.error;
    if (Array.isArray(d)) d = d.length && (d[0].msg || d[0].message) ? (d[0].msg || d[0].message) : JSON.stringify(d[0]);
    if (typeof d === "object" && d) d = d.message || JSON.stringify(d);
    return d || fallback || "Something went wrong. Please try again.";
  }

  // ── secure storage: native Keystore vault, localStorage fallback (web) ─────
  function nativePlugin() {
    try {
      var C = window.Capacitor;
      if (C && typeof C.isNativePlatform === "function" && C.isNativePlatform() &&
          C.Plugins && C.Plugins.WealthbridgeBiometric) {
        return C.Plugins.WealthbridgeBiometric;
      }
    } catch (_) {}
    return null;
  }

  var Store = {
    get: function (key) {
      var p = nativePlugin();
      if (p && typeof p.getSecret === "function") {
        return p.getSecret({ key: key }).then(function (r) {
          return (r && r.value != null && r.value !== "") ? r.value : null;
        }).catch(function () { return null; });
      }
      try { return Promise.resolve(localStorage.getItem("wmc_lite_" + key)); } catch (_) { return Promise.resolve(null); }
    },
    set: function (key, value) {
      var p = nativePlugin();
      if (p && typeof p.setSecret === "function") {
        return p.setSecret({ key: key, value: String(value) }).then(function () { return true; }).catch(function () { return false; });
      }
      try { localStorage.setItem("wmc_lite_" + key, String(value)); return Promise.resolve(true); } catch (_) { return Promise.resolve(false); }
    },
    del: function (key) {
      var p = nativePlugin();
      if (p && typeof p.deleteSecret === "function") {
        return p.deleteSecret({ key: key }).then(function () { return true; }).catch(function () { return false; });
      }
      try { localStorage.removeItem("wmc_lite_" + key); return Promise.resolve(true); } catch (_) { return Promise.resolve(false); }
    }
  };

  // ── Offline read cache ────────────────────────────────────────────────────
  // Network-first cache for authenticated JSON GETs so the member app keeps
  // working without a connection. Only non-sensitive read payloads are stored
  // (auth/handshake routes are never cached); the cache is purged on sign-out.
  var K_CACHE_PREFIX = "wmc_lite_cache_";
  function cacheRead(path) {
    try {
      var raw = localStorage.getItem(K_CACHE_PREFIX + path);
      return raw ? JSON.parse(raw) : null;
    } catch (_) { return null; }
  }
  function cacheWrite(path, data) {
    try { localStorage.setItem(K_CACHE_PREFIX + path, JSON.stringify(data)); } catch (_) {}
  }
  function clearReadCache() {
    try {
      Object.keys(localStorage).forEach(function (k) {
        if (k.indexOf(K_CACHE_PREFIX) === 0) localStorage.removeItem(k);
      });
    } catch (_) {}
  }

  function setNetStatus() {
    var bar = $("offline-bar");
    if (bar) bar.classList.toggle("hidden", navigator.onLine);
  }

  var Bio = {
    available: function () {
      var p = nativePlugin();
      if (!p || typeof p.isAvailable !== "function") return Promise.resolve(false);
      return p.isAvailable().then(function (r) { return !!(r && r.available); }).catch(function () { return false; });
    },
    authenticate: function (subtitle) {
      var p = nativePlugin();
      if (!p || typeof p.authenticate !== "function") return Promise.resolve(false);
      return p.authenticate({ title: "Wealthbridge sign-in", subtitle: subtitle || "Confirm your identity to continue" })
        .then(function (r) { return !!(r && r.verified); })
        .catch(function () { return false; });
    }
  };

  async function sha256Hex(str) {
    var enc = new TextEncoder().encode(str);
    var buf = await crypto.subtle.digest("SHA-256", enc);
    return Array.prototype.map.call(new Uint8Array(buf), function (b) {
      return ("0" + b.toString(16)).slice(-2);
    }).join("");
  }

  function randomSalt() {
    var a = new Uint8Array(16);
    (window.crypto || window.msCrypto).getRandomValues(a);
    return Array.prototype.map.call(a, function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
  }

  // ── API helper ────────────────────────────────────────────────────────────
  async function api(path, opts) {
    opts = opts || {};
    var method = String(opts.method || "GET").toUpperCase();
    var headers = { "X-Client-Channel": "LITE" };
    if (opts.auth !== false && state.token) headers["Authorization"] = "Bearer " + state.token;
    var body = opts.body;
    if (body && !(body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(body);
    }
    // Authenticated JSON reads are cached; auth & sensitive PII routes never are.
    var cacheable = method === "GET" && opts.auth !== false && opts.cache !== false &&
      path.indexOf("/api/") === 0 &&
      path.indexOf("/api/auth/") !== 0 &&
      path.indexOf("/profile") === -1 &&
      path.indexOf("/onboarding-status") !== -1 === false;

    var res;
    try {
      res = await fetch(path, { method: method, headers: headers, body: body });
    } catch (netErr) {
      var cached = cacheable ? cacheRead(path) : null;
      if (cached != null) return cached;
      var isOff = (typeof navigator !== "undefined" && navigator.onLine === false);
      var msg = isOff
        ? "You appear to be offline. Please reconnect and try again."
        : ("Connection error (" + (netErr && netErr.message ? netErr.message : "Network Error") + "). Please try again.");
      var offlineErr = new Error(msg);
      offlineErr.offline = isOff;
      throw offlineErr;
    }

    var data = {};
    try { data = await res.json(); } catch (_) {}
    if (!res.ok) {
      if (res.status === 401 && opts.auth !== false) {
        state.token = null;
        clearReadCache();
        Store.get(K_PIN_HASH).then(function (h) {
          if (h) showUnlock();
          else showLogin("Your session expired. Please sign in again.");
        });
      }
      var rawMsg = extractErr(data, "Request failed.");
      if (String(rawMsg).indexOf(String(res.status)) === -1) {
        rawMsg = rawMsg + " (Error " + res.status + ")";
      }
      var err = new Error(rawMsg);
      err.status = res.status;
      err.code = data && data.code;
      throw err;
    }
    if (cacheable) cacheWrite(path, data);
    return data;
  }

  // ── view router ───────────────────────────────────────────────────────────
  function showView(name) {
    var views = document.querySelectorAll(".view");
    for (var i = 0; i < views.length; i++) {
      views[i].classList.toggle("active", views[i].getAttribute("data-view") === name);
    }
    window.scrollTo(0, 0);
  }

  // ── keypad ────────────────────────────────────────────────────────────────
  function buildKeypad(container, onDigit, onBack) {
    if (!container) return;
    var layout = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "", "0", "\u232B"];
    container.innerHTML = "";
    layout.forEach(function (k) {
      var b = document.createElement("button");
      b.type = "button";
      if (k === "") { b.style.visibility = "hidden"; }
      else if (k === "\u232B") { b.textContent = k; b.className = "sub"; b.setAttribute("data-kpback", "1"); }
      else { b.textContent = k; b.setAttribute("data-digit", k); }
      container.appendChild(b);
    });
    container.onclick = function (e) {
      var t = e.target.closest("button");
      if (!t) return;
      if (t.getAttribute("data-digit")) onDigit(t.getAttribute("data-digit"));
      else if (t.getAttribute("data-kpback")) onBack();
    };
  }

  var pin = { mode: null, buffer: "", first: "" };

  function renderDots() {
    var ids = ["dots-setup", "dots-unlock", "dots-chg"];
    ids.forEach(function (id) {
      var box = $(id);
      if (!box) return;
      var dots = box.querySelectorAll("i");
      for (var i = 0; i < dots.length; i++) dots[i].classList.toggle("on", i < pin.buffer.length);
    });
  }

  function resetPin(mode) {
    pin.mode = mode;
    pin.buffer = "";
    pin.first = "";
    renderDots();
  }

  function pinError(view, msg) {
    var map = { setup: "setup-err", unlock: "unlock-err", chg: "chg-err" };
    var el = $(map[view]);
    if (el) el.textContent = msg || "";
    if (msg) {
      var dots = $("dots-" + view);
      if (dots) { dots.classList.add("shake"); setTimeout(function () { dots.classList.remove("shake"); }, 420); }
    }
  }

  function onPinDigit(d) {
    if (pin.buffer.length >= 4) return;
    pin.buffer += d;
    renderDots();
    if (pin.buffer.length === 4) setTimeout(pinComplete, 130);
  }

  function onPinBack() {
    pin.buffer = pin.buffer.slice(0, -1);
    renderDots();
  }

  async function pinComplete() {
    var entered = pin.buffer;
    if (pin.mode === "setup") return setupPinStep(entered);
    if (pin.mode === "unlock") return unlockWithPin(entered);
    if (pin.mode === "chg-current") return changePinCurrent(entered);
    if (pin.mode === "chg-new") return changePinNew(entered);
    if (pin.mode === "chg-confirm") return changePinConfirm(entered);
  }

  // ══════════════════════ AUTH FLOWS ══════════════════════
  function showLogin(msg) {
    showView("login");
    setText("login-err", msg || "");
    try { var li = $("login-identifier"); if (li && !li.value) li.value = localStorage.getItem("wmc_lite_last_id") || ""; } catch (_) {}
  }

  async function showUnlock() {
    var hash = await Store.get(K_PIN_HASH);
    var dt = await Store.get(K_DEVICE_TOKEN);
    if (!hash || !dt) { showLogin(); return; }
    if (state.user) setText("unlock-name", (state.user.full_name || state.user.member_code || "MEMBER").toUpperCase());
    resetPin("unlock");
    pinError("unlock", "");
    showView("unlock");
    var fpBtn = $("btn-fp-unlock");
    if (fpBtn) {
      var showFp = state.fpEnabled && (await Bio.available());
      fpBtn.classList.toggle("hidden", !showFp);
    }
  }

  async function doPasswordLogin() {
    if (state.busy) return;
    var identifier = val("login-identifier");
    var password = $("login-password") ? $("login-password").value : "";
    if (!identifier || !password) { setText("login-err", "Enter your member ID/email and password."); return; }
    state.busy = true;
    var btn = $("login-btn");
    if (btn) { btn.disabled = true; btn.textContent = "Signing in\u2026"; }
    setText("login-err", "");
    try {
      var data = await api("/api/auth/login", { method: "POST", auth: false, body: { identifier: identifier, password: password } });
      state.token = data.token;
      state.user = data.user;
      try { localStorage.setItem("wmc_lite_last_id", identifier); } catch (_) {}
      if (state.user && state.user.must_change_password) { openPasswordChange("password"); return; }
      await ensureDeviceToken();
      var existingPin = await Store.get(K_PIN_HASH);
      if (existingPin) { await routeAfterAuth(); }
      else { startPinSetup(); }
    } catch (e) {
      setText("login-err", e.message || "Sign-in failed.");
    } finally {
      state.busy = false;
      if (btn) { btn.disabled = false; btn.textContent = "Sign in"; }
    }
  }

  async function ensureDeviceToken() {
    var existing = await Store.get(K_DEVICE_TOKEN);
    if (existing) return existing;
    var name = "Android device";
    try { if (window.Capacitor && window.Capacitor.getPlatform) name = window.Capacitor.getPlatform() || name; } catch (_) {}
    var data = await api("/api/auth/device-token", { method: "POST", body: { device_name: name } });
    if (data && data.device_token) await Store.set(K_DEVICE_TOKEN, data.device_token);
    return data && data.device_token;
  }

  function startPinSetup() {
    resetPin("setup");
    pinError("setup", "");
    setText("setup-prompt", "Choose a 4-digit PIN. You'll use it to sign in from now on.");
    showView("pin-setup");
  }

  function setupPinStep(entered) {
    pinError("setup", "");
    if (!pin.first) {
      pin.first = entered;
      pin.buffer = "";
      renderDots();
      setText("setup-prompt", "Re-enter your PIN to confirm.");
      return;
    }
    if (entered !== pin.first) {
      pin.first = "";
      pin.buffer = "";
      renderDots();
      setText("setup-prompt", "Choose a 4-digit PIN. You'll use it to sign in from now on.");
      pinError("setup", "PINs did not match. Try again.");
      return;
    }
    var salt = randomSalt();
    sha256Hex(salt + entered).then(async function (hash) {
      await Store.set(K_PIN_SALT, salt);
      await Store.set(K_PIN_HASH, hash);
      toast("PIN created. Use it to sign in next time.");
      routeAfterAuth();
    });
  }

  function unlockWithPin(entered) {
    Store.get(K_PIN_SALT).then(function (salt) {
      if (!salt) { showLogin(""); return; }
      return sha256Hex(salt + entered).then(function (hash) {
        return Store.get(K_PIN_HASH).then(async function (stored) {
          if (stored && hash === stored) {
            await Store.del(K_PIN_FAILS);
            pinError("unlock", "");
            return deviceLogin();
          }
          var fails = parseInt((await Store.get(K_PIN_FAILS)) || "0", 10) + 1;
          await Store.set(K_PIN_FAILS, String(fails));
          pin.buffer = "";
          renderDots();
          if (fails >= MAX_PIN_ATTEMPTS) {
            await forgetDevice();
            showLogin("Too many incorrect PIN attempts. Please sign in with your password.");
            return;
          }
          pinError("unlock", "Incorrect PIN (" + (MAX_PIN_ATTEMPTS - fails) + " attempt" + (MAX_PIN_ATTEMPTS - fails === 1 ? "" : "s") + " left).");
        });
      });
    });
  }

  async function switchUser() {
    state.token = null;
    state.user = null;
    await forgetDevice();
    try { localStorage.removeItem("wmc_lite_last_id"); } catch (_) {}
    if ($("login-identifier")) $("login-identifier").value = "";
    if ($("login-password")) $("login-password").value = "";
    showLogin("");
  }

  async function deviceLogin() {
    var dt = await Store.get(K_DEVICE_TOKEN);
    if (!dt) { await forgetDevice(); showLogin("Please sign in with your password."); return; }
    try {
      var data = await api("/api/auth/device-login", { method: "POST", auth: false, body: { device_token: dt } });
      state.token = data.token;
      state.user = data.user;
      if (state.user && state.user.must_change_password) { openPasswordChange("device"); return; }
      await routeAfterAuth();
    } catch (e) {
      if (e.status === 401 && (e.code === "PASSWORD_CHANGED" || e.code === "PASSWORD_RESET")) {
        // The member changed (or an admin reset) their password on another device.
        // The server revoked this device's token, so force a fresh password sign-in.
        await forgetDevice();
        var pwMsg = e.message || "Password change detected. Please sign in with your new password.";
        showLogin(pwMsg);
        toast(pwMsg);
      } else if (e.status === 401 || e.status === 403) {
        await forgetDevice();
        showLogin("Your saved sign-in has expired. Please sign in with your password.");
      } else {
        pin.buffer = "";
        renderDots();
        pinError("unlock", e.message || "Sign-in failed. Please try again.");
      }
    }
  }

  async function fingerprintUnlock() {
    if (!(await Bio.available())) { toast("No fingerprint or biometric is set up on this device."); return; }
    var ok = await Bio.authenticate("Sign in to Wealthbridge");
    if (!ok) return;
    await deviceLogin();
  }

  async function forgetDevice() {
    state.fpEnabled = false;
    clearReadCache();
    await Store.del(K_DEVICE_TOKEN);
    await Store.del(K_PIN_HASH);
    await Store.del(K_PIN_SALT);
    await Store.del(K_PIN_FAILS);
    await Store.del(K_FP_ENABLED);
  }

  // Mandatory password change — a member who signed in with a default/reset
  // password cannot set a PIN or reach the dashboard until they change it.
  function openPasswordChange(from) {
    state.pwFrom = from || "password";
    setText("pwc-subtitle", from === "device"
      ? "Your password was reset. Set a new password to continue."
      : "You signed in with a default password. Create your own password to continue.");
    ["pwc-old", "pwc-new", "pwc-confirm"].forEach(function (id) { var e = $(id); if (e) e.value = ""; });
    setText("pwc-err", "");
    showView("password-change");
  }

  async function submitPasswordChange() {
    var errEl = $("pwc-err");
    var oldP = $("pwc-old") ? $("pwc-old").value : "";
    var newP = $("pwc-new") ? $("pwc-new").value : "";
    var confP = $("pwc-confirm") ? $("pwc-confirm").value : "";
    if (errEl) errEl.textContent = "";
    if (!oldP || !newP || !confP) { if (errEl) errEl.textContent = "Fill in all password fields."; return; }
    if (newP.length < 8) { if (errEl) errEl.textContent = "Your new password must be at least 8 characters."; return; }
    if (newP !== confP) { if (errEl) errEl.textContent = "The new passwords do not match."; return; }
    if (oldP === newP) { if (errEl) errEl.textContent = "Choose a password different from the current one."; return; }
    var btn = $("btn-pwc-submit");
    if (btn) { btn.disabled = true; btn.textContent = "Updating\u2026"; }
    try {
      await api("/api/auth/change-password", { method: "POST", body: { old_password: oldP, new_password: newP } });
      if (state.user) state.user.must_change_password = false;
      toast("Password updated. Your account is now secured.");
      if (state.pwFrom === "device") {
        // Changing the password revokes all device tokens server-side, so start clean.
        await forgetDevice();
        showLogin("Your password has been updated. Please sign in with your new password.");
        return;
      }
      await ensureDeviceToken();
      var existingPin = await Store.get(K_PIN_HASH);
      if (existingPin) await routeAfterAuth();
      else startPinSetup();
    } catch (e) {
      if (errEl) errEl.textContent = e.message || "Could not update your password.";
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Update password"; }
    }
  }

  // ══════════════════════ DASHBOARD ══════════════════════
  function openDashboard() {
    var u = state.user || {};
    setText("dash-name", u.full_name || u.member_code || "Member");
    setText("drawer-who", (u.full_name || "Member") + (u.member_code ? " · " + u.member_code : ""));
    var st = $("dash-status");
    if (st) { st.textContent = (u.membership_status || u.status || "ACTIVE").replace(/_/g, " "); }
    showView("dashboard");
    loadDashboard();
    verifyPendingSquad();
    loadNotifications();
    maybeShowNotifPrompt();
    syncPush();
  }

  function setDashLoading() {
    setText("dash-savings", "\u2026");
    setText("dash-shares", "\u2026");
    setText("dash-welfare", "\u2026");
    setText("adv-expected", "\u2026");
    setText("adv-outstanding", "\u2026");
  }

  async function loadDashboard() {
    setDashLoading();
    var mid = state.user && state.user.id;
    if (!mid) return;
    var month = new Date().toISOString().slice(0, 7);
    try {
      var results = await Promise.all([
        api("/api/members/" + mid + "/statement"),
        api("/api/members/" + mid + "/payment-advice/current?period=" + month).catch(function () { return null; }),
        api("/api/members/" + mid + "/statement").catch(function () { return null; })
      ]);
      renderDashboard(results[0], results[1]);
    } catch (e) {
      toast("Could not load your dashboard. " + (e.message || ""));
    }
  }

  var K_HIDE_BAL = "wmc_lite_hide_balances";
  var _hideBalances = false;
  try { _hideBalances = localStorage.getItem(K_HIDE_BAL) === "1"; } catch (_) {}
  var _balRaw = {};

  function applyBalanceVisibility() {
    var btn = $("btn-toggle-balances");
    if (btn) btn.innerHTML = _hideBalances ? "&#128065; Show" : "&#128065; Hide";
    var mask = "\u20A6\u2022\u2022\u2022\u2022\u2022\u2022";
    ["dash-savings", "dash-shares", "dash-welfare", "adv-expected", "adv-outstanding"].forEach(function (id) {
      if (_balRaw[id] != null) setText(id, _hideBalances ? mask : _balRaw[id]);
    });
    if (_balRaw["dash-savings-sub"] != null) {
      setText("dash-savings-sub", _hideBalances ? "Available for use: " + mask : _balRaw["dash-savings-sub"]);
    }
    if (_balRaw["adv-foot"] != null) {
      setText("adv-foot", _hideBalances ? "Amounts hidden" : _balRaw["adv-foot"]);
    }
  }

  function toggleBalances() {
    _hideBalances = !_hideBalances;
    try { localStorage.setItem(K_HIDE_BAL, _hideBalances ? "1" : "0"); } catch (_) {}
    applyBalanceVisibility();
  }

  function renderDashboard(stmt, advice) {
    if (stmt) {
      var total = stmt.total_savings_balance_ngn != null ? stmt.total_savings_balance_ngn : stmt.savings_balance;
      var avail = stmt.available_savings_balance != null ? stmt.available_savings_balance : total;
      _balRaw["dash-savings"] = ngn(total);
      _balRaw["dash-savings-sub"] = "Available for use: " + ngn(avail);
      var shares = stmt.total_share_equity_ngn != null ? stmt.total_share_equity_ngn : stmt.share_capital;
      _balRaw["dash-shares"] = ngn(shares);
      setText("dash-share-units", (stmt.share_units != null ? stmt.share_units : (stmt.units_held || 0)) + " units");
      _balRaw["dash-welfare"] = ngn(stmt.welfare_balance);
      setText("dash-toc-pill", (stmt.toc_points != null ? stmt.toc_points : 0) + " pts \u00B7 " + (stmt.toc_tier || "BRONZE"));
    }
    renderAdvice(advice && advice.data ? advice.data : null);
    applyBalanceVisibility();
  }

  function renderAdvice(adv) {
    var month = new Date().toLocaleString("en-NG", { month: "long", year: "numeric" }).toUpperCase();
    if (!adv || !adv.totals) {
      setText("adv-period", month);
      setText("adv-status", "NO ADVICE");
      _balRaw["adv-expected"] = ngn(0);
      _balRaw["adv-outstanding"] = ngn(0);
      $("adv-bar").style.width = "0%";
      _balRaw["adv-foot"] = "No payment advice has been issued for this month yet.";
      applyBalanceVisibility();
      return;
    }
    setText("adv-period", (adv.billing_period || month).toString().toUpperCase());
    var st = $("adv-status");
    st.textContent = (adv.status || "DUE").replace(/_/g, " ");
    st.className = "pill " + (/paid|settled|cleared/i.test(adv.status || "") ? "paid" : "due");
    var t = adv.totals || {};
    _balRaw["adv-expected"] = ngn(t.total_expected);
    _balRaw["adv-outstanding"] = ngn(t.outstanding_balance);
    var pct = adv.progress_percent != null ? adv.progress_percent : (t.total_expected ? Math.min(100, (t.total_paid / t.total_expected) * 100) : 100);
    $("adv-bar").style.width = Math.max(0, Math.min(100, pct)) + "%";
    _balRaw["adv-foot"] = "Paid " + ngn(t.total_paid) + " of " + ngn(t.total_expected) +
      (adv.due_date ? " \u00B7 due " + String(adv.due_date).slice(0, 10) : "");
    applyBalanceVisibility();
  }

  // ══════════════════════ PAYMENT PAGE ══════════════════════
  function openPayment() {
    showView("payment");
    var d = $("rcpt-date");
    if (d && !d.value) d.value = new Date().toISOString().slice(0, 10);
    loadPaymentOptions();
  }

  async function loadPaymentOptions() {
    var mid = state.user && state.user.id;

    // A. Cooperative bank accounts
    try {
      var banks = await api("/api/cooperative-bank-accounts");
      var list = (banks && banks.data) || [];
      renderCoopBanks(list);
      populateReceiptBankSelect("rcpt-bank", list);
    } catch (e) {
      renderCoopBanks([]);
    }

    // B. Dedicated Virtual Account
    try {
      var dva = await api("/api/members/" + mid + "/dedicated-account");
      renderDva(dva);
    } catch (e) {
      renderDva(null);
    }
  }

  function acctHtml(bank, acct, name) {
    return '<div class="acct">' +
      '<div class="kpi">' + esc(bank || "Bank") + '</div>' +
      '<div class="acctno">' + esc(acct || "\u2014") + '</div>' +
      '<div class="muted" style="font-size:12px">' + esc(name || "") + '</div>' +
      (acct ? '<div style="text-align:right;margin-top:10px"><button type="button" class="copy" data-copy="' + esc(acct) + '">Copy account number</button></div>' : "") +
      '</div>';
  }

  function renderCoopBanks(list) {
    var box = $("polaris-body");
    if (!box) return;
    if (!list || !list.length) {
      box.innerHTML = '<p class="hint">Cooperative bank account details are currently unavailable. Please try again shortly.</p>';
      return;
    }
    box.innerHTML = list.map(function (acct) {
      return acctHtml(acct.bank_name || "Cooperative Bank", acct.account_number, acct.account_name);
    }).join("");
  }

  function populateReceiptBankSelect(selectId, list) {
    var sel = $(selectId);
    if (!sel) return;
    if (!list || !list.length) {
      sel.innerHTML = '<option value="Polaris Bank Limited">Polaris Bank Limited</option>';
      return;
    }
    sel.innerHTML = list.map(function (acct) {
      var bn = String(acct.bank_name || "Cooperative Bank").trim();
      var num = String(acct.account_number || "").trim();
      var label = num ? (bn + " — " + num) : bn;
      return '<option value="' + esc(bn) + '">' + esc(label) + '</option>';
    }).join("");
  }

  function renderDva(resp) {
    var box = $("dva-body");
    if (!box) return;
    if (resp && resp.is_locked) {
      box.innerHTML = '<p class="hint">' + esc(resp.message || "Your dedicated virtual account is not yet available. Complete your compulsory KYC to unlock it.") + '</p>';
      return;
    }
    var d = (resp && resp.data) || null;
    if (!d || !d.account_number) {
      box.innerHTML = '<p class="hint">No dedicated virtual account is available for your profile yet.</p>';
      return;
    }
    box.innerHTML = acctHtml(d.bank_name || "Dedicated Virtual Account", d.account_number, d.account_name) +
      '<p class="hint">Transfers to this account are credited to your savings ledger automatically.</p>';
  }

  var K_PENDING_SQD = "wmc_pending_squad_ref";
  var K_PENDING_SQD_PURPOSE = "wmc_pending_squad_purpose";

  function setPendingSquadRef(ref, purpose) {
    try {
      if (ref) localStorage.setItem(K_PENDING_SQD, String(ref));
      if (purpose) localStorage.setItem(K_PENDING_SQD_PURPOSE, String(purpose));
      else localStorage.removeItem(K_PENDING_SQD_PURPOSE);
    } catch (_) {}
  }
  function clearPendingSquadRef() {
    try {
      localStorage.removeItem(K_PENDING_SQD);
      localStorage.removeItem(K_PENDING_SQD_PURPOSE);
    } catch (_) {}
  }

  function closeSquadIframeModal(verify) {
    var f = $("squad-checkout-frame");
    if (f) f.src = "about:blank";
    show("squad-checkout-modal", false);
    if (verify) verifyPendingSquad();
  }

  async function launchSquadCheckoutInApp(opts) {
    var amt = Number(opts.amount || 0);
    var purpose = opts.purpose || "Monthly Contribution";
    var pendingPurpose = opts.pendingPurpose || "";
    var u = state.user || {};
    var email = u.email || "wealthbridge.coopsociety@gmail.com";
    var SquadCtor = (typeof window.squad !== "undefined" && window.squad)
      || (typeof Squad !== "undefined" && Squad)
      || (typeof SquadWidget !== "undefined" && SquadWidget)
      || null;

    // 1. If Squad inline widget is loaded, open it directly with a fresh client ref.
    //    Do NOT call /api/squad/initialize first, as that pre-registers the same ref
    //    on Squad and causes "unable to initiate transaction [duplicate reference]".
    if (SquadCtor) {
      try {
        var pkRes = await api("/api/squad/public-key", { auth: false, cache: false });
        var pubKey = (pkRes && pkRes.public_key) || "";
        if (pubKey) {
          var freshRef = "WMC-SQD-" + (u.id || "M") + "-" + Date.now() + "-" + Math.floor(1000 + Math.random() * 9000);
          setPendingSquadRef(freshRef, pendingPurpose);
          var inst = new SquadCtor({
            key: pubKey,
            email: email,
            amount: Math.round(amt * 100),
            currency_code: "NGN",
            transaction_ref: freshRef,
            pass_charge: true,
            metadata: {
              member_id: u.id,
              member_code: u.member_code,
              purpose: purpose
            },
            onLoad: function () {},
            onClose: function () { verifyPendingSquad(); },
            onSuccess: function (tx) {
              if (tx && (tx.transaction_ref || tx.reference)) {
                setPendingSquadRef(tx.transaction_ref || tx.reference, pendingPurpose);
              }
              verifyPendingSquad();
            }
          });
          inst.setup();
          inst.open();
          return;
        }
      } catch (_) {}
    }

    // 2. Fallback: initialize server-side and open checkout_url in the in-app iframe modal.
    var res = await api("/api/squad/initialize", {
      method: "POST",
      body: { amount: amt, purpose: purpose, callback_url: MAIN_APP_URL + "/lite" }
    });
    var d = (res && res.data) || {};
    var checkoutUrl = d.checkout_url || d.checkoutUrl || d.url;
    var initRef = d.transaction_ref || d.reference || "";
    if (initRef) setPendingSquadRef(initRef, pendingPurpose);
    if (checkoutUrl) {
      var frame = $("squad-checkout-frame");
      if (frame) {
        frame.src = checkoutUrl;
        show("squad-checkout-modal", true);
        return;
      }
      window.location.href = checkoutUrl;
    } else {
      toast("Could not start Squad checkout. Please try again.");
    }
  }

  async function squadPay() {
    var amt = parseFloat(val("squad-amount"));
    if (!isFinite(amt) || amt <= 0) { toast("Enter a valid amount to pay."); return; }
    var btn = $("btn-squad");
    if (btn) { btn.disabled = true; btn.textContent = "Starting checkout\u2026"; }
    try {
      await launchSquadCheckoutInApp({ amount: amt, purpose: "Monthly Contribution", pendingPurpose: "" });
    } catch (e) {
      toast(e.message || "Squad checkout failed.");
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Pay with Squad"; }
    }
  }

  // After returning from the Squad checkout (or on app resume), verify the pending
  // reference server-side so the member's ledger is credited without needing the PWA.
  async function verifyPendingSquad() {
    if (!state.token) return;
    var ref = "";
    try { ref = localStorage.getItem(K_PENDING_SQD) || ""; } catch (_) {}
    // Squad may also hand the reference back as a query param on the callback URL.
    try {
      var m = /[?&](?:reference|transaction_ref|trxref)=([^&#]+)/.exec(window.location.search || "");
      if (m && m[1]) { ref = decodeURIComponent(m[1]); setPendingSquadRef(ref); }
    } catch (_) {}
    if (!ref) return;
    try {
      var res = await api("/api/squad/verify/" + encodeURIComponent(ref));
      var cr = res && res.credit_result;
      // Only a terminal, genuinely-credited outcome should clear the pending reference.
      // A "pending" (Squad still settling) or "UNMATCHED" (no member resolved yet) response must
      // keep the reference so it is retried on the next app resume — otherwise the payment is
      // silently stranded.
      var credited = cr && (cr.status === "ALREADY_PROCESSED" || (cr.status === "SUCCESS" && cr.member_id));
      if (credited) {
        var sqPurpose = "";
        try { sqPurpose = localStorage.getItem(K_PENDING_SQD_PURPOSE) || ""; } catch (_) {}
        clearPendingSquadRef();
        try {
          if (window.history && window.history.replaceState) {
            window.history.replaceState({}, "", window.location.pathname);
          }
        } catch (_) {}
        if (sqPurpose === "REGISTRATION" && state.user && state.user.id) {
          try {
            await api("/api/members/" + state.user.id + "/squad-registration-success", {
              method: "POST",
              body: { transaction_ref: ref }
            });
          } catch (_) {}
          state.user.registration_fee_paid = true;
          toast("Onboarding fee confirmed! All cooperative features are now active.");
          openDashboard();
          return;
        }
        toast("Payment received. Your account has been credited.");
        loadDashboard();
      } else if (cr && cr.status === "UNMATCHED") {
        toast("Payment found, but we could not match it to your account yet. Please contact the treasury office.");
      } else {
        // Payment not yet settled at Squad — keep the reference and retry automatically.
        toast("Your payment is still being confirmed. It will be credited automatically.");
      }
    } catch (e) {
      // Transient/network error — keep the reference and retry on the next resume.
    }
  }

  async function prepareReceiptUploadFile(file) {
    if (!file) return file;
    var isImg = (file.type && file.type.indexOf("image/") === 0) || /\.(jpg|jpeg|png|webp|heic)$/i.test(file.name || "");
    if (!isImg || file.size <= 900000) {
      // Materialize Android content:// URI bytes in memory so WebView fetch() never fails with ERR_UPLOAD_FILE_CHANGED
      try {
        var buf = await file.arrayBuffer();
        return new File([buf], file.name || "receipt.jpg", { type: file.type || "application/octet-stream" });
      } catch (_) {
        return file;
      }
    }
    return await new Promise(function (resolve) {
      var reader = new FileReader();
      reader.onload = function (ev) {
        var img = new Image();
        img.onload = function () {
          var maxSide = 1400;
          var w = img.width, h = img.height;
          if (w > maxSide || h > maxSide) {
            if (w >= h) { h = Math.round(h * maxSide / w); w = maxSide; }
            else { w = Math.round(w * maxSide / h); h = maxSide; }
          }
          var c = document.createElement("canvas");
          c.width = w; c.height = h;
          c.getContext("2d").drawImage(img, 0, 0, w, h);
          c.toBlob(function (blob) {
            if (!blob) { resolve(file); return; }
            var base = String(file.name || "receipt").replace(/\.[^.]+$/, "");
            resolve(new File([blob], base + ".jpg", { type: "image/jpeg" }));
          }, "image/jpeg", 0.82);
        };
        img.onerror = function () { resolve(file); };
        img.src = ev.target.result;
      };
      reader.onerror = function () { resolve(file); };
      reader.readAsDataURL(file);
    });
  }

  async function submitReceipt() {
    var amount = parseFloat(val("rcpt-amount"));
    var ref = val("rcpt-ref");
    var date = val("rcpt-date");
    var fileEl = $("rcpt-file");
    var file = fileEl && fileEl.files ? fileEl.files[0] : null;
    var errEl = $("rcpt-err");
    if (errEl) errEl.textContent = "";
    if (!isFinite(amount) || amount <= 0) { if (errEl) errEl.textContent = "Enter the amount you transferred."; return; }
    if (!ref || ref.length < 3) { if (errEl) errEl.textContent = "Enter the transfer reference (at least 3 characters)."; return; }
    if (!file) { if (errEl) errEl.textContent = "Attach your payment receipt."; return; }

    var btn = $("btn-upload-receipt");
    if (btn) { btn.disabled = true; btn.textContent = "Uploading\u2026"; }
    try {
      var readyFile = await prepareReceiptUploadFile(file);
      var fd = new FormData();
      fd.append("file", readyFile, (readyFile && readyFile.name) || (file && file.name) || "receipt.jpg");
      var up = await api("/api/upload", { method: "POST", body: fd });
      var mid = state.user && state.user.id;
      await api("/api/members/" + mid + "/manual-payments", {
        method: "POST",
        body: {
          amount: amount,
          payment_reference: ref,
          payment_date: date || undefined,
          bank_name: val("rcpt-bank") || "Polaris Bank Limited",
          narration: "Mobile App Receipt Upload",
          receipt_file_path: up.file_url,
          receipt_mime_type: up.mime_type
        }
      });
      toast("Receipt submitted. Treasury will verify and credit your account.");
      if (errEl) errEl.textContent = "";
      ["rcpt-amount", "rcpt-ref"].forEach(function (id) { var e = $(id); if (e) e.value = ""; });
      if (fileEl) fileEl.value = "";
    } catch (e) {
      if (errEl) errEl.textContent = e.message || "Could not submit your receipt.";
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Submit receipt for verification"; }
    }
  }

  // ══════════════════════ TRANSACTION HISTORY (max 6 months) ══════════════════════
  function sixMonthsAgo() {
    var d = new Date();
    d.setMonth(d.getMonth() - 6);
    return d;
  }

  function openTransactions() {
    var today = new Date();
    var first = new Date(today.getFullYear(), today.getMonth(), 1);
    var toEl = $("txn-to"), fromEl = $("txn-from");
    if (toEl && !toEl.value) toEl.value = isoDate(today);
    if (fromEl && !fromEl.value) fromEl.value = isoDate(first);
    var min = isoDate(sixMonthsAgo());
    [fromEl, toEl].forEach(function (el) {
      if (!el) return;
      el.setAttribute("min", min);
      el.setAttribute("max", isoDate(today));
    });
    setText("txn-err", "");
    showView("transactions");
  }

  async function loadTransactions() {
    var from = val("txn-from"), to = val("txn-to");
    var errEl = $("txn-err"), listEl = $("txn-list");
    if (errEl) errEl.textContent = "";
    if (!from || !to) { if (errEl) errEl.textContent = "Choose a start and end date."; return; }
    if (from > to) { if (errEl) errEl.textContent = "The start date must be before the end date."; return; }
    if (from < isoDate(sixMonthsAgo())) {
      if (errEl) {
        errEl.innerHTML = "History older than 6 months isn\u2019t available here. " +
          "<button type='button' class='copy' id='txn-open-web'>Open the full app</button>.";
        var b = $("txn-open-web");
        if (b) b.onclick = function () { goExternal("dues"); };
      }
      return;
    }
    if (listEl) listEl.innerHTML = '<div class="card"><div class="skel" style="width:70%"></div></div>';
    var btn = $("btn-txn-load");
    if (btn) { btn.disabled = true; btn.textContent = "Loading\u2026"; }
    try {
      var mid = state.user && state.user.id;
      // Consolidated ledger: one deposit = one row. A remittance split across
      // buckets (e.g. savings + shares) is grouped by its channel reference so it
      // counts once — matching the Financial Health payment count.
      var res = await api("/api/members/" + mid + "/unified-ledger?limit=500");
      var data = (res && res.data) || {};
      var entries = Array.isArray(data.entries) ? data.entries : [];
      var filtered = entries.filter(function (e) {
        var d = String(e.date || "").slice(0, 10);
        return d && d >= from && d <= to;
      });
      renderTxns(filtered);
    } catch (e) {
      if (listEl) listEl.innerHTML = "";
      if (errEl) errEl.textContent = e.message || "Could not load transactions.";
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "View transactions"; }
    }
  }

  function breakdownPills(d) {
    if (!d) return "";
    var labels = [
      ["savings", "Savings"], ["shares", "Shares"], ["welfare", "Welfare"],
      ["registration", "Registration"], ["admin_levy", "Dev Due"],
      ["loan", "Loan"], ["fines", "Fines"], ["targets", "Target"]
    ];
    var out = [];
    labels.forEach(function (p) {
      var v = Number(d[p[0]] || 0);
      if (v > 0) out.push("<span>" + p[1] + ": " + ngn(v) + "</span>");
    });
    return out.join("");
  }

  function renderTxns(rows) {
    var listEl = $("txn-list");
    if (!listEl) return;
    if (!rows.length) {
      listEl.innerHTML = '<div class="card"><p class="hint">No transactions found in this date range.</p></div>';
      return;
    }
    rows.sort(function (a, b) {
      return String(b.date || "").localeCompare(String(a.date || ""));
    });
    var html = "";
    rows.forEach(function (e) {
      var isCredit = String(e.direction || "").toUpperCase() === "INFLOW" ||
                     String(e.type || "").toUpperCase() === "CREDIT";
      var date = String(e.date || "").slice(0, 10);
      var title = e.narration || e.category || e.transaction_ref || "Transaction";
      var ref = e.channel_reference || e.transaction_ref || "";
      if (ref === title) ref = "";
      var pills = breakdownPills(e.distribution);
      html += '<div class="txn ' + (isCredit ? "credit" : "debit") + '">' +
        '<div style="min-width:0">' +
        '<div style="font-size:13.5px;font-weight:700">' + esc(title) + '</div>' +
        '<div class="d">' + esc(date) + (ref ? " \u00B7 " + esc(ref) : "") + '</div>' +
        (pills ? '<div class="split">' + pills + '</div>' : '') +
        '</div>' +
        '<div class="amt">' + (isCredit ? "+" : "\u2212") + ngn(e.amount) + '</div></div>';
    });
    listEl.innerHTML = html;
  }

  // ══════════════════════ NOTIFICATIONS ══════════════════════
  var K_NOTIF_ENABLED = "wmc_notif_enabled";

  function activeView() {
    var v = document.querySelector(".view.active");
    return v ? v.getAttribute("data-view") : "";
  }

  function unreadCount() {
    var n = 0;
    for (var i = 0; i < state.notifications.length; i++) if (!state.notifications[i].is_read) n++;
    return n;
  }

  function renderNotifBadge() {
    var n = unreadCount();
    var b = $("notif-badge");
    if (b) { b.textContent = n > 99 ? "99+" : String(n); b.classList.toggle("hidden", n === 0); }
    var d = $("drawer-notif-count");
    if (d) { d.textContent = n > 0 ? String(n) + " new" : ""; d.classList.toggle("hidden", n === 0); }
  }

  async function loadNotifications() {
    if (!state.token) return;
    try {
      var data = await api("/api/notifications");
      state.notifications = Array.isArray(data) ? data : ((data && data.data) || []);
    } catch (_) {
      // Network hiccup — keep whatever we last had.
      return;
    }
    renderNotifBadge();
    if (activeView() === "notifications") renderNotifications();
  }

  function renderNotifications() {
    var listEl = $("notif-list");
    if (!listEl) return;
    if (!state.notifications.length) {
      listEl.innerHTML = '<div class="card"><p class="hint">You have no notifications yet.</p></div>';
      return;
    }
    var html = "";
    state.notifications.forEach(function (n) {
      var isRead = Boolean(n.is_read);
      var when = n.created_at ? String(n.created_at).replace("T", " ").slice(0, 16) : "";
      html += '<div class="notif' + (isRead ? "" : " unread") + '" data-notif-view="' + n.id + '" style="cursor:pointer">' +
        (isRead ? "" : '<span class="dot"></span>') +
        '<div class="t">' + esc(n.title || "Notification") + '</div>' +
        (n.message ? '<div class="m">' + esc(n.message) + '</div>' : '') +
        (when ? '<div class="dt">' + esc(when) + '</div>' : '') +
        '<div class="actions">' +
        '<button type="button" data-notif-view="' + n.id + '">Open</button>' +
        (isRead
          ? '<button type="button" class="gray" data-notif-unread="' + n.id + '">Mark unread</button>'
          : '<button type="button" data-notif-read="' + n.id + '">Mark read</button>') +
        '</div></div>';
    });
    listEl.innerHTML = html;
  }

  function openNotifications() {
    showView("notifications");
    loadNotifications().then(renderNotifications);
    renderNotifications();
  }

  async function markNotifRead(id, read) {
    var item = null;
    for (var i = 0; i < state.notifications.length; i++) {
      if (Number(state.notifications[i].id) === Number(id)) { item = state.notifications[i]; break; }
    }
    if (item) item.is_read = read;
    renderNotifBadge();
    renderNotifications();
    try {
      await api("/api/notifications/" + id + (read ? "/read" : "/unread"), { method: "POST" });
    } catch (_) {}
  }

  async function markAllNotifRead() {
    if (!state.notifications.length) return;
    state.notifications.forEach(function (n) { n.is_read = true; });
    renderNotifBadge();
    renderNotifications();
    try { await api("/api/notifications/read-all", { method: "POST" }); } catch (_) {}
  }

  function navigateInAppRoute(route) {
    var r = String(route || "").replace(/^[#/]+/, "").toLowerCase();
    var unpaid = state.user && !state.user.registration_fee_paid && !state.user.is_admin_only;
    if (unpaid && (r === "dashboard" || r === "dues" || r === "payment" || r === "pay" || r === "transactions" || r === "ledger" || r === "health" || r === "bills")) {
      openOnboarding();
      return;
    }
    if (r === "dashboard" || r === "") openDashboard();
    else if (r === "dues" || r === "payment" || r === "pay") openPayment();
    else if (r === "transactions" || r === "ledger") openTransactions();
    else if (r === "notifications" || r === "announcement") openNotifications();
    else if (r === "health") openHealth();
    else if (r === "profile" || r === "kyc") openProfile();
    else if (r === "onboarding") openOnboarding();
    else if (r === "disputes") showView("disputes");
    else if (r === "bills") openBills();
    else if (r === "settings") openSettings();
    else openNotifications();
  }

  function openNotifRoute(route, id) {
    if (id) markNotifRead(id, true);
    navigateInAppRoute(route);
  }

  function closeNotifModal() {
    var modal = $("notif-detail-modal");
    if (modal) modal.classList.add("hidden");
  }

  function openNotifModal(id) {
    var item = null;
    for (var i = 0; i < state.notifications.length; i++) {
      if (Number(state.notifications[i].id) === Number(id)) { item = state.notifications[i]; break; }
    }
    if (!item) return;
    if (!item.is_read) markNotifRead(id, true);
    var modal = $("notif-detail-modal");
    if (!modal) return;
    var titleEl = $("ndm-title");
    var metaEl = $("ndm-meta");
    var bodyEl = $("ndm-body");
    var gotoBtn = $("ndm-goto");
    var when = item.created_at ? String(item.created_at).replace("T", " ").slice(0, 16) : "";
    var cat = item.category ? String(item.category) : "";
    if (titleEl) titleEl.textContent = item.title || "Notification";
    if (metaEl) metaEl.textContent = [cat, when].filter(Boolean).join(" • ");
    if (bodyEl) bodyEl.textContent = item.message || "";
    if (gotoBtn) {
      if (item.action_route) {
        gotoBtn.classList.remove("hidden");
        gotoBtn.onclick = function () {
          closeNotifModal();
          navigateInAppRoute(item.action_route);
        };
      } else {
        gotoBtn.classList.add("hidden");
        gotoBtn.onclick = null;
      }
    }
    modal.classList.remove("hidden");
  }

  // ── OS notification permission prompt (native only) ───────────────────────
  function pushPlugin() {
    try {
      var C = window.Capacitor;
      if (C && typeof C.isNativePlatform === "function" && C.isNativePlatform() &&
          C.Plugins && C.Plugins.PushNotifications) {
        return C.Plugins.PushNotifications;
      }
    } catch (_) {}
    return null;
  }

  var K_PUSH_TOKEN = "wmc_push_token";

  async function registerPushToken(token) {
    token = token ? String(token) : "";
    if (!token) return;
    try { await Store.set(K_PUSH_TOKEN, token); } catch (_) {}
    try { await api("/api/push/register", { method: "POST", body: { token: token, platform: "android" } }); } catch (_) {}
  }

  function wirePushListeners(p) {
    if (!p || p.__wbWired) return;
    p.__wbWired = true;
    try {
      p.addListener("registration", function (t) { registerPushToken(t && t.value); });
      p.addListener("registrationError", function () {});
      // Foreground delivery: refresh the in-app centre (the OS banner is shown natively).
      p.addListener("pushNotificationReceived", function () { loadNotifications(); });
      // Tap on an OS notification: deep-link to the referenced screen.
      p.addListener("pushNotificationActionPerformed", function (res) {
        var d = (res && res.notification && res.notification.data) || {};
        if (d.route) { navigateInAppRoute(d.route); }
        else { openNotifications(); }
      });
    } catch (_) {}
  }

  async function syncPush() {
    var p = pushPlugin();
    if (!p) return;
    wirePushListeners(p);
    if ((await Store.get(K_NOTIF_ENABLED)) !== "1") return;
    // Re-registering refreshes the FCM token (it can rotate) and re-asserts it server-side.
    try { await p.register(); } catch (_) {}
  }

  async function enablePush() {
    await Store.set(K_NOTIF_ENABLED, "1");
    show("notif-perm", false);
    var p = pushPlugin();
    if (!p) { toast("Notifications enabled in the app."); return; }
    wirePushListeners(p);
    try {
      var perm = await p.checkPermissions();
      if (!perm || perm.receive !== "granted") perm = await p.requestPermissions();
      if (!perm || perm.receive !== "granted") { toast("Enable notifications in your phone settings to get alerts."); return; }
      await p.register();
      toast("Notifications enabled.");
    } catch (e) {
      toast("Notifications enabled in the app.");
    }
  }

  async function maybeShowNotifPrompt() {
    if (!pushPlugin()) return;
    if ((await Store.get(K_NOTIF_ENABLED)) === "1") return;
    show("notif-perm", true);
  }

  async function dismissNotifPrompt() {
    await Store.set(K_NOTIF_ENABLED, "1");
    show("notif-perm", false);
  }

  // ══════════════════════ FINANCIAL HEALTH ══════════════════════
  async function openHealth() {
    showView("health");
    ["fh-networth", "fh-assets", "fh-liab", "fh-borrow"].forEach(function (id) { setText(id, "\u2026"); });
    setText("fh-units", "\u2026");
    setText("fh-matrix", "");
    if ($("fh-matrix")) $("fh-matrix").innerHTML = '<div class="skel" style="width:100%"></div>';
    var mid = state.user && state.user.id;
    try {
      var res = await api("/api/members/" + mid + "/financial-health");
      renderHealth(res && res.data);
    } catch (e) {
      toast(e.message || "Could not load your financial health.");
      if ($("fh-matrix")) $("fh-matrix").innerHTML = "";
    }
  }

  function renderHealth(d) {
    if (!d) return;
    var nw = d.net_worth || {};
    setText("fh-networth", ngn(nw.net_worth_amount));
    var sub = $("fh-networth-sub");
    if (sub) sub.textContent = String(nw.status || "").toUpperCase() === "NEGATIVE"
      ? "Estimated balance due if exiting today"
      : "Estimated takeaway refund if exiting today";
    setText("fh-assets", ngn(nw.total_assets));
    setText("fh-liab", ngn(nw.total_liabilities));
    setText("fh-units", String(nw.share_units != null ? nw.share_units : 0));
    var borrow = d.borrowing_power;
    if (borrow == null && d.ledger_balances && d.ledger_balances.savings) {
      borrow = Number(d.ledger_balances.savings.available_balance || 0) * 2;
    }
    setText("fh-borrow", ngn(borrow));
    setText("fh-fy", d.fiscal_period_label || (d.fiscal_year ? "FY " + d.fiscal_year : "\u2014"));
    var matrix = d.monthly_matrix || [];
    var box = $("fh-matrix");
    if (!box) return;
    if (!matrix.length) { box.innerHTML = '<p class="hint">No fiscal data available yet.</p>'; return; }
    box.innerHTML = matrix.map(function (m) {
      var s = String(m.status || "").toLowerCase();
      var cls = "mcell " + (s === "paid" ? "paid" : (s === "missed" ? "missed" : "upcoming"));
      return '<div class="' + cls + '">' +
        '<div class="m">' + esc(m.month_name || "") + '</div>' +
        '<div class="a">' + ngn(m.total_paid) + '</div>' +
        '<div class="s">' + esc(m.status || "") + '</div></div>';
    }).join("");
  }

  // ══════════════════════ IN-APP UPDATES ══════════════════════
  var Updater = {
    MANIFEST_URL: "/app-release.json",
    info: null,
    pending: null,
    checking: false,
    lastCheck: 0,
    plugin: function () {
      try {
        var C = window.Capacitor;
        if (C && typeof C.isNativePlatform === "function" && C.isNativePlatform() &&
            C.Plugins && C.Plugins.WealthbridgeUpdater) {
          return C.Plugins.WealthbridgeUpdater;
        }
      } catch (_) {}
      return null;
    },
    async getInfo() {
      var p = this.plugin();
      if (!p) return null;
      try { this.info = await p.getAppInfo(); return this.info; } catch (_) { return null; }
    },
    async check(opts) {
      opts = opts || {};
      var p = this.plugin();
      if (!p) { if (!opts.silent) toast("Update checks are available in the app only."); return; }
      if (this.checking) return;
      if (opts.throttle && (Date.now() - this.lastCheck) < 1800000) return;
      this.checking = true;
      this.lastCheck = Date.now();
      try {
        var res = await fetch(this.MANIFEST_URL + "?t=" + Date.now(), { cache: "no-store" });
        if (!res.ok) throw new Error("unavailable");
        var man = await res.json();
        var info = this.info || (await this.getInfo());
        if (!info) return;
        if (Number(man.versionCode) > Number(info.versionCode)) {
          this.pending = man;
          showUpdateModal(man);
        } else if (!opts.silent) {
          toast("You're on the latest version.");
        }
      } catch (_) {
        if (!opts.silent) toast("Could not check for updates right now.");
      } finally {
        this.checking = false;
      }
    },
    async install() {
      var p = this.plugin();
      var man = this.pending;
      if (!p || !man) return;
      var errEl = $("upd-err");
      if (errEl) errEl.textContent = "";
      var btn = $("upd-now");
      if (btn) { btn.disabled = true; btn.textContent = "Preparing\u2026"; }
      try {
        var cap = null;
        try { cap = await p.canInstall(); } catch (_) {}
        if (cap && cap.allowed === false) {
          if (errEl) errEl.textContent = "Allow \u201CInstall unknown apps\u201D for Wealthbridge, then tap Update now again.";
          try { await p.openInstallSettings(); } catch (_) {}
          return;
        }
        if (!man.apk_url) throw new Error("No download link is configured.");
        var parsedApkUrl;
        try { parsedApkUrl = new URL(man.apk_url); } catch (_) { throw new Error("Invalid update download URL."); }
        var h = parsedApkUrl.hostname.toLowerCase();
        var allowedHost = (h === "wealthbridge-app.onrender.com" || h === "github.com" || h.slice(-18) === ".githubusercontent.com");
        if (parsedApkUrl.protocol !== "https:" || !allowedHost) {
          throw new Error("Update URL must use HTTPS from an authorized Wealthbridge host.");
        }
        await p.installApk({
          url: man.apk_url,
          fileName: "wealthbridge-" + man.versionName + ".apk",
          sha256: man.sha256 || ""
        });
        toast("Follow the prompts to install the update.");
        hideUpdateModal();
      } catch (e) {
        if (errEl) errEl.textContent = (e && (e.message || e.errorMessage)) || "The update could not be installed.";
      } finally {
        if (btn) { btn.disabled = false; btn.textContent = "Update now"; }
      }
    }
  };

  function showUpdateModal(man) {
    setText("upd-title", "Update available \u00B7 v" + man.versionName);
    var body = "A new version of the Wealthbridge app is ready.";
    if (man.notes) body += " " + man.notes;
    body += " Tap Update now to download and install it.";
    setText("upd-body", body);
    setText("upd-err", "");
    show("update-modal", true);
  }
  function hideUpdateModal() { show("update-modal", false); }

  // ══════════════════════ SETTINGS ══════════════════════
  async function openSettings() {
    showView("settings");
    show("change-pin-panel", false);
    show("change-pw-panel", false);
    ["spw-old", "spw-new", "spw-confirm"].forEach(function (id) { var e = $(id); if (e) e.value = ""; });
    setText("spw-err", "");
    var toggle = $("fp-toggle");
    var avail = await Bio.available();
    if (toggle) {
      toggle.checked = !!(state.fpEnabled && avail);
      toggle.disabled = !avail;
    }
    setText("fp-desc", avail
      ? "Sign in with your fingerprint instead of the PIN"
      : "No fingerprint or biometric is enrolled on this device");
    var setVer = function (i) { if (i) setText("ver-desc", "Version " + i.versionName + " (build " + i.versionCode + ")"); };
    if (Updater.info) setVer(Updater.info); else Updater.getInfo().then(setVer);
  }

  function beginChangePin() {
    show("change-pin-panel", true);
    resetPin("chg-current");
    pinError("chg", "");
    setText("chg-prompt", "Enter your current PIN");
  }

  function changePinCurrent(entered) {
    Store.get(K_PIN_SALT).then(function (salt) {
      if (!salt) { pinError("chg", "No PIN is set on this device."); return; }
      return sha256Hex(salt + entered).then(function (hash) {
        return Store.get(K_PIN_HASH).then(function (stored) {
          if (stored && hash === stored) {
            pin.first = "ok"; // sentinel: current verified
            pin.mode = "chg-new";
            pin.buffer = "";
            renderDots();
            pinError("chg", "");
            setText("chg-prompt", "Enter your new 4-digit PIN");
          } else {
            pin.buffer = "";
            renderDots();
            pinError("chg", "Incorrect current PIN.");
          }
        });
      });
    });
  }

  function changePinNew(entered) {
    pin.first = entered;
    pin.mode = "chg-confirm";
    pin.buffer = "";
    renderDots();
    setText("chg-prompt", "Re-enter your new PIN");
  }

  function changePinConfirm(entered) {
    if (entered !== pin.first) {
      pin.buffer = "";
      renderDots();
      pinError("chg", "PINs did not match. Enter your new PIN again.");
      pin.mode = "chg-new";
      setText("chg-prompt", "Enter your new 4-digit PIN");
      return;
    }
    var salt = randomSalt();
    sha256Hex(salt + entered).then(async function (hash) {
      await Store.set(K_PIN_SALT, salt);
      await Store.set(K_PIN_HASH, hash);
      pinError("chg", "");
      show("change-pin-panel", false);
      toast("Your login PIN has been updated.");
    });
  }

  async function toggleFingerprint(on) {
    var toggle = $("fp-toggle");
    if (on) {
      if (!(await Bio.available())) { if (toggle) toggle.checked = false; toast("No fingerprint or biometric is enrolled on this device."); return; }
      var ok = await Bio.authenticate("Enable fingerprint sign-in");
      if (!ok) { if (toggle) toggle.checked = false; return; }
      await Store.set(K_FP_ENABLED, "1");
      state.fpEnabled = true;
      toast("Fingerprint sign-in enabled.");
    } else {
      await Store.set(K_FP_ENABLED, "0");
      state.fpEnabled = false;
      toast("Fingerprint sign-in disabled.");
    }
  }

  // ══════════════════════ DRAWER ══════════════════════
  function openDrawer() {
    $("drawer").classList.add("open");
    $("drawer").setAttribute("aria-hidden", "false");
    $("drawer-backdrop").classList.remove("hidden");
  }
  function closeDrawer() {
    $("drawer").classList.remove("open");
    $("drawer").setAttribute("aria-hidden", "true");
    $("drawer-backdrop").classList.add("hidden");
  }

  function goExternal(route) {
    closeDrawer();
    window.location.href = MAIN_APP_URL + "/" + (route ? "#/" + route : "");
  }

  function lockApp() {
    closeDrawer();
    state.token = null;
    state.notifications = [];
    renderNotifBadge();
    show("notif-perm", false);
    Store.get(K_PIN_HASH).then(function (hash) {
      Store.get(K_DEVICE_TOKEN).then(function (dt) {
        if (hash && dt) showUnlock(); else showLogin();
      });
    });
  }

  // ══════════════════════ BILL PAYMENTS (UTILITIES / PAY-LATER) ══════════════════════
  // Backed by /api/vending/* (Squad). Every purchase books an immediately-ACTIVE
  // Data/Utility Loan repaid next cycle. Credit line = min(5% of savings, ₦50,000),
  // measured against the member's UNPAID utility debt (a revolving line).
  var LITE_NETWORKS = ["MTN", "AIRTEL", "GLO", "9MOBILE"];
  var LITE_CABLE_PROVIDERS = ["DSTV", "GOTV", "STARTIMES"];
  var liteVendingInit = false;

  function liteFillSelect(id, values, placeholder) {
    var sel = $(id);
    if (!sel) return;
    var html = '<option value="">' + esc(placeholder || "Select…") + "</option>";
    values.forEach(function (v) { html += '<option value="' + esc(v) + '">' + esc(v) + "</option>"; });
    sel.innerHTML = html;
  }

  function openBills() {
    showView("bills");
    if (!liteVendingInit) {
      liteFillSelect("lite-airtime-network", LITE_NETWORKS, "Select network…");
      liteFillSelect("lite-data-network", LITE_NETWORKS, "Select network…");
      liteFillSelect("lite-bulk-network", LITE_NETWORKS, "Select network…");
      liteFillSelect("lite-cable-provider", LITE_CABLE_PROVIDERS, "Select provider…");
      var ph = (state.user && (state.user.phone || state.user.phone_number)) || "";
      if (ph) {
        ["lite-airtime-recipient", "lite-data-recipient"].forEach(function (id) {
          var e = $(id); if (e && !e.value) e.value = ph;
        });
      }
      liteVendingInit = true;
    }
    liteVendingTab("airtime");
    liteBillsEligibility();
    liteVendingElectricityProviders();
    liteVendingCableProducts();
    liteVendingDataBundles();
    liteBillsHistory();
  }

  function liteVendingTab(name) {
    ["airtime", "data", "electricity", "cable", "bulk"].forEach(function (t) {
      var btn = document.querySelector('#lite-bills-tabs .tab[data-tab="' + t + '"]');
      if (btn) btn.classList.toggle("active", t === name);
      var panel = document.querySelector('.vpanel[data-panel="' + t + '"]');
      if (panel) panel.classList.toggle("active", t === name);
    });
    if (name === "bulk") {
      var rows = $("lite-bulk-rows");
      if (rows && !rows.children.length) liteVendingAddBulkRow();
    }
  }

  async function liteBillsEligibility() {
    var pill = $("lite-bills-elig-pill");
    var limitEl = $("lite-bills-elig-limit");
    var bodyEl = $("lite-bills-elig-body");
    try {
      var res = await api("/api/vending/eligibility");
      var d = (res && res.data) || {};
      if (!d.enabled) {
        if (pill) { pill.textContent = "UNAVAILABLE"; pill.className = "pill due"; }
        if (limitEl) limitEl.textContent = "—";
        if (bodyEl) bodyEl.textContent = d.message || "Bill Payments is currently unavailable.";
        return;
      }
      if (pill) {
        pill.textContent = d.eligible ? "ELIGIBLE" : "NOT ELIGIBLE";
        pill.className = "pill " + (d.eligible ? "paid" : "due");
      }
      if (limitEl) limitEl.textContent = ngn(d.remaining) + " left of " + ngn(d.limit);
      var pct = (Number(d.max_multiplier_of_savings || 0) * 100).toFixed(0);
      if (bodyEl) {
        bodyEl.textContent = "Outstanding " + ngn(d.outstanding_utility_debt) +
          " · Envelope " + pct + "% of savings, capped at " + ngn(d.max_principal_ceiling) +
          ". Headroom frees up as you repay.";
      }
    } catch (e) {
      if (bodyEl) bodyEl.textContent = "Could not load your credit line. " + (e.message || "");
    }
  }

  async function liteVendingDataBundles() {
    var net = val("lite-data-network") || "MTN";
    var sel = $("lite-data-bundle");
    if (!sel) return;
    sel.innerHTML = '<option value="">Loading bundles…</option>';
    try {
      var res = await api("/api/vending/data-bundles?network=" + encodeURIComponent(net));
      var bundles = (res && res.data) || [];
      var html = '<option value="">Select a bundle…</option>';
      bundles.forEach(function (b) {
        var code = b.plan_code || b.bundle_code || b.code || b.id || "";
        var nm = b.plan_name || b.name || b.bundle_name || code;
        var amt = Number(b.plan_price || b.amount || b.price || 0);
        html += '<option value="' + esc(code) + '" data-amount="' + amt + '">' + esc(nm) + " — " + ngn(amt) + "</option>";
      });
      sel.innerHTML = bundles.length ? html : '<option value="">No bundles available</option>';
    } catch (e) {
      sel.innerHTML = '<option value="">Could not load bundles</option>';
    }
  }

  async function liteVendingElectricityProviders() {
    var sel = $("lite-elec-provider");
    if (!sel) return;
    sel.innerHTML = '<option value="">Loading providers…</option>';
    try {
      var res = await api("/api/vending/electricity-providers");
      var provs = (res && res.data) || [];
      var html = '<option value="">Select a disco…</option>';
      provs.forEach(function (p) {
        var code = p.provider || p.code || p.name || "";
        var label = p.name || p.provider || code;
        html += '<option value="' + esc(code) + '">' + esc(label) + "</option>";
      });
      sel.innerHTML = provs.length ? html : '<option value="">No providers available</option>';
    } catch (e) {
      sel.innerHTML = '<option value="">Could not load providers</option>';
    }
  }

  async function liteVendingCableProducts() {
    var prov = val("lite-cable-provider") || "DSTV";
    var sel = $("lite-cable-product");
    if (!sel) return;
    sel.innerHTML = '<option value="">Loading bouquets…</option>';
    try {
      var res = await api("/api/vending/products?service=cabletv&provider=" + encodeURIComponent(prov));
      var prods = (res && res.data) || [];
      var html = '<option value="">Select a bouquet…</option>';
      prods.forEach(function (p) {
        var code = p.product_code || p.code || p.id || "";
        var nm = p.name || p.product_name || code;
        var amt = Number(p.amount || p.price || 0);
        html += '<option value="' + esc(code) + '" data-amount="' + amt + '">' + esc(nm) + " — " + ngn(amt) + "</option>";
      });
      sel.innerHTML = prods.length ? html : '<option value="">No bouquets available</option>';
    } catch (e) {
      sel.innerHTML = '<option value="">Could not load bouquets</option>';
    }
  }

  async function liteVendingLookup(service) {
    service = String(service).toUpperCase();
    var body = { service: service };
    var el;
    if (service === "ELECTRICITY") {
      body.provider = val("lite-elec-provider");
      body.customer_identifier = val("lite-elec-meter");
      body.meter_type = val("lite-elec-type") || "prepaid";
      el = $("lite-elec-lookup");
      if (!body.provider) { toast("Select a distribution company first."); return; }
      if (!body.customer_identifier) { toast("Enter the meter / account number."); return; }
    } else if (service === "CABLE") {
      body.provider = val("lite-cable-provider") || "DSTV";
      body.customer_identifier = val("lite-cable-smartcard");
      el = $("lite-cable-lookup");
      if (!body.customer_identifier) { toast("Enter the smartcard / IUC number."); return; }
      liteVendingCableProducts();
    } else {
      return;
    }
    if (el) el.innerHTML = '<span class="muted">Validating\u2026</span>';
    try {
      var js = await api("/api/vending/lookup", { method: "POST", body: body });
      if (!js || js.status !== "success") throw new Error((js && (js.detail || js.message)) || "Lookup failed.");
      var d = js.data || {};
      if (el) {
        el.innerHTML = '<span class="good">' + esc(d.customer_name || "Customer verified") + "</span>" +
          (d.minimum_vend ? '<span class="hint" style="display:block">Minimum vend: ' + ngn(d.minimum_vend) + "</span>" : "");
      }
    } catch (e) {
      if (el) el.innerHTML = '<span class="bad">' + esc(e.message) + "</span>";
    }
  }

  function liteVendingSuccessCard(js) {
    var d = js.data || {};
    var loan = js.loan || {};
    var token = d.token || d.receipt_number || d.receipt || d.units || "";
    return '<div class="card" style="border-color:#17502f;background:#0f2c22">' +
      '<div class="good">Purchase Successful</div>' +
      '<div class="hint" style="margin-top:6px">Recipient: <strong>' + esc(d.customer_name || d.recipient || "") + "</strong> · Amount: <strong>" + ngn(d.amount) + "</strong></div>" +
      (token ? '<div class="hint">Token / Receipt: <strong style="font-family:monospace">' + esc(String(token)) + "</strong></div>" : "") +
      '<div class="hint">Added to your <strong>Data/Utility Loan</strong>' + (loan.loan_reference ? " (" + esc(loan.loan_reference) + ")" : "") + " — due next payment cycle" + (loan.due_date ? " on " + esc(String(loan.due_date).slice(0, 10)) : "") + ".</div>" +
      "</div>";
  }

  async function liteVendingPurchase(service) {
    service = String(service).toUpperCase();
    var body = { service: service, reference: "WB-BP-" + service.slice(0, 3) + "-" + Date.now().toString(36).toUpperCase() };
    var resultId;
    if (service === "AIRTIME") {
      body.network = val("lite-airtime-network");
      body.customer_identifier = val("lite-airtime-recipient");
      body.recipient_label = val("lite-airtime-label") || null;
      body.amount = Number(val("lite-airtime-amount") || 0);
      resultId = "lite-airtime-result";
      if (!body.customer_identifier) { toast("Enter the recipient phone number."); return; }
      if (body.amount <= 0) { toast("Enter a valid airtime amount."); return; }
    } else if (service === "DATA") {
      var bs = $("lite-data-bundle");
      body.network = val("lite-data-network");
      body.customer_identifier = val("lite-data-recipient");
      body.recipient_label = val("lite-data-label") || null;
      body.bundle_code = bs ? bs.value : "";
      body.amount = bs && bs.selectedOptions && bs.selectedOptions[0] ? Number(bs.selectedOptions[0].getAttribute("data-amount") || 0) : 0;
      resultId = "lite-data-result";
      if (!body.customer_identifier) { toast("Enter the recipient phone number."); return; }
      if (!body.bundle_code) { toast("Select a data bundle."); return; }
    } else if (service === "ELECTRICITY") {
      body.provider = val("lite-elec-provider");
      body.customer_identifier = val("lite-elec-meter");
      body.meter_type = val("lite-elec-type") || "prepaid";
      body.amount = Number(val("lite-elec-amount") || 0);
      resultId = "lite-elec-result";
      if (!body.provider) { toast("Select a distribution company."); return; }
      if (!body.customer_identifier) { toast("Enter the meter / account number."); return; }
      if (body.amount <= 0) { toast("Enter a valid amount."); return; }
    } else if (service === "CABLE") {
      var cs = $("lite-cable-product");
      body.provider = val("lite-cable-provider") || "DSTV";
      body.customer_identifier = val("lite-cable-smartcard");
      body.product_code = cs ? cs.value : "";
      body.amount = cs && cs.selectedOptions && cs.selectedOptions[0] ? Number(cs.selectedOptions[0].getAttribute("data-amount") || 0) : 0;
      resultId = "lite-cable-result";
      if (!body.customer_identifier) { toast("Enter the smartcard / IUC number."); return; }
      if (!body.product_code) { toast("Select a bouquet."); return; }
    } else {
      return;
    }
    var el = $(resultId);
    if (el) el.innerHTML = '<span class="muted">Processing purchase… please wait.</span>';
    try {
      var js = await api("/api/vending/purchase", { method: "POST", body: body });
      if (js && js.idempotent) { if (el) el.innerHTML = '<span class="warn">' + esc(js.message || "This purchase was already submitted.") + "</span>"; return; }
      if (js && js.status === "pending") { if (el) el.innerHTML = '<span class="warn">' + esc(js.message || "Processing — we will confirm shortly.") + "</span>"; return; }
      if (el) el.innerHTML = liteVendingSuccessCard(js);
      liteBillsEligibility();
      liteBillsHistory();
    } catch (e) {
      if (el) el.innerHTML = '<span class="bad">' + esc(e.message) + "</span>";
    }
  }

  function liteVendingAddBulkRow() {
    var wrap = $("lite-bulk-rows");
    if (!wrap) return;
    var isData = (val("lite-bulk-service") || "AIRTIME") === "DATA";
    var div = document.createElement("div");
    div.className = "bulkrow";
    var html = '<div style="display:flex;gap:8px">' +
      '<input type="tel" class="lite-bulk-phone" inputmode="numeric" placeholder="Recipient phone" style="flex:1">';
    if (!isData) html += '<input type="number" class="lite-bulk-amount" inputmode="decimal" min="0" placeholder="NGN" style="width:100px">';
    html += '<button type="button" class="btn sm ghost lite-bulk-remove">Remove</button></div>' +
      '<input type="text" class="lite-bulk-label" placeholder="Label (optional)" style="margin-top:8px">';
    div.innerHTML = html;
    var rm = div.querySelector(".lite-bulk-remove");
    if (rm) rm.onclick = function () { if (wrap.contains(div)) wrap.removeChild(div); };
    wrap.appendChild(div);
  }

  function liteVendingBulkServiceChange() {
    var svc = val("lite-bulk-service") || "AIRTIME";
    var wrap = $("lite-bulk-bundle-wrap");
    if (wrap) wrap.classList.toggle("hidden", svc !== "DATA");
    if (svc === "DATA") liteVendingBulkBundles();
    var rows = $("lite-bulk-rows");
    if (rows) rows.innerHTML = "";
    liteVendingAddBulkRow();
  }

  async function liteVendingBulkBundles() {
    var net = val("lite-bulk-network") || "MTN";
    var sel = $("lite-bulk-bundle");
    if (!sel) return;
    sel.innerHTML = '<option value="">Loading bundles…</option>';
    try {
      var res = await api("/api/vending/data-bundles?network=" + encodeURIComponent(net));
      var bundles = (res && res.data) || [];
      var html = '<option value="">Select a bundle…</option>';
      bundles.forEach(function (b) {
        var code = b.plan_code || b.bundle_code || b.code || b.id || "";
        var nm = b.plan_name || b.name || b.bundle_name || code;
        var amt = Number(b.plan_price || b.amount || b.price || 0);
        html += '<option value="' + esc(code) + '">' + esc(nm) + " — " + ngn(amt) + "</option>";
      });
      sel.innerHTML = bundles.length ? html : '<option value="">No bundles available</option>';
    } catch (e) {
      sel.innerHTML = '<option value="">Could not load bundles</option>';
    }
  }

  function liteVendingBulkResultCard(js) {
    var loan = js.loan || {};
    var rows = (js.results || []).map(function (r) {
      var cls = r.status === "SUCCESS" ? "good" : (r.status === "PENDING" ? "warn" : "bad");
      return '<div class="txn" style="margin-bottom:8px"><div style="min-width:0"><div style="font-weight:700">' + esc(r.recipient || "") + '</div><div class="d ' + cls + '">' + esc(String(r.status || "").toUpperCase()) + (r.message ? " · " + esc(r.message) : "") + '</div></div><div class="amt">' + ngn(r.amount) + "</div></div>";
    }).join("");
    return '<div class="card" style="border-color:#17502f;background:#0f2c22">' +
      '<div class="good">Batch Submitted</div>' +
      '<div class="hint">Batch ref: <strong>' + esc(js.batch_reference || "") + "</strong> · Successful value: <strong>" + ngn(js.batch_total) + "</strong></div>" +
      (loan.loan_reference ? '<div class="hint">Added to your <strong>Data/Utility Loan</strong> (' + esc(loan.loan_reference) + ") — due next cycle.</div>" : "") +
      '<div style="margin-top:10px">' + rows + "</div></div>";
  }

  async function liteVendingPurchaseBulk() {
    var svc = val("lite-bulk-service") || "AIRTIME";
    var network = val("lite-bulk-network");
    var rows = document.querySelectorAll("#lite-bulk-rows .bulkrow");
    if (!rows.length) { toast("Add at least one recipient."); return; }
    var isData = svc === "DATA";
    var bundle_code = isData ? (val("lite-bulk-bundle") || "") : null;
    if (isData && !bundle_code) { toast("Select a data bundle for the batch."); return; }
    var items = [];
    for (var i = 0; i < rows.length; i++) {
      var row = rows[i];
      var phoneEl = row.querySelector(".lite-bulk-phone");
      var amtEl = row.querySelector(".lite-bulk-amount");
      var lblEl = row.querySelector(".lite-bulk-label");
      var phone = phoneEl ? String(phoneEl.value || "").trim() : "";
      if (!phone) { toast("Every row needs a recipient phone number."); return; }
      var amount = isData ? 0 : Number(amtEl ? amtEl.value : 0);
      if (!isData && amount <= 0) { toast("Every row needs a valid amount."); return; }
      var item = { customer_identifier: phone, recipient_label: (lblEl ? lblEl.value : "").trim() || null };
      if (isData) item.bundle_code = bundle_code;
      else item.amount = amount;
      items.push(item);
    }
    var el = $("lite-bulk-result");
    if (el) el.innerHTML = '<span class="muted">Submitting batch… please wait.</span>';
    try {
      var js = await api("/api/vending/purchase-bulk", { method: "POST", body: {
        service: svc, network: network, items: items,
        reference: "WB-BPB-" + Date.now().toString(36).toUpperCase()
      } });
      if (el) el.innerHTML = liteVendingBulkResultCard(js);
      liteBillsEligibility();
      liteBillsHistory();
    } catch (e) {
      if (el) el.innerHTML = '<span class="bad">' + esc(e.message) + "</span>";
    }
  }

  async function liteBillsHistory() {
    var el = $("lite-bills-history");
    if (!el) return;
    try {
      var res = await api("/api/vending/history");
      var rows = (res && res.data) || [];
      if (!rows.length) { el.innerHTML = '<div class="card"><p class="hint">No bill payments yet.</p></div>'; return; }
      el.innerHTML = rows.map(function (r) {
        var cls = r.status === "SUCCESS" ? "good" : (r.status === "PENDING" ? "warn" : "bad");
        var title = esc(r.service || "") + " · " + esc(r.customer_identifier || "") +
          (r.recipient_label ? ' <span class="muted">(' + esc(r.recipient_label) + ")</span>" : "");
        return '<div class="txn"><div style="min-width:0"><div style="font-size:13.5px;font-weight:700">' + title + "</div>" +
          '<div class="d">' + esc(String(r.created_at || "").slice(0, 16)) + '</div>' +
          '<div class="d ' + cls + '">' + esc(String(r.status || "").toUpperCase()) + (r.loan_id ? " · Loan #" + esc(String(r.loan_id)) : "") + "</div></div>" +
          '<div class="amt">' + ngn(r.amount) + "</div></div>";
      }).join("");
    } catch (e) {
      el.innerHTML = '<div class="card"><p class="hint">Could not load history. ' + esc(e.message) + "</p></div>";
    }
  }

  // ══════════════════════ SIGNUP, ONBOARDING & FULL KYC ══════════════════════
  var liteBanks = [];
  var liteBanksLoaded = false;
  var lastRegisteredCode = "";

  function openRegister() {
    ["reg-first-name", "reg-last-name", "reg-email", "reg-phone", "reg-address", "reg-preferred-savings"].forEach(function (id) {
      var e = $(id); if (e) e.value = "";
    });
    setText("reg-err", "");
    show("reg-form-card", true);
    show("reg-success-card", false);
    show("reg-bank-box", false);
    showView("register");
  }

  async function submitRegistration() {
    var errEl = $("reg-err");
    if (errEl) errEl.textContent = "";
    var first = val("reg-first-name");
    var last = val("reg-last-name");
    var email = val("reg-email");
    var phone = val("reg-phone");
    var address = val("reg-address");
    var employment = val("reg-employment") || "SALARY_EARNER";
    var prefRaw = val("reg-preferred-savings");
    var prefSavings = prefRaw ? parseFloat(prefRaw) : null;

    if (!first || !last || !email || !phone || !address) {
      if (errEl) errEl.textContent = "Please fill in all required fields (*).";
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      if (errEl) errEl.textContent = "Please enter a valid email address.";
      return;
    }

    var btn = $("btn-reg-submit");
    if (btn) { btn.disabled = true; btn.textContent = "Creating account\u2026"; }
    try {
      var data = await api("/api/register", {
        method: "POST",
        auth: false,
        body: {
          first_name: first,
          last_name: last,
          email: email,
          phone: phone,
          employment_status: employment,
          contribution_tier: "STANDARD",
          residential_address: address,
          identification_type: "NIN",
          password: null,
          preferred_monthly_savings: (prefSavings && isFinite(prefSavings) && prefSavings > 0) ? prefSavings : null,
          sponsor_phone: val("reg-sponsor-phone") || null
        }
      });
      var code = data.member_code || "";
      var pwd = data.default_password || "";
      lastRegisteredCode = code;
      setText("reg-out-code", code || "\u2014");
      setText("reg-out-password", pwd || "\u2014");
      if (data.message) setText("reg-success-msg", data.message);
      var bankBox = $("reg-bank-box");
      if (bankBox && data.bank_details && data.bank_details.account_number) {
        bankBox.innerHTML = acctHtml(data.bank_details.bank_name || "Cooperative Bank", data.bank_details.account_number, data.bank_details.account_name);
        show("reg-bank-box", true);
      } else if (bankBox) {
        show("reg-bank-box", false);
      }
      show("reg-form-card", false);
      show("reg-success-card", true);
      toast("Account created! Copy your temporary password.");
    } catch (e) {
      if (errEl) errEl.textContent = e.message || "Could not complete registration.";
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Create account"; }
    }
  }

  function updateOnboardingNavVisibility() {
    var paid = !!(state.user && state.user.registration_fee_paid);
    show("drawer-nav-onboarding", !paid);
  }

  async function routeAfterAuth() {
    var u = state.user || {};
    var mid = u.id;
    var paid = Boolean(u.registration_fee_paid);
    if (mid && !u.is_admin_only) {
      try {
        var onb = await api("/api/members/" + mid + "/onboarding-status");
        if (onb && typeof onb.registration_fee_paid !== "undefined") {
          paid = Boolean(onb.registration_fee_paid);
          state.user.registration_fee_paid = paid;
        }
      } catch (_) {}
    }
    updateOnboardingNavVisibility();
    if (!paid && !u.is_admin_only) {
      openOnboarding();
      verifyPendingSquad();
      return;
    }
    openDashboard();
  }

  var _onbTotalFee = 3000.0;
  async function openOnboarding() {
    showView("onboarding");
    var mid = state.user && state.user.id;
    if (!mid) return;
    setText("onb-rcpt-err", "");
    try {
      var data = await api("/api/members/" + mid + "/onboarding-status");
      var paid = Boolean(data.registration_fee_paid);
      if (state.user) state.user.registration_fee_paid = paid;
      updateOnboardingNavVisibility();

      var fb = data.fee_breakdown || {};
      _onbTotalFee = Number(fb.total_amount || 3000.0);
      var ent = Number(fb.entrance_fee || 2000.0);
      var pass = Number(fb.passbook_fee || 1000.0);
      setText("onb-fee-total", ngn(_onbTotalFee));
      setText("onb-fee-breakdown", "Entrance Fee: " + ngn(ent) + " \u00B7 Passbook & ID: " + ngn(pass));

      var pill = $("onb-status-pill");
      var vs = String(data.registration_verification_status || "PENDING").toUpperCase();
      if (paid) {
        if (pill) { pill.textContent = "CONFIRMED"; pill.className = "pill paid"; }
        setText("onb-status-text", "Your onboarding fee is confirmed! Redirecting to dashboard\u2026");
        setTimeout(openDashboard, 700);
        return;
      } else if (vs === "RECEIPT_UPLOADED") {
        if (pill) { pill.textContent = "UNDER REVIEW"; pill.className = "pill part"; }
        setText("onb-status-text", "Your transfer receipt has been uploaded and is awaiting Treasury verification, or you can pay instantly with Squad.");
      } else {
        if (pill) { pill.textContent = "AWAITING PAYMENT"; pill.className = "pill due"; }
        setText("onb-status-text", "Pay your statutory onboarding fee via Squad for instant activation, or transfer to the cooperative bank account and upload your receipt.");
      }

      var bankBody = $("onb-bank-body");
      if (bankBody) {
        var bd = data.bank_details;
        if (bd && bd.account_number) {
          bankBody.innerHTML = acctHtml(bd.bank_name || "Polaris Bank", bd.account_number, bd.account_name);
        } else {
          bankBody.innerHTML = '<p class="hint">Cooperative bank details are currently unavailable. Use Squad Pay above.</p>';
        }
      }
      var dtEl = $("onb-rcpt-date");
      if (dtEl && !dtEl.value) dtEl.value = isoDate(new Date());
    } catch (e) {
      toast(e.message || "Could not load onboarding status.");
    }
  }

  async function payOnboardingWithSquad() {
    var btn = $("btn-onb-squad");
    if (btn) { btn.disabled = true; btn.textContent = "Starting checkout\u2026"; }
    try {
      await launchSquadCheckoutInApp({ amount: _onbTotalFee || 3000.0, purpose: "Registration Fee", pendingPurpose: "REGISTRATION" });
    } catch (e) {
      toast(e.message || "Squad checkout failed.");
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Pay Onboarding Fee with Squad"; }
    }
  }

  async function submitOnboardingReceipt() {
    var ref = val("onb-rcpt-ref");
    var dt = val("onb-rcpt-date") || isoDate(new Date());
    var fileEl = $("onb-rcpt-file");
    var file = fileEl && fileEl.files ? fileEl.files[0] : null;
    var errEl = $("onb-rcpt-err");
    if (errEl) errEl.textContent = "";
    if (!ref || ref.length < 3) { if (errEl) errEl.textContent = "Enter the transfer reference (at least 3 characters)."; return; }
    if (!file) { if (errEl) errEl.textContent = "Attach your payment receipt."; return; }

    var btn = $("btn-onb-upload");
    if (btn) { btn.disabled = true; btn.textContent = "Uploading\u2026"; }
    try {
      var readyFile = await prepareReceiptUploadFile(file);
      var fd = new FormData();
      fd.append("file", readyFile, (readyFile && readyFile.name) || (file && file.name) || "receipt.jpg");
      var up = await api("/api/upload", { method: "POST", body: fd });
      var mid = state.user && state.user.id;
      await api("/api/members/" + mid + "/upload-registration-receipt", {
        method: "POST",
        body: {
          payment_reference: ref,
          receipt_url: up.file_url,
          receipt_filename: file.name || "receipt",
          payment_method: "BANK_TRANSFER",
          amount: _onbTotalFee || 3000.0,
          payment_date: dt
        }
      });
      toast("Onboarding receipt submitted for Treasury confirmation.");
      ["onb-rcpt-ref"].forEach(function (id) { var e = $(id); if (e) e.value = ""; });
      if (fileEl) fileEl.value = "";
      openOnboarding();
    } catch (e) {
      if (errEl) errEl.textContent = e.message || "Could not submit onboarding receipt.";
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Submit onboarding receipt"; }
    }
  }

  async function submitSettingsPasswordChange() {
    var errEl = $("spw-err");
    var oldP = $("spw-old") ? $("spw-old").value : "";
    var newP = $("spw-new") ? $("spw-new").value : "";
    var confP = $("spw-confirm") ? $("spw-confirm").value : "";
    if (errEl) errEl.textContent = "";
    if (!oldP || !newP || !confP) { if (errEl) errEl.textContent = "Fill in all password fields."; return; }
    if (newP.length < 8) { if (errEl) errEl.textContent = "Your new password must be at least 8 characters."; return; }
    if (newP !== confP) { if (errEl) errEl.textContent = "The new passwords do not match."; return; }
    if (oldP === newP) { if (errEl) errEl.textContent = "Choose a different password."; return; }

    var btn = $("btn-spw-submit");
    if (btn) { btn.disabled = true; btn.textContent = "Updating\u2026"; }
    try {
      await api("/api/auth/change-password", { method: "POST", body: { old_password: oldP, new_password: newP } });
      await Store.del(K_DEVICE_TOKEN);
      await ensureDeviceToken();
      ["spw-old", "spw-new", "spw-confirm"].forEach(function (id) { var e = $(id); if (e) e.value = ""; });
      show("change-pw-panel", false);
      toast("Password updated successfully.");
    } catch (e) {
      if (errEl) errEl.textContent = e.message || "Could not update password.";
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Update password"; }
    }
  }

  // ── Profile & Full KYC ────────────────────────────────────────────────────
  async function loadLiteBanks() {
    if (liteBanksLoaded && liteBanks.length) return liteBanks;
    var sources = ["/api/squad/banks", "/api/verifyme/banks"];
    for (var i = 0; i < sources.length; i++) {
      try {
        var res = await api(sources[i], { auth: false });
        if (res && Array.isArray(res.data) && res.data.length) {
          liteBanks = res.data.slice().sort(function (a, b) {
            return String(a.name || "").localeCompare(String(b.name || ""));
          });
          liteBanksLoaded = true;
          return liteBanks;
        }
      } catch (_) {}
    }
    return liteBanks;
  }

  function renderLiteBankDropdown(filter) {
    var listEl = $("prof-bank-list");
    if (!listEl) return;
    var q = String(filter || "").trim().toLowerCase();
    var matches = liteBanks.filter(function (b) {
      return !q || String(b.name || "").toLowerCase().indexOf(q) !== -1;
    }).slice(0, 60);
    if (!matches.length) {
      listEl.innerHTML = '<div class="bank-dd-item" style="color:var(--muted)">No matching banks</div>';
    } else {
      listEl.innerHTML = matches.map(function (b) {
        return '<button type="button" class="bank-dd-item" data-bname="' + esc(b.name || "") + '" data-bcode="' + esc(b.code || "") + '">' +
          esc(b.name || "") + '</button>';
      }).join("");
    }
    show("prof-bank-list", true);
  }

  function selectLiteBank(name, code) {
    var nEl = $("prof-bank-name"), cEl = $("prof-bank-code");
    if (nEl) nEl.value = name;
    if (cEl) cEl.value = code;
    show("prof-bank-list", false);
    var acc = val("prof-bank-acc-num");
    if (acc.length === 10 && /^\d+$/.test(acc)) verifyLiteAccountName();
  }

  async function verifyLiteAccountName() {
    var bName = val("prof-bank-name");
    var bCode = val("prof-bank-code");
    var accNum = val("prof-bank-acc-num");
    var accNameEl = $("prof-bank-acc-name");
    var stEl = $("prof-bank-status");

    if (!bName) { if (stEl) stEl.textContent = "Select a bank from the list first."; return; }
    if (!bCode) {
      var match = liteBanks.find(function (b) { return String(b.name || "").toLowerCase() === bName.toLowerCase(); });
      if (match) { bCode = match.code; if ($("prof-bank-code")) $("prof-bank-code").value = bCode; }
      else { if (stEl) stEl.textContent = "Pick a bank from the dropdown to get its code."; return; }
    }
    if (!accNum || accNum.length !== 10 || !/^\d+$/.test(accNum)) {
      if (stEl) stEl.textContent = "Enter a valid 10-digit NUBAN account number.";
      return;
    }

    if (stEl) { stEl.className = "hint warn"; stEl.textContent = "Verifying account name\u2026"; }
    var qs = "bank_code=" + encodeURIComponent(bCode) + "&account_number=" + encodeURIComponent(accNum);
    var resolved = "";
    var paths = ["/api/squad/resolve-account", "/api/verifyme/account"];
    for (var i = 0; i < paths.length; i++) {
      try {
        var r = await api(paths[i] + "?" + qs);
        var nm = r && r.data && r.data.account_name;
        if (nm) { resolved = String(nm).trim(); break; }
      } catch (_) {}
    }

    if (resolved && accNameEl) {
      accNameEl.value = resolved.toUpperCase();
      accNameEl.readOnly = true;
      accNameEl.dataset.autoFilled = "verified";
      if (stEl) { stEl.className = "hint good"; stEl.textContent = "Account verified: " + resolved.toUpperCase(); }
    } else {
      var fallbackName = (state.user && state.user.full_name ? String(state.user.full_name).trim() : "").toUpperCase();
      if (accNameEl) {
        accNameEl.readOnly = false;
        if (fallbackName) {
          accNameEl.placeholder = fallbackName;
          if (!accNameEl.value.trim() || accNameEl.dataset.autoFilled) {
            accNameEl.value = fallbackName;
            accNameEl.dataset.autoFilled = "fallback";
          }
        }
      }
      if (stEl) {
        stEl.className = "hint warn";
        stEl.textContent = fallbackName
          ? "Pending live bank lookup \u2014 using member full name (" + fallbackName + "). You may edit if needed."
          : "Could not verify account name automatically. Please enter it manually.";
      }
    }
  }

  function handleLitePassportPick(file) {
    if (!file) return;
    var reader = new FileReader();
    reader.onload = function (ev) {
      var img = new Image();
      img.onload = function () {
        var maxSide = 360;
        var w = img.width, h = img.height;
        if (w > maxSide || h > maxSide) {
          if (w >= h) { h = Math.round(h * maxSide / w); w = maxSide; }
          else { w = Math.round(w * maxSide / h); h = maxSide; }
        }
        var c = document.createElement("canvas");
        c.width = w; c.height = h;
        c.getContext("2d").drawImage(img, 0, 0, w, h);
        var b64 = c.toDataURL("image/jpeg", 0.78);
        if ($("prof-photo-base64")) $("prof-photo-base64").value = b64;
        if ($("prof-photo-preview")) $("prof-photo-preview").src = b64;
      };
      img.src = ev.target.result;
    };
    reader.readAsDataURL(file);
  }

  async function openProfile() {
    showView("profile");
    setText("prof-err", "");
    setText("prof-save-msg", "");
    var backBtn = $("btn-prof-back");
    if (backBtn) {
      backBtn.onclick = function () {
        if (state.user && !state.user.registration_fee_paid && !state.user.is_admin_only) openOnboarding();
        else openDashboard();
      };
    }
    loadLiteBanks();
    var mid = state.user && state.user.id;
    if (!mid) return;
    try {
      var p = await api("/api/members/" + mid + "/profile");
      var kyc = Number(p.kyc_completion_percent || 0);
      var pill = $("prof-kyc-pill");
      if (pill) {
        pill.textContent = kyc + "%";
        pill.className = "pill " + (kyc >= 100 ? "paid" : kyc >= 50 ? "part" : "due");
      }
      if (p.pending_contact_change && Array.isArray(p.pending_contact_change.fields) && p.pending_contact_change.fields.length) {
        setText("prof-pending-text", "Changes to " + p.pending_contact_change.fields.join(", ") + " are awaiting President + General Secretary approval.");
        show("prof-pending-notice", true);
      } else {
        show("prof-pending-notice", false);
      }
      var setVal = function (id, v) { var e = $(id); if (e) e.value = v || ""; };
      setVal("prof-gender", (p.gender || "").toUpperCase());
      setVal("prof-marital", (p.marital_status || "").toUpperCase());
      setVal("prof-dob", p.date_of_birth ? String(p.date_of_birth).slice(0, 10) : "");
      setVal("prof-occupation", p.occupation);
      setVal("prof-nin", p.national_id_nin || p.identification_number);
      setVal("prof-bvn", p.bvn);
      setVal("prof-email", p.email);
      setVal("prof-phone", p.phone || p.phone_number);
      setVal("prof-address", p.residential_address);
      setVal("prof-bank-name", p.bank_name);
      setVal("prof-bank-acc-num", p.bank_account_number);
      setVal("prof-bank-acc-name", p.bank_account_name);
      if ($("prof-bank-acc-name")) {
        $("prof-bank-acc-name").readOnly = false;
        if (state.user && state.user.full_name) $("prof-bank-acc-name").placeholder = String(state.user.full_name).toUpperCase();
      }
      if (p.passport_photo) {
        if ($("prof-photo-base64")) $("prof-photo-base64").value = p.passport_photo;
        if ($("prof-photo-preview")) $("prof-photo-preview").src = p.passport_photo;
      }
      var nok = p.next_of_kin || {};
      setVal("prof-nok-name", p.next_of_kin_name || nok.full_name || nok.name);
      setVal("prof-nok-rel", p.next_of_kin_relationship || nok.relationship);
      setVal("prof-nok-phone", p.next_of_kin_phone || nok.phone);
      setVal("prof-nok-address", p.next_of_kin_address || nok.address);
      loadLiteNomineesUI(p, nok);
      loadLiteSponsorUI(p);
    } catch (e) {
      setText("prof-err", e.message || "Could not load your profile.");
    }
  }

  async function saveProfile() {
    var errEl = $("prof-err");
    var msgEl = $("prof-save-msg");
    if (errEl) errEl.textContent = "";
    if (msgEl) msgEl.textContent = "";
    var mid = state.user && state.user.id;
    if (!mid) return;

    var nin = val("prof-nin");
    var bvn = val("prof-bvn");
    var phone = val("prof-phone");
    if (nin && !/^\d{11}$/.test(nin)) {
      if (errEl) errEl.textContent = "NIN must be exactly 11 digits.";
      return;
    }
    if (bvn && !/^\d{11}$/.test(bvn)) {
      if (errEl) errEl.textContent = "BVN must be exactly 11 digits.";
      return;
    }
    var payload = {
      gender: val("prof-gender") || null,
      marital_status: val("prof-marital") || null,
      date_of_birth: val("prof-dob") || null,
      occupation: val("prof-occupation") || null,
      national_id_nin: nin || null,
      identification_number: nin || null,
      bvn: bvn || null,
      email: val("prof-email") || null,
      phone: phone || null,
      phone_number: phone || null,
      residential_address: val("prof-address") || null,
      bank_name: val("prof-bank-name") || null,
      bank_account_number: val("prof-bank-acc-num") || null,
      bank_account_name: val("prof-bank-acc-name") || null,
      passport_photo: ($("prof-photo-base64") && $("prof-photo-base64").value) || null,
      next_of_kin_name: val("prof-nok-name") || null,
      next_of_kin_relationship: val("prof-nok-rel") || null,
      next_of_kin_phone: val("prof-nok-phone") || null,
      next_of_kin_address: val("prof-nok-address") || null
    };
    var nomRes = collectLiteNomineesPayload();
    if (nomRes.error) {
      if (errEl) errEl.textContent = nomRes.error;
      return;
    }
    payload.nominee_same_as_nok = nomRes.sameAsNok;
    if (nomRes.nominees !== null) payload.nominees = nomRes.nominees;
    var spInp = $("prof-sponsor-phone");
    if (spInp && !spInp.disabled && val("prof-sponsor-phone")) {
      payload.sponsor_phone = val("prof-sponsor-phone");
    }

    var btn = $("btn-prof-save");
    if (btn) { btn.disabled = true; btn.textContent = "Saving\u2026"; }
    try {
      var res = await api("/api/members/" + mid + "/profile", { method: "POST", body: payload });
      var kyc = Number((res && res.kyc_completion_percent) || 0);
      var pill = $("prof-kyc-pill");
      if (pill) {
        pill.textContent = kyc + "%";
        pill.className = "pill " + (kyc >= 100 ? "paid" : kyc >= 50 ? "part" : "due");
      }
      var msg = "Profile & KYC saved (" + kyc + "% complete).";
      if (res && res.contact_changes_pending && Array.isArray(res.pending_fields)) {
        msg += " Changes to " + res.pending_fields.join(", ") + " queued for President & General Secretary approval.";
      }
      if (msgEl) msgEl.textContent = msg;
      toast("Profile & KYC saved.");
    } catch (e) {
      if (errEl) errEl.textContent = e.message || "Could not save profile.";
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Save Profile & KYC"; }
    }
  }

  // ══════════════════════ WIRING ══════════════════════
  function wire() {
    // Connectivity awareness: reflect state in the banner and refresh live data
    // the moment the connection returns.
    window.addEventListener("online", function () {
      setNetStatus();
      if (state.token) { toast("Back online \u00B7 refreshing\u2026"); loadDashboard(); loadNotifications(); }
    });
    window.addEventListener("offline", function () {
      setNetStatus();
      toast("You are offline \u00B7 showing saved data");
    });
    setNetStatus();

    buildKeypad($("kpad-setup"), onPinDigit, onPinBack);
    buildKeypad($("kpad-unlock"), onPinDigit, onPinBack);
    buildKeypad($("kpad-chg"), onPinDigit, onPinBack);

    var lb = $("login-btn"); if (lb) lb.onclick = doPasswordLogin;
    var lp = $("login-password"); if (lp) lp.addEventListener("keydown", function (e) { if (e.key === "Enter") doPasswordLogin(); });
    var obReg = $("btn-open-register"); if (obReg) obReg.onclick = openRegister;
    var regBack = $("btn-reg-back"); if (regBack) regBack.onclick = function () { showLogin(""); };
    var regToLog = $("btn-reg-to-login"); if (regToLog) regToLog.onclick = function () { showLogin(""); };
    var regSub = $("btn-reg-submit"); if (regSub) regSub.onclick = submitRegistration;
    var cpCode = $("btn-copy-reg-code"); if (cpCode) cpCode.onclick = function () { copyText(val("reg-out-code") || ($("reg-out-code") && $("reg-out-code").textContent), "Member Code"); };
    var cpPwd = $("btn-copy-reg-password"); if (cpPwd) cpPwd.onclick = function () { copyText($("reg-out-password") && $("reg-out-password").textContent, "Temporary Password"); };
    var regGo = $("btn-reg-proceed-login");
    if (regGo) regGo.onclick = function () {
      if (lastRegisteredCode) {
        try { localStorage.setItem("wmc_lite_last_id", lastRegisteredCode); } catch (_) {}
        if ($("login-identifier")) $("login-identifier").value = lastRegisteredCode;
      }
      if ($("reg-out-password")) $("reg-out-password").textContent = "\u2014";
      if ($("login-password")) $("login-password").value = "";
      showLogin("Enter your copied temporary password to sign in.");
    };

    var onbSq = $("btn-onb-squad"); if (onbSq) onbSq.onclick = payOnboardingWithSquad;
    var onbUp = $("btn-onb-upload"); if (onbUp) onbUp.onclick = submitOnboardingReceipt;
    var onbKyc = $("btn-onb-open-kyc"); if (onbKyc) onbKyc.onclick = openProfile;

    var pFile = $("prof-photo-file"); if (pFile) pFile.onchange = function () { if (pFile.files && pFile.files[0]) handleLitePassportPick(pFile.files[0]); };
    var pbName = $("prof-bank-name");
    if (pbName) {
      pbName.onfocus = function () { loadLiteBanks().then(function () { renderLiteBankDropdown(pbName.value); }); };
      pbName.oninput = function () { if ($("prof-bank-code")) $("prof-bank-code").value = ""; renderLiteBankDropdown(pbName.value); };
      pbName.onblur = function () { setTimeout(function () { show("prof-bank-list", false); }, 200); };
    }
    var pbList = $("prof-bank-list");
    if (pbList) {
      pbList.addEventListener("mousedown", function (e) {
        var item = e.target.closest(".bank-dd-item");
        if (item && item.getAttribute("data-bcode")) {
          e.preventDefault();
          selectLiteBank(item.getAttribute("data-bname"), item.getAttribute("data-bcode"));
        }
      });
    }
    var pbAcc = $("prof-bank-acc-num");
    if (pbAcc) pbAcc.oninput = function () { if (pbAcc.value.trim().length === 10) verifyLiteAccountName(); };
    var pSave = $("btn-prof-save"); if (pSave) pSave.onclick = saveProfile;

    var pws = $("btn-pwc-submit"); if (pws) pws.onclick = submitPasswordChange;
    ["pwc-old", "pwc-new", "pwc-confirm"].forEach(function (id) {
      var e = $(id); if (e) e.addEventListener("keydown", function (ev) { if (ev.key === "Enter") submitPasswordChange(); });
    });
    var opw = $("btn-open-pw-settings");
    if (opw) opw.onclick = function () {
      var p = $("change-pw-panel");
      if (p) p.classList.toggle("hidden");
    };
    var spwSub = $("btn-spw-submit"); if (spwSub) spwSub.onclick = submitSettingsPasswordChange;

    var fp = $("btn-fp-unlock"); if (fp) fp.onclick = fingerprintUnlock;
    var up = $("btn-use-password"); if (up) up.onclick = function () { showLogin(""); };
    var su = $("btn-switch-user"); if (su) su.onclick = switchUser;
    var sqDone = $("btn-sq-done"); if (sqDone) sqDone.onclick = function () { closeSquadIframeModal(true); };
    var sqClose = $("btn-sq-close"); if (sqClose) sqClose.onclick = function () { closeSquadIframeModal(true); };

    var mp = $("btn-make-payment"); if (mp) mp.onclick = openPayment;
    var tb = $("btn-toggle-balances"); if (tb) tb.onclick = toggleBalances;
    var sq = $("btn-squad"); if (sq) sq.onclick = squadPay;
    var ur = $("btn-upload-receipt"); if (ur) ur.onclick = submitReceipt;

    var cp = $("btn-change-pin"); if (cp) cp.onclick = beginChangePin;
    var ft = $("fp-toggle"); if (ft) ft.onchange = function () { toggleFingerprint(ft.checked); };

    var tl = $("btn-txn-load"); if (tl) tl.onclick = loadTransactions;
    var to = $("btn-txn-older"); if (to) to.onclick = function () { goExternal("dues"); };

    var bell = $("btn-notifications"); if (bell) bell.onclick = openNotifications;
    var nra = $("btn-notif-readall"); if (nra) nra.onclick = markAllNotifRead;
    var ndmClose = $("ndm-close"); if (ndmClose) ndmClose.onclick = closeNotifModal;
    var ndmCloseX = $("ndm-close-x"); if (ndmCloseX) ndmCloseX.onclick = closeNotifModal;
    var ndmModal = $("notif-detail-modal");
    if (ndmModal) {
      ndmModal.addEventListener("click", function (ev) {
        if (ev.target === ndmModal) closeNotifModal();
      });
    }
    var npe = $("notif-perm-enable"); if (npe) npe.onclick = enablePush;
    var npd = $("notif-perm-dismiss"); if (npd) npd.onclick = dismissNotifPrompt;

    var chk = $("btn-check-update"); if (chk) chk.onclick = function () { Updater.check({ silent: false }); };
    var un = $("upd-now"); if (un) un.onclick = function () { Updater.install(); };
    var ul = $("upd-later"); if (ul) ul.onclick = hideUpdateModal;

    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState === "visible") {
        Updater.check({ silent: true, throttle: true });
        if (state.token) { loadNotifications(); verifyPendingSquad(); }
      }
    });

    // Background refresh of in-app notifications while signed in. Slowed to 2
    // minutes and skipped while the app is backgrounded (the visibilitychange
    // handler above already refreshes on resume) to avoid burning database reads.
    setInterval(function () {
      if (state.token && !document.hidden) loadNotifications();
    }, 120000);

    var menu = $("btn-menu"); if (menu) menu.onclick = openDrawer;
    var bd = $("drawer-backdrop"); if (bd) bd.onclick = closeDrawer;

    document.querySelectorAll("[data-back]").forEach(function (b) {
      b.onclick = function () { showView(b.getAttribute("data-back")); };
    });

    document.querySelectorAll("[data-nav]").forEach(function (b) {
      b.onclick = function () {
        var nav = b.getAttribute("data-nav");
        closeDrawer();
        var unpaid = state.user && !state.user.registration_fee_paid && !state.user.is_admin_only;
        if (unpaid && ["dashboard", "payment", "transactions", "health", "bills"].indexOf(nav) !== -1) {
          toast("Please complete your onboarding fee first.");
          openOnboarding();
          return;
        }
        if (nav === "dashboard") openDashboard();
        else if (nav === "onboarding") openOnboarding();
        else if (nav === "profile") openProfile();
        else if (nav === "payment") openPayment();
        else if (nav === "bills") openBills();
        else if (nav === "transactions") openTransactions();
        else if (nav === "notifications") openNotifications();
        else if (nav === "health") openHealth();
        else if (nav === "disputes") { setText("lite-dispute-err", ""); setText("lite-dispute-msg", ""); showView("disputes"); }
        else if (nav === "settings") openSettings();
        else if (nav === "lock") lockApp();
      };
    });

    document.querySelectorAll("[data-ext]").forEach(function (b) {
      b.onclick = function () { goExternal(b.getAttribute("data-ext")); };
    });

    // Bill Payments (utilities) controls
    document.querySelectorAll("#lite-bills-tabs .tab").forEach(function (t) {
      t.onclick = function () { liteVendingTab(t.getAttribute("data-tab")); };
    });
    var ab = $("lite-airtime-buy"); if (ab) ab.onclick = function () { liteVendingPurchase("AIRTIME"); };
    var db = $("lite-data-buy"); if (db) db.onclick = function () { liteVendingPurchase("DATA"); };
    var ev = $("lite-elec-verify"); if (ev) ev.onclick = function () { liteVendingLookup("ELECTRICITY"); };
    var eb = $("lite-elec-buy"); if (eb) eb.onclick = function () { liteVendingPurchase("ELECTRICITY"); };
    var clb = $("lite-cable-load"); if (clb) clb.onclick = function () { liteVendingLookup("CABLE"); };
    var cb = $("lite-cable-buy"); if (cb) cb.onclick = function () { liteVendingPurchase("CABLE"); };
    var bar = $("lite-bulk-addrow"); if (bar) bar.onclick = liteVendingAddBulkRow;
    var bb = $("lite-bulk-buy"); if (bb) bb.onclick = liteVendingPurchaseBulk;
    var bhr = $("lite-bills-history-refresh"); if (bhr) bhr.onclick = liteBillsHistory;
    var dn = $("lite-data-network"); if (dn) dn.onchange = liteVendingDataBundles;
    var cpn = $("lite-cable-provider"); if (cpn) cpn.onchange = liteVendingCableProducts;
    var bsn = $("lite-bulk-service"); if (bsn) bsn.onchange = liteVendingBulkServiceChange;
    var bnn = $("lite-bulk-network"); if (bnn) bnn.onchange = function () { if ((val("lite-bulk-service") || "AIRTIME") === "DATA") liteVendingBulkBundles(); };

    // Notification actions + copy-to-clipboard for account numbers
    document.addEventListener("click", function (e) {
      var rd = e.target.closest("[data-notif-read]");
      if (rd) { markNotifRead(rd.getAttribute("data-notif-read"), true); return; }
      var un = e.target.closest("[data-notif-unread]");
      if (un) { markNotifRead(un.getAttribute("data-notif-unread"), false); return; }
      var vw = e.target.closest("[data-notif-view]");
      if (vw) { openNotifModal(vw.getAttribute("data-notif-view")); return; }
      var op = e.target.closest("[data-notif-open]");
      if (op) { openNotifRoute(op.getAttribute("data-notif-open"), op.getAttribute("data-notif-id")); return; }
      var c = e.target.closest("[data-copy]");
      if (!c) return;
      var text = c.getAttribute("data-copy");
      try {
        if (navigator.clipboard) navigator.clipboard.writeText(text).then(function () { toast("Account number copied."); });
        else { toast(text); }
      } catch (_) { toast(text); }
    });
  }

  function updateLiteNomineesTotal() {
    var rows = document.querySelectorAll("#prof-nominees-list .lite-nom-row");
    var sum = 0;
    rows.forEach(function (r) {
      var pEl = r.querySelector(".lite-nom-pct");
      sum += parseFloat((pEl && pEl.value) || 0) || 0;
    });
    var el = $("prof-nominees-total");
    if (el) {
      var rounded = Math.round(sum * 100) / 100;
      el.textContent = "Total: " + rounded + "%";
      el.style.color = Math.abs(rounded - 100) <= 0.01 ? "#047857" : "#dc2626";
    }
  }

  function addLiteNomineeRow(data) {
    data = data || {};
    var list = $("prof-nominees-list");
    if (!list) return;
    var row = document.createElement("div");
    row.className = "lite-nom-row";
    row.style.cssText = "border:1px solid #e2e8f0;border-radius:10px;padding:8px;display:grid;gap:6px;background:#f8fafc";
    row.innerHTML =
      '<div class="grid2">' +
        '<input type="text" class="lite-nom-name" placeholder="Nominee full name *" value="' + esc(data.full_name || "") + '">' +
        '<input type="text" class="lite-nom-rel" placeholder="Relationship" value="' + esc(data.relationship || "") + '">' +
      '</div>' +
      '<div class="grid2">' +
        '<input type="tel" class="lite-nom-phone" placeholder="Phone" value="' + esc(data.phone || "") + '">' +
        '<div class="row" style="gap:6px;align-items:center">' +
          '<input type="number" min="1" max="100" step="0.5" class="lite-nom-pct" placeholder="% Share" value="' + (data.share_percent != null ? esc(String(data.share_percent)) : "") + '">' +
          '<button type="button" class="btn ghost sm lite-nom-del" style="padding:6px 10px;color:#dc2626">✕</button>' +
        '</div>' +
      '</div>';
    row.querySelector(".lite-nom-pct").addEventListener("input", updateLiteNomineesTotal);
    row.querySelector(".lite-nom-del").addEventListener("click", function () { row.remove(); updateLiteNomineesTotal(); });
    list.appendChild(row);
    updateLiteNomineesTotal();
  }

  function toggleLiteNomineeSameAsNok() {
    var chk = $("prof-nominee-same-nok");
    var wrap = $("prof-nominees-wrap");
    if (!chk || !wrap) return;
    if (chk.checked) {
      wrap.style.opacity = "0.6";
      wrap.style.pointerEvents = "none";
      var list = $("prof-nominees-list");
      if (list) {
        list.innerHTML = "";
        addLiteNomineeRow({
          full_name: val("prof-nok-name"),
          relationship: val("prof-nok-rel"),
          phone: val("prof-nok-phone"),
          share_percent: 100
        });
      }
    } else {
      wrap.style.opacity = "1";
      wrap.style.pointerEvents = "auto";
    }
  }

  function loadLiteNomineesUI(p, nok) {
    var chk = $("prof-nominee-same-nok");
    var list = $("prof-nominees-list");
    if (!list) return;
    list.innerHTML = "";
    var noms = Array.isArray(p.nominees) ? p.nominees : [];
    if (chk) chk.checked = !!p.nominee_same_as_nok;
    if (noms.length > 0) {
      noms.forEach(function (n) { addLiteNomineeRow(n); });
    } else if (chk && chk.checked && (p.next_of_kin_name || nok.full_name)) {
      addLiteNomineeRow({
        full_name: p.next_of_kin_name || nok.full_name || "",
        relationship: p.next_of_kin_relationship || nok.relationship || "",
        phone: p.next_of_kin_phone || nok.phone || "",
        share_percent: 100
      });
    } else {
      addLiteNomineeRow({ share_percent: 100 });
    }
    toggleLiteNomineeSameAsNok();
  }

  function collectLiteNomineesPayload() {
    var chk = $("prof-nominee-same-nok");
    var sameAsNok = !!(chk && chk.checked);
    if (sameAsNok) {
      var nm = val("prof-nok-name");
      if (!nm) return { error: "Enter Next of Kin full name before selecting 'Same as Next of Kin'." };
      return {
        sameAsNok: true,
        nominees: [{ full_name: nm, relationship: val("prof-nok-rel"), phone: val("prof-nok-phone"), share_percent: 100 }]
      };
    }
    var rows = document.querySelectorAll("#prof-nominees-list .lite-nom-row");
    var nominees = [];
    var sum = 0;
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      var fn = ((r.querySelector(".lite-nom-name") || {}).value || "").trim();
      var rel = ((r.querySelector(".lite-nom-rel") || {}).value || "").trim();
      var ph = ((r.querySelector(".lite-nom-phone") || {}).value || "").trim();
      var pct = parseFloat((r.querySelector(".lite-nom-pct") || {}).value || 0) || 0;
      if (!fn && !rel && !ph && pct === 0) continue;
      if (!fn) return { error: "Each nominee must have a full name." };
      if (pct <= 0 || pct > 100) return { error: "Each nominee share % must be between 1 and 100." };
      sum += pct;
      nominees.push({ full_name: fn, relationship: rel, phone: ph, share_percent: Math.round(pct * 100) / 100 });
    }
    if (nominees.length > 0 && Math.abs(sum - 100) > 0.01) {
      return { error: "Nominee share percentages must sum to 100% (currently " + (Math.round(sum * 100) / 100) + "%)." };
    }
    return { sameAsNok: false, nominees: nominees.length > 0 ? nominees : null };
  }

  async function submitLiteDispute() {
    var errEl = $("lite-dispute-err");
    var msgEl = $("lite-dispute-msg");
    if (errEl) errEl.textContent = "";
    if (msgEl) msgEl.textContent = "";
    var mid = state.user && state.user.id;
    if (!mid) return;
    var subject = val("lite-dispute-subject");
    var description = val("lite-dispute-desc");
    if (subject.length < 3 || description.length < 10) {
      if (errEl) errEl.textContent = "Enter a subject and at least 10 characters of details.";
      return;
    }
    var btn = $("btn-lite-dispute-submit");
    if (btn) { btn.disabled = true; btn.textContent = "Submitting\u2026"; }
    try {
      var res = await api("/api/members/" + mid + "/disputes", {
        method: "POST",
        body: {
          category: val("lite-dispute-cat") || "OTHER",
          subject: subject,
          description: description,
          reference_code: val("lite-dispute-ref") || null
        }
      });
      var ref = (res && res.data && res.data.dispute_ref) || "Logged";
      if (msgEl) msgEl.textContent = "\u2705 Dispute " + ref + " sent to Secretariat.";
      setVal("lite-dispute-subject", "");
      setVal("lite-dispute-desc", "");
      setVal("lite-dispute-ref", "");
    } catch (e) {
      if (errEl) errEl.textContent = e.message || "Could not submit dispute.";
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Submit Dispute & Notify Secretariat"; }
    }
  }

  async function verifyLiteSponsorPhone(inputId, statusId, excludeId) {
    var inp = $(inputId);
    var st = $(statusId);
    if (!inp || !st || inp.disabled) return;
    var ph = val(inputId);
    if (!ph) { st.textContent = ""; return; }
    if (ph.replace(/\D/g, "").length < 7) {
      st.style.color = "#dc2626";
      st.textContent = "\u2715 Enter at least 7 digits.";
      return;
    }
    try {
      var u = "/api/members/verify-sponsor?phone=" + encodeURIComponent(ph);
      if (excludeId) u += "&exclude_member_id=" + encodeURIComponent(excludeId);
      var res = await api(u, { auth: false });
      if (res && res.matched) {
        st.style.color = "#047857";
        st.textContent = "\u2713 Sponsor matched";
      } else {
        st.style.color = "#dc2626";
        st.textContent = "\u2715 No matching member found";
      }
    } catch (_) {}
  }

  function loadLiteSponsorUI(p) {
    var inp = $("prof-sponsor-phone");
    var lk = $("prof-sponsor-lock");
    var st = $("prof-sponsor-status");
    if (!inp) return;
    var hasSp = !!(p.sponsor_member_id || p.referred_by_member_id || p.sponsor_phone);
    if (hasSp) {
      inp.value = p.sponsor_phone || "Recorded";
      inp.disabled = true;
      if (lk) lk.classList.remove("hidden");
      if (st) { st.style.color = "#047857"; st.textContent = "\u2713 Sponsor recorded (locked)"; }
    } else {
      inp.value = "";
      inp.disabled = false;
      if (lk) lk.classList.add("hidden");
      if (st) st.textContent = "";
    }
  }

  async function boot() {
    var regSp = $("reg-sponsor-phone");
    if (regSp) {
      regSp.addEventListener("blur", function () { verifyLiteSponsorPhone("reg-sponsor-phone", "reg-sponsor-status"); });
      regSp.addEventListener("input", function () { setText("reg-sponsor-status", ""); });
    }
    var profSp = $("prof-sponsor-phone");
    if (profSp) {
      profSp.addEventListener("blur", function () { verifyLiteSponsorPhone("prof-sponsor-phone", "prof-sponsor-status", state.user && state.user.id); });
      profSp.addEventListener("input", function () { setText("prof-sponsor-status", ""); });
    }
    var dispBtn = $("btn-lite-dispute-submit");
    if (dispBtn) dispBtn.addEventListener("click", submitLiteDispute);
    var addNomBtn = $("btn-prof-add-nominee");
    if (addNomBtn) addNomBtn.addEventListener("click", function () { addLiteNomineeRow({}); });
    var sameNokChk = $("prof-nominee-same-nok");
    if (sameNokChk) sameNokChk.addEventListener("change", toggleLiteNomineeSameAsNok);
    state.fpEnabled = (await Store.get(K_FP_ENABLED)) === "1";
    var hash = await Store.get(K_PIN_HASH);
    var dt = await Store.get(K_DEVICE_TOKEN);
    if (hash && dt) { await showUnlock(); }
    else { showLogin(""); }
    // Silent background update check (no-op outside the native app).
    Updater.getInfo().then(function () { Updater.check({ silent: true }); });
  }

  document.addEventListener("DOMContentLoaded", function () {
    wire();
    boot();
  });
})();
