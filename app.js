var activeExecutiveDesk = "members";
window.activeExecutiveDesk = activeExecutiveDesk;

var EXECUTIVE_DESKS = {
  members: {
    label: "Membership & Admissions",
    icon: "👥",
    subtabs: [
      { key: "members", label: "👥 Member Registry" },
      { key: "sec", label: "📝 Admissions & KYC Queue", badgeId: "tab-sec-badge" },
      { key: "exits", label: "🚪 Exits & Settlement", badgeId: "tab-exits-badge" }
    ]
  },
  treasury: {
    label: "Treasury & Banking",
    icon: "🏛️",
    subtabs: [
      { key: "fin", label: "💰 Finance Desk" },
      { key: "polaris", label: "💳 Payments Desk", badgeId: "tab-polaris-badge" },
      { key: "reconciliation", label: "📑 Bank Reconciliation", badgeId: "tab-reconciliation-badge" }
    ]
  },
  credit: {
    label: "Credit & Facilities",
    icon: "💳",
    subtabs: [
      { key: "loans", label: "💳 Loans & Appeals", badgeId: "tab-loans-badge" },
      { key: "targets", label: "🎯 Target Savings", badgeId: "tab-targets-badge" }
    ]
  },
  accounting: {
    label: "Accounting & Audit",
    icon: "📊",
    subtabs: [
      { key: "accounting", label: "📊 General Ledger" },
      { key: "audit", label: "📜 Audit Trail" },
      { key: "dividends", label: "💎 Dividends & Surplus" },
      { key: "reports", label: "📑 Reports & Backups", badgeId: "tab-reports-badge" }
    ]
  },
  governance: {
    label: "Governance & Config",
    icon: "⚙️",
    subtabs: [
      { key: "pres", label: "👑 President & Board" },
      { key: "rbac", label: "🛡️ Roles & Access" },
      { key: "admin", label: "💻 System Config" }
    ]
  }
};

window.EXECUTIVE_DESKS = EXECUTIVE_DESKS;

var ROLE_DESK_ENTITLEMENTS = {
  SUPER_ADMIN: ["members", "treasury", "credit", "accounting", "governance"],
  PRESIDENT: ["governance", "credit", "members", "treasury"],
  GENERAL_SECRETARY: ["members"],
  FINANCIAL_SECRETARY: ["treasury", "accounting"],
  TREASURER: ["treasury", "accounting"],
  LEGAL_COMPLIANCE_LEAD: ["governance", "credit"],
  INTERNAL_AUDITOR: ["accounting", "treasury"],
  CREDIT_OFFICER: ["credit", "members"],
  TECHNOLOGY_SYSTEMS_LEAD: ["governance", "members", "treasury", "credit", "accounting"],
  MEMBER: []
};
window.ROLE_DESK_ENTITLEMENTS = ROLE_DESK_ENTITLEMENTS;

function handleAdminRoleSelectChange(role) {
  const defaults = ROLE_DESK_ENTITLEMENTS[role] || [];
  ["members", "treasury", "credit", "accounting", "governance"].forEach(d => {
    const cb = document.getElementById(`desk-check-${d}`);
    if (cb) cb.checked = defaults.includes(d);
  });
}
window.handleAdminRoleSelectChange = handleAdminRoleSelectChange;

/**
 * =============================================================================
 * WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
 * CLIENT INTERACTION & RBAC PLATFORM ENGINE (app.js)
 * Official Contact: wealthbridge.coopsociety@gmail.com
 * Document Reference: SOP-WMC-2026-V1 & WMC-BYELAWS-REV-2026-V1
 * =============================================================================
 */

const API_BASE_URL = window.API_BASE_URL || (window.location.protocol.startsWith('http') ? window.location.origin + "/api" : "http://127.0.0.1:8088/api");

/**
 * Global HTML Entity Sanitizer to prevent DOM XSS vulnerabilities
 */
function escapeHTML(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}
window.escapeHTML = escapeHTML;

// Keep authentication transport centralized so API authorization is enforced server-side.
const nativeFetch = window.fetch.bind(window);
window.fetch = async (resource, options = {}) => {
  const url = typeof resource === "string" ? resource : (resource && resource.url ? resource.url : "");
  const isApiRequest = typeof url === "string" && (url.startsWith(API_BASE_URL) || url.startsWith("/api/"));
  const isPublicAuthRequest = typeof url === "string" && (url.endsWith("/auth/login") || url.endsWith("/register"));
  const token = localStorage.getItem("wmc_token") || localStorage.getItem("token") || localStorage.getItem("wbmf_session_token");

  let opts = { ...options };
  if (isApiRequest && !isPublicAuthRequest && token) {
    const headers = new Headers(opts.headers || {});
    if (!headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    opts.headers = headers;
  }

  const response = await nativeFetch(resource, opts);

  if (isApiRequest && !isPublicAuthRequest && window.wmcInactivityManager) {
    window.wmcInactivityManager.resetActivity(false);
  }

  // If session expired on the backend, inform the application and cleanly purge credentials
  if (response.status === 401 && isApiRequest && !isPublicAuthRequest) {
    console.warn("Authentication session expired for API call:", url);
    if (typeof handleLogout === "function" && currentUser) {
      handleLogout(false, "SESSION_EXPIRED");
    }
  }

  return response;
};

function getAuthHeaders() {
  const token = localStorage.getItem("wmc_token") || localStorage.getItem("token") || localStorage.getItem("wbmf_session_token");
  return token ? { "Authorization": `Bearer ${token}` } : {};
}
window.getAuthHeaders = getAuthHeaders;

// Centralized authenticated fetch helper
async function authenticatedFetch(url, options = {}) {
  // Normalize double /api/api/ if present
  let cleanUrl = typeof url === "string" ? url.replace(/\/api\/api\//g, "/api/") : url;
  const token = localStorage.getItem("wmc_token") || localStorage.getItem("token") || localStorage.getItem("wbmf_session_token");
  const headers = new Headers(options.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  return fetch(cleanUrl, { ...options, headers });
}
window.authenticatedFetch = authenticatedFetch;

// Centralized authenticated file download helper (Bearer token in header, Blob URL download)
async function downloadAuthenticatedFile(url, suggestedFilename) {
  try {
    const res = await fetch(url, { method: "GET" });
    if (!res.ok) {
      let errDetail = "Download failed.";
      try {
        const errJson = await res.json();
        errDetail = errJson.detail || errDetail;
      } catch (_) {}
      alert(`Download Error: ${errDetail}`);
      return;
    }
    const blob = await res.blob();
    const downloadUrl = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = downloadUrl;
    if (suggestedFilename) {
      a.download = suggestedFilename;
    } else {
      const disposition = res.headers.get("content-disposition");
      if (disposition && disposition.includes("filename=")) {
        const match = disposition.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/);
        if (match && match[1]) {
          a.download = match[1].replace(/['"]/g, '');
        }
      }
    }
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      document.body.removeChild(a);
      window.URL.revokeObjectURL(downloadUrl);
    }, 100);
  } catch (err) {
    console.error("Authenticated download error:", err);
    alert("Network error while downloading file.");
  }
}
window.downloadAuthenticatedFile = downloadAuthenticatedFile;

function formatNaira(val) {
  const num = parseFloat(val) || 0;
  return "₦" + num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
window.formatNaira = formatNaira;

function formatApiErrorMessage(detail, fallback = "An unexpected error occurred.") {
  if (!detail) return fallback;
  let msg = "";
  if (typeof detail === "string") {
    msg = detail;
  } else if (Array.isArray(detail)) {
    msg = detail.map(d => {
      if (typeof d === "string") return d;
      const field = (d.loc && d.loc.length > 0) ? d.loc[d.loc.length - 1] : "";
      const fieldName = field ? field.replace(/_/g, " ").toUpperCase() + ": " : "";
      return `${fieldName}${d.msg || "invalid field"}`;
    }).join("; ");
  } else if (typeof detail === "object") {
    msg = detail.msg || detail.message || JSON.stringify(detail);
  } else {
    msg = String(detail);
  }

  // Detect and translate internal database/network errors into cooperative friendly language
  const technicalKeywords = [
    "pooler.supabase",
    "could not translate host",
    "name or service not known",
    "connection to server",
    "timeout expired",
    "operationalerror",
    "psycopg2",
    "mysql.connector",
    "econnrefused",
    "failed to fetch",
    "database error",
    "authentication service error",
    "internal server error",
    "ssl connection has been closed"
  ];

  const lower = msg.toLowerCase();
  for (const kw of technicalKeywords) {
    if (lower.includes(kw)) {
      return "Cooperative servers are temporarily unreachable. Please check your internet connection and try again in a few moments, or contact the Secretariat (wealthbridge.coopsociety@gmail.com).";
    }
  }

  return msg;
}


// =============================================================================
// UNIVERSAL DATA TABLE PAGINATOR & GLOBAL SEARCH ENGINE (WMCTablePaginator)
// Optimized dynamic pagination (10, 25, 50, 100, All) & multi-column global search
// =============================================================================

class WMCTablePaginator {
  constructor(targetElement, options = {}) {
    this.target = typeof targetElement === "string" ? document.getElementById(targetElement) : targetElement;
    if (!this.target) return;

    // Avoid duplicate initialization
    if (this.target._wmcPaginator) {
      this.target._wmcPaginator.refresh();
      return this.target._wmcPaginator;
    }

    this.options = Object.assign({
      defaultPageSize: 10,
      pageSizeOptions: [10, 25, 50, 100, -1],
      placeholderPhrases: ["loading", "no records", "no transactions", "no audit", "no matching", "error loading", "failed to load", "fetching", "loading logs", "loading..."],
      isGrid: false
    }, options);

    this.pageSize = this.options.defaultPageSize;
    this.currentPage = 1;
    this.searchQuery = "";
    this.isUpdating = false;

    // Detect if this is a table tbody or a list/grid container
    this.isTbody = this.target.tagName.toLowerCase() === "tbody";
    this.tableEl = this.isTbody ? this.target.closest("table") : null;
    this.wrapperEl = this.tableEl ? (this.tableEl.closest(".overflow-x-auto") || this.tableEl.parentElement) : this.target.parentElement;

    if (!this.wrapperEl) return;

    this.target._wmcPaginator = this;
    this.initDOM();
    this.setupObserver();
    this.refresh();
  }

  initDOM() {
    if (!this.wrapperEl || !this.wrapperEl.parentNode) return;
    const targetId = this.target.id || "tbl-" + Math.random().toString(36).substring(2, 8);

    // Remove any stale toolbars or footers
    const parent = this.wrapperEl.parentNode;
    const existingToolbar = parent.querySelector(`[data-wmc-toolbar-for="${targetId}"]`);
    if (existingToolbar) existingToolbar.remove();
    const existingPagination = parent.querySelector(`[data-wmc-pagination-for="${targetId}"]`);
    if (existingPagination) existingPagination.remove();

    // 1. Top Toolbar (Global Search + Page Size)
    this.toolbarEl = document.createElement("div");
    this.toolbarEl.setAttribute("data-wmc-toolbar-for", targetId);
    this.toolbarEl.className = "wmc-paginator-toolbar flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-3 pt-2 text-xs font-sans";
    this.toolbarEl.innerHTML = `
      <div class="relative flex-1 max-w-xs sm:max-w-sm">
        <span class="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-400 text-xs">🔍</span>
        <input type="text" class="wmc-paginator-search w-full pl-8 pr-7 py-1.5 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 placeholder-slate-400 shadow-2xs focus:outline-none focus:ring-2 focus:ring-wmcNavy-900/10 focus:border-wmcNavy-900 transition" placeholder="Search across all columns...">
        <button type="button" class="wmc-paginator-clear hidden absolute inset-y-0 right-0 pr-2.5 flex items-center text-slate-400 hover:text-rose-500 font-bold transition">✕</button>
      </div>
      <div class="flex items-center gap-2 self-end sm:self-auto">
        <span class="text-[11px] text-slate-500 font-semibold uppercase tracking-wider">Show:</span>
        <select class="wmc-paginator-pagesize text-xs font-bold px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-slate-700 shadow-2xs focus:outline-none focus:ring-2 focus:ring-wmcNavy-900/10 focus:border-wmcNavy-900 transition cursor-pointer">
          <option value="10" ${this.pageSize === 10 ? "selected" : ""}>10 rows</option>
          <option value="25" ${this.pageSize === 25 ? "selected" : ""}>25 rows</option>
          <option value="50" ${this.pageSize === 50 ? "selected" : ""}>50 rows</option>
          <option value="100" ${this.pageSize === 100 ? "selected" : ""}>100 rows</option>
          <option value="-1" ${this.pageSize === -1 ? "selected" : ""}>All rows</option>
        </select>
      </div>
    `;

    // 2. Bottom Footer (Row Counter + Pagination Nav)
    this.paginationEl = document.createElement("div");
    this.paginationEl.setAttribute("data-wmc-pagination-for", targetId);
    this.paginationEl.className = "wmc-paginator-footer flex flex-col sm:flex-row sm:items-center justify-between gap-3 mt-3 pt-3 border-t border-slate-100 text-xs font-sans";
    this.paginationEl.innerHTML = `
      <div class="wmc-paginator-info text-[11px] text-slate-500 font-medium tracking-tight">
        Loading records...
      </div>
      <div class="wmc-paginator-nav flex items-center gap-1 self-end sm:self-auto flex-wrap">
      </div>
    `;

    // Insert toolbar before wrapper and footer after wrapper
    parent.insertBefore(this.toolbarEl, this.wrapperEl);
    parent.insertBefore(this.paginationEl, this.wrapperEl.nextSibling);

    // Event Listeners
    const searchInput = this.toolbarEl.querySelector(".wmc-paginator-search");
    const clearBtn = this.toolbarEl.querySelector(".wmc-paginator-clear");
    const pageSizeSelect = this.toolbarEl.querySelector(".wmc-paginator-pagesize");

    searchInput.addEventListener("input", (e) => {
      this.searchQuery = (e.target.value || "").trim().toLowerCase();
      if (this.searchQuery) {
        clearBtn.classList.remove("hidden");
      } else {
        clearBtn.classList.add("hidden");
      }
      this.currentPage = 1;
      this.applyPagination();
    });

    clearBtn.addEventListener("click", () => {
      searchInput.value = "";
      this.searchQuery = "";
      clearBtn.classList.add("hidden");
      this.currentPage = 1;
      this.applyPagination();
      searchInput.focus();
    });

    pageSizeSelect.addEventListener("change", (e) => {
      this.pageSize = parseInt(e.target.value, 10);
      this.currentPage = 1;
      this.applyPagination();
    });
  }

  setupObserver() {
    if (!this.target) return;
    this.observer = new MutationObserver(() => {
      if (this.isUpdating) return;
      this.refresh();
    });
    this.observer.observe(this.target, { childList: true });
  }

  refresh() {
    this.applyPagination();
  }

  isPlaceholderRow(el) {
    if (el.classList.contains("wmc-no-results-row")) return true;
    const text = (el.textContent || "").toLowerCase().trim();
    if (!text) return true;
    
    // Check if single cell spanning multiple columns with placeholder phrases
    const cells = el.querySelectorAll ? el.querySelectorAll("td, th") : [];
    if (cells.length === 1 && (cells[0].colSpan > 1 || cells[0].getAttribute("colspan"))) {
      for (const phrase of this.options.placeholderPhrases) {
        if (text.includes(phrase)) return true;
      }
    }
    return false;
  }

  applyPagination() {
    if (!this.target) return;
    this.isUpdating = true;

    try {
      const allRows = Array.from(this.target.children);
      
      // Remove any existing "no results" row
      const existingNoRes = this.target.querySelector(".wmc-no-results-row");
      if (existingNoRes) existingNoRes.remove();

      // Separate data rows from placeholder rows
      const dataRows = allRows.filter(r => !this.isPlaceholderRow(r));

      if (dataRows.length === 0) {
        if (this.toolbarEl) this.toolbarEl.style.display = allRows.length === 0 ? "none" : "";
        if (this.paginationEl) this.paginationEl.style.display = "none";
        this.isUpdating = false;
        return;
      }

      if (this.toolbarEl) this.toolbarEl.style.display = "";
      if (this.paginationEl) this.paginationEl.style.display = "";

      // 1. Filter rows by search query across ALL columns
      let matchingRows = [];
      if (!this.searchQuery) {
        matchingRows = dataRows;
      } else {
        const queryTokens = this.searchQuery.split(/\s+/).filter(Boolean);
        matchingRows = dataRows.filter(row => {
          const rowText = (row.textContent || "").toLowerCase();
          return queryTokens.every(tok => rowText.includes(tok));
        });
      }

      const totalMatching = matchingRows.length;
      const totalRaw = dataRows.length;

      // Handle zero matches
      if (totalMatching === 0) {
        dataRows.forEach(r => r.style.display = "none");
        
        if (this.isTbody) {
          const colCount = Math.max(1, this.tableEl ? this.tableEl.querySelectorAll("thead th").length : 6);
          const emptyTr = document.createElement("tr");
          emptyTr.className = "wmc-no-results-row";
          emptyTr.innerHTML = `
            <td colspan="${colCount}" class="py-8 text-center text-xs text-slate-400 font-sans">
              <div class="space-y-1.5">
                <div class="text-slate-600 font-bold">🔍 No records found matching "${escapeHTML(this.searchQuery)}"</div>
                <div class="text-[11px] text-slate-400">Searched across all columns. <button type="button" class="wmc-inline-clear font-bold text-indigo-600 underline hover:text-indigo-800 ml-1">Clear search</button></div>
              </div>
            </td>
          `;
          const btn = emptyTr.querySelector(".wmc-inline-clear");
          if (btn) {
            btn.onclick = () => {
              const input = this.toolbarEl.querySelector(".wmc-paginator-search");
              if (input) {
                input.value = "";
                input.dispatchEvent(new Event("input"));
              }
            };
          }
          this.target.appendChild(emptyTr);
        }

        this.updateFooter(0, 0, 0, totalRaw);
        this.isUpdating = false;
        return;
      }

      // 2. Compute pagination slices
      const effectivePageSize = this.pageSize === -1 ? totalMatching : this.pageSize;
      const totalPages = Math.max(1, Math.ceil(totalMatching / effectivePageSize));
      if (this.currentPage > totalPages) this.currentPage = totalPages;
      if (this.currentPage < 1) this.currentPage = 1;

      const startIndex = (this.currentPage - 1) * effectivePageSize;
      const endIndex = Math.min(startIndex + effectivePageSize, totalMatching);

      // Hide all non-matching rows
      dataRows.forEach(r => {
        if (!matchingRows.includes(r)) {
          r.style.display = "none";
        }
      });

      // Show/hide matching rows according to current page
      matchingRows.forEach((r, idx) => {
        if (idx >= startIndex && idx < endIndex) {
          r.style.display = "";
        } else {
          r.style.display = "none";
        }
      });

      this.updateFooter(startIndex + 1, endIndex, totalMatching, totalRaw, totalPages);

    } finally {
      this.isUpdating = false;
    }
  }

  updateFooter(start, end, matchingCount, totalCount, totalPages = 1) {
    if (!this.paginationEl) return;

    const infoEl = this.paginationEl.querySelector(".wmc-paginator-info");
    const navEl = this.paginationEl.querySelector(".wmc-paginator-nav");

    if (infoEl) {
      if (matchingCount === 0) {
        infoEl.textContent = `Showing 0 to 0 of ${totalCount} records`;
      } else if (matchingCount < totalCount) {
        infoEl.innerHTML = `Showing <span class="font-bold text-slate-700">${start}</span> to <span class="font-bold text-slate-700">${end}</span> of <span class="font-bold text-slate-700">${matchingCount}</span> entries <span class="text-slate-400 font-normal">(filtered from ${totalCount} total)</span>`;
      } else {
        infoEl.innerHTML = `Showing <span class="font-bold text-slate-700">${start}</span> to <span class="font-bold text-slate-700">${end}</span> of <span class="font-bold text-slate-700">${totalCount}</span> entries`;
      }
    }

    if (navEl) {
      if (totalPages <= 1) {
        navEl.innerHTML = "";
        return;
      }

      let html = "";
      const isFirst = this.currentPage === 1;
      const isLast = this.currentPage === totalPages;

      // Previous button
      html += `
        <button type="button" class="wmc-page-btn px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white font-bold text-[11px] text-slate-600 hover:bg-slate-50 transition ${isFirst ? 'opacity-40 cursor-not-allowed pointer-events-none' : 'hover:border-slate-300'}" data-page="${this.currentPage - 1}">
          ‹ Prev
        </button>
      `;

      // Windowed page buttons
      const windowRange = [];
      for (let p = 1; p <= totalPages; p++) {
        if (p === 1 || p === totalPages || (p >= this.currentPage - 1 && p <= this.currentPage + 1)) {
          windowRange.push(p);
        } else if (windowRange[windowRange.length - 1] !== "...") {
          windowRange.push("...");
        }
      }

      windowRange.forEach(p => {
        if (p === "...") {
          html += `<span class="px-1.5 py-1 text-slate-400 text-xs select-none">…</span>`;
        } else {
          const isActive = p === this.currentPage;
          html += `
            <button type="button" class="wmc-page-btn min-w-[28px] h-7 px-2 rounded-lg font-bold text-xs transition ${isActive ? 'bg-wmcNavy-900 text-white shadow-xs' : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50'}" data-page="${p}">
              ${p}
            </button>
          `;
        }
      });

      // Next button
      html += `
        <button type="button" class="wmc-page-btn px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white font-bold text-[11px] text-slate-600 hover:bg-slate-50 transition ${isLast ? 'opacity-40 cursor-not-allowed pointer-events-none' : 'hover:border-slate-300'}" data-page="${this.currentPage + 1}">
          Next ›
        </button>
      `;

      navEl.innerHTML = html;

      // Bind page clicks
      navEl.querySelectorAll(".wmc-page-btn").forEach(btn => {
        btn.onclick = (e) => {
          e.preventDefault();
          const targetPage = parseInt(btn.getAttribute("data-page"), 10);
          if (targetPage && targetPage !== this.currentPage) {
            this.currentPage = targetPage;
            this.applyPagination();
            if (this.toolbarEl && this.toolbarEl.getBoundingClientRect().top < 0) {
              this.toolbarEl.scrollIntoView({ behavior: "smooth", block: "start" });
            }
          }
        };
      });
    }
  }

  destroy() {
    if (this.observer) this.observer.disconnect();
    if (this.toolbarEl) this.toolbarEl.remove();
    if (this.paginationEl) this.paginationEl.remove();
    delete this.target._wmcPaginator;
  }
}

window.WMCTablePaginator = WMCTablePaginator;
window._wmcPaginatorRegistry = new Map();

function wmcAttachTablePaginator(elementOrId, options = {}) {
  const el = typeof elementOrId === "string" ? document.getElementById(elementOrId) : elementOrId;
  if (!el) return null;
  if (el._wmcPaginator) {
    el._wmcPaginator.refresh();
    return el._wmcPaginator;
  }
  const paginator = new WMCTablePaginator(el, options);
  if (el.id) {
    window._wmcPaginatorRegistry.set(el.id, paginator);
  }
  return paginator;
}
window.wmcAttachTablePaginator = wmcAttachTablePaginator;

function wmcInitAllTables() {
  const tableIds = [
    "transactions-table-body",
    "unified-ledger-tbody",
    "exec-members-tbody",
    "pending-members-tbody",
    "pending-contact-tbody",
    "pending-loans-tbody",
    "loan-appeals-tbody",
    "admin-target-ledgers-tbody",
    "admin-users-tbody",
    "audit-logs-tbody",
    "exec-verified-remittances-tbody",
    "pending-manual-payments-tbody",
    "exec-advices-tbody",
    "exec-exits-tbody",
    "table-regpayments-tbody",
    "system-config-tbody",
    "exec-compulsory-dues-tbody",
    "exec-coop-bank-accounts-tbody",
    "coa-tbody",
    "tb-tbody",
    "je-pending-tbody",
    "je-history-tbody",
    "div-allocations-tbody",
    "div-periods-tbody",
    "recon-statement-lines-tbody",
    "recon-suspense-deposits-tbody",
    "recon-history-tbody",
    "member-dividend-history-tbody",
    "mgmt-members-tbody",
    "admin-ledgers-tbody",
    "advice-breakdown-tbody",
    "rbac-roles-grid",
    "admin-target-categories-grid"
  ];

  tableIds.forEach(id => {
    const el = document.getElementById(id);
    if (el) {
      wmcAttachTablePaginator(el);
    }
  });
}
window.wmcInitAllTables = wmcInitAllTables;

// Auto-run on DOM ready
if (typeof document !== "undefined") {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(wmcInitAllTables, 400));
  } else {
    setTimeout(wmcInitAllTables, 400);
  }
}

// Fallback founder dataset if backend API is cold-starting
const FALLBACK_FOUNDERS = [
  { id: 1, member_code: "WMC-2026-001", full_name: "Qazeem Adebowale", executive_portfolio: "PRESIDENT", status: "ACTIVE", contribution_tier: "STANDARD", admission_date: "2026-09-26", share_units: 6, share_equity_paid: 6000, savings_balance: 8000, welfare_pool: 1000 },
  { id: 2, member_code: "WMC-2026-002", full_name: "Olaleke Olaoye", executive_portfolio: "GENERAL_SECRETARY", status: "ACTIVE", contribution_tier: "STANDARD", admission_date: "2026-09-26", share_units: 5, share_equity_paid: 5000, savings_balance: 0, welfare_pool: 0 },
  { id: 3, member_code: "WMC-2026-003", full_name: "Sulaimon Olajide", executive_portfolio: "LEGAL_COMPLIANCE_LEAD", status: "ACTIVE", contribution_tier: "STANDARD", admission_date: "2026-09-26", share_units: 5, share_equity_paid: 5000, savings_balance: 0, welfare_pool: 0 },
  { id: 4, member_code: "WMC-2026-004", full_name: "Rukayat Yahaya", executive_portfolio: "FINANCIAL_SECRETARY", status: "ACTIVE", contribution_tier: "STANDARD", admission_date: "2026-09-26", share_units: 5, share_equity_paid: 5000, savings_balance: 0, welfare_pool: 0 },
  { id: 5, member_code: "WMC-2026-005", full_name: "Evelyn Omokosi", executive_portfolio: "TREASURER", status: "ACTIVE", contribution_tier: "STANDARD", admission_date: "2026-09-26", share_units: 5, share_equity_paid: 5000, savings_balance: 0, welfare_pool: 0 },
  { id: 6, member_code: "WMC-2026-006", full_name: "Yusuf Adebowale", executive_portfolio: "TECHNOLOGY_SYSTEMS_LEAD", status: "ACTIVE", contribution_tier: "STANDARD", admission_date: "2026-09-26", share_units: 5, share_equity_paid: 5000, savings_balance: 0, welfare_pool: 0 },
  { id: 7, member_code: "WMC-2026-007", full_name: "Hammed Badmus", executive_portfolio: null, status: "ACTIVE", contribution_tier: "STANDARD", admission_date: "2026-09-26", share_units: 5, share_equity_paid: 5000, savings_balance: 0, welfare_pool: 0 },
  { id: 8, member_code: "WMC-2026-008", full_name: "Azeezat Adebowale", executive_portfolio: null, status: "ACTIVE", contribution_tier: "STANDARD", admission_date: "2026-09-26", share_units: 5, share_equity_paid: 5000, savings_balance: 0, welfare_pool: 0 }
];

// =============================================================================
// WMC SESSION INACTIVITY & AUTO-LOGOUT MONITOR (WMCInactivityManager)
// Enforces Lagos State Cooperative & Financial Data Protection Standards (NDPA 2023)
// Automatic sign-out after inactivity, with a 60-second interactive countdown.
// Multi-tab sync via Storage API prevents premature logouts or ghost sessions.
// =============================================================================

class WMCInactivityManager {
  constructor(options = {}) {
    this.options = Object.assign({
      timeoutMinutes: 15,          // 15 minutes of inactivity before force logout
      warningSeconds: 60,          // 60-second countdown warning modal
      checkIntervalMs: 1000,
      throttleStorageMs: 10000,
      storageKeyLastActive: "wmc_last_active_ts",
      storageKeyLogoutBroadcast: "wmc_logout_broadcast"
    }, options);

    this.timeoutMs = this.options.timeoutMinutes * 60 * 1000;
    this.warningMs = this.options.warningSeconds * 1000;
    this.timerId = null;
    this.lastActive = Date.now();
    this.lastStorageWrite = 0;
    this.isWarningVisible = false;
    this.isLoggingOut = false;
    this._eventsAttached = false;

    this.boundOnActivity = this.onActivity.bind(this);
    this.boundOnStorage = this.onStorage.bind(this);
    this.boundTick = this.tick.bind(this);

    this.initDOM();
  }

  initDOM() {
    if (typeof document === "undefined") return;
    if (document.getElementById("wmc-inactivity-modal")) return;

    const modal = document.createElement("div");
    modal.id = "wmc-inactivity-modal";
    modal.className = "fixed inset-0 z-[9999] hidden items-center justify-center bg-slate-950/75 backdrop-blur-xs p-4 transition-all duration-300 font-sans select-none";
    modal.setAttribute("role", "dialog");
    modal.setAttribute("aria-modal", "true");
    modal.setAttribute("aria-labelledby", "wmc-inactivity-title");

    modal.innerHTML = `
      <div class="relative w-full max-w-md transform overflow-hidden rounded-2xl bg-white shadow-2xl border border-slate-100 transition-all p-6 text-center animate-in fade-in zoom-in duration-200">
        <!-- Security Badge Icon -->
        <div class="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-amber-50 text-amber-600 mb-4 ring-8 ring-amber-50/60 shadow-inner">
          <span class="text-3xl select-none">⏱️</span>
        </div>

        <h3 id="wmc-inactivity-title" class="text-lg font-black text-slate-900 tracking-tight">
          Session Inactivity Warning
        </h3>
        <p class="mt-2 text-xs text-slate-500 leading-relaxed px-2">
          For your account security and data protection (NDPA 2023), your Wealthbridge session is about to expire due to inactivity.
        </p>

        <!-- Countdown Visual -->
        <div class="my-5 py-4 px-6 rounded-xl bg-slate-50 border border-slate-200/80 flex flex-col items-center justify-center shadow-xs">
          <div class="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-1">Automatic Sign-Out In</div>
          <div id="wmc-inactivity-countdown" class="text-4xl font-black text-amber-600 tabular-nums tracking-tight font-mono py-1">
            00:60
          </div>
          <div class="text-[11px] text-slate-400 mt-1">Move your cursor, press any key, or click below to stay signed in.</div>
        </div>

        <!-- Action Buttons -->
        <div class="flex flex-col sm:flex-row gap-2.5 justify-center mt-2">
          <button type="button" id="wmc-btn-stay-signed-in" class="w-full sm:w-auto flex-1 inline-flex justify-center items-center px-5 py-2.5 rounded-xl bg-wmcNavy-900 hover:bg-wmcNavy-800 active:scale-98 text-white font-bold text-xs shadow-md shadow-wmcNavy-900/20 transition cursor-pointer">
            ✓ Stay Signed In
          </button>
          <button type="button" id="wmc-btn-logout-now" class="w-full sm:w-auto inline-flex justify-center items-center px-4 py-2.5 rounded-xl border border-slate-200 text-slate-600 hover:bg-rose-50 hover:text-rose-700 hover:border-rose-200 active:scale-98 font-semibold text-xs transition cursor-pointer">
            Sign Out Now
          </button>
        </div>
      </div>
    `;

    document.body.appendChild(modal);

    document.getElementById("wmc-btn-stay-signed-in")?.addEventListener("click", (e) => {
      e.stopPropagation();
      this.resetActivity(true);
    });

    document.getElementById("wmc-btn-logout-now")?.addEventListener("click", (e) => {
      e.stopPropagation();
      if (typeof handleLogout === "function") {
        handleLogout(true, "MANUAL");
      }
    });
  }

  setTimeoutMinutes(minutes) {
    const mins = Math.max(1, parseInt(minutes, 10) || 15);
    this.options.timeoutMinutes = mins;
    this.timeoutMs = mins * 60 * 1000;
  }

  start() {
    this.initDOM();
    this.lastActive = Date.now();
    try {
      localStorage.setItem(this.options.storageKeyLastActive, String(this.lastActive));
    } catch (_) {}

    this.attachEventListeners();
    if (this.timerId) clearInterval(this.timerId);
    this.timerId = setInterval(this.boundTick, this.options.checkIntervalMs);
  }

  stop() {
    if (this.timerId) {
      clearInterval(this.timerId);
      this.timerId = null;
    }
    this.hideWarning();
    this.detachEventListeners();
  }

  attachEventListeners() {
    if (this._eventsAttached) return;
    const events = ["mousedown", "keydown", "touchstart", "scroll", "click"];
    events.forEach(evt => {
      window.addEventListener(evt, this.boundOnActivity, { passive: true });
    });
    // Throttled mousemove
    window.addEventListener("mousemove", this.boundOnActivity, { passive: true });
    window.addEventListener("storage", this.boundOnStorage);
    this._eventsAttached = true;
  }

  detachEventListeners() {
    if (!this._eventsAttached) return;
    const events = ["mousedown", "keydown", "touchstart", "scroll", "click", "mousemove"];
    events.forEach(evt => {
      window.removeEventListener(evt, this.boundOnActivity);
    });
    window.removeEventListener("storage", this.boundOnStorage);
    this._eventsAttached = false;
  }

  onActivity(e) {
    if (this.isLoggingOut) return;

    // Throttle mousemove heavily to save CPU/battery
    if (e && e.type === "mousemove") {
      const now = Date.now();
      if (now - this.lastActive < 3000) return;
    }

    // If warning modal is showing, clicking anywhere or pressing any key extends session
    if (this.isWarningVisible) {
      if (e && e.target && e.target.id === "wmc-btn-logout-now") return;
      this.resetActivity(true);
      return;
    }

    this.resetActivity(false);
  }

  resetActivity(forceStorageUpdate = false) {
    const now = Date.now();
    this.lastActive = now;
    this.hideWarning();

    if (forceStorageUpdate || (now - this.lastStorageWrite > this.options.throttleStorageMs)) {
      this.lastStorageWrite = now;
      try {
        localStorage.setItem(this.options.storageKeyLastActive, String(now));
      } catch (_) {}
    }
  }

  onStorage(e) {
    if (!e) return;
    if (e.key === this.options.storageKeyLastActive && e.newValue) {
      const remoteActive = parseInt(e.newValue, 10);
      if (!isNaN(remoteActive) && remoteActive > this.lastActive) {
        this.lastActive = remoteActive;
        this.hideWarning();
      }
    } else if (e.key === this.options.storageKeyLogoutBroadcast && e.newValue) {
      if (typeof currentUser !== "undefined" && currentUser) {
        if (typeof handleLogout === "function") {
          try {
            const data = JSON.parse(e.newValue);
            handleLogout(false, data.reason || "MANUAL");
          } catch (_) {
            handleLogout(false, "MANUAL");
          }
        }
      }
    }
  }

  tick() {
    if (typeof currentUser === "undefined" || !currentUser) {
      this.hideWarning();
      return;
    }

    const now = Date.now();
    const elapsed = now - this.lastActive;
    const remainingMs = this.timeoutMs - elapsed;

    if (remainingMs <= 0) {
      this.triggerInactivityLogout();
      return;
    }

    if (remainingMs <= this.warningMs) {
      const remainingSecs = Math.max(1, Math.ceil(remainingMs / 1000));
      this.showWarning(remainingSecs);
    } else {
      if (this.isWarningVisible) {
        this.hideWarning();
      }
    }
  }

  showWarning(seconds) {
    const modal = document.getElementById("wmc-inactivity-modal");
    if (!modal) {
      this.initDOM();
      return;
    }

    const countEl = document.getElementById("wmc-inactivity-countdown");
    if (countEl) {
      const mm = String(Math.floor(seconds / 60)).padStart(2, "0");
      const ss = String(seconds % 60).padStart(2, "0");
      countEl.textContent = `${mm}:${ss}`;
    }

    if (!this.isWarningVisible) {
      modal.classList.remove("hidden");
      modal.classList.add("flex");
      this.isWarningVisible = true;
    }
  }

  hideWarning() {
    const modal = document.getElementById("wmc-inactivity-modal");
    if (modal && this.isWarningVisible) {
      modal.classList.add("hidden");
      modal.classList.remove("flex");
    }
    this.isWarningVisible = false;
  }

  triggerInactivityLogout() {
    if (this.isLoggingOut) return;
    this.isLoggingOut = true;
    this.hideWarning();
    this.stop();

    console.warn("WMC Security Notice: User inactive for", this.options.timeoutMinutes, "minutes. Forcing logout.");

    try {
      localStorage.setItem(this.options.storageKeyLogoutBroadcast, JSON.stringify({
        reason: "INACTIVITY",
        timestamp: Date.now()
      }));
    } catch (_) {}

    if (typeof handleLogout === "function") {
      handleLogout(false, "INACTIVITY");
    }
    this.isLoggingOut = false;
  }
}

window.WMCInactivityManager = WMCInactivityManager;
window.wmcInactivityManager = new WMCInactivityManager({ timeoutMinutes: 15 });

// =============================================================================
// GLOBAL TOAST NOTIFICATION UTILITY (showToast)
// Provides unified, elegant visual feedback across all portal desks & modules
// =============================================================================
function showToast(message, type = 'info', duration = 4000) {
  if (typeof document === 'undefined') return;

  let container = document.getElementById('wmc-toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'wmc-toast-container';
    container.className = 'fixed top-5 right-5 z-[99999] flex flex-col gap-2 max-w-sm w-full pointer-events-none transition-all duration-300';
    document.body.appendChild(container);
  }

  const toast = document.createElement('div');
  const typeStyles = {
    success: 'bg-emerald-900/90 text-emerald-100 border-emerald-500 shadow-emerald-950/40',
    error: 'bg-rose-900/90 text-rose-100 border-rose-500 shadow-rose-950/40',
    warning: 'bg-amber-900/90 text-amber-100 border-amber-500 shadow-amber-950/40',
    info: 'bg-slate-900/90 text-slate-100 border-cyan-500 shadow-slate-950/40'
  };

  const icons = {
    success: '<svg class="w-5 h-5 text-emerald-400 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/></svg>',
    error: '<svg class="w-5 h-5 text-rose-400 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg>',
    warning: '<svg class="w-5 h-5 text-amber-400 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/></svg>',
    info: '<svg class="w-5 h-5 text-cyan-400 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>'
  };

  const styleClass = typeStyles[type] || typeStyles.info;
  const icon = icons[type] || icons.info;

  toast.className = `pointer-events-auto flex items-start gap-3 p-3.5 rounded-xl border backdrop-blur-md shadow-lg transition-all duration-300 transform translate-y-[-10px] opacity-0 text-xs sm:text-sm font-medium ${styleClass}`;
  toast.innerHTML = `
    ${icon}
    <div class="flex-1 leading-snug break-words">${message}</div>
    <button type="button" class="text-white/60 hover:text-white shrink-0 ml-1 leading-none text-base font-bold" onclick="this.parentElement.remove()">&times;</button>
  `;

  container.appendChild(toast);

  requestAnimationFrame(() => {
    toast.classList.remove('translate-y-[-10px]', 'opacity-0');
  });

  setTimeout(() => {
    toast.classList.add('opacity-0', 'translate-x-4');
    setTimeout(() => {
      if (toast.parentElement) toast.remove();
    }, 300);
  }, duration);
}
window.showToast = showToast;

let currentUser = null;
let cachedMembers = [];
let cachedStatement = null;
let cachedBanks = [];
let banksLoaded = false;

// =============================================================================
// ADAPTIVE VIEW MODE ENGINE (Mobile-Lite vs Desktop Pro Mode)
// =============================================================================
const WBMF_VIEW_KEY = "wbmf_view_mode"; // 'auto' | 'lite' | 'full'
const MOBILE_BREAKPOINT = 768;

function getEffectiveViewMode() {
  const pref = localStorage.getItem(WBMF_VIEW_KEY) || "auto";
  if (pref === "lite") return "lite";
  if (pref === "full") return "full";
  return window.innerWidth < MOBILE_BREAKPOINT ? "lite" : "full";
}

function applyViewMode(mode) {
  document.body.setAttribute("data-view-mode", mode);
  
  const bottomNav = document.getElementById("mobile-bottom-nav");
  const sidebar = document.getElementById("app-sidebar");
  const workspaceMain = document.getElementById("workspace-main");
  
  if (mode === "lite") {
    if (bottomNav) bottomNav.classList.remove("hidden");
    if (sidebar) {
      sidebar.classList.add("-translate-x-full");
      sidebar.classList.remove("translate-x-0");
    }
    if (workspaceMain) workspaceMain.classList.add("pb-24");
  } else {
    if (bottomNav) bottomNav.classList.add("hidden");
    if (workspaceMain) workspaceMain.classList.remove("pb-24");
  }
  updateViewToggleButton(mode);
}

function initAdaptiveViewMode() {
  const mode = getEffectiveViewMode();
  applyViewMode(mode);
  
  if (!window._wbmfResizeListenerAttached) {
    window.addEventListener("resize", () => {
      const pref = localStorage.getItem(WBMF_VIEW_KEY) || "auto";
      if (pref === "auto") {
        applyViewMode(getEffectiveViewMode());
      }
    });
    window._wbmfResizeListenerAttached = true;
  }
}

function toggleViewMode() {
  const current = getEffectiveViewMode();
  const nextMode = current === "lite" ? "full" : "lite";
  localStorage.setItem(WBMF_VIEW_KEY, nextMode);
  applyViewMode(nextMode);
}

function updateViewToggleButton(mode) {
  const btn = document.getElementById("btn-toggle-view-mode");
  const btnIcon = document.getElementById("btn-toggle-view-mode-icon");
  const btnLabel = document.getElementById("btn-toggle-view-mode-label");
  const drawerBtn = document.getElementById("drawer-toggle-view-mode");
  const ddTitle = document.getElementById("topbar-dd-view-mode-title");
  const ddDesc = document.getElementById("topbar-dd-view-mode-desc");
  
  const targetLabel = mode === "lite" ? "Desktop Pro" : "Lite View";
  const targetIcon = mode === "lite" ? "🖥️" : "⚡";
  
  if (btnIcon) btnIcon.textContent = targetIcon;
  if (btnLabel) btnLabel.textContent = targetLabel;
  if (btn) btn.title = `Switch to ${targetLabel}`;
  if (drawerBtn) drawerBtn.textContent = `${targetIcon} ${targetLabel}`;
  if (ddTitle) ddTitle.textContent = `Switch to ${targetLabel}`;
  if (ddDesc) ddDesc.textContent = mode === "lite" ? "Expand to Full Desktop Layout" : "Switch to Compact Mobile View";
}

function openMobileDrawer() {
  const drawer = document.getElementById("mobile-drawer");
  const backdrop = document.getElementById("mobile-drawer-backdrop");
  if (drawer) drawer.classList.add("drawer-open");
  if (backdrop) backdrop.classList.remove("hidden");
  
  const execSection = document.getElementById("mobile-drawer-exec-section");
  if (execSection) {
    if (currentUser && (currentUser.is_executive || currentUser.is_admin_only)) {
      execSection.classList.remove("hidden");
    } else {
      execSection.classList.add("hidden");
    }
  }
  
  const nameEl = document.getElementById("mobile-drawer-member-name");
  if (nameEl && currentUser) {
    nameEl.textContent = `${currentUser.full_name || 'Member'} (${currentUser.member_code || ''})`;
  }
}

function closeMobileDrawer() {
  const drawer = document.getElementById("mobile-drawer");
  const backdrop = document.getElementById("mobile-drawer-backdrop");
  if (drawer) drawer.classList.remove("drawer-open");
  if (backdrop) backdrop.classList.add("hidden");
}

function updateMobileBottomNavHighlight(page) {
  ["home", "dues", "health", "menu"].forEach(id => {
    const btn = document.getElementById(`mobile-nav-${id}`);
    if (btn) btn.classList.remove("active");
  });
  const map = { dashboard: "home", dues: "dues", health: "health" };
  const activeId = map[page];
  if (activeId) {
    const btn = document.getElementById(`mobile-nav-${activeId}`);
    if (btn) btn.classList.add("active");
  }
}

window.getEffectiveViewMode = getEffectiveViewMode;
window.applyViewMode = applyViewMode;
window.initAdaptiveViewMode = initAdaptiveViewMode;
window.toggleViewMode = toggleViewMode;
window.updateViewToggleButton = updateViewToggleButton;
window.openMobileDrawer = openMobileDrawer;
window.closeMobileDrawer = closeMobileDrawer;
window.updateMobileBottomNavHighlight = updateMobileBottomNavHighlight;

// -----------------------------------------------------------------------------
// INITIALIZATION
// -----------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  initAdaptiveViewMode();
  updateCalculator();
  setupContributionSplitPreview();
  restoreSavedSession();
  fetchAllMembers();
  initMarketplaceHotkey();
  window.addEventListener("hashchange", handleRoute);
  if (window.location.hash && window.location.hash !== "#/landing") {
    history.replaceState(null, "", "#/landing");
  }
  handleRoute();
});

// -----------------------------------------------------------------------------
// 1. SESSION MANAGEMENT & AUTHENTICATION STATE
// -----------------------------------------------------------------------------
function restoreSavedSession() {
  const saved = localStorage.getItem("wmc_user");
  if (saved) {
    try {
      currentUser = JSON.parse(saved);
      if (window.wmcInactivityManager) {
        window.wmcInactivityManager.start();
      }
      updateAuthNavUI();
      loadAuthenticatedMember();
      setTimeout(updateSwitcherButton, 300);
      if (currentUser.is_executive) {
        loadExecutiveData();
      }
      if (currentUser.must_change_password) {
        setTimeout(() => {
          openChangePasswordModal(true);
        }, 500);
      }
    } catch (e) {
      console.warn("Failed to parse saved session:", e);
      localStorage.removeItem("wmc_user");
      currentUser = null;
      updateAuthNavUI();
    }
  } else {
    currentUser = null;
    updateAuthNavUI();
  }
}

function updateAuthNavUI() {
  const guestBox = document.getElementById("nav-guest-actions");
  const authBox = document.getElementById("nav-auth-actions");
  const avatar = document.getElementById("nav-user-avatar");
  const userName = document.getElementById("nav-user-name");
  const roleBadge = document.getElementById("nav-user-role-badge");
  const portalToggleLabel = document.getElementById("portal-toggle-label");

  if (!currentUser) {
    if (guestBox) guestBox.classList.remove("hidden");
    if (authBox) authBox.classList.add("hidden");
    if (portalToggleLabel) portalToggleLabel.textContent = "Member Portal";
    return;
  }

  // Logged-in State
  if (guestBox) guestBox.classList.add("hidden");
  if (authBox) authBox.classList.remove("hidden");

  // Initials
  const names = (currentUser.full_name || "Member").split(" ");
  const initials = names.length > 1 ? (names[0][0] + names[1][0]).toUpperCase() : names[0].substring(0, 2).toUpperCase();
  if (avatar) avatar.textContent = initials;

  if (userName) userName.textContent = currentUser.full_name;
  if (roleBadge) {
    if (currentUser.is_admin_only) {
      roleBadge.textContent = "SUPER ADMIN (DEV)";
      roleBadge.className = "inline-block text-[9px] font-black uppercase tracking-wider text-amber-300 bg-slate-900 border border-amber-500/50 px-2 py-0.5 rounded";
    } else if (currentUser.primary_role === "PRESIDENT" || currentUser.primary_role === "SUPER_ADMIN") {
      roleBadge.textContent = currentUser.primary_role.replace(/_/g, " ");
      roleBadge.className = "inline-block text-[9px] font-black uppercase tracking-wider text-amber-800 bg-amber-200 px-1.5 py-0.5 rounded";
    } else if (currentUser.is_executive) {
      roleBadge.textContent = currentUser.primary_role.replace(/_/g, " ");
      roleBadge.className = "inline-block text-[9px] font-black uppercase tracking-wider text-blue-800 bg-blue-100 px-1.5 py-0.5 rounded";
    } else {
      roleBadge.textContent = currentUser.primary_role.replace(/_/g, " ");
      roleBadge.className = "inline-block text-[9px] font-black uppercase tracking-wider text-emerald-800 bg-emerald-100 px-1.5 py-0.5 rounded";
    }
  }

  if (portalToggleLabel) {
    portalToggleLabel.textContent = currentUser.is_admin_only ? "Developer Console" : currentUser.member_code;
  }

  // Update Left Vertical Sidebar & Topbar User Elements
  const sideUserName = document.getElementById("sidebar-user-name");
  const sideAvatarInitials = document.getElementById("sidebar-avatar-initials");
  const sideRoleBadge = document.getElementById("sidebar-user-role-badge");
  const topbarUserAvatar = document.getElementById("topbar-user-avatar");
  const topbarUserName = document.getElementById("topbar-user-name");
  const topbarUserCode = document.getElementById("topbar-user-code");
  const topbarKycText = document.getElementById("topbar-kyc-text");
  const sidebarKycBadge = document.getElementById("sidebar-kyc-badge");
  const sidebarExecSection = document.getElementById("sidebar-exec-section");
  const kycPct = currentUser.kyc_completion_percent || 0;

  if (sideUserName) sideUserName.textContent = currentUser.full_name || "Member";
  if (sideAvatarInitials) sideAvatarInitials.textContent = initials;
  if (topbarUserAvatar) topbarUserAvatar.textContent = initials;
  if (topbarUserName) topbarUserName.textContent = currentUser.full_name || "Member";
  if (topbarUserCode) topbarUserCode.textContent = currentUser.member_code || "WMC-MEMBER";
  if (topbarKycText) topbarKycText.textContent = `KYC: ${kycPct}%`;
  if (sidebarKycBadge) sidebarKycBadge.textContent = `${kycPct}%`;

  if (sideRoleBadge) {
    if (currentUser.is_admin_only) {
      sideRoleBadge.textContent = "SUPER ADMIN (DEV)";
      sideRoleBadge.className = "inline-block text-[9px] font-black uppercase tracking-wider text-amber-300 bg-slate-900 px-1.5 py-0.2 rounded border border-amber-500/40";
    } else {
      sideRoleBadge.textContent = (currentUser.primary_role || "MEMBER").replace(/_/g, " ");
      sideRoleBadge.className = "inline-block text-[9px] font-black uppercase tracking-wider text-amber-300 bg-amber-500/20 px-1.5 py-0.2 rounded";
    }
  }

  // Separate Executive Console Navigation vs Member Navigation
  const memberNav = document.getElementById("sidebar-member-nav");
  const execNav = document.getElementById("sidebar-executive-nav");
  const mobileMemberNav = document.getElementById("mobile-member-nav");
  const mobileExecNav = document.getElementById("mobile-executive-nav");
  const isExecutiveUser = Boolean(currentUser && (currentUser.is_admin_only || currentUser.is_executive));

  if (isExecutiveUser) {
    if (memberNav) memberNav.classList.add("hidden");
    if (execNav) execNav.classList.remove("hidden");
    if (mobileMemberNav) mobileMemberNav.classList.add("hidden");
    if (mobileExecNav) mobileExecNav.classList.remove("hidden");

    // Filter executive desks according to user's authorized desks
    const pRole = currentUser.primary_role || "SUPER_ADMIN";
    const authorizedDesks = currentUser.authorized_desks || (ROLE_DESK_ENTITLEMENTS && ROLE_DESK_ENTITLEMENTS[pRole]) || ["governance"];
    ["members", "treasury", "credit", "accounting", "governance"].forEach(deskKey => {
      const isAllowed = authorizedDesks.includes(deskKey) || pRole === "SUPER_ADMIN" || (currentUser.roles && currentUser.roles.includes("SUPER_ADMIN"));
      // Sidebar button
      const sideBtn = document.getElementById(`sidebar-exec-desk-${deskKey}`);
      if (sideBtn) {
        if (isAllowed) sideBtn.classList.remove("hidden");
        else sideBtn.classList.add("hidden");
      }
      // Parent tabs button in Executive view
      const tabBtn = document.getElementById(`tab-btn-exec-${deskKey}`);
      if (tabBtn) {
        if (isAllowed) tabBtn.classList.remove("hidden");
        else tabBtn.classList.add("hidden");
      }
      // Mobile drawer button
      const mobBtn = document.getElementById(`mobile-exec-desk-${deskKey}`);
      if (mobBtn) {
        if (isAllowed) mobBtn.classList.remove("hidden");
        else mobBtn.classList.add("hidden");
      }
    });
  } else {
    if (memberNav) memberNav.classList.remove("hidden");
    if (execNav) execNav.classList.add("hidden");
    if (mobileMemberNav) mobileMemberNav.classList.remove("hidden");
    if (mobileExecNav) mobileExecNav.classList.add("hidden");

    // RBAC ISOLATION: explicitly hide the executive console switcher button for plain members
    const execSwitcherBtn = document.getElementById("btn-view-executive");
    if (execSwitcherBtn) execSwitcherBtn.classList.add("hidden");
  }

  // Topbar Dashboard Electronic ID Button: Active only after Secretariat approval
  const dashIdBtn = document.getElementById("btn-dashboard-view-id");
  const isIdApproved = ["ACTIVE", "SYSTEM_ADMINISTRATOR"].includes(currentUser.membership_status) || currentUser.is_executive;
  if (dashIdBtn) {
    if (isIdApproved) {
      dashIdBtn.classList.remove("opacity-50");
      dashIdBtn.title = "View Official Electronic ID Card";
      dashIdBtn.innerHTML = `<span>🪪</span><span>Digital ID</span>`;
    } else {
      dashIdBtn.classList.add("opacity-50");
      dashIdBtn.title = "ID Card Locked (Awaiting Secretariat Approval)";
      dashIdBtn.innerHTML = `<span>🔒</span><span>Digital ID</span>`;
    }
  }

  // Populate Navbar Dropdown & Topbar Dropdown User Details
  const ddAvatar = document.getElementById("dd-user-avatar");
  const ddName = document.getElementById("dd-user-name");
  const ddCode = document.getElementById("dd-user-code");
  const ddRole = document.getElementById("dd-user-role");
  const ddEmail = document.getElementById("dd-user-email");
  const ddKyc = document.getElementById("dd-user-kyc");
  const ddPortalTitle = document.getElementById("dd-portal-toggle-title");
  const ddPortalDesc = document.getElementById("dd-portal-toggle-desc");

  const topbarDdAvatar = document.getElementById("topbar-dd-user-avatar");
  const topbarDdName = document.getElementById("topbar-dd-user-name");
  const topbarDdCode = document.getElementById("topbar-dd-user-code");
  const topbarDdRole = document.getElementById("topbar-dd-user-role");
  const topbarDdPortalTitle = document.getElementById("topbar-dd-portal-toggle-title");
  const profileSecBadge = document.getElementById("profile-security-badge");

  if (ddAvatar) ddAvatar.textContent = initials;
  if (ddName) ddName.textContent = currentUser.full_name || "Member";
  if (ddCode) ddCode.textContent = currentUser.member_code || "WMC-MEMBER";
  if (ddRole) ddRole.textContent = (currentUser.primary_role || "MEMBER").replace(/_/g, " ");
  if (ddEmail) ddEmail.textContent = currentUser.email || "No email";
  if (ddKyc) ddKyc.textContent = `KYC ${kycPct}%`;
  if (ddPortalTitle) ddPortalTitle.textContent = currentUser.is_executive ? "Executive Desk" : "Member Portal";
  if (ddPortalDesc) ddPortalDesc.textContent = currentUser.is_executive ? "Administrative control center" : "Member accounts & loans";

  if (topbarDdAvatar) topbarDdAvatar.textContent = initials;
  if (topbarDdName) topbarDdName.textContent = currentUser.full_name || "Member";
  if (topbarDdCode) topbarDdCode.textContent = currentUser.member_code || "WMC-MEMBER";
  if (topbarDdRole) topbarDdRole.textContent = (currentUser.primary_role || "MEMBER").replace(/_/g, " ");
  if (topbarDdPortalTitle) topbarDdPortalTitle.textContent = "Public Site";

  if (profileSecBadge) {
    if (currentUser.must_change_password) {
      profileSecBadge.textContent = "⚠️ Default Password (Action Required)";
      profileSecBadge.className = "px-2.5 py-0.5 rounded text-[10px] font-black bg-amber-100 text-amber-800 border border-amber-300";
    } else {
      profileSecBadge.textContent = "🛡️ Password Secured";
      profileSecBadge.className = "px-2.5 py-0.5 rounded text-[10px] font-black bg-emerald-100 text-emerald-800 border border-emerald-200";
    }
  }

  // Mobile Drawer Sync
  const drawerMemberName = document.getElementById("mobile-drawer-member-name");
  if (drawerMemberName) {
    drawerMemberName.textContent = currentUser ? `${currentUser.full_name || 'Member'} (${currentUser.member_code || ''})` : "WMC Member";
  }
  const drawerExecSec = document.getElementById("mobile-drawer-exec-section");
  if (drawerExecSec) {
    if (currentUser && (currentUser.is_executive || currentUser.is_admin_only)) {
      drawerExecSec.classList.remove("hidden");
    } else {
      drawerExecSec.classList.add("hidden");
    }
  }
}

// -----------------------------------------------------------------------------
// 2. AUTHENTICATION & LOGIN WORKFLOW
// -----------------------------------------------------------------------------
function openLoginModal() {
  const modal = document.getElementById("modal-login");
  if (modal) {
    modal.classList.remove("hidden");
    modal.style.display = "flex";
  }
  if (typeof hideLoginAlert === "function") hideLoginAlert();
}

function closeLoginModal() {
  const modal = document.getElementById("modal-login");
  if (modal) {
    modal.classList.add("hidden");
    modal.style.display = "none";
  }
}

function togglePasswordVisibility(inputId) {
  const input = document.getElementById(inputId);
  if (!input) return;
  input.type = input.type === "password" ? "text" : "password";
}

function showLoginAlert(msg, type = "error") {
  const box = document.getElementById("login-alert") || document.getElementById("login-alert-box");
  if (!box) {
    alert(msg);
    return;
  }
  box.classList.remove("hidden", "bg-red-50", "text-red-800", "border-red-200", "bg-emerald-50", "text-emerald-800");
  if (type === "error") {
    box.className = "p-3.5 rounded-xl text-xs mb-4 bg-red-50 text-red-800 border border-red-200 font-semibold shadow-sm block";
  } else {
    box.className = "p-3.5 rounded-xl text-xs mb-4 bg-emerald-50 text-emerald-800 border border-emerald-200 font-semibold shadow-sm block";
  }
  box.textContent = msg;
}

function hideLoginAlert() {
  const box = document.getElementById("login-alert") || document.getElementById("login-alert-box");
  if (box) {
    box.classList.add("hidden");
    box.classList.remove("block");
  }
}

async function handleLoginSubmit(e) {
  if (e && e.preventDefault) e.preventDefault();

  const idInput = document.getElementById("login-identifier");
  const passInput = document.getElementById("login-password");
  const submitBtn = document.getElementById("btn-login-submit");

  const identifier = idInput ? idInput.value.trim() : "";
  const password = passInput ? passInput.value.trim() : "";

  if (!identifier || !password) {
    showLoginAlert("Please provide both account identifier and password.", "error");
    return;
  }

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = "Verifying Credentials...";
  }

  try {
    const res = await fetch(`${API_BASE_URL}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ identifier, password })
    });

    const data = await res.json();

    if (!res.ok) {
      const loginErr = formatApiErrorMessage(data.detail, "Authentication failed. Please verify credentials.");
      showLoginAlert(`⚠️ ${loginErr}`, "error");
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = "Sign In to Portal →";
      }
      return;
    }

    // Firebase Email Verification Gate (when Firestore user has email_verified === false)
    const verifyBox = document.getElementById("login-verify-email-box");
    const verifyText = document.getElementById("login-verify-email-text");
    if (verifyBox) verifyBox.classList.add("hidden");

    const needsFirebaseVerify = (
      data.user
      && !data.user.is_admin_only
      && data.user.email
      && data.user.email_verified === false
      && typeof window.firebase !== "undefined"
      && firebase.apps && firebase.apps.length > 0
    );

    if (needsFirebaseVerify) {
      try {
        let fbCred = null;
        try {
          fbCred = await firebase.auth().signInWithEmailAndPassword(data.user.email, password);
        } catch (fbErr) {
          if (fbErr && (fbErr.code === "auth/user-not-found" || fbErr.code === "auth/invalid-credential")) {
            try {
              fbCred = await firebase.auth().createUserWithEmailAndPassword(data.user.email, password);
            } catch (_) {
              fbCred = null;
            }
          }
        }
        if (fbCred && fbCred.user) {
          await fbCred.user.reload();
          if (!fbCred.user.emailVerified) {
            try { await fbCred.user.sendEmailVerification(); } catch (_) {}
            window._pendingFirebaseLogin = { data, password };
            if (verifyText) {
              verifyText.innerHTML = `A verification link has been sent to <strong>${escapeHTML(data.user.email)}</strong>. Please open your inbox (or spam folder), click the link, then click <strong>I've Verified — Continue</strong>.`;
            }
            if (verifyBox) verifyBox.classList.remove("hidden");
            showLoginAlert("📧 Please verify your email address to activate your portal session.", "info");
            if (submitBtn) {
              submitBtn.disabled = false;
              submitBtn.textContent = "Sign In to Portal →";
            }
            return;
          }
          const idToken = await fbCred.user.getIdToken(true);
          await fetch(`${API_BASE_URL}/auth/firebase-verify`, {
            method: "POST",
            headers: { "Content-Type": "application/json", "Authorization": `Bearer ${data.token}` },
            body: JSON.stringify({ id_token: idToken })
          });
          data.user.email_verified = true;
        }
      } catch (fbGateErr) {
        console.warn("Firebase verification gate notice:", fbGateErr);
      }
    }

    // Success!
    currentUser = data.user;
    localStorage.setItem("wmc_user", JSON.stringify(currentUser));
    localStorage.setItem("wmc_token", data.token);
    if (window.WealthbridgeLocalDB) {
      window.WealthbridgeLocalDB.saveMemberProfile(currentUser).catch(() => {});
    }
    if (window.wmcInactivityManager) {
      window.wmcInactivityManager.start();
    }

    showLoginAlert(`✅ Welcome back, ${currentUser.full_name}! Redirecting to portal...`, "success");

    setTimeout(() => {
      closeLoginModal();
      updateAuthNavUI();
      updateSwitcherButton();

      const isExec = Boolean(currentUser && (currentUser.is_admin_only || currentUser.is_executive));
      if (isExec) {
        window.location.hash = "#/executive";
        loadExecutiveData();
        const pRole = currentUser.primary_role || "SUPER_ADMIN";
        const authDesks = currentUser.authorized_desks || (ROLE_DESK_ENTITLEMENTS && ROLE_DESK_ENTITLEMENTS[pRole]) || ["governance"];
        if (authDesks && authDesks.length > 0) {
          switchExecutiveDesk(authDesks[0]);
        }
      } else {
        window.location.hash = "#/dashboard";
        showMemberPortal();
        loadAuthenticatedMember();
      }

      if (data.login_prompts && data.login_prompts.length > 0) {
        renderLoginPrompts(data.login_prompts);
      }
      if (currentUser.must_change_password) {
        setTimeout(() => {
          openChangePasswordModal(true);
        }, 500);
      }
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = "Sign In to Portal →";
      }
    }, 700);

  } catch (err) {
    console.error("Login fetch error:", err);
    showLoginAlert("⚠️ Cooperative servers are temporarily unreachable. Please check your internet connection and try again in a few moments, or contact the Secretariat (wealthbridge.coopsociety@gmail.com).", "error");
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Sign In to Portal →";
    }
  }
}

function quickLoginAs(memberCode, password = "Wealthbridge@2026") {
  const idInput = document.getElementById("login-identifier");
  const passInput = document.getElementById("login-password");
  if (idInput) idInput.value = memberCode;
  if (passInput) passInput.value = password;
  handleLoginSubmit(new Event("submit"));
}

async function resendFirebaseVerificationEmail() {
  const btn = document.getElementById("btn-resend-fb-verify");
  if (btn) { btn.disabled = true; btn.textContent = "Sending..."; }
  try {
    const user = (typeof window.firebase !== "undefined" && firebase.apps && firebase.apps.length) ? firebase.auth().currentUser : null;
    if (!user) {
      alert("Please click Sign In first so we can locate your account and resend the verification email.");
      return;
    }
    await user.sendEmailVerification();
    showLoginAlert(`✅ Verification email resent to ${user.email}. Check your inbox and spam folder.`, "success");
  } catch (err) {
    showLoginAlert(`⚠️ Could not resend email: ${err && err.message ? err.message : "Please try again in a minute."}`, "error");
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Resend Verification Email"; }
  }
}
window.resendFirebaseVerificationEmail = resendFirebaseVerificationEmail;

async function retryFirebaseVerifiedLogin() {
  const pending = window._pendingFirebaseLogin;
  if (!pending || !pending.data) {
    handleLoginSubmit(new Event("submit"));
    return;
  }
  try {
    const fbUser = (typeof window.firebase !== "undefined" && firebase.apps && firebase.apps.length) ? firebase.auth().currentUser : null;
    if (fbUser) {
      await fbUser.reload();
      if (!fbUser.emailVerified) {
        showLoginAlert("⚠️ Your email is still not verified. Please click the link in your email first.", "error");
        return;
      }
      const idToken = await fbUser.getIdToken(true);
      await fetch(`${API_BASE_URL}/auth/firebase-verify`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Authorization": `Bearer ${pending.data.token}` },
        body: JSON.stringify({ id_token: idToken })
      });
    }
    window._pendingFirebaseLogin = null;
    const verifyBox = document.getElementById("login-verify-email-box");
    if (verifyBox) verifyBox.classList.add("hidden");
    handleLoginSubmit(new Event("submit"));
  } catch (err) {
    showLoginAlert("⚠️ Could not confirm verification yet. Please try Sign In again.", "error");
  }
}
window.retryFirebaseVerifiedLogin = retryFirebaseVerifiedLogin;

async function handleLogout(isManual = true, reason = "MANUAL") {
  if (window.wmcInactivityManager) {
    window.wmcInactivityManager.stop();
  }

  // Best-effort asynchronous backend session termination
  try {
    const token = localStorage.getItem("wmc_token") || localStorage.getItem("token");
    if (token) {
      fetch(`${API_BASE_URL}/auth/logout`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`
        },
        body: JSON.stringify({ reason: reason })
      }).catch(() => {});
    }
  } catch (_) {}

  // Broadcast logout event to synchronize other browser tabs
  try {
    localStorage.setItem("wmc_logout_broadcast", JSON.stringify({
      reason: reason,
      timestamp: Date.now()
    }));
  } catch (_) {}

  // Purge local credentials and session state
  localStorage.removeItem("wmc_user");
  localStorage.removeItem("wmc_token");
  localStorage.removeItem("token");
  localStorage.removeItem("wbmf_session_token");
  localStorage.removeItem("wmc_last_active_ts");
  currentUser = null;

  // Clear sensitive cached data on manual/inactivity logout; preserve member-scoped
  // drafts on SESSION_EXPIRED so re-authentication can resume syncing safely.
  if (window.WealthbridgeLocalDB) {
    if (reason === "SESSION_EXPIRED") {
      window.WealthbridgeLocalDB.clearAllSensitiveData({ keepDrafts: true }).catch(() => {});
    } else {
      window.WealthbridgeLocalDB.clearAllSensitiveData({ keepDrafts: false }).catch(() => {});
    }
  }

  updateAuthNavUI();
  navigateTo("landing");
  showPublicLanding();

  if (isManual) {
    alert("You have been signed out successfully.");
  } else if (reason === "INACTIVITY") {
    setTimeout(() => {
      openLoginModal();
      showLoginAlert("🔒 Security Notice: For your cooperative data protection, you have been automatically signed out due to 15 minutes of inactivity. Please sign in again.", "error");
    }, 250);
  } else if (reason === "SESSION_EXPIRED") {
    setTimeout(() => {
      openLoginModal();
      showLoginAlert("⚠️ Session Expired: Your session has ended. Please sign in again to continue.", "error");
    }, 250);
  }
}
window.handleLogout = handleLogout;

// -----------------------------------------------------------------------------
// 3. CLIENT-SIDE ROUTER & WORKSPACE PAGINATION
// -----------------------------------------------------------------------------
const VALID_ROUTES = ["landing", "dashboard", "dues", "targets", "loans", "health", "profile", "executive", "marketplace"];

function getHashRoute() {
  const hash = window.location.hash || "#/landing";
  const clean = hash.replace(/^#\/?/, "").split("?")[0].trim().toLowerCase();
  return VALID_ROUTES.includes(clean) ? clean : "landing";
}

function navigateTo(route) {
  const clean = String(route).replace(/^#\/?/, "").split("?")[0].trim().toLowerCase();
  window.location.hash = `#/${clean}`;
}
window.navigateTo = navigateTo;

function handleRoute() {
  const route = getHashRoute();

  // Route Guards
  if (route !== "landing") {
    if (!currentUser) {
      window.location.hash = "#/landing";
      openLoginModal();
      return;
    }
    if ((currentUser.is_admin_only || currentUser.is_executive) && ["dashboard", "dues", "targets", "loans", "health"].includes(route)) {
      window.location.hash = "#/executive";
      return;
    }
    // Gating for unconfirmed registration fee
    if (!currentUser.is_admin_only && !currentUser.registration_fee_paid && ["dashboard", "dues", "targets", "loans", "health"].includes(route)) {
      alert(`⚠️ Onboarding Pending: Your entrance & passbook fee is pending confirmation. Complete your KYC on the Profile page.`);
      window.location.hash = "#/profile";
      return;
    }
    if (route === "executive" && (!currentUser.is_executive && !currentUser.is_admin_only)) {
      alert("Access Denied: Executive governance clearance required.");
      window.location.hash = "#/dashboard";
      return;
    }
  }

  // View Switching (Public Landing vs Authenticated App Workspace)
  const publicLanding = document.getElementById("public-landing-view");
  const appWorkspace = document.getElementById("app-workspace-view");
  const publicHeader = document.getElementById("public-header");
  const publicFooter = document.getElementById("public-footer");
  const landingAuthBanner = document.getElementById("landing-authenticated-banner");

  if (route === "landing") {
    if (publicLanding) publicLanding.classList.remove("hidden");
    if (appWorkspace) appWorkspace.classList.add("hidden");
    if (publicHeader) publicHeader.classList.remove("hidden");
    if (publicFooter) publicFooter.classList.remove("hidden");

    if (currentUser && landingAuthBanner) {
      landingAuthBanner.classList.remove("hidden");
      const nameEl = document.getElementById("landing-banner-name");
      if (nameEl) nameEl.textContent = currentUser.full_name;
    } else if (landingAuthBanner) {
      landingAuthBanner.classList.add("hidden");
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
    return;
  }

  // Authenticated Workspace Views
  if (publicLanding) publicLanding.classList.add("hidden");
  if (appWorkspace) appWorkspace.classList.remove("hidden");
  if (publicHeader) publicHeader.classList.add("hidden");
  if (publicFooter) publicFooter.classList.add("hidden");

  // Toggle page views
  const pages = ["dashboard", "dues", "targets", "loans", "marketplace", "health", "profile", "executive"];
  pages.forEach(p => {
    const el = document.getElementById(`page-${p}`);
    if (el) {
      if (p === route) {
        el.classList.remove("hidden");
        el.removeAttribute("hidden");
      } else {
        el.classList.add("hidden");
        el.setAttribute("hidden", "");
      }
    }
  });

  // Update Breadcrumb & Header Title
  updateAppHeaderTitle(route);

  // Update Active Link Styling in Sidebar
  updateSidebarActive(route);

  // Close Mobile Drawer
  toggleMobileSidebar(false);
  closeMobileDrawer();
  updateMobileBottomNavHighlight(route);

  // Hydrate Data for Target Page
  if (route === "dashboard") {
    loadAuthenticatedMember();
    renderDashboardShortcuts();
    loadMemberCurrentPaymentAdvice();
  loadCooperativeBankAccounts();
  loadMemberUnifiedLedger();
    loadMemberDedicatedAccount(currentUser ? currentUser.id : null);
    loadMemberTargetSavings();
    loadMemberAdministrativeLedgers();
    refreshTransactions();
  } else if (route === "dues") {
    loadMemberCurrentPaymentAdvice();
    loadMemberDedicatedAccount(currentUser ? currentUser.id : null);
    loadCooperativeBankAccounts();
    loadMemberUnifiedLedger();
  } else if (route === "targets") {
    loadMemberTargetSavings();
  } else if (route === "loans") {
    loadLoansPageData();
  } else if (route === "health") {
    loadMemberFinancialHealth();
  } else if (route === "marketplace") {
    loadMarketplaceLanding();
    switchMarketplaceTab(_mpActiveTab || "browse");
  } else if (route === "profile") {
    populateProfilePageData();
    loadMemberDividendSection();
  } else if (route === "executive") {
    loadExecutiveData();
    const pRole = currentUser.primary_role || "SUPER_ADMIN";
    const authDesks = currentUser.authorized_desks || (ROLE_DESK_ENTITLEMENTS && ROLE_DESK_ENTITLEMENTS[pRole]) || ["governance"];
    const targetDesk = authDesks.includes(activeExecutiveDesk) ? activeExecutiveDesk : (authDesks[0] || "governance");
    switchExecutiveDesk(targetDesk);
  }

  window.scrollTo({ top: 0, behavior: "smooth" });
  setTimeout(() => { if (window.wmcInitAllTables) window.wmcInitAllTables(); }, 400);
}
window.handleRoute = handleRoute;

function updateAppHeaderTitle(route) {
  const breadcrumb = document.getElementById("app-page-breadcrumb");
  const title = document.getElementById("app-page-title");
  
  const map = {
    dashboard: { bc: "Member Workspace", title: "📊 Member Dashboard" },
    dues: { bc: "Billing & Payments", title: "💳 Dues & Payments" },
    targets: { bc: "Goal Vaults", title: "🎯 Target Savings" },
    loans: { bc: "Loans & Welfare", title: "🤝 0% Interest Loans & Welfare" },
    health: { bc: "Standing & Valuation", title: "🩺 Financial Health & Net Worth" },
    profile: { bc: "KYC & Identity", title: "👤 My Profile & Verification" },
    executive: { bc: "Board & Secretariat", title: "🏛️ Executive Desks" }
  };

  const item = map[route] || { bc: "Workspace", title: "Member Dashboard" };
  if (breadcrumb) breadcrumb.textContent = item.bc;
  if (title) title.innerHTML = item.title;
}

function updateSidebarActive(activeRoute) {
  const routes = ["dashboard", "dues", "targets", "loans", "health", "profile", "executive"];
  const activeClass = "sidebar-nav-item flex items-center justify-between px-3.5 py-3 rounded-xl transition bg-gradient-to-r from-wmcNavy-900 to-slate-900 text-amber-300 font-bold border-l-4 border-amber-400 shadow-md";
  const inactiveClass = "sidebar-nav-item flex items-center justify-between px-3.5 py-3 rounded-xl transition text-slate-300 hover:text-white hover:bg-white/5 font-medium";

  routes.forEach(r => {
    const link = document.getElementById(`sidebar-link-${r}`);
    if (link) {
      if (r === activeRoute) {
        link.className = activeClass;
      } else {
        link.className = inactiveClass;
      }
    }
  });
}

function toggleMobileSidebar(open) {
  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  if (!sidebar) return;

  if (open) {
    sidebar.classList.remove("-translate-x-full");
    sidebar.classList.add("translate-x-0");
    if (backdrop) backdrop.classList.remove("hidden");
  } else {
    sidebar.classList.add("-translate-x-full");
    sidebar.classList.remove("translate-x-0");
    if (backdrop) backdrop.classList.add("hidden");
  }
}
window.toggleMobileSidebar = toggleMobileSidebar;

function togglePortalMode() {
  if (!currentUser) {
    openLoginModal();
    return;
  }
  const route = getHashRoute();
  if (route === "landing") {
    showMemberPortal();
  } else {
    showPublicLanding();
  }
}
window.togglePortalMode = togglePortalMode;

function showMemberPortal() {
  if (currentUser && currentUser.is_admin_only) {
    navigateTo("executive");
  } else {
    navigateTo("dashboard");
  }
}
window.showMemberPortal = showMemberPortal;

function showPublicLanding() {
  navigateTo("landing");
}
window.showPublicLanding = showPublicLanding;

function switchPortalView(viewMode) {
  if (viewMode === "executive") {
    // RBAC guard: only executives and admin-only accounts may access the console
    if (!currentUser || (!currentUser.is_executive && !currentUser.is_admin_only)) {
      console.warn("[RBAC] switchPortalView('executive') blocked for non-executive user.");
      return;
    }
    navigateTo("executive");
  } else if (viewMode === "reports" || viewMode === "dues") {
    navigateTo("dues");
  } else if (viewMode === "health") {
    navigateTo("health");
  } else {
    navigateTo("dashboard");
  }
}
window.switchPortalView = switchPortalView;

function populateProfilePageData() {
  hydrateOnboardingStatusCard();
  if (!currentUser) return;
  const nameEl = document.getElementById("prof-page-name");
  const codeEl = document.getElementById("prof-page-code");
  const emailEl = document.getElementById("prof-page-email");
  const phoneEl = document.getElementById("prof-page-phone");
  const addrEl = document.getElementById("prof-page-address");
  const tierEl = document.getElementById("prof-page-tier");
  const bankEl = document.getElementById("prof-page-bank");
  const accEl = document.getElementById("prof-page-account");
  const accNameEl = document.getElementById("prof-page-accname");
  const kycEl = document.getElementById("prof-page-kyc");

  if (nameEl) nameEl.textContent = currentUser.full_name || "N/A";
  if (codeEl) codeEl.textContent = currentUser.member_code || "N/A";
  if (emailEl) emailEl.textContent = currentUser.email || "N/A";
  if (phoneEl) phoneEl.textContent = currentUser.phone || "N/A";
  if (addrEl) addrEl.textContent = currentUser.residential_address || "Lagos State, Nigeria";
  if (tierEl) tierEl.textContent = currentUser.contribution_tier || "STANDARD";
  if (bankEl) bankEl.textContent = currentUser.bank_name || "Polaris Bank Limited";
  if (accEl) accEl.textContent = currentUser.bank_account_number || "Pending";
  if (accNameEl) accNameEl.textContent = currentUser.bank_account_name || currentUser.full_name;
  if (kycEl) {
    const kyc = currentUser.kyc_completion_percent || 0;
    kycEl.textContent = `${kyc}% Complete (${currentUser.membership_status || "PENDING"})`;
    kycEl.className = kyc >= 100 ? "font-bold text-emerald-600" : "font-bold text-amber-600";
  }

  // ID Card Showcase Elements on Profile Page: Strictly visible/unlocked only after Secretariat approval
  const idBadge = document.getElementById("prof-id-status-badge");
  const idDownloadBtn = document.getElementById("btn-profile-download-id");
  const idKycNotice = document.getElementById("prof-id-kyc-notice");
  const kycVal = currentUser.kyc_completion_percent || 0;
  const isApproved = ["ACTIVE", "SYSTEM_ADMINISTRATOR"].includes(currentUser.membership_status) || currentUser.is_executive;

  if (idBadge) {
    if (isApproved) {
      idBadge.textContent = "Verified • Lagos State Cap C15";
      idBadge.className = "px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-400/30";
    } else {
      idBadge.textContent = "Pending Secretariat Approval • ID Locked";
      idBadge.className = "px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/20 text-amber-300 border border-amber-400/30";
    }
  }

  if (idDownloadBtn) {
    if (isApproved) {
      idDownloadBtn.classList.remove("opacity-60", "cursor-not-allowed");
      idDownloadBtn.disabled = false;
      idDownloadBtn.innerHTML = `<span>📥</span><span>Download Vector PDF ID</span>`;
    } else {
      idDownloadBtn.classList.add("opacity-60", "cursor-not-allowed");
      idDownloadBtn.disabled = true;
      idDownloadBtn.innerHTML = `<span>🔒</span><span>Pending Secretariat Approval</span>`;
    }
  }

  if (idKycNotice) {
    if (isApproved) {
      idKycNotice.classList.add("hidden");
    } else {
      idKycNotice.classList.remove("hidden");
      idKycNotice.innerHTML = `
        <div class="flex items-center gap-2 text-xs text-amber-300">
          <span>🔒</span>
          <span><strong>Note:</strong> Your Membership ID Card unlocks <strong>after Secretariat approval</strong>. Your KYC is at <strong>${kycVal}%</strong>.</span>
        </div>
      `;
    }
  }
}
window.populateProfilePageData = populateProfilePageData;

async function loadLoansPageData() {
  if (!currentUser) return;
  const loanLimitEl = document.getElementById("loans-stat-loan-limit");
  const statLoanLimit = document.getElementById("stat-loan-limit");

  if (cachedStatement) {
    const totalSavings = parseFloat(cachedStatement.total_savings_balance_ngn || 0);
    const loanCap = parseFloat(cachedStatement.max_ordinary_loan_capacity_ngn || totalSavings * 2);
    if (loanLimitEl) loanLimitEl.textContent = "₦" + loanCap.toLocaleString(undefined, { minimumFractionDigits: 2 });
  } else if (statLoanLimit && statLoanLimit.textContent && statLoanLimit.textContent !== "₦0.00") {
    if (loanLimitEl) loanLimitEl.textContent = statLoanLimit.textContent;
  } else if (currentUser.id) {
    fetch(`${API_BASE_URL}/members/${currentUser.id}/statement`, { headers: { ...getAuthHeaders() } })
      .then(r => r.json())
      .then(stmt => {
        cachedStatement = stmt;
        renderMemberStatement(stmt);
      })
      .catch(e => console.warn("Notice: statement fetch in loans:", e));
  }

  // Load loans and guarantor requests concurrently for fastest rendering
  await Promise.allSettled([
    loadMemberLoanApplications(),
    loadIncomingGuarantorRequests()
  ]);
}
window.loadLoansPageData = loadLoansPageData;

function switchExecutiveTab(tabKey) {
  const tabs = ["members", "sec", "fin", "targets", "pres", "admin", "loans", "polaris", "reconciliation", "rbac", "audit", "exits", "accounting", "dividends", "reports"];
  tabs.forEach(t => {
    const desk = document.getElementById(`desk-${t}`);
    const btn = document.getElementById(`tab-btn-${t}`);
    if (desk) {
      if (t === tabKey) {
        desk.classList.remove("hidden");
      } else {
        desk.classList.add("hidden");
      }
    }
    if (btn) {
      if (t === tabKey) {
        btn.className = "px-3.5 py-2 rounded-lg text-xs font-bold bg-wmcNavy-900 text-white shadow-sm flex items-center gap-1.5 transition";
      } else {
        btn.className = "px-3.5 py-2 rounded-lg text-xs font-bold bg-slate-100 text-slate-700 hover:bg-slate-200 transition flex items-center gap-1.5";
      }
    }
  });

  if (tabKey === "sec") {
    loadPendingMembers();
    loadPendingContactChanges();
  } else if (tabKey === "members") {
    loadExecMembersRegistry();
  } else if (tabKey === "targets") {
    loadAdminTargetSavings();
  } else if (tabKey === "loans") {
    loadExecutiveLoans();
    loadExecutiveLoanAppeals();
  } else if (tabKey === "polaris") {
    loadPendingManualPayments();
    loadVerifiedRemittancesTable();
    populateDirectCreditMembers();
    populateDirectDebitMembers();
    loadPendingExecutiveAdjustments();
  } else if (tabKey === "reconciliation") {
    loadBankReconciliationDesk();
  } else if (tabKey === "admin") {
    loadSystemConfigTable();
    loadAdminCompulsoryDues();
    loadAdminCooperativeBankAccounts();
  } else if (tabKey === "rbac") {
    loadRbacDesk();
  } else if (tabKey === "audit") {
    loadAuditLogs();
  } else if (tabKey === "fin") {
    loadFinancialDeskAdvices();
  } else if (tabKey === "exits") {
    loadPendingExitsDesk();
  } else if (tabKey === "accounting") {
    loadAccountingDesk();
  } else if (tabKey === "dividends") {
    loadDividendsDesk();
  } else if (tabKey === "reports") {
    initReportPortal();
  }
  setTimeout(() => { if (window.wmcInitAllTables) window.wmcInitAllTables(); }, 350);
}
window.switchExecutiveTab = switchExecutiveTab;

// -----------------------------------------------------------------------------
// 4. DATA HYDRATION: MEMBER PORTFOLIO
// -----------------------------------------------------------------------------
async function loadAuthenticatedMember() {
  if (!currentUser) return;

  if (currentUser.is_admin_only) {
    document.getElementById("portal-member-name").textContent = currentUser.full_name;
    document.getElementById("portal-member-code").textContent = currentUser.member_code;
    document.getElementById("portal-member-tier").textContent = "Platform Superuser";
    document.getElementById("portal-member-date").textContent = "Developer Console";
    const roleBadge = document.getElementById("portal-member-role-badge");
    if (roleBadge) {
      roleBadge.textContent = "SUPER ADMIN (DEV)";
      roleBadge.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-slate-900 text-amber-300 border border-amber-500/40";
    }
    const statusBadge = document.getElementById("portal-member-status-badge");
    if (statusBadge) {
      statusBadge.textContent = "SYSTEM_ADMINISTRATOR";
      statusBadge.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-slate-900 text-amber-300 border border-amber-500/40";
    }
    return;
  }

  // Header Status Bar
  document.getElementById("portal-member-name").textContent = currentUser.full_name;
  document.getElementById("portal-member-code").textContent = currentUser.member_code;
  document.getElementById("portal-member-tier").textContent = `${currentUser.contribution_tier} Tier`;
  document.getElementById("portal-member-date").textContent = currentUser.admission_date || "2026-09-26";

  const roleBadge = document.getElementById("portal-member-role-badge");
  if (roleBadge) {
    roleBadge.textContent = currentUser.primary_role.replace(/_/g, " ");
  }

  const statusBadge = document.getElementById("portal-member-status-badge");
  if (statusBadge) {
    statusBadge.textContent = currentUser.membership_status || "ACTIVE";
    if (currentUser.membership_status === "PENDING_KYC") {
      statusBadge.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-amber-100 text-amber-800";
    } else {
      statusBadge.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800";
    }
  }

  // ── Offline-First Statement Fetch ──────────────────────────────────────
  const LDB = window.WealthbridgeLocalDB;
  let statementFetchedOnline = false;

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/statement`);
    if (res.ok) {
      cachedStatement = await res.json();
      renderMemberStatement(cachedStatement);
      statementFetchedOnline = true;
      // Persist to IndexedDB for offline access
      if (LDB) {
        LDB.saveDashboardCache(currentUser.id, cachedStatement).catch(() => {});
      }
    }
  } catch (err) {
    console.warn("Could not fetch statement from API, attempting local cache:", err);
  }

  // Fallback to IndexedDB cache if network failed
  if (!statementFetchedOnline && LDB) {
    try {
      const cached = await LDB.getDashboardCache(currentUser.id);
      if (cached && cached.data) {
        cachedStatement = cached.data;
        renderMemberStatement(cachedStatement, { offline: true, syncedAt: cached.updated_at });
      }
    } catch (_) {}
  }

  refreshMemberKYCAndPhoto();
  refreshTransactions();
  loadMemberTargetSavings();
  loadMemberAdministrativeLedgers();
  loadMemberDedicatedAccount(currentUser.id);
  loadMemberCurrentPaymentAdvice(currentUser.id);
  if (typeof loadNotifications === "function") loadNotifications();
  if (!window._notifPollTimer) {
    window._notifPollTimer = setInterval(() => {
      if (typeof currentUser !== "undefined" && currentUser && typeof loadNotifications === "function") {
        loadNotifications();
      }
    }, 45000);
  }
}

function renderMemberStatement(stmt, options = {}) {
  if (!stmt) return;

  const totalSavings = parseFloat(stmt.total_savings_balance_ngn || 0);
  const availSavings = parseFloat(stmt.available_unencumbered_savings_ngn || totalSavings);
  const sharesPaid = parseFloat(stmt.total_share_equity_ngn || 0);
  const shareUnits = parseInt(stmt.share_units || 0);
  const loanCap = parseFloat(stmt.max_ordinary_loan_capacity_ngn || totalSavings * 2);
  const welfarePaid = parseFloat(stmt.total_welfare_pool_contributed_ngn || 0);
  const welfareMonths = parseInt(stmt.welfare_active_months || 0);
  const isQualified = Boolean(stmt.is_benefits_qualified);

  document.getElementById("stat-savings").textContent = "₦" + totalSavings.toLocaleString(undefined, { minimumFractionDigits: 2 });
  document.getElementById("stat-avail-savings").textContent = "₦" + availSavings.toLocaleString(undefined, { minimumFractionDigits: 2 });

  document.getElementById("stat-shares-amount").textContent = "₦" + sharesPaid.toLocaleString(undefined, { minimumFractionDigits: 2 });
  document.getElementById("stat-shares-units").textContent = `${shareUnits} Units`;

  const qualBadge = document.getElementById("stat-share-qual");
  if (qualBadge) {
    qualBadge.textContent = isQualified ? "Qualified" : "Pending (Min 5)";
    qualBadge.className = isQualified 
      ? "text-[10px] px-2 py-0.5 rounded-full font-bold bg-emerald-100 text-emerald-800"
      : "text-[10px] px-2 py-0.5 rounded-full font-bold bg-amber-100 text-amber-800";
  }

  const loanLimitEl = document.getElementById("stat-loan-limit");
  if (loanLimitEl) loanLimitEl.textContent = "₦" + loanCap.toLocaleString(undefined, { minimumFractionDigits: 2 });
  const loansPageLimitEl = document.getElementById("loans-stat-loan-limit");
  if (loansPageLimitEl) loansPageLimitEl.textContent = "₦" + loanCap.toLocaleString(undefined, { minimumFractionDigits: 2 });
  const welEl = document.getElementById("stat-welfare");
  if (welEl) welEl.textContent = "₦" + welfarePaid.toLocaleString(undefined, { minimumFractionDigits: 2 });
  const welMoEl = document.getElementById("stat-welfare-months");
  if (welMoEl) welMoEl.textContent = `${welfareMonths} Month${welfareMonths > 1 ? "s" : ""}`;

  // ── Offline / LAST SYNCHRONISED indicator ───────────────────────────
  const syncBanner = document.getElementById("wmc-offline-sync-banner");
  if (options.offline && options.syncedAt) {
    const syncDate = new Date(options.syncedAt);
    const label = `LAST SYNCHRONISED: ${syncDate.toLocaleString()}`;
    if (syncBanner) {
      syncBanner.textContent = `📡 ${label} — You are viewing cached data.`;
      syncBanner.className = "w-full text-center text-xs font-bold py-1.5 bg-amber-100 text-amber-800 border-b border-amber-300";
      syncBanner.classList.remove("hidden");
    }
  } else if (syncBanner) {
    syncBanner.classList.add("hidden");
  }
}
window.renderMemberStatement = renderMemberStatement;

// -----------------------------------------------------------------------------
// 5. DATA HYDRATION: EXECUTIVE GOVERNANCE CONSOLE
// -----------------------------------------------------------------------------
async function loadExecutiveData() {
  if (!currentUser || !currentUser.is_executive) return;

  loadExecutiveMetrics();
  loadPendingMembers();
  loadPendingContactChanges();
  loadExecMembersRegistry();
  loadSystemConfigTable();
}

async function loadExecutiveMetrics() {
  try {
    const res = await fetch(`${API_BASE_URL}/admin/executive-metrics`);
    if (res.ok) {
      const data = await res.json();
      const pools = data.financial_pools || {};
      
      document.getElementById("exec-stat-aum").textContent = "₦" + (pools.total_assets_under_management || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
      document.getElementById("exec-stat-savings").textContent = "₦" + (pools.ordinary_savings_balance || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
      document.getElementById("exec-stat-shares").textContent = "₦" + (pools.paid_up_share_equity || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
      document.getElementById("exec-stat-share-units").textContent = `${pools.total_share_units_held || 0} Units Held`;
      document.getElementById("exec-stat-welfare").textContent = "₦" + (pools.welfare_solidarity_pool || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
      document.getElementById("exec-stat-liquidity").textContent = "₦" + (pools.polaris_bank_custody_estimate || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
    }

    // Also fetch target savings aggregate metrics
    const tgtRes = await fetch(`${API_BASE_URL}/admin/target-savings`);
    if (tgtRes.ok) {
      const tgtData = await tgtRes.json();
      const totals = tgtData.totals || {};
      const elPool = document.getElementById("exec-stat-target-savings");
      const elCount = document.getElementById("exec-stat-target-count");
      const elBadge = document.getElementById("tab-targets-badge");
      if (elPool) elPool.textContent = "₦" + (totals.total_savings_pool || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
      if (elCount) elCount.textContent = `${totals.active_ledgers || 0} Active / ${totals.matured_ledgers || 0} Matured`;
      if (elBadge) elBadge.textContent = totals.total_ledgers || 0;
    }
  } catch (err) {
    console.warn("Could not fetch executive metrics:", err);
  }
}

async function loadPendingMembers() {
  const tbody = document.getElementById("pending-members-tbody");
  if (!tbody) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/pending-members`);
    if (!res.ok) throw new Error("Failed to load queue");
    const pending = await res.json();

    const badge = document.getElementById("tab-sec-badge");
    const countBadge = document.getElementById("pending-badge-count");
    const sideExecBadge = document.getElementById("sidebar-exec-badge");
    if (badge) badge.textContent = pending.length;
    if (countBadge) {
      countBadge.textContent = pending.length;
      if (pending.length > 0) countBadge.classList.remove("hidden");
      else countBadge.classList.add("hidden");
    }
    if (sideExecBadge) {
      sideExecBadge.textContent = pending.length;
      if (pending.length > 0) sideExecBadge.classList.remove("hidden");
      else sideExecBadge.classList.add("hidden");
    }

    if (!pending || pending.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="p-4 text-center text-slate-400">✅ No pending KYC applications in queue. All members vetted!</td></tr>`;
      return;
    }

    tbody.innerHTML = pending.map(m => {
      const isFeePaid = Boolean(m.registration_fee_paid);
      let feeBadge = "";
      if (isFeePaid) {
        feeBadge = `<span class="px-2 py-0.5 rounded-full font-bold text-[10px] bg-emerald-100 text-emerald-800">✅ Confirmed (Treasurer)</span>`;
      } else if (m.registration_verification_status === "RECEIPT_UPLOADED") {
        feeBadge = `
          <div class="flex flex-col gap-0.5">
            <span class="px-2 py-0.5 rounded-full font-bold text-[10px] bg-blue-100 text-blue-800">📄 Receipt Uploaded</span>
            ${m.registration_receipt_url ? `<button type="button" onclick="openViewReceiptModal('${m.registration_receipt_url}', '${m.registration_receipt_filename || 'Receipt'}', '${m.registration_payment_reference || ''}')" class="text-[9px] text-indigo-600 hover:underline font-bold text-left">View Proof</button>` : '<span class="text-[9px] text-slate-400">Awaiting Treasurer</span>'}
          </div>`;
      } else {
        feeBadge = `<span class="px-2 py-0.5 rounded-full font-bold text-[10px] bg-amber-100 text-amber-800">⏳ Awaiting Payment</span>`;
      }

      return `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100">
          <td class="p-3 font-mono font-bold text-slate-800">${m.member_code}</td>
          <td class="p-3 font-bold text-wmcNavy-950">${m.first_name} ${m.last_name}</td>
          <td class="p-3 text-slate-600">
            <div>${m.email}</div>
            <div class="text-[10px] text-slate-400">${m.phone}</div>
          </td>
          <td class="p-3">
            <span class="px-2 py-0.5 rounded font-bold text-[10px] bg-slate-100 text-slate-700">${m.contribution_tier}</span>
            <div class="mt-1"><span class="px-1.5 py-0.2 rounded-full text-[9px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">${m.kyc_completion_percent || 0}% KYC</span></div>
          </td>
          <td class="p-3 text-slate-500 max-w-xs truncate">${m.residential_address}</td>
          <td class="p-3"><span class="px-2 py-0.5 rounded-full font-bold text-[10px] bg-amber-100 text-amber-800">${m.status || 'PENDING_KYC'}</span></td>
          <td class="p-3">${feeBadge}</td>
          <td class="p-3 text-right space-x-1">
            <button onclick="openApplicantDossier(${m.id})" class="px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-[10px] transition shadow-sm">
              🔍 Inspect Dossier
            </button>
            <button onclick="openAdmissionChecklistModal(${m.id})" class="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[10px] transition shadow-sm">
              📋 Inspect &amp; Admit
            </button>
            <button onclick="rejectKYC(${m.id})" class="px-2.5 py-1 rounded-lg bg-slate-200 hover:bg-red-100 hover:text-red-700 text-slate-700 font-bold text-[10px] transition">
              ❌ Reject
            </button>
          </td>
        </tr>
      `;
    }).join("");

  } catch (err) {
    console.warn("Pending members queue error:", err);
    tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-slate-400">Could not retrieve queue from backend.</td></tr>`;
  }
}

let currentAdmissionChecklistMemberId = null;

async function openAdmissionChecklistModal(memberId) {
  currentAdmissionChecklistMemberId = memberId;
  const modal = document.getElementById("modal-admission-checklist");
  if (!modal) {
    alert("Admission Checklist Modal is not present in DOM.");
    return;
  }

  // Reset UI elements
  document.getElementById("chk-member-code").textContent = "Loading...";
  document.getElementById("chk-member-name").textContent = "Fetching Member Dossier...";
  document.getElementById("chk-member-tier").textContent = "";
  
  const activateBtn = document.getElementById("btn-activate-member");
  if (activateBtn) {
    activateBtn.disabled = true;
    activateBtn.className = "px-5 py-2.5 rounded-xl bg-slate-300 text-slate-500 font-black text-xs shadow-none cursor-not-allowed transition opacity-60";
    activateBtn.textContent = "⏳ Evaluating Gates...";
  }

  const overrideBox = document.getElementById("chk-override-box");
  if (overrideBox) overrideBox.classList.add("hidden");

  // Show modal
  modal.classList.remove("hidden");
  modal.style.display = "flex";

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/member/${memberId}/admission-checklist`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Could not retrieve admission checklist.");
    }
    const json = await res.json();
    const data = json.data;

    document.getElementById("chk-member-code").textContent = data.member_code;
    document.getElementById("chk-member-name").textContent = data.full_name;
    document.getElementById("chk-member-tier").textContent = `${data.tier} CONTRIBUTION TIER`;

    const gates = data.gates;

    function renderGate(gateKey, elemPrefix) {
      const g = gates[gateKey];
      const box = document.getElementById(elemPrefix);
      const icon = document.getElementById(`${elemPrefix}-icon`);
      const badge = document.getElementById(`${elemPrefix}-badge`);
      const summary = document.getElementById(`${elemPrefix}-summary`);
      if (!box || !icon || !badge || !summary) return;

      if (g.satisfied) {
        box.className = "border rounded-2xl p-4 bg-emerald-50/70 border-emerald-200 transition";
        icon.textContent = "✅";
        badge.className = "px-2.5 py-0.5 rounded-full text-[10px] font-black bg-emerald-100 text-emerald-800";
        badge.textContent = "VERIFIED";
        summary.className = "text-[11px] text-emerald-800 ml-6 font-medium";
        summary.textContent = g.summary || "Requirements satisfied";
      } else {
        box.className = "border rounded-2xl p-4 bg-rose-50/70 border-rose-200 transition";
        icon.textContent = "❌";
        badge.className = "px-2.5 py-0.5 rounded-full text-[10px] font-black bg-rose-100 text-rose-800";
        badge.textContent = "INCOMPLETE";
        summary.className = "text-[11px] text-rose-800 ml-6 font-medium";
        summary.textContent = g.summary || (g.missing ? `Missing: ${g.missing.join(", ")}` : "Pending completion");
      }
    }

    renderGate("biodata", "chk-gate-1");
    renderGate("identity", "chk-gate-2");
    renderGate("registration_fee", "chk-gate-3");
    renderGate("compliance", "chk-gate-4");

    // Gate 3 receipt preview if available
    const g3Receipt = document.getElementById("chk-gate-3-receipt");
    if (g3Receipt) {
      if (gates.registration_fee.details && gates.registration_fee.details.receipt_url) {
        g3Receipt.classList.remove("hidden");
        const pDate = gates.registration_fee.details.payment_date ? `<span class="text-[10px] text-slate-500 font-bold ml-2">Date:</span> <span class="font-mono text-[10px] text-slate-800 font-bold">${gates.registration_fee.details.payment_date}</span>` : '';
        g3Receipt.innerHTML = `
          <div class="flex flex-wrap items-center gap-1.5 mt-1">
            <span class="text-[10px] text-slate-500 font-bold">Teller / Ref:</span>
            <span class="font-mono text-[10px] text-slate-800 font-black">${gates.registration_fee.details.payment_reference || 'N/A'}</span>
            ${pDate}
            <button type="button" onclick="openViewReceiptModal('${gates.registration_fee.details.receipt_url}', 'Registration Receipt', '${gates.registration_fee.details.payment_reference || ''}')" class="px-2 py-0.5 rounded-lg bg-indigo-50 border border-indigo-200 text-indigo-700 hover:bg-indigo-100 font-bold text-[9px] ml-1">
              📄 View Uploaded Proof
            </button>
          </div>
        `;
      } else {
        g3Receipt.classList.add("hidden");
      }
    }

    // Activate Button state
    if (activateBtn) {
      if (data.all_satisfied) {
        activateBtn.disabled = false;
        activateBtn.className = "px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-black text-xs shadow-md transition";
        activateBtn.textContent = "🎓 Confirm Admission & Activate Member";
      } else {
        activateBtn.disabled = true;
        activateBtn.className = "px-5 py-2.5 rounded-xl bg-slate-300 text-slate-500 font-black text-xs shadow-none cursor-not-allowed transition opacity-60";
        activateBtn.textContent = "🔒 Requirements Incomplete (Locked)";
      }
    }

    // Chairman Emergency Override Box
    const isExec = Boolean(currentUser && (currentUser.is_executive || ["PRESIDENT", "CHAIRMAN", "SUPER_ADMIN"].includes(currentUser.primary_role)));
    if (overrideBox) {
      if (isExec && !gates.registration_fee.satisfied) {
        overrideBox.classList.remove("hidden");
      } else {
        overrideBox.classList.add("hidden");
      }
    }

  } catch (err) {
    alert(`Could not load checklist: ${err.message}`);
    closeAdmissionChecklistModal();
  }
}
window.openAdmissionChecklistModal = openAdmissionChecklistModal;

function closeAdmissionChecklistModal() {
  const modal = document.getElementById("modal-admission-checklist");
  if (modal) {
    modal.classList.add("hidden");
    modal.style.display = "none";
  }
  currentAdmissionChecklistMemberId = null;
}
window.closeAdmissionChecklistModal = closeAdmissionChecklistModal;

async function confirmAdmissionActivation(isOverride = false) {
  if (!currentAdmissionChecklistMemberId) return;

  const promptMsg = isOverride
    ? "Are you sure you want to grant an EMERGENCY CHAIRMAN OVERRIDE for Gate 3 (Registration Fee) and formally admit this member into full active standing?"
    : "Are you sure all 4 checklist criteria are verified and you want to formally admit this member into full active society standing?";

  if (!confirm(promptMsg)) return;

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/approve-member`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        member_id: currentAdmissionChecklistMemberId,
        chairman_override: isOverride
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert(`🎉 Admission Success!\n${data.message}`);
      closeAdmissionChecklistModal();
      loadPendingMembers();
      loadExecMembersRegistry();
      loadExecutiveMetrics();
    } else {
      alert(`❌ Admission Blocked: ${data.detail || "Validation failed."}`);
    }
  } catch (err) {
    alert("Connection error occurred while confirming admission.");
  }
}
window.confirmAdmissionActivation = confirmAdmissionActivation;

async function approveKYC(memberId) {
  openAdmissionChecklistModal(memberId);
}

async function rejectKYC(memberId) {
  const reason = prompt("Please provide a reason for rejecting/suspending this application:");
  if (!reason) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/reject-member`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        member_id: memberId,
        officer_id: currentUser ? currentUser.id : 2,
        reason: reason
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert(data.message);
      loadPendingMembers();
    } else {
      alert(`Error: ${data.detail || "Rejection failed."}`);
    }
  } catch (err) {
    alert("Connection error occurred while rejecting application.");
  }
}

async function loadExecMembersRegistry() {
  const tbodyLegacy = document.getElementById("exec-members-tbody");
  const fineDropdown = document.getElementById("fine-member-id");

  try {
    const res = await fetch(`${API_BASE_URL}/members`);
    if (!res.ok) throw new Error(`Could not fetch members: ${res.status}`);
    const memData = await res.json();
    cachedMembers = Array.isArray(memData) ? memData : (memData.data || memData.members || []);

    // 1. Render Main Member Management Dashboard Table
    renderMembersManagementTable(cachedMembers);

    // 2. Update Quick Metrics Badges in Member Management Desk
    const total = cachedMembers.length;
    const active = cachedMembers.filter(m => m.membership_status === "ACTIVE").length;
    const standard = cachedMembers.filter(m => m.contribution_tier === "STANDARD").length;
    const plus = cachedMembers.filter(m => m.contribution_tier === "PLUS").length;
    const premium = cachedMembers.filter(m => m.contribution_tier === "PREMIUM").length;

    const elTotal = document.getElementById("mgmt-stat-total");
    const elActive = document.getElementById("mgmt-stat-active");
    const elStandard = document.getElementById("mgmt-stat-standard");
    const elPlus = document.getElementById("mgmt-stat-plus");
    const elPremium = document.getElementById("mgmt-stat-premium");
    const elBadge = document.getElementById("tab-members-badge");

    if (elTotal) elTotal.textContent = total;
    if (elActive) elActive.textContent = active;
    if (elStandard) elStandard.textContent = standard;
    if (elPlus) elPlus.textContent = plus;
    if (elPremium) elPremium.textContent = premium;
    if (elBadge) elBadge.textContent = total;

    // 3. Render Legacy Secretariat Table (if present)
    if (tbodyLegacy) {
      tbodyLegacy.innerHTML = cachedMembers.map(m => `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100">
          <td class="p-3 font-mono font-bold text-slate-800">${m.member_code}</td>
          <td class="p-3 font-bold text-wmcNavy-950">${m.full_name}</td>
          <td class="p-3">
            ${m.executive_portfolio 
              ? `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-900 border border-amber-200">${m.executive_portfolio.replace(/_/g, " ")}</span>` 
              : `<span class="text-slate-400">Member</span>`}
          </td>
          <td class="p-3 font-semibold text-slate-800">${m.share_units} Units (₦${parseFloat(m.share_equity_paid).toLocaleString()})</td>
          <td class="p-3 font-bold text-blue-700">₦${parseFloat(m.savings_balance).toLocaleString()}</td>
          <td class="p-3">
            <span class="px-2 py-0.5 rounded-full text-[10px] font-bold ${m.membership_status === 'ACTIVE' ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}">
              ${m.membership_status}
            </span>
          </td>
        </tr>
      `).join("");
    }

    if (fineDropdown) {
      fineDropdown.innerHTML = cachedMembers.map(m => `
        <option value="${m.id}">${m.member_code} - ${m.full_name}</option>
      `).join("");
    }

  } catch (err) {
    console.warn("Exec members error:", err);
  }
}

function renderMembersManagementTable(list) {
  const tbody = document.getElementById("mgmt-members-tbody");
  if (!tbody) return;

  if (!list || list.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" class="p-8 text-center text-slate-400 font-semibold">🔍 No members found matching your filters.</td></tr>`;
    return;
  }

  tbody.innerHTML = list.map(m => {
    const kycPct = m.kyc_completion_percent || 20;
    const tierColor = m.contribution_tier === 'PREMIUM' ? 'bg-purple-100 text-purple-900 border-purple-200' : (m.contribution_tier === 'PLUS' ? 'bg-blue-100 text-blue-900 border-blue-200' : 'bg-amber-100 text-amber-900 border-amber-200');
    const statusColor = m.membership_status === 'ACTIVE' ? 'bg-emerald-100 text-emerald-800' : (m.membership_status === 'PENDING_KYC' ? 'bg-amber-100 text-amber-800' : 'bg-red-100 text-red-800');

    return `
      <tr class="hover:bg-slate-50 transition border-b border-slate-100 group">
        <!-- 1. Code & Portfolio -->
        <td class="p-3 align-middle">
          <div class="font-mono font-bold text-slate-900 text-xs">${m.member_code}</div>
          ${m.executive_portfolio 
            ? `<span class="inline-block px-1.5 py-0.2 rounded text-[9px] font-bold bg-amber-100 text-amber-900 border border-amber-300 mt-1">${m.executive_portfolio.replace(/_/g, " ")}</span>` 
            : `<span class="text-[10px] text-slate-400">Member</span>`}
        </td>

        <!-- 2. Biodata -->
        <td class="p-3 align-middle">
          <div class="font-bold text-wmcNavy-950 text-xs">${m.full_name}</div>
          <div class="text-[10px] text-slate-500 mt-0.5">
            <span>${m.gender || 'MALE'}</span> &bull; <span>${m.marital_status || 'SINGLE'}</span>
            ${m.employer_or_business_name ? ` &bull; <span class="text-slate-600 truncate max-w-[120px] inline-block align-bottom">${m.employer_or_business_name}</span>` : ''}
          </div>
        </td>

        <!-- 3. Contacts -->
        <td class="p-3 align-middle">
          <div class="text-slate-800 font-semibold">${m.email}</div>
          <div class="text-[10px] text-slate-500 font-mono">${m.phone}</div>
        </td>

        <!-- 4. Tier & Status -->
        <td class="p-3 align-middle">
          <span class="inline-block px-2 py-0.5 rounded text-[10px] font-bold border ${tierColor} mb-1">
            ${m.contribution_tier || 'STANDARD'}
          </span>
          <br>
          <span class="inline-block px-2 py-0.5 rounded-full text-[9px] font-extrabold ${statusColor}">
            ${m.membership_status}
          </span>
        </td>

        <!-- 5. Financial Pool -->
        <td class="p-3 align-middle">
          <div class="font-bold text-slate-900">₦${parseFloat(m.savings_balance || 0).toLocaleString()} <span class="text-[9px] font-normal text-slate-400">Savings</span></div>
          <div class="text-[10px] text-slate-600 font-medium">₦${parseFloat(m.share_equity_paid || 0).toLocaleString()} (${m.share_units || 0} Units)</div>
        </td>

        <!-- 6. KYC Meter -->
        <td class="p-3 align-middle">
          <div class="flex items-center justify-between text-[10px] font-bold text-slate-600 mb-1">
            <span>${kycPct}%</span>
            ${m.identification_number ? `<span class="text-[9px] text-emerald-600 font-mono">NIN Verified</span>` : `<span class="text-[9px] text-amber-600">No NIN</span>`}
          </div>
          <div class="w-20 bg-slate-200 h-1.5 rounded-full overflow-hidden">
            <div class="bg-gradient-to-r from-amber-500 to-emerald-500 h-full rounded-full" style="width: ${kycPct}%"></div>
          </div>
        </td>

        <!-- 7. Action Suite -->
        <td class="p-3 text-right align-middle">
          <div class="flex items-center justify-end gap-1.5">
            <button type="button" onclick="openAdminMemberFinancialHealth(${m.id})" title="Inspect Member Financial Health &amp; Net Worth" class="px-2.5 py-1.5 rounded-lg bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-emerald-900 font-bold text-[11px] transition flex items-center gap-1 shadow-sm">
              <span>🩺</span>
              <span class="hidden sm:inline">Health</span>
            </button>
            <button type="button" onclick="openApplicantDossier(${m.id})" title="Inspect Member Registration Dossier" class="px-2.5 py-1.5 rounded-lg bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 text-indigo-900 font-bold text-[11px] transition flex items-center gap-1 shadow-sm">
              <span>🔍</span>
              <span class="hidden sm:inline">Dossier</span>
            </button>
            <button type="button" onclick="openAdminEditMemberModal(${m.id})" title="Modify Biodata &amp; Contact Details" class="px-2.5 py-1.5 rounded-lg bg-amber-50 hover:bg-amber-100 border border-amber-200 text-amber-900 font-bold text-[11px] transition flex items-center gap-1 shadow-sm">
              <span>✏️</span>
              <span class="hidden sm:inline">Edit</span>
            </button>
            <button type="button" onclick="openAdminResetPasswordModal(${m.id}, '${m.member_code}', '${(m.full_name || '').replace(/'/g, "\\'")}')" title="Reset Password to Default (Wealthbridge@2026)" class="px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 border border-slate-300 text-slate-800 font-bold text-[11px] transition flex items-center gap-1 shadow-sm">
              <span>🔑</span>
              <span class="hidden sm:inline">Reset</span>
            </button>
            <button type="button" onclick="viewMemberStatementFromAdmin(${m.id})" title="View Consolidated Statement" class="px-2 py-1.5 rounded-lg bg-slate-50 hover:bg-slate-100 border border-slate-200 text-slate-600 text-[11px] transition">
              <span>📄</span>
            </button>
          </div>
        </td>
      </tr>
    `;
  }).join("");
}

function filterMembersRegistry() {
  const query = (document.getElementById("mgmt-search-input")?.value || "").toLowerCase().trim();
  const tierFilter = document.getElementById("mgmt-tier-filter")?.value || "";
  const statusFilter = document.getElementById("mgmt-status-filter")?.value || "";

  const filtered = cachedMembers.filter(m => {
    const matchQuery = !query || 
      (m.member_code && m.member_code.toLowerCase().includes(query)) ||
      (m.full_name && m.full_name.toLowerCase().includes(query)) ||
      (m.email && m.email.toLowerCase().includes(query)) ||
      (m.phone && m.phone.toLowerCase().includes(query));

    const matchTier = !tierFilter || m.contribution_tier === tierFilter;
    const matchStatus = !statusFilter || m.membership_status === statusFilter;

    return matchQuery && matchTier && matchStatus;
  });

  renderMembersManagementTable(filtered);
}

// -----------------------------------------------------------------------------
// 5B. ADMIN MEMBER CRUD: ADD, MODIFY BIODATA, RESET PASSWORD
// -----------------------------------------------------------------------------
function openAdminAddMemberModal() {
  const modal = document.getElementById("modal-admin-add-member");
  if (modal) {
    document.getElementById("form-admin-add-member")?.reset();
    modal.classList.remove("hidden");
  }
  loadVerifyMeBanks();
}

function closeAdminAddMemberModal() {
  const modal = document.getElementById("modal-admin-add-member");
  if (modal) modal.classList.add("hidden");
}

async function handleAdminAddMemberSubmit(e) {
  e.preventDefault();
  const btn = document.getElementById("btn-admin-add-submit");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Enrolling Member...";
  }

  const payload = {
    first_name: document.getElementById("admin-add-first-name").value.trim(),
    last_name: document.getElementById("admin-add-last-name").value.trim(),
    other_names: document.getElementById("admin-add-other-names").value.trim() || null,
    email: document.getElementById("admin-add-email").value.trim(),
    phone: document.getElementById("admin-add-phone").value.trim(),
    gender: document.getElementById("admin-add-gender").value,
    marital_status: document.getElementById("admin-add-marital-status").value,
    residential_address: document.getElementById("admin-add-address").value.trim(),
    employment_status: document.getElementById("admin-add-emp-status").value,
    employer_or_business_name: document.getElementById("admin-add-employer").value.trim() || null,
    contribution_tier: document.getElementById("admin-add-tier").value,
    status: document.getElementById("admin-add-status").value,
    identification_type: document.getElementById("admin-add-id-type").value,
    identification_number: document.getElementById("admin-add-id-number").value.trim() || null,
    bank_name: document.getElementById("admin-add-bank-name").value.trim() || null,
    bank_account_number: document.getElementById("admin-add-bank-acc-num").value.trim() || null,
    bank_account_name: document.getElementById("admin-add-bank-acc-name").value.trim() || null,
    nok_name: document.getElementById("admin-add-nok-name").value.trim() || null,
    nok_relationship: document.getElementById("admin-add-nok-rel").value.trim() || null,
    nok_phone: document.getElementById("admin-add-nok-phone").value.trim() || null
  };

  try {
    const res = await fetch(`${API_BASE_URL}/admin/members`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    const data = await res.json();
    if (!res.ok) {
      alert(`⚠️ Enrollment Failed: ${data.detail || "Could not create member."}`);
    } else {
      alert(`✅ Success: ${data.message}\n\nMember Code: ${data.member.member_code}\nInitial Default Password: ${data.member.default_password}`);
      closeAdminAddMemberModal();
      loadExecMembersRegistry();
    }
  } catch (err) {
    alert("Connection error occurred while enrolling member.");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Enroll Member →";
    }
  }
}

let activeEditMemberId = null;

async function openAdminEditMemberModal(memberId) {
  activeEditMemberId = memberId;
  const modal = document.getElementById("modal-admin-edit-member");
  if (!modal) return;

  loadVerifyMeBanks();

  try {
    const res = await fetch(`${API_BASE_URL}/admin/members/${memberId}`);
    if (!res.ok) throw new Error("Could not load member details");
    const m = await res.json();

    document.getElementById("admin-edit-member-id").value = m.id;
    document.getElementById("admin-edit-display-name").textContent = `${m.first_name} ${m.last_name}`;
    document.getElementById("admin-edit-display-code").textContent = m.member_code;

    document.getElementById("admin-edit-first-name").value = m.first_name || "";
    document.getElementById("admin-edit-last-name").value = m.last_name || "";
    document.getElementById("admin-edit-other-names").value = m.other_names || "";
    document.getElementById("admin-edit-email").value = m.email || "";
    document.getElementById("admin-edit-phone").value = m.phone || "";
    document.getElementById("admin-edit-gender").value = m.gender || "MALE";
    document.getElementById("admin-edit-marital-status").value = m.marital_status || "SINGLE";
    document.getElementById("admin-edit-address").value = m.residential_address || "";
    document.getElementById("admin-edit-emp-status").value = m.employment_status || "SALARY_EARNER";
    document.getElementById("admin-edit-employer").value = m.employer_or_business_name || "";
    document.getElementById("admin-edit-tier").value = m.contribution_tier || "STANDARD";
    document.getElementById("admin-edit-status").value = m.status || "ACTIVE";
    document.getElementById("admin-edit-id-type").value = m.identification_type || "NIN";
    document.getElementById("admin-edit-id-number").value = m.identification_number || "";
    document.getElementById("admin-edit-bank-name").value = m.bank_name || "";
    await loadVerifyMeBanks();
    const editBankCode = document.getElementById("admin-edit-bank-code");
    if (editBankCode && m.bank_name) {
      const matched = cachedBanks.find(b => b.name.toLowerCase() === m.bank_name.toLowerCase());
      if (matched) editBankCode.value = matched.code;
    }
    document.getElementById("admin-edit-bank-acc-num").value = m.bank_account_number || "";
    document.getElementById("admin-edit-bank-acc-name").value = m.bank_account_name || "";
    document.getElementById("admin-edit-bvn").value = m.bvn || "";
    document.getElementById("admin-edit-nok-name").value = m.nok_name || "";
    document.getElementById("admin-edit-nok-rel").value = m.nok_relationship || "";
    document.getElementById("admin-edit-nok-phone").value = m.nok_phone || "";

    modal.classList.remove("hidden");
  } catch (err) {
    alert("Could not retrieve member details for editing.");
  }
}

function closeAdminEditMemberModal() {
  const modal = document.getElementById("modal-admin-edit-member");
  if (modal) modal.classList.add("hidden");
  activeEditMemberId = null;
}

async function handleAdminEditMemberSubmit(e) {
  e.preventDefault();
  if (!activeEditMemberId) return;

  const btn = document.getElementById("btn-admin-edit-submit");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Saving Modifications...";
  }

  const payload = {
    first_name: document.getElementById("admin-edit-first-name").value.trim(),
    last_name: document.getElementById("admin-edit-last-name").value.trim(),
    other_names: document.getElementById("admin-edit-other-names").value.trim() || null,
    email: document.getElementById("admin-edit-email").value.trim(),
    phone: document.getElementById("admin-edit-phone").value.trim(),
    gender: document.getElementById("admin-edit-gender").value,
    marital_status: document.getElementById("admin-edit-marital-status").value,
    residential_address: document.getElementById("admin-edit-address").value.trim(),
    employment_status: document.getElementById("admin-edit-emp-status").value,
    employer_or_business_name: document.getElementById("admin-edit-employer").value.trim() || null,
    contribution_tier: document.getElementById("admin-edit-tier").value,
    status: document.getElementById("admin-edit-status").value,
    identification_type: document.getElementById("admin-edit-id-type").value,
    identification_number: document.getElementById("admin-edit-id-number").value.trim() || null,
    bank_name: document.getElementById("admin-edit-bank-name").value.trim() || null,
    bank_account_number: document.getElementById("admin-edit-bank-acc-num").value.trim() || null,
    bank_account_name: document.getElementById("admin-edit-bank-acc-name").value.trim() || null,
    bvn: document.getElementById("admin-edit-bvn").value.trim() || null,
    nok_name: document.getElementById("admin-edit-nok-name").value.trim() || null,
    nok_relationship: document.getElementById("admin-edit-nok-rel").value.trim() || null,
    nok_phone: document.getElementById("admin-edit-nok-phone").value.trim() || null
  };

  try {
    const res = await fetch(`${API_BASE_URL}/admin/members/${activeEditMemberId}/biodata`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    const data = await res.json();
    if (!res.ok) {
      alert(`⚠️ Update Failed: ${data.detail || "Could not save modifications."}`);
    } else {
      alert(`✅ Success: ${data.message}`);
      closeAdminEditMemberModal();
      loadExecMembersRegistry();
    }
  } catch (err) {
    alert("Connection error occurred while updating member biodata.");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Save Biodata Modifications →";
    }
  }
}

let activeResetMemberId = null;

function openAdminResetPasswordModal(memberId, memberCode, fullName) {
  activeResetMemberId = memberId;
  const modal = document.getElementById("modal-admin-reset-password");
  if (!modal) return;

  document.getElementById("reset-display-name").textContent = fullName;
  document.getElementById("reset-display-code").textContent = memberCode;
  modal.classList.remove("hidden");
}

function closeAdminResetPasswordModal() {
  const modal = document.getElementById("modal-admin-reset-password");
  if (modal) modal.classList.add("hidden");
  activeResetMemberId = null;
}

async function confirmAdminResetPassword() {
  if (!activeResetMemberId) return;

  const btn = document.getElementById("btn-admin-confirm-reset");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Resetting...";
  }

  try {
    const res = await fetch(`${API_BASE_URL}/admin/members/${activeResetMemberId}/reset-password`, {
      method: "POST",
      headers: { "Content-Type": "application/json" }
    });

    const data = await res.json();
    if (!res.ok) {
      alert(`⚠️ Password Reset Failed: ${data.detail || "Could not reset password."}`);
    } else {
      alert(`🔑 Success: ${data.message}\n\nDefault Password: ${data.default_password}`);
      closeAdminResetPasswordModal();
    }
  } catch (err) {
    alert("Connection error occurred while resetting password.");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Confirm Reset";
    }
  }
}

function viewMemberStatementFromAdmin(memberId) {
  fetch(`${API_BASE_URL}/members/${memberId}/statement`)
    .then(res => res.json())
    .then(stmt => {
      alert(`📄 Statement for ${stmt.member_code} (${stmt.full_name}):\n\n• Paid-Up Share Equity: ₦${parseFloat(stmt.share_equity_paid).toLocaleString()} (${stmt.units_held} units)\n• Available Liquid Savings: ₦${parseFloat(stmt.available_savings_balance).toLocaleString()}\n• Cumulative Welfare Fund: ₦${parseFloat(stmt.welfare_balance).toLocaleString()}\n• Benefits Qualified: ${stmt.benefits_qualified ? 'YES' : 'NO'}`);
    })
    .catch(err => {
      alert("Could not load statement for this member.");
    });
}

// =============================================================================
// 5. STATUTORY SYSTEM CONFIGURATION & REGULATORY PARAMETERS (RESTRUCTURED)
// =============================================================================
let cachedSystemConfigList = [];
let activeConfigCategory = "all";
let activeConfigSearchQuery = "";

const CONFIG_CATEGORIES = {
  secretariat: {
    name: "Secretariat & Governance",
    icon: "🏛️",
    badgeClass: "bg-indigo-100 text-indigo-900 border-indigo-200",
    keys: [
      "SOCIETY_NAME", "OFFICIAL_EMAIL", "OFFICIAL_PHONE", "REGISTERED_ADDRESS",
      "PRESIDENT_NAME", "GENERAL_SECRETARY_NAME",
      "PRESIDENT_SIGNATURE_PATH", "GENERAL_SECRETARY_SIGNATURE_PATH"
    ]
  },
  dues_welfare: {
    name: "Dues & Welfare",
    icon: "💳",
    badgeClass: "bg-rose-100 text-rose-900 border-rose-200",
    keys: [
      "WELFARE_MONTHLY_LEVY", "MONTHLY_DUE_DAY", "REGISTRATION_FEE", "PASSBOOK_FEE"
    ]
  },
  shares_equity: {
    name: "Share Capital & Equity",
    icon: "📈",
    badgeClass: "bg-amber-100 text-amber-900 border-amber-200",
    keys: [
      "SHARE_UNIT_PRICE", "MIN_SHARE_UNITS", "MAX_SHARE_UNITS", "TARGET_SHARE_CAPITAL", "MIN_SHARE_REMITTANCE_AMOUNT"
    ]
  },
  fin_dividends: {
    name: "Financial Year & Dividends",
    icon: "📅",
    badgeClass: "bg-purple-100 text-purple-900 border-purple-200",
    keys: [
      "FINANCIAL_YEAR_CYCLE", "FINANCIAL_YEAR_START_MONTH",
      "DEFAULT_DIVIDEND_STATUTORY_RESERVE_PCT", "DEFAULT_DIVIDEND_SHARE_WEIGHT_PCT", "DEFAULT_DIVIDEND_SAVINGS_WEIGHT_PCT"
    ]
  },
  banking_tariffs: {
    name: "Commercial Banking & Tariffs",
    icon: "🏦",
    badgeClass: "bg-emerald-100 text-emerald-900 border-emerald-200",
    keys: [
      "BANK_NAME", "BANK_DEBIT_CAMF_RATE", "BANK_DEBIT_STAMP_DUTY_FEE",
      "BANK_DEBIT_STAMP_DUTY_THRESHOLD", "BANK_DEBIT_VAT_RATE", "BANK_DEBIT_TRANSFER_FEE",
      "BANK_DEBIT_CHARGES_BEARER", "BANK_CREDIT_CHARGES_ENABLED"
    ]
  }
};

function getConfigCategoryMeta(key) {
  for (const [catKey, meta] of Object.entries(CONFIG_CATEGORIES)) {
    if (meta.keys.includes(key)) {
      return { catKey, ...meta };
    }
  }
  return {
    catKey: "general",
    name: "General Governance",
    icon: "⚙️",
    badgeClass: "bg-slate-100 text-slate-800 border-slate-200",
    keys: []
  };
}

async function loadSystemConfigTable() {
  const tbody = document.getElementById("system-config-tbody");
  if (!tbody) return;

  tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-slate-400">Loading categorized system parameters...</td></tr>`;

  try {
    const res = await fetch(`${API_BASE_URL}/config?format=full`);
    if (!res.ok) throw new Error("Could not fetch system configuration");
    const configList = await res.json();
    cachedSystemConfigList = configList;

    if (!Array.isArray(configList) || configList.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-slate-400">No configuration records found in database.</td></tr>`;
      return;
    }

    // Update Category Pill Counts
    const allCountEl = document.getElementById("cfg-count-all");
    if (allCountEl) allCountEl.textContent = `(${configList.length})`;

    for (const [catKey, meta] of Object.entries(CONFIG_CATEGORIES)) {
      const countEl = document.getElementById(`cfg-count-${catKey}`);
      if (countEl) {
        const count = configList.filter(item => meta.keys.includes(item.config_key)).length;
        countEl.textContent = `(${count})`;
      }
    }

    renderConfigRows();
  } catch (err) {
    console.warn("Config load error:", err);
    tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-rose-500 font-semibold">⚠️ Failed to load parameters: ${err.message}</td></tr>`;
  }
}
window.loadSystemConfigTable = loadSystemConfigTable;

function filterConfigCategory(catKey) {
  activeConfigCategory = catKey;
  const pills = ["all", "secretariat", "dues_welfare", "shares_equity", "fin_dividends", "banking_tariffs"];
  pills.forEach(p => {
    const btn = document.getElementById(`cfg-cat-pill-${p}`);
    if (btn) {
      if (p === catKey) {
        btn.className = "px-3 py-1.5 rounded-lg text-xs font-bold bg-wmcNavy-900 text-white shadow-sm transition";
      } else {
        btn.className = "px-3 py-1.5 rounded-lg text-xs font-bold bg-slate-100 text-slate-700 hover:bg-slate-200 transition";
      }
    }
  });
  renderConfigRows();
}
window.filterConfigCategory = filterConfigCategory;

function filterConfigSearch(query) {
  activeConfigSearchQuery = (query || "").toLowerCase().trim();
  renderConfigRows();
}
window.filterConfigSearch = filterConfigSearch;

function renderConfigRows() {
  const tbody = document.getElementById("system-config-tbody");
  if (!tbody) return;

  let items = [...(cachedSystemConfigList || [])];

  if (activeConfigCategory !== "all") {
    const catMeta = CONFIG_CATEGORIES[activeConfigCategory];
    if (catMeta) {
      items = items.filter(item => catMeta.keys.includes(item.config_key));
    }
  }

  if (activeConfigSearchQuery) {
    items = items.filter(item => {
      const k = (item.config_key || "").toLowerCase();
      const v = (item.config_value || "").toLowerCase();
      const d = (item.description || "").toLowerCase();
      return k.includes(activeConfigSearchQuery) || v.includes(activeConfigSearchQuery) || d.includes(activeConfigSearchQuery);
    });
  }

  if (items.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-slate-400">No parameters matched the selected category or search filter.</td></tr>`;
    return;
  }

  tbody.innerHTML = items.map(item => {
    const key = item.config_key;
    const val = item.config_value;
    const desc = item.description || "System parameter";
    const updated = item.updated_at ? item.updated_at.slice(0, 16) : "System Default";
    const cat = getConfigCategoryMeta(key);

    const isBillingParam = ["WELFARE_MONTHLY_LEVY", "SHARE_UNIT_PRICE", "REGISTRATION_FEE", "PASSBOOK_FEE"].includes(key);

    // Formatted Value
    let displayVal = val;
    if (["SHARE_UNIT_PRICE", "TARGET_SHARE_CAPITAL", "WELFARE_MONTHLY_LEVY", "REGISTRATION_FEE", "PASSBOOK_FEE", "BANK_DEBIT_STAMP_DUTY_FEE", "BANK_DEBIT_STAMP_DUTY_THRESHOLD", "BANK_DEBIT_TRANSFER_FEE"].includes(key)) {
      displayVal = `<span class="font-bold text-emerald-800">${formatNaira(val)}</span>`;
    } else if (key === "MONTHLY_DUE_DAY") {
      displayVal = `<span class="font-bold text-indigo-900">${val}th of month</span>`;
    } else if (["MIN_SHARE_UNITS", "MAX_SHARE_UNITS"].includes(key)) {
      displayVal = `<span class="font-bold text-amber-800">${val} Units</span>`;
    } else if (["BANK_DEBIT_CAMF_RATE", "BANK_DEBIT_VAT_RATE"].includes(key)) {
      displayVal = `<span class="font-bold text-purple-900">${(parseFloat(val) * 100).toFixed(2)}%</span> <span class="text-[10px] text-slate-400 font-mono">(${val})</span>`;
    } else if (key === "BANK_DEBIT_CHARGES_BEARER") {
      displayVal = `<span class="font-bold px-2 py-0.5 rounded text-[11px] ${val === 'SOCIETY' ? 'bg-blue-100 text-blue-800' : 'bg-amber-100 text-amber-800'}">${val}</span>`;
    } else if (key === "BANK_CREDIT_CHARGES_ENABLED") {
      displayVal = `<span class="font-bold px-2 py-0.5 rounded text-[11px] ${val === '1' || val === 'true' ? 'bg-rose-100 text-rose-800' : 'bg-emerald-100 text-emerald-800'}">${val === '1' || val === 'true' ? 'ENABLED' : 'DISABLED (0% Charges)'}</span>`;
    } else if (key === "OFFICIAL_EMAIL") {
      displayVal = `<span class="font-bold text-amber-700 underline">${val}</span>`;
    }

    return `
      <tr class="hover:bg-slate-50 transition border-b border-slate-100">
        <td class="p-3">
          <div class="flex items-center gap-1.5 flex-wrap">
            <span class="font-mono font-bold text-slate-900 bg-slate-100 px-2 py-0.5 rounded text-[11px]">${key}</span>
            ${isBillingParam ? `<span class="px-1.5 py-0.2 rounded text-[9px] font-black uppercase bg-amber-100 text-amber-900 border border-amber-300">⚡ Billing</span>` : ''}
            ${key === 'OFFICIAL_EMAIL' ? `<span class="px-1.5 py-0.2 rounded text-[9px] font-black uppercase bg-emerald-100 text-emerald-900 border border-emerald-300">🔒 Protected</span>` : ''}
          </div>
        </td>
        <td class="p-3">
          <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-bold border ${cat.badgeClass}">
            <span>${cat.icon}</span>
            <span>${cat.name}</span>
          </span>
        </td>
        <td class="p-3 font-mono text-slate-800">${displayVal}</td>
        <td class="p-3 text-slate-600 text-[11px] max-w-xs leading-tight">${desc}</td>
        <td class="p-3 font-mono text-slate-400 text-[10px] whitespace-nowrap">${updated}</td>
        <td class="p-3 text-center">
          <button onclick="openEditConfigModal('${key}')" class="px-3 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 text-amber-300 font-bold text-[10px] transition shadow-sm active:scale-95">
            ✏️ Edit
          </button>
        </td>
      </tr>
    `;
  }).join("");
}

function openEditConfigModal(configKey) {
  const item = (cachedSystemConfigList || []).find(c => c.config_key === configKey);
  const modal = document.getElementById("modal-edit-config");
  const keyInput = document.getElementById("edit-config-key");
  const descEl = document.getElementById("edit-config-desc");
  const curValEl = document.getElementById("edit-config-current-val");
  const newValInput = document.getElementById("edit-config-new-value");
  const hintEl = document.getElementById("edit-config-hint");
  const invariantAlert = document.getElementById("edit-config-invariant-alert");
  const billingImpactBox = document.getElementById("edit-config-billing-impact-box");
  const dueDayNotice = document.getElementById("edit-config-due-day-notice");

  if (!modal || !keyInput) return;

  const currentVal = item ? item.config_value : "";
  const desc = item ? item.description : "";

  keyInput.value = configKey;
  if (descEl) descEl.textContent = desc || "Parameter loaded from database.";
  if (curValEl) curValEl.textContent = currentVal;
  if (newValInput) {
    newValInput.value = currentVal;
    newValInput.focus();
  }

  // Calculate current & next billing period
  const now = new Date();
  const currentYear = now.getFullYear();
  const currentMonthNum = now.getMonth() + 1; // 1-12
  const currentPeriod = `${currentYear}-${String(currentMonthNum).padStart(2, '0')}`;
  
  let nextYear = currentYear;
  let nextMonthNum = currentMonthNum + 1;
  if (nextMonthNum > 12) {
    nextMonthNum = 1;
    nextYear += 1;
  }
  const nextPeriod = `${nextYear}-${String(nextMonthNum).padStart(2, '0')}`;

  const currentLabelEl = document.getElementById("config-period-current-label");
  const nextLabelEl = document.getElementById("config-period-next-label");
  if (currentLabelEl) currentLabelEl.textContent = currentPeriod;
  if (nextLabelEl) nextLabelEl.textContent = nextPeriod;

  // Check if billing-impacting parameter
  const isBillingParam = ["WELFARE_MONTHLY_LEVY", "SHARE_UNIT_PRICE", "REGISTRATION_FEE", "PASSBOOK_FEE"].includes(configKey);
  if (billingImpactBox) {
    if (isBillingParam) {
      billingImpactBox.classList.remove("hidden");
      // Check if current day past 28th
      const currentDay = now.getDate();
      if (dueDayNotice) {
        if (currentDay > 28) {
          dueDayNotice.classList.remove("hidden");
        } else {
          dueDayNotice.classList.add("hidden");
        }
      }
      const radioCurrent = document.getElementById("config-period-current");
      if (radioCurrent) radioCurrent.checked = true;
    } else {
      billingImpactBox.classList.add("hidden");
    }
  }

  if (configKey === "OFFICIAL_EMAIL") {
    if (invariantAlert) invariantAlert.classList.remove("hidden");
    if (hintEl) hintEl.textContent = "Must always be wealthbridge.coopsociety@gmail.com";
  } else {
    if (invariantAlert) invariantAlert.classList.add("hidden");
    if (["SHARE_UNIT_PRICE", "MIN_SHARE_UNITS", "MAX_SHARE_UNITS", "TARGET_SHARE_CAPITAL", "WELFARE_MONTHLY_LEVY", "REGISTRATION_FEE", "PASSBOOK_FEE"].includes(configKey)) {
      if (hintEl) hintEl.textContent = "Numerical value (e.g., 5000, 300, 1000)";
    } else if (configKey === "MONTHLY_DUE_DAY") {
      if (hintEl) hintEl.textContent = "Calendar day between 1 and 31 (e.g., 28)";
    } else {
      if (hintEl) hintEl.textContent = "Enter updated setting";
    }
  }

  modal.classList.remove("hidden");
}
window.openEditConfigModal = openEditConfigModal;

function closeEditConfigModal() {
  const modal = document.getElementById("modal-edit-config");
  if (modal) modal.classList.add("hidden");
}
window.closeEditConfigModal = closeEditConfigModal;

async function handleSaveSystemConfig(e) {
  e.preventDefault();
  const key = document.getElementById("edit-config-key").value;
  const newVal = document.getElementById("edit-config-new-value").value.trim();
  const saveBtn = document.getElementById("btn-save-config");

  if (!newVal) {
    alert("Configuration value cannot be empty.");
    return;
  }

  // Determine effective period if billing parameter
  let effectivePeriod = null;
  const isBillingParam = ["WELFARE_MONTHLY_LEVY", "SHARE_UNIT_PRICE", "REGISTRATION_FEE", "PASSBOOK_FEE"].includes(key);
  if (isBillingParam) {
    const choiceEl = document.querySelector('input[name="config-effective-period-choice"]:checked');
    const choice = choiceEl ? choiceEl.value : "current";
    const now = new Date();
    const currentYear = now.getFullYear();
    const currentMonthNum = now.getMonth() + 1;
    const currentPeriod = `${currentYear}-${String(currentMonthNum).padStart(2, '0')}`;
    
    let nextYear = currentYear;
    let nextMonthNum = currentMonthNum + 1;
    if (nextMonthNum > 12) {
      nextMonthNum = 1;
      nextYear += 1;
    }
    const nextPeriod = `${nextYear}-${String(nextMonthNum).padStart(2, '0')}`;

    if (choice === "current") {
      effectivePeriod = currentPeriod;
    } else if (choice === "next") {
      effectivePeriod = nextPeriod;
    }
  }

  if (saveBtn) {
    saveBtn.disabled = true;
    saveBtn.innerHTML = `<span>↻</span><span>Saving &amp; Syncing Advices...</span>`;
  }

  try {
    const payload = { config_value: newVal };
    if (effectivePeriod) {
      payload.effective_period = effectivePeriod;
    }

    const res = await fetch(`${API_BASE_URL}/admin/config/${encodeURIComponent(key)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Failed to update configuration parameter.");
    }

    closeEditConfigModal();

    let successMsg = `✅ Successfully updated '${key}' to '${newVal}'.`;
    if (data.recalculation && data.recalculation.recalculated_count !== undefined) {
      const rc = data.recalculation;
      successMsg += `\n\n⚡ Implementation Recalculation: Period ${rc.period}\n• Recalculated Advices: ${rc.recalculated_count}\n• New Total Expected: ${formatNaira(rc.total_expected_sum || 0)}`;
    }
    alert(successMsg);

    await loadSystemConfigTable();
  } catch (err) {
    console.error("Config update error:", err);
    alert(`⚠️ Update Failed: ${err.message}`);
  } finally {
    if (saveBtn) {
      saveBtn.disabled = false;
      saveBtn.innerHTML = `<span>💾</span><span>Save Configuration</span>`;
    }
  }
}
window.handleSaveSystemConfig = handleSaveSystemConfig;

function openRecalculateAdvicesModal() {
  const modal = document.getElementById("modal-recalculate-advices");
  const input = document.getElementById("recalc-advices-period");
  const resBox = document.getElementById("recalc-advices-result-box");
  if (!modal) return;

  const now = new Date();
  const currentPeriod = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
  if (input) input.value = currentPeriod;
  if (resBox) {
    resBox.innerHTML = "";
    resBox.classList.add("hidden");
  }

  modal.classList.remove("hidden");
}
window.openRecalculateAdvicesModal = openRecalculateAdvicesModal;

function closeRecalculateAdvicesModal() {
  const modal = document.getElementById("modal-recalculate-advices");
  if (modal) modal.classList.add("hidden");
}
window.closeRecalculateAdvicesModal = closeRecalculateAdvicesModal;

async function handleRecalculateAdvicesSubmit(e) {
  e.preventDefault();
  const period = document.getElementById("recalc-advices-period").value.trim();
  const btn = document.getElementById("btn-recalculate-advices");
  const resBox = document.getElementById("recalc-advices-result-box");

  if (!period) {
    alert("Billing period is required (e.g. 2026-10).");
    return;
  }

  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span>↻</span><span>Recalculating...</span>`;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/admin/payment-advices/recalculate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ billing_period: period })
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Failed to recalculate payment advices.");
    }

    const rc = data.data || {};
    if (resBox) {
      resBox.innerHTML = `
        <div class="space-y-1">
          <span class="font-bold text-emerald-900 block">✅ Recalculation Complete for ${rc.period}:</span>
          <p class="text-slate-700">• Advices Recalculated: <strong>${rc.recalculated_count}</strong></p>
          <p class="text-slate-700">• New Total Expected: <strong>${formatNaira(rc.total_expected_sum || 0)}</strong></p>
          <p class="text-slate-700">• Total Outstanding: <strong>${formatNaira(rc.total_outstanding_sum || 0)}</strong></p>
        </div>
      `;
      resBox.classList.remove("hidden");
    }
  } catch (err) {
    alert(`⚠️ Recalculation error: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<span>⚡ Run Recalculation</span>`;
    }
  }
}
window.handleRecalculateAdvicesSubmit = handleRecalculateAdvicesSubmit;

// =============================================================================
// 6. UNIVERSAL BANK STATEMENT RECONCILIATION & FLOATING SUSPENSE CONTROLLER
// =============================================================================
let cachedBankStatements = [];
let cachedActiveStatement = null;
let cachedActiveStatementLines = [];
let cachedSuspenseDeposits = [];
let activeReconTierFilter = "ALL";
let cachedAllMembersList = [];
let cachedStatementPreviewFile = null;

async function loadAllMembersForReconciliation() {
  try {
    const res = await fetch(`${API_BASE_URL}/members`);
    if (res.ok) {
      cachedAllMembersList = await res.json();
    }
  } catch (err) {
    console.warn("Could not load members for statement reconciliation:", err);
  }
}

async function loadBankReconciliationDesk() {
  await loadAllMembersForReconciliation();
  await loadBankStatementsList();
  await loadFloatingSuspenseCount();
}
window.loadBankReconciliationDesk = loadBankReconciliationDesk;

async function loadBankStatementsList() {
  try {
    const res = await fetch(`${API_BASE_URL}/treasury/bank-statements`);
    if (!res.ok) throw new Error("Could not fetch bank statements archive");
    const data = await res.json();
    const list = data.data || [];
    cachedBankStatements = list;

    // Populate dropdown
    const select = document.getElementById("recon-statement-select");
    if (select) {
      if (list.length === 0) {
        select.innerHTML = '<option value="">No bank statements uploaded yet</option>';
      } else {
        select.innerHTML = list.map(s => {
          const dt = s.created_at ? s.created_at.slice(0, 16) : "";
          return `<option value="${s.id}">${s.bank_name} &bull; ${s.filename} (${s.total_lines} lines - ₦${(s.total_credit_amount || 0).toLocaleString()}) [${dt}]</option>`;
        }).join("");
      }
    }

    // Render history table
    renderStatementHistoryTable();

    // If active statement not selected, select first
    if (list.length > 0) {
      const activeId = cachedActiveStatement ? cachedActiveStatement.id : list[0].id;
      if (select) select.value = activeId;
      await loadSelectedStatement(activeId);
    } else {
      // Empty state
      const tbody = document.getElementById("recon-statement-lines-tbody");
      if (tbody) {
        tbody.innerHTML = `
          <tr>
            <td colspan="6" class="p-8 text-center space-y-2">
              <span class="text-3xl block">📑</span>
              <p class="font-bold text-slate-700">No Commercial Bank Statement Uploaded</p>
              <p class="text-xs text-slate-500">Upload your Polaris Bank statement (CSV, Excel .xlsx, or PDF) to start automated 3-way matching.</p>
              <button onclick="openBankStatementUploadModal()" class="mt-2 px-4 py-2 rounded-xl bg-blue-600 text-white font-bold text-xs hover:bg-blue-500 transition shadow-sm">
                📤 Upload Bank Statement
              </button>
            </td>
          </tr>
        `;
      }
    }
  } catch (err) {
    console.warn("Error loading bank statements:", err);
  }
}
window.loadBankStatementsList = loadBankStatementsList;

async function loadFloatingSuspenseCount() {
  try {
    const res = await fetch(`${API_BASE_URL}/treasury/floating-suspense?status=FLOATING`);
    if (res.ok) {
      const data = await res.json();
      const items = data.data || [];
      const badge = document.getElementById("recon-suspense-count-badge");
      if (badge) badge.textContent = items.length;
      
      const tabBadge = document.getElementById("tab-reconciliation-badge");
      if (tabBadge) tabBadge.textContent = items.length;
    }
  } catch (e) {
    console.warn("Could not load suspense count:", e);
  }
}

function switchReconciliationSubTab(subTab) {
  const tabs = ["statement", "suspense", "history"];
  tabs.forEach(t => {
    const view = document.getElementById(`recon-subview-${t}`);
    const btn = document.getElementById(`recon-subtab-btn-${t}`);
    if (view) {
      if (t === subTab) {
        view.classList.remove("hidden");
      } else {
        view.classList.add("hidden");
      }
    }
    if (btn) {
      if (t === subTab) {
        btn.className = "px-4 py-2 rounded-xl text-xs font-bold bg-wmcNavy-950 text-amber-300 shadow-sm transition flex items-center gap-1.5";
      } else {
        btn.className = "px-4 py-2 rounded-xl text-xs font-bold bg-slate-100 text-slate-700 hover:bg-slate-200 transition flex items-center gap-1.5";
      }
    }
  });

  if (subTab === "suspense") {
    loadFloatingSuspenseRegistry();
  } else if (subTab === "history") {
    renderStatementHistoryTable();
  }
}
window.switchReconciliationSubTab = switchReconciliationSubTab;

async function loadSelectedStatement(statementId) {
  if (!statementId) return;
  const tbody = document.getElementById("recon-statement-lines-tbody");
  if (tbody) tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-slate-400">Loading statement lines &amp; matching records...</td></tr>`;

  try {
    const res = await fetch(`${API_BASE_URL}/treasury/bank-statements/${statementId}`);
    if (!res.ok) throw new Error("Could not retrieve statement details");
    const data = await res.json();
    const payload = data.data || {};
    cachedActiveStatement = payload.statement || {};
    cachedActiveStatementLines = payload.lines || [];

    // Header info
    const bankEl = document.getElementById("recon-statement-bank-name");
    const periodEl = document.getElementById("recon-statement-period");
    if (bankEl) bankEl.textContent = cachedActiveStatement.bank_name || "Polaris Bank Limited";
    if (periodEl) periodEl.textContent = `Period: ${cachedActiveStatement.period_start || '--'} to ${cachedActiveStatement.period_end || '--'} &bull; Uploaded: ${(cachedActiveStatement.created_at || '').slice(0, 16)}`;

    // KPI Tiles
    const stats = payload.statistics || {};
    const totalCreditsEl = document.getElementById("recon-stat-total-credits");
    const totalLinesEl = document.getElementById("recon-stat-total-lines");
    const alreadyEl = document.getElementById("recon-stat-already-reconciled");
    const confirmedEl = document.getElementById("recon-stat-confirmed");
    const suggestedEl = document.getElementById("recon-stat-suggested");
    const unmatchedEl = document.getElementById("recon-stat-unmatched");

    if (totalCreditsEl) totalCreditsEl.textContent = formatNaira(cachedActiveStatement.total_credit_amount || 0);
    if (totalLinesEl) totalLinesEl.textContent = `${cachedActiveStatementLines.length} statement lines`;
    if (alreadyEl) alreadyEl.textContent = stats.already_reconciled || 0;
    if (confirmedEl) confirmedEl.textContent = stats.confirmed_matches || 0;
    if (suggestedEl) suggestedEl.textContent = stats.suggested_matches || 0;
    if (unmatchedEl) unmatchedEl.textContent = stats.unmatched || 0;

    renderStatementLinesTable();
  } catch (err) {
    console.error("Error loading statement details:", err);
    if (tbody) tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-rose-500 font-semibold">⚠️ Failed to load statement lines: ${err.message}</td></tr>`;
  }
}
window.loadSelectedStatement = loadSelectedStatement;

function filterStatementLines(tier) {
  activeReconTierFilter = tier;
  const tiers = ["ALL", "CONFIRMED_MATCH", "SUGGESTED_MATCH", "UNMATCHED", "ALREADY_RECONCILED", "BOOKED_TO_SUSPENSE"];
  tiers.forEach(t => {
    const idMap = {
      "ALL": "recon-filter-all",
      "CONFIRMED_MATCH": "recon-filter-confirmed",
      "SUGGESTED_MATCH": "recon-filter-suggested",
      "UNMATCHED": "recon-filter-unmatched",
      "ALREADY_RECONCILED": "recon-filter-already",
      "BOOKED_TO_SUSPENSE": "recon-filter-suspense"
    };
    const btn = document.getElementById(idMap[t]);
    if (btn) {
      if (t === tier) {
        btn.className = "px-2.5 py-1 rounded-lg text-xs font-bold bg-wmcNavy-900 text-white shadow-sm transition";
      } else {
        btn.className = "px-2.5 py-1 rounded-lg text-xs font-bold bg-slate-100 text-slate-700 hover:bg-slate-200 transition";
      }
    }
  });
  renderStatementLinesTable();
}
window.filterStatementLines = filterStatementLines;

function renderStatementLinesTable() {
  const tbody = document.getElementById("recon-statement-lines-tbody");
  if (!tbody) return;

  let lines = [...(cachedActiveStatementLines || [])];
  if (activeReconTierFilter !== "ALL") {
    lines = lines.filter(l => l.match_status === activeReconTierFilter);
  }

  if (lines.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-slate-400">No statement lines found for the active filter '${activeReconTierFilter}'.</td></tr>`;
    return;
  }

  tbody.innerHTML = lines.map(line => {
    const status = line.match_status;
    const creditVal = (line.deposit_amount !== undefined ? line.deposit_amount : line.credit_amount) || 0;
    const debitVal = (line.withdrawal_amount !== undefined ? line.withdrawal_amount : line.debit_amount) || 0;
    const isCredit = creditVal > 0;
    const amountFormatted = isCredit ? formatNaira(creditVal) : `- ${formatNaira(debitVal)}`;

    // Status Badge & Cooperator Details
    let statusBadge = "";
    let actionBtn = "";

    if (status === "ALREADY_RECONCILED") {
      statusBadge = `
        <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-black bg-emerald-100 text-emerald-800 border border-emerald-200">
          <span>🛡️</span><span>Verified Receipt &bull; Duplicate Prevented</span>
        </span>
        <div class="text-[10px] text-slate-600 font-medium mt-0.5">
          ${line.matched_cooperator_name ? `${line.matched_cooperator_name} (${line.matched_cooperator_code || ''})` : (line.reconciliation_notes || 'Already recorded in ledger')}
        </div>
      `;
      actionBtn = `
        <div class="flex items-center gap-1.5 justify-end">
          <span class="text-[10px] text-slate-400 font-mono italic">Safe &amp; Protected</span>
          <button onclick="purgeStatementLineWithComment(${line.id})" title="Purge line with comment" class="px-2 py-1 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 font-bold text-[10px] transition">🗑️</button>
        </div>
      `;
    } else if (status === "CONFIRMED_MATCH") {
      statusBadge = `
        <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-black bg-blue-100 text-blue-900 border border-blue-200">
          <span>🟢</span><span>Confirmed Member Match</span>
        </span>
        <div class="text-[10px] text-blue-900 font-bold mt-0.5">
          ${line.matched_cooperator_name} (${line.matched_cooperator_code})
        </div>
      `;
      actionBtn = `
        <div class="flex items-center gap-1 justify-end">
          <button onclick="approveStatementLineFast(${line.id}, ${line.matched_member_id})" class="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-bold text-[10px] transition shadow-sm active:scale-95">
            ✅ 1-Click Reconcile
          </button>
          <button onclick="purgeStatementLineWithComment(${line.id})" title="Purge line with comment" class="px-2 py-1 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 font-bold text-[10px] transition">🗑️</button>
        </div>
      `;
    } else if (status === "SUGGESTED_MATCH") {
      statusBadge = `
        <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-black bg-amber-100 text-amber-900 border border-amber-200">
          <span>🟡</span><span>Suggested Candidate Match</span>
        </span>
        <div class="text-[10px] text-amber-900 font-semibold mt-0.5">
          ${line.matched_cooperator_name} (${line.matched_cooperator_code})
        </div>
      `;
      actionBtn = `
        <div class="flex items-center gap-1 justify-end">
          <button onclick="openMatchStatementLineModal(${line.id})" class="px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-black text-[10px] transition shadow-sm active:scale-95">
            🔍 Review &amp; Match
          </button>
          <button onclick="purgeStatementLineWithComment(${line.id})" title="Purge line with comment" class="px-2 py-1 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 font-bold text-[10px] transition">🗑️</button>
        </div>
      `;
    } else if (status === "UNMATCHED") {
      statusBadge = `
        <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-black bg-rose-100 text-rose-900 border border-rose-200">
          <span>⚪</span><span>Unidentified Deposit</span>
        </span>
      `;
      actionBtn = `
        <div class="flex items-center gap-1 justify-end">
          <button onclick="bookLineToSuspenseFast(${line.id})" title="Log to GL 2040 Suspense until claimed" class="px-2.5 py-1 rounded-lg bg-purple-900 hover:bg-purple-800 text-amber-300 font-bold text-[10px] transition shadow-sm active:scale-95">
            📦 Suspense
          </button>
          <button onclick="openMatchStatementLineModal(${line.id})" class="px-2.5 py-1 rounded-lg border border-slate-300 hover:bg-slate-100 text-slate-700 font-bold text-[10px] transition">
            👤 Match
          </button>
          <button onclick="purgeStatementLineWithComment(${line.id})" title="Purge line with comment" class="px-2 py-1 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 font-bold text-[10px] transition">🗑️</button>
        </div>
      `;
    } else if (status === "DEBIT_OUTFLOW") {
      statusBadge = `
        <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-black bg-slate-200 text-slate-800 border border-slate-300">
          <span>🔴</span><span>Debit / Bank Charge</span>
        </span>
      `;
      actionBtn = `
        <div class="flex items-center gap-1 justify-end">
          <button onclick="openMatchStatementLineModal(${line.id})" class="px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-[10px] transition shadow-sm">
            🏛️ Match GL
          </button>
          <button onclick="purgeStatementLineWithComment(${line.id})" title="Purge line with comment" class="px-2 py-1 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 font-bold text-[10px] transition">🗑️</button>
        </div>
      `;
    } else if (status === "BOOKED_TO_SUSPENSE") {
      statusBadge = `
        <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-black bg-purple-100 text-purple-900 border border-purple-200">
          <span>📦</span><span>In Suspense (GL 2040)</span>
        </span>
      `;
      actionBtn = `
        <button onclick="switchReconciliationSubTab('suspense')" class="px-2.5 py-1 rounded-lg bg-amber-100 hover:bg-amber-200 text-amber-900 font-bold text-[10px] transition">
          View in Suspense
        </button>
      `;
    } else if (status === "RECONCILED") {
      statusBadge = `
        <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-black bg-teal-100 text-teal-900 border border-teal-200">
          <span>✅</span><span>Reconciled &amp; Distributed</span>
        </span>
      `;
      actionBtn = `<span class="text-[10px] text-teal-700 font-bold font-mono">Distributed</span>`;
    }

    return `
      <tr class="hover:bg-slate-50 transition border-b border-slate-100">
        <td class="p-3 font-mono text-slate-600 whitespace-nowrap text-[11px]">${line.transaction_date || '--'}</td>
        <td class="p-3 font-mono font-bold text-slate-800 text-[11px]">${line.reference_number || '--'}</td>
        <td class="p-3 font-mono text-slate-700 text-[11px] max-w-xs break-words">${line.narration || '--'}</td>
        <td class="p-3 font-mono font-black ${isCredit ? 'text-emerald-800' : 'text-slate-400'} text-xs">${amountFormatted}</td>
        <td class="p-3">${statusBadge}</td>
        <td class="p-3 text-right whitespace-nowrap">${actionBtn}</td>
      </tr>
    `;
  }).join("");
}

async function approveStatementLineFast(lineId, memberId) {
  if (!confirm("Confirm reconciliation and payment distribution?")) return;
  try {
    const res = await fetch(`${API_BASE_URL}/treasury/bank-statements/lines/${lineId}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ member_id: memberId, notes: "Approved via 1-click reconciliation" })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Approval failed.");
    alert("✅ Payment reconciled and distributed.");
    if (cachedActiveStatement) {
      await loadSelectedStatement(cachedActiveStatement.id);
    }
  } catch (err) {
    alert(`⚠️ Reconciliation Error: ${err.message}`);
  }
}
window.approveStatementLineFast = approveStatementLineFast;

async function bookLineToSuspenseFast(lineId) {
  if (!confirm("Move this deposit to Suspense until claimed?")) return;
  try {
    const res = await fetch(`${API_BASE_URL}/treasury/bank-statements/lines/${lineId}/suspense`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ notes: "Unidentified bank credit booked to GL 2040 suspense" })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to book to suspense.");
    alert("📦 Deposit successfully booked to Floating Suspense (GL 2040)!");
    await loadFloatingSuspenseCount();
    if (cachedActiveStatement) {
      await loadSelectedStatement(cachedActiveStatement.id);
    }
  } catch (err) {
    alert(`⚠️ Suspense Error: ${err.message}`);
  }
}
window.bookLineToSuspenseFast = bookLineToSuspenseFast;

async function purgeStatementLineWithComment(lineId) {
  const comment = prompt("Enter a reason/comment for purging this statement row (recorded in Audit Log):");
  if (comment === null) return;
  const cleanComment = comment.trim();
  if (cleanComment.length < 3) {
    alert("Please enter a comment of at least 3 characters.");
    return;
  }
  try {
    const res = await fetch(`${API_BASE_URL}/treasury/bank-statements/lines/${lineId}/purge`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ comment: cleanComment })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to purge statement line.");
    if (cachedActiveStatement) {
      await loadSelectedStatement(cachedActiveStatement.id);
    }
  } catch (err) {
    alert(`⚠️ Purge Error: ${err.message}`);
  }
}
window.purgeStatementLineWithComment = purgeStatementLineWithComment;

async function loadStatementMatchGlAccounts() {
  const glSelect = document.getElementById("match-line-gl-select");
  if (!glSelect) return;
  if (!window._cachedCoaAccounts) {
    try {
      const res = await fetch(`${API_BASE_URL}/accounting/chart-of-accounts`);
      const data = await res.json();
      if (res.ok) window._cachedCoaAccounts = data.data || data.accounts || [];
    } catch (e) {
      console.warn("Failed to load COA accounts:", e);
    }
  }
  const accounts = (window._cachedCoaAccounts || []).filter(a => a.account_code !== "1010");
  glSelect.innerHTML = '<option value="">Select Administrative / GL Account...</option>' +
    accounts.map(a => `<option value="${a.account_code}">${a.account_code} — ${a.account_name} (${a.account_type})</option>`).join("");
}

function setStatementMatchMode(mode) {
  const modeInput = document.getElementById("match-line-mode");
  const btnMember = document.getElementById("btn-match-mode-member");
  const btnAdmin = document.getElementById("btn-match-mode-admin");
  const memberGrp = document.getElementById("match-line-member-group");
  const glGrp = document.getElementById("match-line-gl-group");
  const memberInfo = document.getElementById("match-line-member-info");
  const glInfo = document.getElementById("match-line-gl-info");

  if (modeInput) modeInput.value = mode;
  const isAdmin = mode === "ADMIN";
  if (memberGrp) memberGrp.classList.toggle("hidden", isAdmin);
  if (memberInfo) memberInfo.classList.toggle("hidden", isAdmin);
  if (glGrp) glGrp.classList.toggle("hidden", !isAdmin);
  if (glInfo) glInfo.classList.toggle("hidden", !isAdmin);

  if (btnMember && btnAdmin) {
    btnMember.className = !isAdmin
      ? "p-2.5 rounded-xl border-2 border-blue-600 bg-blue-50 text-blue-950 font-bold text-xs transition"
      : "p-2.5 rounded-xl border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 font-bold text-xs transition";
    btnAdmin.className = isAdmin
      ? "p-2.5 rounded-xl border-2 border-indigo-600 bg-indigo-50 text-indigo-950 font-bold text-xs transition"
      : "p-2.5 rounded-xl border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 font-bold text-xs transition";
  }
}
window.setStatementMatchMode = setStatementMatchMode;

async function toggleMatchAlreadyRecorded(checked) {
  const existingGrp = document.getElementById("match-line-existing-group");
  const targetWrap = document.getElementById("match-line-target-wrapper");
  const memberInfo = document.getElementById("match-line-member-info");
  const glInfo = document.getElementById("match-line-gl-info");
  const existingSel = document.getElementById("match-line-existing-select");
  const lineId = parseInt((document.getElementById("match-line-id") || {}).value || "0");

  if (existingGrp) existingGrp.classList.toggle("hidden", !checked);
  if (targetWrap) targetWrap.classList.toggle("hidden", checked);
  if (checked) {
    if (memberInfo) memberInfo.classList.add("hidden");
    if (glInfo) glInfo.classList.add("hidden");
    if (existingSel && lineId) {
      existingSel.innerHTML = '<option value="">Loading ledger transactions around statement date...</option>';
      try {
        const res = await fetch(`${API_BASE_URL}/treasury/bank-statements/lines/${lineId}/candidate-ledger-entries`);
        const data = await res.json();
        const candidates = (data.data && data.data.candidates) || [];
        if (candidates.length === 0) {
          existingSel.innerHTML = '<option value="">No ledger transactions found within ±7 days</option>';
        } else {
          existingSel.innerHTML = '<option value="">Select matching ledger transaction...</option>' +
            candidates.map(c => {
              const amtStr = formatNaira(c.total_debit);
              const refStr = c.source_reference ? ` [${c.source_reference}]` : "";
              const narr = String(c.narration || "").slice(0, 65);
              return `<option value="${c.id}">${c.entry_date} • ${amtStr} • ${c.entry_number}${refStr} — ${narr} (${c.status})</option>`;
            }).join("");
        }
      } catch (err) {
        existingSel.innerHTML = `<option value="">Error loading candidates: ${err.message}</option>`;
      }
    }
  } else {
    const mode = (document.getElementById("match-line-mode") || {}).value || "MEMBER";
    setStatementMatchMode(mode);
  }
}
window.toggleMatchAlreadyRecorded = toggleMatchAlreadyRecorded;

async function openMatchStatementLineModal(lineId) {
  const line = (cachedActiveStatementLines || []).find(l => l.id === lineId);
  if (!line) return;

  const modal = document.getElementById("modal-match-statement-line");
  const idInput = document.getElementById("match-line-id");
  const dateEl = document.getElementById("match-line-date");
  const refEl = document.getElementById("match-line-ref");
  const amtEl = document.getElementById("match-line-amount");
  const narrEl = document.getElementById("match-line-narration");
  const select = document.getElementById("match-line-member-select");
  const notesInput = document.getElementById("match-line-notes");
  const alreadyChk = document.getElementById("match-line-already-recorded");

  if (!modal) return;
  idInput.value = line.id;
  if (notesInput) notesInput.value = "";
  if (alreadyChk) alreadyChk.checked = false;
  const existingGrp = document.getElementById("match-line-existing-group");
  const targetWrap = document.getElementById("match-line-target-wrapper");
  if (existingGrp) existingGrp.classList.add("hidden");
  if (targetWrap) targetWrap.classList.remove("hidden");

  const dep = Number((line.deposit_amount !== undefined ? line.deposit_amount : line.credit_amount) || 0);
  const wth = Number((line.withdrawal_amount !== undefined ? line.withdrawal_amount : line.debit_amount) || 0);
  const isDebitLine = dep <= 0 && wth > 0;

  if (dateEl) dateEl.textContent = line.transaction_date;
  if (refEl) refEl.textContent = line.reference_number || line.reference || "--";
  if (amtEl) {
    amtEl.textContent = isDebitLine ? `- ${formatNaira(wth)} (DEBIT)` : formatNaira(dep);
    amtEl.className = isDebitLine ? "text-base font-black text-rose-700 font-mono" : "text-base font-black text-emerald-800 font-mono";
  }
  if (narrEl) narrEl.textContent = line.narration;

  if (select) {
    select.innerHTML = '<option value="">Select Member...</option>' +
      (cachedAllMembersList || []).map(m => {
        const isSelected = line.matched_member_id === m.id ? 'selected' : '';
        return `<option value="${m.id}" ${isSelected}>${m.first_name} ${m.last_name} (${m.member_code})</option>`;
      }).join("");
  }

  await loadStatementMatchGlAccounts();
  setStatementMatchMode(isDebitLine ? "ADMIN" : "MEMBER");

  modal.classList.remove("hidden");
}
window.openMatchStatementLineModal = openMatchStatementLineModal;

function closeMatchStatementLineModal() {
  const modal = document.getElementById("modal-match-statement-line");
  if (modal) modal.classList.add("hidden");
}
window.closeMatchStatementLineModal = closeMatchStatementLineModal;

async function handleApproveStatementMatchSubmit(e) {
  e.preventDefault();
  const lineId = parseInt(document.getElementById("match-line-id").value);
  const alreadyRecorded = Boolean((document.getElementById("match-line-already-recorded") || {}).checked);
  const linkedJeId = parseInt((document.getElementById("match-line-existing-select") || {}).value || "0");
  const mode = (document.getElementById("match-line-mode") || {}).value || "MEMBER";
  const isAdmin = !alreadyRecorded && mode === "ADMIN";
  const memberId = parseInt((document.getElementById("match-line-member-select") || {}).value || "0");
  const glCode = (document.getElementById("match-line-gl-select") || {}).value || "";
  const notes = document.getElementById("match-line-notes").value.trim();
  const btn = document.getElementById("btn-confirm-match-line");

  if (alreadyRecorded && !linkedJeId) {
    alert("Select the existing ledger transaction that matches this statement line.");
    return;
  }
  if (!alreadyRecorded && !isAdmin && !memberId) {
    alert("Select a member for this payment.");
    return;
  }
  if (isAdmin && !glCode) {
    alert("Select an Administrative / GL Account.");
    return;
  }

  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span>↻</span><span>${alreadyRecorded ? "Linking & Confirming..." : isAdmin ? "Posting to GL..." : "Distributing Funds..."}</span>`;
  }

  try {
    const payload = alreadyRecorded
      ? { is_already_recorded: true, linked_journal_entry_id: linkedJeId, notes: notes }
      : isAdmin
        ? { is_administrative: true, admin_gl_code: glCode, notes: notes }
        : { member_id: memberId, is_administrative: false, notes: notes };
    const res = await fetch(`${API_BASE_URL}/treasury/bank-statements/lines/${lineId}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Approval failed.");
    closeMatchStatementLineModal();
    alert(
      alreadyRecorded
        ? "🛡️ Linked to existing ledger entry and tagged CONFIRMED (no duplicate posted)!"
        : isAdmin
          ? `✅ Posted statement line to GL ${glCode} and tagged CONFIRMED!`
          : "✅ Payment recorded, member accounts updated, and tagged CONFIRMED!"
    );
    if (cachedActiveStatement) {
      await loadSelectedStatement(cachedActiveStatement.id);
    }
  } catch (err) {
    alert(`⚠️ Error: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<span>✅ Approve &amp; Allocate Funds</span>`;
    }
  }
}
window.handleApproveStatementMatchSubmit = handleApproveStatementMatchSubmit;

// Upload Modal Controller
function openBankStatementUploadModal() {
  const modal = document.getElementById("modal-upload-bank-statement");
  const form = document.getElementById("form-upload-bank-statement");
  const mapContainer = document.getElementById("stmt-mapping-container");
  const loading = document.getElementById("stmt-preview-loading");

  if (form) form.reset();
  if (mapContainer) mapContainer.classList.add("hidden");
  if (loading) loading.classList.add("hidden");
  cachedStatementPreviewFile = null;

  if (modal) modal.classList.remove("hidden");
}
window.openBankStatementUploadModal = openBankStatementUploadModal;

function closeBankStatementUploadModal() {
  const modal = document.getElementById("modal-upload-bank-statement");
  if (modal) modal.classList.add("hidden");
}
window.closeBankStatementUploadModal = closeBankStatementUploadModal;

function handleStatementFileChosen(input) {
  if (input.files && input.files[0]) {
    cachedStatementPreviewFile = input.files[0];
    requestStatementPreview();
  }
}
window.handleStatementFileChosen = handleStatementFileChosen;

async function requestStatementPreview() {
  const fileInput = document.getElementById("stmt-upload-file");
  const file = cachedStatementPreviewFile || (fileInput && fileInput.files ? fileInput.files[0] : null);
  if (!file) {
    alert("Please select a statement file first (CSV, XLSX, or PDF).");
    return;
  }

  const loading = document.getElementById("stmt-preview-loading");
  const mapContainer = document.getElementById("stmt-mapping-container");
  if (loading) loading.classList.remove("hidden");
  if (mapContainer) mapContainer.classList.add("hidden");

  try {
    const formData = new FormData();
    formData.append("file", file);

    const res = await fetch(`${API_BASE_URL}/treasury/bank-statements/preview`, {
      method: "POST",
      body: formData
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to parse headers.");

    const headers = data.headers || [];
    const suggested = data.suggested_mapping || data.detected_mapping || {};
    const previewRows = data.preview_rows || [];

    // Populate selects
    const mapFields = ["date", "reference", "narration", "credit", "debit", "balance"];
    mapFields.forEach(f => {
      const sel = document.getElementById(`map-col-${f}`);
      if (sel) {
        sel.innerHTML = '<option value="">-- Ignore / Not Present --</option>' +
          headers.map(h => `<option value="${h}" ${suggested[f] === h ? 'selected' : ''}>${h}</option>`).join("");
      }
    });

    // Sample preview table
    const thead = document.getElementById("stmt-sample-preview-thead");
    const tbody = document.getElementById("stmt-sample-preview-tbody");
    if (thead) {
      thead.innerHTML = headers.map(h => `<th class="p-2 border-b font-mono">${h}</th>`).join("");
    }
    if (tbody) {
      tbody.innerHTML = previewRows.slice(0, 5).map(row => {
        return `<tr>${headers.map(h => `<td class="p-2 font-mono text-[10px] text-slate-700">${row[h] !== undefined ? row[h] : ''}</td>`).join("")}</tr>`;
      }).join("");
    }

    const rowCount = data.total_raw_rows ?? data.total_extracted ?? 0;
    const infoEl = document.getElementById("stmt-detected-file-info");
    if (infoEl) infoEl.textContent = `${data.filename} (${rowCount} rows detected)`;

    if (loading) loading.classList.add("hidden");
    if (mapContainer) mapContainer.classList.remove("hidden");
  } catch (err) {
    if (loading) loading.classList.add("hidden");
    alert(`⚠️ Preview Error: ${err.message}`);
  }
}
window.requestStatementPreview = requestStatementPreview;

async function handleStatementUploadSubmit(e) {
  e.preventDefault();
  const fileInput = document.getElementById("stmt-upload-file");
  const file = cachedStatementPreviewFile || (fileInput && fileInput.files ? fileInput.files[0] : null);
  const bankName = document.getElementById("stmt-upload-bank-name").value;
  const btn = document.getElementById("btn-process-statement");

  if (!file) {
    alert("Please select a statement file.");
    return;
  }

  const colDate = document.getElementById("map-col-date").value;
  const colRef = document.getElementById("map-col-reference").value;
  const colNarr = document.getElementById("map-col-narration").value;
  const colCred = document.getElementById("map-col-credit").value;
  const colDeb = document.getElementById("map-col-debit").value;
  const colBal = document.getElementById("map-col-balance").value;

  if (!colDate || !colNarr || !colCred) {
    alert("Please ensure Date, Narration, and Inward Credit columns are mapped.");
    return;
  }

  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span>↻</span><span>Ingesting &amp; Matching Transactions...</span>`;
  }

  try {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("bank_name", bankName);
    if (colDate) formData.append("col_date", colDate);
    if (colRef) formData.append("col_reference", colRef);
    if (colNarr) formData.append("col_narration", colNarr);
    if (colCred) formData.append("col_credit", colCred);
    if (colDeb) formData.append("col_debit", colDeb);
    if (colBal) formData.append("col_balance", colBal);

    const res = await fetch(`${API_BASE_URL}/treasury/bank-statements/upload`, {
      method: "POST",
      body: formData
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Statement processing failed.");

    closeBankStatementUploadModal();

    const summary = data.summary || {};
    alert(
      `✅ Bank statement processed.\n\n` +
      `• Inflow Lines: ${summary.total_lines}\n` +
      `• Total Inflow: ${formatNaira(summary.total_credit_amount || 0)}\n` +
      `• 🛡️ Already Reconciled: ${summary.already_reconciled}\n` +
      `• 🟢 Confirmed Matches: ${summary.confirmed_matches}\n` +
      `• 🟡 Suggested Matches: ${summary.suggested_matches}\n` +
      `• ⚪ Unmatched: ${summary.unmatched}`
    );

    await loadBankStatementsList();
    if (data.statement_id) {
      await loadSelectedStatement(data.statement_id);
    }
  } catch (err) {
    alert(`⚠️ Upload Error: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<span>⚙️ Confirm &amp; Reconcile Statement</span>`;
    }
  }
}
window.handleStatementUploadSubmit = handleStatementUploadSubmit;

// Floating Suspense Registry Controller
let currentSuspenseFilter = 'FLOATING';

function filterSuspenseDeposits(filter) {
  currentSuspenseFilter = filter;
  const btnFloating = document.getElementById("suspense-filter-floating");
  const btnClaimed = document.getElementById("suspense-filter-claimed");
  const btnAll = document.getElementById("suspense-filter-all");

  [btnFloating, btnClaimed, btnAll].forEach(b => {
    if (b) {
      b.className = "px-3 py-1 rounded-lg text-xs font-semibold text-slate-600 hover:text-slate-900 transition";
    }
  });

  if (filter === 'FLOATING' && btnFloating) {
    btnFloating.className = "px-3 py-1 rounded-lg text-xs font-bold bg-white text-slate-800 shadow-sm transition";
  } else if (filter === 'CLAIMED' && btnClaimed) {
    btnClaimed.className = "px-3 py-1 rounded-lg text-xs font-bold bg-white text-slate-800 shadow-sm transition";
  } else if (filter === 'ALL' && btnAll) {
    btnAll.className = "px-3 py-1 rounded-lg text-xs font-bold bg-white text-slate-800 shadow-sm transition";
  }

  loadFloatingSuspenseRegistry(filter);
}
window.filterSuspenseDeposits = filterSuspenseDeposits;

async function loadFloatingSuspenseRegistry(filter = currentSuspenseFilter) {
  const tbody = document.getElementById("recon-suspense-deposits-tbody");
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-slate-400">Loading floating suspense deposits...</td></tr>`;

  try {
    const query = filter && filter !== 'ALL' ? `?status=${filter}` : '';
    const res = await fetch(`${API_BASE_URL}/treasury/floating-suspense${query}`, {
      headers: getAuthHeaders()
    });
    if (!res.ok) throw new Error("Could not fetch suspense deposits");
    const data = await res.json();
    const items = data.data || [];
    cachedSuspenseDeposits = items;

    // Calculate total floating
    const floatingTotal = items
      .filter(i => i.status === "FLOATING")
      .reduce((sum, i) => sum + (parseFloat(i.amount) || 0), 0);
    
    const totalEl = document.getElementById("recon-suspense-total-amount");
    if (totalEl) totalEl.textContent = `${formatNaira(floatingTotal)} In Suspense`;

    if (items.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-slate-400">No floating deposits found in GL 2040 Suspense. All bank deposits have been allocated.</td></tr>`;
      return;
    }

    tbody.innerHTML = items.map(d => {
      const isFloating = d.status === "FLOATING";
      const statusBadge = isFloating
        ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-amber-100 text-amber-900 border border-amber-300">📦 FLOATING</span>`
        : `<span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-emerald-100 text-emerald-900 border border-emerald-300">✅ CLAIMED</span>`;

      const actionBtn = isFloating
        ? `<button onclick="openAllocateSuspenseModal(${d.id})" class="px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-[10px] shadow-sm active:scale-95">👤 Allocate to Member</button>`
        : `<span class="text-[10px] text-emerald-800 font-bold">${d.claimed_by_name || 'Member'} (${d.claimed_by_code || ''})</span>`;

      return `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100">
          <td class="p-3 font-mono text-slate-600 text-[11px]">${d.deposit_date || '--'}</td>
          <td class="p-3 font-semibold text-slate-800 text-[11px]">${d.bank_name || 'Polaris Bank'}</td>
          <td class="p-3 font-mono font-bold text-slate-900 text-[11px]">${d.reference_number || '--'}</td>
          <td class="p-3 font-mono text-slate-700 text-[11px] max-w-xs break-words">${d.narration || '--'}</td>
          <td class="p-3 font-mono font-black text-amber-900 text-xs">${formatNaira(d.amount)}</td>
          <td class="p-3">${statusBadge}</td>
          <td class="p-3 text-right whitespace-nowrap">${actionBtn}</td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-rose-500">⚠️ Error loading suspense: ${err.message}</td></tr>`;
  }
}
window.loadFloatingSuspenseRegistry = loadFloatingSuspenseRegistry;

function openAllocateSuspenseModal(depositId) {
  const d = (cachedSuspenseDeposits || []).find(item => item.id === depositId);
  if (!d) return;

  const modal = document.getElementById("modal-allocate-suspense");
  const idInput = document.getElementById("alloc-suspense-id");
  const dateEl = document.getElementById("alloc-suspense-date");
  const refEl = document.getElementById("alloc-suspense-ref");
  const amtEl = document.getElementById("alloc-suspense-amount");
  const narrEl = document.getElementById("alloc-suspense-narration");
  const select = document.getElementById("alloc-suspense-member-select");

  if (!modal) return;
  idInput.value = d.id;
  if (dateEl) dateEl.textContent = d.deposit_date;
  if (refEl) refEl.textContent = d.reference_number || "--";
  if (amtEl) amtEl.textContent = formatNaira(d.amount);
  if (narrEl) narrEl.textContent = d.narration;

  if (select) {
    select.innerHTML = '<option value="">Select the member who claimed this deposit...</option>' +
      (cachedAllMembersList || []).map(m => {
        return `<option value="${m.id}">${m.first_name} ${m.last_name} (${m.member_code})</option>`;
      }).join("");
  }

  modal.classList.remove("hidden");
}
window.openAllocateSuspenseModal = openAllocateSuspenseModal;

function closeAllocateSuspenseModal() {
  const modal = document.getElementById("modal-allocate-suspense");
  if (modal) modal.classList.add("hidden");
}
window.closeAllocateSuspenseModal = closeAllocateSuspenseModal;

async function handleAllocateSuspenseSubmit(e) {
  e.preventDefault();
  const depositId = parseInt(document.getElementById("alloc-suspense-id").value);
  const memberId = parseInt(document.getElementById("alloc-suspense-member-select").value);
  const notes = document.getElementById("alloc-suspense-notes").value.trim();
  const btn = document.getElementById("btn-confirm-alloc-suspense");

  if (!memberId) {
    alert("Select the member claiming this deposit.");
    return;
  }
  if (!notes) {
    alert("Add proof of claim (e.g. teller slip, SMS alert reference).");
    return;
  }

  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span>↻</span><span>Allocating...</span>`;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/treasury/floating-suspense/${depositId}/allocate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ member_id: memberId, notes: notes })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Allocation failed.");
    closeAllocateSuspenseModal();
    alert("✅ Floating deposit claimed and allocated! Suspense GL 2040 cleared.");
    await loadFloatingSuspenseRegistry();
    await loadFloatingSuspenseCount();
    if (cachedActiveStatement) {
      await loadSelectedStatement(cachedActiveStatement.id);
    }
  } catch (err) {
    alert(`⚠️ Allocation Error: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<span>⚖️ Clear Suspense &amp; Allocate</span>`;
    }
  }
}
window.handleAllocateSuspenseSubmit = handleAllocateSuspenseSubmit;

function renderStatementHistoryTable() {
  const tbody = document.getElementById("recon-history-tbody");
  if (!tbody) return;

  const list = cachedBankStatements || [];
  if (list.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-slate-400">No bank statements uploaded yet.</td></tr>`;
    return;
  }

  tbody.innerHTML = list.map(s => {
    const dt = s.created_at ? s.created_at.slice(0, 16) : "";
    const totalLines = s.total_lines ?? s.total_transactions ?? 0;
    const totalCredits = s.total_credit_amount ?? s.total_credits ?? 0;
    const reconciledLines = s.reconciled_lines ?? s.reconciled_count ?? 0;
    const pct = totalLines > 0 ? Math.round((reconciledLines / totalLines) * 100) : 0;
    const escapedFilename = (s.filename || 'Statement').replace(/'/g, "\\'");
    return `
      <tr class="hover:bg-slate-50 transition border-b border-slate-100">
        <td class="p-3 font-mono text-slate-600 text-[11px] whitespace-nowrap">${dt}</td>
        <td class="p-3 font-bold text-slate-900 text-xs">${s.filename}</td>
        <td class="p-3 text-slate-700 text-xs">${s.bank_name}</td>
        <td class="p-3 font-mono font-bold text-slate-800 text-xs">${totalLines}</td>
        <td class="p-3 font-mono font-black text-emerald-800 text-xs">${formatNaira(totalCredits)}</td>
        <td class="p-3">
          <div class="flex items-center gap-2">
            <div class="flex-1 max-w-[80px] bg-slate-200 h-2 rounded-full overflow-hidden">
              <div class="bg-emerald-500 h-full" style="width: ${pct}%"></div>
            </div>
            <span class="text-[10px] font-bold text-slate-600">${pct}% (${reconciledLines}/${totalLines})</span>
          </div>
        </td>
        <td class="p-3 text-right whitespace-nowrap">
          <button onclick="switchReconciliationSubTab('statement'); loadSelectedStatement(${s.id});" class="px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-bold text-[10px] transition shadow-sm">
            👁️ Open
          </button>
          <button onclick="purgeBankStatement(${s.id}, '${escapedFilename}');" class="px-2.5 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold text-[10px] border border-rose-200 transition shadow-sm ml-1" title="Purge statement and its lines">
            🗑️ Purge
          </button>
        </td>
      </tr>
    `;
  }).join("");
}
window.renderStatementHistoryTable = renderStatementHistoryTable;

async function purgeBankStatement(statementId, filename) {
  if (!confirm(`Are you sure you want to PURGE and delete bank statement '${filename}'?\n\nThis will remove all associated statement lines and unallocated floating suspense entries from the archive.`)) {
    return;
  }
  try {
    const res = await fetch(`${API_BASE_URL}/treasury/bank-statements/${statementId}`, {
      method: "DELETE",
      credentials: "include",
      headers: getAuthHeaders()
    });
    const data = await res.json();
    if (res.ok && data.status === "success") {
      alert(`✓ Statement '${filename}' purged successfully.`);
      if (typeof loadBankStatementArchive === "function") await loadBankStatementArchive();
      if (typeof loadFloatingSuspenseRegistry === "function") await loadFloatingSuspenseRegistry();
    } else {
      alert(`⚠️ Error purging statement: ${data.detail || data.message || "Operation failed."}`);
    }
  } catch (err) {
    alert(`⚠️ Network error: ${err.message}`);
  }
}
window.purgeBankStatement = purgeBankStatement;


function openIssueFineModal() {
  const modal = document.getElementById("modal-fine");
  if (modal) modal.classList.remove("hidden");
}

function closeIssueFineModal() {
  const modal = document.getElementById("modal-fine");
  if (modal) modal.classList.add("hidden");
}

async function handleFineSubmit(e) {
  e.preventDefault();
  const memberId = parseInt(document.getElementById("fine-member-id").value);
  const infraction = document.getElementById("fine-infraction").value;
  const amount = parseFloat(document.getElementById("fine-amount").value);
  const reason = document.getElementById("fine-reason").value.trim();

  try {
    const res = await fetch(`${API_BASE_URL}/admin/fines/issue`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        member_id: memberId,
        infraction_type: infraction,
        fine_amount: amount,
        reason: reason
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert(`Success! ${data.message}`);
      closeIssueFineModal();
      document.getElementById("fine-form").reset();
    } else {
      alert(`Error: ${data.detail || "Could not record fine."}`);
    }
  } catch (err) {
    alert("Connection error while issuing disciplinary fine.");
  }
}

window.cachedGuarantorCandidates = [];

async function populateGuarantorCandidates() {
  const datalist = document.getElementById("guarantors-datalist");
  if (!datalist) return;

  try {
    const res = await fetch(`${API_BASE_URL}/members/guarantor-candidates`);
    if (!res.ok) throw new Error("Could not fetch candidates");
    const result = await res.json();
    const candidates = Array.isArray(result) ? result : (result.data || []);
    window.cachedGuarantorCandidates = candidates;

    datalist.innerHTML = candidates.map(c => `
      <option value="${c.member_code} - ${c.first_name} ${c.last_name}" data-id="${c.id}" data-code="${c.member_code}" data-name="${c.first_name} ${c.last_name}">
        ${c.member_code} | ${c.first_name} ${c.last_name} | ${c.phone || c.email}
      </option>
    `).join("");
  } catch (err) {
    console.warn("Could not load guarantor candidates:", err);
  }
}
window.populateGuarantorCandidates = populateGuarantorCandidates;

window.cachedLoanProducts = [];

async function loadLoanProductsDropdown() {
  const select = document.getElementById("loan-product");
  if (!select) return;
  try {
    const res = await fetch(`${API_BASE_URL}/loan-products`);
    const json = await res.json();
    const products = Array.isArray(json) ? json : (json.data || []);
    window.cachedLoanProducts = products;

    if (products.length === 0) {
      select.innerHTML = `<option value="">— No active loan products configured —</option>`;
      return;
    }

    const prevVal = select.value;
    select.innerHTML = products.map((p, idx) =>
      `<option value="${p.id}">${idx + 1}. ${p.product_name}${p.max_multiplier_of_savings > 0 ? ` (${p.max_multiplier_of_savings}× savings)` : ""}</option>`
    ).join("");

    if (prevVal && products.some(p => String(p.id) === String(prevVal))) {
      select.value = prevVal;
    } else {
      select.value = String(products[0].id);
    }
    handleLoanProductChange();
  } catch (err) {
    console.error("Failed to load loan products:", err);
  }
}
window.loadLoanProductsDropdown = loadLoanProductsDropdown;

function handleLoanProductChange() {
  const select = document.getElementById("loan-product");
  const hint = document.getElementById("loan-product-hint");
  const marketplaceNotice = document.getElementById("loan-marketplace-notice");
  const tenureSelect = document.getElementById("loan-tenure");
  if (!select) return;

  const val = select.value;
  const products = window.cachedLoanProducts || [];
  const product = products.find(p => String(p.id) === String(val));

  if (product) {
    const multText = product.max_multiplier_of_savings > 0
      ? `Max ${product.max_multiplier_of_savings}× savings`
      : "Not tied to savings";
    const ceilingText = `₦${Number(product.max_principal_ceiling || 0).toLocaleString()} ceiling`;
    const profitText = Number(product.admin_cost_fee_percent || 0) > 0
      ? `${product.admin_cost_fee_percent}% profit/admin`
      : "0% non-interest";
    const formFeeVal = Number(product.form_fee ?? 1000);
    const formFeeText = formFeeVal > 0 ? ` • ₦${formFeeVal.toLocaleString()} form fee` : " • Free form";
    const minMemText = product.min_membership_months > 0
      ? ` • Min ${product.min_membership_months} mo membership`
      : "";

    if (hint) {
      hint.textContent = `${multText} • ${ceilingText} • ${profitText}${formFeeText}${minMemText}${product.description ? ` — ${product.description}` : ""}`;
    }

    const isMarketplace = (product.product_code || "").toUpperCase() === "GENERAL_PURCHASE_LOAN" || String(val) === "4";
    if (marketplaceNotice) {
      marketplaceNotice.classList.toggle("hidden", !isMarketplace);
    }

    if (tenureSelect) {
      const minT = Math.max(1, parseInt(product.min_tenure_months || 1, 10));
      const maxT = Math.max(minT, parseInt(product.max_tenure_months || 12, 10));
      const defaultSelected = (6 >= minT && 6 <= maxT) ? 6 : minT;
      let opts = "";
      for (let m = minT; m <= maxT; m++) {
        opts += `<option value="${m}"${m === defaultSelected ? " selected" : ""}>${m} Month${m > 1 ? "s" : ""}</option>`;
      }
      tenureSelect.innerHTML = opts;
    }
  } else {
    if (marketplaceNotice) marketplaceNotice.classList.toggle("hidden", String(val) !== "4");
    if (tenureSelect && tenureSelect.options.length === 0) {
      let opts = "";
      for (let m = 1; m <= 12; m++) {
        opts += `<option value="${m}"${m === 6 ? " selected" : ""}>${m} Month${m > 1 ? "s" : ""}</option>`;
      }
      tenureSelect.innerHTML = opts;
    }
  }
}
window.handleLoanProductChange = handleLoanProductChange;

// =============================================================================
// CO-CARE MARKETPLACE — FOUNDATION (Stage 1)
// Internal Market + External Market landing, navigation, hotkey & access
// =============================================================================
const MARKETPLACE_HOTKEY_DEFAULT = "Ctrl+Shift+M";
const MARKETPLACE_HOTKEY_STORAGE_KEY = "wmc_marketplace_hotkey";
let _mpActiveSection = "internal";
let _mpActiveTab = "browse";
let _mpCaptureHandler = null;

function getMarketplaceHotkey() {
  return localStorage.getItem(MARKETPLACE_HOTKEY_STORAGE_KEY) || MARKETPLACE_HOTKEY_DEFAULT;
}

function updateMarketplaceHotkeyHint() {
  const hint = document.getElementById("marketplace-hotkey-hint");
  const field = document.getElementById("marketplace-hotkey-input");
  const pretty = getMarketplaceHotkey().replace(/\+/g, " + ");
  if (hint) hint.textContent = getMarketplaceHotkey();
  if (field) field.textContent = pretty;
}
window.updateMarketplaceHotkeyHint = updateMarketplaceHotkeyHint;

function _hotkeyFromEvent(e) {
  const parts = [];
  if (e.ctrlKey) parts.push("Ctrl");
  if (e.altKey) parts.push("Alt");
  if (e.shiftKey) parts.push("Shift");
  if (e.metaKey) parts.push("Meta");
  let key = e.key;
  if (key === " " || key === "Spacebar") key = "Space";
  else if (key && key.length === 1) key = key.toUpperCase();
  if (!key || ["Control", "Alt", "Shift", "Meta"].includes(key)) return null;
  parts.push(key);
  return parts.join("+");
}

function _matchesHotkey(e, combo) {
  const parts = String(combo).split("+");
  const key = parts[parts.length - 1];
  const wantCtrl = parts.includes("Ctrl");
  const wantAlt = parts.includes("Alt");
  const wantShift = parts.includes("Shift");
  const wantMeta = parts.includes("Meta");
  let pressed = e.key;
  if (pressed && pressed.length === 1) pressed = pressed.toUpperCase();
  if (pressed === " ") pressed = "Space";
  return (
    pressed === key &&
    e.ctrlKey === wantCtrl &&
    e.altKey === wantAlt &&
    e.shiftKey === wantShift &&
    e.metaKey === wantMeta
  );
}

function _isTypingTarget(el) {
  if (!el) return false;
  const tag = (el.tagName || "").toLowerCase();
  return tag === "input" || tag === "textarea" || tag === "select" || el.isContentEditable;
}

function initMarketplaceHotkey() {
  document.addEventListener("keydown", (e) => {
    // Ignore while a hotkey capture is in progress (modal handles it).
    if (_mpCaptureHandler) return;
    if (!currentUser) return;
    if (_isTypingTarget(document.activeElement)) return;
    if (_matchesHotkey(e, getMarketplaceHotkey())) {
      e.preventDefault();
      navigateTo("marketplace");
      showToast("🛒 Opening CO-CARE Marketplace", "info", 2000);
    }
  });
  updateMarketplaceHotkeyHint();
}
window.initMarketplaceHotkey = initMarketplaceHotkey;

function openMarketplaceHotkeyModal() {
  const modal = document.getElementById("modal-marketplace-hotkey");
  updateMarketplaceHotkeyHint();
  if (modal) modal.classList.remove("hidden");
}
window.openMarketplaceHotkeyModal = openMarketplaceHotkeyModal;

function closeMarketplaceHotkeyModal() {
  const modal = document.getElementById("modal-marketplace-hotkey");
  if (modal) modal.classList.add("hidden");
  // Cancel any in-progress capture.
  if (_mpCaptureHandler) {
    document.removeEventListener("keydown", _mpCaptureHandler, true);
    _mpCaptureHandler = null;
    updateMarketplaceHotkeyHint();
  }
}
window.closeMarketplaceHotkeyModal = closeMarketplaceHotkeyModal;

function captureMarketplaceHotkey() {
  const field = document.getElementById("marketplace-hotkey-input");
  if (!field) return;
  field.textContent = "Press keys…";
  // Capture the next valid combination.
  _mpCaptureHandler = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.key === "Escape") {
      document.removeEventListener("keydown", _mpCaptureHandler, true);
      _mpCaptureHandler = null;
      updateMarketplaceHotkeyHint();
      return;
    }
    const combo = _hotkeyFromEvent(e);
    if (!combo) return;
    if (!/Ctrl|Alt|Meta/.test(combo)) {
      field.textContent = "Include Ctrl / Alt / ⌘";
      return;
    }
    field.textContent = combo.replace(/\+/g, " + ");
    field.dataset.pendingCombo = combo;
    document.removeEventListener("keydown", _mpCaptureHandler, true);
    _mpCaptureHandler = null;
  };
  document.addEventListener("keydown", _mpCaptureHandler, true);
}
window.captureMarketplaceHotkey = captureMarketplaceHotkey;

function saveMarketplaceHotkey() {
  const field = document.getElementById("marketplace-hotkey-input");
  const combo = field && field.dataset.pendingCombo;
  if (!combo) {
    showToast("Press a key combination first (e.g. Ctrl+Shift+M).", "warning", 3000);
    return;
  }
  localStorage.setItem(MARKETPLACE_HOTKEY_STORAGE_KEY, combo);
  delete field.dataset.pendingCombo;
  updateMarketplaceHotkeyHint();
  closeMarketplaceHotkeyModal();
  showToast(`Marketplace shortcut saved: ${combo}`, "success", 3000);
}
window.saveMarketplaceHotkey = saveMarketplaceHotkey;

function resetMarketplaceHotkey() {
  localStorage.removeItem(MARKETPLACE_HOTKEY_STORAGE_KEY);
  const field = document.getElementById("marketplace-hotkey-input");
  if (field) delete field.dataset.pendingCombo;
  updateMarketplaceHotkeyHint();
  showToast(`Marketplace shortcut reset to ${MARKETPLACE_HOTKEY_DEFAULT}.`, "info", 3000);
}
window.resetMarketplaceHotkey = resetMarketplaceHotkey;

function openMarketplaceNewWindow() {
  // Session is preserved across tabs/windows via the shared localStorage token.
  window.open(`${window.location.origin}/index.html#/marketplace`, "_blank", "noopener");
}
window.openMarketplaceNewWindow = openMarketplaceNewWindow;

function _mpIsAdmin() {
  return Boolean(
    currentUser &&
      (currentUser.is_admin_only ||
        currentUser.is_executive ||
        ["SUPER_ADMIN", "PRESIDENT", "GENERAL_SECRETARY"].includes(currentUser.primary_role))
  );
}

function _applyMarketplaceTabStyles(activeKey) {
  const activeCls = "mp-tab-btn px-3.5 py-2 rounded-xl text-xs font-bold transition bg-indigo-600 text-white shadow-sm";
  const idleCls = "mp-tab-btn px-3.5 py-2 rounded-xl text-xs font-bold transition bg-white text-slate-600 border border-slate-200 hover:border-indigo-300 hover:text-indigo-700";
  const tabs = ["browse", "stores", "mystore", "purchases", "seller", "orders"];
  if (_mpIsAdmin()) tabs.push("admin", "listings", "reports", "settings");
  tabs.forEach((k) => {
    const btn = document.getElementById(`mp-tab-btn-${k}`);
    if (btn) btn.className = k === activeKey ? activeCls : idleCls;
    const panel = document.getElementById(`mp-tab-${k}`);
    if (panel) panel.classList.toggle("hidden", k !== activeKey);
  });
  // Administration tabs are only exposed to marketplace administrators.
  const adminBtn = document.getElementById("mp-tab-btn-admin");
  if (adminBtn && !_mpIsAdmin()) adminBtn.className = "hidden";
  const settingsBtn = document.getElementById("mp-tab-btn-settings");
  if (settingsBtn && !_mpIsAdmin()) settingsBtn.className = "hidden";
  const listingsBtn = document.getElementById("mp-tab-btn-listings");
  if (listingsBtn && !_mpIsAdmin()) listingsBtn.className = "hidden";
  const reportsBtn = document.getElementById("mp-tab-btn-reports");
  if (reportsBtn && !_mpIsAdmin()) reportsBtn.className = "hidden";
}

function switchMarketplaceSection(section) {
  _mpActiveSection = ["internal", "external"].includes(section) ? section : "internal";
  const internalPanel = document.getElementById("mp-panel-internal");
  const externalPanel = document.getElementById("mp-panel-external");
  if (internalPanel) internalPanel.classList.toggle("hidden", _mpActiveSection !== "internal");
  if (externalPanel) externalPanel.classList.toggle("hidden", _mpActiveSection !== "external");

  const activeCard = "text-left p-4 rounded-2xl border-2 border-indigo-500 bg-indigo-50/60 shadow-sm transition active:scale-[0.99]";
  const idleCard = "text-left p-4 rounded-2xl border-2 border-slate-200 bg-white shadow-sm transition hover:border-slate-300 active:scale-[0.99]";
  const intBtn = document.getElementById("mp-section-btn-internal");
  const extBtn = document.getElementById("mp-section-btn-external");
  if (intBtn) intBtn.className = _mpActiveSection === "internal" ? activeCard : idleCard;
  if (extBtn) extBtn.className = _mpActiveSection === "external" ? activeCard : idleCard;

  if (_mpActiveSection === "external") loadExternalMarket();
}
window.switchMarketplaceSection = switchMarketplaceSection;

function switchMarketplaceTab(tab) {
  const allowed = ["browse", "stores", "mystore", "purchases", "seller", "orders"];
  if (_mpIsAdmin()) allowed.push("admin", "listings", "reports", "settings");
  _mpActiveTab = allowed.includes(tab) ? tab : "browse";
  _applyMarketplaceTabStyles(_mpActiveTab);
  if (_mpActiveTab === "browse") loadMarketplaceCatalogue();
  else if (_mpActiveTab === "mystore") loadMyStore();
  else if (_mpActiveTab === "stores") loadMarketplaceStores();
  else if (_mpActiveTab === "seller") loadSellerDashboard();
  else if (_mpActiveTab === "purchases") loadMyPurchases();
  else if (_mpActiveTab === "admin") loadMarketplaceAdminStores();
  else if (_mpActiveTab === "listings") loadMarketplaceAdminListings();
  else if (_mpActiveTab === "reports") loadMarketplaceReports();
  else if (_mpActiveTab === "settings") loadMarketplaceSettings();
}
window.switchMarketplaceTab = switchMarketplaceTab;

function _mpProductCard(p) {
  const title = escapeHTML(p.title || "Untitled listing");
  const store = escapeHTML(p.store_name || "Member Store");
  const price = formatNaira(p.price);
  const category = p.category ? escapeHTML(p.category) : "General";
  const availBadge = p.available === false
    ? `<span class="px-1.5 py-0.5 rounded text-[9px] font-black bg-rose-100 text-rose-700">Out of stock</span>`
    : `<span class="px-1.5 py-0.5 rounded text-[9px] font-black bg-emerald-100 text-emerald-700">Available</span>`;
  return `
    <div class="rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-sm hover:shadow-md transition">
      <div class="h-24 bg-gradient-to-br from-slate-100 to-slate-200 flex items-center justify-center text-3xl">📦</div>
      <div class="p-3 space-y-1.5">
        <span class="text-[9px] font-black uppercase tracking-wider text-indigo-600">${category}</span>
        <h4 class="text-xs font-bold text-wmcNavy-950 leading-snug line-clamp-2">${title}</h4>
        <p class="text-[10px] text-slate-400 truncate">🏪 ${store}</p>
        <div class="flex items-center justify-between pt-1">
          <span class="text-sm font-black text-wmcNavy-950">${price}</span>
          ${availBadge}
        </div>
      </div>
    </div>`;
}

function _mpRenderGrid(containerId, items) {
  const el = document.getElementById(containerId);
  if (!el) return;
  if (!items || items.length === 0) {
    el.innerHTML = `<p class="col-span-full text-xs text-slate-400 py-6 text-center">No products published yet. Member listings will appear here.</p>`;
    return;
  }
  el.innerHTML = items.map(_mpProductCard).join("");
}

async function loadMarketplaceLanding() {
  _applyMarketplaceTabStyles(_mpActiveTab);
  switchMarketplaceSection(_mpActiveSection);
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/landing`);
    if (!res.ok) {
      if (res.status === 403) {
        showToast("Marketplace access requires an active cooperative membership.", "error", 4000);
      } else {
        showToast("Could not load the Marketplace catalogue.", "error", 3000);
      }
      return;
    }
    const data = await res.json();
    window._mpFinancingPolicy = data.financing_policy || { min_tenure_months: 1, max_tenure_months: 12, default_tenure_months: 6, profit_percent: 0 };
    const internal = data.internal || {};
    const stats = internal.stats || {};

    const el = (id) => document.getElementById(id);
    if (el("mp-stat-stores")) el("mp-stat-stores").textContent = stats.stores ?? 0;
    if (el("mp-stat-products")) el("mp-stat-products").textContent = stats.products ?? 0;
    if (el("mp-stat-categories")) el("mp-stat-categories").textContent = (internal.categories || []).length;

    _mpRenderGrid("mp-featured-grid", internal.featured || []);
    _mpRenderGrid("mp-recent-grid", internal.recent || []);

    const chips = el("mp-category-chips");
    if (chips) {
      const cats = internal.categories || [];
      chips.innerHTML = cats.length
        ? cats.map((c) => `<span class="px-3 py-1.5 rounded-full bg-slate-100 text-[11px] font-bold text-slate-700 border border-slate-200">${escapeHTML(c)}</span>`).join("")
        : `<span class="text-xs text-slate-400">Categories will appear as member stores publish listings.</span>`;
    }
  } catch (err) {
    console.error("Marketplace landing load failed:", err);
    showToast("Network error while loading the Marketplace.", "error", 3000);
  }
  await loadMarketplaceMe();
}
window.loadMarketplaceLanding = loadMarketplaceLanding;

async function loadMarketplaceMe() {
  const statEl = document.getElementById("mp-stat-mystore");
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/me`);
    if (!res.ok) return;
    const me = await res.json();
    if (statEl) statEl.textContent = me.owns_store ? "Open" : "None";
  } catch (err) {
    console.error("Marketplace /me load failed:", err);
  }
}
window.loadMarketplaceMe = loadMarketplaceMe;

function redirectToMarketplacePortal() {
  closeLoanModal();
  navigateTo("marketplace");
  showToast("🛒 Redirecting to the CO-CARE Marketplace to select your purchase.", "info", 3000);
}
window.redirectToMarketplacePortal = redirectToMarketplacePortal;

// =============================================================================
// CO-CARE MARKETPLACE — STAGE 2 (INTERNAL MARKET STORES)
// Store creation, one-store-per-member, store management & admin approval
// =============================================================================
let _mpCategoriesCache = null;
let _mpStoresDebounce = null;

function _mpStatusLabel(status) {
  return (
    {
      PENDING_APPROVAL: "Pending Approval",
      APPROVED: "Active",
      SUSPENDED: "Suspended",
      CLOSED: "Closed",
      REJECTED: "Rejected",
    }[status] || status || "—"
  );
}

function _mpStatusBadge(status) {
  const map = {
    PENDING_APPROVAL: "bg-amber-100 text-amber-800",
    APPROVED: "bg-emerald-100 text-emerald-700",
    SUSPENDED: "bg-rose-100 text-rose-700",
    CLOSED: "bg-slate-200 text-slate-600",
    REJECTED: "bg-rose-100 text-rose-700",
  };
  const cls = map[status] || "bg-slate-100 text-slate-600";
  return `<span class="px-2 py-0.5 rounded-full text-[10px] font-black ${cls}">${escapeHTML(_mpStatusLabel(status))}</span>`;
}

async function loadMarketplaceCategories() {
  if (_mpCategoriesCache) return _mpCategoriesCache;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/store-categories`);
    if (!res.ok) return [];
    const data = await res.json();
    _mpCategoriesCache = data.categories || [];
    const sel = document.getElementById("mp-stores-category");
    if (sel) {
      sel.innerHTML =
        `<option value="">All categories</option>` +
        _mpCategoriesCache
          .map((c) => `<option value="${escapeHTML(c.name)}">${escapeHTML(c.name)}</option>`)
          .join("");
    }
    return _mpCategoriesCache;
  } catch (err) {
    console.error("Marketplace categories load failed:", err);
    return [];
  }
}

function _mpDebouncedLoadStores() {
  clearTimeout(_mpStoresDebounce);
  _mpStoresDebounce = setTimeout(loadMarketplaceStores, 350);
}

async function loadMarketplaceStores() {
  const el = document.getElementById("mp-stores-directory");
  if (el) el.innerHTML = `<p class="col-span-full text-xs text-slate-400 py-6 text-center">Loading stores…</p>`;
  await loadMarketplaceCategories();
  const q = (document.getElementById("mp-stores-search") || {}).value || "";
  const category = (document.getElementById("mp-stores-category") || {}).value || "";
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  if (category) params.set("category", category);
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/stores?${params.toString()}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpRenderStores(data.stores || []);
  } catch (err) {
    console.error("Marketplace stores load failed:", err);
    if (el) el.innerHTML = `<p class="col-span-full text-xs text-rose-500 py-6 text-center">Could not load stores. Please try again.</p>`;
  }
}
window.loadMarketplaceStores = loadMarketplaceStores;

function _mpRenderStores(stores) {
  const el = document.getElementById("mp-stores-directory");
  if (!el) return;
  if (!stores.length) {
    el.innerHTML = `<p class="col-span-full text-xs text-slate-400 py-6 text-center">No approved stores found.</p>`;
    return;
  }
  el.innerHTML = stores
    .map(
      (s) => `
    <button type="button" onclick="openMpStoreDetail(${s.id})" class="text-left rounded-2xl border border-slate-200 bg-white p-4 shadow-sm hover:shadow-md hover:border-indigo-300 transition">
      <div class="flex items-center gap-3">
        <div class="w-11 h-11 rounded-xl bg-gradient-to-br from-indigo-100 to-indigo-200 flex items-center justify-center text-xl overflow-hidden shrink-0">
          ${s.logo_url ? `<img src="${escapeHTML(s.logo_url)}" alt="logo" class="w-full h-full object-cover">` : "🏬"}
        </div>
        <div class="min-w-0">
          <p class="font-black text-xs text-wmcNavy-950 truncate">${escapeHTML(s.business_trading_name || "Store")}</p>
          <p class="text-[10px] text-slate-400 truncate">${escapeHTML(s.category || "General")}${s.store_location ? " • " + escapeHTML(s.store_location) : ""}</p>
        </div>
      </div>
      <p class="text-[11px] text-slate-500 mt-2 line-clamp-2">${escapeHTML(s.store_description || "No description provided.")}</p>
      <p class="text-[10px] font-bold text-indigo-600 mt-2">${Number(s.product_count || 0)} listing(s)</p>
    </button>`
    )
    .join("");
}

async function openMpStoreDetail(storeId) {
  const modal = document.getElementById("modal-mp-store");
  const body = document.getElementById("mp-store-modal-body");
  if (!modal || !body) return;
  body.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading store…</p>`;
  modal.classList.remove("hidden");
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/stores/${storeId}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    const s = data.store || {};
    const products = data.products || [];
    body.innerHTML = `
      <div class="flex items-start gap-3">
        <div class="w-14 h-14 rounded-2xl bg-gradient-to-br from-indigo-100 to-indigo-200 flex items-center justify-center text-2xl overflow-hidden shrink-0">
          ${s.logo_url ? `<img src="${escapeHTML(s.logo_url)}" alt="logo" class="w-full h-full object-cover">` : "🏬"}
        </div>
        <div class="min-w-0">
          <h4 class="font-black text-base text-wmcNavy-950">${escapeHTML(s.business_trading_name || "Store")}</h4>
          <p class="text-[11px] text-slate-500">${escapeHTML(s.category || "General")}${s.store_location ? " • " + escapeHTML(s.store_location) : ""}</p>
          <div class="mt-1">${_mpStatusBadge(s.status)}</div>
        </div>
      </div>
      <p class="text-xs text-slate-600 mt-3">${escapeHTML(s.store_description || "No description provided.")}</p>
      <div class="grid grid-cols-2 gap-2 mt-3 text-[11px] text-slate-500">
        ${s.contact_phone ? `<p>📞 ${escapeHTML(s.contact_phone)}</p>` : ""}
        ${s.contact_email ? `<p>✉️ ${escapeHTML(s.contact_email)}</p>` : ""}
      </div>
      <h5 class="font-black text-xs text-wmcNavy-950 mt-5 mb-2">Listings (${products.length})</h5>
      <div class="grid grid-cols-2 sm:grid-cols-3 gap-3">
        ${
          products.length
            ? products
                .map(
                  (p) => `
          <div class="rounded-2xl border border-slate-200 p-3">
            <h6 class="text-[11px] font-bold text-wmcNavy-950 line-clamp-2">${escapeHTML(p.product_title || "Listing")}</h6>
            <p class="text-sm font-black text-wmcNavy-950 mt-1">${formatNaira(Number(p.price || 0))}</p>
            <p class="text-[10px] text-slate-400">${Number(p.stock_quantity || 0)} in stock</p>
          </div>`
                )
                .join("")
            : `<p class="col-span-full text-xs text-slate-400 py-4 text-center">This store has no published listings yet.</p>`
        }
      </div>`;
  } catch (err) {
    console.error("Store detail load failed:", err);
    body.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load this store.</p>`;
  }
}
window.openMpStoreDetail = openMpStoreDetail;

function closeMpStoreModal() {
  const modal = document.getElementById("modal-mp-store");
  if (modal) modal.classList.add("hidden");
}
window.closeMpStoreModal = closeMpStoreModal;

async function loadMyStore() {
  const statusEl = document.getElementById("mp-mystore-status");
  const formEl = document.getElementById("mp-mystore-form");
  if (statusEl) statusEl.innerHTML = `<span class="text-slate-400">Loading store status…</span>`;
  if (formEl) {
    formEl.classList.add("hidden");
    formEl.innerHTML = "";
  }
  await loadMarketplaceCategories();

  let data;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/my-store`);
    if (!res.ok) throw new Error("bad status");
    data = await res.json();
  } catch (err) {
    console.error("My store load failed:", err);
    if (statusEl) statusEl.innerHTML = `<span class="text-rose-500">Could not load your store status.</span>`;
    return;
  }

  if (data.is_admin_account) {
    if (statusEl) {
      statusEl.innerHTML = `<p class="text-xs text-slate-500">Administrator accounts do not operate member stores. Use the <strong>Store Approvals</strong> tab to manage member stores.</p>`;
    }
    return;
  }

  if (!data.owns_store) {
    if (statusEl) {
      statusEl.innerHTML = `<p class="text-xs text-slate-500">You do not have a store yet. Every eligible member may open <strong>one</strong> store under their Member ID.</p>`;
    }
    _mpRenderStoreForm(null);
    return;
  }

  const s = data.store || {};
  const history = data.history || [];
  if (statusEl) {
    statusEl.innerHTML = `
      <div class="rounded-2xl border border-slate-200 p-4 space-y-2">
        <div class="flex items-center justify-between gap-2">
          <p class="font-black text-sm text-wmcNavy-950">${escapeHTML(s.business_trading_name || "My Store")}</p>
          ${_mpStatusBadge(s.status)}
        </div>
        <p class="text-[11px] text-slate-500">Category: ${escapeHTML(s.category || "—")}</p>
        ${s.store_location ? `<p class="text-[11px] text-slate-500">Location: ${escapeHTML(s.store_location)}</p>` : ""}
        <p class="text-[11px] text-slate-500">${escapeHTML(s.store_description || "No description provided.")}</p>
        ${s.approval_note ? `<p class="text-[11px] text-amber-700">Note: ${escapeHTML(s.approval_note)}</p>` : ""}
      </div>
      ${
        history.length
          ? `<div class="mt-3"><p class="text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Status History</p>
              <div class="space-y-1">${history
                .map(
                  (h) =>
                    `<p class="text-[11px] text-slate-500">${new Date(h.created_at).toLocaleString()} — ${escapeHTML(_mpStatusLabel(h.new_status))}${h.note ? " • " + escapeHTML(h.note) : ""}</p>`
                )
                .join("")}</div></div>`
          : ""
      }
      ${
        s.status !== "CLOSED"
          ? `<button type="button" onclick="closeMarketplaceStore()" class="mt-3 px-3 py-2 rounded-xl border border-rose-300 text-rose-600 font-bold text-[11px] hover:bg-rose-50 transition">Close Store</button>`
          : ""
      }`;
  }
  _mpRenderStoreForm(s);
}
window.loadMyStore = loadMyStore;

function _mpRenderStoreForm(store) {
  const formEl = document.getElementById("mp-mystore-form");
  if (!formEl) return;
  const cats = _mpCategoriesCache || [];
  const isEdit = Boolean(store);
  const v = (k) => (store && store[k] ? escapeHTML(store[k]) : "");
  const inputCls = "mt-1 w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-300";
  const labelCls = "text-[10px] font-black uppercase tracking-wider text-slate-400";

  formEl.classList.remove("hidden");
  formEl.innerHTML = `
    <div class="rounded-2xl border border-slate-200 p-4 space-y-3">
      <h4 class="font-black text-sm text-wmcNavy-950">${isEdit ? "Edit Store Details" : "Open Your Store"}</h4>
      <div>
        <label class="${labelCls}">Store Name</label>
        <input id="mp-store-name" type="text" maxlength="150" value="${v("business_trading_name")}" class="${inputCls}">
      </div>
      <div>
        <label class="${labelCls}">Category</label>
        <select id="mp-store-category" class="${inputCls} bg-white">
          ${cats
            .map(
              (c) =>
                `<option value="${escapeHTML(c.name)}" ${store && store.category === c.name ? "selected" : ""}>${escapeHTML(c.name)}</option>`
            )
            .join("")}
        </select>
      </div>
      <div>
        <label class="${labelCls}">Description</label>
        <textarea id="mp-store-description" rows="3" maxlength="2000" class="${inputCls}">${v("store_description")}</textarea>
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div><label class="${labelCls}">Location</label><input id="mp-store-location" maxlength="200" value="${v("store_location")}" class="${inputCls}"></div>
        <div><label class="${labelCls}">Logo Image URL</label><input id="mp-store-logo" maxlength="500" value="${v("logo_url")}" class="${inputCls}"></div>
        <div><label class="${labelCls}">Contact Phone</label><input id="mp-store-phone" maxlength="30" value="${v("contact_phone")}" class="${inputCls}"></div>
        <div><label class="${labelCls}">Contact Email</label><input id="mp-store-email" maxlength="150" value="${v("contact_email")}" class="${inputCls}"></div>
      </div>
      <button type="button" onclick="${isEdit ? "updateMarketplaceStore()" : "createMarketplaceStore()"}" class="px-4 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-500 text-white font-black text-xs shadow-md hover:brightness-105 transition">
        ${isEdit ? "Save Changes" : "Submit Store for Approval"}
      </button>
    </div>`;
}

function _mpCollectStorePayload() {
  const g = (id) => {
    const el = document.getElementById(`mp-store-${id}`);
    return el ? el.value.trim() : "";
  };
  return {
    business_trading_name: g("name"),
    category: g("category"),
    store_description: g("description") || null,
    store_location: g("location") || null,
    logo_url: g("logo") || null,
    contact_phone: g("phone") || null,
    contact_email: g("email") || null,
  };
}

async function _mpSubmitStore(method, payload, okMsg) {
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/my-store`, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(data.detail || "Could not save your store.", "error", 4000);
      return;
    }
    showToast(okMsg, "success", 3000);
    await loadMyStore();
    loadMarketplaceLanding();
  } catch (err) {
    console.error("Store save failed:", err);
    showToast("Network error while saving your store.", "error", 3000);
  }
}

async function createMarketplaceStore() {
  const payload = _mpCollectStorePayload();
  if (payload.business_trading_name.length < 3) {
    showToast("Please enter a store name (min 3 characters).", "warning", 3000);
    return;
  }
  await _mpSubmitStore("POST", payload, "Store submitted for approval.");
}
window.createMarketplaceStore = createMarketplaceStore;

async function updateMarketplaceStore() {
  const payload = _mpCollectStorePayload();
  if (payload.business_trading_name.length < 3) {
    showToast("Please enter a store name (min 3 characters).", "warning", 3000);
    return;
  }
  await _mpSubmitStore("PUT", payload, "Store details updated.");
}
window.updateMarketplaceStore = updateMarketplaceStore;

async function closeMarketplaceStore() {
  if (!confirm("Close your store? Members will no longer see it. Only the Marketplace administrator can reverse this.")) return;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/my-store/close`, { method: "POST" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(data.detail || "Could not close your store.", "error", 4000);
      return;
    }
    showToast("Your store has been closed.", "success", 3000);
    await loadMyStore();
    loadMarketplaceLanding();
  } catch (err) {
    console.error("Store close failed:", err);
    showToast("Network error while closing your store.", "error", 3000);
  }
}
window.closeMarketplaceStore = closeMarketplaceStore;

async function loadMarketplaceAdminStores() {
  const el = document.getElementById("mp-admin-stores");
  if (!el) return;
  if (!_mpIsAdmin()) {
    el.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Administrator access required.</p>`;
    return;
  }
  el.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading stores…</p>`;
  const statusSel = document.getElementById("mp-admin-status-filter");
  const params = new URLSearchParams();
  if (statusSel && statusSel.value) params.set("status_filter", statusSel.value);
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/stores?${params.toString()}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpRenderAdminStores(data.stores || []);
  } catch (err) {
    console.error("Admin stores load failed:", err);
    el.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load stores.</p>`;
  }
}
window.loadMarketplaceAdminStores = loadMarketplaceAdminStores;

function _mpAdminActionBtn(store, action, label, cls) {
  return `<button type="button" onclick="mpAdminStoreAction(${store.id}, '${action}')" class="px-2.5 py-1.5 rounded-lg text-[10px] font-black ${cls}">${label}</button>`;
}

function _mpRenderAdminStores(stores) {
  const el = document.getElementById("mp-admin-stores");
  if (!el) return;
  if (!stores.length) {
    el.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">No stores match this filter.</p>`;
    return;
  }
  el.innerHTML = stores
    .map((s) => {
      const actions = [];
      if (s.status === "PENDING_APPROVAL") {
        actions.push(_mpAdminActionBtn(s, "approve", "Approve", "bg-emerald-600 text-white hover:bg-emerald-500"));
        actions.push(_mpAdminActionBtn(s, "reject", "Reject", "bg-rose-100 text-rose-700 hover:bg-rose-200"));
      } else if (s.status === "APPROVED") {
        actions.push(_mpAdminActionBtn(s, "suspend", "Suspend", "bg-amber-100 text-amber-800 hover:bg-amber-200"));
        actions.push(_mpAdminActionBtn(s, "close", "Close", "bg-slate-200 text-slate-700 hover:bg-slate-300"));
      } else if (["SUSPENDED", "CLOSED", "REJECTED"].includes(s.status)) {
        actions.push(_mpAdminActionBtn(s, "reactivate", "Reactivate", "bg-emerald-600 text-white hover:bg-emerald-500"));
      }
      return `
      <div class="rounded-2xl border border-slate-200 p-4">
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0">
            <p class="font-black text-xs text-wmcNavy-950 truncate">${escapeHTML(s.business_trading_name || "Store")}</p>
            <p class="text-[10px] text-slate-400 truncate">Owner: ${escapeHTML(s.owner_name || "Member #" + s.member_id)} • ${escapeHTML(s.category || "General")}</p>
            ${s.store_description ? `<p class="text-[11px] text-slate-500 mt-1 line-clamp-2">${escapeHTML(s.store_description)}</p>` : ""}
            ${s.approval_note ? `<p class="text-[10px] text-amber-700 mt-1">Note: ${escapeHTML(s.approval_note)}</p>` : ""}
          </div>
          <div class="shrink-0">${_mpStatusBadge(s.status)}</div>
        </div>
        <div class="flex flex-wrap gap-2 mt-3">${actions.join("")}</div>
      </div>`;
    })
    .join("");
}

async function mpAdminStoreAction(storeId, action) {
  const labels = { approve: "Approve", reject: "Reject", suspend: "Suspend", reactivate: "Reactivate", close: "Close" };
  if (!confirm(`${labels[action] || action} this store?`)) return;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/stores/${storeId}/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(data.detail || "Action failed.", "error", 4000);
      return;
    }
    showToast(`Store ${(labels[action] || action).toLowerCase()} successful.`, "success", 3000);
    loadMarketplaceAdminStores();
    loadMarketplaceLanding();
  } catch (err) {
    console.error("Admin store action failed:", err);
    showToast("Network error while updating the store.", "error", 3000);
  }
}
window.mpAdminStoreAction = mpAdminStoreAction;

// =============================================================================
// CO-CARE MARKETPLACE — STAGE 5 (MARKETPLACE ADMIN SETTINGS & LOAN INTEGRATION)
// The marketplace administrator governs charges, commissions, buyer financing
// profit and the financing mode; purchase financing itself flows through the
// existing loan platform via the linked General Purchase Loan (spec §11, §16).
// =============================================================================
const _MP_SETTING_CATEGORY_LABELS = {
  CHARGES: "Charges & Commissions",
  FINANCING: "Financing",
  FULFILMENT: "Fulfilment",
  LISTINGS: "Listings",
  ELIGIBILITY: "Eligibility",
};
let _mpFinancingModeLabels = {};

async function loadMarketplaceSettings() {
  const form = document.getElementById("mp-settings-form");
  if (!form) return;
  if (!_mpIsAdmin()) {
    form.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Administrator access required.</p>`;
    return;
  }
  form.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading settings…</p>`;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/settings`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpRenderSettingsForm(data);
  } catch (err) {
    console.error("Marketplace settings load failed:", err);
    form.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load marketplace settings.</p>`;
  }
  await loadMarketplaceAdminFinancing();
  await loadMarketplaceAdminDeliveries();
  await loadMarketplaceAdminSettlements();
  await loadMarketplaceAdminDisputes();
}
window.loadMarketplaceSettings = loadMarketplaceSettings;

function _mpRenderSettingsForm(data) {
  const form = document.getElementById("mp-settings-form");
  if (!form) return;
  const items = data.settings || [];
  _mpFinancingModeLabels = {};
  (data.financing_modes || []).forEach((m) => { _mpFinancingModeLabels[m.value] = m.label; });
  if (!items.length) {
    form.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">No settings available.</p>`;
    return;
  }
  const groups = {};
  items.forEach((it) => {
    const key = it.category || "OTHER";
    (groups[key] = groups[key] || []).push(it);
  });
  const order = ["CHARGES", "FINANCING", "FULFILMENT"];
  const cats = order.filter((c) => groups[c]).concat(Object.keys(groups).filter((c) => !order.includes(c)));
  form.innerHTML = cats.map((cat) => `
    <div class="rounded-2xl border border-slate-200 p-4">
      <p class="text-[10px] font-black uppercase tracking-wider text-indigo-700 mb-3">${escapeHTML(_MP_SETTING_CATEGORY_LABELS[cat] || cat)}</p>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        ${groups[cat].map(_mpSettingField).join("")}
      </div>
    </div>`).join("");
}

function _mpSettingField(item) {
  const key = escapeHTML(item.setting_key);
  const label = escapeHTML(item.label || item.setting_key);
  const desc = item.description ? `<p class="text-[10px] text-slate-400 mt-0.5">${escapeHTML(item.description)}</p>` : "";
  const dtype = String(item.data_type || "TEXT").toUpperCase();
  const attr = `data-setting-key="${key}" data-setting-type="${dtype}"`;
  let control = "";
  if (dtype === "BOOLEAN") {
    control = `<label class="inline-flex items-center gap-2 cursor-pointer">
        <input type="checkbox" ${attr} ${item.value ? "checked" : ""} class="rounded border-slate-300 w-4 h-4">
        <span class="text-xs text-slate-600">${item.value ? "Enabled" : "Disabled"}</span>
      </label>`;
  } else if (dtype === "TEXT" && Array.isArray(item.options) && item.options.length) {
    control = `<select ${attr} class="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white focus:outline-none focus:ring-2 focus:ring-indigo-300">
        ${item.options.map((o) => `<option value="${escapeHTML(o)}" ${String(o) === String(item.value) ? "selected" : ""}>${escapeHTML(_mpFinancingModeLabels[o] || o)}</option>`).join("")}
      </select>`;
  } else {
    const step = dtype === "INTEGER" ? "1" : "0.01";
    const minA = item.min !== null && item.min !== undefined ? `min="${item.min}"` : "";
    const maxA = item.max !== null && item.max !== undefined ? `max="${item.max}"` : "";
    const prefix = dtype === "DECIMAL" ? `<span class="text-xs font-bold text-slate-400">₦</span>` : "";
    control = `<div class="flex items-center gap-2">
        ${prefix}
        <input type="number" step="${step}" ${minA} ${maxA} ${attr} value="${escapeHTML(String(item.value === null || item.value === undefined ? "" : item.value))}" class="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-300">
      </div>`;
  }
  return `<div>
      <label class="block text-xs font-bold text-wmcNavy-950">${label}</label>
      ${desc}
      <div class="mt-1.5">${control}</div>
    </div>`;
}

async function saveMarketplaceSettings() {
  const form = document.getElementById("mp-settings-form");
  if (!form) return;
  const payload = {};
  form.querySelectorAll("[data-setting-key]").forEach((inp) => {
    const key = inp.getAttribute("data-setting-key");
    const dtype = String(inp.getAttribute("data-setting-type") || "TEXT").toUpperCase();
    if (dtype === "BOOLEAN") payload[key] = inp.checked;
    else if (dtype === "INTEGER") payload[key] = parseInt(inp.value, 10);
    else if (dtype === "DECIMAL") payload[key] = parseFloat(inp.value);
    else payload[key] = inp.value;
  });
  const btn = document.getElementById("mp-settings-save");
  if (btn) { btn.disabled = true; btn.textContent = "Saving…"; }
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/settings`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ settings: payload }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Could not save marketplace settings."), "error", 4500);
      return;
    }
    showToast(data.message || "Marketplace settings updated.", "success", 3500);
    await loadMarketplaceSettings();
  } catch (err) {
    console.error("Save marketplace settings failed:", err);
    showToast("Network error while saving marketplace settings.", "error", 3000);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Save Settings"; }
  }
}
window.saveMarketplaceSettings = saveMarketplaceSettings;

async function loadMarketplaceAdminFinancing() {
  const el = document.getElementById("mp-admin-financing");
  if (!el) return;
  if (!_mpIsAdmin()) {
    el.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Administrator access required.</p>`;
    return;
  }
  el.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading financing requests…</p>`;
  const sel = document.getElementById("mp-admin-financing-filter");
  const params = new URLSearchParams();
  if (sel && sel.value) params.set("status", sel.value);
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/financing?${params.toString()}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpRenderAdminFinancing(data.financing || []);
  } catch (err) {
    console.error("Admin financing load failed:", err);
    el.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load financing requests.</p>`;
  }
}
window.loadMarketplaceAdminFinancing = loadMarketplaceAdminFinancing;

function _mpRenderAdminFinancing(rows) {
  const el = document.getElementById("mp-admin-financing");
  if (!el) return;
  if (!rows.length) {
    el.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">No financing requests match this filter.</p>`;
    return;
  }
  el.innerHTML = rows.map((f) => {
    const canSync = Boolean(f.loan_id);
    return `
    <div class="rounded-2xl border border-slate-200 p-4">
      <div class="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div class="min-w-0">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="font-mono text-[11px] font-bold text-slate-500">${escapeHTML(f.financing_reference || "—")}</span>
            ${_mpFinancingStatusBadge(f.status)}
            ${_mpOrderStatusBadge(f.order_status)}
          </div>
          <p class="text-[11px] text-slate-500 mt-1">🏪 ${escapeHTML(f.store_name || "Member Store")} • Order ${escapeHTML(f.order_reference || "—")}</p>
          <p class="text-[11px] text-slate-500">Financed: <strong>${formatNaira(f.financing_amount)}</strong> • Deposit: <strong>${formatNaira(f.member_deposit)}</strong> • Total: <strong>${formatNaira(f.total_purchase_value)}</strong></p>
          ${f.loan_application_reference
            ? `<p class="text-[10px] text-slate-400 mt-0.5">Linked loan: <span class="font-mono">${escapeHTML(f.loan_application_reference)}</span></p>`
            : `<p class="text-[10px] text-amber-600 mt-0.5">Not yet linked to a loan-platform record.</p>`}
          <p class="text-[10px] text-slate-400 mt-0.5">${f.application_date ? new Date(f.application_date).toLocaleDateString() : ""}</p>
        </div>
        <div class="shrink-0">
          <button type="button" onclick="mpSyncFinancing(${f.id})" ${canSync ? "" : "disabled"} class="px-3 py-1.5 rounded-xl ${canSync ? "bg-indigo-600 text-white hover:bg-indigo-500" : "bg-slate-100 text-slate-400 cursor-not-allowed"} font-bold text-[11px] transition">Sync with loan</button>
        </div>
      </div>
    </div>`;
  }).join("");
}

async function mpSyncFinancing(financingId) {
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/financing/${financingId}/sync`, { method: "POST" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Could not sync this financing request."), "error", 4000);
      return;
    }
    showToast("Financing request synced with the loan platform.", "success", 3000);
    await loadMarketplaceAdminFinancing();
  } catch (err) {
    console.error("Financing sync failed:", err);
    showToast("Network error while syncing the financing request.", "error", 3000);
  }
}
window.mpSyncFinancing = mpSyncFinancing;

// =============================================================================
// CO-CARE MARKETPLACE — STAGE 3 (PRODUCT & SERVICE LISTINGS)
// Product-first catalogue, product detail modal & seller listing management
// =============================================================================
let _mpProductCategoriesCache = null;
let _mpCatalogueDebounce = null;
let _mpListingEditorProductId = null;
let _mpSellerProductsCache = [];

const _MP_LISTING_TYPE_LABELS = {
  physical_goods: "Physical Goods",
  foodstuff: "Foodstuff",
  household_essentials: "Household Essentials",
  productive_assets: "Productive Assets",
  electronics: "Electronics",
  service: "Services",
};

const _MP_CONDITION_LABELS = {
  new: "New",
  fairly_used: "Fairly Used",
  refurbished: "Refurbished",
};

function _mpListingTypeLabel(v) {
  return _MP_LISTING_TYPE_LABELS[v] || (v ? escapeHTML(String(v)) : "General");
}

function _mpConditionLabel(v) {
  return _MP_CONDITION_LABELS[v] || (v ? escapeHTML(String(v)) : "—");
}

function _mpListingStatusBadge(status) {
  const map = {
    DRAFT: "bg-slate-100 text-slate-600",
    PENDING_APPROVAL: "bg-amber-100 text-amber-800",
    PUBLISHED: "bg-emerald-100 text-emerald-700",
    UNPUBLISHED: "bg-slate-200 text-slate-600",
    ARCHIVED: "bg-slate-200 text-slate-500",
  };
  const label = (status || "—").replace(/_/g, " ");
  return `<span class="px-2 py-0.5 rounded-full text-[10px] font-black ${map[status] || "bg-slate-100 text-slate-600"}">${escapeHTML(label)}</span>`;
}

function _mpStars(rating) {
  const r = Math.max(0, Math.min(5, Math.round(Number(rating) || 0)));
  return "★★★★★".slice(0, r) + "☆☆☆☆☆".slice(0, 5 - r);
}

async function loadMarketplaceProductCategories() {
  if (_mpProductCategoriesCache) return _mpProductCategoriesCache;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/product-categories`);
    if (!res.ok) return [];
    const data = await res.json();
    _mpProductCategoriesCache = data.categories || [];
    _mpPopulateCatalogueCategorySelect();
    return _mpProductCategoriesCache;
  } catch (err) {
    console.error("Product categories load failed:", err);
    return [];
  }
}
window.loadMarketplaceProductCategories = loadMarketplaceProductCategories;

function _mpPopulateCatalogueCategorySelect() {
  const sel = document.getElementById("mp-catalogue-category");
  if (!sel) return;
  const parents = (_mpProductCategoriesCache || []).filter((c) => !c.parent_id);
  const current = sel.value;
  sel.innerHTML =
    `<option value="">All categories</option>` +
    parents.map((c) => `<option value="${c.id}">${escapeHTML(c.name)}</option>`).join("");
  if (current) sel.value = current;
}

function _mpDebouncedLoadCatalogue() {
  clearTimeout(_mpCatalogueDebounce);
  _mpCatalogueDebounce = setTimeout(loadMarketplaceCatalogue, 350);
}
window._mpDebouncedLoadCatalogue = _mpDebouncedLoadCatalogue;

async function loadMarketplaceCatalogue() {
  const grid = document.getElementById("mp-catalogue-grid");
  if (grid) grid.innerHTML = `<p class="col-span-full text-xs text-slate-400 py-6 text-center">Loading listings…</p>`;
  await loadMarketplaceProductCategories();

  const val = (id) => {
    const el = document.getElementById(id);
    return el ? el.value : "";
  };
  const params = new URLSearchParams();
  const q = val("mp-catalogue-search").trim();
  const category = val("mp-catalogue-category");
  const type = val("mp-catalogue-type");
  const condition = val("mp-catalogue-condition");
  const sort = val("mp-catalogue-sort") || "newest";
  const min = val("mp-catalogue-min");
  const max = val("mp-catalogue-max");
  const availEl = document.getElementById("mp-catalogue-available");

  if (q) params.set("q", q);
  if (category) params.set("category_id", category);
  if (type) params.set("listing_type", type);
  if (condition) params.set("condition", condition);
  if (min) params.set("min_price", min);
  if (max) params.set("max_price", max);
  if (availEl && availEl.checked) params.set("available", "true");
  params.set("sort", sort);

  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/catalogue?${params.toString()}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    const products = data.products || [];
    _mpRenderCatalogue(products);
    // Cache to IndexedDB for offline browsing
    const LDB = window.WealthbridgeLocalDB;
    if (LDB && products.length > 0) {
      LDB.saveMarketplaceCache(products, false).catch(() => {});
    }
  } catch (err) {
    console.error("Catalogue load failed:", err);
    // Fallback to IndexedDB cache when offline
    const LDB = window.WealthbridgeLocalDB;
    if (LDB) {
      try {
        const q = val("mp-catalogue-search").trim();
        const cached = await LDB.getMarketplaceCache({ search: q || undefined });
        if (cached && cached.length > 0) {
          _mpRenderCatalogue(cached);
          if (grid) {
            const banner = document.createElement("p");
            banner.className = "col-span-full text-xs text-amber-600 font-bold py-2 text-center bg-amber-50 rounded-lg";
            banner.textContent = "📡 Showing cached listings (offline). Prices and availability may differ.";
            grid.insertBefore(banner, grid.firstChild);
          }
        } else {
          if (grid) grid.innerHTML = `<p class="col-span-full text-xs text-rose-500 py-6 text-center">Could not load listings. Please try again when online.</p>`;
        }
      } catch (_) {
        if (grid) grid.innerHTML = `<p class="col-span-full text-xs text-rose-500 py-6 text-center">Could not load listings. Please try again.</p>`;
      }
    } else {
      if (grid) grid.innerHTML = `<p class="col-span-full text-xs text-rose-500 py-6 text-center">Could not load listings. Please try again.</p>`;
    }
  }
}
window.loadMarketplaceCatalogue = loadMarketplaceCatalogue;

function _mpCatalogueCard(p) {
  const title = escapeHTML(p.title || "Untitled listing");
  const store = escapeHTML(p.store_name || "Member Store");
  const price = formatNaira(p.price);
  const category = escapeHTML(p.category_name || _mpListingTypeLabel(p.listing_type) || "General");
  const img = (p.images || []).filter(Boolean)[0] || null;
  const rating = p.review_count
    ? `<div class="pt-0.5"><span class="text-[10px] text-amber-500 font-bold">★ ${Number(p.avg_rating || 0).toFixed(1)} (${p.review_count})</span></div>`
    : "";
  const availBadge = p.available === false
    ? `<span class="px-1.5 py-0.5 rounded text-[9px] font-black bg-rose-100 text-rose-700">Out of stock</span>`
    : `<span class="px-1.5 py-0.5 rounded text-[9px] font-black bg-emerald-100 text-emerald-700">Available</span>`;
  return `
    <button type="button" onclick="openMpProductDetail(${p.id})" class="text-left rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-sm hover:shadow-md hover:border-indigo-300 transition">
      <div class="h-24 bg-gradient-to-br from-slate-100 to-slate-200 flex items-center justify-center text-3xl overflow-hidden">
        ${img ? `<img src="${escapeHTML(img)}" alt="" class="w-full h-full object-cover">` : "📦"}
      </div>
      <div class="p-3 space-y-1.5">
        <span class="text-[9px] font-black uppercase tracking-wider text-indigo-600">${category}</span>
        <h4 class="text-xs font-bold text-wmcNavy-950 leading-snug line-clamp-2">${title}</h4>
        <p class="text-[10px] text-slate-400 truncate">🏪 ${store}</p>
        <div class="flex items-center justify-between pt-1">
          <span class="text-sm font-black text-wmcNavy-950">${price}</span>
          ${availBadge}
        </div>
        ${rating}
      </div>
    </button>`;
}

function _mpRenderCatalogue(products) {
  const grid = document.getElementById("mp-catalogue-grid");
  if (!grid) return;
  if (!products.length) {
    grid.innerHTML = `<p class="col-span-full text-xs text-slate-400 py-6 text-center">No listings match your filters yet.</p>`;
    return;
  }
  grid.innerHTML = products.map(_mpCatalogueCard).join("");
}

async function openMpProductDetail(productId) {
  const modal = document.getElementById("modal-mp-product");
  const body = document.getElementById("mp-product-modal-body");
  if (!modal || !body) return;
  body.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading listing…</p>`;
  modal.classList.remove("hidden");
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/products/${productId}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpRenderProductDetail(data);
  } catch (err) {
    console.error("Product detail load failed:", err);
    body.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load this listing.</p>`;
  }
}
window.openMpProductDetail = openMpProductDetail;

function _mpRenderProductDetail(data) {
  const body = document.getElementById("mp-product-modal-body");
  if (!body) return;
  const p = data.product || {};
  const s = data.store || {};
  const rating = data.rating || {};
  const reviews = data.reviews || [];
  const images = (p.images || []).filter(Boolean);
  const hero = images.length ? images[0] : null;
  const thumbs = images.slice(1);
  const stockLine = p.available === false
    ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-rose-100 text-rose-700">Out of stock</span>`
    : `<span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-emerald-100 text-emerald-700">In stock • ${Number(p.stock_quantity || 0)}</span>`;

  body.innerHTML = `
    <div class="space-y-5">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-5">
        <div>
          <div class="aspect-square rounded-2xl bg-gradient-to-br from-slate-100 to-slate-200 flex items-center justify-center text-6xl overflow-hidden">
            ${hero ? `<img src="${escapeHTML(hero)}" alt="" class="w-full h-full object-cover">` : "📦"}
          </div>
          ${
            thumbs.length
              ? `<div class="grid grid-cols-4 gap-2 mt-2">${thumbs
                  .map(
                    (t) =>
                      `<div class="aspect-square rounded-xl overflow-hidden bg-slate-100"><img src="${escapeHTML(t)}" alt="" class="w-full h-full object-cover"></div>`
                  )
                  .join("")}</div>`
              : ""
          }
        </div>
        <div class="space-y-3">
          <div>
            <span class="text-[10px] font-black uppercase tracking-wider text-indigo-600">${escapeHTML(p.category_name || _mpListingTypeLabel(p.listing_type))}${p.subcategory ? " • " + escapeHTML(p.subcategory) : ""}</span>
            <h3 class="font-black text-lg text-wmcNavy-950 leading-snug mt-0.5">${escapeHTML(p.title || "Untitled listing")}</h3>
          </div>
          <div class="flex items-center gap-2 flex-wrap">
            <span class="text-2xl font-black text-wmcNavy-950">${formatNaira(p.price)}</span>
            ${stockLine}
          </div>
          <p class="text-[11px] text-slate-500">${escapeHTML(p.description || "No description provided.")}</p>
          <div class="grid grid-cols-2 gap-2 text-[11px] text-slate-500">
            <p>Type: <strong>${_mpListingTypeLabel(p.listing_type)}</strong></p>
            <p>Condition: <strong>${_mpConditionLabel(p.condition)}</strong></p>
            ${p.unit_of_measure ? `<p>Unit: <strong>${escapeHTML(p.unit_of_measure)}</strong></p>` : ""}
            ${p.is_financing_eligible ? `<p class="text-emerald-700 font-bold">✔ Financing eligible</p>` : ""}
          </div>
          ${p.delivery_info ? `<p class="text-[11px] text-slate-500">🚚 ${escapeHTML(p.delivery_info)}${p.estimated_delivery_days ? ` (~${p.estimated_delivery_days} day(s))` : ""}</p>` : ""}
          <div class="rounded-2xl border border-slate-200 p-3">
            <p class="text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Sold by</p>
            <button type="button" onclick="closeMpProductModal(); openMpStoreDetail(${s.id})" class="text-left font-black text-xs text-indigo-700 hover:underline">🏪 ${escapeHTML(s.business_trading_name || "Member Store")}</button>
            <p class="text-[10px] text-slate-400">${escapeHTML(s.category || "General")}${s.store_location ? " • " + escapeHTML(s.store_location) : ""}</p>
            ${s.contact_phone ? `<p class="text-[11px] text-slate-500 mt-1">📞 ${escapeHTML(s.contact_phone)}</p>` : ""}
          </div>
          <div class="flex items-center gap-2">
            <span class="text-amber-500 font-bold text-sm">${_mpStars(rating.average)}</span>
            <span class="text-[11px] text-slate-400">${Number(rating.average || 0).toFixed(1)} (${rating.count || 0} verified review${(rating.count || 0) === 1 ? "" : "s"})</span>
          </div>
          <button type="button" onclick="startMarketplacePurchase(${p.id})" class="w-full px-4 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-500 text-white font-black text-xs shadow-md hover:brightness-105 transition">🛒 Purchase / Finance this Item</button>
        </div>
      </div>
      <div>
        <p class="text-[10px] font-black uppercase tracking-wider text-slate-400 mb-2">Verified Buyer Reviews (${reviews.length})</p>
        ${
          reviews.length
            ? `<div class="space-y-2">${reviews
                .map(
                  (r) => `
          <div class="rounded-xl border border-slate-200 p-3">
            <div class="flex items-center justify-between">
              <span class="text-[11px] font-bold text-wmcNavy-950">${escapeHTML(r.buyer_name || "Verified buyer")}</span>
              <span class="text-amber-500 text-[11px]">${_mpStars(r.rating)}</span>
            </div>
            ${r.review_text ? `<p class="text-[11px] text-slate-500 mt-1">${escapeHTML(r.review_text)}</p>` : ""}
            <p class="text-[10px] text-slate-400 mt-1">${new Date(r.created_at).toLocaleDateString()}</p>
          </div>`
                )
                .join("")}</div>`
            : `<p class="text-[11px] text-slate-400">No verified reviews yet. Reviews appear here once buyers complete their purchase.</p>`
        }
      </div>
    </div>`;
}

function closeMpProductModal() {
  const modal = document.getElementById("modal-mp-product");
  if (modal) modal.classList.add("hidden");
}
window.closeMpProductModal = closeMpProductModal;

// =========================================================================
// STAGE 4 — INTERNAL PURCHASE WORKFLOW (spec §9–§12)
// Product selection, quantity/price calculation, the three payment options
// (A Pay Upfront / B Deposit + Cooperative Balance / C Full Cooperative
// Financing), purchase references and the My Purchases dashboard. Financing
// requests are RECORDED here; the loan-platform routing (Stage 5) and ledger
// posting (Stage 6) follow in later stages. Nothing is auto-approved.
// =========================================================================

const _MP_PAYMENT_OPTION_LABELS = {
  PAY_UPFRONT: "Pay Upfront",
  DEPOSIT_PLUS_FINANCING: "Deposit + Cooperative Balance",
  FULL_FINANCING: "Full Cooperative Financing",
};

let _mpPurchaseProduct = null;

function _mpPaymentOptionLabel(v) {
  return _MP_PAYMENT_OPTION_LABELS[v] || (v ? escapeHTML(String(v)) : "—");
}

function _mpOrderStatusBadge(status) {
  const map = {
    AWAITING_PAYMENT: "bg-amber-100 text-amber-800",
    FINANCING_PENDING: "bg-violet-100 text-violet-800",
    APPROVED: "bg-sky-100 text-sky-800",
    PROCESSING: "bg-indigo-100 text-indigo-800",
    AWAITING_DELIVERY: "bg-blue-100 text-blue-800",
    DELIVERED: "bg-teal-100 text-teal-800",
    COMPLETED: "bg-emerald-100 text-emerald-700",
    CANCELLED: "bg-slate-200 text-slate-600",
    DISPUTED: "bg-rose-100 text-rose-700",
  };
  const label = (status || "—").replace(/_/g, " ");
  return `<span class="px-2 py-0.5 rounded-full text-[10px] font-black ${map[status] || "bg-slate-100 text-slate-600"}">${escapeHTML(label)}</span>`;
}

function _mpFinancingStatusBadge(status) {
  if (!status || status === "NOT_REQUESTED") return "";
  const map = {
    SUBMITTED: "bg-amber-100 text-amber-800",
    UNDER_REVIEW: "bg-sky-100 text-sky-800",
    PENDING_INFO: "bg-orange-100 text-orange-800",
    APPROVED: "bg-emerald-100 text-emerald-700",
    REJECTED: "bg-rose-100 text-rose-700",
    CANCELLED: "bg-slate-200 text-slate-600",
    DISBURSED: "bg-indigo-100 text-indigo-800",
    COMPLETED: "bg-emerald-100 text-emerald-700",
  };
  const label = "Finance: " + String(status).replace(/_/g, " ");
  return `<span class="px-2 py-0.5 rounded-full text-[10px] font-black ${map[status] || "bg-slate-100 text-slate-600"}">${escapeHTML(label)}</span>`;
}

function _mpPaymentStatusBadge(status) {
  const map = {
    UNPAID: "bg-slate-100 text-slate-600",
    DEPOSIT_PAID: "bg-amber-100 text-amber-800",
    PARTIAL: "bg-orange-100 text-orange-800",
    PAID: "bg-emerald-100 text-emerald-700",
    REFUNDED: "bg-sky-100 text-sky-800",
  };
  const label = (status || "—").replace(/_/g, " ");
  return `<span class="px-2 py-0.5 rounded-full text-[10px] font-black ${map[status] || "bg-slate-100 text-slate-600"}">${escapeHTML(label)}</span>`;
}

async function startMarketplacePurchase(productId) {
  const modal = document.getElementById("modal-mp-purchase");
  const body = document.getElementById("mp-purchase-modal-body");
  if (!modal || !body) return;
  closeMpProductModal();
  body.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Preparing checkout…</p>`;
  modal.classList.remove("hidden");
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/products/${productId}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpPurchaseProduct = data.product || null;
    if (!_mpPurchaseProduct) throw new Error("no product");
    _mpRenderPurchaseModal(data);
  } catch (err) {
    console.error("Purchase preparation failed:", err);
    body.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not prepare checkout for this listing.</p>`;
  }
}
window.startMarketplacePurchase = startMarketplacePurchase;

function _mpPaymentOptionRow(value, title, desc, checked, enabled) {
  const cls = enabled ? "cursor-pointer hover:border-indigo-300" : "opacity-50 cursor-not-allowed";
  const dis = enabled ? "" : "disabled";
  return `
    <label class="${cls} flex items-start gap-3 rounded-xl border border-slate-200 p-3 transition">
      <input type="radio" name="mp-payment-option" value="${value}" ${checked ? "checked" : ""} ${dis} onchange="_mpOnPaymentOptionChange()" class="mt-0.5">
      <span>
        <span class="block text-xs font-black text-wmcNavy-950">${title}</span>
        <span class="block text-[11px] text-slate-500">${desc}</span>
      </span>
    </label>`;
}

function _mpRenderPurchaseModal(data) {
  const body = document.getElementById("mp-purchase-modal-body");
  if (!body) return;
  const p = data.product || {};
  const s = data.store || {};
  const eligible = p.is_financing_eligible !== false;
  const stock = Number(p.stock_quantity || 0);
  const images = (p.images || []).filter(Boolean);
  const hero = images.length ? images[0] : null;
  const variations = Array.isArray(p.variations) ? p.variations : [];
  const varName = (v) => (typeof v === "string" ? v : (v && (v.name || v.label)) || "");

  body.innerHTML = `
    <div class="space-y-4">
      <div class="flex items-center gap-3 rounded-2xl border border-slate-200 p-3">
        <div class="w-16 h-16 rounded-xl bg-gradient-to-br from-slate-100 to-slate-200 flex items-center justify-center text-3xl overflow-hidden shrink-0">
          ${hero ? `<img src="${escapeHTML(hero)}" alt="" class="w-full h-full object-cover">` : "📦"}
        </div>
        <div class="min-w-0">
          <p class="font-black text-sm text-wmcNavy-950 truncate">${escapeHTML(p.title || "Untitled listing")}</p>
          <p class="text-[11px] text-slate-500">🏪 ${escapeHTML(s.business_trading_name || "Member Store")}</p>
          <p class="text-sm font-black text-wmcNavy-950 mt-0.5">${formatNaira(p.price)} <span class="text-[10px] font-normal text-slate-400">per ${escapeHTML(p.unit_of_measure || "unit")}</span></p>
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label class="block text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Quantity</label>
          <input id="mp-purchase-qty" type="number" min="1" max="${stock}" value="1" oninput="_mpRefreshPurchaseTotals()" class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300">
          <p class="text-[10px] text-slate-400 mt-1">${stock} unit(s) available</p>
        </div>
        ${
          variations.length
            ? `<div>
                 <label class="block text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Variation</label>
                 <select id="mp-purchase-variation" class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-300">
                   <option value="">— Select —</option>
                   ${variations.map((v) => `<option value="${escapeHTML(varName(v))}">${escapeHTML(varName(v))}</option>`).join("")}
                 </select>
               </div>`
            : ""
        }
      </div>

      <div>
        <label class="block text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Payment option</label>
        <div class="space-y-2">
          ${_mpPaymentOptionRow("PAY_UPFRONT", "Pay Upfront", "Pay the full amount now; the seller is notified to fulfil.", true, true)}
          ${_mpPaymentOptionRow("DEPOSIT_PLUS_FINANCING", "Deposit + Cooperative Balance", "Pay a deposit now and finance the balance from the cooperative balance.", eligible, eligible)}
          ${_mpPaymentOptionRow("FULL_FINANCING", "Full Cooperative Financing", "Finance the entire purchase through the cooperative (subject to approval).", false, eligible)}
        </div>
        ${eligible ? "" : `<p class="text-[10px] text-amber-700 mt-1">This listing is not eligible for cooperative financing.</p>`}
      </div>

      <div id="mp-purchase-deposit-wrap" class="hidden">
        <label class="block text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Deposit amount (₦)</label>
        <input id="mp-purchase-deposit" type="number" min="0" step="0.01" value="" oninput="_mpRefreshPurchaseTotals()" class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300">
        <p class="text-[10px] text-slate-400 mt-1">Must be greater than ₦0 and less than the total.</p>
      </div>

      <div id="mp-purchase-tenure-wrap" class="hidden">
        <label class="block text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Repayment Tenure (Months)</label>
        <select id="mp-purchase-tenure" onchange="_mpRefreshPurchaseTotals()" class="w-full px-3 py-2 rounded-xl border border-indigo-200 bg-indigo-50/40 text-sm font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-300">
          ${(() => {
            const pol = window._mpFinancingPolicy || { min_tenure_months: 1, max_tenure_months: 12, default_tenure_months: 6 };
            const minT = Math.max(1, parseInt(pol.min_tenure_months || 1, 10));
            const maxT = Math.max(minT, parseInt(pol.max_tenure_months || 12, 10));
            const defT = Math.max(minT, Math.min(maxT, parseInt(pol.default_tenure_months || 6, 10)));
            let opts = "";
            for (let m = minT; m <= maxT; m++) {
              opts += `<option value="${m}"${m === defT ? " selected" : ""}>${m} Month${m > 1 ? "s" : ""}</option>`;
            }
            return opts;
          })()}
        </select>
        <p class="text-[10px] text-indigo-700 mt-1">Monthly repayment will be added to your cooperative Payment Advice once approved &amp; disbursed.</p>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label class="block text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Payment method / reference <span class="font-normal normal-case">(optional)</span></label>
          <input id="mp-purchase-method" type="text" maxlength="40" placeholder="e.g. Bank transfer, savings deduction" class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300">
        </div>
        <div>
          <label class="block text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Delivery address</label>
          <input id="mp-purchase-address" type="text" maxlength="500" placeholder="Where should this be delivered?" class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300">
        </div>
      </div>

      <div>
        <label class="block text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Note to seller <span class="font-normal normal-case">(optional)</span></label>
        <textarea id="mp-purchase-note" rows="2" maxlength="1000" placeholder="Any special instructions…" class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300"></textarea>
      </div>

      <div id="mp-purchase-summary" class="rounded-2xl border border-slate-200 bg-slate-50 p-4 space-y-1"></div>

      <div class="flex items-center gap-2 pt-1">
        <button type="button" id="mp-purchase-submit" onclick="submitMarketplacePurchase()" class="flex-1 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-500 text-white font-black text-xs shadow-md hover:brightness-105 transition">Confirm Purchase</button>
        <button type="button" onclick="closeMpPurchaseModal()" class="py-2.5 px-4 rounded-xl border border-slate-300 text-slate-600 font-bold text-xs hover:bg-slate-100 transition">Cancel</button>
      </div>
    </div>`;

  _mpRefreshPurchaseTotals();
}

function _mpSelectedPaymentOption() {
  const el = document.querySelector('input[name="mp-payment-option"]:checked');
  return el ? el.value : null;
}

function _mpOnPaymentOptionChange() {
  const opt = _mpSelectedPaymentOption();
  const wrap = document.getElementById("mp-purchase-deposit-wrap");
  if (wrap) wrap.classList.toggle("hidden", opt !== "DEPOSIT_PLUS_FINANCING");
  const tenureWrap = document.getElementById("mp-purchase-tenure-wrap");
  if (tenureWrap) tenureWrap.classList.toggle("hidden", opt !== "DEPOSIT_PLUS_FINANCING" && opt !== "FULL_FINANCING");
  _mpRefreshPurchaseTotals();
}
window._mpOnPaymentOptionChange = _mpOnPaymentOptionChange;

function _mpRefreshPurchaseTotals() {
  const p = _mpPurchaseProduct;
  const box = document.getElementById("mp-purchase-summary");
  if (!p || !box) return;
  const qtyEl = document.getElementById("mp-purchase-qty");
  const qty = Math.max(1, parseInt(qtyEl ? qtyEl.value : "1", 10) || 1);
  const subtotal = (parseFloat(p.price) || 0) * qty;
  const opt = _mpSelectedPaymentOption();
  const depEl = document.getElementById("mp-purchase-deposit");
  let deposit = 0;
  let financing = 0;
  let payNow = 0;
  if (opt === "PAY_UPFRONT") {
    payNow = subtotal;
  } else if (opt === "DEPOSIT_PLUS_FINANCING") {
    deposit = parseFloat(depEl ? depEl.value : "") || 0;
    financing = Math.max(0, subtotal - deposit);
    payNow = deposit;
  } else if (opt === "FULL_FINANCING") {
    financing = subtotal;
  }
  const tenureEl = document.getElementById("mp-purchase-tenure");
  const tenure = Math.max(1, parseInt(tenureEl ? tenureEl.value : "6", 10) || 6);
  const estMonthly = financing > 0 ? (financing / tenure) : 0;
  box.innerHTML = `
    <div class="flex items-center justify-between text-xs"><span class="text-slate-500">Unit price × ${qty}</span><span class="font-bold text-wmcNavy-950">${formatNaira(subtotal)}</span></div>
    <div class="flex items-center justify-between text-xs"><span class="text-slate-500">Paying now</span><span class="font-bold text-wmcNavy-950">${formatNaira(payNow)}</span></div>
    <div class="flex items-center justify-between text-xs"><span class="text-slate-500">Cooperative financing</span><span class="font-bold ${financing > 0 ? "text-indigo-700" : "text-slate-400"}">${formatNaira(financing)}</span></div>
    ${financing > 0 ? `<div class="flex items-center justify-between text-xs"><span class="text-indigo-700">Est. monthly principal (${tenure} mo)</span><span class="font-bold text-indigo-800">${formatNaira(estMonthly)}/mo</span></div>` : ""}
    <div class="flex items-center justify-between border-t border-slate-200 pt-1 mt-1"><span class="text-xs font-black text-wmcNavy-950">Total</span><span class="text-sm font-black text-wmcNavy-950">${formatNaira(subtotal)}</span></div>`;
}
window._mpRefreshPurchaseTotals = _mpRefreshPurchaseTotals;

async function submitMarketplacePurchase() {
  const p = _mpPurchaseProduct;
  if (!p) return;
  const opt = _mpSelectedPaymentOption();
  if (!opt) {
    showToast("Please choose a payment option.", "warning", 3000);
    return;
  }
  const qtyEl = document.getElementById("mp-purchase-qty");
  const qty = Math.max(1, parseInt(qtyEl ? qtyEl.value : "1", 10) || 1);
  const depEl = document.getElementById("mp-purchase-deposit");
  const depRaw = depEl ? depEl.value : "";
  const deposit = depRaw === "" ? null : parseFloat(depRaw);
  const methodEl = document.getElementById("mp-purchase-method");
  const addressEl = document.getElementById("mp-purchase-address");
  const noteEl = document.getElementById("mp-purchase-note");
  const varEl = document.getElementById("mp-purchase-variation");
  const tenureEl = document.getElementById("mp-purchase-tenure");
  const tenureVal = tenureEl ? parseInt(tenureEl.value, 10) : null;

  if (opt === "DEPOSIT_PLUS_FINANCING" && (!deposit || deposit <= 0)) {
    showToast("Enter a deposit amount greater than zero.", "warning", 3000);
    return;
  }

  const btn = document.getElementById("mp-purchase-submit");
  if (btn) { btn.disabled = true; btn.textContent = "Submitting…"; }
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/orders`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        product_id: p.id,
        quantity: qty,
        payment_option: opt,
        payment_method: methodEl ? methodEl.value || null : null,
        deposit_amount: opt === "DEPOSIT_PLUS_FINANCING" ? deposit : null,
        delivery_address: addressEl ? addressEl.value || null : null,
        buyer_note: noteEl ? noteEl.value || null : null,
        variation: varEl ? varEl.value || null : null,
        tenure_months: opt !== "PAY_UPFRONT" && tenureVal ? tenureVal : null,
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Could not submit the purchase."), "error", 5000);
      if (btn) { btn.disabled = false; btn.textContent = "Confirm Purchase"; }
      return;
    }
    showToast(data.message || "Purchase submitted.", "success", 4000);
    closeMpPurchaseModal();
    switchMarketplaceTab("purchases");
  } catch (err) {
    console.error("Purchase submit failed:", err);
    showToast("Network error while submitting the purchase.", "error", 3000);
    if (btn) { btn.disabled = false; btn.textContent = "Confirm Purchase"; }
  }
}
window.submitMarketplacePurchase = submitMarketplacePurchase;

function closeMpPurchaseModal() {
  const modal = document.getElementById("modal-mp-purchase");
  if (modal) modal.classList.add("hidden");
  _mpPurchaseProduct = null;
}
window.closeMpPurchaseModal = closeMpPurchaseModal;

// ---------------------------------------------------- Buyer: My Purchases (spec §12)
async function loadMyPurchases() {
  const list = document.getElementById("mp-purchases-list");
  if (!list) return;
  const statusSel = document.getElementById("mp-purchases-status");
  const status = statusSel ? statusSel.value : "";
  list.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading your purchases…</p>`;
  try {
    const qs = status ? `?status=${encodeURIComponent(status)}` : "";
    const res = await fetch(`${API_BASE_URL}/marketplace/orders${qs}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpRenderPurchases(data.orders || []);
  } catch (err) {
    console.error("My purchases load failed:", err);
    list.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load your purchases.</p>`;
  }
}
window.loadMyPurchases = loadMyPurchases;

function _mpRenderPurchases(orders) {
  const list = document.getElementById("mp-purchases-list");
  if (!list) return;
  if (!orders.length) {
    list.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">You have no marketplace purchases yet.</p>`;
    return;
  }
  list.innerHTML = orders.map(_mpPurchaseCard).join("");
}

function _mpPurchaseCard(o) {
  const canCancel = ["AWAITING_PAYMENT", "FINANCING_PENDING"].includes(o.order_status);
  const rows = [];
  if (o.deposit_amount > 0) rows.push(`<p class="text-[11px] text-slate-500">Deposit: <strong>${formatNaira(o.deposit_amount)}</strong></p>`);
  if (o.financing_amount > 0) rows.push(`<p class="text-[11px] text-slate-500">Financing: <strong class="text-indigo-700">${formatNaira(o.financing_amount)}</strong></p>`);
  return `
    <div class="rounded-2xl border border-slate-200 p-4 hover:border-indigo-300 transition">
      <div class="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div class="min-w-0">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="font-mono text-[11px] font-bold text-slate-500">${escapeHTML(o.order_reference || "—")}</span>
            ${_mpOrderStatusBadge(o.order_status)}
            ${_mpFinancingStatusBadge(o.financing_status)}
          </div>
          <p class="font-black text-sm text-wmcNavy-950 mt-1 truncate">${escapeHTML(o.product_title || "Marketplace item")}${o.quantity > 1 ? ` <span class="text-slate-400 font-normal">× ${o.quantity}</span>` : ""}</p>
          <p class="text-[11px] text-slate-500">🏪 ${escapeHTML(o.store_name || "Member Store")} • ${_mpPaymentOptionLabel(o.payment_option)}</p>
          <p class="text-[10px] text-slate-400 mt-0.5">${o.created_at ? new Date(o.created_at).toLocaleString() : ""}</p>
        </div>
        <div class="sm:text-right shrink-0">
          <p class="text-lg font-black text-wmcNavy-950">${formatNaira(o.total_amount)}</p>
          ${rows.join("")}
          <div class="flex sm:justify-end gap-2 mt-2">
            <button type="button" onclick="openOrderDetail(${o.id})" class="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-[11px] transition">View</button>
            ${canCancel ? `<button type="button" onclick="cancelOrder(${o.id})" class="px-3 py-1.5 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold text-[11px] transition">Cancel</button>` : ""}
          </div>
        </div>
      </div>
    </div>`;
}

async function openOrderDetail(orderId) {
  const modal = document.getElementById("modal-mp-order");
  const body = document.getElementById("mp-order-modal-body");
  if (!modal || !body) return;
  body.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading purchase…</p>`;
  modal.classList.remove("hidden");
  try {
    const [res, dres] = await Promise.all([
      fetch(`${API_BASE_URL}/marketplace/orders/${orderId}`),
      fetch(`${API_BASE_URL}/marketplace/orders/${orderId}/delivery`).catch(() => null),
    ]);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    let delivery = null;
    if (dres && dres.ok) {
      const ddata = await dres.json().catch(() => ({}));
      delivery = ddata.delivery || null;
    }
    _mpRenderOrderDetail(data, delivery);
  } catch (err) {
    console.error("Order detail load failed:", err);
    body.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load this purchase.</p>`;
  }
}
window.openOrderDetail = openOrderDetail;

function _mpRenderOrderDetail(data, delivery) {
  const body = document.getElementById("mp-order-modal-body");
  if (!body) return;
  const o = data.order || {};
  const items = data.items || [];
  const history = data.history || [];
  const financing = data.financing;
  const payments = data.payments || [];
  const canCancel = data.is_buyer && ["AWAITING_PAYMENT", "FINANCING_PENDING"].includes(o.order_status);

  // Stage 6 — fulfilment record, plus buyer & administrator actions.
  const isBuyer = Boolean(data.is_buyer);
  const isAdmin = _mpIsAdmin();
  const st = o.order_status;
  const canConfirmReceipt = isBuyer && ["AWAITING_DELIVERY", "DELIVERED"].includes(st);
  const canDispute = (isBuyer || isAdmin) && !["CANCELLED", "COMPLETED"].includes(st);
  const canConfirmPayment = isAdmin && ["AWAITING_PAYMENT", "FINANCING_PENDING", "APPROVED"].includes(st);

  const deliveryHtml = delivery
    ? `
      <div class="rounded-2xl border border-slate-200 p-3 space-y-1">
        <p class="text-[10px] font-black uppercase tracking-wider text-slate-400">Fulfilment / delivery</p>
        <p class="text-[11px] text-slate-600">Status: ${_mpDeliveryStatusBadge(delivery.status)}${delivery.delivery_reference ? ` <span class="font-mono text-slate-400">${escapeHTML(delivery.delivery_reference)}</span>` : ""}</p>
        ${delivery.carrier ? `<p class="text-[11px] text-slate-600">Carrier: <strong>${escapeHTML(delivery.carrier)}</strong>${delivery.tracking_number ? ` • ${escapeHTML(delivery.tracking_number)}` : ""}</p>` : ""}
        ${delivery.delivery_address ? `<p class="text-[11px] text-slate-600">📍 ${escapeHTML(delivery.delivery_address)}</p>` : ""}
        ${delivery.delivery_note ? `<p class="text-[11px] text-slate-600">📝 ${escapeHTML(delivery.delivery_note)}</p>` : ""}
        ${Array.isArray(delivery.evidence_urls) && delivery.evidence_urls.length
          ? `<div class="flex flex-wrap gap-2 pt-1">${delivery.evidence_urls.map((u, i) => `<a href="${escapeHTML(u)}" target="_blank" rel="noopener" class="text-[10px] font-bold text-indigo-600 underline">Evidence ${i + 1}</a>`).join("")}</div>`
          : ""}
      </div>`
    : "";

  const actionButtons = [];
  if (canConfirmReceipt) {
    actionButtons.push(`<button type="button" onclick="mpConfirmReceipt(${o.id})" class="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-black text-xs transition">✅ Confirm receipt of goods/service</button>`);
  }
  if (canDispute) {
    actionButtons.push(`<button type="button" onclick="openMpDisputeModal(${o.id}, '${isBuyer ? "BUYER" : "ADMIN"}')" class="w-full py-2.5 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 font-black text-xs transition">⚠️ Raise a dispute</button>`);
  }
  if (canConfirmPayment) {
    actionButtons.push(`<button type="button" onclick="mpAdminConfirmPayment(${o.id})" class="w-full py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-black text-xs transition">🛡️ Confirm payment &amp; notify seller</button>`);
  }
  const actionsHtml = actionButtons.join("");

  const itemsHtml = items.length
    ? items.map((it) => `
        <div class="flex items-center justify-between text-xs py-1.5 border-b border-slate-100 last:border-0">
          <span class="text-slate-600">${escapeHTML(it.product_title || "Item")}${it.variation ? ` <span class="text-slate-400">(${escapeHTML(it.variation)})</span>` : ""} × ${it.quantity}</span>
          <span class="font-bold text-wmcNavy-950">${formatNaira(it.line_total)}</span>
        </div>`).join("")
    : `<p class="text-[11px] text-slate-400">No items.</p>`;

  const paymentsHtml = payments.length
    ? payments.map((pm) => `
        <div class="flex items-center justify-between text-[11px] py-1">
          <span class="text-slate-500">${escapeHTML(String(pm.payment_type || "").replace(/_/g, " "))}${pm.payment_method ? " • " + escapeHTML(pm.payment_method) : ""}</span>
          <span class="font-bold text-wmcNavy-950">${formatNaira(pm.amount)} <span class="text-slate-400 font-normal">${escapeHTML(pm.status || "")}</span></span>
        </div>`).join("")
    : `<p class="text-[11px] text-slate-400">No payments recorded.</p>`;

  const historyHtml = history.length
    ? history.map((h) => `
        <div class="flex items-start gap-2 text-[11px]">
          <span class="mt-1 w-1.5 h-1.5 rounded-full bg-indigo-400 shrink-0"></span>
          <div>
            <p class="text-slate-600">${_mpOrderStatusBadge(h.new_status)} <span class="text-slate-400">${h.created_at ? new Date(h.created_at).toLocaleString() : ""}</span></p>
            ${h.note ? `<p class="text-slate-400">${escapeHTML(h.note)}</p>` : ""}
          </div>
        </div>`).join("")
    : "";

  const financingHtml = financing
    ? `
      <div class="rounded-2xl border border-indigo-200 bg-indigo-50/60 p-3 space-y-1">
        <p class="text-[10px] font-black uppercase tracking-wider text-indigo-700">Financing request</p>
        <p class="text-[11px] text-slate-600">Reference: <strong class="font-mono">${escapeHTML(financing.financing_reference || "—")}</strong></p>
        <p class="text-[11px] text-slate-600">Financed: <strong>${formatNaira(financing.financing_amount)}</strong> • Deposit: <strong>${formatNaira(financing.member_deposit)}</strong></p>
        <p class="text-[11px] text-slate-600">Status: ${_mpFinancingStatusBadge(financing.status)}</p>
      </div>`
    : "";

  const loan = data.linked_loan;
  const loanHtml = loan
    ? `
      <div class="rounded-2xl border border-slate-200 p-3 space-y-1">
        <p class="text-[10px] font-black uppercase tracking-wider text-slate-400">Cooperative financing (loan platform)</p>
        <p class="text-[11px] text-slate-600">Loan reference: <strong class="font-mono">${escapeHTML(loan.loan_reference || "—")}</strong></p>
        <p class="text-[11px] text-slate-600">Stage: <strong>${escapeHTML(loan.stage_label || "—")}</strong> • Status: <strong>${escapeHTML(String(loan.status || "—").replace(/_/g, " "))}</strong></p>
        <p class="text-[11px] text-slate-600">Principal: <strong>${formatNaira(loan.principal_amount)}</strong> • Repayable: <strong>${formatNaira(loan.total_amount_payable)}</strong></p>
        <p class="text-[11px] text-slate-600">Tenure: <strong>${escapeHTML(String(loan.tenure_months === null || loan.tenure_months === undefined ? "—" : loan.tenure_months))} months</strong> • Monthly: <strong>${formatNaira(loan.monthly_installment)}</strong></p>
      </div>`
    : "";

  body.innerHTML = `
    <div class="space-y-4">
      <div class="flex items-center gap-2 flex-wrap">
        <span class="font-mono text-xs font-bold text-slate-500">${escapeHTML(o.order_reference || "—")}</span>
        ${_mpOrderStatusBadge(o.order_status)}
        ${_mpPaymentStatusBadge(o.payment_status)}
      </div>
      <div class="grid grid-cols-2 sm:grid-cols-3 gap-3 text-[11px]">
        <div><p class="text-slate-400">Option</p><p class="font-bold text-wmcNavy-950">${_mpPaymentOptionLabel(o.payment_option)}</p></div>
        <div><p class="text-slate-400">Delivery</p><p class="font-bold text-wmcNavy-950">${escapeHTML(String(o.delivery_status || "—").replace(/_/g, " "))}</p></div>
        <div><p class="text-slate-400">Date</p><p class="font-bold text-wmcNavy-950">${o.created_at ? new Date(o.created_at).toLocaleDateString() : "—"}</p></div>
      </div>
      <div class="rounded-2xl border border-slate-200 p-3">
        <p class="text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Items</p>
        ${itemsHtml}
      </div>
      <div class="rounded-2xl border border-slate-200 p-3 space-y-0.5">
        <div class="flex justify-between text-xs"><span class="text-slate-500">Subtotal</span><span class="font-bold">${formatNaira(o.subtotal)}</span></div>
        <div class="flex justify-between text-xs"><span class="text-slate-500">Deposit</span><span class="font-bold">${formatNaira(o.deposit_amount)}</span></div>
        <div class="flex justify-between text-xs"><span class="text-slate-500">Cooperative financing</span><span class="font-bold">${formatNaira(o.financing_amount)}</span></div>
        <div class="flex justify-between text-sm border-t border-slate-200 pt-1 mt-1"><span class="font-black">Total</span><span class="font-black">${formatNaira(o.total_amount)}</span></div>
      </div>
      ${financingHtml}
      ${loanHtml}
      ${deliveryHtml}
      <div class="rounded-2xl border border-slate-200 p-3">
        <p class="text-[10px] font-black uppercase tracking-wider text-slate-400 mb-1">Payments</p>
        ${paymentsHtml}
      </div>
      ${
        o.delivery_address || o.buyer_note
          ? `<div class="rounded-2xl border border-slate-200 p-3 space-y-1">
               ${o.delivery_address ? `<p class="text-[11px] text-slate-600">📍 Delivery: ${escapeHTML(o.delivery_address)}</p>` : ""}
               ${o.buyer_note ? `<p class="text-[11px] text-slate-600">📝 Note: ${escapeHTML(o.buyer_note)}</p>` : ""}
             </div>`
          : ""
      }
      ${
        historyHtml
          ? `<div class="rounded-2xl border border-slate-200 p-3 space-y-2">
               <p class="text-[10px] font-black uppercase tracking-wider text-slate-400">Timeline</p>
               ${historyHtml}
             </div>`
          : ""
      }
      ${
        canCancel
          ? `<button type="button" onclick="cancelOrder(${o.id}, true)" class="w-full py-2.5 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 font-black text-xs transition">Cancel this purchase</button>`
          : ""
      }
      ${actionsHtml}
    </div>`;
}

function closeMpOrderModal() {
  const modal = document.getElementById("modal-mp-order");
  if (modal) modal.classList.add("hidden");
}
window.closeMpOrderModal = closeMpOrderModal;

async function cancelOrder(orderId, fromDetail = false) {
  if (!confirm("Cancel this purchase? This cannot be undone.")) return;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/orders/${orderId}/cancel`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reason: "Cancelled by buyer." }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Could not cancel the purchase."), "error", 4000);
      return;
    }
    showToast(data.message || "Purchase cancelled.", "success", 3500);
    if (fromDetail) closeMpOrderModal();
    loadMyPurchases();
  } catch (err) {
    console.error("Cancel failed:", err);
    showToast("Network error while cancelling the purchase.", "error", 3000);
  }
}
window.cancelOrder = cancelOrder;

// ----------------------------------------------------- Seller: listing manager
async function loadSellerDashboard() {
  const summary = document.getElementById("mp-seller-summary");
  const list = document.getElementById("mp-seller-listings");
  const editor = document.getElementById("mp-listing-editor");
  if (editor) {
    editor.classList.add("hidden");
    editor.innerHTML = "";
  }
  _mpListingEditorProductId = null;
  if (summary) summary.innerHTML = "";
  if (list) list.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading your listings…</p>`;

  await loadMarketplaceProductCategories();

  let storeInfo;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/my-store`);
    if (!res.ok) throw new Error("bad status");
    storeInfo = await res.json();
  } catch (err) {
    console.error("Seller dashboard store load failed:", err);
    if (list) list.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load your store.</p>`;
    return;
  }

  if (storeInfo.is_admin_account) {
    if (list) list.innerHTML = `<p class="text-xs text-slate-500 py-6 text-center">Administrator accounts do not operate member stores.</p>`;
    return;
  }
  if (!storeInfo.owns_store) {
    if (list) list.innerHTML = `<p class="text-xs text-slate-500 py-6 text-center">Open your store in the <strong>My Store</strong> tab before creating listings.</p>`;
    return;
  }

  const store = storeInfo.store || {};
  if (store.status !== "APPROVED" && summary) {
    summary.innerHTML = `<div class="col-span-full rounded-xl bg-amber-50 border border-amber-200 p-3 text-[11px] text-amber-800">Your store is <strong>${escapeHTML(_mpStatusLabel(store.status))}</strong>. You can prepare listings now; publishing is enabled once your store is approved.</div>`;
  }

  // Stage 6 — the seller's received orders & fulfilment queue.
  loadSellerOrders();

  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/my-store/products`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpRenderSellerListings(data.products || []);
  } catch (err) {
    console.error("Seller listings load failed:", err);
    if (list) list.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load your listings.</p>`;
  }
}
window.loadSellerDashboard = loadSellerDashboard;

function _mpListingActionBtn(p, action, label, cls) {
  return `<button type="button" onclick="mpListingAction(${p.id}, '${action}')" class="px-2.5 py-1.5 rounded-lg text-[10px] font-black ${cls}">${label}</button>`;
}

function _mpRenderSellerListings(products) {
  _mpSellerProductsCache = products;
  const summary = document.getElementById("mp-seller-summary");
  const list = document.getElementById("mp-seller-listings");
  let published = 0;
  let drafts = 0;
  let other = 0;
  products.forEach((p) => {
    if (p.listing_status === "PUBLISHED") published++;
    else if (p.listing_status === "DRAFT") drafts++;
    else other++;
  });
  if (summary && products.length) {
    const card = (label, value, cls) =>
      `<div class="rounded-2xl border border-slate-200 p-3"><p class="text-[10px] font-black uppercase tracking-wider text-slate-400">${label}</p><p class="text-lg font-black ${cls || "text-wmcNavy-950"}">${value}</p></div>`;
    summary.innerHTML =
      card("Total", products.length) +
      card("Published", published, "text-emerald-600") +
      card("Drafts", drafts, "text-slate-600") +
      card("Other", other, "text-amber-600");
  }
  if (!list) return;
  if (!products.length) {
    list.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">You have no listings yet. Use <strong>＋ New Listing</strong> to add your first product or service.</p>`;
    return;
  }
  list.innerHTML = products
    .map((p) => {
      const actions = [];
      if (p.listing_status === "PUBLISHED") {
        actions.push(_mpListingActionBtn(p, "unpublish", "Unpublish", "bg-amber-100 text-amber-800 hover:bg-amber-200"));
      } else if (["DRAFT", "UNPUBLISHED", "PENDING_APPROVAL"].includes(p.listing_status)) {
        actions.push(_mpListingActionBtn(p, "publish", "Publish", "bg-emerald-600 text-white hover:bg-emerald-500"));
      }
      if (p.listing_status !== "ARCHIVED") {
        actions.push(_mpListingActionBtn(p, "archive", "Archive", "bg-slate-200 text-slate-700 hover:bg-slate-300"));
      }
      return `
      <div class="rounded-2xl border border-slate-200 p-4">
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0">
            <p class="font-black text-xs text-wmcNavy-950 truncate">${escapeHTML(p.title || "Listing")}</p>
            <p class="text-[10px] text-slate-400 truncate">${escapeHTML(p.category_name || _mpListingTypeLabel(p.listing_type))} • ${formatNaira(p.price)} • ${Number(p.stock_quantity || 0)} in stock</p>
          </div>
          <div class="shrink-0">${_mpListingStatusBadge(p.listing_status)}</div>
        </div>
        <div class="flex flex-wrap gap-2 mt-3">
          <button type="button" onclick="editMarketplaceListing(${p.id})" class="px-2.5 py-1.5 rounded-lg text-[10px] font-black bg-indigo-50 text-indigo-700 hover:bg-indigo-100">Edit</button>
          ${actions.join("")}
        </div>
      </div>`;
    })
    .join("");
}

async function mpListingAction(productId, action) {
  const labels = { publish: "Publish", unpublish: "Unpublish", archive: "Archive" };
  if (!confirm(`${labels[action] || action} this listing?`)) return;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/my-store/products/${productId}/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(data.detail || "Action failed.", "error", 4000);
      return;
    }
    showToast(data.message || `${labels[action] || action} successful.`, "success", 3000);
    loadSellerDashboard();
  } catch (err) {
    console.error("Listing action failed:", err);
    showToast("Network error while updating the listing.", "error", 3000);
  }
}
window.mpListingAction = mpListingAction;

// ----------------------------------------------------- Seller: listing editor
function newMarketplaceListing() {
  _mpRenderListingEditor(null);
}
window.newMarketplaceListing = newMarketplaceListing;

function editMarketplaceListing(productId) {
  const product = (_mpSellerProductsCache || []).find((p) => Number(p.id) === Number(productId));
  if (!product) {
    showToast("Could not open that listing.", "error", 3000);
    return;
  }
  _mpRenderListingEditor(product);
}
window.editMarketplaceListing = editMarketplaceListing;

function _mpRenderListingEditor(product) {
  const editor = document.getElementById("mp-listing-editor");
  if (!editor) return;
  _mpListingEditorProductId = product ? product.id : null;
  const isEdit = Boolean(product);
  const cats = (_mpProductCategoriesCache || []).filter((c) => !c.parent_id);
  const inputCls = "mt-1 w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-300";
  const labelCls = "text-[10px] font-black uppercase tracking-wider text-slate-400";
  const v = (k) => (product && product[k] != null ? escapeHTML(String(product[k])) : "");
  const imagesText = product && Array.isArray(product.images) ? product.images.join("\n") : "";
  const variationsText =
    product && Array.isArray(product.variations)
      ? product.variations
          .map((x) => (typeof x === "string" ? x : (x && (x.name || x.label || x.title)) || ""))
          .filter(Boolean)
          .join("\n")
      : "";

  editor.classList.remove("hidden");
  editor.innerHTML = `
    <div class="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 space-y-3">
      <div class="flex items-center justify-between">
        <h3 class="font-black text-sm text-wmcNavy-950">${isEdit ? "Edit Listing" : "New Listing"}</h3>
        <button type="button" onclick="closeMpListingEditor()" class="text-[11px] font-bold text-slate-400 hover:text-slate-600">✕ Cancel</button>
      </div>
      <div>
        <label class="${labelCls}">Title *</label>
        <input id="mp-listing-title" type="text" maxlength="200" value="${v("title")}" class="${inputCls}">
      </div>
      <div>
        <label class="${labelCls}">Description</label>
        <textarea id="mp-listing-description" rows="3" maxlength="4000" class="${inputCls}">${v("description")}</textarea>
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <label class="${labelCls}">Category</label>
          <select id="mp-listing-category" class="${inputCls} bg-white">
            <option value="">Uncategorised</option>
            ${cats
              .map(
                (c) =>
                  `<option value="${c.id}" ${product && Number(product.category_id) === Number(c.id) ? "selected" : ""}>${escapeHTML(c.name)}</option>`
              )
              .join("")}
          </select>
        </div>
        <div><label class="${labelCls}">Subcategory</label><input id="mp-listing-subcategory" maxlength="120" value="${v("subcategory")}" class="${inputCls}"></div>
        <div>
          <label class="${labelCls}">Listing Type</label>
          <select id="mp-listing-type" class="${inputCls} bg-white">
            ${Object.entries(_MP_LISTING_TYPE_LABELS)
              .map(([k, l]) => `<option value="${k}" ${product && product.listing_type === k ? "selected" : ""}>${l}</option>`)
              .join("")}
          </select>
        </div>
        <div>
          <label class="${labelCls}">Condition</label>
          <select id="mp-listing-condition" class="${inputCls} bg-white">
            ${Object.entries(_MP_CONDITION_LABELS)
              .map(([k, l]) => `<option value="${k}" ${product && product.condition === k ? "selected" : ""}>${l}</option>`)
              .join("")}
          </select>
        </div>
        <div><label class="${labelCls}">Unit of Measure</label><input id="mp-listing-unit" maxlength="50" value="${v("unit_of_measure")}" placeholder="e.g. bag, kg, piece" class="${inputCls}"></div>
        <div><label class="${labelCls}">Price (₦) *</label><input id="mp-listing-price" type="number" min="0" step="0.01" value="${product ? Number(product.price || 0) : ""}" class="${inputCls}"></div>
        <div><label class="${labelCls}">Stock Quantity</label><input id="mp-listing-stock" type="number" min="0" step="1" value="${product ? Number(product.stock_quantity || 0) : 0}" class="${inputCls}"></div>
        <div><label class="${labelCls}">Est. Delivery (days)</label><input id="mp-listing-deldays" type="number" min="0" step="1" value="${product && product.estimated_delivery_days != null ? Number(product.estimated_delivery_days) : ""}" class="${inputCls}"></div>
      </div>
      <div>
        <label class="${labelCls}">Delivery Information</label>
        <textarea id="mp-listing-delivery" rows="2" maxlength="1000" class="${inputCls}">${v("delivery_info")}</textarea>
      </div>
      <div>
        <label class="${labelCls}">Image URLs (one per line)</label>
        <textarea id="mp-listing-images" rows="2" class="${inputCls}" placeholder="https://…">${escapeHTML(imagesText)}</textarea>
      </div>
      <div>
        <label class="${labelCls}">Variations / Options (one per line)</label>
        <textarea id="mp-listing-variations" rows="2" class="${inputCls}" placeholder="e.g. Size L">${escapeHTML(variationsText)}</textarea>
      </div>
      <label class="flex items-center gap-2 text-[11px] text-slate-500">
        <input id="mp-listing-financing" type="checkbox" ${product && product.is_financing_eligible ? "checked" : ""} class="rounded border-slate-300">
        Eligible for cooperative financing (purchase via loan)
      </label>
      <div class="flex flex-wrap gap-2 pt-1">
        <button type="button" onclick="submitMarketplaceListing()" class="px-4 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-500 text-white font-black text-xs shadow-md hover:brightness-105 transition">${isEdit ? "Save Changes" : "Save as Draft"}</button>
        <button type="button" onclick="closeMpListingEditor()" class="px-4 py-2.5 rounded-xl border border-slate-200 text-slate-600 font-bold text-xs hover:bg-slate-50 transition">Cancel</button>
      </div>
    </div>`;
  editor.scrollIntoView({ behavior: "smooth", block: "start" });
}

function closeMpListingEditor() {
  const editor = document.getElementById("mp-listing-editor");
  if (editor) {
    editor.classList.add("hidden");
    editor.innerHTML = "";
  }
  _mpListingEditorProductId = null;
}
window.closeMpListingEditor = closeMpListingEditor;

function _mpCollectListingPayload() {
  const g = (id) => {
    const el = document.getElementById(id);
    return el ? el.value.trim() : "";
  };
  const num = (id) => {
    const el = document.getElementById(id);
    const n = el ? parseFloat(el.value) : NaN;
    return isNaN(n) ? 0 : n;
  };
  const lines = (id) => g(id).split("\n").map((s) => s.trim()).filter(Boolean);
  const fin = document.getElementById("mp-listing-financing");
  const catVal = g("mp-listing-category");
  const delEl = document.getElementById("mp-listing-deldays");
  let delDays = null;
  if (delEl && delEl.value.trim() !== "") {
    const n = parseInt(delEl.value, 10);
    delDays = isNaN(n) ? null : n;
  }
  return {
    product_title: g("mp-listing-title"),
    description: g("mp-listing-description") || null,
    category_id: catVal ? Number(catVal) : null,
    subcategory: g("mp-listing-subcategory") || null,
    listing_type: g("mp-listing-type") || null,
    condition: g("mp-listing-condition") || null,
    unit_of_measure: g("mp-listing-unit") || null,
    price: num("mp-listing-price"),
    stock_quantity: Math.max(0, Math.floor(num("mp-listing-stock"))),
    estimated_delivery_days: delDays,
    delivery_info: g("mp-listing-delivery") || null,
    image_urls: lines("mp-listing-images"),
    variations: lines("mp-listing-variations").map((name) => ({ name })),
    is_financing_eligible: fin ? fin.checked : false,
  };
}

async function submitMarketplaceListing() {
  const payload = _mpCollectListingPayload();
  if (!payload.product_title || payload.product_title.length < 3) {
    showToast("Please enter a listing title (min 3 characters).", "warning", 3000);
    return;
  }
  if (payload.price < 0) {
    showToast("Price cannot be negative.", "warning", 3000);
    return;
  }
  const isEdit = Boolean(_mpListingEditorProductId);
  const url = isEdit
    ? `${API_BASE_URL}/marketplace/my-store/products/${_mpListingEditorProductId}`
    : `${API_BASE_URL}/marketplace/my-store/products`;
  try {
    const res = await fetch(url, {
      method: isEdit ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(data.detail || "Could not save the listing.", "error", 4000);
      return;
    }
    showToast(isEdit ? "Listing updated." : data.message || "Draft saved.", "success", 3500);
    closeMpListingEditor();
    loadSellerDashboard();
  } catch (err) {
    console.error("Listing save failed:", err);
    showToast("Network error while saving the listing.", "error", 3000);
  }
}
window.submitMarketplaceListing = submitMarketplaceListing;

// =============================================================================
// CO-CARE MARKETPLACE — STAGE 6 (SELLER FULFILMENT, BUYER CONFIRMATION,
// DISPUTES & SETTLEMENT MONITORING)
// Seller order management, delivery + evidence, buyer receipt confirmation,
// disputes, and administrator fulfilment / settlement views (spec §13–§16).
// =============================================================================
const _MP_DELIVERY_STATUS_LABELS = {
  PREPARING: "Preparing",
  SHIPPED: "Shipped",
  DELIVERED: "Delivered",
  CONFIRMED: "Confirmed",
  CANCELLED: "Cancelled",
};
const _MP_SETTLEMENT_STATUS_LABELS = {
  AWAITING_BUYER_CONFIRMATION: "Awaiting buyer confirmation",
  PENDING_SETTLEMENT: "Pending settlement",
  SETTLEMENT_PROCESSING: "Processing",
  SETTLED: "Settled",
  SETTLEMENT_FAILED: "Failed",
  DISPUTED: "Disputed",
  REVERSED: "Reversed",
};
const _MP_DISPUTE_STATUS_LABELS = {
  OPEN: "Open",
  UNDER_REVIEW: "Under review",
  RESOLVED: "Resolved",
  REJECTED: "Rejected",
  CANCELLED: "Cancelled",
};
const _MP_DISPUTE_REASON_LABELS = {
  NOT_RECEIVED: "Not received",
  INCOMPLETE_DELIVERY: "Incomplete delivery",
  DEFECTIVE: "Defective item",
  WRONG_ITEM: "Wrong item",
  OTHER: "Other",
};
let _mpDeliveryContext = null;
let _mpDisputeContext = null;

function _mpDeliveryStatusBadge(status) {
  const map = {
    PREPARING: "bg-slate-100 text-slate-600",
    SHIPPED: "bg-sky-100 text-sky-800",
    DELIVERED: "bg-teal-100 text-teal-800",
    CONFIRMED: "bg-emerald-100 text-emerald-700",
    CANCELLED: "bg-slate-200 text-slate-600",
  };
  const label = _MP_DELIVERY_STATUS_LABELS[status] || String(status || "—").replace(/_/g, " ");
  return `<span class="px-2 py-0.5 rounded-full text-[10px] font-black ${map[status] || "bg-slate-100 text-slate-600"}">${escapeHTML(label)}</span>`;
}

function _mpSettlementStatusBadge(status) {
  const map = {
    AWAITING_BUYER_CONFIRMATION: "bg-amber-100 text-amber-800",
    PENDING_SETTLEMENT: "bg-sky-100 text-sky-800",
    SETTLEMENT_PROCESSING: "bg-indigo-100 text-indigo-800",
    SETTLED: "bg-emerald-100 text-emerald-700",
    SETTLEMENT_FAILED: "bg-rose-100 text-rose-700",
    DISPUTED: "bg-rose-100 text-rose-700",
    REVERSED: "bg-slate-200 text-slate-600",
  };
  const label = _MP_SETTLEMENT_STATUS_LABELS[status] || String(status || "—").replace(/_/g, " ");
  return `<span class="px-2 py-0.5 rounded-full text-[10px] font-black ${map[status] || "bg-slate-100 text-slate-600"}">${escapeHTML(label)}</span>`;
}

function _mpDisputeStatusBadge(status) {
  const map = {
    OPEN: "bg-rose-100 text-rose-700",
    UNDER_REVIEW: "bg-amber-100 text-amber-800",
    RESOLVED: "bg-emerald-100 text-emerald-700",
    REJECTED: "bg-slate-200 text-slate-600",
    CANCELLED: "bg-slate-200 text-slate-600",
  };
  const label = _MP_DISPUTE_STATUS_LABELS[status] || String(status || "—").replace(/_/g, " ");
  return `<span class="px-2 py-0.5 rounded-full text-[10px] font-black ${map[status] || "bg-slate-100 text-slate-600"}">${escapeHTML(label)}</span>`;
}

// ----------------------------------------------------- Seller: orders (spec §13)
async function loadSellerOrders() {
  const list = document.getElementById("mp-seller-orders-list");
  if (!list) return;
  const filterEl = document.getElementById("mp-seller-orders-filter");
  const status = filterEl ? filterEl.value : "";
  list.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading orders…</p>`;
  try {
    const qs = status ? `?status=${encodeURIComponent(status)}` : "";
    const res = await fetch(`${API_BASE_URL}/marketplace/seller/orders${qs}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpRenderSellerOrders(data);
  } catch (err) {
    console.error("Seller orders load failed:", err);
    list.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load your orders.</p>`;
  }
}
window.loadSellerOrders = loadSellerOrders;

function _mpRenderSellerOrders(data) {
  const summary = document.getElementById("mp-seller-orders-summary");
  const list = document.getElementById("mp-seller-orders-list");
  const stats = data.stats || {};
  const orders = data.orders || [];
  if (summary) {
    const card = (label, value, cls) =>
      `<div class="rounded-2xl border border-slate-200 p-3"><p class="text-[10px] font-black uppercase tracking-wider text-slate-400">${label}</p><p class="text-lg font-black ${cls || "text-wmcNavy-950"}">${value}</p></div>`;
    summary.innerHTML =
      card("Orders received", orders.length) +
      card("Awaiting delivery", Number(stats.orders_awaiting_delivery || 0), "text-blue-700") +
      card("Completed sales", Number(stats.completed_sales || 0), "text-emerald-600") +
      card("Pending settlements", Number(stats.pending_settlements || 0), "text-amber-600");
  }
  if (!list) return;
  if (!orders.length) {
    list.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">You have no orders for your store yet.</p>`;
    return;
  }
  list.innerHTML = orders.map(_mpSellerOrderCard).join("");
}

function _mpSellerOrderCard(o) {
  const st = o.order_status;
  const canAccept = ["APPROVED", "PROCESSING"].includes(st);
  const canReject = ["APPROVED", "PROCESSING", "AWAITING_DELIVERY"].includes(st);
  const canDeliver = !["CANCELLED", "COMPLETED"].includes(st);
  const actions = [`<button type="button" onclick="openOrderDetail(${o.id})" class="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-[11px] transition">View</button>`];
  if (canAccept) {
    actions.push(`<button type="button" onclick="mpSellerAccept(${o.id})" class="px-3 py-1.5 rounded-xl bg-emerald-600 text-white hover:bg-emerald-500 font-bold text-[11px] transition">Accept</button>`);
    actions.push(`<button type="button" onclick="mpSellerAvailability(${o.id})" class="px-3 py-1.5 rounded-xl bg-indigo-50 text-indigo-700 hover:bg-indigo-100 font-bold text-[11px] transition">Confirm availability</button>`);
  }
  if (canDeliver) {
    actions.push(`<button type="button" onclick="openMpDeliveryModal(${o.id})" class="px-3 py-1.5 rounded-xl bg-indigo-600 text-white hover:bg-indigo-500 font-bold text-[11px] transition">Delivery</button>`);
  }
  if (canReject) {
    actions.push(`<button type="button" onclick="mpSellerReject(${o.id})" class="px-3 py-1.5 rounded-xl bg-rose-50 text-rose-700 hover:bg-rose-100 font-bold text-[11px] transition">Reject</button>`);
  }
  return `
    <div class="rounded-2xl border border-slate-200 p-4">
      <div class="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div class="min-w-0">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="font-mono text-[11px] font-bold text-slate-500">${escapeHTML(o.order_reference || "—")}</span>
            ${_mpOrderStatusBadge(st)}
            ${_mpDeliveryStatusBadge(o.delivery_status)}
          </div>
          <p class="font-black text-sm text-wmcNavy-950 mt-1 truncate">${escapeHTML(o.product_title || "Marketplace item")}${o.quantity > 1 ? ` <span class="text-slate-400 font-normal">× ${o.quantity}</span>` : ""}</p>
          <p class="text-[11px] text-slate-500">👤 ${escapeHTML(o.buyer_name || "Buyer")}</p>
          <p class="text-[10px] text-slate-400 mt-0.5">${o.created_at ? new Date(o.created_at).toLocaleString() : ""}</p>
        </div>
        <div class="sm:text-right shrink-0">
          <p class="text-lg font-black text-wmcNavy-950">${formatNaira(o.total_amount)}</p>
        </div>
      </div>
      <div class="flex flex-wrap gap-2 mt-3">${actions.join("")}</div>
    </div>`;
}

async function _mpSellerOrderAction(orderId, path, body, successMsg, confirmMsg) {
  if (confirmMsg && !confirm(confirmMsg)) return;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/orders/${orderId}/${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Could not update the order."), "error", 4000);
      return;
    }
    showToast(data.message || successMsg, "success", 3500);
    loadSellerOrders();
  } catch (err) {
    console.error("Seller order action failed:", err);
    showToast("Network error while updating the order.", "error", 3000);
  }
}

function mpSellerAccept(orderId) {
  return _mpSellerOrderAction(orderId, "seller/accept", {}, "Order accepted.", "Accept this order and begin fulfilment?");
}
window.mpSellerAccept = mpSellerAccept;

function mpSellerReject(orderId) {
  const reason = prompt("Reason for rejecting this order (required):");
  if (reason === null) return;
  if (!reason.trim()) {
    showToast("A reason is required to reject an order.", "warning", 3000);
    return;
  }
  return _mpSellerOrderAction(orderId, "seller/reject", { reason: reason.trim() }, "Order rejected.");
}
window.mpSellerReject = mpSellerReject;

function mpSellerAvailability(orderId) {
  const note = prompt("Confirm product availability (optional note):") || "";
  return _mpSellerOrderAction(orderId, "seller/availability", { reason: note.trim() }, "Availability confirmed.");
}
window.mpSellerAvailability = mpSellerAvailability;

// ----------------------------------------------------- Seller: delivery modal
function openMpDeliveryModal(orderId) {
  const modal = document.getElementById("modal-mp-delivery");
  const refEl = document.getElementById("mp-delivery-order-ref");
  const statusEl = document.getElementById("mp-delivery-status");
  const carrier = document.getElementById("mp-delivery-carrier");
  const tracking = document.getElementById("mp-delivery-tracking");
  const address = document.getElementById("mp-delivery-address");
  const note = document.getElementById("mp-delivery-note");
  const file = document.getElementById("mp-delivery-file");
  if (!modal) return;
  _mpDeliveryContext = { orderId };
  if (refEl) refEl.textContent = `Order #${orderId}`;
  if (statusEl) statusEl.value = "PREPARING";
  if (carrier) carrier.value = "";
  if (tracking) tracking.value = "";
  if (address) address.value = "";
  if (note) note.value = "";
  if (file) file.value = "";
  modal.classList.remove("hidden");
  // Prefill from any existing delivery record.
  fetch(`${API_BASE_URL}/marketplace/orders/${orderId}/delivery`)
    .then((r) => (r.ok ? r.json() : {}))
    .then((d) => {
      const dl = d.delivery;
      if (!dl) return;
      if (statusEl && dl.status) statusEl.value = ["PREPARING", "SHIPPED", "DELIVERED"].includes(dl.status) ? dl.status : "PREPARING";
      if (carrier) carrier.value = dl.carrier || "";
      if (tracking) tracking.value = dl.tracking_number || "";
      if (address) address.value = dl.delivery_address || "";
      if (note) note.value = dl.delivery_note || "";
    })
    .catch(() => {});
}
window.openMpDeliveryModal = openMpDeliveryModal;

function closeMpDeliveryModal() {
  const modal = document.getElementById("modal-mp-delivery");
  if (modal) modal.classList.add("hidden");
  _mpDeliveryContext = null;
}
window.closeMpDeliveryModal = closeMpDeliveryModal;

async function submitMpDelivery() {
  if (!_mpDeliveryContext) return;
  const orderId = _mpDeliveryContext.orderId;
  const btn = document.getElementById("mp-delivery-submit");
  const status = (document.getElementById("mp-delivery-status") || {}).value || "PREPARING";
  const payload = {
    status,
    carrier: (document.getElementById("mp-delivery-carrier") || {}).value || null,
    tracking_number: (document.getElementById("mp-delivery-tracking") || {}).value || null,
    delivery_address: (document.getElementById("mp-delivery-address") || {}).value || null,
    delivery_note: (document.getElementById("mp-delivery-note") || {}).value || null,
  };
  if (btn) { btn.disabled = true; btn.textContent = "Saving…"; }
  try {
    const fileInput = document.getElementById("mp-delivery-file");
    const evidence = await _mpUploadEvidence(fileInput, "MARKETPLACE_DELIVERY_EVIDENCE");
    if (evidence.length) payload.evidence_urls = evidence;

    const res = await fetch(`${API_BASE_URL}/marketplace/orders/${orderId}/delivery`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Could not update the delivery."), "error", 4500);
      return;
    }
    showToast(data.message || "Delivery updated.", "success", 3500);
    closeMpDeliveryModal();
    loadSellerOrders();
  } catch (err) {
    console.error("Delivery update failed:", err);
    showToast("Network error while updating the delivery.", "error", 3000);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Save delivery"; }
  }
}
window.submitMpDelivery = submitMpDelivery;

async function _mpUploadEvidence(fileInput, documentType) {
  if (!fileInput || !fileInput.files || !fileInput.files[0]) return [];
  const formData = new FormData();
  formData.append("file", fileInput.files[0]);
  formData.append("document_type", documentType);
  if (currentUser && currentUser.id) formData.append("member_id", currentUser.id);
  const upRes = await fetch(`${API_BASE_URL}/upload`, { method: "POST", body: formData });
  if (!upRes.ok) throw new Error("Evidence upload failed");
  const upData = await upRes.json();
  return upData.file_url ? [upData.file_url] : [];
}

// ----------------------------------------------------- Buyer: receipt & dispute
async function mpConfirmReceipt(orderId) {
  const comments = prompt("Confirm receipt of this order. Add an optional note (leave blank to skip):");
  if (comments === null) return;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/orders/${orderId}/confirm-delivery`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ comments: comments.trim() || null }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Could not confirm receipt."), "error", 4500);
      return;
    }
    showToast(data.message || "Receipt confirmed.", "success", 4000);
    closeMpOrderModal();
    loadMyPurchases();
  } catch (err) {
    console.error("Confirm receipt failed:", err);
    showToast("Network error while confirming receipt.", "error", 3000);
  }
}
window.mpConfirmReceipt = mpConfirmReceipt;

function openMpDisputeModal(orderId, role) {
  const modal = document.getElementById("modal-mp-dispute");
  if (!modal) return;
  _mpDisputeContext = { orderId, role: role || "BUYER" };
  const refEl = document.getElementById("mp-dispute-order-ref");
  const catEl = document.getElementById("mp-dispute-category");
  const descEl = document.getElementById("mp-dispute-description");
  const fileEl = document.getElementById("mp-dispute-file");
  if (refEl) refEl.textContent = `Order #${orderId}`;
  if (catEl) catEl.value = "OTHER";
  if (descEl) descEl.value = "";
  if (fileEl) fileEl.value = "";
  modal.classList.remove("hidden");
}
window.openMpDisputeModal = openMpDisputeModal;

function closeMpDisputeModal() {
  const modal = document.getElementById("modal-mp-dispute");
  if (modal) modal.classList.add("hidden");
  _mpDisputeContext = null;
}
window.closeMpDisputeModal = closeMpDisputeModal;

async function submitMpDispute() {
  if (!_mpDisputeContext) return;
  const orderId = _mpDisputeContext.orderId;
  const btn = document.getElementById("mp-dispute-submit");
  const category = (document.getElementById("mp-dispute-category") || {}).value || "OTHER";
  const description = ((document.getElementById("mp-dispute-description") || {}).value || "").trim();
  if (!description) {
    showToast("Please describe the issue before submitting.", "warning", 3000);
    return;
  }
  if (btn) { btn.disabled = true; btn.textContent = "Submitting…"; }
  try {
    const fileInput = document.getElementById("mp-dispute-file");
    const evidence = await _mpUploadEvidence(fileInput, "MARKETPLACE_DISPUTE_EVIDENCE");
    const res = await fetch(`${API_BASE_URL}/marketplace/orders/${orderId}/dispute`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reason_category: category, description, evidence_urls: evidence }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Could not submit the dispute."), "error", 4500);
      return;
    }
    showToast(data.message || "Dispute submitted for investigation.", "success", 4000);
    closeMpDisputeModal();
    closeMpOrderModal();
    loadMyPurchases();
  } catch (err) {
    console.error("Dispute submit failed:", err);
    showToast("Network error while submitting the dispute.", "error", 3000);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Submit dispute"; }
  }
}
window.submitMpDispute = submitMpDispute;

async function mpAdminConfirmPayment(orderId) {
  if (!confirm("Confirm that the payment/financing for this order is satisfied? The seller will be notified to fulfil it.")) return;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/orders/${orderId}/confirm-payment`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Could not confirm the payment."), "error", 4000);
      return;
    }
    showToast(data.message || "Payment confirmed; seller notified.", "success", 4000);
    closeMpOrderModal();
  } catch (err) {
    console.error("Admin confirm payment failed:", err);
    showToast("Network error while confirming the payment.", "error", 3000);
  }
}
window.mpAdminConfirmPayment = mpAdminConfirmPayment;

// ----------------------------------------------------- Admin: fulfilment views
function _mpAdminParams(filterId) {
  const sel = document.getElementById(filterId);
  const params = new URLSearchParams();
  if (sel && sel.value) params.set("status", sel.value);
  return params.toString();
}

async function loadMarketplaceAdminDeliveries() {
  const el = document.getElementById("mp-admin-deliveries");
  if (!el) return;
  if (!_mpIsAdmin()) { el.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Administrator access required.</p>`; return; }
  el.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading deliveries…</p>`;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/deliveries?${_mpAdminParams("mp-admin-deliveries-filter")}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpRenderAdminDeliveries(data.deliveries || []);
  } catch (err) {
    console.error("Admin deliveries load failed:", err);
    el.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load deliveries.</p>`;
  }
}
window.loadMarketplaceAdminDeliveries = loadMarketplaceAdminDeliveries;

function _mpRenderAdminDeliveries(rows) {
  const el = document.getElementById("mp-admin-deliveries");
  if (!el) return;
  if (!rows.length) { el.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">No deliveries match this filter.</p>`; return; }
  el.innerHTML = rows.map((d) => `
    <div class="rounded-2xl border border-slate-200 p-4">
      <div class="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div class="min-w-0">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="font-mono text-[11px] font-bold text-slate-500">${escapeHTML(d.delivery_reference || "—")}</span>
            ${_mpDeliveryStatusBadge(d.status)}
            ${_mpOrderStatusBadge(d.order_status)}
          </div>
          <p class="text-[11px] text-slate-500 mt-1">🏪 ${escapeHTML(d.store_name || "Member Store")} • Order ${escapeHTML(d.order_reference || "—")}</p>
          ${d.carrier ? `<p class="text-[11px] text-slate-500">Carrier: <strong>${escapeHTML(d.carrier)}</strong>${d.tracking_number ? ` • ${escapeHTML(d.tracking_number)}` : ""}</p>` : ""}
          <p class="text-[10px] text-slate-400 mt-0.5">Updated ${d.created_at ? new Date(d.created_at).toLocaleString() : ""}</p>
        </div>
        <div class="shrink-0">
          <button type="button" onclick="openOrderDetail(${d.order_id})" class="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-[11px] transition">View order</button>
        </div>
      </div>
    </div>`).join("");
}

async function loadMarketplaceAdminSettlements() {
  const el = document.getElementById("mp-admin-settlements");
  if (!el) return;
  if (!_mpIsAdmin()) { el.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Administrator access required.</p>`; return; }
  el.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading settlements…</p>`;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/settlements?${_mpAdminParams("mp-admin-settlements-filter")}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpRenderAdminSettlements(data.settlements || []);
  } catch (err) {
    console.error("Admin settlements load failed:", err);
    el.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load settlements.</p>`;
  }
}
window.loadMarketplaceAdminSettlements = loadMarketplaceAdminSettlements;

function _mpRenderAdminSettlements(rows) {
  const el = document.getElementById("mp-admin-settlements");
  if (!el) return;
  if (!rows.length) { el.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">No settlements match this filter.</p>`; return; }
  el.innerHTML = rows.map((s) => {
    const actions = [];
    if (["PENDING_SETTLEMENT", "SETTLEMENT_FAILED", "SETTLEMENT_PROCESSING"].includes(s.status)) {
      actions.push(`<button type="button" onclick="mpSettleSettlement(${s.id})" class="px-3 py-1.5 rounded-xl bg-emerald-600 text-white hover:bg-emerald-500 font-bold text-[11px] transition">Settle</button>`);
      actions.push(`<button type="button" onclick="mpFailSettlement(${s.id})" class="px-3 py-1.5 rounded-xl bg-amber-50 text-amber-800 hover:bg-amber-100 font-bold text-[11px] transition">Mark failed</button>`);
    }
    if (s.status === "SETTLED") {
      actions.push(`<button type="button" onclick="mpReverseSettlement(${s.id})" class="px-3 py-1.5 rounded-xl bg-rose-50 text-rose-700 hover:bg-rose-100 font-bold text-[11px] transition">Reverse</button>`);
    }
    return `
    <div class="rounded-2xl border border-slate-200 p-4">
      <div class="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div class="min-w-0">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="font-mono text-[11px] font-bold text-slate-500">${escapeHTML(s.settlement_reference || "—")}</span>
            ${_mpSettlementStatusBadge(s.status)}
          </div>
          <p class="text-[11px] text-slate-500 mt-1">🏪 ${escapeHTML(s.store_name || "Member Store")} • Order ${escapeHTML(s.order_reference || "—")}</p>
          <p class="text-[11px] text-slate-500">Gross <strong>${formatNaira(s.gross_amount)}</strong> • Commission (${Number(s.commission_percent || 0)}%) <strong>${formatNaira(s.commission_amount)}</strong> • Net <strong class="text-emerald-700">${formatNaira(s.net_amount)}</strong></p>
          ${s.journal_entry_number ? `<p class="text-[10px] text-emerald-700 mt-0.5">Journal: <span class="font-mono">${escapeHTML(s.journal_entry_number)}</span></p>` : ""}
          ${s.reversal_journal_entry_number ? `<p class="text-[10px] text-rose-700 mt-0.5">Reversal: <span class="font-mono">${escapeHTML(s.reversal_journal_entry_number)}</span></p>` : ""}
          ${s.failure_reason ? `<p class="text-[10px] text-rose-600 mt-0.5">${escapeHTML(s.failure_reason)}</p>` : ""}
          <p class="text-[10px] text-slate-400 mt-0.5">${s.created_at ? new Date(s.created_at).toLocaleString() : ""}</p>
        </div>
        <div class="shrink-0 flex flex-col gap-2 items-stretch">${actions.join("")}</div>
      </div>
    </div>`;
  }).join("");
}

async function _mpSettlementAction(settlementId, action, successMsg, confirmMsg) {
  if (confirmMsg && !confirm(confirmMsg)) return;
  const note = prompt("Optional administrator note (leave blank to skip):") || "";
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/settlements/${settlementId}/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ admin_note: note.trim() || null }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Could not update the settlement."), "error", 4500);
      return;
    }
    showToast(data.message || successMsg, "success", 4000);
    loadMarketplaceAdminSettlements();
  } catch (err) {
    console.error("Settlement action failed:", err);
    showToast("Network error while updating the settlement.", "error", 3000);
  }
}

function mpSettleSettlement(settlementId) {
  return _mpSettlementAction(settlementId, "settle", "Settlement posted to the cooperative ledger.", "Post this settlement to the cooperative ledger and credit the seller now?");
}
window.mpSettleSettlement = mpSettleSettlement;

function mpFailSettlement(settlementId) {
  return _mpSettlementAction(settlementId, "fail", "Settlement marked failed.", "Mark this settlement as failed? No ledger movement will occur.");
}
window.mpFailSettlement = mpFailSettlement;

function mpReverseSettlement(settlementId) {
  return _mpSettlementAction(settlementId, "reverse", "Settlement reversed.", "Reverse this completed settlement? A reversing journal entry will be posted and the seller's ledger debited.");
}
window.mpReverseSettlement = mpReverseSettlement;

async function loadMarketplaceAdminDisputes() {
  const el = document.getElementById("mp-admin-disputes");
  if (!el) return;
  if (!_mpIsAdmin()) { el.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Administrator access required.</p>`; return; }
  el.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading disputes…</p>`;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/disputes?${_mpAdminParams("mp-admin-disputes-filter")}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpRenderAdminDisputes(data.disputes || []);
  } catch (err) {
    console.error("Admin disputes load failed:", err);
    el.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load disputes.</p>`;
  }
}
window.loadMarketplaceAdminDisputes = loadMarketplaceAdminDisputes;

function _mpRenderAdminDisputes(rows) {
  const el = document.getElementById("mp-admin-disputes");
  if (!el) return;
  if (!rows.length) { el.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">No disputes match this filter.</p>`; return; }
  el.innerHTML = rows.map((d) => {
    const closable = ["OPEN", "UNDER_REVIEW"].includes(d.status);
    const actions = [`<button type="button" onclick="openOrderDetail(${d.order_id})" class="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-[11px] transition">View order</button>`];
    if (closable) {
      actions.push(`<button type="button" onclick="mpResolveDispute(${d.id}, 'UNDER_REVIEW')" class="px-3 py-1.5 rounded-xl bg-amber-50 text-amber-800 hover:bg-amber-100 font-bold text-[11px] transition">Under review</button>`);
      actions.push(`<button type="button" onclick="mpResolveDispute(${d.id}, 'RESOLVED')" class="px-3 py-1.5 rounded-xl bg-emerald-600 text-white hover:bg-emerald-500 font-bold text-[11px] transition">Resolve</button>`);
      actions.push(`<button type="button" onclick="mpResolveDispute(${d.id}, 'REJECTED')" class="px-3 py-1.5 rounded-xl bg-rose-50 text-rose-700 hover:bg-rose-100 font-bold text-[11px] transition">Reject</button>`);
    }
    return `
    <div class="rounded-2xl border border-slate-200 p-4">
      <div class="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div class="min-w-0">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="font-mono text-[11px] font-bold text-slate-500">${escapeHTML(d.dispute_reference || "—")}</span>
            ${_mpDisputeStatusBadge(d.status)}
            <span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-slate-100 text-slate-600">${escapeHTML(String(d.raised_by_role || "").toLowerCase() || "—")}</span>
          </div>
          <p class="text-[11px] text-slate-500 mt-1">🏪 ${escapeHTML(d.store_name || "Member Store")} • Order ${escapeHTML(d.order_reference || "—")}</p>
          <p class="text-[11px] text-slate-600">Reason: <strong>${escapeHTML(d.reason_label || _MP_DISPUTE_REASON_LABELS[d.reason_category] || d.reason_category || "—")}</strong></p>
          ${d.description ? `<p class="text-[11px] text-slate-500 mt-0.5">${escapeHTML(d.description)}</p>` : ""}
          ${d.resolution_note ? `<p class="text-[11px] text-emerald-700 mt-0.5">Resolution: ${escapeHTML(d.resolution_note)}</p>` : ""}
          <p class="text-[10px] text-slate-400 mt-0.5">${d.created_at ? new Date(d.created_at).toLocaleString() : ""}</p>
        </div>
        <div class="shrink-0 flex flex-col gap-2 items-stretch">${actions.join("")}</div>
      </div>
    </div>`;
  }).join("");
}

async function mpResolveDispute(disputeId, status) {
  const note = prompt("Resolution note (optional):") || "";
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/disputes/${disputeId}/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status, resolution_note: note.trim() || null }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Could not update the dispute."), "error", 4500);
      return;
    }
    showToast(data.message || "Dispute updated.", "success", 3500);
    loadMarketplaceAdminDisputes();
  } catch (err) {
    console.error("Dispute resolve failed:", err);
    showToast("Network error while updating the dispute.", "error", 3000);
  }
}
window.mpResolveDispute = mpResolveDispute;

// =============================================================================
// CO-CARE MARKETPLACE — STAGE 7 (EXTERNAL MARKET / SUREGIFT VOUCHERS)
// Members submit external voucher purchase requests; the cooperative reviews,
// approves and confirms payment; ONLY THEN is a SureGift voucher requested.
// Until real SureGift credentials exist the adapter reports NOT_CONFIGURED and
// NO voucher is ever fabricated (spec §17–§21, §30.14).
// =============================================================================
let _mpExtActiveTab = "info";
let _mpExtConfig = null;

const _MP_EXT_STATUS_LABELS = {
  REQUEST_SUBMITTED: "Request Submitted",
  UNDER_REVIEW: "Under Review",
  APPROVED: "Approved",
  REJECTED: "Rejected",
  AWAITING_PAYMENT: "Awaiting Payment",
  PROCESSING_WITH_SUREGIFT: "Processing with SureGift",
  VOUCHER_GENERATED: "Voucher Generated",
  VOUCHER_DELIVERED: "Voucher Delivered",
  FAILED: "Failed",
  CANCELLED: "Cancelled",
  REFUNDED: "Refunded",
};

const _MP_EXT_CANCELLABLE = ["REQUEST_SUBMITTED", "UNDER_REVIEW", "APPROVED", "AWAITING_PAYMENT"];

function _mpExtStatusLabel(s) { return _MP_EXT_STATUS_LABELS[s] || s || "—"; }

function _mpExtStatusBadge(status) {
  const map = {
    REQUEST_SUBMITTED: "bg-sky-100 text-sky-800",
    UNDER_REVIEW: "bg-amber-100 text-amber-800",
    APPROVED: "bg-indigo-100 text-indigo-700",
    AWAITING_PAYMENT: "bg-orange-100 text-orange-800",
    PROCESSING_WITH_SUREGIFT: "bg-amber-100 text-amber-800",
    VOUCHER_GENERATED: "bg-emerald-100 text-emerald-700",
    VOUCHER_DELIVERED: "bg-emerald-100 text-emerald-800",
    REJECTED: "bg-rose-100 text-rose-700",
    FAILED: "bg-rose-100 text-rose-700",
    CANCELLED: "bg-slate-200 text-slate-600",
    REFUNDED: "bg-slate-200 text-slate-700",
  };
  const cls = map[status] || "bg-slate-100 text-slate-600";
  return `<span class="px-2 py-0.5 rounded-full text-[10px] font-black ${cls}">${escapeHTML(_mpExtStatusLabel(status))}</span>`;
}

function _mpExtPaymentBadge(ps) {
  const map = { PENDING: "bg-amber-100 text-amber-800", PAID: "bg-emerald-100 text-emerald-700", FAILED: "bg-rose-100 text-rose-700", REFUNDED: "bg-slate-200 text-slate-700" };
  const cls = map[ps] || "bg-slate-100 text-slate-600";
  return `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold ${cls}">Payment: ${escapeHTML(ps || "—")}</span>`;
}

function _mpExtMoney(amount, currency) {
  const num = parseFloat(amount) || 0;
  const cur = String(currency || "NGN").toUpperCase();
  if (cur === "NGN") return formatNaira(num);
  return `${cur} ${num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function switchExternalTab(tab) {
  const allowed = ["info", "new", "mine"];
  if (_mpIsAdmin()) allowed.push("admin");
  _mpExtActiveTab = allowed.includes(tab) ? tab : "info";
  const activeCls = "mp-ext-tab-btn px-3.5 py-2 rounded-xl text-xs font-bold transition bg-indigo-600 text-white shadow-sm";
  const idleCls = "mp-ext-tab-btn px-3.5 py-2 rounded-xl text-xs font-bold transition bg-white text-slate-600 border border-slate-200 hover:border-indigo-300 hover:text-indigo-700";
  allowed.forEach((k) => {
    const btn = document.getElementById(`mp-ext-tab-btn-${k}`);
    if (btn) btn.className = k === _mpExtActiveTab ? activeCls : idleCls;
    const panel = document.getElementById(`mp-ext-tab-${k}`);
    if (panel) panel.classList.toggle("hidden", k !== _mpExtActiveTab);
  });
  const adminBtn = document.getElementById("mp-ext-tab-btn-admin");
  if (adminBtn && !_mpIsAdmin()) adminBtn.className = "hidden";
  if (_mpExtActiveTab === "mine") loadMyExternalRequests();
  else if (_mpExtActiveTab === "admin") loadExternalAdminRequests();
}
window.switchExternalTab = switchExternalTab;

function _mpExtRenderConfigBanner(cfg, fallback) {
  const el = document.getElementById("mp-ext-config-banner");
  if (!el) return;
  const c = cfg || {};
  if (c.configured && c.live_transport_enabled) {
    el.innerHTML = `<div class="rounded-2xl border border-emerald-300/60 bg-emerald-50/70 p-4">
      <p class="text-xs font-bold text-emerald-800">✅ SureGift integration active (${escapeHTML(c.environment || "live")})</p>
      <p class="text-xs text-emerald-700 mt-1">External voucher requests will be fulfilled through the SureGift service.</p>
    </div>`;
    return;
  }
  const missing = Array.isArray(c.missing_configuration) && c.missing_configuration.length
    ? `<p class="text-[11px] text-amber-700 mt-1">Missing configuration: <span class="font-bold">${escapeHTML(c.missing_configuration.join(", "))}</span></p>` : "";
  el.innerHTML = `<div class="rounded-2xl border border-amber-300/60 bg-amber-50/70 p-4">
    <p class="text-xs font-bold text-amber-800">⏳ SureGift fulfilment not yet enabled</p>
    <p class="text-xs text-amber-700 mt-1">${escapeHTML(fallback || "You can still submit an external purchase request for cooperative review. No voucher can be generated until the official SureGift API documentation and credentials are supplied and the integration is verified.")}</p>
    ${missing}
  </div>`;
}

async function loadExternalMarket() {
  switchExternalTab(_mpExtActiveTab);
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/external/config`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpExtConfig = data.suregift || null;
    _mpExtRenderConfigBanner(_mpExtConfig);
  } catch (err) {
    console.error("External config load failed:", err);
    _mpExtConfig = null;
    _mpExtRenderConfigBanner(null);
  }
}
window.loadExternalMarket = loadExternalMarket;

async function submitExternalRequest() {
  const errEl = document.getElementById("mp-ext-form-error");
  const showErr = (m) => { if (errEl) { errEl.textContent = m; errEl.classList.remove("hidden"); } };
  if (errEl) errEl.classList.add("hidden");
  const amount = parseFloat((document.getElementById("mp-ext-amount") || {}).value);
  const description = ((document.getElementById("mp-ext-description") || {}).value || "").trim();
  if (!amount || amount <= 0) { showErr("Enter a positive amount."); return; }
  if (description.length < 3) { showErr("Please describe the voucher/gift-card you need (minimum 3 characters)."); return; }
  const payload = {
    requested_amount: amount,
    currency: ((document.getElementById("mp-ext-currency") || {}).value || "NGN"),
    preferred_product: ((document.getElementById("mp-ext-product") || {}).value || "").trim() || null,
    preferred_merchant: ((document.getElementById("mp-ext-merchant") || {}).value || "").trim() || null,
    product_description: description,
    quantity: parseInt((document.getElementById("mp-ext-quantity") || {}).value, 10) || 1,
    purpose: ((document.getElementById("mp-ext-purpose") || {}).value || "").trim() || null,
    additional_info: ((document.getElementById("mp-ext-additional") || {}).value || "").trim() || null,
  };
  const btn = document.getElementById("mp-ext-submit");
  if (btn) { btn.disabled = true; btn.textContent = "Submitting…"; }
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/external/requests`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { showErr(formatApiErrorMessage(data.detail, "Could not submit the request.")); return; }
    showToast(data.message || "External purchase request submitted.", "success", 4000);
    ["mp-ext-amount", "mp-ext-product", "mp-ext-merchant", "mp-ext-purpose", "mp-ext-description", "mp-ext-additional"].forEach((id) => {
      const f = document.getElementById(id);
      if (f) f.value = "";
    });
    const q = document.getElementById("mp-ext-quantity"); if (q) q.value = "1";
    switchExternalTab("mine");
  } catch (err) {
    console.error("External request submit failed:", err);
    showErr("Network error while submitting the request.");
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Submit Request"; }
  }
}
window.submitExternalRequest = submitExternalRequest;

async function loadMyExternalRequests() {
  const list = document.getElementById("mp-ext-mine-list");
  if (!list) return;
  list.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading your external requests…</p>`;
  const sel = document.getElementById("mp-ext-my-filter");
  const params = new URLSearchParams();
  if (sel && sel.value) params.set("status", sel.value);
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/external/requests?${params.toString()}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    _mpExtRenderMine(data.requests || []);
  } catch (err) {
    console.error("My external requests load failed:", err);
    list.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load your external requests.</p>`;
  }
}
window.loadMyExternalRequests = loadMyExternalRequests;

function _mpExtRenderMine(rows) {
  const list = document.getElementById("mp-ext-mine-list");
  if (!list) return;
  if (!rows.length) {
    list.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">You have no external purchase requests yet.</p>`;
    return;
  }
  list.innerHTML = rows.map((r) => _mpExtRequestCard(r, false)).join("");
}

function _mpExtRequestCard(r, isAdmin) {
  const canCancel = !isAdmin && _MP_EXT_CANCELLABLE.includes(r.status);
  const money = _mpExtMoney(r.requested_amount, r.currency);
  const payable = r.payable_amount > 0 ? _mpExtMoney(r.payable_amount, r.currency) : null;
  const v = r.voucher || null;
  const meta = [];
  if (r.approved_amount > 0) meta.push(`Approved: <strong>${_mpExtMoney(r.approved_amount, r.currency)}</strong>`);
  if (r.commission_amount > 0) meta.push(`Commission (${parseFloat(r.commission_percent) || 0}%): <strong>${_mpExtMoney(r.commission_amount, r.currency)}</strong>`);
  if (payable) meta.push(`Payable: <strong>${payable}</strong>`);
  let voucherBlock = "";
  if (v && (v.status === "GENERATED" || v.status === "DELIVERED")) {
    voucherBlock = `<div class="mt-3 rounded-xl border border-emerald-200 bg-emerald-50/70 p-3">
      <p class="text-[10px] font-black uppercase tracking-wider text-emerald-700">Voucher</p>
      <div class="grid grid-cols-2 gap-2 mt-1">
        <div><span class="text-[10px] text-slate-500 block">Code</span><span class="font-mono text-xs font-bold text-wmcNavy-950 break-all">${escapeHTML(v.voucher_code || "—")}</span></div>
        <div><span class="text-[10px] text-slate-500 block">PIN</span><span class="font-mono text-xs font-bold text-wmcNavy-950 break-all">${escapeHTML(v.voucher_pin || "—")}</span></div>
        ${v.voucher_serial ? `<div><span class="text-[10px] text-slate-500 block">Serial</span><span class="font-mono text-xs text-wmcNavy-950">${escapeHTML(v.voucher_serial)}</span></div>` : ""}
        <div><span class="text-[10px] text-slate-500 block">Status</span><span class="text-xs font-bold text-wmcNavy-950">${escapeHTML(v.status)}</span></div>
      </div>
      ${v.redemption_instructions ? `<p class="text-[11px] text-slate-600 mt-2">${escapeHTML(v.redemption_instructions)}</p>` : ""}
    </div>`;
  }
  const adminActions = isAdmin ? _mpExtAdminActions(r) : "";
  return `
    <div class="rounded-2xl border border-slate-200 p-4 hover:border-indigo-300 transition">
      <div class="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div class="min-w-0">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="font-mono text-[11px] font-bold text-slate-500">${escapeHTML(r.request_reference || "—")}</span>
            ${_mpExtStatusBadge(r.status)}
            ${_mpExtPaymentBadge(r.payment_status)}
          </div>
          <p class="font-black text-sm text-wmcNavy-950 mt-1 truncate">${escapeHTML(r.preferred_product || r.product_description || "External voucher")}${r.quantity > 1 ? ` <span class="text-slate-400 font-normal">× ${r.quantity}</span>` : ""}</p>
          ${isAdmin ? `<p class="text-[11px] text-slate-500">👤 ${escapeHTML(r.member_name || "Member")}${r.member_code ? ` (${escapeHTML(r.member_code)})` : ""}</p>` : ""}
          <p class="text-[11px] text-slate-500">${escapeHTML(r.purpose || r.product_description || "")}</p>
          <p class="text-[10px] text-slate-400 mt-0.5">${r.created_at ? new Date(r.created_at).toLocaleString() : ""}</p>
          ${r.decision_note ? `<p class="text-[10px] text-slate-500 mt-1">Note: ${escapeHTML(r.decision_note)}</p>` : ""}
          ${r.failure_reason ? `<p class="text-[10px] text-rose-600 mt-1">Failure: ${escapeHTML(r.failure_reason)}</p>` : ""}
          ${r.cancellation_reason ? `<p class="text-[10px] text-rose-600 mt-1">Cancellation: ${escapeHTML(r.cancellation_reason)}</p>` : ""}
          ${voucherBlock}
        </div>
        <div class="sm:text-right shrink-0">
          <p class="text-lg font-black text-wmcNavy-950">${money}</p>
          ${meta.map((m) => `<p class="text-[11px] text-slate-500">${m}</p>`).join("")}
          <div class="flex sm:justify-end flex-wrap gap-2 mt-2">
            ${canCancel ? `<button type="button" onclick="cancelExternalRequest(${r.id})" class="px-3 py-1.5 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold text-[11px] transition">Cancel</button>` : ""}
            ${adminActions}
          </div>
        </div>
      </div>
    </div>`;
}

function _mpExtAdminActions(r) {
  const btns = [];
  const btn = (action, label, cls) => `<button type="button" onclick="mpExternalAction(${r.id}, '${action}')" class="px-2.5 py-1.5 rounded-lg text-[10px] font-black ${cls}">${label}</button>`;
  if (r.status === "REQUEST_SUBMITTED") btns.push(btn("review", "Review", "bg-sky-100 text-sky-800 hover:bg-sky-200"));
  if (["REQUEST_SUBMITTED", "UNDER_REVIEW", "APPROVED", "AWAITING_PAYMENT"].includes(r.status)) {
    btns.push(btn("approve", "Approve", "bg-emerald-100 text-emerald-700 hover:bg-emerald-200"));
    btns.push(btn("reject", "Reject", "bg-rose-100 text-rose-700 hover:bg-rose-200"));
  }
  if (["AWAITING_PAYMENT", "APPROVED", "PROCESSING_WITH_SUREGIFT"].includes(r.status) && r.payment_status !== "PAID") {
    btns.push(btn("confirm-payment", "Confirm Payment", "bg-indigo-100 text-indigo-700 hover:bg-indigo-200"));
  }
  if (r.payment_status === "PAID" && !["VOUCHER_GENERATED", "VOUCHER_DELIVERED"].includes(r.status)) {
    btns.push(btn("generate-voucher", "Generate Voucher", "bg-emerald-100 text-emerald-700 hover:bg-emerald-200"));
  }
  if (["GENERATED", "DELIVERED"].includes((r.voucher || {}).status) && r.status !== "VOUCHER_DELIVERED") {
    btns.push(btn("deliver-voucher", "Deliver", "bg-emerald-100 text-emerald-700 hover:bg-emerald-200"));
  }
  if (["PROCESSING_WITH_SUREGIFT", "VOUCHER_GENERATED", "VOUCHER_DELIVERED"].includes(r.status)) {
    btns.push(btn("reconcile", "Reconcile", "bg-slate-100 text-slate-700 hover:bg-slate-200"));
  }
  if (!["VOUCHER_DELIVERED", "REJECTED", "CANCELLED", "REFUNDED"].includes(r.status)) {
    btns.push(btn("fail", "Fail", "bg-amber-100 text-amber-800 hover:bg-amber-200"));
  }
  if (r.payment_status === "PAID" && !["REFUNDED", "CANCELLED"].includes(r.status)) {
    btns.push(btn("refund", "Refund", "bg-slate-200 text-slate-700 hover:bg-slate-300"));
  }
  return btns.join("");
}

async function loadExternalAdminRequests() {
  const list = document.getElementById("mp-ext-admin-list");
  if (!list) return;
  if (!_mpIsAdmin()) { list.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Administrator access required.</p>`; return; }
  list.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading external requests…</p>`;
  const sel = document.getElementById("mp-ext-admin-filter");
  const params = new URLSearchParams();
  if (sel && sel.value) params.set("status", sel.value);
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/external/requests?${params.toString()}`);
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    if (data.suregift) { _mpExtConfig = data.suregift; _mpExtRenderConfigBanner(data.suregift); }
    _mpExtRenderAdmin(data.requests || []);
  } catch (err) {
    console.error("Admin external requests load failed:", err);
    list.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load external requests.</p>`;
  }
}
window.loadExternalAdminRequests = loadExternalAdminRequests;

function _mpExtRenderAdmin(rows) {
  const list = document.getElementById("mp-ext-admin-list");
  if (!list) return;
  if (!rows.length) { list.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">No external requests match this filter.</p>`; return; }
  list.innerHTML = rows.map((r) => _mpExtRequestCard(r, true)).join("");
}

async function cancelExternalRequest(requestId) {
  if (!confirm("Cancel this external purchase request?")) return;
  const reason = prompt("Reason for cancelling (optional):") || "Cancelled by member.";
  await _mpExtCall(`${API_BASE_URL}/marketplace/external/requests/${requestId}/cancel`, { reason }, "Request cancelled.", loadMyExternalRequests);
}
window.cancelExternalRequest = cancelExternalRequest;

async function mpExternalAction(requestId, action) {
  const endpoints = {
    review: "review", approve: "approve", reject: "reject", "confirm-payment": "confirm-payment",
    "generate-voucher": "generate-voucher", "deliver-voucher": "deliver-voucher",
    reconcile: "reconcile", fail: "fail", refund: "refund",
  };
  const labels = {
    review: "Move this request to review?", approve: "Approve this external request?",
    reject: "Reject this external request?", "confirm-payment": "Confirm the member's payment?",
    "generate-voucher": "Request the voucher from SureGift now?",
    "deliver-voucher": "Mark this voucher as delivered to the member?",
    reconcile: "Reconcile this request against SureGift?", fail: "Mark this request as failed?",
    refund: "Record a refund for this request?",
  };
  const ep = endpoints[action];
  if (!ep) return;
  if (!confirm(labels[action] || `${action} this request?`)) return;

  const body = {};
  if (action === "approve") {
    const a = prompt("Approved amount (leave blank to use the requested amount):", "");
    if (a && a.trim()) body.approved_amount = parseFloat(a);
    if (body.approved_amount !== undefined && (!body.approved_amount || body.approved_amount <= 0)) {
      showToast("The approved amount must be a positive number.", "warning", 3500); return;
    }
    const n = prompt("Approval note (optional):", "");
    if (n && n.trim()) body.note = n.trim();
  } else if (action === "reject") {
    const n = prompt("Reason for rejection:", "Rejected by cooperative.");
    if (n === null) return;
    body.note = n || "Rejected by cooperative.";
  } else if (action === "fail") {
    const n = prompt("Reason for failure:", "Marked failed by administrator.");
    if (n === null) return;
    body.note = n || "Marked failed by administrator.";
  } else if (action === "refund") {
    const n = prompt("Refund note (optional):", "");
    if (n && n.trim()) body.note = n.trim();
  } else if (action === "review" || action === "confirm-payment" || action === "deliver-voucher") {
    const n = prompt("Optional note (leave blank to skip):", "");
    if (n && n.trim()) body.note = n.trim();
  }

  await _mpExtCall(
    `${API_BASE_URL}/marketplace/admin/external/requests/${requestId}/${ep}`,
    body,
    null,
    () => { loadExternalAdminRequests(); },
    action,
  );
}
window.mpExternalAction = mpExternalAction;

async function _mpExtCall(url, body, successMsg, reload, action) {
  try {
    const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showToast(formatApiErrorMessage(data.detail, "Action failed."), "error", 5000);
      return;
    }
    // Voucher generation / reconciliation may legitimately return a non-SUCCESS
    // provider status (e.g. NOT_CONFIGURED) — surface it honestly, never fake success.
    if (action === "generate-voucher") {
      if (data.voucher_generated) {
        showToast(data.message || "Voucher generated.", "success", 4500);
      } else {
        showToast(data.message || "SureGift did not confirm a voucher; the request remains pending.", "warning", 6000);
        if (data.config) { _mpExtConfig = data.config; _mpExtRenderConfigBanner(data.config); }
      }
    } else if (action === "reconcile") {
      showToast(data.message || "Reconciliation completed.", data.reconciled ? "success" : "warning", 5000);
    } else {
      showToast((data && data.message) || successMsg || "Done.", "success", 3500);
    }
    if (typeof reload === "function") reload();
  } catch (err) {
    console.error("External market action failed:", err);
    showToast("Network error while performing the action.", "error", 3000);
  }
}

// ============================================================================
// STAGE 8 — ADMINISTRATION, ANALYTICS/REPORTS & RECONCILIATION (spec §16/§29)
// Listing moderation, category management, analytics reports and financial
// reconciliation. Every endpoint is admin-gated server-side; report reads are
// read-only and never mutate data.
// ============================================================================

const _MP_LISTING_STATUS_LABELS = {
  DRAFT: "Draft",
  PENDING_APPROVAL: "Pending Approval",
  PUBLISHED: "Published",
  UNPUBLISHED: "Unpublished",
  ARCHIVED: "Archived",
};

function _mpListingStatusBadge(status) {
  const map = {
    DRAFT: "bg-slate-100 text-slate-600",
    PENDING_APPROVAL: "bg-amber-100 text-amber-800",
    PUBLISHED: "bg-emerald-100 text-emerald-700",
    UNPUBLISHED: "bg-rose-100 text-rose-700",
    ARCHIVED: "bg-slate-200 text-slate-600",
  };
  const cls = map[status] || "bg-slate-100 text-slate-600";
  return `<span class="px-2 py-0.5 rounded-full text-[10px] font-black ${cls}">${escapeHTML(_MP_LISTING_STATUS_LABELS[status] || status || "—")}</span>`;
}

async function _mpFetchJson(path) {
  const res = await fetch(`${API_BASE_URL}${path}`);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(formatApiErrorMessage(data.detail, "Request failed."));
  return data;
}

// ---- Listing moderation (spec §16) -----------------------------------------

async function loadMarketplaceAdminListings() {
  const list = document.getElementById("mp-admin-listings");
  if (!list || !_mpIsAdmin()) return;
  list.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading listings…</p>`;
  const params = new URLSearchParams();
  const q = ((document.getElementById("mp-admin-listings-q") || {}).value || "").trim();
  const status = (document.getElementById("mp-admin-listings-filter") || {}).value || "";
  if (q) params.set("q", q);
  if (status) params.set("status", status);
  try {
    const data = await _mpFetchJson(`/marketplace/admin/listings?${params.toString()}`);
    _mpRenderAdminListings(data.listings || []);
    loadMarketplaceAdminCategories();
  } catch (err) {
    console.error("Admin listings load failed:", err);
    list.innerHTML = `<p class="text-xs text-rose-500 py-6 text-center">Could not load listings.</p>`;
  }
}
window.loadMarketplaceAdminListings = loadMarketplaceAdminListings;

function _mpRenderAdminListings(listings) {
  const el = document.getElementById("mp-admin-listings");
  if (!el) return;
  if (!listings || listings.length === 0) {
    el.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">No listings match the current filters.</p>`;
    return;
  }
  el.innerHTML = listings.map((l) => {
    const img = Array.isArray(l.images) && l.images[0]
      ? `<img src="${escapeHTML(l.images[0])}" class="w-14 h-14 rounded-xl object-cover border border-slate-200" alt="">`
      : `<div class="w-14 h-14 rounded-xl bg-slate-100 flex items-center justify-center text-xl">📦</div>`;
    const canApprove = l.listing_status !== "PUBLISHED";
    const canReject = l.listing_status === "PENDING_APPROVAL" || l.listing_status === "PUBLISHED";
    const canRemove = l.listing_status !== "ARCHIVED";
    return `
      <div class="flex flex-col sm:flex-row sm:items-center gap-3 p-3 rounded-2xl border border-slate-200 bg-white">
        ${img}
        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-2 flex-wrap">
            <h4 class="text-xs font-bold text-wmcNavy-950 truncate">${escapeHTML(l.title || "Untitled listing")}</h4>
            ${_mpListingStatusBadge(l.listing_status)}
          </div>
          <p class="text-[10px] text-slate-400 truncate mt-0.5">🏪 ${escapeHTML(l.store_name || "—")} · ${escapeHTML(l.category_name || "Uncategorised")} · Stock ${l.stock_quantity ?? 0}</p>
          <p class="text-xs font-black text-wmcNavy-950 mt-1">${formatNaira(l.price)}</p>
        </div>
        <div class="flex items-center gap-2 flex-wrap">
          ${canApprove ? `<button type="button" onclick="mpApproveListing(${l.id})" class="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-[11px] font-black hover:bg-emerald-500 transition">Approve</button>` : ""}
          ${canReject ? `<button type="button" onclick="mpRejectListing(${l.id})" class="px-3 py-1.5 rounded-lg bg-amber-500 text-white text-[11px] font-black hover:bg-amber-400 transition">Reject</button>` : ""}
          ${canRemove ? `<button type="button" onclick="mpRemoveListing(${l.id})" class="px-3 py-1.5 rounded-lg bg-rose-600 text-white text-[11px] font-black hover:bg-rose-500 transition">Remove</button>` : ""}
        </div>
      </div>`;
  }).join("");
}

async function _mpModerateListing(productId, action) {
  const labels = { approve: "approve", reject: "reject", remove: "remove" };
  const verb = labels[action] || action;
  const note = prompt(`Optional note to the seller for this ${verb} action:`) || null;
  if (action === "remove" && !confirm("Remove (archive) this listing from the catalogue? It is retained for records.")) return;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/listings/${productId}/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(note ? { note } : {}),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { showToast(formatApiErrorMessage(data.detail, "Action failed."), "error", 5000); return; }
    showToast(data.message || `Listing ${verb}d.`, "success", 3500);
    loadMarketplaceAdminListings();
  } catch (err) {
    console.error("Listing moderation failed:", err);
    showToast("Network error while moderating the listing.", "error", 3000);
  }
}
function mpApproveListing(id) { return _mpModerateListing(id, "approve"); }
function mpRejectListing(id) { return _mpModerateListing(id, "reject"); }
function mpRemoveListing(id) { return _mpModerateListing(id, "remove"); }
window.mpApproveListing = mpApproveListing;
window.mpRejectListing = mpRejectListing;
window.mpRemoveListing = mpRemoveListing;

// ---- Category management (spec §16) ----------------------------------------

async function loadMarketplaceAdminCategories() {
  if (!_mpIsAdmin()) return;
  try {
    const data = await _mpFetchJson("/marketplace/admin/categories");
    _mpRenderProductCategories(data.product_categories || []);
    _mpRenderStoreCategories(data.store_categories || []);
  } catch (err) {
    console.error("Admin categories load failed:", err);
  }
}
window.loadMarketplaceAdminCategories = loadMarketplaceAdminCategories;

function _mpRenderProductCategories(cats) {
  const list = Array.isArray(cats) ? cats : [];
  const parentSel = document.getElementById("mp-cat-new-parent");
  if (parentSel) {
    const tops = list.filter((c) => !c.parent_id);
    parentSel.innerHTML = `<option value="">Top-level category</option>` +
      tops.map((c) => `<option value="${c.id}">${escapeHTML(c.name)}</option>`).join("");
  }
  const el = document.getElementById("mp-admin-product-categories");
  if (!el) return;
  if (list.length === 0) {
    el.innerHTML = `<p class="text-xs text-slate-400 py-4 text-center">No product categories yet.</p>`;
    return;
  }
  const byId = {};
  list.forEach((c) => { byId[c.id] = c.name; });
  el.innerHTML = list.map((c) => {
    const active = c.is_active !== false;
    const parent = c.parent_id ? (byId[c.parent_id] || `#${c.parent_id}`) : "Top-level";
    return `
      <div class="flex items-center gap-3 p-2.5 rounded-xl border ${active ? "border-slate-200 bg-white" : "border-slate-200 bg-slate-50"}">
        <div class="flex-1 min-w-0">
          <p class="text-xs font-bold text-wmcNavy-950 truncate">${c.parent_id ? "↳ " : ""}${escapeHTML(c.name)}${active ? "" : ` <span class="text-[9px] font-black text-slate-400">INACTIVE</span>`}</p>
          <p class="text-[10px] text-slate-400 truncate">${escapeHTML(parent)}${c.listing_type ? ` · ${escapeHTML(c.listing_type)}` : ""} · ${c.listing_count ?? 0} listing(s)</p>
        </div>
        <button type="button" onclick="mpToggleProductCategory(${c.id})" class="px-3 py-1.5 rounded-lg text-[11px] font-black ${active ? "bg-slate-100 text-slate-600 hover:bg-slate-200" : "bg-emerald-600 text-white hover:bg-emerald-500"} transition">${active ? "Deactivate" : "Activate"}</button>
      </div>`;
  }).join("");
}

async function mpCreateProductCategory() {
  const name = ((document.getElementById("mp-cat-new-name") || {}).value || "").trim();
  if (name.length < 2) { showToast("Enter a category name (minimum 2 characters).", "error", 3500); return; }
  const parentVal = (document.getElementById("mp-cat-new-parent") || {}).value || "";
  const typeVal = (document.getElementById("mp-cat-new-type") || {}).value || "";
  const payload = { name };
  if (parentVal) payload.parent_id = parseInt(parentVal, 10);
  if (typeVal) payload.listing_type = typeVal;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/product-categories`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { showToast(formatApiErrorMessage(data.detail, "Could not create the category."), "error", 5000); return; }
    showToast(data.message || "Product category created.", "success", 3500);
    const n = document.getElementById("mp-cat-new-name"); if (n) n.value = "";
    loadMarketplaceAdminCategories();
  } catch (err) {
    console.error("Create product category failed:", err);
    showToast("Network error while creating the category.", "error", 3000);
  }
}
window.mpCreateProductCategory = mpCreateProductCategory;

async function mpToggleProductCategory(categoryId) {
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/product-categories/${categoryId}/toggle`, { method: "POST" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { showToast(formatApiErrorMessage(data.detail, "Could not update the category."), "error", 5000); return; }
    showToast(`Category ${data.is_active ? "activated" : "deactivated"}.`, "success", 3000);
    loadMarketplaceAdminCategories();
  } catch (err) {
    console.error("Toggle product category failed:", err);
    showToast("Network error while updating the category.", "error", 3000);
  }
}
window.mpToggleProductCategory = mpToggleProductCategory;

function _mpRenderStoreCategories(cats) {
  const list = Array.isArray(cats) ? cats : [];
  const el = document.getElementById("mp-admin-store-categories");
  if (!el) return;
  if (list.length === 0) {
    el.innerHTML = `<p class="text-xs text-slate-400 py-4 text-center">No store categories yet.</p>`;
    return;
  }
  el.innerHTML = list.map((c) => {
    const active = c.is_active !== false;
    return `
      <div class="flex items-center gap-3 p-2.5 rounded-xl border ${active ? "border-slate-200 bg-white" : "border-slate-200 bg-slate-50"}">
        <div class="flex-1 min-w-0">
          <p class="text-xs font-bold text-wmcNavy-950 truncate">${escapeHTML(c.name)}${active ? "" : ` <span class="text-[9px] font-black text-slate-400">INACTIVE</span>`}</p>
          <p class="text-[10px] text-slate-400 truncate">${escapeHTML(c.description || "No description")} · ${c.store_count ?? 0} store(s)</p>
        </div>
        <button type="button" onclick="mpToggleStoreCategory(${c.id})" class="px-3 py-1.5 rounded-lg text-[11px] font-black ${active ? "bg-slate-100 text-slate-600 hover:bg-slate-200" : "bg-emerald-600 text-white hover:bg-emerald-500"} transition">${active ? "Deactivate" : "Activate"}</button>
      </div>`;
  }).join("");
}

async function mpCreateStoreCategory() {
  const name = ((document.getElementById("mp-scat-new-name") || {}).value || "").trim();
  if (name.length < 2) { showToast("Enter a store category name (minimum 2 characters).", "error", 3500); return; }
  const description = ((document.getElementById("mp-scat-new-desc") || {}).value || "").trim() || null;
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/store-categories`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, description }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { showToast(formatApiErrorMessage(data.detail, "Could not create the store category."), "error", 5000); return; }
    showToast(data.message || "Store category created.", "success", 3500);
    const n = document.getElementById("mp-scat-new-name"); if (n) n.value = "";
    const d = document.getElementById("mp-scat-new-desc"); if (d) d.value = "";
    loadMarketplaceAdminCategories();
  } catch (err) {
    console.error("Create store category failed:", err);
    showToast("Network error while creating the store category.", "error", 3000);
  }
}
window.mpCreateStoreCategory = mpCreateStoreCategory;

async function mpToggleStoreCategory(categoryId) {
  try {
    const res = await fetch(`${API_BASE_URL}/marketplace/admin/store-categories/${categoryId}/toggle`, { method: "POST" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { showToast(formatApiErrorMessage(data.detail, "Could not update the store category."), "error", 5000); return; }
    showToast(`Store category ${data.is_active ? "activated" : "deactivated"}.`, "success", 3000);
    loadMarketplaceAdminCategories();
  } catch (err) {
    console.error("Toggle store category failed:", err);
    showToast("Network error while updating the store category.", "error", 3000);
  }
}
window.mpToggleStoreCategory = mpToggleStoreCategory;

// ---- Analytics & reports (spec §16/§31) ------------------------------------

function _mpStatCard(label, value, sub) {
  return `<div class="rounded-2xl border border-slate-200 bg-white p-3">
    <p class="text-[10px] font-black uppercase tracking-wider text-slate-400">${escapeHTML(label)}</p>
    <p class="text-lg font-black text-wmcNavy-950 mt-0.5">${value}</p>
    ${sub ? `<p class="text-[10px] text-slate-400 mt-0.5">${sub}</p>` : ""}
  </div>`;
}

function _mpStatusBreakdown(byStatus) {
  if (!Array.isArray(byStatus) || byStatus.length === 0) return "";
  return byStatus.map((r) => `<span class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[9px] font-bold bg-slate-100 text-slate-600 mr-1">${escapeHTML(r.status || "—")} ${r.count}</span>`).join("");
}

async function loadMarketplaceReports() {
  if (!_mpIsAdmin()) return;
  const summaryEl = document.getElementById("mp-report-summary");
  if (summaryEl) summaryEl.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Loading reports…</p>`;
  try {
    _mpRenderReportSummary(await _mpFetchJson("/marketplace/admin/reports/summary"));
  } catch (err) {
    console.error("Report summary failed:", err);
    if (summaryEl) summaryEl.innerHTML = `<p class="text-xs text-rose-500 py-4 text-center">Could not load the summary.</p>`;
  }
  try {
    _mpRenderReportReconciliation(await _mpFetchJson("/marketplace/admin/reports/reconciliation"));
  } catch (err) {
    console.error("Report reconciliation failed:", err);
    const el = document.getElementById("mp-report-reconciliation");
    if (el) el.innerHTML = `<p class="text-xs text-rose-500 py-4 text-center">Could not load reconciliation.</p>`;
  }
  try {
    const sellers = await _mpFetchJson("/marketplace/admin/reports/seller-performance");
    _mpRenderReportSellers(sellers.sellers || []);
  } catch (err) { console.error("Report sellers failed:", err); }
  try {
    const products = await _mpFetchJson("/marketplace/admin/reports/product-performance");
    _mpRenderReportProducts(products.products || []);
  } catch (err) { console.error("Report products failed:", err); }
  loadMarketplaceReportTransactions();
}
window.loadMarketplaceReports = loadMarketplaceReports;

function _mpRenderReportSummary(s) {
  const el = document.getElementById("mp-report-summary");
  if (!el) return;
  const g = s || {};
  const stores = g.stores || {};
  const listings = g.listings || {};
  const orders = g.orders || {};
  const financing = g.financing || {};
  const deliveries = g.deliveries || {};
  const settlements = g.settlements || {};
  const disputes = g.disputes || {};
  const external = g.external_requests || {};
  el.innerHTML = `
    <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
      ${_mpStatCard("Stores", stores.total ?? 0, _mpStatusBreakdown(stores.by_status))}
      ${_mpStatCard("Listings", listings.total ?? 0, _mpStatusBreakdown(listings.by_status))}
      ${_mpStatCard("Orders", orders.total ?? 0, `GMV ${formatNaira(orders.gmv || 0)}`)}
      ${_mpStatCard("Financing", financing.total ?? 0, `Requested ${formatNaira(financing.amount_requested || 0)}`)}
      ${_mpStatCard("Deliveries", deliveries.total ?? 0, _mpStatusBreakdown(deliveries.by_status))}
      ${_mpStatCard("Settlements", settlements.total ?? 0, `Net settled ${formatNaira(settlements.settled_net || 0)}`)}
      ${_mpStatCard("Disputes", disputes.total ?? 0, _mpStatusBreakdown(disputes.by_status))}
      ${_mpStatCard("External Requests", external.total ?? 0, `Requested ${formatNaira(external.amount_requested || 0)}`)}
    </div>
    <div class="rounded-2xl border border-slate-200 bg-slate-50 p-3">
      <p class="text-[10px] font-black uppercase tracking-wider text-slate-400 mb-2">Settled financial totals</p>
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
        <p class="text-slate-600">Settled gross: <span class="font-black text-wmcNavy-950">${formatNaira(settlements.settled_gross || 0)}</span></p>
        <p class="text-slate-600">Commission: <span class="font-black text-wmcNavy-950">${formatNaira(settlements.settled_commission || 0)}</span></p>
        <p class="text-slate-600">Settled net: <span class="font-black text-wmcNavy-950">${formatNaira(settlements.settled_net || 0)}</span></p>
      </div>
    </div>`;
}

function _mpRenderReportReconciliation(r) {
  const el = document.getElementById("mp-report-reconciliation");
  if (!el) return;
  const d = r || {};
  const settlements = d.settlements || {};
  const settled = d.settled || {};
  const ledger = d.ledger || {};
  const exceptions = d.exceptions || {};
  const reconciled = Boolean(d.reconciled);
  const banner = reconciled
    ? `<div class="rounded-2xl border border-emerald-300/60 bg-emerald-50/70 p-3"><p class="text-xs font-bold text-emerald-800">✅ Reconciled — settlement records and posted GL entries agree.</p></div>`
    : `<div class="rounded-2xl border border-amber-300/60 bg-amber-50/70 p-3"><p class="text-xs font-bold text-amber-800">⚠️ Exceptions detected — review the figures below.</p></div>`;
  const flag = (n) => (n ? "text-rose-600" : "text-emerald-700");
  el.innerHTML = `
    ${banner}
    <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
      ${_mpStatCard("Settlement records", settlements.total_count ?? 0, `Gross ${formatNaira(settlements.gross || 0)}`)}
      ${_mpStatCard("Settled", settled.count ?? 0, `Net ${formatNaira(settled.net || 0)}`)}
      ${_mpStatCard("GL entries", ledger.entries ?? 0, `Dr ${formatNaira(ledger.total_debit || 0)}`)}
      ${_mpStatCard("GL difference", formatNaira(ledger.difference || 0), `Cr ${formatNaira(ledger.total_credit || 0)}`)}
    </div>
    <div class="rounded-2xl border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
      <p class="text-slate-600">Unbalanced journal entries: <span class="font-black ${flag(exceptions.unbalanced_journal_entries)}">${exceptions.unbalanced_journal_entries ?? 0}</span></p>
      <p class="text-slate-600">Settled without journal entry: <span class="font-black ${flag(exceptions.settled_without_journal)}">${exceptions.settled_without_journal ?? 0}</span></p>
      <p class="text-slate-600">Amount mismatches (net + commission + charges ≠ gross): <span class="font-black ${flag(exceptions.amount_mismatches)}">${exceptions.amount_mismatches ?? 0}</span></p>
    </div>`;
}

function _mpRenderReportSellers(sellers) {
  const el = document.getElementById("mp-report-sellers");
  if (!el) return;
  if (!sellers || sellers.length === 0) {
    el.innerHTML = `<p class="text-xs text-slate-400 py-4 text-center">No seller activity yet.</p>`;
    return;
  }
  el.innerHTML = `<div class="overflow-x-auto"><table class="w-full text-left text-xs">
    <thead><tr class="text-[10px] uppercase tracking-wider text-slate-400 border-b border-slate-200">
      <th class="py-2 pr-2">Store</th><th class="py-2 px-2">Listings</th><th class="py-2 px-2">Orders</th><th class="py-2 px-2">Completed</th><th class="py-2 px-2">Gross sales</th><th class="py-2 pl-2">Settled net</th>
    </tr></thead>
    <tbody>${sellers.map((s) => `<tr class="border-b border-slate-100">
      <td class="py-2 pr-2 font-bold text-wmcNavy-950">${escapeHTML(s.store_name || "—")}<span class="block text-[10px] font-normal text-slate-400">${escapeHTML(s.store_status || "")}</span></td>
      <td class="py-2 px-2">${s.listings ?? 0} <span class="text-slate-400">(${s.published ?? 0} live)</span></td>
      <td class="py-2 px-2">${s.orders ?? 0}</td>
      <td class="py-2 px-2">${s.completed_orders ?? 0}</td>
      <td class="py-2 px-2 font-bold">${formatNaira(s.gross_sales || 0)}</td>
      <td class="py-2 pl-2 font-bold">${formatNaira(s.settled_net || 0)}</td>
    </tr>`).join("")}</tbody></table></div>`;
}

function _mpRenderReportProducts(products) {
  const el = document.getElementById("mp-report-products");
  if (!el) return;
  if (!products || products.length === 0) {
    el.innerHTML = `<p class="text-xs text-slate-400 py-4 text-center">No product activity yet.</p>`;
    return;
  }
  el.innerHTML = `<div class="overflow-x-auto"><table class="w-full text-left text-xs">
    <thead><tr class="text-[10px] uppercase tracking-wider text-slate-400 border-b border-slate-200">
      <th class="py-2 pr-2">Product</th><th class="py-2 px-2">Status</th><th class="py-2 px-2">Units sold</th><th class="py-2 px-2">Revenue</th><th class="py-2 pl-2">Rating</th>
    </tr></thead>
    <tbody>${products.map((p) => `<tr class="border-b border-slate-100">
      <td class="py-2 pr-2 font-bold text-wmcNavy-950">${escapeHTML(p.product_title || "—")}<span class="block text-[10px] font-normal text-slate-400">${escapeHTML(p.store_name || "")}</span></td>
      <td class="py-2 px-2">${_mpListingStatusBadge(p.listing_status)}</td>
      <td class="py-2 px-2">${p.units_sold ?? 0}</td>
      <td class="py-2 px-2 font-bold">${formatNaira(p.revenue || 0)}</td>
      <td class="py-2 pl-2">${(p.review_count || 0) > 0 ? `⭐ ${(p.avg_rating || 0).toFixed(2)} (${p.review_count})` : "—"}</td>
    </tr>`).join("")}</tbody></table></div>`;
}

async function loadMarketplaceReportTransactions() {
  const el = document.getElementById("mp-report-transactions");
  if (!el) return;
  el.innerHTML = `<p class="text-xs text-slate-400 py-4 text-center">Loading transactions…</p>`;
  const type = (document.getElementById("mp-report-txn-type") || {}).value || "ALL";
  const days = (document.getElementById("mp-report-txn-days") || {}).value || "30";
  const params = new URLSearchParams({ type, days });
  try {
    const data = await _mpFetchJson(`/marketplace/admin/reports/transactions?${params.toString()}`);
    _mpRenderReportTransactions(data.transactions || []);
  } catch (err) {
    console.error("Transaction report failed:", err);
    el.innerHTML = `<p class="text-xs text-rose-500 py-4 text-center">Could not load transactions.</p>`;
  }
}
window.loadMarketplaceReportTransactions = loadMarketplaceReportTransactions;

function _mpRenderReportTransactions(rows) {
  const el = document.getElementById("mp-report-transactions");
  if (!el) return;
  if (!rows || rows.length === 0) {
    el.innerHTML = `<p class="text-xs text-slate-400 py-4 text-center">No transactions in the selected window.</p>`;
    return;
  }
  const typeCls = {
    ORDER: "bg-indigo-100 text-indigo-700",
    FINANCING: "bg-sky-100 text-sky-700",
    SETTLEMENT: "bg-emerald-100 text-emerald-700",
    EXTERNAL: "bg-amber-100 text-amber-800",
  };
  el.innerHTML = `<div class="overflow-x-auto"><table class="w-full text-left text-xs">
    <thead><tr class="text-[10px] uppercase tracking-wider text-slate-400 border-b border-slate-200">
      <th class="py-2 pr-2">Reference</th><th class="py-2 px-2">Type</th><th class="py-2 px-2">Party</th><th class="py-2 px-2">Status</th><th class="py-2 px-2">Amount</th><th class="py-2 pl-2">Date</th>
    </tr></thead>
    <tbody>${rows.map((r) => `<tr class="border-b border-slate-100">
      <td class="py-2 pr-2 font-mono text-[10px] text-wmcNavy-950">${escapeHTML(r.reference || "—")}</td>
      <td class="py-2 px-2"><span class="px-2 py-0.5 rounded-full text-[10px] font-black ${typeCls[r.type] || "bg-slate-100 text-slate-600"}">${escapeHTML(r.type || "—")}</span></td>
      <td class="py-2 px-2">${escapeHTML(r.store_name || r.member_name || "—")}</td>
      <td class="py-2 px-2">${escapeHTML(r.status || "—")}</td>
      <td class="py-2 px-2 font-bold">${formatNaira(r.amount || 0)}</td>
      <td class="py-2 pl-2 text-slate-400">${r.created_at ? escapeHTML(String(r.created_at).slice(0, 10)) : "—"}</td>
    </tr>`).join("")}</tbody></table></div>`;
}

function addGuarantorRow(defaultId = "", defaultAmount = "") {
  const container = document.getElementById("loan-guarantors-container");
  if (!container) return;

  const rowId = "guar-row-" + Date.now() + "-" + Math.floor(Math.random() * 10000);
  const rowDiv = document.createElement("div");
  rowDiv.id = rowId;
  rowDiv.className = "flex items-center gap-2 p-2 rounded-xl bg-slate-50 border border-slate-200 transition-all";
  rowDiv.innerHTML = `
    <div class="flex-1">
      <input type="text" list="guarantors-datalist" class="guarantor-search-input w-full p-2 text-xs rounded-lg border border-slate-300 bg-white font-medium focus:ring-2 focus:ring-indigo-500" placeholder="Type member name or code (e.g. WMC-2026-002)..." oninput="onGuarantorInputChanged(this)" required>
      <input type="hidden" class="guarantor-member-id-input" value="${defaultId}">
    </div>
    <div class="w-32 sm:w-40">
      <div class="relative">
        <span class="absolute left-2.5 top-2 text-slate-400 font-bold text-xs">₦</span>
        <input type="number" min="1000" step="1000" class="guarantor-amount-input w-full pl-6 pr-2 py-2 text-xs rounded-lg border border-slate-300 bg-white font-mono font-bold focus:ring-2 focus:ring-indigo-500" placeholder="Amount" oninput="updateGuarantorTotals()" required value="${defaultAmount}">
      </div>
    </div>
    <button type="button" onclick="removeGuarantorRow('${rowId}')" class="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 border border-transparent hover:border-rose-200 transition" title="Remove Guarantor">
      <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>
    </button>
  `;
  container.appendChild(rowDiv);
  updateGuarantorTotals();
}
window.addGuarantorRow = addGuarantorRow;

function removeGuarantorRow(rowId) {
  const row = document.getElementById(rowId);
  if (row) {
    row.remove();
  }
  const container = document.getElementById("loan-guarantors-container");
  if (container && container.children.length === 0) {
    addGuarantorRow();
  }
  updateGuarantorTotals();
}
window.removeGuarantorRow = removeGuarantorRow;

function onGuarantorInputChanged(inputElem) {
  const val = inputElem.value.trim().toLowerCase();
  const row = inputElem.closest("div.flex");
  const hiddenInput = row ? row.querySelector(".guarantor-member-id-input") : null;
  if (!hiddenInput) return;

  const candidates = window.cachedGuarantorCandidates || [];
  const matched = candidates.find(c => {
    const fullStr = `${c.member_code} - ${c.first_name} ${c.last_name}`.toLowerCase();
    return fullStr === val || c.member_code.toLowerCase() === val || `${c.first_name} ${c.last_name}`.toLowerCase() === val;
  });

  if (matched) {
    hiddenInput.value = matched.id;
    inputElem.classList.remove("border-rose-300");
    inputElem.classList.add("border-emerald-400");
  } else {
    hiddenInput.value = "";
    inputElem.classList.remove("border-emerald-400");
  }
}
window.onGuarantorInputChanged = onGuarantorInputChanged;

function updateGuarantorTotals() {
  const amountInputs = document.querySelectorAll(".guarantor-amount-input");
  let total = 0;
  amountInputs.forEach(inp => {
    const val = parseFloat(inp.value);
    if (!isNaN(val) && val > 0) total += val;
  });
  const badge = document.getElementById("loan-total-guaranteed-badge");
  if (badge) {
    badge.textContent = `₦${total.toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
  }
}
window.updateGuarantorTotals = updateGuarantorTotals;

function openLoanModal() {
  const modal = document.getElementById("modal-loan");
  if (modal) {
    modal.classList.remove("hidden");
    loadLoanProductsDropdown();
    populateGuarantorCandidates();

    const container = document.getElementById("loan-guarantors-container");
    if (container && container.children.length === 0) {
      addGuarantorRow();
    }
  }
}
window.openLoanModal = openLoanModal;

function closeLoanModal() {
  const modal = document.getElementById("modal-loan");
  if (modal) modal.classList.add("hidden");
}
window.closeLoanModal = closeLoanModal;

async function handleLoanSubmit(e) {
  e.preventDefault();
  if (!currentUser || !currentUser.id) {
    alert("Log in to apply for a loan.");
    return;
  }
  const amount = parseFloat(document.getElementById("loan-request-amount").value);
  const purpose = document.getElementById("loan-purpose").value.trim();
  const tenure = parseInt(document.getElementById("loan-tenure").value || "6");
  const productId = parseInt(document.getElementById("loan-product").value || "1");

  // Collect guarantors
  const guarantorRows = document.querySelectorAll("#loan-guarantors-container > div");
  const guarantors = [];

  for (const row of guarantorRows) {
    const textInput = row.querySelector(".guarantor-search-input");
    const hiddenInput = row.querySelector(".guarantor-member-id-input");
    const amountInput = row.querySelector(".guarantor-amount-input");

    const textVal = textInput ? textInput.value.trim() : "";
    let memberId = hiddenInput ? parseInt(hiddenInput.value) : 0;
    const gAmount = amountInput ? parseFloat(amountInput.value) : 0;

    // Fallback search if hidden input wasn't populated yet
    if (!memberId && textVal) {
      const candidates = window.cachedGuarantorCandidates || [];
      const found = candidates.find(c => 
        textVal.toLowerCase().includes(c.member_code.toLowerCase()) || 
        textVal.toLowerCase().includes(c.first_name.toLowerCase())
      );
      if (found) memberId = found.id;
    }

    if (memberId && gAmount > 0) {
      if (memberId === currentUser.id) {
        alert("You can't be your own guarantor. Select another member.");
        return;
      }
      guarantors.push({
        guarantor_member_id: memberId,
        guaranteed_amount: gAmount
      });
    }
  }

  if (guarantors.length === 0) {
    alert("Add at least one guarantor with an amount.");
    return;
  }

  const loanPayload = {
    principal_amount: amount,
    tenure_months: tenure,
    purpose_narration: purpose,
    product_id: productId,
    guarantors: guarantors
  };

  // ── Offline Draft Path ──────────────────────────────────────────────
  const LDB = window.WealthbridgeLocalDB;
  const syncEngine = window.WealthbridgeSync;
  const isOffline = syncEngine ? !syncEngine.isOnline() : !navigator.onLine;

  if (isOffline && !window.editingLoanId) {
    if (LDB) {
      try {
        const idemKey = LDB.generateIdempotencyKey('loan');
        await LDB.saveLoanDraft(currentUser.id, {
          ...loanPayload,
          idempotency_key: idemKey,
          status: 'DRAFT - NOT SUBMITTED',
        });
        await LDB.enqueueSyncOperation(currentUser.id, 'LOAN_APPLICATION', loanPayload, idemKey);
        alert(`📋 Loan Application Saved as Draft\n\nYou are currently offline. Your application (₦${amount.toLocaleString()}) has been saved locally and will be automatically submitted to the Credit Committee when connectivity is restored.\n\nStatus: DRAFT - NOT SUBMITTED`);
        closeLoanModal();
        document.getElementById("loan-form").reset();
      } catch (draftErr) {
        alert("Could not save offline draft. Please try again when connected.");
      }
    } else {
      alert("Offline storage is not available. Please connect to the internet and try again.");
    }
    return;
  }

  // ── Online Submit Path ──────────────────────────────────────────────
  try {
    const isEditing = !!window.editingLoanId;
    const url = isEditing
      ? `${API_BASE_URL}/members/${currentUser.id}/loans/${window.editingLoanId}`
      : `${API_BASE_URL}/members/${currentUser.id}/loans`;
    const res = await fetch(url, {
      method: isEditing ? "PUT" : "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify(loanPayload)
    });

    const result = await res.json();
    if (res.ok) {
      const loanData = result.data || result;
      alert(`✅ Loan Application Submitted Successfully!\n\nLoan Reference: ${loanData.loan_reference}\nProduct: ${loanData.product_name || 'Cooperative Facility'}\nAmount: ₦${parseFloat(loanData.principal_amount).toLocaleString()}\nGuarantors: ${guarantors.length} co-signers attached\nStatus: Stage 1 Credit Committee Vetting (0% Progress)`);
      window.editingLoanId = null;
      closeLoanModal();
      document.getElementById("loan-form").reset();
      loadMemberLoanApplications();
    } else {
      alert(`Application Error: ${result.detail || "Could not lodge loan application."}`);
    }
  } catch (err) {
    // Network error while thought to be online — save as draft
    if (LDB) {
      try {
        const idemKey = LDB.generateIdempotencyKey('loan');
        await LDB.saveLoanDraft(currentUser.id, {
          ...loanPayload,
          idempotency_key: idemKey,
          status: 'DRAFT - NOT SUBMITTED',
        });
        await LDB.enqueueSyncOperation(currentUser.id, 'LOAN_APPLICATION', loanPayload, idemKey);
        alert(`📋 Connection lost. Your loan application (₦${amount.toLocaleString()}) has been saved as a draft and will be submitted automatically when connectivity is restored.`);
        closeLoanModal();
        document.getElementById("loan-form").reset();
      } catch (_) {
        alert("Connection error while submitting loan application.");
      }
    } else {
      alert("Connection error while submitting loan application.");
    }
  }
}
window.handleLoanSubmit = handleLoanSubmit;

// -----------------------------------------------------------------------------
// 7. REGISTRATION, CONTRIBUTIONS & TRANSACTIONS
// -----------------------------------------------------------------------------
function openRegistrationModal() {
  const modal = document.getElementById("modal-registration");
  if (modal) {
    modal.classList.remove("hidden");
    modal.style.display = "flex";
  }
}

function closeRegistrationModal() {
  const modal = document.getElementById("modal-registration");
  if (modal) {
    modal.classList.add("hidden");
    modal.style.display = "none";
  }
}

function openContributionModal() {
  const modal = document.getElementById("modal-contribution");
  if (modal) modal.classList.remove("hidden");
}

function closeContributionModal() {
  const modal = document.getElementById("modal-contribution");
  if (modal) modal.classList.add("hidden");
}

async function handleRegistrationSubmit(e) {
  e.preventDefault();
  const submitBtn = document.querySelector("#registration-form button[type='submit']");
  
  const firstName = document.getElementById("reg-first-name").value.trim();
  const lastName = document.getElementById("reg-last-name").value.trim();
  const email = document.getElementById("reg-email").value.trim();
  const phone = document.getElementById("reg-phone").value.trim();
  const employment = document.getElementById("reg-employment").value;
  // Tier is auto-assigned by backend from 4-month average remittance; new members start as STANDARD
  const tier = "STANDARD";
  const address = document.getElementById("reg-address").value.trim();
  const prefSavingsEl = document.getElementById("reg-preferred-savings");
  const rawPrefSavings = prefSavingsEl ? prefSavingsEl.value.trim() : "";
  const preferredSavings = rawPrefSavings ? parseFloat(rawPrefSavings) : null;
  const passEl = document.getElementById("reg-password");
  const rawPass = passEl ? passEl.value.trim() : "";
  const password = rawPass || "Wealthbridge@2026";

  if (!firstName || !lastName || !email || !phone || !address) {
    showRegAlert("⚠️ Incomplete Entry: Please fill in all required fields marked with an asterisk (*).", "error");
    return;
  }

  submitBtn.disabled = true;
  submitBtn.textContent = "Validating & Submitting to Database...";
  showRegAlert("Connecting to secure cooperative servers...", "info");

  try {
    const res = await fetch(`${API_BASE_URL}/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        first_name: firstName,
        last_name: lastName,
        email: email,
        phone: phone,
        employment_status: employment,
        contribution_tier: tier,
        residential_address: address,
        identification_type: "NIN",
        password: password,
        preferred_monthly_savings: (preferredSavings && preferredSavings > 0) ? preferredSavings : null
      })
    });

    const data = await res.json();

    if (!res.ok) {
      const errMsg = formatApiErrorMessage(data.detail, data.message || "Registration could not be completed.");
      showRegAlert(`⚠️ ${errMsg}`, "error");
      submitBtn.disabled = false;
      submitBtn.textContent = "Submit Application & Generate Member ID";
      return;
    }

    const assignedCode = data.member_code || "";
    const memberName = data.full_name || `${firstName} ${lastName}`;
    const initialPwd = data.default_password || password;

    // Enroll in Firebase Auth and send email verification link
    let fbVerifyNote = "";
    if (typeof window.firebase !== "undefined" && firebase.apps && firebase.apps.length > 0 && email) {
      try {
        let fbUser = null;
        try {
          const cred = await firebase.auth().createUserWithEmailAndPassword(email, initialPwd);
          fbUser = cred.user;
        } catch (fbRegErr) {
          if (fbRegErr && fbRegErr.code === "auth/email-already-in-use") {
            const cred = await firebase.auth().signInWithEmailAndPassword(email, initialPwd).catch(() => null);
            fbUser = cred ? cred.user : null;
          }
        }
        if (fbUser && !fbUser.emailVerified) {
          await fbUser.sendEmailVerification();
          fbVerifyNote = ` A verification link was also sent to ${email} — please verify your email before signing in.`;
        }
      } catch (fbErr) {
        console.warn("Firebase registration verification notice:", fbErr);
      }
    }

    showRegAlert(`✅ ${data.message || 'Registration successful!'} Assigned Member Code: ${assignedCode}. Initial Password: ${initialPwd}.${fbVerifyNote}`, "success");
    submitBtn.textContent = "Registered Successfully!";

    setTimeout(() => {
      closeRegistrationModal();
      submitBtn.disabled = false;
      submitBtn.textContent = "Submit Application & Generate Member ID";
      document.getElementById("registration-form").reset();
      hideRegAlert();
      
      // Store credentials for login step
      window._pendingRegisteredMemberCode = assignedCode;
      window._pendingRegisteredPassword = initialPwd;

      // Pop up Statutory Cooperative Bank Details Prompt
      openRegistrationBankPromptModal(assignedCode, data.bank_details);
    }, 1500);

  } catch (err) {
    showRegAlert("⚠️ Servers unreachable. Check your internet and try again, or contact the Secretariat (wealthbridge.coopsociety@gmail.com).", "error");
    submitBtn.disabled = false;
    submitBtn.textContent = "Submit Application & Generate Member ID";
  }
}

function showRegAlert(msg, type) {
  const alertBox = document.getElementById("reg-status-alert");
  if (!alertBox) return;
  alertBox.classList.remove("hidden", "bg-red-50", "text-red-800", "border-red-200", "bg-emerald-50", "text-emerald-800", "border-emerald-200", "bg-blue-50", "text-blue-800", "border-blue-200");
  if (type === "error") {
    alertBox.className = "p-3.5 rounded-xl text-xs mb-4 bg-red-50 text-red-800 border border-red-200 font-semibold";
  } else if (type === "success") {
    alertBox.className = "p-3.5 rounded-xl text-xs mb-4 bg-emerald-50 text-emerald-800 border border-emerald-200 font-semibold";
  } else {
    alertBox.className = "p-3.5 rounded-xl text-xs mb-4 bg-blue-50 text-blue-800 border border-blue-200";
  }
  alertBox.textContent = msg;
}

function hideRegAlert() {
  const alertBox = document.getElementById("reg-status-alert");
  if (alertBox) alertBox.classList.add("hidden");
}

function setupContributionSplitPreview() {
  const amountInput = document.getElementById("contrib-amount");
  if (!amountInput) return;

  amountInput.addEventListener("input", () => {
    const val = parseFloat(amountInput.value) || 0;
    if (val < 10000) {
      document.getElementById("split-preview-text").textContent = "Amount must meet the N10,000 monthly baseline.";
      return;
    }
    const welfare = 1000;
    const netPool = Math.max(0, val - welfare);
    let share = netPool * 0.10;
    if (share < 500) {
      share = netPool >= 500 ? 500 : netPool;
    } else {
      share = Math.round(share * 100) / 100;
    }
    share = Math.min(share, netPool);
    const sav = Math.round((netPool - share) * 100) / 100;
    document.getElementById("split-preview-text").textContent = 
      `₦${sav.toLocaleString()} → Savings | ₦${share.toLocaleString()} → Shares | ₦${welfare.toLocaleString()} → Welfare`;
  });
}

async function handleContributionSubmit(e) {
  e.preventDefault();
  const amount = parseFloat(document.getElementById("contrib-amount").value);
  const method = document.getElementById("contrib-method").value;
  const ref = document.getElementById("contrib-ref").value.trim();

  const memberId = currentUser ? currentUser.id : 1;

  try {
    const res = await fetch(`${API_BASE_URL}/contributions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        member_id: memberId,
        total_amount: amount,
        payment_method: method,
        channel_reference: ref,
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert("✅ " + data.message);
      closeContributionModal();
      loadAuthenticatedMember();
      refreshTransactions();
      if (currentUser && currentUser.is_executive) {
        loadExecutiveMetrics();
        if (typeof loadPendingManualPayments === "function") loadPendingManualPayments();
      }
    } else {
      alert(`Error: ${data.detail || "Payment processing failed."}`);
    }
  } catch (err) {
    alert("Connection error while recording contribution.");
  }
}

async function refreshTransactions() {
  const LDB = window.WealthbridgeLocalDB;
  let fetchedOnline = false;

  try {
    const res = await fetch(`${API_BASE_URL}/transactions?limit=15`);
    if (res.ok) {
      const txns = await res.json();
      renderTransactionsTable(txns);
      fetchedOnline = true;
      // Cache to IndexedDB
      if (LDB && currentUser) {
        LDB.upsertTransactions(currentUser.id, txns).catch(() => {});
      }
    }
  } catch (err) {
    console.warn("Could not load transactions from API:", err);
  }

  // Fallback to IndexedDB cache
  if (!fetchedOnline && LDB && currentUser) {
    try {
      const cached = await LDB.getTransactions(currentUser.id, { offset: 0, limit: 15 });
      if (cached && cached.items.length > 0) {
        renderTransactionsTable(cached.items);
      }
    } catch (_) {}
  }
}

function renderTransactionsTable(txns) {
  const tbody = document.getElementById("transactions-table-body");
  if (!tbody) return;

  if (!txns || txns.length === 0) {
    tbody.innerHTML = `<tr><td colspan="5" class="py-4 text-center text-slate-400">No transactions recorded yet.</td></tr>`;
    return;
  }

  tbody.innerHTML = txns.map(t => {
    const catClass = 
      t.ledger_category === 'SAVINGS' ? 'text-blue-600 bg-blue-50 border-blue-200' :
      t.ledger_category === 'SHARE_CAPITAL' ? 'text-amber-700 bg-amber-50 border-amber-200' :
      t.ledger_category === 'WELFARE_FUND' ? 'text-purple-700 bg-purple-50 border-purple-200' :
      'text-slate-700 bg-slate-50 border-slate-200';

    return `
      <tr class="hover:bg-slate-50 transition">
        <td class="py-2.5 font-mono text-[11px] text-slate-500">
          <div>${t.transaction_date ? t.transaction_date.split("T")[0] : '2026-10-14'}</div>
          <div class="text-[10px] text-slate-400">${t.transaction_ref}</div>
        </td>
        <td class="py-2.5">
          <span class="px-2 py-0.5 rounded text-[10px] font-bold border ${catClass}">${t.ledger_category}</span>
        </td>
        <td class="py-2.5 text-slate-700">${t.narration}</td>
        <td class="py-2.5 font-bold text-slate-900">₦${parseFloat(t.amount).toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
        <td class="py-2.5">
          <div class="flex items-center gap-1.5">
            <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800">
              ${t.status || 'VERIFIED'}
            </span>
            <button type="button" onclick="openPaymentWaterfallModal('${t.channel_reference || t.transaction_ref}', '${t.amount}')" class="px-2 py-0.5 rounded text-[10px] font-extrabold bg-indigo-50 text-indigo-700 hover:bg-indigo-100 border border-indigo-200 transition flex items-center gap-1" title="View payment breakdown">
              <span>💧</span>
              <span>Breakdown</span>
            </button>
          </div>
        </td>
      </tr>
    `;
  }).join("");
}
window.renderTransactionsTable = renderTransactionsTable;

async function fetchAllMembers() {
  try {
    const res = await fetch(`${API_BASE_URL}/members`);
    if (res.ok) {
      cachedMembers = await res.json();
    }
  } catch (err) {
    console.warn("API members lookup:", err);
  }
}

// -----------------------------------------------------------------------------
// 8. TESTING CONTROLS (Wipe & Re-Seed)
// -----------------------------------------------------------------------------
function confirmResetDatabase() {
  if (confirm("⚠️ WARNING: This will purge all registered members and transactions from the backend database for fresh testing.\n\nProceed?")) {
    alert("To execute a complete purge, run WIPE_DATABASE_TEST_DATA.bat or wipe_test_data.py directly in the folder.");
  }
}

function confirmSeedDatabase() {
  if (confirm("Re-populate the 8 Founding Members (WMC-2026-001 through WMC-2026-008)?")) {
    alert("To re-seed founding members, run SEED_FOUNDING_MEMBERS.bat or seed_founding_members.py directly in the folder.");
  }
}

// -----------------------------------------------------------------------------
// 9. PUBLIC LANDING CALCULATOR
// -----------------------------------------------------------------------------
function updateCalculator() {
  const contribInput = document.getElementById("slider-contrib");
  const monthsInput = document.getElementById("slider-months");

  if (!contribInput || !monthsInput) return;

  const monthly = parseFloat(contribInput.value);
  const months = parseInt(monthsInput.value);

  document.getElementById("slider-contrib-display").textContent = "₦" + monthly.toLocaleString();
  document.getElementById("slider-months-display").textContent = months + " Month" + (months > 1 ? "s" : "");

  const monthlyShare = Math.round((monthly * 0.10) / 1000) * 1000;
  const monthlySavings = monthly - 1000 - monthlyShare;

  const totalSavings = monthlySavings * months;
  const totalSharesAmount = Math.min(200000, monthlyShare * months);
  const totalShareUnits = Math.floor(totalSharesAmount / 1000);
  const totalWelfare = 1000 * months;
  const maxLoan = totalSavings * 2.0;

  document.getElementById("calc-savings").textContent = "₦" + totalSavings.toLocaleString();
  document.getElementById("calc-loan").textContent = "₦" + maxLoan.toLocaleString();
  document.getElementById("calc-shares").textContent = `${totalShareUnits} units (₦${totalSharesAmount.toLocaleString()})`;
  document.getElementById("calc-welfare").textContent = "₦" + totalWelfare.toLocaleString() + " Pool";
}

// =============================================================================
// 10. KYC PROFILE & STATUTORY CONTACT GOVERNANCE WORKFLOW
// =============================================================================

async function refreshMemberKYCAndPhoto() {
  if (!currentUser) return;

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/profile`);
    if (!res.ok) return;
    const profile = await res.json();
    const member = profile.member || {};
    const percent = profile.kyc_completion_percent || 0;

    // Cockpit status bar progress
    const cockpitPercent = document.getElementById("cockpit-kyc-percent");
    const cockpitBar = document.getElementById("cockpit-kyc-bar");
    const cockpitStatus = document.getElementById("cockpit-kyc-status");
    const quickPill = document.getElementById("quick-kyc-pill");

    if (cockpitPercent) cockpitPercent.textContent = `${percent}%`;
    if (cockpitBar) cockpitBar.style.width = `${percent}%`;
    if (cockpitStatus) cockpitStatus.textContent = percent === 100 ? "100% Verified" : `${percent}% Done`;
    if (quickPill) quickPill.textContent = `${percent}%`;

    // Cockpit Avatar Photo Preview
    const avatarImg = document.getElementById("portal-avatar-img");
    const avatarInitials = document.getElementById("portal-avatar-initials");
    if (member.passport_photo) {
      if (avatarImg) {
        avatarImg.src = member.passport_photo;
        avatarImg.classList.remove("hidden");
      }
      if (avatarInitials) avatarInitials.classList.add("hidden");
    } else {
      if (avatarImg) avatarImg.classList.add("hidden");
      if (avatarInitials) avatarInitials.classList.remove("hidden");
    }

    // Pending contact update badge in cockpit
    const pendingBadge = document.getElementById("portal-contact-pending-badge");
    if (pendingBadge) {
      if (member.contact_change_status === "PENDING_APPROVAL") {
        pendingBadge.classList.remove("hidden");
      } else {
        pendingBadge.classList.add("hidden");
      }
    }
  } catch (err) {
    console.warn("Could not refresh member KYC profile:", err);
  }
}

function openProfileModal() {
  if (!currentUser) {
    openLoginModal();
    return;
  }
  const modal = document.getElementById("modal-profile");
  if (modal) modal.classList.remove("hidden");
  hideProfileAlert();
  loadMemberProfile(currentUser.id);
  loadVerifyMeBanks();
}

function closeProfileModal() {
  const modal = document.getElementById("modal-profile");
  if (modal) modal.classList.add("hidden");
}

let modalChangePasswordIsMandatory = false;

function openChangePasswordModal(isMandatory = false) {
  modalChangePasswordIsMandatory = Boolean(isMandatory);

  const modal = document.getElementById("modal-change-password");
  const title = document.getElementById("cp-modal-title");
  const subtitle = document.getElementById("cp-modal-subtitle");
  const closeBtn = document.getElementById("cp-modal-close-btn");
  const cancelBtn = document.getElementById("cp-cancel-btn");
  const mandatoryAlert = document.getElementById("cp-mandatory-alert");
  const alertBox = document.getElementById("cp-alert");
  const form = document.getElementById("change-password-form");

  if (form) form.reset();
  if (alertBox) {
    alertBox.className = "hidden p-3 rounded-xl text-xs mb-4";
    alertBox.textContent = "";
  }

  if (modalChangePasswordIsMandatory) {
    if (title) title.textContent = "Mandatory Password Update";
    if (subtitle) subtitle.textContent = "Please set a secure personal password to continue";
    if (closeBtn) closeBtn.classList.add("hidden");
    if (cancelBtn) cancelBtn.classList.add("hidden");
    if (mandatoryAlert) mandatoryAlert.classList.remove("hidden");
  } else {
    if (title) title.textContent = "Change Access Password";
    if (subtitle) subtitle.textContent = "Update your member portal sign-in credentials";
    if (closeBtn) closeBtn.classList.remove("hidden");
    if (cancelBtn) cancelBtn.classList.remove("hidden");
    if (mandatoryAlert) mandatoryAlert.classList.add("hidden");
  }

  if (modal) modal.classList.remove("hidden");
}

function closeChangePasswordModal() {
  if (modalChangePasswordIsMandatory) {
    alert("Cooperative Security Notice: You must update your default password before accessing other features.");
    return;
  }
  const modal = document.getElementById("modal-change-password");
  if (modal) modal.classList.add("hidden");
}

async function handleChangePasswordSubmit(e) {
  if (e && e.preventDefault) e.preventDefault();

  const oldPass = document.getElementById("cp-old-password")?.value.trim() || "";
  const newPass = document.getElementById("cp-new-password")?.value.trim() || "";
  const confirmPass = document.getElementById("cp-confirm-password")?.value.trim() || "";
  const alertBox = document.getElementById("cp-alert");
  const submitBtn = document.getElementById("btn-change-password-submit");

  function showAlert(msg, type = "error") {
    if (!alertBox) return;
    alertBox.className = `p-3.5 rounded-xl text-xs mb-4 font-medium leading-relaxed ${
      type === "success" ? "bg-emerald-50 text-emerald-900 border border-emerald-300" : "bg-red-50 text-red-900 border border-red-300"
    }`;
    alertBox.textContent = msg;
    alertBox.classList.remove("hidden");
  }

  if (!oldPass || !newPass || !confirmPass) {
    showAlert("Please fill in all password fields.", "error");
    return;
  }

  if (newPass.length < 8) {
    showAlert("New password must be at least 8 characters long.", "error");
    return;
  }

  if (newPass !== confirmPass) {
    showAlert("The new password and confirmation password do not match.", "error");
    return;
  }

  if (oldPass === newPass) {
    showAlert("The new password cannot be the same as your current default password.", "error");
    return;
  }

  const token = localStorage.getItem("wmc_token");
  if (!token) {
    showAlert("Authentication session expired. Please sign in again.", "error");
    return;
  }

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.innerHTML = "<span>⏳</span><span>Updating Password...</span>";
  }

  try {
    const res = await fetch(`${API_BASE_URL}/auth/change-password`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": `Bearer ${token}`
      },
      body: JSON.stringify({
        old_password: oldPass,
        new_password: newPass
      })
    });

    const data = await res.json();

    if (!res.ok) {
      const errDetail = formatApiErrorMessage(data.detail, "Password update failed. Please verify your current password.");
      showAlert(`⚠️ ${errDetail}`, "error");
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.innerHTML = "<span>🔒</span><span>Update Password</span>";
      }
      return;
    }

    // Success!
    showAlert("✅ Password updated successfully! Your account is now secured.", "success");
    modalChangePasswordIsMandatory = false;

    if (currentUser) {
      currentUser.must_change_password = false;
      localStorage.setItem("wmc_user", JSON.stringify(currentUser));
      updateAuthNavUI();
    }

    setTimeout(() => {
      closeChangePasswordModal();
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.innerHTML = "<span>🔒</span><span>Update Password</span>";
      }
    }, 1200);

  } catch (err) {
    console.error("Change password fetch error:", err);
    showAlert(`⚠️ Connection error: Could not reach authentication server.`, "error");
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.innerHTML = "<span>🔒</span><span>Update Password</span>";
    }
  }
}

function toggleUserDropdown(e) {
  if (e) e.stopPropagation();
  const menu = document.getElementById("nav-user-dropdown-menu");
  const chevron = document.getElementById("nav-user-chevron");
  const topbarMenu = document.getElementById("topbar-user-dropdown-menu");
  const topbarChevron = document.getElementById("topbar-user-chevron");

  if (topbarMenu) topbarMenu.classList.add("hidden");
  if (topbarChevron) topbarChevron.classList.remove("rotate-180");

  if (!menu) return;
  const isClosed = menu.classList.contains("hidden");
  if (isClosed) {
    menu.classList.remove("hidden");
    if (chevron) chevron.classList.add("rotate-180");
  } else {
    menu.classList.add("hidden");
    if (chevron) chevron.classList.remove("rotate-180");
  }
}

// =============================================================================
// CENTRAL NOTIFICATION SYSTEM (PERSONAL & EXCO SCOPED)
// =============================================================================
let cachedNotifications = [];
let notificationFilterMode = "all";

function toggleNotificationDrawer(e) {
  if (e) e.stopPropagation();
  const drawer = document.getElementById("topbar-notif-drawer");
  const topbarMenu = document.getElementById("topbar-user-dropdown-menu");
  if (topbarMenu) topbarMenu.classList.add("hidden");
  if (!drawer) return;
  const opening = drawer.classList.contains("hidden");
  drawer.classList.toggle("hidden", !opening);
  if (opening) loadNotifications();
}
window.toggleNotificationDrawer = toggleNotificationDrawer;

function setNotificationFilter(mode) {
  notificationFilterMode = mode === "unread" ? "unread" : "all";
  const tabAll = document.getElementById("notif-tab-all");
  const tabUnread = document.getElementById("notif-tab-unread");
  if (tabAll) tabAll.className = notificationFilterMode === "all" ? "px-2.5 py-1 rounded-lg bg-wmcNavy-950 text-white" : "px-2.5 py-1 rounded-lg bg-slate-100 text-slate-600 hover:bg-slate-200";
  if (tabUnread) tabUnread.className = notificationFilterMode === "unread" ? "px-2.5 py-1 rounded-lg bg-wmcNavy-950 text-white" : "px-2.5 py-1 rounded-lg bg-slate-100 text-slate-600 hover:bg-slate-200";
  renderNotificationsList();
}
window.setNotificationFilter = setNotificationFilter;

async function loadNotifications(manual = false) {
  if (typeof currentUser === "undefined" || !currentUser) return;
  try {
    const res = await fetch(`${API_BASE_URL}/notifications`, {
      headers: { ...(typeof getAuthHeaders === "function" ? getAuthHeaders() : {}) }
    });
    if (!res.ok) return;
    const data = await res.json();
    cachedNotifications = Array.isArray(data) ? data : (data.data || []);
    renderNotificationsList();
  } catch (err) {
    if (manual) console.warn("Could not refresh notifications:", err);
  }
}
window.loadNotifications = loadNotifications;

function renderNotificationsList() {
  const badge = document.getElementById("topbar-notif-badge");
  const sub = document.getElementById("notif-unread-subtitle");
  const listEl = document.getElementById("topbar-notif-list");

  const unreadCount = cachedNotifications.filter(n => !n.is_read).length;
  if (badge) {
    badge.textContent = unreadCount > 99 ? "99+" : String(unreadCount);
    badge.classList.toggle("hidden", unreadCount === 0);
  }
  if (sub) sub.textContent = `${unreadCount} unread`;
  if (!listEl) return;

  const items = notificationFilterMode === "unread"
    ? cachedNotifications.filter(n => !n.is_read)
    : cachedNotifications;

  if (!items.length) {
    listEl.innerHTML = `<div class="p-6 text-center text-slate-400">No ${notificationFilterMode === "unread" ? "unread " : ""}notifications.</div>`;
    return;
  }

  listEl.innerHTML = items.map(n => {
    const isRead = Boolean(n.is_read);
    const scopeTag = (n.scope === "MARKETPLACE" || String(n.recipient_type || "").toUpperCase() === "ALL_MEMBERS")
      ? `<span class="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[9px] font-black">MARKETPLACE</span>`
      : ((n.scope === "EXCO" || ["EXCO", "ALL_ADMIN", "OFFICER"].includes(String(n.recipient_type || "").toUpperCase()))
        ? `<span class="px-1.5 py-0.5 rounded bg-purple-100 text-purple-800 text-[9px] font-black">EXCO</span>`
        : `<span class="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[9px] font-black">PERSONAL</span>`);
    const dateStr = n.created_at ? String(n.created_at).replace("T", " ").slice(0, 16) : "";
    return `
      <div class="p-3 ${isRead ? 'bg-white' : 'bg-amber-50/60'} hover:bg-slate-50 transition space-y-1.5">
        <div class="flex items-start justify-between gap-2">
          <div class="flex items-center gap-1.5 flex-wrap">
            ${!isRead ? '<span class="w-2 h-2 rounded-full bg-rose-600 inline-block"></span>' : ''}
            ${scopeTag}
            <span class="font-bold text-slate-900">${escapeHTML(n.title || 'Notification')}</span>
          </div>
          <span class="text-[9px] font-mono text-slate-400 whitespace-nowrap">${escapeHTML(dateStr)}</span>
        </div>
        <p class="text-[11px] text-slate-600 leading-snug">${escapeHTML(n.message || '')}</p>
        <div class="flex items-center gap-2 pt-0.5 text-[10px] font-bold">
          ${isRead
            ? `<button type="button" onclick="toggleNotificationRead(${n.id}, false)" class="text-slate-500 hover:text-slate-800">Mark Unread</button>`
            : `<button type="button" onclick="toggleNotificationRead(${n.id}, true)" class="text-emerald-700 hover:text-emerald-900">✓ Mark Read</button>`}
          ${n.action_route ? `<button type="button" onclick="openNotificationRoute('${escapeHTML(n.action_route)}', ${n.id})" class="text-indigo-600 hover:text-indigo-800">Open &rarr;</button>` : ''}
          <button type="button" onclick="clearSingleNotification(${n.id})" class="ml-auto text-rose-500 hover:text-rose-700">Clear</button>
        </div>
      </div>
    `;
  }).join("");
}

async function toggleNotificationRead(id, markRead) {
  try {
    const endpoint = markRead ? `read` : `unread`;
    await fetch(`${API_BASE_URL}/notifications/${id}/${endpoint}`, {
      method: "POST",
      headers: { ...(typeof getAuthHeaders === "function" ? getAuthHeaders() : {}) }
    });
    const item = cachedNotifications.find(n => Number(n.id) === Number(id));
    if (item) item.is_read = Boolean(markRead);
    renderNotificationsList();
  } catch (e) {
    console.warn("Notification read toggle failed:", e);
  }
}
window.toggleNotificationRead = toggleNotificationRead;

async function markAllNotificationsRead() {
  try {
    await fetch(`${API_BASE_URL}/notifications/read-all`, {
      method: "POST",
      headers: { ...(typeof getAuthHeaders === "function" ? getAuthHeaders() : {}) }
    });
    cachedNotifications.forEach(n => { n.is_read = true; });
    renderNotificationsList();
  } catch (e) {
    console.warn("Mark all read failed:", e);
  }
}
window.markAllNotificationsRead = markAllNotificationsRead;

async function clearSingleNotification(id) {
  try {
    await fetch(`${API_BASE_URL}/notifications/${id}`, {
      method: "DELETE",
      headers: { ...(typeof getAuthHeaders === "function" ? getAuthHeaders() : {}) }
    });
    cachedNotifications = cachedNotifications.filter(n => Number(n.id) !== Number(id));
    renderNotificationsList();
  } catch (e) {
    console.warn("Clear notification failed:", e);
  }
}
window.clearSingleNotification = clearSingleNotification;

async function clearAllNotifications() {
  if (!cachedNotifications.length) return;
  try {
    await fetch(`${API_BASE_URL}/notifications/clear-all`, {
      method: "POST",
      headers: { ...(typeof getAuthHeaders === "function" ? getAuthHeaders() : {}) }
    });
    cachedNotifications = [];
    renderNotificationsList();
  } catch (e) {
    console.warn("Clear all notifications failed:", e);
  }
}
window.clearAllNotifications = clearAllNotifications;

async function openNotificationRoute(route, id) {
  await toggleNotificationRead(id, true);
  const drawer = document.getElementById("topbar-notif-drawer");
  if (drawer) drawer.classList.add("hidden");
  if (route === "executive" && typeof switchPortalView === "function") {
    switchPortalView("executive");
  } else if (typeof navigateTo === "function") {
    navigateTo(route);
  } else {
    window.location.hash = `#/${route}`;
  }
}
window.openNotificationRoute = openNotificationRoute;

// =============================================================================
// CENTRAL NOTIFICATION SYSTEM END
// =============================================================================
function toggleTopbarDropdown(e) {
  if (e) e.stopPropagation();
  const menu = document.getElementById("topbar-user-dropdown-menu");
  const chevron = document.getElementById("topbar-user-chevron");
  const navMenu = document.getElementById("nav-user-dropdown-menu");
  const navChevron = document.getElementById("nav-user-chevron");

  if (navMenu) navMenu.classList.add("hidden");
  if (navChevron) navChevron.classList.remove("rotate-180");

  if (!menu) return;
  const isClosed = menu.classList.contains("hidden");
  if (isClosed) {
    menu.classList.remove("hidden");
    if (chevron) chevron.classList.add("rotate-180");
  } else {
    menu.classList.add("hidden");
    if (chevron) chevron.classList.remove("rotate-180");
  }
}

function closeAllUserDropdowns() {
  const navMenu = document.getElementById("nav-user-dropdown-menu");
  const navChevron = document.getElementById("nav-user-chevron");
  const topbarMenu = document.getElementById("topbar-user-dropdown-menu");
  const topbarChevron = document.getElementById("topbar-user-chevron");
  const notifDrawer = document.getElementById("topbar-notif-drawer");

  if (navMenu) navMenu.classList.add("hidden");
  if (navChevron) navChevron.classList.remove("rotate-180");
  if (topbarMenu) topbarMenu.classList.add("hidden");
  if (topbarChevron) topbarChevron.classList.remove("rotate-180");
  if (notifDrawer) notifDrawer.classList.add("hidden");
}

window.addEventListener("click", (e) => {
  const navContainer = document.getElementById("nav-user-dropdown-container");
  const topbarContainer = document.getElementById("topbar-user-dropdown-container");
  const notifContainer = document.getElementById("topbar-notif-container");
  const notifDrawer = document.getElementById("topbar-notif-drawer");
  if (notifContainer && notifDrawer && !notifContainer.contains(e.target)) {
    notifDrawer.classList.add("hidden");
  }
  if (navContainer && !navContainer.contains(e.target) &&
      topbarContainer && !topbarContainer.contains(e.target)) {
    closeAllUserDropdowns();
  }
});

function showProfileAlert(msg, type = "error") {
  const alertBox = document.getElementById("profile-status-alert");
  if (!alertBox) return;
  alertBox.classList.remove("hidden", "bg-red-50", "text-red-800", "border-red-200", "bg-emerald-50", "text-emerald-800", "bg-amber-50", "text-amber-900", "border-amber-200");
  if (type === "error") {
    alertBox.className = "p-3.5 rounded-xl text-xs mb-4 bg-red-50 text-red-800 border border-red-200 font-semibold";
  } else if (type === "warning") {
    alertBox.className = "p-3.5 rounded-xl text-xs mb-4 bg-amber-50 text-amber-900 border border-amber-300 font-semibold";
  } else {
    alertBox.className = "p-3.5 rounded-xl text-xs mb-4 bg-emerald-50 text-emerald-800 border border-emerald-200 font-semibold";
  }
  alertBox.innerHTML = msg;
}

function hideProfileAlert() {
  const alertBox = document.getElementById("profile-status-alert");
  if (alertBox) alertBox.classList.add("hidden");
}

async function loadMemberProfile(memberId) {
  try {
    const res = await fetch(`${API_BASE_URL}/members/${memberId}/profile`);
    if (!res.ok) throw new Error("Failed to load profile");
    const data = await res.json();
    const member = data.member || {};
    const nok = data.next_of_kin || {};
    const percent = data.kyc_completion_percent || 0;
    const breakdown = data.kyc_breakdown || {};

    // 1. Score & Progress Bar
    const percentBadge = document.getElementById("kyc-percent-badge");
    const progressFill = document.getElementById("kyc-progress-fill");
    if (percentBadge) percentBadge.textContent = `${percent}% COMPLETE`;
    if (progressFill) progressFill.style.width = `${percent}%`;

    // 2. Pillars Breakdown
    updatePillarUI("pillar-personal", breakdown.personal);
    updatePillarUI("pillar-nin", breakdown.id_verification);
    updatePillarUI("pillar-contact", breakdown.contact);
    updatePillarUI("pillar-photo", breakdown.passport_photo);
    updatePillarUI("pillar-bank", breakdown.banking);
    updatePillarUI("pillar-nok", breakdown.next_of_kin);

    // 3. Populate Form Inputs
    const fullNameInput = document.getElementById("profile-full-name");
    if (fullNameInput) fullNameInput.value = member.full_name || "";

    const dobInput = document.getElementById("profile-dob");
    if (dobInput) dobInput.value = member.date_of_birth ? member.date_of_birth.split("T")[0] : "";

    const genderInput = document.getElementById("profile-gender");
    if (genderInput) genderInput.value = member.gender || "";

    const maritalInput = document.getElementById("profile-marital-status");
    if (maritalInput) maritalInput.value = member.marital_status || "";

    const occInput = document.getElementById("profile-occupation");
    if (occInput) occInput.value = member.occupation || "";

    const ninInput = document.getElementById("profile-nin");
    if (ninInput) ninInput.value = member.national_id_nin || "";

    const bvnInput = document.getElementById("profile-bvn");
    if (bvnInput) bvnInput.value = member.bvn || "";

    const codeInput = document.getElementById("profile-member-code");
    if (codeInput) codeInput.value = member.member_code || "";

    const emailInput = document.getElementById("profile-email");
    if (emailInput) emailInput.value = member.email || "";

    const phoneInput = document.getElementById("profile-phone");
    if (phoneInput) phoneInput.value = member.phone_number || "";

    const addrInput = document.getElementById("profile-address");
    if (addrInput) addrInput.value = member.residential_address || "";

    const bankNameInput = document.getElementById("profile-bank-name");
    if (bankNameInput) bankNameInput.value = member.bank_name || "";

    await loadVerifyMeBanks();
    const bankCodeInput = document.getElementById("profile-bank-code");
    if (bankCodeInput && member.bank_name) {
      const matched = cachedBanks.find(b => b.name.toLowerCase() === member.bank_name.toLowerCase());
      if (matched) bankCodeInput.value = matched.code;
    }

    const bankAccNumInput = document.getElementById("profile-bank-account-num");
    if (bankAccNumInput) bankAccNumInput.value = member.bank_account_number || "";

    const bankAccNameInput = document.getElementById("profile-bank-account-name");
    if (bankAccNameInput) bankAccNameInput.value = member.bank_account_name || "";

    const nokNameInput = document.getElementById("profile-nok-name");
    if (nokNameInput) nokNameInput.value = nok.full_name || "";

    const nokRelInput = document.getElementById("profile-nok-rel");
    if (nokRelInput) nokRelInput.value = nok.relationship || "";

    const nokPhoneInput = document.getElementById("profile-nok-phone");
    if (nokPhoneInput) nokPhoneInput.value = nok.phone_number || "";

    const nokAddrInput = document.getElementById("profile-nok-address");
    if (nokAddrInput) nokAddrInput.value = nok.residential_address || "";

    // 4. Passport Photograph
    const photoPreview = document.getElementById("profile-photo-preview");
    const photoPlaceholder = document.getElementById("profile-photo-placeholder");
    const removeBtn = document.getElementById("btn-remove-photo");
    const hiddenBase64 = document.getElementById("profile-photo-base64");

    if (member.passport_photo) {
      if (photoPreview) {
        photoPreview.src = member.passport_photo;
        photoPreview.classList.remove("hidden");
      }
      if (photoPlaceholder) photoPlaceholder.classList.add("hidden");
      if (removeBtn) removeBtn.classList.remove("hidden");
      if (hiddenBase64) hiddenBase64.value = member.passport_photo;
    } else {
      if (photoPreview) photoPreview.classList.add("hidden");
      if (photoPlaceholder) photoPlaceholder.classList.remove("hidden");
      if (removeBtn) removeBtn.classList.add("hidden");
      if (hiddenBase64) hiddenBase64.value = "";
    }

    // 5. Active Pending Contact Modifications Alert
    const pendingBox = document.getElementById("modal-pending-contact-alert");
    const badgeEmail = document.getElementById("badge-email-pending");
    const badgePhone = document.getElementById("badge-phone-pending");
    const badgeAddr = document.getElementById("badge-address-pending");

    if (member.contact_change_status === "PENDING_APPROVAL") {
      if (pendingBox) pendingBox.classList.remove("hidden");
      const alertEmail = document.getElementById("pending-alert-email");
      const alertPhone = document.getElementById("pending-alert-phone");
      const alertAddr = document.getElementById("pending-alert-address");
      const alertDate = document.getElementById("pending-alert-date");

      if (alertEmail) alertEmail.textContent = member.pending_email || "(No change)";
      if (alertPhone) alertPhone.textContent = member.pending_phone || "(No change)";
      if (alertAddr) alertAddr.textContent = member.pending_address || "(No change)";
      if (alertDate) alertDate.textContent = member.contact_change_requested_at ? member.contact_change_requested_at.replace("T", " ").substring(0, 19) : "Pending";

      if (badgeEmail) {
        if (member.pending_email) badgeEmail.classList.remove("hidden");
        else badgeEmail.classList.add("hidden");
      }
      if (badgePhone) {
        if (member.pending_phone) badgePhone.classList.remove("hidden");
        else badgePhone.classList.add("hidden");
      }
      if (badgeAddr) {
        if (member.pending_address) badgeAddr.classList.remove("hidden");
        else badgeAddr.classList.add("hidden");
      }
    } else {
      if (pendingBox) pendingBox.classList.add("hidden");
      if (badgeEmail) badgeEmail.classList.add("hidden");
      if (badgePhone) badgePhone.classList.add("hidden");
      if (badgeAddr) badgeAddr.classList.add("hidden");
    }

    // Also update Cockpit widgets
    refreshMemberKYCAndPhoto();

  } catch (err) {
    console.error("Error loading member profile:", err);
    showProfileAlert("Could not load profile details from backend database.", "error");
  }
}

function updatePillarUI(pillarElementId, pillarData) {
  const el = document.getElementById(pillarElementId);
  if (!el) return;
  const statusSpan = el.querySelector(".pillar-status");

  if (pillarData && pillarData.status === "COMPLETE") {
    el.className = "p-2 rounded-lg kyc-pillar-complete flex items-center justify-between";
    if (statusSpan) {
      statusSpan.className = "pillar-status font-bold text-emerald-400";
      statusSpan.textContent = "✅ Complete";
    }
  } else {
    el.className = "p-2 rounded-lg kyc-pillar-pending flex items-center justify-between";
    if (statusSpan) {
      statusSpan.className = "pillar-status font-bold text-slate-400";
      statusSpan.textContent = "⚪ Pending";
    }
  }
}

function handlePassportPhotoUpload(event) {
  const file = event.target.files && event.target.files[0];
  if (!file) return;

  if (file.size > 3 * 1024 * 1024) {
    alert("Photograph exceeds the 3MB file size limit. Please upload an optimized passport image.");
    event.target.value = "";
    return;
  }

  const reader = new FileReader();
  reader.onload = function(e) {
    const base64Data = e.target.result;
    const hiddenInput = document.getElementById("profile-photo-base64");
    if (hiddenInput) hiddenInput.value = base64Data;

    const preview = document.getElementById("profile-photo-preview");
    const placeholder = document.getElementById("profile-photo-placeholder");
    const removeBtn = document.getElementById("btn-remove-photo");

    if (preview) {
      preview.src = base64Data;
      preview.classList.remove("hidden");
    }
    if (placeholder) placeholder.classList.add("hidden");
    if (removeBtn) removeBtn.classList.remove("hidden");
  };
  reader.readAsDataURL(file);
}

function removePassportPhoto() {
  const hiddenInput = document.getElementById("profile-photo-base64");
  const fileInput = document.getElementById("profile-photo-file");
  if (hiddenInput) hiddenInput.value = "";
  if (fileInput) fileInput.value = "";

  const preview = document.getElementById("profile-photo-preview");
  const placeholder = document.getElementById("profile-photo-placeholder");
  const removeBtn = document.getElementById("btn-remove-photo");

  if (preview) preview.classList.add("hidden");
  if (placeholder) placeholder.classList.remove("hidden");
  if (removeBtn) removeBtn.classList.add("hidden");
}

async function handleProfileSubmit(e) {
  if (e && e.preventDefault) e.preventDefault();
  if (!currentUser) return;

  const btn = document.getElementById("btn-save-profile");
  const origText = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = `<span>⏳</span><span>Saving to Database...</span>`;
  hideProfileAlert();

  const payload = {
    gender: document.getElementById("profile-gender").value || null,
    marital_status: document.getElementById("profile-marital-status").value || null,
    date_of_birth: document.getElementById("profile-dob").value || null,
    occupation: document.getElementById("profile-occupation").value || null,
    national_id_nin: document.getElementById("profile-nin").value.trim() || null,
    identification_number: document.getElementById("profile-nin").value.trim() || null,
    bvn: document.getElementById("profile-bvn").value.trim() || null,
    email: document.getElementById("profile-email").value.trim(),
    phone: document.getElementById("profile-phone").value.trim(),
    phone_number: document.getElementById("profile-phone").value.trim(),
    residential_address: document.getElementById("profile-address").value.trim(),
    bank_name: document.getElementById("profile-bank-name").value.trim() || null,
    bank_account_number: document.getElementById("profile-bank-account-num").value.trim() || null,
    bank_account_name: document.getElementById("profile-bank-account-name").value.trim() || null,
    passport_photo: (document.getElementById("profile-photo-base64") && document.getElementById("profile-photo-base64").value) || null,
    next_of_kin_name: document.getElementById("profile-nok-name").value.trim() || null,
    next_of_kin_relationship: document.getElementById("profile-nok-rel").value.trim() || null,
    next_of_kin_phone: document.getElementById("profile-nok-phone").value.trim() || null,
    next_of_kin_address: document.getElementById("profile-nok-address").value.trim() || null
  };

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/profile`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    const data = await res.json();

    if (!res.ok) {
      showProfileAlert(`⚠️ ${data.detail || "Failed to update profile."}`, "error");
      btn.disabled = false;
      btn.innerHTML = origText;
      return;
    }

    // Success Handling
    let successMsg = `✅ <strong>Profile saved.</strong> KYC completion: <strong>${data.kyc_completion_percent}%</strong>.`;
    if (data.contact_changes_pending) {
      successMsg += `<div class="mt-2 text-[11px] p-2 bg-amber-100/60 rounded border border-amber-300 text-amber-950 font-normal">
        <strong>⚖️ Dual Sign-Off:</strong> Changes to <em>${data.pending_fields.join(", ")}</em> need approval by the President and General Secretary before going live.
      </div>`;
      showProfileAlert(successMsg, "warning");
    } else {
      showProfileAlert(successMsg, "success");
    }

    // Reload profile modal and cockpit UI
    loadMemberProfile(currentUser.id);

  } catch (err) {
    console.error("Profile submit error:", err);
    showProfileAlert("Network/Server error: Could not reach the backend API server.", "error");
  } finally {
    btn.disabled = false;
    btn.innerHTML = origText;
  }
}

// -----------------------------------------------------------------------------
// 10B. VERIFYME NG BANK LOOKUP & NUBAN ACCOUNT NAME RESOLUTION
// -----------------------------------------------------------------------------
const BANK_FORM_MAP = {
  "profile": {
    name: "profile-bank-name",
    code: "profile-bank-code",
    list: "profile-bank-list",
    accNum: "profile-bank-account-num",
    accName: "profile-bank-account-name",
    status: "profile-account-verify-status"
  },
  "admin-add": {
    name: "admin-add-bank-name",
    code: "admin-add-bank-code",
    list: "admin-add-bank-list",
    accNum: "admin-add-bank-acc-num",
    accName: "admin-add-bank-acc-name",
    status: "admin-add-account-verify-status"
  },
  "admin-edit": {
    name: "admin-edit-bank-name",
    code: "admin-edit-bank-code",
    list: "admin-edit-bank-list",
    accNum: "admin-edit-bank-acc-num",
    accName: "admin-edit-bank-acc-name",
    status: "admin-edit-account-verify-status"
  }
};

async function loadVerifyMeBanks(force = false) {
  if (banksLoaded && !force && cachedBanks.length > 0) return cachedBanks;
  try {
    const res = await fetch(`${API_BASE_URL}/verifyme/banks`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      console.warn("Could not load bank list:", err.detail || res.statusText);
      return cachedBanks;
    }
    const data = await res.json();
    cachedBanks = (data.data || []).sort((a, b) => a.name.localeCompare(b.name));
    banksLoaded = true;
    return cachedBanks;
  } catch (err) {
    console.warn("Bank list fetch error:", err);
    return cachedBanks;
  }
}

function getBankFormIds(prefix) {
  return BANK_FORM_MAP[prefix] || null;
}

async function showBankList(prefix) {
  const ids = getBankFormIds(prefix);
  if (!ids) return;
  const listEl = document.getElementById(ids.list);
  if (!listEl) return;

  if (!banksLoaded) {
    await loadVerifyMeBanks();
  }

  const input = document.getElementById(ids.name);
  const query = (input ? input.value : "").toLowerCase().trim();
  renderBankList(prefix, query);
  listEl.classList.remove("hidden");
}

function hideBankList(prefix) {
  const ids = getBankFormIds(prefix);
  if (!ids) return;
  const listEl = document.getElementById(ids.list);
  if (listEl) listEl.classList.add("hidden");
}

function filterBankList(prefix) {
  const ids = getBankFormIds(prefix);
  if (!ids) return;
  const input = document.getElementById(ids.name);
  const listEl = document.getElementById(ids.list);
  if (!input || !listEl) return;

  const query = input.value.toLowerCase().trim();
  renderBankList(prefix, query);
  listEl.classList.remove("hidden");
}

function renderBankList(prefix, query) {
  const ids = getBankFormIds(prefix);
  if (!ids) return;
  const listEl = document.getElementById(ids.list);
  if (!listEl) return;

  let banks = cachedBanks.slice();

  if (query.length >= 1) {
    const q = query;
    banks = banks.filter(b => {
      const name = b.name.toLowerCase();
      return name.startsWith(q) || name.includes(q);
    });
  }

  if (banks.length === 0) {
    listEl.innerHTML = `<div class="p-3 text-xs text-slate-400 text-center">${query ? "No banks match your search." : "Loading banks..."}</div>`;
    return;
  }

  const maxShow = query.length >= 3 ? banks.length : Math.min(banks.length, 50);
  const shown = banks.slice(0, maxShow);

  listEl.innerHTML = shown.map(b => {
    const typeLabel = b.type === "microfinance" ? " (MFB)" : "";
    return `<div class="bank-option px-3 py-2 text-xs hover:bg-amber-50 cursor-pointer border-b border-slate-100"
      onmousedown="selectBank('${prefix}', '${escapeAttr(b.name)}', '${escapeAttr(b.code)}')">
      <span class="font-bold text-slate-800">${escapeHtml(b.name)}</span>
      <span class="text-slate-400 font-mono ml-1">[${b.code}]</span>
      <span class="text-emerald-600 text-[10px] ml-1">${typeLabel}</span>
    </div>`;
  }).join("");

  if (banks.length > maxShow) {
    listEl.innerHTML += `<div class="p-2 text-[10px] text-slate-400 text-center bg-slate-50">...and ${banks.length - maxShow} more. Type 3+ letters to narrow.</div>`;
  }
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

function escapeAttr(str) {
  return String(str).replace(/'/g, "\\'").replace(/"/g, "&quot;");
}

function selectBank(prefix, bankName, bankCode) {
  const ids = getBankFormIds(prefix);
  if (!ids) return;
  const nameInput = document.getElementById(ids.name);
  const codeInput = document.getElementById(ids.code);
  if (nameInput) nameInput.value = bankName;
  if (codeInput) codeInput.value = bankCode;
  hideBankList(prefix);
}

async function verifyAccountName(prefix) {
  const ids = getBankFormIds(prefix);
  if (!ids) return;

  const bankNameInput = document.getElementById(ids.name);
  const bankCodeInput = document.getElementById(ids.code);
  const accNumInput = document.getElementById(ids.accNum);
  const accNameInput = document.getElementById(ids.accName);
  const statusEl = document.getElementById(ids.status);

  const bankName = bankNameInput ? bankNameInput.value.trim() : "";
  const bankCode = bankCodeInput ? bankCodeInput.value.trim() : "";
  const accountNumber = accNumInput ? accNumInput.value.trim() : "";

  if (!bankName) {
    setVerifyStatus(statusEl, "Please select a bank from the list first.", "error");
    return;
  }
  if (!bankCode) {
    const matched = cachedBanks.find(b => b.name.toLowerCase() === bankName.toLowerCase());
    if (matched) {
      if (bankCodeInput) bankCodeInput.value = matched.code;
    } else {
      setVerifyStatus(statusEl, "Please select a bank from the dropdown list to get its code.", "error");
      return;
    }
  }
  if (!accountNumber || accountNumber.length !== 10 || !/^\d+$/.test(accountNumber)) {
    setVerifyStatus(statusEl, "Please enter a valid 10-digit NUBAN account number.", "error");
    return;
  }

  const finalCode = (bankCodeInput ? bankCodeInput.value : "") || bankCode;
  setVerifyStatus(statusEl, "⏳ Verifying account name with your bank...", "info");

  try {
    const res = await fetch(`${API_BASE_URL}/verifyme/account?bank_code=${encodeURIComponent(finalCode)}&account_number=${encodeURIComponent(accountNumber)}`);
    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      setVerifyStatus(statusEl, `⚠️ ${data.detail || "Account verification failed."}`, "error");
      return;
    }

    const accName = (data.data && data.data.account_name) || "";
    if (accName && accNameInput) {
      accNameInput.value = accName.toUpperCase();
      setVerifyStatus(statusEl, `✅ Account verified: <strong>${escapeHtml(accName.toUpperCase())}</strong>`, "success");
    } else {
      setVerifyStatus(statusEl, "⚠️ No account name returned. Please check the account number.", "error");
    }
  } catch (err) {
    console.error("Account verification error:", err);
    setVerifyStatus(statusEl, "⚠️ Network error: Could not reach the verification service.", "error");
  }
}

function setVerifyStatus(el, msg, type) {
  if (!el) return;
  el.classList.remove("hidden", "text-red-600", "text-emerald-600", "text-slate-500", "text-amber-600");
  if (type === "error") el.className = "text-[11px] text-red-600 font-semibold mt-1";
  else if (type === "success") el.className = "text-[11px] text-emerald-600 font-semibold mt-1";
  else el.className = "text-[11px] text-amber-600 font-semibold mt-1";
  el.innerHTML = msg;
}

// -----------------------------------------------------------------------------
// 11. EXECUTIVE GOVERNANCE: STATUTORY CONTACT REVIEW QUEUE
// -----------------------------------------------------------------------------
async function loadPendingContactChanges() {
  const tbodySec = document.getElementById("pending-contact-tbody");
  const tbodyPres = document.getElementById("pending-contact-pres-tbody");

  try {
    const res = await fetch(`${API_BASE_URL}/admin/pending-contact-changes`);
    if (!res.ok) throw new Error("Failed to load queue");
    const items = await res.json();

    const badgeSec = document.getElementById("tab-sec-contact-badge");
    const badgePres = document.getElementById("tab-pres-contact-badge");
    if (badgeSec) badgeSec.textContent = items.length;
    if (badgePres) badgePres.textContent = items.length;

    const renderContent = (isPres) => {
      if (!items || items.length === 0) {
        return `<tr><td colspan="6" class="p-4 text-center text-slate-400">✅ No pending contact changes.</td></tr>`;
      }

      return items.map(item => {
        const fields = [];
        let currVal = [];
        let propVal = [];

        if (item.pending_email) {
          fields.push("Email");
          currVal.push(`<div><strong>Email:</strong> ${item.current_email || 'None'}</div>`);
          propVal.push(`<div><strong>Email:</strong> <span class="diff-new">${item.pending_email}</span></div>`);
        }
        if (item.pending_phone) {
          fields.push("Phone");
          currVal.push(`<div><strong>Phone:</strong> ${item.current_phone || 'None'}</div>`);
          propVal.push(`<div><strong>Phone:</strong> <span class="diff-new">${item.pending_phone}</span></div>`);
        }
        if (item.pending_address) {
          fields.push("Address");
          currVal.push(`<div><strong>Address:</strong> ${item.current_address || 'None'}</div>`);
          propVal.push(`<div><strong>Address:</strong> <span class="diff-new">${item.pending_address}</span></div>`);
        }
        if (item.pending_bank_account_number || item.pending_bank_name || item.pending_bank_account_name) {
          fields.push("Bank Account");
          currVal.push(`<div><strong>Bank:</strong> ${item.current_bank_name || 'None'} (${item.current_bank_account_number || 'None'})</div>`);
          propVal.push(`<div><strong>Bank:</strong> <span class="diff-new">${item.pending_bank_name || item.current_bank_name || ''} (${item.pending_bank_account_number || item.current_bank_account_number || ''})</span></div>`);
        }

        const rawDate = item.contact_change_requested_at || item.requested_at;
        const dateStr = rawDate ? String(rawDate).replace("T", " ").substring(0, 16) : "Recent";
        const roleLabel = isPres ? "Presidential Dual Sign-Off" : "Secretariat Authorization";

        return `
          <tr class="hover:bg-slate-50 transition border-b border-slate-100">
            <td class="p-3">
              <span class="font-mono font-bold text-slate-800 block">${item.member_code}</span>
              <span class="font-bold text-wmcNavy-950">${item.full_name}</span>
            </td>
            <td class="p-3">
              <span class="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">${fields.join(", ")}</span>
            </td>
            <td class="p-3 text-[11px] text-slate-600">${currVal.join("")}</td>
            <td class="p-3 text-[11px]">${propVal.join("")}</td>
            <td class="p-3 text-[11px] text-slate-400 font-mono">${dateStr}</td>
            <td class="p-3 text-right space-x-1">
              <button onclick="approveContactChange(${item.id})" class="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[10px] transition shadow-sm" title="${roleLabel}">
                ✅ Approve &amp; Activate
              </button>
              <button onclick="rejectContactChange(${item.id})" class="px-2.5 py-1.5 rounded-lg bg-slate-200 hover:bg-red-100 hover:text-red-700 text-slate-700 font-bold text-[10px] transition">
                ❌ Reject
              </button>
            </td>
          </tr>
        `;
      }).join("");
    };

    if (tbodySec) tbodySec.innerHTML = renderContent(false);
    if (tbodyPres) tbodyPres.innerHTML = renderContent(true);

  } catch (err) {
    console.warn("Could not load contact changes queue:", err);
    if (tbodySec) tbodySec.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-slate-400">Could not retrieve queue from backend.</td></tr>`;
    if (tbodyPres) tbodyPres.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-slate-400">Could not retrieve queue from backend.</td></tr>`;
  }
}

async function approveContactChange(memberId) {
  if (!confirm(`Approve these contact changes and update the member record?`)) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/approve-contact-change`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        member_id: memberId,
        officer_id: currentUser ? currentUser.id : 1
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert(`✅ Success: ${data.message}`);
      loadPendingContactChanges();
      loadExecMembersRegistry();
      if (currentUser && currentUser.id === memberId) {
        loadAuthenticatedMember();
        loadMemberProfile(currentUser.id);
      }
    } else {
      alert(`⚠️ Error: ${data.detail || "Approval failed."}`);
    }
  } catch (err) {
    alert("Connection error occurred while approving contact changes.");
  }
}

async function rejectContactChange(memberId) {
  const reason = prompt("Please provide a reason for rejecting this contact modification request:");
  if (reason === null) return; // User pressed Cancel

  try {
    const res = await fetch(`${API_BASE_URL}/admin/reject-contact-change`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        member_id: memberId,
        officer_id: currentUser ? currentUser.id : 1,
        reason: reason || "Rejected by Secretariat"
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert(`✅ Contact change rejected: ${data.message}`);
      loadPendingContactChanges();
      if (currentUser && currentUser.id === memberId) {
        loadAuthenticatedMember();
        loadMemberProfile(currentUser.id);
      }
    } else {
      alert(`⚠️ Error: ${data.detail || "Rejection failed."}`);
    }
  } catch (err) {
    alert("Connection error occurred while rejecting contact changes.");
  }
}

// =============================================================================
// DYNAMIC TARGET SAVINGS LEDGERS (VOLUNTARY GOAL SAVINGS)
// =============================================================================

const TARGET_CATEGORY_META = {
  BIRTHDAY: { icon: "🎂", label: "Birthday Target", badgeBg: "bg-pink-100 text-pink-800 border-pink-200", barColor: "from-pink-500 to-rose-500", defaultTitle: "Birthday Celebration Target" },
  CHRISTMAS: { icon: "🎄", label: "Christmas Target", badgeBg: "bg-red-100 text-red-800 border-red-200", barColor: "from-red-500 to-emerald-600", defaultTitle: "Christmas & End of Year Celebration Target" },
  ILEYA: { icon: "🐑", label: "Ileya Target", badgeBg: "bg-amber-100 text-amber-800 border-amber-200", barColor: "from-amber-500 to-yellow-600", defaultTitle: "Eid-el-Kabir (Ileya) Celebration Target" },
  BUILDING: { icon: "🏗️", label: "Building Target", badgeBg: "bg-sky-100 text-sky-800 border-sky-200", barColor: "from-sky-500 to-blue-600", defaultTitle: "Property & Building Construction Target" },
  PILGRIMAGE: { icon: "✈️", label: "Pilgrimage Target (Hajj & Jerusalem)", badgeBg: "bg-indigo-100 text-indigo-800 border-indigo-200", barColor: "from-indigo-500 to-purple-600", defaultTitle: "Holy Pilgrimage Target (Hajj & Jerusalem)" },
  EDUCATION: { icon: "🎓", label: "Education Target", badgeBg: "bg-blue-100 text-blue-800 border-blue-200", barColor: "from-blue-600 to-cyan-500", defaultTitle: "Education & Professional Tuition Target" },
  OTHERS: { icon: "🎯", label: "Others", badgeBg: "bg-slate-100 text-slate-800 border-slate-200", barColor: "from-teal-500 to-emerald-600", defaultTitle: "Special Target Savings" }
};

let cachedMemberTargets = [];

function handleTargetTypeChange(type) {
  const meta = TARGET_CATEGORY_META[type];
  const titleInput = document.getElementById("target-title-input");
  if (meta && titleInput && !titleInput.value) {
    const curYear = new Date().getFullYear();
    const nextYear = curYear + 1;
    if (type === "ILEYA" || type === "BIRTHDAY") {
      titleInput.value = `${nextYear} ${meta.defaultTitle}`;
    } else if (type === "CHRISTMAS") {
      titleInput.value = `${curYear} ${meta.defaultTitle}`;
    } else {
      titleInput.value = meta.defaultTitle;
    }
  }
}

function openCreateTargetSavingsModal() {
  const modal = document.getElementById("modal-create-target-savings");
  if (!modal) return;
  const alertEl = document.getElementById("create-target-alert");
  if (alertEl) alertEl.classList.add("hidden");

  // Set minimum maturity date to tomorrow
  const dateInput = document.getElementById("target-maturity-date");
  if (dateInput) {
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    const minStr = tomorrow.toISOString().split("T")[0];
    dateInput.min = minStr;
    if (!dateInput.value) {
      // Default suggested maturity: 6 months out
      const defDate = new Date();
      defDate.setMonth(defDate.getMonth() + 6);
      dateInput.value = defDate.toISOString().split("T")[0];
    }
  }

  modal.classList.remove("hidden");
}

function closeCreateTargetSavingsModal() {
  const modal = document.getElementById("modal-create-target-savings");
  if (modal) modal.classList.add("hidden");
}

async function handleCreateTargetSavingsSubmit(event) {
  event.preventDefault();
  const alertEl = document.getElementById("create-target-alert");
  const submitBtn = document.getElementById("btn-submit-create-target");

  const targetType = document.getElementById("target-type-select").value;
  const title = document.getElementById("target-title-input").value.trim();
  const targetAmount = parseFloat(document.getElementById("target-amount-input").value || "0");
  const maturityDate = document.getElementById("target-maturity-date").value;
  const initialDeposit = parseFloat(document.getElementById("target-initial-deposit").value || "0");
  const autoSave = parseFloat(document.getElementById("target-auto-save").value || "0");
  const paymentMethod = document.getElementById("target-payment-method").value;

  if (!currentUser) {
    alert("Please sign in to create a Target Savings Ledger.");
    return;
  }

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = "Creating Target Ledger...";
  }

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/target-savings`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target_type: targetType,
        title: title,
        target_amount: targetAmount,
        maturity_date: maturityDate,
        initial_deposit: initialDeposit,
        auto_save_amount: autoSave,
        payment_method: paymentMethod
      })
    });

    const data = await res.json();
    if (res.ok) {
      if (alertEl) {
        alertEl.className = "p-3.5 rounded-xl text-xs mb-4 bg-emerald-50 text-emerald-900 border border-emerald-200";
        alertEl.textContent = `✅ Success: Target Savings Ledger '${data.title}' created!`;
        alertEl.classList.remove("hidden");
      }
      setTimeout(() => {
        closeCreateTargetSavingsModal();
        loadMemberTargetSavings();
        loadAuthenticatedMember();
      }, 1000);
    } else {
      if (alertEl) {
        alertEl.className = "p-3.5 rounded-xl text-xs mb-4 bg-red-50 text-red-900 border border-red-200";
        alertEl.textContent = `⚠️ Error: ${data.detail || "Failed to create target ledger."}`;
        alertEl.classList.remove("hidden");
      }
    }
  } catch (err) {
    if (alertEl) {
      alertEl.className = "p-3.5 rounded-xl text-xs mb-4 bg-red-50 text-red-900 border border-red-200";
      alertEl.textContent = "⚠️ Network error: Could not reach backend server.";
      alertEl.classList.remove("hidden");
    }
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Create Target Ledger →";
    }
  }
}

async function loadMemberTargetSavings() {
  if (!currentUser || currentUser.is_admin_only) return;
  const container = document.getElementById("target-savings-container");
  if (!container) return;

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/target-savings`);
    if (!res.ok) throw new Error("Could not fetch target savings");
    const data = await res.json();

    const summary = data.summary || {};
    cachedMemberTargets = data.targets || [];

    // Update Summary Header Widgets
    const statTotal = document.getElementById("stat-target-total");
    const statGoal = document.getElementById("stat-target-goal");
    const statProgress = document.getElementById("stat-target-progress-overall");
    const statActive = document.getElementById("stat-target-active-count");
    const statMatured = document.getElementById("stat-target-matured-count");

    if (statTotal) statTotal.textContent = "₦" + (summary.total_target_savings || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
    if (statGoal) statGoal.textContent = "₦" + (summary.total_target_goal || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
    if (statProgress) statProgress.textContent = `${summary.overall_completion_rate || 0}% Goal Achieved`;
    if (statActive) statActive.textContent = summary.active_targets_count || 0;
    if (statMatured) statMatured.textContent = summary.matured_targets_count || 0;

    // Mirror to Dashboard Target Quick Card & Sidebar Badge
    const dashTargetTotal = document.getElementById("dash-stat-target-total");
    const dashTargetActive = document.getElementById("dash-stat-target-active");
    const dashTargetMatured = document.getElementById("dash-stat-target-matured");
    const sidebarTargetsBadge = document.getElementById("sidebar-targets-badge");

    if (dashTargetTotal) dashTargetTotal.textContent = "₦" + (summary.total_target_savings || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
    if (dashTargetActive) dashTargetActive.textContent = `${summary.active_targets_count || 0} Active`;
    if (dashTargetMatured) dashTargetMatured.textContent = `${summary.matured_targets_count || 0} Ready`;

    if (sidebarTargetsBadge) {
      const activeCount = summary.active_targets_count || 0;
      sidebarTargetsBadge.textContent = activeCount;
      if (activeCount > 0) sidebarTargetsBadge.classList.remove("hidden");
      else sidebarTargetsBadge.classList.add("hidden");
    }

    if (cachedMemberTargets.length === 0) {
      container.innerHTML = `
        <div class="col-span-full py-12 px-6 text-center bg-slate-50/70 rounded-3xl border-2 border-dashed border-slate-200">
          <div class="text-4xl mb-3">🎯</div>
          <h4 class="text-base font-bold text-slate-800">No Target Savings Ledgers Yet</h4>
          <p class="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-5">
            Voluntary target savings empower you to plan ahead for birthdays, festivals (Christmas, Ileya), real estate building, pilgrimages, and tuition. Funds are strictly segregated and 100% withdrawable at maturity.
          </p>
          <button type="button" onclick="openCreateTargetSavingsModal()" class="px-5 py-2.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-700 hover:from-emerald-500 hover:to-teal-600 text-white font-bold text-xs shadow-md transition">
            ➕ Create Your First Target Ledger
          </button>
        </div>
      `;
      return;
    }

    let cardsHtml = "";
    cachedMemberTargets.forEach(tgt => {
      const meta = TARGET_CATEGORY_META[tgt.target_type] || TARGET_CATEGORY_META.OTHERS;
      const progress = tgt.progress_percent || 0;
      const curBal = tgt.current_balance || 0;
      const goalAmt = tgt.target_amount || 0;
      const isMatured = tgt.is_matured;
      const isWithdrawn = tgt.status === "WITHDRAWN";

      let statusBadge = "";
      let actionButtons = "";

      if (isWithdrawn) {
        statusBadge = `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-slate-100 text-slate-600 border border-slate-200">✅ Fully Withdrawn</span>`;
        actionButtons = `<div class="text-center py-2 text-xs font-semibold text-slate-400 bg-slate-50 rounded-xl border border-slate-100">🎉 Financial Goal Completed &amp; Paid Out</div>`;
      } else if (isMatured) {
        statusBadge = `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-amber-400 text-slate-950 border border-amber-500 shadow-sm animate-pulse">🎉 Matured &bull; Unlocked</span>`;
        actionButtons = `
          <div class="grid grid-cols-2 gap-2">
            <button type="button" onclick="openDepositTargetSavingsModal(${tgt.id})" class="py-2.5 px-3 rounded-xl border border-slate-300 hover:bg-slate-50 text-slate-700 font-bold text-xs transition">
              ➕ Top Up
            </button>
            <button type="button" onclick="openWithdrawTargetSavingsModal(${tgt.id})" class="py-2.5 px-3 rounded-xl bg-gradient-to-r from-amber-600 to-amber-700 hover:from-amber-500 hover:to-amber-600 text-white font-black text-xs shadow-md transition flex items-center justify-center gap-1">
              <span>💰 Withdraw</span>
            </button>
          </div>
        `;
      } else {
        statusBadge = `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-blue-100 text-blue-800 border border-blue-200">⏳ Active &bull; ${tgt.days_remaining} Days Left</span>`;
        const escapedTitle = (tgt.title || 'Goal').replace(/'/g, "\\'");
        actionButtons = `
          <div class="space-y-2">
            <div class="grid grid-cols-2 gap-2">
              <button type="button" onclick="openDepositTargetSavingsModal(${tgt.id})" class="py-2.5 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs shadow-sm transition">
                ➕ Top Up
              </button>
              <button type="button" disabled class="py-2.5 px-3 rounded-xl bg-slate-100 text-slate-400 font-bold text-xs cursor-not-allowed border border-slate-200" title="Locked until maturity date (${tgt.maturity_date})">
                🔒 Lock: ${tgt.maturity_date}
              </button>
            </div>
            ${curBal > 0 ? `
              <button type="button" onclick="openBreakTargetSavingsModal(${tgt.id}, '${escapedTitle}', ${curBal}, '${tgt.maturity_date}')" class="w-full py-2 px-3 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold text-xs border border-rose-200 transition shadow-xs flex items-center justify-center gap-1.5">
                <span>💔 Break Vault (10% Penalty)</span>
              </button>
            ` : ''}
          </div>
        `;
      }

      cardsHtml += `
        <div class="glass-panel p-5 rounded-3xl border border-slate-200 shadow-sm flex flex-col justify-between hover:shadow-md transition">
          <div>
            <!-- Header Badges -->
            <div class="flex items-center justify-between gap-2 mb-3">
              <span class="px-2.5 py-1 rounded-xl text-[10px] font-extrabold border ${meta.badgeBg} flex items-center gap-1.5 shadow-xs">
                <span>${meta.icon}</span>
                <span>${tgt.target_type_label}</span>
              </span>
              ${statusBadge}
            </div>

            <!-- Title -->
            <h4 class="font-bold text-base text-wmcNavy-950 mb-1 leading-snug">
              ${tgt.title}
            </h4>

            <!-- Balances -->
            <div class="flex items-baseline justify-between mt-3 mb-1">
              <span class="text-xs text-slate-500">Saved Balance:</span>
              <span class="font-mono text-xl font-black text-emerald-950">₦${curBal.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
            </div>

            <!-- Target Goal -->
            <div class="flex items-center justify-between text-[11px] text-slate-500 mb-2">
              <span>Goal: ₦${goalAmt.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
              <span class="font-bold text-blue-700">${progress}% Achieved</span>
            </div>

            <!-- Progress Bar -->
            <div class="w-full bg-slate-100 h-2.5 rounded-full overflow-hidden p-0.5 border border-slate-200 mb-4">
              <div class="bg-gradient-to-r ${meta.barColor} h-full rounded-full transition-all duration-500 shadow-xs" style="width: ${progress}%"></div>
            </div>

            <!-- Timeline & Auto-Save -->
            <div class="grid grid-cols-2 gap-2 text-[10px] p-2.5 bg-slate-50/80 rounded-xl border border-slate-200/80 mb-4">
              <div>
                <span class="text-slate-400 block uppercase font-sans">Created On:</span>
                <span class="font-mono font-semibold text-slate-700">${tgt.start_date}</span>
              </div>
              <div class="text-right">
                <span class="text-slate-400 block uppercase font-sans">Maturity Date:</span>
                <span class="font-mono font-bold text-blue-900">${tgt.maturity_date}</span>
              </div>
            </div>
          </div>

          <!-- Bottom Actions -->
          <div class="pt-2 border-t border-slate-100">
            ${actionButtons}
          </div>
        </div>
      `;
    });

    container.innerHTML = cardsHtml;

  } catch (err) {
    console.error("Error loading target savings:", err);
    container.innerHTML = `
      <div class="col-span-full py-8 text-center text-red-500 text-xs">
        Could not load target savings ledgers from backend database.
      </div>
    `;
  }
}

// --- BREAK TARGET SAVINGS MODAL HANDLERS (10% PENALTY) ---
function openBreakTargetSavingsModal(targetId, title, currentBalance, maturityDate) {
  const modal = document.getElementById("modal-break-target-savings");
  if (!modal) return;

  const idInput = document.getElementById("break-target-id");
  const titleEl = document.getElementById("break-target-title");
  const grossEl = document.getElementById("break-target-gross");
  const penaltyEl = document.getElementById("break-target-penalty");
  const payoutEl = document.getElementById("break-target-payout");
  const statusEl = document.getElementById("break-target-status");

  const gross = parseFloat(currentBalance) || 0;
  const penalty = Math.round(gross * 0.10 * 100) / 100;
  const payout = gross - penalty;

  if (idInput) idInput.value = targetId;
  if (titleEl) titleEl.textContent = title || "Target Goal";
  if (grossEl) grossEl.textContent = formatNaira(gross);
  if (penaltyEl) penaltyEl.textContent = `- ${formatNaira(penalty)}`;
  if (payoutEl) payoutEl.textContent = formatNaira(payout);
  if (statusEl) statusEl.classList.add("hidden");

  modal.classList.remove("hidden");
}
window.openBreakTargetSavingsModal = openBreakTargetSavingsModal;

function closeBreakTargetSavingsModal() {
  const modal = document.getElementById("modal-break-target-savings");
  if (modal) modal.classList.add("hidden");
}
window.closeBreakTargetSavingsModal = closeBreakTargetSavingsModal;

function toggleBreakTargetBankDetails() {
  const dest = document.getElementById("break-target-destination").value;
  const bankFields = document.getElementById("break-target-bank-fields");
  if (bankFields) {
    if (dest === "BANK") bankFields.classList.remove("hidden");
    else bankFields.classList.add("hidden");
  }
}
window.toggleBreakTargetBankDetails = toggleBreakTargetBankDetails;

async function handleBreakTargetSavingsSubmit(e) {
  e.preventDefault();
  const btn = document.getElementById("btn-break-target-submit");
  const statusEl = document.getElementById("break-target-status");
  const targetId = document.getElementById("break-target-id").value;
  const destination = document.getElementById("break-target-destination").value;

  let bankDetails = null;
  if (destination === "BANK") {
    bankDetails = {
      bank_name: document.getElementById("break-target-bank-name")?.value || "",
      account_number: document.getElementById("break-target-bank-acc")?.value || "",
      account_name: document.getElementById("break-target-bank-holder")?.value || ""
    };
    if (!bankDetails.account_number || bankDetails.account_number.length < 10) {
      if (statusEl) {
        statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-800 border border-red-200 block";
        statusEl.textContent = "⚠️ Please provide a valid 10-digit NUBAN account number.";
        statusEl.classList.remove("hidden");
      }
      return;
    }
  }

  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="animate-spin inline-block mr-2">↻</span> Liquidating Vault...`;
  }

  try {
    const memberId = (currentUser && currentUser.id) || 1;
    const res = await fetch(`${API_BASE_URL}/members/${memberId}/target-savings/${targetId}/break`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify({
        destination: destination,
        bank_name: bankDetails?.bank_name,
        account_number: bankDetails?.account_number,
        account_name: bankDetails?.account_name
      })
    });

    const data = await res.json();
    if (res.ok && data.status === "SUCCESS") {
      if (statusEl) {
        statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200 block";
        statusEl.textContent = `✓ ${data.message}`;
        statusEl.classList.remove("hidden");
      }
      setTimeout(async () => {
        closeBreakTargetSavingsModal();
        if (typeof loadMemberTargetSavings === "function") await loadMemberTargetSavings();
        if (typeof loadAuthenticatedMember === "function") await loadAuthenticatedMember();
        if (typeof loadMemberPassbookTransactions === "function") await loadMemberPassbookTransactions();
      }, 1500);
    } else {
      if (statusEl) {
        statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-800 border border-red-200 block";
        statusEl.textContent = `⚠️ Error: ${data.detail || data.message || "Could not withdraw target savings."}`;
        statusEl.classList.remove("hidden");
      }
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = `<span>💔</span><span>Confirm & Break Vault</span>`;
      }
    }
  } catch (err) {
    if (statusEl) {
      statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-800 border border-red-200 block";
      statusEl.textContent = `⚠️ Network error: ${err.message}`;
      statusEl.classList.remove("hidden");
    }
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<span>💔</span><span>Confirm & Break Vault</span>`;
    }
  }
}
window.handleBreakTargetSavingsSubmit = handleBreakTargetSavingsSubmit;

function openDepositTargetSavingsModal(targetId) {
  const target = cachedMemberTargets.find(t => t.id === targetId);
  if (!target) return;

  const modal = document.getElementById("modal-deposit-target-savings");
  if (!modal) return;

  const alertEl = document.getElementById("deposit-target-alert");
  if (alertEl) alertEl.classList.add("hidden");

  document.getElementById("deposit-target-id").value = target.id;
  document.getElementById("deposit-target-title-display").textContent = target.title;
  document.getElementById("deposit-target-balance-display").textContent = "₦" + (target.current_balance || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
  document.getElementById("deposit-target-goal-display").textContent = "₦" + (target.target_amount || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
  document.getElementById("deposit-target-date-display").textContent = `${target.maturity_date} (${target.days_remaining} days remaining)`;
  document.getElementById("deposit-target-amount").value = "";
  document.getElementById("deposit-target-narration").value = `Top-up for ${target.title}`;

  modal.classList.remove("hidden");
}

function closeDepositTargetSavingsModal() {
  const modal = document.getElementById("modal-deposit-target-savings");
  if (modal) modal.classList.add("hidden");
}

async function handleDepositTargetSavingsSubmit(event) {
  event.preventDefault();
  const alertEl = document.getElementById("deposit-target-alert");
  const submitBtn = document.getElementById("btn-submit-deposit-target");

  const targetId = document.getElementById("deposit-target-id").value;
  const amount = parseFloat(document.getElementById("deposit-target-amount").value || "0");
  const paymentMethod = document.getElementById("deposit-target-method").value;
  const narration = document.getElementById("deposit-target-narration").value.trim();

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = "Processing Deposit...";
  }

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/target-savings/${targetId}/deposit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        amount: amount,
        payment_method: paymentMethod,
        narration: narration
      })
    });

    const data = await res.json();
    if (res.ok) {
      if (alertEl) {
        alertEl.className = "p-3.5 rounded-xl text-xs mb-4 bg-emerald-50 text-emerald-900 border border-emerald-200";
        alertEl.textContent = `✅ Success: Deposited ₦${amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}! New balance: ₦${data.new_balance.toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
        alertEl.classList.remove("hidden");
      }
      setTimeout(() => {
        closeDepositTargetSavingsModal();
        loadMemberTargetSavings();
        loadAuthenticatedMember();
      }, 1000);
    } else {
      if (alertEl) {
        alertEl.className = "p-3.5 rounded-xl text-xs mb-4 bg-red-50 text-red-900 border border-red-200";
        alertEl.textContent = `⚠️ Error: ${data.detail || "Deposit failed."}`;
        alertEl.classList.remove("hidden");
      }
    }
  } catch (err) {
    if (alertEl) {
      alertEl.className = "p-3.5 rounded-xl text-xs mb-4 bg-red-50 text-red-900 border border-red-200";
      alertEl.textContent = "⚠️ Network error: Could not process deposit.";
      alertEl.classList.remove("hidden");
    }
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Confirm Deposit";
    }
  }
}

function openWithdrawTargetSavingsModal(targetId) {
  const target = cachedMemberTargets.find(t => t.id === targetId);
  if (!target) return;

  const modal = document.getElementById("modal-withdraw-target-savings");
  if (!modal) return;

  const alertEl = document.getElementById("withdraw-target-alert");
  if (alertEl) alertEl.classList.add("hidden");

  document.getElementById("withdraw-target-id").value = target.id;
  document.getElementById("withdraw-target-title-display").textContent = target.title;
  document.getElementById("withdraw-target-balance-display").textContent = "₦" + (target.current_balance || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
  document.getElementById("withdraw-target-date-display").textContent = `Matured on ${target.maturity_date}`;
  document.getElementById("withdraw-target-amount").value = target.current_balance || 0;
  document.getElementById("withdraw-target-amount").max = target.current_balance || 0;

  // Pre-fill member settlement bank from profile
  const bankNameInput = document.getElementById("withdraw-bank-name");
  const bankAccInput = document.getElementById("withdraw-bank-account");
  const bankHolderInput = document.getElementById("withdraw-bank-name-holder");

  if (bankNameInput) bankNameInput.value = (currentUser && currentUser.bank_name) || "Polaris Bank";
  if (bankAccInput) bankAccInput.value = (currentUser && currentUser.bank_account_number) || "";
  if (bankHolderInput) bankHolderInput.value = (currentUser && currentUser.bank_account_name) || (currentUser && currentUser.full_name) || "";

  modal.classList.remove("hidden");
}

function closeWithdrawTargetSavingsModal() {
  const modal = document.getElementById("modal-withdraw-target-savings");
  if (modal) modal.classList.add("hidden");
}

function setWithdrawAllTargetAmount() {
  const targetId = parseInt(document.getElementById("withdraw-target-id").value || "0");
  const target = cachedMemberTargets.find(t => t.id === targetId);
  if (target) {
    document.getElementById("withdraw-target-amount").value = target.current_balance || 0;
  }
}

async function handleWithdrawTargetSavingsSubmit(event) {
  event.preventDefault();
  const alertEl = document.getElementById("withdraw-target-alert");
  const submitBtn = document.getElementById("btn-submit-withdraw-target");

  const targetId = document.getElementById("withdraw-target-id").value;
  const amount = parseFloat(document.getElementById("withdraw-target-amount").value || "0");
  const bankName = document.getElementById("withdraw-bank-name").value.trim();
  const accountNum = document.getElementById("withdraw-bank-account").value.trim();
  const accountName = document.getElementById("withdraw-bank-name-holder").value.trim();

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = "Processing Bank Payout...";
  }

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/target-savings/${targetId}/withdraw`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        amount: amount,
        bank_name: bankName,
        account_number: accountNum,
        account_name: accountName
      })
    });

    const data = await res.json();
    if (res.ok) {
      if (alertEl) {
        alertEl.className = "p-3.5 rounded-xl text-xs mb-4 bg-emerald-50 text-emerald-900 border border-emerald-200";
        alertEl.textContent = `✅ Success: ${data.message}`;
        alertEl.classList.remove("hidden");
      }
      setTimeout(() => {
        closeWithdrawTargetSavingsModal();
        loadMemberTargetSavings();
        loadAuthenticatedMember();
      }, 1200);
    } else {
      if (alertEl) {
        alertEl.className = "p-3.5 rounded-xl text-xs mb-4 bg-red-50 text-red-900 border border-red-200";
        alertEl.textContent = `⚠️ Error: ${data.detail || "Withdrawal failed."}`;
        alertEl.classList.remove("hidden");
      }
    }
  } catch (err) {
    if (alertEl) {
      alertEl.className = "p-3.5 rounded-xl text-xs mb-4 bg-red-50 text-red-900 border border-red-200";
      alertEl.textContent = "⚠️ Network error: Could not process withdrawal.";
      alertEl.classList.remove("hidden");
    }
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Process Bank Payout →";
    }
  }
}

async function loadAdminTargetSavings() {
  const catGrid = document.getElementById("admin-target-categories-grid");
  const tbody = document.getElementById("admin-target-ledgers-tbody");
  if (!catGrid && !tbody) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/target-savings`);
    if (!res.ok) throw new Error("Could not fetch admin target savings");
    const data = await res.json();

    const totals = data.totals || {};
    const categories = data.by_category || [];
    const ledgers = data.ledgers || [];

    // Render Category Distribution Cards
    if (catGrid) {
      let catsHtml = "";
      categories.forEach(c => {
        const meta = TARGET_CATEGORY_META[c.target_type] || TARGET_CATEGORY_META.OTHERS;
        catsHtml += `
          <div class="p-3 rounded-2xl bg-slate-50 border border-slate-200 text-center">
            <span class="text-xl block mb-1">${meta.icon}</span>
            <span class="font-bold text-slate-800 text-[11px] block truncate">${c.label}</span>
            <span class="font-mono font-black text-emerald-800 text-xs block mt-1">₦${(c.total_balance || 0).toLocaleString(undefined, { minimumFractionDigits: 0 })}</span>
            <span class="text-[10px] text-slate-400 block">${c.ledger_count} Ledgers</span>
          </div>
        `;
      });
      catGrid.innerHTML = catsHtml || `<div class="col-span-full py-4 text-center text-slate-400">No categories found.</div>`;
    }

    // Render All Society Target Ledgers Table
    if (tbody) {
      if (ledgers.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-slate-400">No target savings ledgers found in society registry.</td></tr>`;
        return;
      }

      let rowsHtml = "";
      ledgers.forEach(l => {
        const meta = TARGET_CATEGORY_META[l.target_type] || TARGET_CATEGORY_META.OTHERS;
        let stBadge = "";
        if (l.status === "MATURED") {
          stBadge = `<span class="px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-amber-400 text-slate-950">Matured</span>`;
        } else if (l.status === "WITHDRAWN") {
          stBadge = `<span class="px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-slate-200 text-slate-700">Withdrawn</span>`;
        } else {
          stBadge = `<span class="px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-emerald-100 text-emerald-800">Active</span>`;
        }

        rowsHtml += `
          <tr class="hover:bg-slate-50 transition text-xs">
            <td class="p-3">
              <span class="font-bold text-wmcNavy-950 block">${l.member_name}</span>
              <span class="font-mono text-[10px] text-amber-700 block">${l.member_code}</span>
            </td>
            <td class="p-3">
              <span class="font-bold text-slate-800 flex items-center gap-1">
                <span>${meta.icon}</span>
                <span>${l.title}</span>
              </span>
              <span class="text-[10px] text-slate-400 block">${l.target_type_label}</span>
            </td>
            <td class="p-3 font-mono font-semibold text-slate-700">
              ₦${(l.target_amount || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}
            </td>
            <td class="p-3 font-mono font-bold text-emerald-800">
              ₦${(l.current_balance || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}
            </td>
            <td class="p-3">
              <div class="flex items-center gap-1.5">
                <div class="w-16 bg-slate-100 h-2 rounded-full overflow-hidden border border-slate-200">
                  <div class="bg-gradient-to-r ${meta.barColor} h-full rounded-full" style="width: ${l.progress_percent}%"></div>
                </div>
                <span class="font-mono text-[10px] font-bold text-slate-600">${l.progress_percent}%</span>
              </div>
            </td>
            <td class="p-3 font-mono text-[11px] text-blue-900">
              ${l.maturity_date}
              <span class="text-[9px] text-slate-400 block">${l.days_remaining}d left</span>
            </td>
            <td class="p-3">
              ${stBadge}
            </td>
          </tr>
        `;
      });
      tbody.innerHTML = rowsHtml;
    }
  } catch (err) {
    console.error("Error loading admin target savings:", err);
    if (tbody) tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-red-500">Failed to load target savings registry.</td></tr>`;
  }
}

// =============================================================================
// GTSQUAD PAYMENT GATEWAY & DEDICATED VIRTUAL ACCOUNTS (DVA)
// =============================================================================

const DVA_KYC_FIELD_LABELS = {
  bvn: "BVN (Bank Verification Number)",
  date_of_birth: "Date of Birth",
  gender: "Gender",
  residential_address: "Residential Address",
  phone: "Phone Number",
  first_name: "Legal First Name",
  last_name: "Legal Surname",
};

function _isValidLiveNuban(acct) {
  const s = String(acct || "").trim();
  return /^\d{10}$/.test(s) && s !== "0000000000" && !s.startsWith("9926");
}

async function loadMemberDedicatedAccount(memberId, showGenerateFeedback = false) {
  if (!memberId) {
    if (currentUser && currentUser.id) memberId = currentUser.id;
    else return;
  }
  const container = document.getElementById("dva-container");
  if (currentUser && currentUser.is_admin_only) {
    if (container) container.classList.add("hidden");
    return;
  } else {
    if (container) container.classList.remove("hidden");
  }

  const lockedView = document.getElementById("dva-locked-view");
  const unlockedView = document.getElementById("dva-unlocked-view");
  const numEl = document.getElementById("dva-account-number");
  const bankEl = document.getElementById("dva-bank-name");
  const nameEl = document.getElementById("dva-account-name");
  const meterScore = document.getElementById("dva-compulsory-score");
  const meterBar = document.getElementById("dva-compulsory-progress-bar");
  const checklistEl = document.getElementById("dva-compulsory-checklist");
  const statusBadge = document.getElementById("dva-status-badge");
  const numberBadge = document.getElementById("dva-number-badge");
  const copyIcon = document.getElementById("dva-copy-icon");
  const copyText = document.getElementById("dva-copy-text");
  const warnBox = document.getElementById("dva-warning-box");
  const warnIcon = document.getElementById("dva-warning-icon");
  const warnText = document.getElementById("dva-warning-text");
  const genBtn = document.getElementById("dva-generate-btn");

  try {
    const res = await fetch(`${API_BASE_URL}/members/${memberId}/dedicated-account`, {
      headers: { ...getAuthHeaders() }
    });
    if (res.ok) {
      const json = await res.json();
      if (json.is_locked) {
        window._liveMemberDvaAccount = null;
        if (unlockedView) unlockedView.classList.add("hidden");
        if (lockedView) lockedView.classList.remove("hidden");
        const pct = json.kyc_completion_percent ?? (currentUser ? currentUser.kyc_completion_percent : 0);
        if (meterScore) meterScore.textContent = `${pct}% Overall`;
        if (meterBar) meterBar.style.width = `${pct}%`;

        // Load detailed compulsory KYC checklist
        try {
          const kycRes = await fetch(`${API_BASE_URL}/members/${memberId}/kyc-compulsory-status`, {
            headers: { ...getAuthHeaders() }
          });
          if (kycRes.ok) {
            const kycData = await kycRes.json();
            const chk = kycData.compulsory_fields_status || kycData.checklist || {};
            const fieldLabels = {
              first_name: "Legal First Name",
              last_name: "Legal Surname",
              phone: "Verified Phone Number",
              email: "Official Email Address",
              residential_address: "Residential Address",
              identification_number: "National Identity No. (NIN)"
            };
            if (checklistEl) {
              checklistEl.innerHTML = Object.keys(fieldLabels).map(k => {
                const isDone = Boolean(chk[k]);
                return `
                  <div class="flex items-center justify-between py-0.5">
                    <span class="${isDone ? 'text-slate-300' : 'text-amber-200 font-semibold'}">${fieldLabels[k]}</span>
                    <span class="${isDone ? 'text-emerald-400 font-bold' : 'text-amber-400 font-bold'}">${isDone ? '✅ Complete' : '⚠️ Pending'}</span>
                  </div>
                `;
              }).join("");
            }
          }
        } catch (e) {
          console.warn("Could not load kyc checklist:", e);
        }
        if (showGenerateFeedback) {
          alert(`⚠️ Incomplete KYC: ${json.message || 'Please update your profile KYC before generating a DVA.'}`);
        }
      } else {
        if (lockedView) lockedView.classList.add("hidden");
        if (unlockedView) unlockedView.classList.remove("hidden");
        const dva = json.data || {};
        const isLiveDva = Boolean(dva.is_live) && _isValidLiveNuban(dva.account_number);
        if (isLiveDva) {
          window._liveMemberDvaAccount = String(dva.account_number).trim();
          window._liveMemberDvaBank = dva.bank_name || "Guaranty Trust Bank (Squad DVA)";
          if (numEl) {
            numEl.textContent = window._liveMemberDvaAccount;
            numEl.className = "font-mono text-xl sm:text-2xl font-black tracking-widest text-emerald-300 select-all";
            numEl.setAttribute("title", "Your live GTBank Dedicated Virtual Account");
          }
          if (bankEl) bankEl.textContent = window._liveMemberDvaBank;
          if (nameEl) nameEl.textContent = dva.account_name || `Wealthbridge / ${currentUser ? currentUser.full_name : 'Member'}`;
          if (statusBadge) {
            statusBadge.textContent = "✅ Live — Instant Auto-Credit";
            statusBadge.className = "px-2.5 py-0.5 rounded-full text-[10px] font-extrabold uppercase bg-emerald-500/20 text-emerald-300 border border-emerald-500/40";
          }
          if (numberBadge) {
            numberBadge.textContent = "Live DVA";
            numberBadge.className = "px-2 py-0.5 rounded text-[9px] font-black uppercase bg-emerald-500/30 text-emerald-300 border border-emerald-500/40";
          }
          if (copyIcon) copyIcon.textContent = "📋";
          if (copyText) copyText.textContent = "Copy";
          if (genBtn) genBtn.classList.add("hidden");
          if (warnBox) {
            warnBox.className = "mt-2 p-2 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-[10px] text-emerald-200 leading-tight flex items-start gap-1.5";
          }
          if (warnIcon) warnIcon.textContent = "✅";
          if (warnText) warnText.innerHTML = `<strong>Live GTBank DVA Active:</strong> Transfers to this account credit your Wealthbridge ledger automatically.`;
          if (showGenerateFeedback) {
            alert(`✅ Dedicated Virtual Account generated!\n\nBank: ${window._liveMemberDvaBank}\nAccount Number: ${window._liveMemberDvaAccount}`);
          }
        } else {
          window._liveMemberDvaAccount = null;
          if (numEl) {
            numEl.textContent = "•••• •••• ••";
            numEl.className = "font-mono text-xl sm:text-2xl font-black tracking-widest text-emerald-300/60 select-none filter blur-[3px]";
            numEl.setAttribute("title", "Click Generate DVA to provision your GTBank NUBAN");
          }
          if (bankEl) bankEl.textContent = dva.bank_name || "Guaranty Trust Bank (Squad DVA)";
          if (nameEl) nameEl.textContent = dva.account_name || `Wealthbridge / ${currentUser ? currentUser.full_name : 'Member'}`;
          if (genBtn) genBtn.classList.remove("hidden");
          if (copyIcon) copyIcon.textContent = "🔒";
          if (copyText) copyText.textContent = "Polaris";
          const missing = Array.isArray(dva.missing_dva_fields) ? dva.missing_dva_fields : [];
          const missingLabels = missing.map(f => DVA_KYC_FIELD_LABELS[f] || f);
          const msg = missingLabels.length
            ? `Incomplete KYC: Please update your ${missingLabels.join(", ")} in your Profile to generate your GTBank DVA.`
            : (dva.note || "Click Generate DVA to provision your GTBank NUBAN, or remit live payments to Polaris Bank (1140591312).");
          if (warnText) warnText.innerHTML = `<strong>DVA Pending:</strong> ${escapeHTML(msg)}`;
          if (showGenerateFeedback) {
            alert(`⚠️ ${msg}`);
          }
        }
      }
    } else {
      window._liveMemberDvaAccount = null;
      if (numEl) {
        numEl.textContent = "•••• •••• ••";
        numEl.className = "font-mono text-xl sm:text-2xl font-black tracking-widest text-emerald-300/60 select-none filter blur-[3px]";
      }
      if (showGenerateFeedback) {
        const errBody = await res.json().catch(() => ({}));
        alert(`⚠️ ${formatApiErrorMessage(errBody.detail, "Could not generate DVA right now.")}`);
      }
    }
  } catch (err) {
    console.warn("Could not load dedicated account:", err);
    if (numEl) {
      numEl.textContent = "•••• •••• ••";
      numEl.className = "font-mono text-xl sm:text-2xl font-black tracking-widest text-emerald-300/60 select-none filter blur-[3px]";
    }
    if (showGenerateFeedback) {
      alert("⚠️ Connection error while generating Dedicated Virtual Account.");
    }
  }
}

async function generateMemberDva() {
  const memberId = currentUser ? currentUser.id : null;
  if (!memberId) {
    alert("Please log in to generate your Dedicated Virtual Account.");
    return;
  }
  const btn = document.getElementById("dva-generate-btn");
  const prevHtml = btn ? btn.innerHTML : "";
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = "<span>⏳ Generating...</span>";
  }
  try {
    await loadMemberDedicatedAccount(memberId, true);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = prevHtml || "<span>🏦 Generate DVA</span>";
    }
  }
}
window.generateMemberDva = generateMemberDva;

function copyDvaAccountNumber() {
  if (window._liveMemberDvaAccount) {
    const liveAcc = window._liveMemberDvaAccount;
    const liveBank = window._liveMemberDvaBank || "Guaranty Trust Bank (Squad DVA)";
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(liveAcc).then(() => {
        alert(`✅ Copied your Dedicated Virtual Account:\nBank: ${liveBank}\nAccount Number: ${liveAcc}`);
      }).catch(() => {
        alert(`Your Dedicated Virtual Account:\nBank: ${liveBank}\nAccount Number: ${liveAcc}`);
      });
    } else {
      alert(`Your Dedicated Virtual Account:\nBank: ${liveBank}\nAccount Number: ${liveAcc}`);
    }
    return;
  }

  const polarisAcc = "1140591312";
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(polarisAcc).then(() => {
      alert("ℹ️ Your personal DVA is not yet generated. Copied the official cooperative custody account instead:\nBank: Polaris Bank Limited\nAccount Number: 1140591312\nAccount Name: Wealthbridge Multipurpose Cooperative Society Limited");
    }).catch(() => {
      alert("ℹ️ Your personal DVA is not yet generated. Please remit live payments to:\nPolaris Bank Limited: 1140591312");
    });
  } else {
    alert("ℹ️ Your personal DVA is not yet generated. Please remit live payments to:\nPolaris Bank Limited: 1140591312");
  }
}

async function verifyExistingSquadReference() {
  const input = document.getElementById("squad-verify-ref-input");
  const btn = document.getElementById("btn-squad-verify-ref");
  const statusEl = document.getElementById("squad-pay-status");
  const ref = (input && input.value ? input.value.trim() : "") || "";
  if (!ref) {
    alert("Please paste the Squad transaction reference (e.g. WMC-SQD-...).");
    return;
  }
  const prevText = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.textContent = "⏳ Verifying...";
  }
  try {
    const res = await fetch(`${API_BASE_URL}/squad/verify/${encodeURIComponent(ref)}`, {
      headers: { ...(typeof getAuthHeaders === "function" ? getAuthHeaders() : {}) }
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = formatApiErrorMessage(data.detail, "Verification failed.");
      if (statusEl) {
        statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-800 border border-red-200 block";
        statusEl.textContent = `⚠️ ${msg}`;
        statusEl.classList.remove("hidden");
      }
      alert(`⚠️ ${msg}`);
      return;
    }
    const sq = data.data || {};
    const inner = sq.data || {};
    const txStatus = String(inner.transaction_status || sq.transaction_status || "").toLowerCase();
    const isPaid = txStatus === "success" || Boolean(sq.verified && Number(sq.amount || 0) > 0);
    if (isPaid) {
      try { localStorage.removeItem("wb_last_squad_ref"); } catch (_) {}
      alert(`✅ Payment reference ${ref} verified and credited to your cooperative ledger!`);
      if (typeof closeSquadOnlinePaymentModal === "function") closeSquadOnlinePaymentModal();
      if (typeof loadAuthenticatedMember === "function") await loadAuthenticatedMember();
      if (typeof loadMemberPassbookTransactions === "function") await loadMemberPassbookTransactions();
      if (typeof loadMemberTargetSavings === "function") await loadMemberTargetSavings();
    } else {
      const msg = `Squad reports status '${txStatus || "unverified"}' for reference ${ref}.`;
      if (statusEl) {
        statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-amber-50 text-amber-900 border border-amber-200 block";
        statusEl.textContent = `⚠️ ${msg}`;
        statusEl.classList.remove("hidden");
      }
      alert(`⚠️ ${msg}`);
    }
  } catch (err) {
    alert("⚠️ Network error while verifying Squad reference.");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = prevText || "🔄 Verify & Credit";
    }
  }
}
window.verifyExistingSquadReference = verifyExistingSquadReference;

function openSquadOnlinePaymentModal() {
  const modal = document.getElementById("modal-squad-payment");
  const statusEl = document.getElementById("squad-pay-status");
  const emailInput = document.getElementById("email-address");
  const refInput = document.getElementById("squad-verify-ref-input");
  try {
    const lastRef = localStorage.getItem("wb_last_squad_ref");
    if (refInput && lastRef && !refInput.value) refInput.value = lastRef;
  } catch (_) {}
  const memberEmail = (typeof currentUser !== "undefined" && currentUser && currentUser.email) || "wealthbridge.coopsociety@gmail.com";
  if (emailInput) {
    emailInput.value = memberEmail;
  }
  const amtInput = document.getElementById("amount");
  const payAmtInput = document.getElementById("squad-pay-amount");
  if (amtInput && payAmtInput) {
    amtInput.value = payAmtInput.value || "10000";
  }
  if (statusEl) statusEl.classList.add("hidden");
  if (modal) modal.classList.remove("hidden");
}

function closeSquadOnlinePaymentModal() {
  const modal = document.getElementById("modal-squad-payment");
  if (modal) modal.classList.add("hidden");
}

async function handleSquadPaymentSubmit(event) {
  event.preventDefault();
  const btn = document.getElementById("btn-squad-submit");
  const statusEl = document.getElementById("squad-pay-status");
  const purposeEl = document.getElementById("squad-pay-purpose");
  const amountEl = document.getElementById("squad-pay-amount");
  const purpose = purposeEl ? purposeEl.value : "SAVINGS";
  const amount = amountEl ? parseFloat(amountEl.value) : 10000;

  if (!amount || amount < 1000) {
    if (statusEl) {
      statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-800 border border-red-200 block";
      statusEl.textContent = "⚠️ Minimum online payment amount is ₦1,000.";
      statusEl.classList.remove("hidden");
    }
    return;
  }

  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="animate-spin inline-block mr-2">↻</span> Connecting to GTSquad...`;
  }

  try {
    // If Squad inline widget is loaded, fetch live public key and open widget directly
    // (avoiding /squad/initialize pre-registering the same transaction_ref, which causes [Duplicate reference])
    if (typeof window.squad !== "undefined") {
      let squadKey = (window.appConfig && window.appConfig.squad_public_key) || "";
      if (!squadKey) {
        try {
          const pkRes = await fetch(`${API_BASE_URL}/squad/public-key`);
          if (pkRes.ok) {
            const pkData = await pkRes.json();
            squadKey = pkData.public_key || "";
          }
        } catch (pkErr) {
          console.warn("Could not fetch Squad public key:", pkErr);
        }
      }
      if (statusEl) {
        statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-orange-50 text-orange-900 border border-orange-200 block";
        statusEl.textContent = "Launching GTSquad secure checkout modal...";
        statusEl.classList.remove("hidden");
      }
      SquadPay({
        key: squadKey || undefined,
        amount: amount,
        purpose: purpose,
        metadata: {
          member_id: currentUser ? currentUser.id : undefined,
          member_code: currentUser ? currentUser.member_code : undefined,
          purpose: purpose
        },
        email: (typeof currentUser !== "undefined" && currentUser && currentUser.email) || "wealthbridge.coopsociety@gmail.com"
      });
      return;
    }

    const res = await fetch(`${API_BASE_URL}/squad/initialize`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify({
        amount: amount,
        purpose: purpose,
        callback_url: window.location.href
      })
    });

    const data = await res.json();
    if (res.ok && data.status === "success" && data.data) {
      const checkoutUrl = data.data.authorization_url || data.data.checkout_url;
      if (checkoutUrl) {
        if (statusEl) {
          statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-orange-50 text-orange-900 border border-orange-200 block";
          statusEl.textContent = "✓ Checkout session ready. Redirecting to GTSquad secure checkout...";
          statusEl.classList.remove("hidden");
        }
        setTimeout(() => {
          window.location.href = checkoutUrl;
        }, 1000);
      }
    } else {
      // Fallback directly to client-side SquadPay widget
      if (typeof window.squad !== "undefined") {
        SquadPay({
          amount: amount,
          email: (typeof currentUser !== "undefined" && currentUser && currentUser.email) || "wealthbridge.coopsociety@gmail.com"
        });
        return;
      }
      if (statusEl) {
        statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-800 border border-red-200 block";
        statusEl.textContent = `⚠️ Error: ${data.detail || (data.message || "Could not initialize GTSquad payment session.")}`;
        statusEl.classList.remove("hidden");
      }
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = `<span>🔒</span><span>Proceed to GTSquad Secure Checkout &rarr;</span>`;
      }
    }
  } catch (err) {
    console.error("GTSquad Payment Error:", err);
    if (typeof window.squad !== "undefined") {
      SquadPay({
        amount: amount,
        email: (typeof currentUser !== "undefined" && currentUser && currentUser.email) || "wealthbridge.coopsociety@gmail.com"
      });
      return;
    }
    if (statusEl) {
      statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-800 border border-red-200 block";
      statusEl.textContent = `⚠️ Error: ${err.message || "Network error connecting to payment gateway."}`;
      statusEl.classList.remove("hidden");
    }
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<span>🔒</span><span>Proceed to GTSquad Secure Checkout &rarr;</span>`;
    }
  }
}

/**
 * GTSquad Official Inline Checkout Modal
 * Official integration for Wealthbridge Multipurpose Cooperative Society
 * Supported channels: Card, Bank Account Transfer, USSD (*737#, etc.)
 */
function SquadPay(options = {}) {
  const emailField = document.getElementById("email-address") || document.getElementById("auth-login-email");
  const amountField = document.getElementById("amount") || document.getElementById("squad-pay-amount");

  const email = (options && options.email)
    || (emailField && emailField.value ? emailField.value.trim() : "")
    || (typeof currentUser !== "undefined" && currentUser && currentUser.email ? currentUser.email : "")
    || "wealthbridge.coopsociety@gmail.com";

  let rawAmount = (options && typeof options.amount !== "undefined")
    ? options.amount
    : (amountField && amountField.value ? parseFloat(amountField.value) : 1000);

  if (isNaN(rawAmount) || rawAmount <= 0) rawAmount = 1000;

  // Amount in Kobo (base unit * 100)
  const amountKobo = (options && options.amount_kobo) ? options.amount_kobo : Math.round(rawAmount * 100);

  const squadKey = (options && options.key)
    || (window.appConfig && window.appConfig.squad_public_key)
    || "sandbox_pk_cf923d803400b5fc734105f22bad087f2209b10ef359";

  const customerName = (options && options.customer_name)
    || (typeof currentUser !== "undefined" && currentUser ? `${currentUser.first_name || ''} ${currentUser.last_name || ''}`.trim() : "")
    || "Wealthbridge Member";

  const transRef = (options && options.transaction_ref)
    || `WMC-SQD-${Date.now()}-${Math.floor(1000 + Math.random() * 9000)}`;
  try { localStorage.setItem("wb_last_squad_ref", transRef); } catch (_) {}

  if (typeof window.squad === "undefined") {
    console.warn("GTSquad library (https://checkout.squadco.com/widget/squad.min.js) not ready yet.");
    alert("GTSquad Checkout library is loading. Please check your internet connection and try again.");
    return null;
  }

  const btn = document.getElementById("btn-squad-submit");
  const statusEl = document.getElementById("squad-pay-status");

  const squadInstance = new squad({
    onClose: () => {
      console.log("Widget closed");
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = `<span>🔒</span><span>Proceed to GTSquad Secure Checkout &rarr;</span>`;
      }
      if (options && typeof options.onClose === "function") options.onClose();
    },
    onLoad: () => {
      console.log("Widget loaded successfully");
      if (options && typeof options.onLoad === "function") options.onLoad();
    },
    onSuccess: async (transaction) => {
      console.log("Linked successfully", transaction);
      if (statusEl) {
        statusEl.className = "p-3 rounded-xl text-xs font-semibold bg-emerald-50 text-emerald-900 border border-emerald-200 block";
        statusEl.textContent = "✓ Payment verified by GTSquad! Crediting cooperative account...";
        statusEl.classList.remove("hidden");
      }
      const vRef = (transaction && (transaction.reference || transaction.transaction_ref)) || transRef;
      let verifyOk = false;
      let verifyErrMsg = "";
      try {
        const vRes = await fetch(`${API_BASE_URL}/squad/verify/${encodeURIComponent(vRef)}`, {
          headers: typeof getAuthHeaders === "function" ? getAuthHeaders() : {}
        });
        if (vRes.ok) {
          verifyOk = true;
        } else {
          const vErr = await vRes.json().catch(() => ({}));
          verifyErrMsg = formatApiErrorMessage(vErr.detail, "Server verification failed.");
        }
      } catch (vErr) {
        console.warn("GTSquad verification notice:", vErr);
        verifyErrMsg = "Network error while verifying payment with server.";
      }
      if (verifyOk) {
        try { localStorage.removeItem("wb_last_squad_ref"); } catch (_) {}
        alert(`✓ Payment of ₦${(amountKobo / 100).toLocaleString(undefined, {minimumFractionDigits: 2})} received and credited to your cooperative account!`);
      } else {
        alert(`⚠️ Squad payment succeeded (Ref: ${vRef}), but automatic ledger crediting reported: ${verifyErrMsg}\n\nClick "Pay Online" -> "Verify & Credit" with this reference to retry.`);
      }
      if (typeof closeSquadOnlinePaymentModal === "function") closeSquadOnlinePaymentModal();
      if (options && typeof options.onSuccess === "function") options.onSuccess(transaction);
      if (typeof loadAuthenticatedMember === "function") await loadAuthenticatedMember();
      if (typeof loadMemberPassbookTransactions === "function") await loadMemberPassbookTransactions();
      if (typeof loadMemberTargetSavings === "function") await loadMemberTargetSavings();
    },
    key: squadKey,
    email: email,
    amount: amountKobo,
    currency_code: (options && options.currency_code) || "NGN",
    transaction_ref: transRef,
    customer_name: customerName,
    metadata: (options && options.metadata) || undefined,
    payment_channels: (options && options.payment_channels) || ['card', 'bank', 'ussd', 'transfer'],
    pass_charge: (options && typeof options.pass_charge !== "undefined") ? options.pass_charge : true
  });

  squadInstance.setup();
  squadInstance.open();
  return squadInstance;
}
window.SquadPay = SquadPay;

// =============================================================================
// 17. OFFICIAL MONTHLY PAYMENT ADVICE & WATERFALL DISTRIBUTION
// =============================================================================
let cachedCurrentAdvice = null;

function formatAdviceBillingPeriod(periodStr) {
  if (!periodStr) return "Current Month";
  const parts = periodStr.split("-");
  if (parts.length < 2) return periodStr;
  const monthNames = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
  ];
  const mIndex = parseInt(parts[1], 10) - 1;
  const monthName = (mIndex >= 0 && mIndex < 12) ? monthNames[mIndex] : parts[1];
  return `${monthName} ${parts[0]}`;
}

function formatNaira(val) {
  const num = parseFloat(val) || 0;
  return "₦" + num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatAdviceNaira(val) {
  return formatNaira(val);
}


let currentAdviceBillingPeriod = "2026-11";

async function loadMemberCurrentPaymentAdvice(memberId, period) {
  const targetId = memberId || (currentUser ? currentUser.id : null);
  if (!targetId) return;

  const targetPeriod = period || currentAdviceBillingPeriod || "2026-11";
  currentAdviceBillingPeriod = targetPeriod;

  try {
    const res = await fetch(`${API_BASE_URL}/members/${targetId}/payment-advice/current?period=${encodeURIComponent(targetPeriod)}`);
    if (!res.ok) {
      console.warn("Could not retrieve payment advice for period:", targetPeriod);
      return;
    }
    const data = await res.json();
    cachedCurrentAdvice = data.data || data;
    renderMemberPaymentAdvice(cachedCurrentAdvice);

    // Sync dropdown if exists
    const periodSelect = document.getElementById("advice-period-select");
    if (periodSelect && periodSelect.value !== targetPeriod) {
      periodSelect.value = targetPeriod;
    }
  } catch (err) {
    console.error("Error loading monthly payment advice:", err);
  }
}

function changeAdviceBillingPeriod(period) {
  if (!period) return;
  currentAdviceBillingPeriod = period;
  loadMemberCurrentPaymentAdvice(null, period);
}
window.changeAdviceBillingPeriod = changeAdviceBillingPeriod;

function renderMemberPaymentAdvice(adv) {
  if (!adv) return;

  // 1. Badges & Header
  const periodEl = document.getElementById("advice-period-badge");
  if (periodEl) {
    periodEl.textContent = `Billing Period: ${formatAdviceBillingPeriod(adv.billing_period)}`;
  }

  const refEl = document.getElementById("advice-ref-code");
  if (refEl) {
    refEl.textContent = adv.advice_reference || "WMC-ADV-CURRENT";
  }

  const statusBadge = document.getElementById("advice-status-badge");
  if (statusBadge) {
    const st = (adv.status || "DUE").toUpperCase();
    if (st === "FULLY_SETTLED" || st === "SETTLED") {
      statusBadge.textContent = "FULFILLED ✓";
      statusBadge.className = "px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-emerald-100 text-emerald-800 border border-emerald-200";
    } else if (st === "PARTIALLY_PAID" || st === "PARTIAL") {
      statusBadge.textContent = "PARTIAL";
      statusBadge.className = "px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-blue-100 text-blue-800 border border-blue-200";
    } else if (st === "OVERDUE") {
      statusBadge.textContent = "OVERDUE";
      statusBadge.className = "px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-rose-100 text-rose-800 border border-rose-200";
    } else {
      statusBadge.textContent = "DUE (BY 28TH)";
      statusBadge.className = "px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-amber-100 text-amber-800 border border-amber-200";
    }
  }

  // 2. Metric Boxes
  const exp = adv.totals ? adv.totals.total_expected : 0;
  const paid = adv.totals ? adv.totals.total_paid : 0;
  const bal = adv.totals ? adv.totals.outstanding_balance : 0;
  const pct = adv.progress_percent !== undefined ? adv.progress_percent : 0;

  const expEl = document.getElementById("stat-advice-expected");
  if (expEl) expEl.textContent = formatAdviceNaira(exp);

  const paidEl = document.getElementById("stat-advice-paid");
  if (paidEl) paidEl.textContent = formatAdviceNaira(paid);

  const paidSub = document.getElementById("stat-advice-paid-sub");
  if (paidSub) {
    paidSub.textContent = paid > exp ? "Includes surplus credited to savings" : "Settled towards obligations";
  }

  const outEl = document.getElementById("stat-advice-outstanding");
  if (outEl) outEl.textContent = formatAdviceNaira(bal);

  // Mirror values to Dashboard Quick Card
  const dashExp = document.getElementById("dash-stat-advice-expected");
  const dashPaid = document.getElementById("dash-stat-advice-paid");
  const dashOut = document.getElementById("dash-stat-advice-outstanding");
  const sidebarDuesBadge = document.getElementById("sidebar-dues-badge");

  if (dashExp) dashExp.textContent = formatAdviceNaira(exp);
  if (dashPaid) dashPaid.textContent = formatAdviceNaira(paid);
  if (dashOut) dashOut.textContent = formatAdviceNaira(bal);

  // Cockpit 4th Card: Total Monthly Advice
  const dashAdviceCard = document.getElementById("stat-dash-monthly-advice");
  if (dashAdviceCard) dashAdviceCard.textContent = formatAdviceNaira(exp);

  const dashAdvicePaidCard = document.getElementById("stat-dash-advice-paid");
  if (dashAdvicePaidCard) dashAdvicePaidCard.textContent = formatAdviceNaira(paid);

  const dashAdviceStatusBadge = document.getElementById("stat-dash-advice-status");
  if (dashAdviceStatusBadge) {
    const st = (adv.status || "DUE").toUpperCase();
    if (st === "FULLY_SETTLED" || st === "SETTLED") {
      dashAdviceStatusBadge.textContent = "Settled ✓";
      dashAdviceStatusBadge.className = "text-[10px] px-2 py-0.5 rounded-full font-bold bg-emerald-100 text-emerald-800";
    } else if (st === "PARTIALLY_PAID" || st === "PARTIAL") {
      dashAdviceStatusBadge.textContent = "Partial";
      dashAdviceStatusBadge.className = "text-[10px] px-2 py-0.5 rounded-full font-bold bg-blue-100 text-blue-800";
    } else if (st === "OVERDUE") {
      dashAdviceStatusBadge.textContent = "Overdue";
      dashAdviceStatusBadge.className = "text-[10px] px-2 py-0.5 rounded-full font-bold bg-rose-100 text-rose-800";
    } else {
      dashAdviceStatusBadge.textContent = "Due (28th)";
      dashAdviceStatusBadge.className = "text-[10px] px-2 py-0.5 rounded-full font-bold bg-amber-100 text-amber-800";
    }
  }

  if (sidebarDuesBadge) {
    if (bal > 0) {
      sidebarDuesBadge.textContent = "DUE";
      sidebarDuesBadge.classList.remove("hidden");
    } else {
      sidebarDuesBadge.classList.add("hidden");
    }
  }

  const mobileDuesBadge = document.getElementById("mobile-nav-dues-badge");
  if (mobileDuesBadge) {
    mobileDuesBadge.classList.toggle("hidden", bal <= 0);
  }

  // 3. Progress Bar
  const progText = document.getElementById("stat-advice-progress-text");
  if (progText) progText.textContent = `${pct}% Settled`;

  const progBar = document.getElementById("stat-advice-progress-bar");
  if (progBar) progBar.style.width = `${Math.min(100, Math.max(0, pct))}%`;

  // 4. Pay Button
  const payBtn = document.getElementById("btn-pay-advice-outstanding");
  const payBtnText = document.getElementById("btn-pay-advice-text");
  if (payBtn && payBtnText) {
    if (bal <= 0) {
      payBtn.classList.remove("cursor-not-allowed", "opacity-60");
      payBtnText.textContent = "Make Payment (Fulfilled ✓)";
    } else {
      payBtn.classList.remove("opacity-60", "cursor-not-allowed");
      payBtnText.textContent = `Pay Outstanding (${formatAdviceNaira(bal)})`;
    }
  }

  // 5. Itemized Waterfall Table
  const tbody = document.getElementById("advice-breakdown-tbody");
  if (tbody && adv.breakdown) {
    const hasReg = adv.breakdown.registration_fee && (adv.breakdown.registration_fee.expected > 0 || adv.breakdown.registration_fee.paid > 0);
    const items = [
      {
        priority: "P1",
        label: "Disciplinary Fines",
        cat: "Compliance",
        expected: adv.breakdown.fines ? adv.breakdown.fines.expected : 0,
        paid: adv.breakdown.fines ? adv.breakdown.fines.paid : 0,
        remaining: adv.breakdown.fines ? adv.breakdown.fines.remaining : 0
      }
    ];

    let pIdx = 2;
    if (hasReg) {
      items.push({
        priority: `P${pIdx++}`,
        label: "Entrance / Registration Fee",
        cat: "Onboarding (Article 7)",
        expected: adv.breakdown.registration_fee.expected,
        paid: adv.breakdown.registration_fee.paid,
        remaining: adv.breakdown.registration_fee.remaining
      });
    }

    items.push(
      {
        priority: `P${pIdx++}`,
        label: "Active Loan Repayment",
        cat: "Credit Facilities (Amortization)",
        expected: adv.breakdown.loan_repayment ? adv.breakdown.loan_repayment.expected : 0,
        paid: adv.breakdown.loan_repayment ? adv.breakdown.loan_repayment.paid : 0,
        remaining: adv.breakdown.loan_repayment ? adv.breakdown.loan_repayment.remaining : 0
      },
      {
        priority: `P${pIdx++}`,
        label: "Welfare Pool",
        cat: "Welfare (Article 13)",
        expected: adv.breakdown.welfare ? adv.breakdown.welfare.expected : 0,
        paid: adv.breakdown.welfare ? adv.breakdown.welfare.paid : 0,
        remaining: adv.breakdown.welfare ? adv.breakdown.welfare.remaining : 0
      }
    );

    // Dynamic Compulsory Dues (Developmental Due, ICT Levy, etc.)
    const duesList = (adv.breakdown.admin_levies && adv.breakdown.admin_levies.items && adv.breakdown.admin_levies.items.length > 0)
      ? adv.breakdown.admin_levies.items
      : (adv.breakdown.admin_levies && (adv.breakdown.admin_levies.expected > 0 || adv.breakdown.admin_levies.paid > 0)
          ? [{ title: "Developmental Due", code: "DEV-LEVY", amount: adv.breakdown.admin_levies.expected, total_paid: adv.breakdown.admin_levies.paid || 0 }]
          : []);

    duesList.forEach(it => {
      items.push({
        priority: `P${pIdx++}`,
        label: it.title || "Developmental Due",
        cat: `Due (${it.code || 'DEV-LEVY'})`,
        expected: it.amount || 0,
        paid: it.total_paid || 0,
        remaining: Math.max(0, (it.amount || 0) - (it.total_paid || 0))
      });
    });

    items.push(
      {
        priority: `P${pIdx++}`,
        label: "Share Capital",
        cat: "Share Capital (Article 12)",
        expected: adv.breakdown.share_capital ? adv.breakdown.share_capital.expected : 0,
        paid: adv.breakdown.share_capital ? adv.breakdown.share_capital.paid : 0,
        remaining: adv.breakdown.share_capital ? adv.breakdown.share_capital.remaining : 0
      },
      {
        priority: `P${pIdx++}`,
        label: "Regular Savings",
        cat: "Regular Savings",
        expected: adv.breakdown.regular_savings ? adv.breakdown.regular_savings.expected : 0,
        paid: adv.breakdown.regular_savings ? adv.breakdown.regular_savings.paid : 0,
        remaining: adv.breakdown.regular_savings ? adv.breakdown.regular_savings.remaining : 0,
        isSavings: true
      },
      {
        priority: `P${pIdx++}`,
        label: "Target Savings",
        cat: "Target Savings",
        expected: adv.breakdown.target_savings ? adv.breakdown.target_savings.expected : 0,
        paid: adv.breakdown.target_savings ? adv.breakdown.target_savings.paid : 0,
        remaining: adv.breakdown.target_savings ? adv.breakdown.target_savings.remaining : 0
      }
    );

    if (adv.breakdown.arrears && adv.breakdown.arrears.expected > 0) {
      items.push({
        priority: "Arrears",
        label: "Rollover Prior Arrears",
        cat: "Prior Month Overdue Balance",
        expected: adv.breakdown.arrears.expected,
        paid: 0,
        remaining: adv.breakdown.arrears.expected
      });
    }

    let rowsHtml = "";
    items.forEach(it => {
      let badgeHtml = "";
      if (it.expected === 0 && it.paid === 0) {
        badgeHtml = `<span class="px-2 py-0.5 rounded text-[10px] font-semibold bg-slate-100 text-slate-500">None</span>`;
      } else if (it.remaining <= 0) {
        badgeHtml = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 text-emerald-800">Settled ✓</span>`;
      } else if (it.paid > 0) {
        badgeHtml = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-100 text-blue-800">Partially Paid</span>`;
      } else {
        badgeHtml = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">Due</span>`;
      }

      rowsHtml += `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100">
          <td class="p-3 font-semibold text-slate-800 flex items-center gap-2">
            <span class="w-6 h-6 rounded-md bg-slate-100 text-slate-600 font-mono font-bold text-[10px] flex items-center justify-center shrink-0 border border-slate-200">
              ${it.priority}
            </span>
            <span>${it.label}</span>
          </td>
          <td class="p-3 text-slate-500 font-medium">${it.cat}</td>
          <td class="p-3 text-right font-mono font-bold text-slate-800">${formatAdviceNaira(it.expected)}</td>
          <td class="p-3 text-right font-mono font-bold text-emerald-600">${formatAdviceNaira(it.paid)}</td>
          <td class="p-3 text-right font-mono font-bold ${it.remaining > 0 ? 'text-amber-700' : 'text-slate-400'}">${formatAdviceNaira(it.remaining)}</td>
          <td class="p-3 text-center">${badgeHtml}</td>
        </tr>
      `;
    });

    tbody.innerHTML = rowsHtml;
  }
}

async function payAdviceOutstandingBalance() {
  if (!cachedCurrentAdvice && currentUser && !currentUser.is_admin_only) {
    await loadMemberCurrentPaymentAdvice(currentUser.id);
  }

  if (typeof openSquadOnlinePaymentModal === "function") openSquadOnlinePaymentModal();

  const purposeSelect = document.getElementById("squad-pay-purpose");
  if (purposeSelect) {
    purposeSelect.value = "MONTHLY_PAYMENT_ADVICE";
  }

  const bal = (cachedCurrentAdvice && cachedCurrentAdvice.totals) ? cachedCurrentAdvice.totals.outstanding_balance : 0;
  const amountInput = document.getElementById("squad-pay-amount");
  if (amountInput) {
    amountInput.value = bal > 0 ? Math.max(1000, Math.round(bal)) : 10000;
  }
}

async function openPaymentAdviceSlipModal() {
  if (!cachedCurrentAdvice && currentUser && !currentUser.is_admin_only) {
    await loadMemberCurrentPaymentAdvice(currentUser.id);
  }

  const adv = cachedCurrentAdvice;
  if (!adv) {
    alert("Please wait while your payment advice loads.");
    return;
  }

  const memberName = (currentUser && currentUser.full_name) || "Member";
  const memberCode = (currentUser && currentUser.member_code) || "";

  // Set Cooperator & Advice details
  const elName = document.getElementById("slip-member-name");
  if (elName) elName.textContent = memberName;

  const elCode = document.getElementById("slip-member-code");
  if (elCode) elCode.textContent = memberCode;

  const elRef = document.getElementById("slip-advice-ref");
  if (elRef) elRef.textContent = adv.advice_reference;

  const elTier = document.getElementById("slip-tier-badge");
  if (elTier) elTier.textContent = `${adv.tier || "STANDARD"} TIER`;

  const elPeriod = document.getElementById("slip-period");
  if (elPeriod) elPeriod.textContent = formatAdviceBillingPeriod(adv.billing_period);

  const elIssue = document.getElementById("slip-issue-date");
  if (elIssue) elIssue.textContent = `Issued: ${adv.issue_date}`;

  const elDue = document.getElementById("slip-due-date");
  if (elDue) elDue.textContent = adv.due_date;

  // Build Breakdown Table
  const slipTbody = document.getElementById("slip-table-body");
  if (slipTbody && adv.breakdown) {
    const slipItems = [
      { name: "Disciplinary Fines", key: "fines" },
      { name: "Entrance / Registration Fee (Article 7)", key: "registration_fee" },
      { name: "Active Loan Repayment", key: "loan_repayment" },
      { name: "Welfare Solidarity Pool (Art. 13)", key: "welfare" },
      { name: "Developmental Due / Compulsory Levies", key: "admin_levies" },
      { name: "Share Capital Subscription (Art. 12)", key: "share_capital" },
      { name: "Regular Monthly Savings (Liquid Collateral)", key: "regular_savings" },
      { name: "Voluntary Target Savings Allocations", key: "target_savings" }
    ];

    let rows = "";
    slipItems.forEach(item => {
      const b = adv.breakdown[item.key];
      if (b && (b.expected > 0 || b.paid > 0)) {
        rows += `
          <tr class="border-b border-slate-100">
            <td class="p-3 font-semibold text-slate-800 font-sans">${item.name}</td>
            <td class="p-3 text-right font-bold">${formatAdviceNaira(b.expected)}</td>
            <td class="p-3 text-right font-bold text-emerald-600">${formatAdviceNaira(b.paid)}</td>
            <td class="p-3 text-right font-bold ${b.remaining > 0 ? 'text-amber-700' : 'text-slate-400'}">${formatAdviceNaira(b.remaining)}</td>
          </tr>
        `;
      }
    });

    if (adv.breakdown.arrears && adv.breakdown.arrears.expected > 0) {
      rows += `
        <tr class="border-b border-slate-100">
          <td class="p-3 font-semibold text-rose-700 font-sans">Rollover Prior Arrears</td>
          <td class="p-3 text-right font-bold">${formatAdviceNaira(adv.breakdown.arrears.expected)}</td>
          <td class="p-3 text-right font-bold text-emerald-600">₦0.00</td>
          <td class="p-3 text-right font-bold text-rose-700">${formatAdviceNaira(adv.breakdown.arrears.expected)}</td>
        </tr>
      `;
    }

    if (!rows) {
      rows = `
        <tr>
          <td colspan="4" class="p-4 text-center text-slate-400 italic">No active billing obligations recorded for this cycle.</td>
        </tr>
      `;
    }
    slipTbody.innerHTML = rows;
  }

  // Totals
  const totalExp = adv.totals ? adv.totals.total_expected : 0;
  const totalPaid = adv.totals ? adv.totals.total_paid : 0;
  const totalBal = adv.totals ? adv.totals.outstanding_balance : 0;

  const elTotExp = document.getElementById("slip-total-expected");
  if (elTotExp) elTotExp.textContent = formatAdviceNaira(totalExp);

  const elTotPaid = document.getElementById("slip-total-paid");
  if (elTotPaid) elTotPaid.textContent = formatAdviceNaira(totalPaid);

  const elTotBal = document.getElementById("slip-total-outstanding");
  if (elTotBal) elTotBal.textContent = formatAdviceNaira(totalBal);

  // Bank & Dedicated Account
  const elDvaAcc = document.getElementById("slip-dva-account");
  const elDvaBank = document.getElementById("slip-dva-bank");
  const elDvaBadge = document.getElementById("slip-dva-badge");
  const elDvaNote = document.getElementById("slip-dva-note");
  if (window._liveMemberDvaAccount) {
    if (elDvaAcc) {
      elDvaAcc.textContent = window._liveMemberDvaAccount;
      elDvaAcc.className = "font-mono font-black text-base text-emerald-800 block select-all tracking-widest";
    }
    if (elDvaBank) elDvaBank.textContent = window._liveMemberDvaBank || "Guaranty Trust Bank (Squad DVA)";
    if (elDvaBadge) {
      elDvaBadge.textContent = "Live DVA";
      elDvaBadge.className = "text-[9px] px-1.5 py-0.5 rounded bg-emerald-200 text-emerald-900 font-bold";
    }
    if (elDvaNote) elDvaNote.textContent = "✅ Instant auto-credit enabled";
  } else {
    if (elDvaAcc) {
      elDvaAcc.textContent = "•••• •••• ••";
      elDvaAcc.className = "font-mono font-black text-base text-amber-800/60 block filter blur-[2px] select-none tracking-widest";
    }
    if (elDvaBank) elDvaBank.textContent = "Guaranty Trust Bank (Squad DVA)";
    if (elDvaBadge) elDvaBadge.textContent = "Pending DVA";
    if (elDvaNote) elDvaNote.textContent = "Generate DVA or pay to Polaris Bank account";
  }

  const elCoopAcc = document.getElementById("slip-coop-account");
  if (elCoopAcc) elCoopAcc.textContent = "1140591312";

  const elGenDate = document.getElementById("slip-gen-date");
  if (elGenDate) elGenDate.textContent = new Date().toISOString().split("T")[0];

  // Open modal
  const modal = document.getElementById("modal-payment-advice-slip");
  if (modal) modal.classList.remove("hidden");
}

function closePaymentAdviceSlipModal() {
  const modal = document.getElementById("modal-payment-advice-slip");
  if (modal) modal.classList.add("hidden");
}

function printAdviceSlip() {
  window.print();
}

async function downloadCurrentAdvicePDF(targetMemberId) {
  const memberId = targetMemberId || (currentUser ? currentUser.id : null);
  if (!memberId) {
    alert("Sign in to preview your payment advice PDF.");
    return;
  }
  const period = (cachedCurrentAdvice && cachedCurrentAdvice.billing_period) || currentAdviceBillingPeriod || "2026-11";
  const refCode = (cachedCurrentAdvice && cachedCurrentAdvice.advice_reference) || `WMC-ADV-${period}-${memberId}`;
  const defFilename = `Wealthbridge_Payment_Advice_${refCode}.pdf`;
  const url = `${API_BASE_URL}/members/${memberId}/payment-advice/current/pdf?period=${encodeURIComponent(period)}`;

  await previewAndDownloadRecord({
    category: "advice",
    format: "pdf",
    title: `Official Payment Advice (${refCode})`,
    filename: defFilename,
    url
  });
}
window.downloadCurrentAdvicePDF = downloadCurrentAdvicePDF;

// =============================================================================
// COOPERATIVE STATEMENTS & REPORTS CENTER LOGIC (CAP C15 COMPLIANT)
// =============================================================================

let cachedReportYears = [];
let currentReportData = null;

async function initMemberReportsCenter() {
  const memberId = currentUser ? currentUser.id : null;
  if (!memberId) return;

  const nameEl = document.getElementById("statement-member-name");
  const codeEl = document.getElementById("statement-member-code");
  const tierEl = document.getElementById("statement-member-tier");
  const dvaEl = document.getElementById("statement-member-dva");
  const statusEl = document.getElementById("statement-member-status");
  const admEl = document.getElementById("statement-member-admission");

  if (nameEl && currentUser.full_name) nameEl.textContent = currentUser.full_name;
  if (codeEl && currentUser.member_code) codeEl.textContent = currentUser.member_code;
  if (tierEl && currentUser.contribution_tier) tierEl.textContent = `${currentUser.contribution_tier} (${formatNaira(currentUser.monthly_obligation || 10000)}/mo)`;
  if (dvaEl && cachedDvaInfo && cachedDvaInfo.account_number) {
    dvaEl.textContent = `${cachedDvaInfo.account_number} (${cachedDvaInfo.bank_name || 'Squad / GTBank'})`;
  }
  if (statusEl && currentUser.membership_status) statusEl.textContent = `${currentUser.membership_status} • BENEFITS QUALIFIED`;
  if (admEl && currentUser.admission_date) admEl.textContent = currentUser.admission_date;

  try {
    const res = await fetch(`${API_BASE_URL}/members/${memberId}/reports/years`);
    if (res.ok) {
      const data = await res.json();
      cachedReportYears = data.data || [new Date().getFullYear()];
      populateReportYearsDropdown(cachedReportYears);
    }
  } catch (err) {
    console.error("Error fetching report years:", err);
    populateReportYearsDropdown([new Date().getFullYear()]);
  }

  await generateCurrentReport();
}

function populateReportYearsDropdown(years) {
  const sel = document.getElementById("report-select-year");
  if (!sel) return;
  const currentSelected = sel.value;
  sel.innerHTML = "";

  years.forEach(yr => {
    const opt = document.createElement("option");
    opt.value = yr;
    opt.textContent = `${yr} (Financial Year)`;
    sel.appendChild(opt);
  });

  const allOpt = document.createElement("option");
  allOpt.value = "ALL";
  allOpt.textContent = "All Time (Cumulative)";
  sel.appendChild(allOpt);

  if (currentSelected && years.includes(parseInt(currentSelected))) {
    sel.value = currentSelected;
  } else if (years.length > 0) {
    sel.value = years[0];
  }
}

function handleReportTypeChange() {
  const typeSel = document.getElementById("report-select-type");
  const yrContainer = document.getElementById("report-year-container");
  if (!typeSel) return;

  const val = typeSel.value;
  if (yrContainer) {
    if (val === "LOANS_STATEMENT" || val === "PAYMENT_ADVICE") {
      yrContainer.style.opacity = "0.5";
      yrContainer.style.pointerEvents = "none";
    } else {
      yrContainer.style.opacity = "1";
      yrContainer.style.pointerEvents = "auto";
    }
  }
  generateCurrentReport();
}

async function generateCurrentReport() {
  const memberId = currentUser ? currentUser.id : null;
  if (!memberId) return;

  const typeSel = document.getElementById("report-select-type");
  const yearSel = document.getElementById("report-select-year");
  const reportType = typeSel ? typeSel.value : "PASSBOOK_LEDGER";
  const yearVal = yearSel ? yearSel.value : "2026";
  const yearParam = (yearVal === "ALL" || !yearVal) ? "" : `?year=${yearVal}`;

  const bannerEl = document.getElementById("statement-banner");
  const periodLbl = document.getElementById("statement-period-label");
  const genAtLbl = document.getElementById("statement-generated-at");
  const kpiGrid = document.getElementById("statement-kpi-grid");
  const thead = document.getElementById("statement-table-head");
  const tbody = document.getElementById("statement-table-body");
  const tfoot = document.getElementById("statement-table-foot");

  if (genAtLbl) genAtLbl.textContent = new Date().toLocaleString();
  if (tbody) {
    tbody.innerHTML = `<tr><td colspan="6" class="p-8 text-center text-slate-400">Loading ${reportType.replace(/_/g, " ").toLowerCase()} statement...</td></tr>`;
  }

  try {
    if (reportType === "PASSBOOK_LEDGER") {
      const res = await fetch(`${API_BASE_URL}/members/${memberId}/reports/ledger${yearParam}`);
      if (!res.ok) throw new Error("Failed to load passbook ledger data.");
      const json = await res.json();
      currentReportData = json.data;
      renderPassbookLedgerView(currentReportData, bannerEl, periodLbl, kpiGrid, thead, tbody, tfoot);
    } else if (reportType === "ALL_CREDITS") {
      const res = await fetch(`${API_BASE_URL}/members/${memberId}/reports/credits${yearParam}`);
      if (!res.ok) throw new Error("Failed to load credits statement data.");
      const json = await res.json();
      currentReportData = json.data;
      renderAllCreditsView(currentReportData, bannerEl, periodLbl, kpiGrid, thead, tbody, tfoot);
    } else if (reportType === "ALL_DEBITS") {
      const res = await fetch(`${API_BASE_URL}/members/${memberId}/reports/debits${yearParam}`);
      if (!res.ok) throw new Error("Failed to load debits statement data.");
      const json = await res.json();
      currentReportData = json.data;
      renderAllDebitsView(currentReportData, bannerEl, periodLbl, kpiGrid, thead, tbody, tfoot);
    } else if (reportType === "PAYMENT_ADVICE") {
      const res = await fetch(`${API_BASE_URL}/members/${memberId}/payment-advices`);
      if (!res.ok) throw new Error("Failed to load payment advices history.");
      const json = await res.json();
      currentReportData = json.data;
      renderPaymentAdviceHistoryView(currentReportData, bannerEl, periodLbl, kpiGrid, thead, tbody, tfoot);
    } else if (reportType === "LOANS_STATEMENT") {
      const res = await fetch(`${API_BASE_URL}/members/${memberId}/reports/loans`);
      if (!res.ok) throw new Error("Failed to load loan facilities data.");
      const json = await res.json();
      currentReportData = json.data;
      renderLoansStatementView(currentReportData, bannerEl, periodLbl, kpiGrid, thead, tbody, tfoot);
    }
  } catch (err) {
    console.error("Error generating report:", err);
    if (tbody) {
      tbody.innerHTML = `<tr><td colspan="6" class="p-8 text-center text-rose-500 font-semibold">⚠️ Failed to load statement: ${err.message}</td></tr>`;
    }
  }
}

function renderPassbookLedgerView(data, bannerEl, periodLbl, kpiGrid, thead, tbody, tfoot) {
  if (bannerEl) bannerEl.textContent = `ANNUAL PASSBOOK STATEMENT • ${data.period_label.toUpperCase()}`;
  if (periodLbl) periodLbl.textContent = data.period_label;

  const op = data.opening_balances || {};
  const cl = data.closing_balances || {};
  const mov = data.period_movements || {};

  if (kpiGrid) {
    kpiGrid.className = "grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs";
    kpiGrid.innerHTML = `
      <div class="bg-slate-50 p-3 rounded-xl border border-slate-200">
        <span class="text-[10px] uppercase font-bold text-slate-500 block">Opening Net Equity</span>
        <h4 class="text-base font-black text-slate-800 mt-1">${formatNaira(op.total_equity || 0)}</h4>
        <span class="text-[10px] text-slate-400 block mt-0.5">Savings: ${formatNaira(op.regular_savings || 0)}</span>
      </div>
      <div class="bg-emerald-50/70 p-3 rounded-xl border border-emerald-200">
        <span class="text-[10px] uppercase font-bold text-emerald-800 block">Total Inward Credits</span>
        <h4 class="text-base font-black text-emerald-700 mt-1">${formatNaira(mov.total_credits || 0)}</h4>
        <span class="text-[10px] text-emerald-600 block mt-0.5">Savings: ${formatNaira(mov.credits_savings || 0)}</span>
      </div>
      <div class="bg-rose-50/70 p-3 rounded-xl border border-rose-200">
        <span class="text-[10px] uppercase font-bold text-rose-800 block">Total Outward Debits</span>
        <h4 class="text-base font-black text-rose-700 mt-1">${formatNaira(mov.total_debits || 0)}</h4>
        <span class="text-[10px] text-rose-600 block mt-0.5">Payouts: ${formatNaira(mov.debits_savings || 0)}</span>
      </div>
      <div class="bg-indigo-50/70 p-3 rounded-xl border border-indigo-200">
        <span class="text-[10px] uppercase font-bold text-indigo-900 block">Closing Net Equity</span>
        <h4 class="text-base font-black text-indigo-950 mt-1">${formatNaira(cl.total_equity || 0)}</h4>
        <span class="text-[10px] text-indigo-700 block mt-0.5">Shares: ${formatNaira(cl.share_capital || 0)} (${cl.share_units || 0} Units)</span>
      </div>
      <div class="bg-teal-50/70 p-3 rounded-xl border border-teal-200">
        <span class="text-[10px] uppercase font-bold text-teal-800 block">2× Borrowing Limit</span>
        <h4 class="text-base font-black text-teal-700 mt-1">${formatNaira(cl.ordinary_loan_capacity_2x || 0)}</h4>
        <span class="text-[10px] text-teal-600 block mt-0.5">0.0% Compounding Interest</span>
      </div>
    `;
  }

  if (thead) {
    thead.innerHTML = `
      <tr>
        <th class="p-3">Date / Ref</th>
        <th class="p-3">Category</th>
        <th class="p-3">Narration &amp; Channel</th>
        <th class="p-3 text-right">Inward (CR)</th>
        <th class="p-3 text-right">Outward (DR)</th>
        <th class="p-3 text-right">Running Net Equity</th>
      </tr>
    `;
  }

  const entries = data.entries || [];
  if (tbody) {
    if (entries.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-slate-400">No transactions recorded during this financial calendar period.</td></tr>`;
    } else {
      tbody.innerHTML = entries.map(e => {
        const isCredit = e.transaction_type === "CREDIT";
        const crStr = isCredit ? `<span class="font-bold text-emerald-700">+${formatNaira(e.amount)}</span>` : `<span class="text-slate-300">-</span>`;
        const drStr = !isCredit ? `<span class="font-bold text-rose-700">-${formatNaira(e.amount)}</span>` : `<span class="text-slate-300">-</span>`;
        const dtStr = (e.transaction_date || "").slice(0, 16);
        const catStr = (e.ledger_category || "").replace(/_/g, " ");

        return `
          <tr class="hover:bg-slate-50 transition">
            <td class="p-3">
              <div class="font-mono font-bold text-slate-800 text-[11px]">${dtStr}</div>
              <div class="font-mono text-[10px] text-slate-400">${e.transaction_ref}</div>
            </td>
            <td class="p-3">
              <span class="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-slate-100 text-slate-700">
                ${catStr}
              </span>
            </td>
            <td class="p-3 text-slate-600 text-[11px]">
              <div>${e.narration || e.channel_reference || '-'}</div>
              <div class="text-[10px] text-slate-400">${(e.payment_method || '').replace(/_/g, ' ')}</div>
            </td>
            <td class="p-3 text-right">${crStr}</td>
            <td class="p-3 text-right">${drStr}</td>
            <td class="p-3 text-right font-mono font-bold text-slate-900">${formatNaira(e.running_total || 0)}</td>
          </tr>
        `;
      }).join("");
    }
  }

  if (tfoot) {
    tfoot.innerHTML = `
      <tr>
        <td colspan="3" class="p-3">
          <span>PERIOD CLOSING RECONCILIATION (${entries.length} Transactions)</span>
          <span class="text-amber-300 ml-2 font-normal">Net Movement: ${formatNaira(mov.net_movement || 0)}</span>
        </td>
        <td class="p-3 text-right text-emerald-300">${formatNaira(mov.total_credits || 0)}</td>
        <td class="p-3 text-right text-rose-300">${formatNaira(mov.total_debits || 0)}</td>
        <td class="p-3 text-right text-amber-300 font-mono">${formatNaira(cl.total_equity || 0)}</td>
      </tr>
    `;
  }
}

function renderAllCreditsView(data, bannerEl, periodLbl, kpiGrid, thead, tbody, tfoot) {
  if (bannerEl) bannerEl.textContent = `INWARD PAYMENTS & CREDITS • ${data.period_label.toUpperCase()}`;
  if (periodLbl) periodLbl.textContent = data.period_label;

  const summ = data.summary || {};
  const catBd = summ.category_breakdown || {};

  if (kpiGrid) {
    kpiGrid.className = "grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs";
    kpiGrid.innerHTML = `
      <div class="bg-emerald-50/70 p-3 rounded-xl border border-emerald-200">
        <span class="text-[10px] uppercase font-bold text-emerald-800 block">Total Inflow</span>
        <h4 class="text-base font-black text-emerald-700 mt-1">${formatNaira(summ.total_remitted || 0)}</h4>
        <span class="text-[10px] text-emerald-600 block mt-0.5">Fully Settled</span>
      </div>
      <div class="bg-slate-50 p-3 rounded-xl border border-slate-200">
        <span class="text-[10px] uppercase font-bold text-slate-500 block">Inward Entries</span>
        <h4 class="text-base font-black text-slate-800 mt-1">${summ.remittance_count || 0}</h4>
        <span class="text-[10px] text-slate-400 block mt-0.5">Deposits &amp; Transfers</span>
      </div>
      <div class="bg-blue-50/70 p-3 rounded-xl border border-blue-200">
        <span class="text-[10px] uppercase font-bold text-blue-800 block">Regular Savings</span>
        <h4 class="text-base font-black text-blue-700 mt-1">${formatNaira(catBd.SAVINGS || 0)}</h4>
        <span class="text-[10px] text-blue-600 block mt-0.5">Cash Savings</span>
      </div>
      <div class="bg-amber-50/70 p-3 rounded-xl border border-amber-200">
        <span class="text-[10px] uppercase font-bold text-amber-800 block">Share Capital</span>
        <h4 class="text-base font-black text-amber-700 mt-1">${formatNaira(catBd.SHARE_CAPITAL || 0)}</h4>
        <span class="text-[10px] text-amber-600 block mt-0.5">Share Capital</span>
      </div>
      <div class="bg-purple-50/70 p-3 rounded-xl border border-purple-200">
        <span class="text-[10px] uppercase font-bold text-purple-800 block">Welfare Pool</span>
        <h4 class="text-base font-black text-purple-700 mt-1">${formatNaira(catBd.WELFARE_FUND || 0)}</h4>
        <span class="text-[10px] text-purple-600 block mt-0.5">Welfare Pool</span>
      </div>
    `;
  }

  if (thead) {
    thead.innerHTML = `
      <tr>
        <th class="p-3">Date / Ref</th>
        <th class="p-3">Category</th>
        <th class="p-3">Payment Channel</th>
        <th class="p-3">Narration / Ref</th>
        <th class="p-3 text-right">Amount</th>
        <th class="p-3 text-center">Status</th>
      </tr>
    `;
  }

  const entries = data.entries || [];
  if (tbody) {
    if (entries.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-slate-400">No payments recorded this period.</td></tr>`;
    } else {
      tbody.innerHTML = entries.map(e => `
        <tr class="hover:bg-slate-50 transition">
          <td class="p-3">
            <div class="font-mono font-bold text-slate-800 text-[11px]">${(e.transaction_date || '').slice(0, 16)}</div>
            <div class="font-mono text-[10px] text-slate-400">${e.transaction_ref}</div>
          </td>
          <td class="p-3">
            <span class="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-emerald-50 text-emerald-800 border border-emerald-100">
              ${(e.ledger_category || '').replace(/_/g, ' ')}
            </span>
          </td>
          <td class="p-3 font-semibold text-slate-700 text-[11px]">
            ${(e.payment_method || '').replace(/_/g, ' ')}
          </td>
          <td class="p-3 text-slate-600 text-[11px]">
            <div>${e.narration || '-'}</div>
            <div class="font-mono text-[10px] text-slate-400">${e.channel_reference || ''}</div>
          </td>
          <td class="p-3 text-right font-mono font-bold text-emerald-700">+${formatNaira(e.amount)}</td>
          <td class="p-3 text-center">
            <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800">
              ✓ ${e.status || 'VERIFIED'}
            </span>
          </td>
        </tr>
      `).join("");
    }
  }

  if (tfoot) {
    tfoot.innerHTML = `
      <tr>
        <td colspan="4" class="p-3">TOTAL INWARD PAYMENTS (${entries.length} Deposits)</td>
        <td class="p-3 text-right text-emerald-300 font-mono">${formatNaira(summ.total_remitted || 0)}</td>
        <td class="p-3 text-center text-emerald-400 font-mono text-[11px]">100% AUDITED</td>
      </tr>
    `;
  }
}

function renderAllDebitsView(data, bannerEl, periodLbl, kpiGrid, thead, tbody, tfoot) {
  if (bannerEl) bannerEl.textContent = `OUTWARD PAYMENTS & CLAIMS AUDIT • ${data.period_label.toUpperCase()}`;
  if (periodLbl) periodLbl.textContent = data.period_label;

  const summ = data.summary || {};
  const catBd = summ.category_breakdown || {};

  if (kpiGrid) {
    kpiGrid.className = "grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs";
    kpiGrid.innerHTML = `
      <div class="bg-rose-50/70 p-3 rounded-xl border border-rose-200">
        <span class="text-[10px] uppercase font-bold text-rose-800 block">Total Paid</span>
        <h4 class="text-base font-black text-rose-700 mt-1">${formatNaira(summ.total_disbursed || 0)}</h4>
        <span class="text-[10px] text-rose-600 block mt-0.5">Approved Outflows</span>
      </div>
      <div class="bg-slate-50 p-3 rounded-xl border border-slate-200">
        <span class="text-[10px] uppercase font-bold text-slate-500 block">Payout Count</span>
        <h4 class="text-base font-black text-slate-800 mt-1">${summ.disbursement_count || 0}</h4>
        <span class="text-[10px] text-slate-400 block mt-0.5">Payout Vouchers</span>
      </div>
      <div class="bg-blue-50/70 p-3 rounded-xl border border-blue-200">
        <span class="text-[10px] uppercase font-bold text-blue-800 block">Savings / Target Withdrawals</span>
        <h4 class="text-base font-black text-blue-700 mt-1">${formatNaira(catBd.SAVINGS || 0)}</h4>
        <span class="text-[10px] text-blue-600 block mt-0.5">Member Principal Payouts</span>
      </div>
      <div class="bg-teal-50/70 p-3 rounded-xl border border-teal-200">
        <span class="text-[10px] uppercase font-bold text-teal-800 block">Loan Payouts</span>
        <h4 class="text-base font-black text-teal-700 mt-1">${formatNaira(catBd.LOAN_DISBURSEMENT || 0)}</h4>
        <span class="text-[10px] text-teal-600 block mt-0.5">Direct NUBAN Credits</span>
      </div>
    `;
  }

  if (thead) {
    thead.innerHTML = `
      <tr>
        <th class="p-3">Date / Ref</th>
        <th class="p-3">Withdrawal Category</th>
        <th class="p-3">Purpose / Narration</th>
        <th class="p-3">Beneficiary / Channel</th>
        <th class="p-3 text-right">Amount</th>
        <th class="p-3 text-center">Status</th>
      </tr>
    `;
  }

  const entries = data.entries || [];
  if (tbody) {
    if (entries.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-slate-400">No outward debits or claims recorded during this period.</td></tr>`;
    } else {
      tbody.innerHTML = entries.map(e => `
        <tr class="hover:bg-slate-50 transition">
          <td class="p-3">
            <div class="font-mono font-bold text-slate-800 text-[11px]">${(e.transaction_date || '').slice(0, 16)}</div>
            <div class="font-mono text-[10px] text-slate-400">${e.transaction_ref}</div>
          </td>
          <td class="p-3">
            <span class="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-rose-50 text-rose-800 border border-rose-100">
              ${(e.ledger_category || '').replace(/_/g, ' ')}
            </span>
          </td>
          <td class="p-3 text-slate-700 text-[11px]">
            ${e.narration || 'Withdrawal Outflow'}
          </td>
          <td class="p-3 text-slate-600 text-[11px]">
            <div>${e.channel_reference || e.payment_method || '-'}</div>
          </td>
          <td class="p-3 text-right font-mono font-bold text-rose-700">-${formatNaira(e.amount)}</td>
          <td class="p-3 text-center">
            <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-800">
              ✓ ${e.status || 'VERIFIED'}
            </span>
          </td>
        </tr>
      `).join("");
    }
  }

  if (tfoot) {
    tfoot.innerHTML = `
      <tr>
        <td colspan="4" class="p-3">TOTAL OUTWARD WITHDRAWALS (${entries.length} Payouts)</td>
        <td class="p-3 text-right text-rose-300 font-mono">${formatNaira(summ.total_disbursed || 0)}</td>
        <td class="p-3 text-center text-slate-300 font-mono text-[11px]">SETTLED</td>
      </tr>
    `;
  }
}

function renderPaymentAdviceHistoryView(advices, bannerEl, periodLbl, kpiGrid, thead, tbody, tfoot) {
  if (bannerEl) bannerEl.textContent = `MONTHLY PAYMENT ADVICES HISTORY`;
  if (periodLbl) periodLbl.textContent = "All Monthly Assessments";

  let totalAdv = 0;
  let totalPaid = 0;
  let totalOut = 0;
  (advices || []).forEach(a => {
    totalAdv += parseFloat(a.total_expected_amount || 0);
    totalPaid += parseFloat(a.total_amount_paid || 0);
    totalOut += parseFloat(a.outstanding_balance || 0);
  });

  if (kpiGrid) {
    kpiGrid.className = "grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs";
    kpiGrid.innerHTML = `
      <div class="bg-indigo-50/70 p-4 rounded-xl border border-indigo-200">
        <span class="text-[10px] uppercase font-bold text-indigo-900 block">Total Advised Assessments</span>
        <h4 class="text-xl font-black text-indigo-950 mt-1">${formatNaira(totalAdv)}</h4>
        <span class="text-[10px] text-indigo-700 block mt-0.5">Across all billing cycles</span>
      </div>
      <div class="bg-emerald-50/70 p-4 rounded-xl border border-emerald-200">
        <span class="text-[10px] uppercase font-bold text-emerald-800 block">Total Paid So Far</span>
        <h4 class="text-xl font-black text-emerald-700 mt-1">${formatNaira(totalPaid)}</h4>
        <span class="text-[10px] text-emerald-600 block mt-0.5">Settled via payment allocations</span>
      </div>
      <div class="bg-amber-50/70 p-4 rounded-xl border border-amber-200">
        <span class="text-[10px] uppercase font-bold text-amber-800 block">Current Outstanding Balance</span>
        <h4 class="text-xl font-black text-amber-700 mt-1">${formatNaira(totalOut)}</h4>
        <span class="text-[10px] text-amber-600 block mt-0.5">Cumulative remaining dues</span>
      </div>
    `;
  }

  if (thead) {
    thead.innerHTML = `
      <tr>
        <th class="p-3">Billing Period</th>
        <th class="p-3">Advice Reference</th>
        <th class="p-3 text-right">Advised (Expected)</th>
        <th class="p-3 text-right">Paid So Far</th>
        <th class="p-3 text-right">Remaining Due</th>
        <th class="p-3 text-center">Status</th>
        <th class="p-3 text-center">Slip / PDF</th>
      </tr>
    `;
  }

  if (tbody) {
    if (!advices || advices.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-slate-400">No payment advice billing history found.</td></tr>`;
    } else {
      tbody.innerHTML = advices.map(a => {
        const isSettled = a.status === "PAID";
        const statusBadge = isSettled
          ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800">SETTLED</span>`
          : (parseFloat(a.total_amount_paid || 0) > 0
              ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-100 text-blue-800">PARTIAL</span>`
              : `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800">DUE</span>`);

        return `
          <tr class="hover:bg-slate-50 transition">
            <td class="p-3 font-bold text-slate-900">${a.billing_period}</td>
            <td class="p-3 font-mono text-slate-600 text-[11px]">${a.advice_reference}</td>
            <td class="p-3 text-right font-mono font-semibold text-slate-800">${formatNaira(a.total_expected_amount)}</td>
            <td class="p-3 text-right font-mono text-emerald-700">${formatNaira(a.total_amount_paid)}</td>
            <td class="p-3 text-right font-mono font-bold text-amber-700">${formatNaira(a.outstanding_balance)}</td>
            <td class="p-3 text-center">${statusBadge}</td>
            <td class="p-3 text-center">
              <button onclick="downloadAdvicePdfForPeriod('${a.billing_period}')" class="px-2.5 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-bold text-[10px] transition">
                📥 PDF Slip
              </button>
            </td>
          </tr>
        `;
      }).join("");
    }
  }

  if (tfoot) {
    tfoot.innerHTML = `
      <tr>
        <td colspan="2" class="p-3">TOTAL ASSESSMENTS (${advices ? advices.length : 0} Periods)</td>
        <td class="p-3 text-right text-slate-200 font-mono">${formatNaira(totalAdv)}</td>
        <td class="p-3 text-right text-emerald-300 font-mono">${formatNaira(totalPaid)}</td>
        <td class="p-3 text-right text-amber-300 font-mono">${formatNaira(totalOut)}</td>
        <td colspan="2" class="p-3 text-center text-slate-400 text-[10px]">ALLOCATIONS AUDITED</td>
      </tr>
    `;
  }
}

function renderLoansStatementView(data, bannerEl, periodLbl, kpiGrid, thead, tbody, tfoot) {
  if (bannerEl) bannerEl.textContent = `LOAN FACILITIES & AMORTIZATION STATEMENT • 0.0% INTEREST`;
  if (periodLbl) periodLbl.textContent = "Active & Historical Loan Facilities";

  const summ = data.summary || {};
  const mem = data.member || {};
  const loans = data.loans || [];

  if (kpiGrid) {
    kpiGrid.className = "grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs";
    kpiGrid.innerHTML = `
      <div class="bg-indigo-50/70 p-3 rounded-xl border border-indigo-200">
        <span class="text-[10px] uppercase font-bold text-indigo-900 block">Total Borrowed</span>
        <h4 class="text-base font-black text-indigo-950 mt-1">${formatNaira(summ.total_principal_borrowed || 0)}</h4>
        <span class="text-[10px] text-indigo-700 block mt-0.5">Principal Withdrawn</span>
      </div>
      <div class="bg-emerald-50/70 p-3 rounded-xl border border-emerald-200">
        <span class="text-[10px] uppercase font-bold text-emerald-800 block">Total Repaid</span>
        <h4 class="text-base font-black text-emerald-700 mt-1">${formatNaira(summ.total_repaid || 0)}</h4>
        <span class="text-[10px] text-emerald-600 block mt-0.5">Principal + 5% Fee</span>
      </div>
      <div class="bg-amber-50/70 p-3 rounded-xl border border-amber-200">
        <span class="text-[10px] uppercase font-bold text-amber-800 block">Outstanding Balance</span>
        <h4 class="text-base font-black text-amber-700 mt-1">${formatNaira(summ.total_outstanding_balance || 0)}</h4>
        <span class="text-[10px] text-amber-600 block mt-0.5">Scheduled Installments</span>
      </div>
      <div class="bg-blue-50/70 p-3 rounded-xl border border-blue-200">
        <span class="text-[10px] uppercase font-bold text-blue-800 block">Available Savings</span>
        <h4 class="text-base font-black text-blue-700 mt-1">${formatNaira(mem.current_savings || 0)}</h4>
        <span class="text-[10px] text-blue-600 block mt-0.5">Cash Collateral Pool</span>
      </div>
      <div class="bg-teal-50/70 p-3 rounded-xl border border-teal-200">
        <span class="text-[10px] uppercase font-bold text-teal-800 block">2× Borrowing Capacity</span>
        <h4 class="text-base font-black text-teal-700 mt-1">${formatNaira(mem.borrowing_capacity_2x || 0)}</h4>
        <span class="text-[10px] text-teal-600 block mt-0.5">0.0% Compounding Int.</span>
      </div>
    `;
  }

  if (thead) {
    thead.innerHTML = `
      <tr>
        <th class="p-3">Loan Ref / Product</th>
        <th class="p-3 text-right">Principal</th>
        <th class="p-3 text-right">Admin Fee (5%)</th>
        <th class="p-3 text-right">Total Payable</th>
        <th class="p-3 text-right">Total Paid</th>
        <th class="p-3 text-right">Outstanding</th>
        <th class="p-3 text-center">Status</th>
      </tr>
    `;
  }

  if (tbody) {
    if (loans.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="p-8 text-center text-slate-400">No loans found for this member.</td></tr>`;
    } else {
      tbody.innerHTML = loans.map(l => `
        <tr class="hover:bg-slate-50 transition">
          <td class="p-3">
            <div class="font-mono font-bold text-slate-900">${l.loan_reference}</div>
            <div class="text-[11px] text-slate-500">${l.product_name} (${l.tenure_months} Months)</div>
          </td>
          <td class="p-3 text-right font-mono font-semibold text-slate-800">${formatNaira(l.principal_amount)}</td>
          <td class="p-3 text-right font-mono text-slate-600">${formatNaira(l.admin_cost_fee)}</td>
          <td class="p-3 text-right font-mono font-semibold text-slate-800">${formatNaira(l.total_payable)}</td>
          <td class="p-3 text-right font-mono text-emerald-700 font-bold">${formatNaira(l.total_paid)}</td>
          <td class="p-3 text-right font-mono font-bold text-amber-700">${formatNaira(l.outstanding_balance)}</td>
          <td class="p-3 text-center">
            <span class="px-2 py-0.5 rounded text-[10px] font-black uppercase tracking-wider bg-slate-100 text-slate-800">
              ${l.status}
            </span>
          </td>
        </tr>
      `).join("");
    }
  }

  if (tfoot) {
    tfoot.innerHTML = `
      <tr>
        <td class="p-3">TOTAL FACILITIES (${loans.length})</td>
        <td class="p-3 text-right text-slate-200 font-mono">${formatNaira(summ.total_principal_borrowed || 0)}</td>
        <td class="p-3 text-right text-slate-300 font-mono">${formatNaira((summ.total_principal_borrowed || 0) * 0.05)}</td>
        <td class="p-3 text-right text-slate-200 font-mono">${formatNaira((summ.total_principal_borrowed || 0) * 1.05)}</td>
        <td class="p-3 text-right text-emerald-300 font-mono">${formatNaira(summ.total_repaid || 0)}</td>
        <td class="p-3 text-right text-amber-300 font-mono">${formatNaira(summ.total_outstanding_balance || 0)}</td>
        <td class="p-3 text-center text-slate-300 text-[10px]">CAP C15 COMPLIANT</td>
      </tr>
    `;
  }
}

async function downloadCurrentReportPDF() {
  const memberId = currentUser ? currentUser.id : null;
  const token = localStorage.getItem("wbmf_session_token");
  if (!memberId || !token) {
    alert("Please sign in to download your official statement.");
    return;
  }

  const typeSel = document.getElementById("report-select-type");
  const yearSel = document.getElementById("report-select-year");
  const reportType = typeSel ? typeSel.value : "PASSBOOK_LEDGER";
  const yearVal = yearSel ? yearSel.value : "2026";
  const yearParam = (yearVal === "ALL" || !yearVal) ? "" : `&year=${yearVal}`;

  const btn = document.getElementById("btn-download-report-pdf");
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span>↻</span><span>Generating PDF...</span>`;
  }

  let endpoint = "";
  let defFilename = "";

  if (reportType === "PASSBOOK_LEDGER") {
    endpoint = `${API_BASE_URL}/members/${memberId}/reports/ledger/pdf?${yearParam.replace('&', '')}`;
    defFilename = `Wealthbridge_Passbook_Ledger_${yearVal}.pdf`;
  } else if (reportType === "ALL_CREDITS") {
    endpoint = `${API_BASE_URL}/members/${memberId}/reports/credits/pdf?${yearParam.replace('&', '')}`;
    defFilename = `Wealthbridge_Credits_Audit_${yearVal}.pdf`;
  } else if (reportType === "ALL_DEBITS") {
    endpoint = `${API_BASE_URL}/members/${memberId}/reports/debits/pdf?${yearParam.replace('&', '')}`;
    defFilename = `Wealthbridge_Debits_Audit_${yearVal}.pdf`;
  } else if (reportType === "PAYMENT_ADVICE") {
    endpoint = `${API_BASE_URL}/members/${memberId}/payment-advice/current/pdf`;
    defFilename = `Wealthbridge_Payment_Advice.pdf`;
  } else if (reportType === "LOANS_STATEMENT") {
    endpoint = `${API_BASE_URL}/members/${memberId}/reports/loans/pdf`;
    defFilename = `Wealthbridge_Loans_Statement.pdf`;
  }

  try {
    await downloadAuthenticatedFile(endpoint, defFilename);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<span>📥</span><span>Download PDF</span>`;
    }
  }
}

async function downloadAdvicePdfForPeriod(billingPeriod) {
  const memberId = currentUser ? currentUser.id : null;
  if (!memberId) return;

  const url = `${API_BASE_URL}/members/${memberId}/payment-advice/current/pdf?period=${encodeURIComponent(billingPeriod)}`;
  await downloadAuthenticatedFile(url, `Wealthbridge_Advice_${billingPeriod}.pdf`);
}

function printCurrentReportStatement() {
  window.print();
}
window.printCurrentReportStatement = printCurrentReportStatement;


// =============================================================================
// ELECTRONIC MEMBERSHIP ID CARD (FRONT & BACK VIEWS + VECTOR PDF GENERATION)
// =============================================================================
async function openElectronicIdModal() {
  if (!currentUser) {
    openLoginModal();
    return;
  }

  const isApproved = ["ACTIVE", "SYSTEM_ADMINISTRATOR"].includes(currentUser.membership_status) || currentUser.is_executive;
  if (!isApproved) {
    alert("Your Membership ID Card is available after Secretariat approval.\n\nOnce approved, your digital card and downloadable PDF are accessible here.");
    return;
  }

  const modal = document.getElementById("modal-electronic-id");
  if (!modal) return;

  // Hydrate Front of Card Elements
  const nameEl = document.getElementById("modal-id-name");
  const codeEl = document.getElementById("modal-id-code");
  const tierEl = document.getElementById("modal-id-tier");
  const dateEl = document.getElementById("modal-id-date");
  const ninEl = document.getElementById("modal-id-nin");
  const photoInitials = document.getElementById("modal-id-photo-initials");
  const photoImg = document.getElementById("modal-id-photo-img");

  if (nameEl) nameEl.textContent = currentUser.full_name || "Member";
  if (codeEl) codeEl.textContent = currentUser.member_code || "WMC-2026-001";
  if (tierEl) tierEl.textContent = currentUser.contribution_tier || "STANDARD";
  if (dateEl) {
    const rawDate = currentUser.date_of_admission || currentUser.created_at || "2026-09-26";
    dateEl.textContent = String(rawDate).split("T")[0];
  }
  if (ninEl) {
    const ninStr = String(currentUser.nin || "");
    ninEl.textContent = ninStr.length >= 4 ? `******${ninStr.slice(-4)}` : "******0000";
  }

  // Passport photo handling
  if (currentUser.passport_photo && photoImg && photoInitials) {
    photoImg.src = currentUser.passport_photo;
    photoImg.classList.remove("hidden");
    photoInitials.classList.add("hidden");
  } else if (photoImg && photoInitials) {
    photoImg.classList.add("hidden");
    photoInitials.classList.remove("hidden");
    const parts = (currentUser.full_name || "QA").trim().split(" ");
    photoInitials.textContent = parts.length > 1 ? (parts[0][0] + parts[parts.length - 1][0]).toUpperCase() : parts[0].substring(0, 2).toUpperCase();
  }

  // Button handling for approved cooperators
  const downloadBtn = document.getElementById("btn-modal-download-pdf-id");
  if (downloadBtn) {
    downloadBtn.disabled = false;
    downloadBtn.classList.remove("opacity-50", "cursor-not-allowed");
    downloadBtn.innerHTML = `<span>📥</span><span>Download Vector PDF</span>`;
  }

  // Hydrate Back of Card Dual Signatures (Dynamic President & General Secretary)
  try {
    const sigRes = await fetch(`${API_BASE_URL}/governance/signatories`);
    if (sigRes.ok) {
      const sigData = await sigRes.json();
      const sigs = sigData.data || sigData;
      const secSigEl = document.getElementById("idcard-sec-signature");
      const secTitleEl = document.getElementById("idcard-sec-title");
      const presSigEl = document.getElementById("idcard-pres-signature");
      const presTitleEl = document.getElementById("idcard-pres-title");

      if (secSigEl && sigs.general_secretary) {
        secSigEl.textContent = sigs.general_secretary.name;
      }
      if (secTitleEl && sigs.general_secretary) {
        secTitleEl.textContent = sigs.general_secretary.title;
      }
      if (presSigEl && sigs.president) {
        presSigEl.textContent = sigs.president.name;
      }
      if (presTitleEl && sigs.president) {
        presTitleEl.textContent = sigs.president.title;
      }
    }
  } catch (sigErr) {
    console.warn("Could not load dynamic signatories for ID Card:", sigErr);
  }

  modal.classList.remove("hidden");
}
window.openElectronicIdModal = openElectronicIdModal;

function closeElectronicIdModal() {
  const modal = document.getElementById("modal-electronic-id");
  if (modal) modal.classList.add("hidden");
}
window.closeElectronicIdModal = closeElectronicIdModal;

async function downloadMemberIdCardPDF() {
  if (!currentUser) {
    openLoginModal();
    return;
  }

  const isApproved = ["ACTIVE", "SYSTEM_ADMINISTRATOR"].includes(currentUser.membership_status) || currentUser.is_executive;
  if (!isApproved) {
    alert("Your Membership ID Card is locked pending Secretariat approval.");
    return;
  }

  const memberId = currentUser.id;
  const endpoint = `${API_BASE_URL}/members/${memberId}/id-card/pdf`;

  const btnModal = document.getElementById("btn-modal-download-pdf-id");
  const btnProf = document.getElementById("btn-profile-download-id");
  const updateBtns = (txt) => {
    if (btnModal) btnModal.innerHTML = txt;
    if (btnProf) btnProf.innerHTML = txt;
  };

  try {
    updateBtns(`<span>⏳</span><span>Generating Card...</span>`);
    await downloadAuthenticatedFile(endpoint, `Wealthbridge_ID_Card_${currentUser.member_code || memberId}.pdf`);
  } finally {
    updateBtns(`<span>📥</span><span>Download Vector PDF</span>`);
  }
}
window.downloadMemberIdCardPDF = downloadMemberIdCardPDF;

function printMemberIdCard() {
  window.print();
}
window.printMemberIdCard = printMemberIdCard;

// =============================================================================
// COMPREHENSIVE COOPERATIVE GOVERNANCE SUITE ENGINE
// =============================================================================

// -----------------------------------------------------------------------------
// 1. APPLICANT DOSSIER INSPECTION DRAWER (SECRETARIAT & ADMIN)
// -----------------------------------------------------------------------------
let currentInspectingMemberId = null;

async function openApplicantDossier(memberId) {
  currentInspectingMemberId = memberId;
  const modal = document.getElementById("modal-applicant-dossier");
  if (!modal) return;

  const loader = document.getElementById("dossier-loading-indicator");
  const content = document.getElementById("dossier-content");
  if (loader) loader.classList.remove("hidden");
  if (content) content.classList.add("hidden");
  modal.classList.remove("hidden");

  try {
    const res = await fetch(`${API_BASE_URL}/admin/pending-members/${memberId}/dossier`);
    if (!res.ok) throw new Error("Failed to load applicant dossier");
    const d = await res.json();
    const payload = d.data || d;
    const m = payload.member || {};
    const nok = payload.next_of_kin || {};
    const docs = payload.documents || {};
    const kyc = payload.compulsory_kyc || payload.kyc || {};

    // Header Quick Identity
    const fullName = `${m.first_name || ''} ${m.last_name || ''}`.trim() || 'Member Applicant';
    const nameEl = document.getElementById("dossier-full-name") || document.getElementById("dossier-name");
    const codeEl = document.getElementById("dossier-member-code") || document.getElementById("dossier-code");
    const tierEl = document.getElementById("dossier-tier");
    const statusBadge = document.getElementById("dossier-status-badge") || document.getElementById("dossier-kyc-badge");
    const admDate = document.getElementById("dossier-admission-date") || document.getElementById("dossier-reg-date");
    const compBadge = document.getElementById("dossier-compulsory-badge");
    const memIdInput = document.getElementById("dossier-member-id");
    const photoInitials = document.getElementById("dossier-photo-initials");

    if (nameEl) nameEl.textContent = fullName;
    if (codeEl) codeEl.textContent = m.member_code || `WMC-PENDING-${m.id}`;
    if (tierEl) tierEl.textContent = `${m.contribution_tier || "STANDARD"} TIER`;
    if (statusBadge) {
      statusBadge.textContent = m.membership_status || "PENDING_KYC";
      statusBadge.className = `px-2.5 py-0.5 rounded-full text-[10px] font-bold ${m.membership_status === 'ACTIVE' ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}`;
    }
    if (admDate) admDate.textContent = `Lodged: ${(m.admission_date || m.created_at || '').substring(0, 10) || 'Recent'}`;
    if (memIdInput) memIdInput.value = m.id;
    if (photoInitials) photoInitials.textContent = `${m.first_name ? m.first_name[0] : ''}${m.last_name ? m.last_name[0] : ''}`.toUpperCase() || '--';

    const overallKycPct = m.kyc_completion_percent ?? payload.kyc_completion_percent ?? kyc.kyc_completion_percent ?? 0;
    const compPct = kyc.compulsory_score_percent ?? (kyc.is_compulsory_complete ? 100 : 0);
    const compDone = kyc.completed_count ?? (kyc.is_compulsory_complete ? 6 : 0);
    if (compBadge) {
      compBadge.innerHTML = `
        <span class="block text-white font-extrabold text-xs">${overallKycPct}% Total KYC Profile</span>
        <span class="text-[10px] ${compDone === 6 ? 'text-emerald-300' : 'text-amber-300'} font-semibold">(${compDone}/6 Compulsory DVA Fields Validated)</span>
      `;
    }

    // Biodata & Contacts
    const setTxt = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val || "Not provided"; };
    setTxt("dossier-gender", m.gender);
    setTxt("dossier-marital", m.marital_status);
    setTxt("dossier-phone", m.phone);
    setTxt("dossier-email", m.email);
    setTxt("dossier-address", m.residential_address);
    setTxt("dossier-employment", m.employment_status ? `${m.employment_status.replace(/_/g, " ")}${m.employer_or_business_name ? ` (${m.employer_or_business_name})` : ''}` : "Not provided");

    // Identification & Bank
    setTxt("dossier-id-type", m.identification_type || "National Identity (NIN)");
    setTxt("dossier-id-num", m.identification_number || "No NIN provided");
    setTxt("dossier-bank-name", m.bank_name || "Commercial Bank not set");
    setTxt("dossier-bank-num", m.bank_account_number || "Not provided");
    setTxt("dossier-bank-holder", m.bank_account_name || "Not provided");

    // Next of Kin
    setTxt("dossier-nok-name", nok.next_of_kin_name || m.next_of_kin_name || "Not assigned");
    setTxt("dossier-nok-rel", nok.relationship || nok.next_of_kin_relationship || m.next_of_kin_relationship || "Not specified");
    setTxt("dossier-nok-phone", nok.phone || nok.next_of_kin_phone || m.next_of_kin_phone || "Not provided");
    setTxt("dossier-nok-alloc", nok.benefit_percentage ? `${nok.benefit_percentage}%` : "100%");
    setTxt("dossier-nok-address", nok.address || nok.next_of_kin_address || m.next_of_kin_address || "Not provided");

    // Compulsory KYC 6-field Assessment Grid
    const compGrid = document.getElementById("dossier-compulsory-grid");
    if (compGrid) {
      const fieldLabels = {
        first_name: "Legal First Name",
        last_name: "Legal Surname",
        phone: "Phone Number",
        email: "Official Email Address",
        residential_address: "Residential Address",
        identification_number: "National Identity (NIN)"
      };
      const chk = kyc.compulsory_fields_status || {};
      compGrid.innerHTML = Object.keys(fieldLabels).map(k => {
        const isDone = Boolean(chk[k]);
        return `
          <div class="p-2.5 rounded-xl border ${isDone ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-amber-50 border-amber-200 text-amber-900'} flex items-center justify-between">
            <span class="font-medium text-[11px]">${fieldLabels[k]}</span>
            <span class="font-bold text-[10px]">${isDone ? '✅ Complete' : '⚠️ Missing'}</span>
          </div>
        `;
      }).join("");
    }

    // Uploaded Documents Cards
    const docsContainer = document.getElementById("dossier-docs-container");
    if (docsContainer) {
      const docTypes = [
        { key: "id_document", label: "National ID / Voter Card / Passport", icon: "🪪" },
        { key: "passport_photo", label: "Applicant Passport Photograph", icon: "👤" },
        { key: "proof_of_address", label: "Utility Bill / Proof of Address", icon: "🏠" },
        { key: "signature_specimen", label: "Authorized Signature Specimen", icon: "✍️" }
      ];

      docsContainer.innerHTML = docTypes.map(dt => {
        const doc = docs[dt.key];
        const hasDoc = Boolean(doc && doc.file_url);
        return `
          <div class="p-3.5 rounded-xl border ${hasDoc ? 'border-emerald-200 bg-emerald-50/40' : 'border-slate-200 bg-white'} flex flex-col justify-between">
            <div class="space-y-1 mb-2">
              <div class="flex items-center gap-1.5">
                <span class="text-base">${dt.icon}</span>
                <h6 class="font-bold text-slate-800 text-[11px] leading-tight">${dt.label}</h6>
              </div>
              <p class="text-[9px] text-slate-500">${hasDoc ? `Uploaded: ${doc.file_name || 'Document'}` : 'No document file submitted'}</p>
            </div>
            <div class="pt-2 border-t ${hasDoc ? 'border-emerald-100' : 'border-slate-100'} flex items-center justify-between">
              ${hasDoc ? `
                <a href="${doc.file_url}" target="_blank" class="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[9px] transition inline-flex items-center gap-1">
                  <span>👁️</span><span>Inspect</span>
                </a>
                <span class="text-[9px] text-emerald-700 font-mono font-bold">Verified</span>
              ` : `
                <span class="text-[9px] font-bold text-amber-700 bg-amber-100 px-2 py-0.5 rounded">Pending</span>
              `}
            </div>
          </div>
        `;
      }).join("");
    }

    if (loader) loader.classList.add("hidden");
    if (content) content.classList.remove("hidden");

  } catch (err) {
    console.error("Error opening dossier:", err);
    if (loader) loader.innerHTML = `<span class="text-rose-600 font-bold">⚠️ Failed to load applicant dossier: ${err.message}</span>`;
  }
}
window.openApplicantDossier = openApplicantDossier;

function closeApplicantDossier() {
  const modal = document.getElementById("modal-applicant-dossier");
  if (modal) modal.classList.add("hidden");
  currentInspectingMemberId = null;
}
window.closeApplicantDossier = closeApplicantDossier;
window.closeApplicantDossierModal = closeApplicantDossier;

async function approveApplicantDossier() {
  if (!currentInspectingMemberId) return;
  if (!confirm(`Approve membership for ID #${currentInspectingMemberId}?`)) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/approve-member`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        member_id: currentInspectingMemberId,
        officer_id: currentUser ? currentUser.id : 2
      })
    });
    const data = await res.json();
    if (res.ok) {
      alert("✅ Membership approved! Account details unlocked.");
      closeApplicantDossier();
      loadPendingMembers();
      loadExecMembersRegistry();
      loadExecutiveMetrics();
    } else {
      alert("Error: " + (data.detail || "Approval failed"));
    }
  } catch (err) {
    alert("Connection error occurred while approving applicant.");
  }
}
window.approveApplicantDossier = approveApplicantDossier;

async function rejectApplicantDossier() {
  if (!currentInspectingMemberId) return;
  const reason = prompt("Enter a reason for declining this membership application:");
  if (!reason) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/reject-member`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        member_id: currentInspectingMemberId,
        officer_id: currentUser ? currentUser.id : 2,
        reason: reason
      })
    });
    const data = await res.json();
    if (res.ok) {
      alert("Application recorded as Declined.");
      closeApplicantDossier();
      loadPendingMembers();
    } else {
      alert("Error: " + (data.detail || "Rejection failed"));
    }
  } catch (err) {
    alert("Connection error occurred while rejecting application.");
  }
}
window.rejectApplicantDossier = rejectApplicantDossier;


// -----------------------------------------------------------------------------
// 2. MEMBER LOAN APPLICATIONS & PROGRESS TRACKER
// -----------------------------------------------------------------------------
let currentLoanApplicationsTab = "active";
let cachedMemberLoans = [];

function switchLoanApplicationsTab(tabName) {
  currentLoanApplicationsTab = tabName;

  const btnActive = document.getElementById("tab-loans-active");
  const btnArchived = document.getElementById("tab-loans-archived");
  const btnAll = document.getElementById("tab-loans-all");

  const activeClasses = ["bg-white", "text-wmcNavy-950", "shadow-xs", "font-bold"];

  [btnActive, btnArchived, btnAll].forEach(btn => {
    if (!btn) return;
    btn.classList.remove(...activeClasses);
    btn.classList.remove("font-bold");
    if (!btn.classList.contains("text-slate-500")) btn.classList.add("text-slate-500");
  });

  let targetBtn = btnActive;
  if (tabName === "archived") targetBtn = btnArchived;
  else if (tabName === "all") targetBtn = btnAll;

  if (targetBtn) {
    targetBtn.classList.remove("text-slate-500");
    targetBtn.classList.add(...activeClasses);
  }

  renderMemberLoanApplications();
}
window.switchLoanApplicationsTab = switchLoanApplicationsTab;

function renderMemberLoanApplications() {
  const container = document.getElementById("member-loans-list");
  if (!container) return;

  const loans = cachedMemberLoans || [];

  // Filter based on selected tab
  let filtered = [];
  if (currentLoanApplicationsTab === "active") {
    filtered = loans.filter(l => l.status !== "CANCELLED" && l.status !== "WITHDRAWN");
  } else if (currentLoanApplicationsTab === "archived") {
    filtered = loans.filter(l => l.status === "CANCELLED" || l.status === "WITHDRAWN");
  } else {
    filtered = loans;
  }

  if (filtered.length === 0) {
    if (currentLoanApplicationsTab === "archived") {
      container.innerHTML = `
        <div class="p-8 rounded-2xl bg-slate-50 border border-slate-200 text-center space-y-3">
          <span class="text-3xl">🗄️</span>
          <h4 class="font-bold text-slate-700 text-sm">No Cancelled or Archived Applications</h4>
          <p class="text-xs text-slate-500 max-w-md mx-auto">
            You currently have no cancelled or withdrawn loan applications on file. All past cancellations are archived here.
          </p>
        </div>
      `;
    } else {
      container.innerHTML = `
        <div class="p-8 rounded-2xl bg-slate-50 border border-slate-200 text-center space-y-3">
          <span class="text-3xl">🤝</span>
          <h4 class="font-bold text-slate-700 text-sm">${currentLoanApplicationsTab === 'active' ? 'No Active Loan Applications' : 'No Loan Applications on File'}</h4>
          <p class="text-xs text-slate-500 max-w-md mx-auto">
            ${currentLoanApplicationsTab === 'active' ? 'You have no active or pending loan requests. Qualified members can apply for credit facilities.' : 'You have no loan applications on file.'}
          </p>
          <button onclick="openLoanModal()" class="px-4 py-2 rounded-xl btn-primary font-bold text-xs shadow-md">
            Apply for Loan Facility
          </button>
        </div>
      `;
    }
    return;
  }

  container.innerHTML = filtered.map(l => {
    const pct = l.approval_level_percent || 0;
    const isDeclined = l.status === "DECLINED";
    const isAppealed = l.status === "APPEALED" || l.has_pending_appeal;
    const isApproved = l.status === "ACTIVE";
    const isCancelled = l.status === "CANCELLED" || l.status === "WITHDRAWN";
    const tenure = l.tenure_months || l.repayment_months || 6;
    const monthly = l.monthly_installment || l.monthly_repayment_ngn || 0;
    const prodName = l.product_name || "Ordinary loan (*2 of savings)";

    const guarantorsHtml = (l.guarantors && l.guarantors.length > 0)
      ? `<div class="text-[11px] text-slate-500 flex flex-wrap items-center gap-1.5 pt-1">
           <span class="font-bold text-slate-700">Guarantor(s):</span>
           ${l.guarantors.map(g => `<span class="bg-indigo-50/70 text-indigo-900 px-2 py-0.5 rounded-md border border-indigo-200 font-mono text-[10px]">👤 ${g.first_name} ${g.last_name} (₦${parseFloat(g.guaranteed_amount).toLocaleString()})</span>`).join("")}
         </div>`
      : "";

    // Action buttons based on statutory rule:
    let actionButtonsHtml = "";
    if (isCancelled) {
      actionButtonsHtml = `<div class="text-xs text-slate-400 font-semibold italic pt-2 border-t border-slate-100 flex items-center justify-between">
        <span>Application Cancelled &bull; Archived for Recordkeeping</span>
        <button type="button" onclick="openLoanModal()" class="px-3 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 text-xs font-bold transition">Apply Fresh Loan</button>
      </div>`;
    } else if (!isDeclined && pct === 0 && l.status === "PENDING") {
      actionButtonsHtml = `
        <div class="flex items-center gap-2 pt-2 border-t border-slate-100">
          <button type="button" onclick="openModifyLoanModal(${l.id}, ${l.principal_amount}, ${tenure}, '${(l.purpose_narration || '').replace(/'/g, "\'")}', ${l.product_id || 1})" class="px-3.5 py-1.5 rounded-xl bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 text-xs font-bold transition flex items-center gap-1 active:scale-95">
            <span>✏️</span>
            <span>Modify Request</span>
          </button>
          <button type="button" onclick="cancelLoanRequest(${l.id})" class="px-3.5 py-1.5 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-200 text-xs font-bold transition flex items-center gap-1 active:scale-95">
            <span>🗑️</span>
            <span>Cancel Request</span>
          </button>
        </div>
      `;
    } else if (!isDeclined && pct >= 33) {
      actionButtonsHtml = `
        <div class="text-[11px] font-bold text-slate-400 pt-2 border-t border-slate-100 flex items-center gap-1.5">
          <span>🔒</span>
          <span>Committee review passed (${pct}% in pipeline) &bull; Modifications locked</span>
        </div>
      `;
    } else if (isDeclined) {
      actionButtonsHtml = `
        <div class="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100">
          <button type="button" onclick="openModifyLoanModal(${l.id}, ${l.principal_amount}, ${tenure}, '${(l.purpose_narration || '').replace(/'/g, "\'")}', ${l.product_id || 1})" class="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-xs shadow-md transition flex items-center gap-1.5 active:scale-95">
            <span>✏️</span>
            <span>Modify &amp; Resubmit</span>
          </button>
          <button type="button" onclick="openLoanAppealModal(${l.id}, '${l.loan_reference}', '${(l.decline_reason || '').replace(/'/g, "\'")}')" class="px-3.5 py-2 rounded-xl bg-gradient-to-r from-rose-600 to-indigo-600 hover:from-rose-500 hover:to-indigo-500 text-white font-bold text-xs shadow-md transition flex items-center gap-1.5 active:scale-95">
            <span>⚖️</span>
            <span>File Appeal</span>
          </button>
          <button type="button" onclick="cancelLoanRequest(${l.id})" class="px-3.5 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-300 font-bold text-xs transition flex items-center gap-1.5 active:scale-95">
            <span>🗑️</span>
            <span>Cancel Request</span>
          </button>
        </div>
      `;
    }

    return `
      <div class="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-4">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-100">
          <div>
            <div class="flex items-center gap-2">
              <span class="font-mono font-bold text-xs text-indigo-900 bg-indigo-50 px-2.5 py-0.5 rounded-full border border-indigo-200">
                ${l.loan_reference}
              </span>
              <span class="text-xs font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">${prodName}</span>
              <span class="text-xs text-slate-400 font-mono">Applied: ${(l.application_date || '').substring(0, 10)}</span>
            </div>
            <h4 class="text-base font-black text-wmcNavy-950 mt-1">
              ₦${parseFloat(l.principal_amount || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}
              <span class="text-xs font-normal text-slate-500">over ${tenure} Months (₦${parseFloat(monthly).toLocaleString(undefined, { minimumFractionDigits: 2 })}/mo)</span>
            </h4>
            ${guarantorsHtml}
          </div>

          <div>
            ${isApproved ? `
              <span class="px-3 py-1 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800 border border-emerald-200">
                ✅ 100% Paid Out &amp; Active
              </span>
              <button type="button" onclick="downloadLoanOfferSchedulePdf(${l.id}, '${l.loan_reference}')" class="ml-2 px-3 py-1 rounded-full text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white transition shadow-sm">
                📄 Offer &amp; Schedule PDF
              </button>
            ` : isCancelled ? `
              <span class="px-3 py-1 rounded-full text-xs font-bold bg-slate-100 text-slate-600 border border-slate-300">
                🗑️ Application Cancelled
              </span>
            ` : isDeclined ? `
              <span class="px-3 py-1 rounded-full text-xs font-bold bg-rose-100 text-rose-800 border border-rose-200">
                ❌ Application Declined
              </span>
            ` : isAppealed ? `
              <span class="px-3 py-1 rounded-full text-xs font-bold bg-blue-100 text-blue-800 border border-blue-200">
                ⚖️ Under Appeal Review (${pct}%)
              </span>
            ` : `
              <span class="px-3 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-800 border border-amber-200">
                ⏳ ${pct}% Approved &bull; In Vetting
              </span>
            `}
          </div>
        </div>

        <!-- 4-Stage Approval Progress Meter -->
        <div class="space-y-2">
          <div class="flex justify-between items-center text-xs">
            <span class="font-bold text-slate-700">Approval Level Progress</span>
            <span class="font-mono font-extrabold ${pct === 100 ? 'text-emerald-600' : 'text-indigo-600'}">${pct}% / 100%</span>
          </div>
          <div class="w-full bg-slate-100 rounded-full h-3 overflow-hidden border border-slate-200">
            <div class="h-3 rounded-full transition-all duration-700 ${isDeclined ? 'bg-rose-500' : isCancelled ? 'bg-slate-400' : 'bg-gradient-to-r from-amber-500 via-indigo-600 to-emerald-500'}" style="width: ${pct}%"></div>
          </div>
          
          <div class="grid grid-cols-4 gap-2 text-[10px] pt-1">
            <div class="text-center ${pct >= 0 ? 'text-slate-700 font-bold' : 'text-slate-400'}">
              <span>0% Submitted</span>
            </div>
            <div class="text-center ${pct >= 33 ? 'text-indigo-600 font-bold' : 'text-slate-400'}">
              <span>33% Committee</span>
            </div>
            <div class="text-center ${pct >= 66 ? 'text-indigo-600 font-bold' : 'text-slate-400'}">
              <span>66% FinSec</span>
            </div>
            <div class="text-center ${pct >= 100 ? 'text-emerald-600 font-bold' : 'text-slate-400'}">
              <span>100% Paid Out</span>
            </div>
          </div>
        </div>

        <!-- Purpose -->
        <div class="text-xs text-slate-600">
          <strong>Purpose:</strong> ${l.purpose_narration || "General Micro-Credit"}
        </div>

        <!-- Action Buttons / Modify / Cancel -->
        ${actionButtonsHtml}

      </div>
    `;
  }).join("");
}
window.renderMemberLoanApplications = renderMemberLoanApplications;

async function loadMemberLoanApplications() {
  if (!currentUser || !currentUser.id) return;
  const container = document.getElementById("member-loans-list");
  if (!container) return;

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/loans`, {
      headers: { ...getAuthHeaders() }
    });
    if (!res.ok) throw new Error("Could not fetch loans");
    const result = await res.json();
    cachedMemberLoans = Array.isArray(result) ? result : (result.data || []);

    const activeLoans = cachedMemberLoans.filter(l => l.status !== "CANCELLED" && l.status !== "WITHDRAWN");
    const archivedLoans = cachedMemberLoans.filter(l => l.status === "CANCELLED" || l.status === "WITHDRAWN");

    // Update tab counts
    const countActiveEl = document.getElementById("loans-count-active");
    if (countActiveEl) countActiveEl.textContent = activeLoans.length;

    const countArchivedEl = document.getElementById("loans-count-archived");
    if (countArchivedEl) countArchivedEl.textContent = archivedLoans.length;

    const countAllEl = document.getElementById("loans-count-all");
    if (countAllEl) countAllEl.textContent = cachedMemberLoans.length;

    const pendingLoans = activeLoans.filter(l => l.status === "PENDING" || (l.status !== "DECLINED" && l.status !== "ACTIVE" && (l.approval_level_percent || 0) < 100));
    const totalPending = pendingLoans.reduce((sum, l) => sum + (parseFloat(l.principal_amount) || 0), 0);
    const pendingEl = document.getElementById("loans-stat-pending-amount");
    if (pendingEl) {
      pendingEl.textContent = "₦" + totalPending.toLocaleString(undefined, { minimumFractionDigits: 2 });
    }
    const pendingCountEl = document.getElementById("loans-stat-pending-count");
    if (pendingCountEl) {
      pendingCountEl.textContent = `${pendingLoans.length} Pending Application${pendingLoans.length === 1 ? '' : 's'}`;
    }

    renderMemberLoanApplications();

  } catch (err) {
    console.warn("Could not load loans:", err);
    container.innerHTML = `<div class="p-4 text-center text-xs text-rose-500">Failed to load loan applications.</div>`;
  }
}
window.loadMemberLoanApplications = loadMemberLoanApplications;


// -----------------------------------------------------------------------------
// 3. CONTESTED LOAN APPEAL MODAL
// -----------------------------------------------------------------------------
function openLoanAppealModal(loanId, loanRef, declineReason) {
  const modal = document.getElementById("modal-loan-appeal");
  if (!modal) return;

  const idInput = document.getElementById("appeal-loan-id");
  const refDisplay = document.getElementById("appeal-loan-ref");
  const reasonDisplay = document.getElementById("appeal-decline-reason") || document.getElementById("appeal-decline-reason-display");

  if (idInput) idInput.value = loanId;
  if (refDisplay) refDisplay.textContent = loanRef;
  if (reasonDisplay) reasonDisplay.textContent = declineReason || "Stipulated credit criteria not met.";

  const groundsInput = document.getElementById("appeal-comments") || document.getElementById("appeal-contest-grounds");
  if (groundsInput) groundsInput.value = "";
  const fileInput = document.getElementById("appeal-document") || document.getElementById("appeal-document-file");
  if (fileInput) fileInput.value = "";

  modal.classList.remove("hidden");
}
window.openLoanAppealModal = openLoanAppealModal;

function closeLoanAppealModal() {
  const modal = document.getElementById("modal-loan-appeal");
  if (modal) modal.classList.add("hidden");
}
window.closeLoanAppealModal = closeLoanAppealModal;

async function handleLoanAppealSubmit(e) {
  e.preventDefault();
  if (!currentUser) return;

  const loanId = document.getElementById("appeal-loan-id").value;
  const groundsEl = document.getElementById("appeal-comments") || document.getElementById("appeal-contest-grounds");
  const grounds = (groundsEl ? groundsEl.value : "").trim();
  const fileInput = document.getElementById("appeal-document") || document.getElementById("appeal-document-file");

  if (!grounds) {
    alert("Please provide the grounds for contesting this decision.");
    return;
  }

  let documentUrl = null;
  let docName = null;
  let docMime = null;

  // 1. Upload supporting evidence file if provided
  if (fileInput && fileInput.files && fileInput.files[0]) {
    const file = fileInput.files[0];
    docName = file.name || null;
    docMime = file.type || null;
    const formData = new FormData();
    formData.append("file", file);
    formData.append("document_type", "LOAN_APPEAL_EVIDENCE");
    formData.append("member_id", currentUser.id);

    try {
      const upRes = await fetch(`${API_BASE_URL}/upload`, {
        method: "POST",
        body: formData
      });
      if (!upRes.ok) throw new Error("File upload failed");
      const upData = await upRes.json();
      documentUrl = upData.file_url || null;
    } catch (err) {
      alert("Could not upload evidence document: " + err.message);
      return;
    }
  }

  // 2. Submit appeal
  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/loans/${loanId}/appeal`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        appeal_comments: grounds,
        attached_document_path: documentUrl,
        document_name: docName,
        document_mime_type: docMime
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert("✅ Appeal submitted successfully! Your case has been routed to the reviewing committee desk for reconsideration.");
      closeLoanAppealModal();
      loadMemberLoanApplications();
    } else {
      const errMsg = Array.isArray(data.detail)
        ? data.detail.map((d) => d.msg || JSON.stringify(d)).join("; ")
        : (data.detail || "Could not submit appeal");
      alert("Appeal Submission Error: " + errMsg);
    }
  } catch (err) {
    alert("Connection error while submitting appeal.");
  }
}
window.handleLoanAppealSubmit = handleLoanAppealSubmit;


// -----------------------------------------------------------------------------
// 4. EXECUTIVE LOAN PIPELINE & APPEALS DESK (DESK-LOANS)
// -----------------------------------------------------------------------------
async function loadExecutiveLoans() {
  loadAdminLoanProducts();
  const tbody = document.getElementById("pending-loans-tbody");
  if (!tbody) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/loans/pending-review`);
    if (!res.ok) throw new Error("Failed to fetch pending loans");
    const result = await res.json();
    const loans = Array.isArray(result) ? result : (result.data || []);

    const countBadge = document.getElementById("exec-pending-loans-count");
    const tabBadge = document.getElementById("tab-loans-badge");
    if (countBadge) countBadge.textContent = `${loans.length} Applications`;
    if (tabBadge) tabBadge.textContent = loans.length;

    if (!loans || loans.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-slate-400">✅ All loan applications reviewed! No pending pipeline requests.</td></tr>`;
      return;
    }

    tbody.innerHTML = loans.map(l => {
      const pct = l.approval_level_percent || 0;
      const stage = l.current_approval_stage || "CREDIT_COMMITTEE";
      const principal = parseFloat(l.principal_amount || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
      const monthly = parseFloat(l.monthly_installment || l.monthly_repayment_ngn || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
      const tenure = l.tenure_months || l.repayment_months || 6;
      const prodName = l.product_name || "Ordinary loan (*2 of savings)";

      const guarantorsHtml = (l.guarantors && l.guarantors.length > 0)
        ? l.guarantors.map(g => `
            <div class="relative group inline-block m-0.5">
              <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-bold bg-slate-100 hover:bg-indigo-100 text-slate-800 border border-slate-200 cursor-pointer transition shadow-xs">
                <span class="text-indigo-600">👤</span>
                <span>${g.first_name} ${g.last_name}</span>
                <span class="font-mono text-[10px] text-indigo-700 bg-white px-1.5 py-0.5 rounded border border-slate-200">₦${parseFloat(g.guaranteed_amount || 0).toLocaleString()}</span>
              </span>
              <!-- Tooltip Hover: Shows Total Savings of the Guarantor -->
              <div class="hidden group-hover:block absolute z-50 bottom-full left-0 mb-2 w-72 p-3.5 bg-slate-950 text-white rounded-2xl shadow-2xl border border-slate-700 text-xs pointer-events-none transform transition duration-150">
                <div class="flex items-center justify-between border-b border-slate-800 pb-2 mb-2">
                  <div>
                    <div class="font-bold text-amber-300 text-xs">${g.first_name} ${g.last_name}</div>
                    <span class="text-[10px] font-mono text-slate-400">${g.member_code}</span>
                  </div>
                  <span class="px-2 py-0.5 rounded-full text-[10px] font-bold ${g.is_adequate ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30' : 'bg-rose-500/20 text-rose-300 border border-rose-500/30'}">
                    ${g.is_adequate ? 'Adequate' : 'Deficit'}
                  </span>
                </div>
                <div class="space-y-1.5 text-[11px]">
                  <div class="flex justify-between items-center bg-slate-900 p-2 rounded-lg border border-slate-800">
                    <span class="text-slate-400">Total Savings:</span>
                    <span class="font-bold font-mono text-emerald-400 text-sm">₦${parseFloat(g.total_savings || 0).toLocaleString(undefined, {minimumFractionDigits: 2})}</span>
                  </div>
                  <div class="flex justify-between items-center px-1">
                    <span class="text-slate-400">Available Savings:</span>
                    <span class="font-mono text-slate-200">₦${parseFloat(g.available_savings || g.total_savings || 0).toLocaleString(undefined, {minimumFractionDigits: 2})}</span>
                  </div>
                  <div class="flex justify-between items-center px-1">
                    <span class="text-slate-400">Guaranteed Amount:</span>
                    <span class="font-bold font-mono text-indigo-300">₦${parseFloat(g.guaranteed_amount || 0).toLocaleString(undefined, {minimumFractionDigits: 2})}</span>
                  </div>
                  <div class="pt-1.5 border-t border-slate-800 text-[10px] flex items-center justify-between">
                    <span class="text-slate-400">Collateral Coverage:</span>
                    <span class="font-bold ${g.is_adequate ? 'text-emerald-400' : 'text-rose-400'}">
                      ${g.is_adequate ? '✅ 100%+ Savings Covered' : '⚠️ Deficit: Less than guaranteed'}
                    </span>
                  </div>
                </div>
                <!-- Arrow Pointer -->
                <div class="w-2.5 h-2.5 bg-slate-950 rotate-45 absolute -bottom-1 left-5 border-r border-b border-slate-700"></div>
              </div>
            </div>
          `).join("")
        : `<span class="text-slate-400 italic text-[11px]">No guarantors</span>`;

      return `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100">
          <td class="p-3 font-mono font-bold text-indigo-900">
            <div>${l.loan_reference}</div>
            <span class="text-[10px] text-slate-400 font-normal">${(l.application_date || '').substring(0, 10)}</span>
          </td>
          <td class="p-3 font-bold text-slate-900">
            <div>${l.first_name} ${l.last_name}</div>
            <span class="text-[10px] font-mono text-slate-400">${l.member_code}</span>
          </td>
          <td class="p-3">
            <div class="font-bold text-slate-900">₦${principal}</div>
            <div class="text-[10px] text-emerald-700 font-bold">${prodName}</div>
            <div class="text-[10px] text-slate-500">${tenure} Mos (₦${monthly}/mo)</div>
          </td>
          <td class="p-3 max-w-xs">
            ${guarantorsHtml}
          </td>
          <td class="p-3">
            <div class="flex items-center gap-1.5">
              <span class="px-2 py-0.5 rounded-full text-[10px] font-bold ${pct >= 66 ? 'bg-indigo-100 text-indigo-800' : 'bg-amber-100 text-amber-800'}">
                ${stage} (${pct}%)
              </span>
            </div>
          </td>
          <td class="p-3 text-right space-x-1 whitespace-nowrap">
            ${stage === "GUARANTOR_CONSENT" ? `
              <span class="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-600 font-bold text-[10px] inline-block" title="Peer guarantors must digitally sign before committee review">
                ⏳ Awaiting Guarantors
              </span>
            ` : stage === "CREDIT_COMMITTEE" ? `
              <button onclick="reviewLoanStage(${l.id}, 'APPROVE', false)" class="px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-[10px] transition shadow-sm">
                Pass Stage 1 (33%)
              </button>
            ` : stage === "FINANCIAL_SECRETARY" ? `
              <button onclick="reviewLoanStage(${l.id}, 'APPROVE', false)" class="px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-[10px] transition shadow-sm">
                Pass Stage 2 (66%)
              </button>
            ` : `
              <button onclick="reviewLoanStage(${l.id}, 'APPROVE', false)" class="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[10px] transition shadow-sm">
                Approve (100%)
              </button>
            `}

            ${stage !== "GUARANTOR_CONSENT" ? `
              <!-- Presidential Override (100% Approval) -->
              <button onclick="reviewLoanStage(${l.id}, 'APPROVE', true)" class="px-2 py-1 rounded-lg bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-400 hover:to-amber-500 text-slate-950 font-black text-[10px] transition shadow-sm" title="Presidential / Super Admin Override to 100% Approved (ready for payout)">
                👑 Override 100%
              </button>
            ` : ``}

            <button onclick="downloadLoanOfferSchedulePdf(${l.id}, '${l.loan_reference}')" class="px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-900 text-white font-bold text-[10px] transition shadow-sm" title="Download Loan Offer &amp; Repayment Schedule PDF">
              📄 Offer PDF
            </button>

            <button onclick="reviewLoanStage(${l.id}, 'DECLINE', false)" class="px-2 py-1 rounded-lg bg-slate-200 hover:bg-rose-100 hover:text-rose-700 text-slate-700 font-bold text-[10px] transition">
              Decline
            </button>
          </td>
        </tr>
      `;
    }).join("");

  } catch (err) {
    console.warn("Could not load executive loans:", err);
    tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-rose-500">Error loading loans pipeline.</td></tr>`;
  }
}
window.loadExecutiveLoans = loadExecutiveLoans;

function downloadLoanOfferSchedulePdf(loanId, loanRef) {
  const token = localStorage.getItem("wmc_token") || localStorage.getItem("token") || localStorage.getItem("wbmf_session_token") || "";
  const url = `${API_BASE_URL}/loans/${loanId}/offer-schedule/pdf?token=${encodeURIComponent(token)}`;
  window.open(url, "_blank");
}
window.downloadLoanOfferSchedulePdf = downloadLoanOfferSchedulePdf;

async function reviewLoanStage(loanId, action, override) {
  let comment = "";
  if (action === "DECLINE") {
    comment = prompt("Enter reason for declining this loan application:");
    if (!comment) return;
  } else {
    comment = prompt(override 
      ? "Enter override justification (immediate 100% payout):" 
      : "Enter committee vetting comments (optional):") || (override ? "Presidential Override" : "Approved per Bye-Laws");
  }

  try {
    const res = await fetch(`${API_BASE_URL}/admin/loans/${loanId}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        action: action,
        comments: comment,
        is_president_override: Boolean(override),
        presidential_override: Boolean(override)
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert(`✅ Action Executed!\n${data.message}`);
      loadExecutiveLoans();
      loadExecutiveMetrics();
    } else {
      alert("Error: " + (data.detail || "Review failed"));
    }
  } catch (err) {
    alert("Connection error while reviewing loan stage.");
  }
}
window.reviewLoanStage = reviewLoanStage;

async function loadExecutiveLoanAppeals() {
  const tbody = document.getElementById("loan-appeals-tbody");
  if (!tbody) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/loan-appeals`);
    if (!res.ok) throw new Error("Could not load appeals");
    const json = await res.json();
    const appeals = Array.isArray(json) ? json : (json.data || []);

    if (!appeals || appeals.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-slate-400">No contested loan decisions or appeals on record.</td></tr>`;
      return;
    }

    tbody.innerHTML = appeals.map(a => `
      <tr class="hover:bg-slate-50 transition border-b border-slate-100">
        <td class="p-3 font-mono font-bold text-slate-800">${a.appeal_reference || ('APL-' + a.id)}</td>
        <td class="p-3 font-bold text-slate-900">
          <div>${a.first_name} ${a.last_name}</div>
          <span class="text-[10px] font-mono text-indigo-700">${a.loan_reference}</span>
        </td>
        <td class="p-3 text-slate-600 max-w-xs">
          <div class="text-rose-700 font-semibold text-[11px]">${a.original_decline_reason || a.review_response || 'N/A'}</div>
          <div class="text-[10px] text-slate-400">By: ${a.declined_by_role || 'Executive'}</div>
        </td>
        <td class="p-3 text-slate-700 max-w-xs">
          <p class="text-xs">${a.contest_grounds || a.appeal_comments || ''}</p>
          ${(a.supporting_document_url || a.attached_document_path) ? `
            <div class="mt-1">
              <a href="${a.supporting_document_url || a.attached_document_path}" target="_blank" class="text-[10px] font-bold text-indigo-600 hover:underline flex items-center gap-1">
                <span>📎</span><span>Open Attached Proof</span>
              </a>
            </div>
          ` : ''}
        </td>
        <td class="p-3">
          <span class="px-2 py-0.5 rounded-full text-[10px] font-bold ${a.status === 'PENDING' ? 'bg-amber-100 text-amber-800' : a.status === 'OVERTURNED_APPROVED' ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-700'}">
            ${a.status}
          </span>
        </td>
        <td class="p-3 text-right space-x-1">
          ${a.status === 'PENDING' ? `
            <button onclick="resolveLoanAppeal(${a.id}, 'OVERTURNED_APPROVED')" class="px-2 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[10px] transition shadow-sm">
              Overturn &amp; Pay Out
            </button>
            <button onclick="resolveLoanAppeal(${a.id}, 'UPHELD_DECLINED')" class="px-2 py-1 rounded-lg bg-slate-200 hover:bg-rose-100 hover:text-rose-700 text-slate-700 font-bold text-[10px] transition">
              Uphold Decline
            </button>
          ` : `
            <span class="text-[10px] text-slate-400 font-mono">Resolved</span>
          `}
        </td>
      </tr>
    `).join("");

  } catch (err) {
    console.warn("Could not load appeals:", err);
    tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-rose-500">Error loading appeals queue.</td></tr>`;
  }
}
window.loadExecutiveLoanAppeals = loadExecutiveLoanAppeals;

async function resolveLoanAppeal(appealId, resolution) {
  const notes = prompt(`Enter official resolution findings (${resolution}):`);
  if (!notes) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/loan-appeals/${appealId}/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        resolution: resolution,
        resolution_notes: notes,
        officer_id: currentUser ? currentUser.id : 1
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert("✅ Appeal resolution recorded!");
      loadExecutiveLoanAppeals();
      loadExecutiveLoans();
    } else {
      alert("Error: " + (data.detail || "Could not resolve appeal"));
    }
  } catch (err) {
    alert("Connection error occurred while resolving appeal.");
  }
}
window.resolveLoanAppeal = resolveLoanAppeal;


// -----------------------------------------------------------------------------
// 5. POLARIS BANK MANUAL TRANSFER LOGGING & TREASURY RECONCILIATION
// -----------------------------------------------------------------------------
function openLogManualBankPaymentModal() {
  const modal = document.getElementById("modal-log-bank-payment");
  if (!modal) return;
  const memberCodeInput = document.getElementById("manual-pay-member-code") || document.getElementById("manual-pmt-member-code");
  const dateInput = document.getElementById("manual-pmt-date") || document.getElementById("manual-pay-date");

  if (memberCodeInput && currentUser) memberCodeInput.value = currentUser.member_code || "";
  if (dateInput) {
    const todayStr = new Date().toISOString().substring(0, 10);
    dateInput.max = todayStr;
    if (!dateInput.value) dateInput.value = todayStr;
  }

  const coopAccEl = document.getElementById("manual-pmt-coop-acc");
  if (coopAccEl) coopAccEl.textContent = "1140591312";

  modal.classList.remove("hidden");
}
window.openLogManualBankPaymentModal = openLogManualBankPaymentModal;

function closeLogManualBankPaymentModal() {
  const modal = document.getElementById("modal-log-bank-payment");
  if (modal) modal.classList.add("hidden");
}
window.closeLogManualBankPaymentModal = closeLogManualBankPaymentModal;

async function handleManualBankPaymentSubmit(e) {
  e.preventDefault();
  if (!currentUser || !currentUser.id) return;

  const amountEl = document.getElementById("manual-pmt-amount") || document.getElementById("manual-pay-amount");
  const refEl = document.getElementById("manual-pmt-ref") || document.getElementById("manual-pay-bank-ref");
  const dateEl = document.getElementById("manual-pmt-date") || document.getElementById("manual-pay-date");
  const narrEl = document.getElementById("manual-pmt-narration") || document.getElementById("manual-pay-narration");
  const fileInput = document.getElementById("manual-pmt-receipt") || document.getElementById("manual-pay-receipt-file");
  const submitBtn = document.getElementById("btn-submit-manual-pmt");

  const amount = parseFloat(amountEl ? amountEl.value : "0");
  const bankRef = refEl ? refEl.value.trim() : "";
  const paymentDate = dateEl ? dateEl.value : "";
  const tellerNarration = narrEl ? narrEl.value.trim() : "";

  if (!amount || amount <= 0) {
    alert("Please enter a valid payment amount.");
    return;
  }
  if (!bankRef || bankRef.length < 3) {
    alert("Please enter a valid bank reference or teller number.");
    return;
  }

  const origBtnHtml = submitBtn ? submitBtn.innerHTML : "";
  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.innerHTML = "<span>⏳</span><span>Logging Payment...</span>";
  }

  let receiptUrl = "";

  if (fileInput && fileInput.files && fileInput.files[0]) {
    const file = fileInput.files[0];
    const formData = new FormData();
    formData.append("file", file);
    formData.append("document_type", "POLARIS_TELLER_RECEIPT");
    formData.append("member_id", currentUser.id);

    try {
      const upRes = await fetch(`${API_BASE_URL}/upload`, {
        method: "POST",
        body: formData
      });
      if (!upRes.ok) throw new Error("Receipt upload failed");
      const upData = await upRes.json();
      receiptUrl = upData.file_url;
    } catch (err) {
      alert("Could not upload teller receipt: " + err.message);
      if (submitBtn) { submitBtn.disabled = false; submitBtn.innerHTML = origBtnHtml; }
      return;
    }
  }

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/manual-payments`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        amount: amount,
        bank_reference: bankRef,
        payment_date: paymentDate,
        teller_narration: tellerNarration,
        receipt_document_url: receiptUrl
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert(`✅ Transfer Logged Successfully!\nReference: ${data.payment_reference}\nTreasury Officers (FinSec, Treasurer) have received notification for automatic verification.`);
      closeLogManualBankPaymentModal();
      const formEl = document.getElementById("form-log-bank-payment") || document.getElementById("form-log-manual-payment");
      if (formEl) formEl.reset();
    } else {
      alert("Error logging payment: " + (data.detail || "Failed"));
    }
  } catch (err) {
    alert("Connection error while logging transfer.");
  } finally {
    if (submitBtn) { submitBtn.disabled = false; submitBtn.innerHTML = origBtnHtml; }
  }
}
window.handleManualBankPaymentSubmit = handleManualBankPaymentSubmit;

// =========================================================================
// SIMPLIFIED REMITTANCE & INWARD UPLOADS WORKFLOW
// =========================================================================

window.cachedInwardUploads = [];
window.activeRemittanceAdvice = null;

async function loadInwardUploadsQueue() {
  const tbody = document.getElementById("pending-manual-payments-tbody");
  if (!tbody) return;

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/treasury/inward-uploads`);
    if (!res.ok) throw new Error("Could not load inward upload queue");
    const json = await res.json();
    const payments = json.data || [];
    window.cachedInwardUploads = payments;

    const countBadge = document.getElementById("exec-pending-payments-count");
    const tabBadge = document.getElementById("tab-polaris-badge");
    if (countBadge) countBadge.textContent = `${payments.length} Uploaded`;
    if (tabBadge) tabBadge.textContent = payments.length;

    if (!payments || payments.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-slate-400">✅ All inward payments &amp; member upload proofs have been reconciled!</td></tr>`;
      return;
    }

    tbody.innerHTML = payments.map(p => {
      const amount = parseFloat(p.amount || 0).toLocaleString(undefined, { minimumFractionDigits: 2 });
      const receiptLink = p.receipt_url ? `
        <button type="button" onclick="openViewReceiptModal('${p.receipt_url}', '${(p.payment_reference || 'Receipt').replace(/'/g, '')}', '${(p.payment_reference || '').replace(/'/g, '')}')" class="px-2.5 py-1 rounded bg-indigo-50 border border-indigo-200 text-indigo-700 hover:bg-indigo-100 text-[10px] font-bold inline-flex items-center gap-1">
          <span>🧾</span><span>View Proof</span>
        </button>
      ` : '<span class="text-slate-400 text-[10px]">No file</span>';

      return `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100">
          <td class="p-3">
            <span class="font-mono font-bold text-amber-900 block text-xs">${p.payment_reference || 'N/A'}</span>
            <span class="text-[10px] text-slate-500">${(p.payment_date || '').substring(0, 10)}</span>
          </td>
          <td class="p-3 font-bold text-slate-900">
            <div>${p.member_name}</div>
            <span class="text-[10px] font-mono text-slate-400">${p.member_code}</span>
          </td>
          <td class="p-3">
            <div class="font-bold text-emerald-700 text-sm">₦${amount}</div>
          </td>
          <td class="p-3 text-slate-700 font-semibold text-[11px]">
            ${p.bank_name || 'Polaris Bank Limited'}
          </td>
          <td class="p-3">
            ${receiptLink}
          </td>
          <td class="p-3">
            <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800 border border-amber-300">
              UPLOADED
            </span>
          </td>
          <td class="p-3 text-right space-x-1">
            <button onclick="openSimplifiedRemittanceModalFromQueue(${p.id})" class="px-3 py-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-xs shadow-sm transition active:scale-95 inline-flex items-center gap-1">
              <span>⚡ Open &amp; Allocate</span>
            </button>
            <button onclick="rejectManualBankPayment(${p.id})" class="px-2 py-1.5 rounded-xl bg-slate-200 hover:bg-rose-100 hover:text-rose-700 text-slate-700 font-bold text-[10px] transition">
              Reject
            </button>
          </td>
        </tr>
      `;
    }).join("");

  } catch (err) {
    console.warn("Could not load inward upload queue:", err);
    tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-rose-500">Error loading inward uploads queue.</td></tr>`;
  }
}
window.loadInwardUploadsQueue = loadInwardUploadsQueue;
window.loadPendingManualPayments = loadInwardUploadsQueue;

async function populateRemittanceBankSources() {
  const sel = document.getElementById("remit-source");
  if (!sel) return;
  try {
    const res = await fetch(`${API_BASE_URL}/cooperative-bank-accounts`);
    if (res.ok) {
      const data = await res.json();
      const banks = data.data || [];
      let opts = '';
      if (banks.length > 0) {
        banks.forEach(b => {
          opts += `<option value="${b.bank_name} - ${b.account_number}">${b.bank_name} - ${b.account_number} (${b.account_name})</option>`;
        });
      } else {
        opts += `<option value="Polaris Bank Limited - 1140591312">Polaris Bank Limited - 1140591312</option>`;
      }
      opts += `<option value="SUSPENSE_2040">Clear from Unallocated Suspense (GL 2040)</option>`;
      opts += `<option value="INTERNAL_TRANSFER">Internal Transfer (Account-to-Account)</option>`;
      sel.innerHTML = opts;
    }
  } catch (e) {
    console.warn("Error fetching coop bank accounts:", e);
  }
}

async function populateRemittanceMembersDropdown(selectedMemberId) {
  const sel = document.getElementById("remit-member");
  if (!sel) return;

  const renderOptions = (mems) => {
    let html = '<option value="">-- Choose Member --</option>';
    (mems || []).forEach(m => {
      const isSel = selectedMemberId && (m.id === parseInt(selectedMemberId)) ? 'selected' : '';
      const stLabel = m.status || m.membership_status || "ACTIVE";
      html += `<option value="${m.id}" ${isSel}>${m.member_code} - ${m.first_name} ${m.last_name} (${stLabel})</option>`;
    });
    sel._allOptions = null;
    sel.innerHTML = html;
    const searchEl = document.getElementById("remit-member-search");
    if (searchEl) searchEl.value = "";
  };

  if (Array.isArray(cachedMembers) && cachedMembers.length > 0) {
    renderOptions(cachedMembers);
    return;
  }

  sel.innerHTML = '<option value="">Loading members...</option>';
  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/members`);
    if (res.ok) {
      const memData = await res.json();
      const mems = Array.isArray(memData) ? memData : (memData.data || memData.members || []);
      cachedMembers = mems;
      renderOptions(mems);
    }
  } catch (e) {
    console.warn("Error populating members:", e);
    sel.innerHTML = '<option value="">Error loading members</option>';
  }
}

// Toggles the Simplified Remittance modal between normal "Record" mode and the
// Chairman "Modify (Reverse & Repost)" mode. Pass a non-empty ref to enable modify mode.
function setRemittanceModalMode(modifyRef) {
  const isModify = !!modifyRef;
  const refEl = document.getElementById("remit-modify-ref");
  if (refEl) refEl.value = isModify ? modifyRef : "";

  const banner = document.getElementById("remit-modify-banner");
  const bannerText = document.getElementById("remit-modify-banner-text");
  const eyebrow = document.getElementById("remit-modal-eyebrow");
  const title = document.getElementById("remit-modal-title");
  const subtitle = document.getElementById("remit-modal-subtitle");
  const submitLabel = document.getElementById("remit-submit-label");
  const footerLabel = document.getElementById("remit-footer-submit-label");

  if (isModify) {
    if (banner) { banner.classList.remove("hidden"); banner.classList.add("flex"); }
    if (bannerText) bannerText.textContent = `Correcting payment ${modifyRef}. The original entries will be reversed and the corrected payment posted under the same reference.`;
    if (eyebrow) eyebrow.textContent = "Chairman Authority Desk";
    if (title) title.textContent = "Modify Payment (Reverse & Repost)";
    if (subtitle) subtitle.textContent = "Correct the date, amount, type or allocation.";
    if (submitLabel) submitLabel.textContent = "💾 Save Modification";
    if (footerLabel) footerLabel.textContent = "💾 Save Modification";
  } else {
    if (banner) { banner.classList.add("hidden"); banner.classList.remove("flex"); }
    if (eyebrow) eyebrow.textContent = "Treasury Payments Desk";
    if (title) title.textContent = "Record / Process Payment";
    if (subtitle) subtitle.textContent = "Credit or debit member accounts with real-time allocation and balance check.";
    if (submitLabel) submitLabel.textContent = "💾 Submit Payment";
    if (footerLabel) footerLabel.textContent = "💾 Submit Payment";
  }

  const memberSel = document.getElementById("remit-member");
  if (memberSel) {
    memberSel.disabled = isModify;
    if (isModify) {
      memberSel.classList.add("bg-slate-100", "cursor-not-allowed");
    } else {
      memberSel.classList.remove("bg-slate-100", "cursor-not-allowed");
    }
  }
}
window.setRemittanceModalMode = setRemittanceModalMode;

// Applies pre-existing bucket allocations into the advice table inputs (used in modify mode).
function applyPrefilledRemittanceAllocations(allocMap) {
  if (!allocMap) return;
  const normMap = {};
  for (const [k, v] of Object.entries(allocMap)) {
    const lk = String(k || "").toLowerCase().replace(/ /g, "_");
    normMap[lk] = parseFloat(v || 0);
    if (lk === "regular_savings") normMap["savings"] = parseFloat(v || 0);
    if (lk === "share_capital") normMap["shares"] = parseFloat(v || 0);
    if (lk === "welfare_fund") normMap["welfare"] = parseFloat(v || 0);
    if (lk === "disciplinary_fine" || lk === "fine") normMap["fines"] = parseFloat(v || 0);
    if (lk === "admin_levy" || lk === "administrative_levy") normMap["admin_levies"] = parseFloat(v || 0);
  }
  const inputs = Array.from(document.querySelectorAll(".remit-alloc-input"));
  inputs.forEach(inp => {
    const key = String(inp.dataset.key || "").toLowerCase();
    if (normMap[key] !== undefined) {
      inp.value = Number(normMap[key] || 0).toFixed(2);
    } else {
      inp.value = "0.00";
    }
  });
  recalculateRemittanceBalance();
}
window.applyPrefilledRemittanceAllocations = applyPrefilledRemittanceAllocations;

async function openSimplifiedRemittanceModal(prefillData = null) {
  const modal = document.getElementById("modal-simplified-remittance");
  if (!modal) return;
  modal.classList.remove("hidden");
  modal.style.display = "flex";

  const isModify = !!(prefillData && (prefillData.modify_mode || prefillData.group_ref));
  const modifyRef = isModify ? (prefillData.group_ref || prefillData.payment_reference || "") : "";
  setRemittanceModalMode(modifyRef);

  // === 1. IMMEDIATE SYNCHRONOUS PREFILL (CRITICAL: ZERO DELAY, NEVER BLANK) ===
  const todayStr = new Date().toISOString().substring(0, 10);
  const rawDate = prefillData ? (prefillData.payment_date || prefillData.transaction_date || todayStr) : todayStr;
  const cleanDate = String(rawDate || todayStr).substring(0, 10);

  document.getElementById("remit-date").value = cleanDate;
  document.getElementById("remit-type").value = (prefillData && prefillData.transaction_type) ? prefillData.transaction_type : "CREDIT";
  document.getElementById("remit-linked-payment-id").value = (prefillData && prefillData.id) ? prefillData.id : "";
  document.getElementById("remit-total-amount").value = (prefillData && prefillData.amount !== undefined && prefillData.amount !== null) ? prefillData.amount : "";
  document.getElementById("remit-reference").value = (prefillData && (prefillData.payment_reference || prefillData.group_ref)) ? (prefillData.payment_reference || prefillData.group_ref) : "";
  document.getElementById("remit-narration").value = (prefillData && prefillData.narration) ? prefillData.narration : (prefillData && prefillData.member_name ? `Payment reconciliation for ${prefillData.member_name}` : "");

  // If member is provided, immediately set the dropdown option synchronously so it NEVER says "Loading members..."
  const memberSel = document.getElementById("remit-member");
  if (prefillData && prefillData.member_id && memberSel) {
    const memLabel = prefillData.member_name 
      ? `${prefillData.member_code ? prefillData.member_code + ' - ' : ''}${prefillData.member_name}`
      : `Member #${prefillData.member_id}`;
    memberSel.innerHTML = `<option value="${prefillData.member_id}" selected>${memLabel}</option>`;
  }

  const previewBox = document.getElementById("remit-receipt-preview-box");
  if (prefillData && prefillData.receipt_url && previewBox) {
    previewBox.classList.remove("hidden");
    const fn = document.getElementById("remit-receipt-filename");
    const lk = document.getElementById("remit-receipt-link");
    if (fn) fn.textContent = prefillData.receipt_url.split("/").pop();
    if (lk) {
      lk.href = "#";
      lk.onclick = (e) => {
        e.preventDefault();
        openViewReceiptModal(prefillData.receipt_url, prefillData.payment_reference || "Receipt", prefillData.payment_reference || "");
      };
    }
  } else if (previewBox) {
    previewBox.classList.add("hidden");
  }

  // === 2. LOAD ADVICE & APPLY ALLOCATIONS ===
  if (prefillData && prefillData.member_id) {
    try {
      await handleRemittanceMemberChange();
      if (isModify && prefillData.allocations) {
        applyPrefilledRemittanceAllocations(prefillData.allocations);
      } else if (!isModify) {
        handleAutoShareRemittance();
      }
    } catch (err) {
      console.warn("Could not load remittance advice:", err);
    }
  } else {
    document.getElementById("remit-allocation-tbody").innerHTML = `
      <tr><td colspan="4" class="p-4 text-center text-slate-400">Select a member to load their active payment advice...</td></tr>
    `;
    recalculateRemittanceBalance();
  }

  // === 3. POPULATE DROPDOWNS IN BACKGROUND ===
  window.activeRemitIdempotencyKey = `IDEM-${Date.now()}-${Math.random().toString(36).substring(2, 8).toUpperCase()}`;
  const adminChk = document.getElementById("remit-is-admin");
  if (adminChk) adminChk.checked = false;
  const bankChgChk = document.getElementById("remit-apply-bank-charges");
  if (bankChgChk) bankChgChk.checked = false;
  const bankChgBreak = document.getElementById("remit-bank-charges-breakdown");
  if (bankChgBreak) bankChgBreak.classList.add("hidden");
  const memBankBox = document.getElementById("remit-member-bank-box");
  if (memBankBox) memBankBox.classList.add("hidden");

  populateRemittanceBankSources().then(() => {
    if (prefillData && prefillData.source) {
      const srcSel = document.getElementById("remit-source");
      if (srcSel) {
        const match = Array.from(srcSel.options).find(o => o.value === prefillData.source || o.value.startsWith(prefillData.source));
        if (match) srcSel.value = match.value;
      }
    }
    handleRemittanceChannelOrModeChange();
  }).catch(e => console.warn(e));

  loadRemittanceChartOfAccounts().then(() => {
    populateAdminGlDropdown();
    handleInternalTransferScopeChange();
  }).catch(e => console.warn(e));

  if (!isModify) {
    populateRemittanceMembersDropdown(prefillData ? prefillData.member_id : null).catch(e => console.warn(e));
  }
  handleRemittanceChannelOrModeChange();
}
window.openSimplifiedRemittanceModal = openSimplifiedRemittanceModal;

function openSimplifiedRemittanceModalFromQueue(paymentId) {
  const p = (window.cachedInwardUploads || []).find(item => item.id === paymentId);
  if (!p) {
    alert("Payment record not found in cache. Refreshing queue...");
    loadInwardUploadsQueue();
    return;
  }
  openSimplifiedRemittanceModal(p);
}
window.openSimplifiedRemittanceModalFromQueue = openSimplifiedRemittanceModalFromQueue;

function closeSimplifiedRemittanceModal() {
  const modal = document.getElementById("modal-simplified-remittance");
  if (modal) {
    modal.classList.add("hidden");
    modal.style.display = "none";
  }
  setRemittanceModalMode("");
}
window.closeSimplifiedRemittanceModal = closeSimplifiedRemittanceModal;

async function loadRemittanceChartOfAccounts() {
  if (window.cachedRemitChartOfAccounts && window.cachedRemitChartOfAccounts.length > 0) {
    return window.cachedRemitChartOfAccounts;
  }
  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/accounting/chart-of-accounts`);
    if (!res.ok) return [];
    const json = await res.json();
    window.cachedRemitChartOfAccounts = (json && json.data) ? json.data : [];
    return window.cachedRemitChartOfAccounts;
  } catch (err) {
    console.warn("Could not load chart of accounts:", err);
    return [];
  }
}

function filterRemitSelect(selectId, query) {
  const sel = document.getElementById(selectId);
  if (!sel) return;
  if (!sel._allOptions) {
    sel._allOptions = Array.from(sel.options).map(o => ({ value: o.value, text: o.text }));
  }
  const q = (query || "").trim().toLowerCase();
  const prevVal = sel.value;
  const filtered = sel._allOptions.filter((opt, idx) => {
    if (idx === 0 && !opt.value) return true;
    return !q || opt.text.toLowerCase().includes(q);
  });
  sel.innerHTML = filtered.map(o => `<option value="${o.value}">${o.text}</option>`).join("");
  if (filtered.some(o => o.value === prevVal)) {
    sel.value = prevVal;
  } else {
    const firstNonEmpty = filtered.find(o => o.value);
    if (q && firstNonEmpty && filtered.filter(o => o.value).length === 1) {
      sel.value = firstNonEmpty.value;
      sel.dispatchEvent(new Event("change"));
    }
  }
}
window.filterRemitSelect = filterRemitSelect;

function populateAdminGlDropdown() {
  const sel = document.getElementById("remit-admin-gl");
  if (!sel) return;
  const type = document.getElementById("remit-type") ? document.getElementById("remit-type").value : "DEBIT";
  const targetType = type === "DEBIT" ? "EXPENSE" : "INCOME";
  const accounts = (window.cachedRemitChartOfAccounts || []).filter(
    a => a.is_active !== false && (a.account_type === targetType || a.account_code === "2040")
  );
  const currentVal = sel.value;
  sel._allOptions = null;
  sel.innerHTML = `<option value="">-- Select ${targetType === "EXPENSE" ? "Expense / Suspense" : "Income / Suspense"} GL Account --</option>` +
    accounts.map(a => `<option value="${a.account_code}">${a.account_code} - ${a.account_name} (${a.account_type})</option>`).join("");
  const searchEl = document.getElementById("remit-admin-gl-search");
  if (searchEl) searchEl.value = "";
  if (currentVal && accounts.some(a => a.account_code === currentVal)) {
    sel.value = currentVal;
  }
}

function handleInternalTransferScopeChange() {
  const scope = document.getElementById("remit-transfer-scope") ? document.getElementById("remit-transfer-scope").value : "MEMBER";
  const srcSel = document.getElementById("remit-transfer-source");
  const dstSel = document.getElementById("remit-transfer-dest");
  if (!srcSel || !dstSel) return;

  if (scope === "MEMBER") {
    const srcOpts = [
      { v: "TARGET_SAVINGS", l: "Target Savings (GL 2020)" },
      { v: "SAVINGS", l: "Regular / General Savings (GL 2010)" },
      { v: "WELFARE", l: "Welfare Solidarity Pool (GL 2030)" },
      { v: "SHARE_CAPITAL", l: "Share Capital Equity (GL 3010)" }
    ];
    const dstOpts = [
      { v: "SAVINGS", l: "Regular / General Savings (GL 2010)" },
      { v: "LOAN_REPAYMENT", l: "Loan Repayment (GL 1030)" },
      { v: "TARGET_SAVINGS", l: "Target Savings (GL 2020)" },
      { v: "SHARE_CAPITAL", l: "Share Capital Equity (GL 3010)" },
      { v: "WELFARE", l: "Welfare Solidarity Pool (GL 2030)" }
    ];
    srcSel.innerHTML = srcOpts.map(o => `<option value="${o.v}">${o.l}</option>`).join("");
    dstSel.innerHTML = dstOpts.map(o => `<option value="${o.v}">${o.l}</option>`).join("");
    if (srcSel.value === dstSel.value) dstSel.value = "SAVINGS";
  } else {
    const accounts = (window.cachedRemitChartOfAccounts || []).filter(a => a.is_active !== false);
    const optsHtml = accounts.map(a => `<option value="${a.account_code}">${a.account_code} - ${a.account_name} (${a.account_type})</option>`).join("");
    srcSel.innerHTML = optsHtml || `<option value="1020">1020 - DVA Clearing</option><option value="1010">1010 - Polaris Bank</option>`;
    dstSel.innerHTML = optsHtml || `<option value="1010">1010 - Polaris Bank</option><option value="1020">1020 - DVA Clearing</option>`;
    if (srcSel.options.length > 1 && srcSel.value === dstSel.value) {
      dstSel.selectedIndex = 1;
    }
  }
  srcSel._allOptions = null;
  dstSel._allOptions = null;
  const s1 = document.getElementById("remit-transfer-source-search");
  const s2 = document.getElementById("remit-transfer-dest-search");
  if (s1) s1.value = "";
  if (s2) s2.value = "";
  handleRemittanceChannelOrModeChange();
}
window.handleInternalTransferScopeChange = handleInternalTransferScopeChange;

function handleRemittanceChannelOrModeChange() {
  const source = document.getElementById("remit-source") ? document.getElementById("remit-source").value : "";
  const isInternal = source === "INTERNAL_TRANSFER";
  const isSuspenseClearing = source === "SUSPENSE_2040";
  const adminChk = document.getElementById("remit-is-admin");
  const typeEl = document.getElementById("remit-type");
  if (isSuspenseClearing && typeEl) {
    typeEl.value = "CREDIT";
  }
  const type = typeEl ? typeEl.value : "CREDIT";

  const adminToggleBar = document.getElementById("remit-admin-toggle-bar");
  const typeBox = document.getElementById("remit-type-box");
  if (isInternal || isSuspenseClearing) {
    if (adminChk) adminChk.checked = false;
    if (adminToggleBar) adminToggleBar.classList.add("hidden");
    if (typeBox) typeBox.classList.add("opacity-50", "pointer-events-none");
  } else {
    if (adminToggleBar) adminToggleBar.classList.remove("hidden");
    if (typeBox) typeBox.classList.remove("opacity-50", "pointer-events-none");
  }

  const isAdmin = !!(adminChk && adminChk.checked && !isInternal);
  const transferScope = document.getElementById("remit-transfer-scope") ? document.getElementById("remit-transfer-scope").value : "MEMBER";
  const needsMember = !isAdmin && !(isInternal && transferScope === "COOP_GL");

  const adminGlBox = document.getElementById("remit-admin-gl-box");
  const debitCatBox = document.getElementById("remit-debit-category-box");
  const internalBox = document.getElementById("remit-internal-transfer-box");
  const suspensePickerBox = document.getElementById("remit-suspense-picker-box");
  const memberBox = document.getElementById("remit-member-box");
  const memberSel = document.getElementById("remit-member");
  const adviceContainer = document.getElementById("remit-advice-container");

  if (adminGlBox) adminGlBox.classList.toggle("hidden", !isAdmin);
  if (internalBox) internalBox.classList.toggle("hidden", !isInternal);
  if (suspensePickerBox) suspensePickerBox.classList.toggle("hidden", !isSuspenseClearing);
  if (isSuspenseClearing) {
    loadRemitSuspenseOptions();
  }
  if (debitCatBox) debitCatBox.classList.toggle("hidden", isInternal || isAdmin || type !== "DEBIT");
  if (memberBox) memberBox.classList.toggle("hidden", !needsMember);
  if (memberSel) memberSel.required = needsMember;
  if (adviceContainer) adviceContainer.classList.toggle("hidden", isInternal || isAdmin || type !== "CREDIT");

  if (isAdmin) populateAdminGlDropdown();
  handleRemitDebitCategoryChange();
  updateRemitBankChargesPreview();
  recalculateRemittanceBalance();
}
window.handleRemittanceChannelOrModeChange = handleRemittanceChannelOrModeChange;

function handleRemitDebitCategoryChange() {
  const debitBox = document.getElementById("remit-debit-category-box");
  const catSel = document.getElementById("remit-debit-category");
  const loanBox = document.getElementById("remit-approved-loan-box");
  if (!loanBox || !catSel) return;
  const isDebitVisible = debitBox && !debitBox.classList.contains("hidden");
  const showLoan = isDebitVisible && catSel.value === "LOAN_DISBURSEMENT";
  loanBox.classList.toggle("hidden", !showLoan);
  if (showLoan) populateRemitApprovedLoansDropdown();
  recalculateRemittanceBalance();
}
window.handleRemitDebitCategoryChange = handleRemitDebitCategoryChange;

function populateRemitApprovedLoansDropdown() {
  const sel = document.getElementById("remit-loan-id");
  const hint = document.getElementById("remit-approved-loan-hint");
  if (!sel) return;
  const loans = window.activeRemitApprovedLoans || [];
  if (loans.length === 0) {
    sel.innerHTML = `<option value="">-- No APPROVED loan found for this member --</option>`;
    if (hint) hint.textContent = "Approve a loan application in the Credit/Loans Desk before payout.";
    return;
  }
  sel.innerHTML = loans.map(l =>
    `<option value="${l.id}">${l.loan_reference} — ${l.product_name} — ₦${Number(l.principal_amount).toLocaleString(undefined, {minimumFractionDigits:2})} (${l.tenure_months} mo)</option>`
  ).join("");
  if (hint) hint.textContent = `${loans.length} approved loan${loans.length > 1 ? "s" : ""} ready for withdrawal.`;
  onRemitApprovedLoanChanged();
}
window.populateRemitApprovedLoansDropdown = populateRemitApprovedLoansDropdown;

function onRemitApprovedLoanChanged() {
  const sel = document.getElementById("remit-loan-id");
  const amtEl = document.getElementById("remit-total-amount");
  if (!sel || !amtEl) return;
  const loans = window.activeRemitApprovedLoans || [];
  const chosen = loans.find(l => String(l.id) === String(sel.value));
  if (chosen && (!amtEl.value || parseFloat(amtEl.value) === 0 || amtEl.dataset.autoLoanFill === "1")) {
    amtEl.value = Number(chosen.principal_amount).toFixed(2);
    amtEl.dataset.autoLoanFill = "1";
    updateRemitBankChargesPreview();
    recalculateRemittanceBalance();
  }
}
window.onRemitApprovedLoanChanged = onRemitApprovedLoanChanged;

async function updateRemitBankChargesPreview() {
  const chk = document.getElementById("remit-apply-bank-charges");
  const box = document.getElementById("remit-bank-charges-breakdown");
  const debitBox = document.getElementById("remit-debit-category-box");
  if (!chk || !box) return;
  const isDebitVisible = debitBox && !debitBox.classList.contains("hidden");
  const amt = parseFloat(document.getElementById("remit-total-amount") ? document.getElementById("remit-total-amount").value : 0) || 0;
  if (!chk.checked || !isDebitVisible || amt <= 0) {
    box.classList.add("hidden");
    return;
  }
  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/accounting/bank-debit-charges?amount=${encodeURIComponent(amt)}`);
    if (!res.ok) return;
    const json = await res.json();
    const c = json && json.data ? json.data : null;
    if (!c) return;
    box.classList.remove("hidden");
    box.innerHTML = `CAMF (0.1%): ₦${Number(c.camf_amount).toLocaleString(undefined, {minimumFractionDigits:2})} &bull; Stamp Duty: ₦${Number(c.stamp_duty_amount).toLocaleString(undefined, {minimumFractionDigits:2})} &bull; VAT (7.5%): ₦${Number(c.vat_amount).toLocaleString(undefined, {minimumFractionDigits:2})} &bull; NIP Fee: ₦${Number(c.transfer_fee).toLocaleString(undefined, {minimumFractionDigits:2})}<br><strong class="text-amber-900">Total Billed to Member (DR 1035 / CR 4018): ₦${Number(c.total_bank_charges).toLocaleString(undefined, {minimumFractionDigits:2})}</strong>`;
  } catch (err) {
    console.warn("Could not preview bank debit charges:", err);
  }
}
window.updateRemitBankChargesPreview = updateRemitBankChargesPreview;

function handleRemittanceTypeChange() {
  populateAdminGlDropdown();
  handleRemittanceChannelOrModeChange();
}
window.handleRemittanceTypeChange = handleRemittanceTypeChange;

function handleRemittanceAmountInput(e) {
  let val = e.target.value;
  if (typeof val === "string" && val.trim().startsWith("-")) {
    document.getElementById("remit-type").value = "DEBIT";
    e.target.value = val.replace("-", "").trim();
    handleRemittanceTypeChange();
    return;
  }
  recalculateRemittanceBalance();
  updateRemitBankChargesPreview();
}
window.handleRemittanceAmountInput = handleRemittanceAmountInput;

async function handleRemittanceMemberChange() {
  const memberId = document.getElementById("remit-member").value;
  const tbody = document.getElementById("remit-allocation-tbody");
  const infoEl = document.getElementById("remit-member-info");
  if (!memberId) {
    if (tbody) tbody.innerHTML = `<tr><td colspan="4" class="p-4 text-center text-slate-400">Select a member to load their active payment advice...</td></tr>`;
    if (infoEl) infoEl.classList.add("hidden");
    recalculateRemittanceBalance();
    return;
  }

  if (tbody) tbody.innerHTML = `<tr><td colspan="4" class="p-4 text-center text-slate-400">Loading active payment advice &amp; obligations...</td></tr>`;

  try {
    const modifyRef = (document.getElementById("remit-modify-ref") ? document.getElementById("remit-modify-ref").value : "").trim();
    const excludeParam = modifyRef ? `?exclude_reference=${encodeURIComponent(modifyRef)}` : "";
    const res = await authenticatedFetch(`${API_BASE_URL}/members/${memberId}/remittance-advice${excludeParam}`);
    if (!res.ok) throw new Error("Could not load member payment advice");
    const json = await res.json();
    const data = json.data;
    window.activeRemittanceAdvice = data;
    window.activeRemitApprovedLoans = data.approved_loans || [];
    populateRemitApprovedLoansDropdown();

    if (infoEl && data.member) {
      infoEl.classList.remove("hidden");
      const regBadge = data.member.registration_fee_paid ? '<span class="text-emerald-600 font-bold">✓ Registration Paid</span>' : '<span class="text-amber-600 font-bold">⚠️ Registration Unpaid (₦3,000 Due)</span>';
      infoEl.innerHTML = `Tier: <strong>${data.member.tier}</strong> &bull; Status: <strong>${data.member.status}</strong> &bull; ${regBadge}`;
    }
    const memBankBox = document.getElementById("remit-member-bank-box");
    const memBankDetails = document.getElementById("remit-member-bank-details");
    if (memBankBox && memBankDetails && data.member) {
      memBankBox.classList.remove("hidden");
      if (data.member.bank_account_number) {
        memBankDetails.textContent = `${data.member.bank_name || 'Bank'} • ${data.member.bank_account_number} (${data.member.bank_account_name || data.member.full_name})`;
      } else {
        memBankDetails.textContent = "No payout bank account saved in member biodata yet.";
      }
    }

    const items = data.items || [];
    tbody.innerHTML = items.map(item => {
      const dueFormatted = item.due.toLocaleString(undefined, { minimumFractionDigits: 2 });
      const paidFormatted = item.paid.toLocaleString(undefined, { minimumFractionDigits: 2 });
      const rowHighlight = (item.key === 'registration_fee' && item.due > 0) ? 'bg-amber-50/60 font-semibold' : '';

      return `
        <tr class="border-b border-slate-100 hover:bg-slate-50 transition ${rowHighlight}">
          <td class="p-2.5">
            <div class="font-bold text-slate-800">${item.label}</div>
            <div class="text-[10px] text-slate-400 font-mono">GL ${item.account_code} &bull; Priority ${item.priority}</div>
          </td>
          <td class="p-2.5 text-right font-mono font-bold text-slate-800">
            ₦${dueFormatted}
          </td>
          <td class="p-2.5 text-right font-mono text-slate-500">
            ₦${paidFormatted}
          </td>
          <td class="p-2.5 text-right">
            <div class="relative">
              <span class="absolute left-2.5 top-1.5 text-slate-400 font-bold text-[11px]">₦</span>
              <input type="number" step="0.01" min="0" 
                data-key="${item.key}"
                data-due="${item.due}"
                data-priority="${item.priority}"
                placeholder="0.00"
                value="0.00"
                oninput="recalculateRemittanceBalance()"
                class="remit-alloc-input w-28 pl-6 pr-2 py-1.5 rounded-lg border border-slate-300 font-mono text-xs font-bold text-right text-slate-900 focus:ring-2 focus:ring-amber-500">
            </div>
          </td>
        </tr>
      `;
    }).join("");

    recalculateRemittanceBalance();

  } catch (err) {
    console.warn("Error loading remittance advice:", err);
    if (tbody) tbody.innerHTML = `<tr><td colspan="4" class="p-4 text-center text-rose-500">Error loading payment advice for member.</td></tr>`;
  }
}
window.handleRemittanceMemberChange = handleRemittanceMemberChange;

function handleAutoShareRemittance() {
  const totalAmount = parseFloat(document.getElementById("remit-total-amount").value || 0);
  if (totalAmount <= 0) {
    alert("Enter a payment amount greater than zero first.");
    return;
  }

  const inputs = Array.from(document.querySelectorAll(".remit-alloc-input"));
  if (!inputs || inputs.length === 0) {
    alert("Select a member to load their payment advice first.");
    return;
  }

  // Sort inputs by statutory priority
  inputs.sort((a, b) => parseInt(a.dataset.priority || 99) - parseInt(b.dataset.priority || 99));

  let remaining = totalAmount;
  let sharesInput = null;
  let savingsInput = null;

  // First pass: satisfy higher statutory priorities (fines, reg fee, loan, welfare, admin, targets)
  inputs.forEach(input => {
    const key = input.dataset.key;
    const due = parseFloat(input.dataset.due || 0);

    if (key === "shares") {
      sharesInput = input;
      input.value = "0.00";
    } else if (key === "savings") {
      savingsInput = input;
      input.value = "0.00";
    } else {
      if (remaining > 0 && due > 0) {
        const alloc = Math.min(remaining, due);
        input.value = alloc.toFixed(2);
        remaining -= alloc;
      } else {
        input.value = "0.00";
      }
    }
  });

  // Second pass: Dynamic 10% Share Capital (rounded up to nearest ₦500) and balance to Regular Savings
  if (remaining > 0) {
    const netPool = remaining;
    const minShare = 500.0;
    const rawTenPct = Math.round((netPool * 0.10) * 100) / 100;
    const ceil500 = Math.ceil(rawTenPct / 500) * 500;
    let allocShares = netPool >= minShare ? Math.max(minShare, ceil500) : netPool;
    allocShares = Math.min(allocShares, netPool);
    const allocSavings = Math.round((netPool - allocShares) * 100) / 100;

    if (sharesInput) sharesInput.value = allocShares.toFixed(2);
    if (savingsInput) savingsInput.value = allocSavings.toFixed(2);
    remaining = 0;
  }

  recalculateRemittanceBalance();
}
window.handleAutoShareRemittance = handleAutoShareRemittance;

function recalculateRemittanceBalance() {
  const source = document.getElementById("remit-source") ? document.getElementById("remit-source").value : "";
  const isInternal = source === "INTERNAL_TRANSFER";
  const isAdmin = !!(document.getElementById("remit-is-admin") && document.getElementById("remit-is-admin").checked && !isInternal);
  const type = document.getElementById("remit-type") ? document.getElementById("remit-type").value : "CREDIT";
  const totalInputted = parseFloat(document.getElementById("remit-total-amount") ? document.getElementById("remit-total-amount").value : 0) || 0;
  const submitBtn = document.getElementById("btn-submit-simplified-remittance");
  const footerBtn = document.getElementById("btn-submit-simplified-remittance-footer");
  const inputtedEl = document.getElementById("remit-summary-inputted");
  const allocatedEl = document.getElementById("remit-summary-allocated");
  const varianceEl = document.getElementById("remit-summary-variance");
  const statusEl = document.getElementById("remit-balance-status");
  const barEl = document.getElementById("remit-balance-check-bar");

  if (inputtedEl) inputtedEl.textContent = `₦${totalInputted.toLocaleString(undefined, { minimumFractionDigits: 2 })}`;

  if (isInternal) {
    const trSrc = document.getElementById("remit-transfer-source") ? document.getElementById("remit-transfer-source").value : "";
    const trDst = document.getElementById("remit-transfer-dest") ? document.getElementById("remit-transfer-dest").value : "";
    const sameAcc = !!(trSrc && trDst && trSrc === trDst);
    const disabled = totalInputted <= 0 || !trSrc || !trDst || sameAcc;
    if (submitBtn) submitBtn.disabled = disabled;
    if (footerBtn) { footerBtn.disabled = disabled; footerBtn.classList.toggle("opacity-50", disabled); footerBtn.classList.toggle("cursor-not-allowed", disabled); }
    return;
  }

  if (isAdmin) {
    const glCode = document.getElementById("remit-admin-gl") ? document.getElementById("remit-admin-gl").value : "";
    const disabled = totalInputted <= 0 || !glCode;
    if (submitBtn) submitBtn.disabled = disabled;
    if (footerBtn) { footerBtn.disabled = disabled; footerBtn.classList.toggle("opacity-50", disabled); footerBtn.classList.toggle("cursor-not-allowed", disabled); }
    return;
  }

  if (type === "DEBIT") {
    if (allocatedEl) allocatedEl.textContent = `₦${totalInputted.toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
    if (varianceEl) varianceEl.textContent = "₦0.00";
    if (statusEl) statusEl.innerHTML = `<span class="text-amber-700">📤 Member Debit of ₦${totalInputted.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>`;
    if (barEl) {
      barEl.className = "p-3.5 rounded-2xl border transition-all text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2 bg-amber-50/70 border-amber-200";
    }
    const disabled = totalInputted <= 0;
    if (submitBtn) submitBtn.disabled = disabled;
    if (footerBtn) { footerBtn.disabled = disabled; footerBtn.classList.toggle("opacity-50", disabled); footerBtn.classList.toggle("cursor-not-allowed", disabled); }
    return;
  }

  const inputs = Array.from(document.querySelectorAll(".remit-alloc-input"));
  let totalAllocated = 0;
  inputs.forEach(inp => {
    totalAllocated += parseFloat(inp.value || 0) || 0;
  });

  totalAllocated = Math.round(totalAllocated * 100) / 100;
  const variance = Math.round((totalInputted - totalAllocated) * 100) / 100;

  if (allocatedEl) allocatedEl.textContent = `₦${totalAllocated.toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
  if (varianceEl) varianceEl.textContent = `₦${Math.abs(variance).toLocaleString(undefined, { minimumFractionDigits: 2 })}`;

  const isBalanced = Math.abs(variance) < 0.05 && totalInputted > 0;

  if (isBalanced) {
    if (statusEl) statusEl.innerHTML = `<span class="text-emerald-700 font-black flex items-center gap-1"><span>✅</span><span>Balanced &amp; Ready to Post</span></span>`;
    if (barEl) {
      barEl.className = "p-3.5 rounded-2xl border transition-all text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2 bg-emerald-50 border-emerald-300";
    }
    if (submitBtn) submitBtn.disabled = false;
    if (footerBtn) { footerBtn.disabled = false; footerBtn.classList.remove("opacity-50","cursor-not-allowed"); }
  } else {
    const diffLabel = variance > 0 ? `Unallocated Surplus: ₦${variance.toFixed(2)}` : `Over-allocated by: ₦${Math.abs(variance).toFixed(2)}`;
    if (statusEl) statusEl.innerHTML = `<span class="text-rose-700 font-bold flex items-center gap-1"><span>⚠️</span><span>Unbalanced (${diffLabel})</span></span>`;
    if (barEl) {
      barEl.className = "p-3.5 rounded-2xl border transition-all text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2 bg-rose-50 border-rose-300";
    }
    if (submitBtn) submitBtn.disabled = true;
    if (footerBtn) { footerBtn.disabled = true; footerBtn.classList.add("opacity-50","cursor-not-allowed"); }
  }
}
window.recalculateRemittanceBalance = recalculateRemittanceBalance;

async function loadRemitSuspenseOptions() {
  const sel = document.getElementById("remit-suspense-select");
  const countEl = document.getElementById("remit-suspense-match-count");
  if (!sel) return;
  const targetDate = (document.getElementById("remit-date")?.value || "").trim();
  sel.innerHTML = '<option value="">Loading floating suspense deposits...</option>';
  try {
    const res = await fetch(`${API_BASE_URL}/treasury/floating-suspense?status=FLOATING`, { headers: getAuthHeaders() });
    const data = await res.json();
    const allItems = (res.ok ? (data.data || []) : []).filter(d => d.status === "FLOATING");
    window._cachedRemitSuspenseItems = allItems;

    const exactMatches = targetDate
      ? allItems.filter(d => String(d.deposit_date || "").slice(0, 10) === targetDate)
      : allItems;
    const otherItems = targetDate
      ? allItems.filter(d => String(d.deposit_date || "").slice(0, 10) !== targetDate)
      : [];

    if (countEl) {
      countEl.textContent = targetDate
        ? `${exactMatches.length} on ${targetDate} (${allItems.length} total)`
        : `${allItems.length} floating`;
    }

    if (allItems.length === 0) {
      sel.innerHTML = '<option value="">No floating deposits in GL 2040 Suspense</option>';
      return;
    }

    const fmtOpt = (d) => `<option value="${d.id}">${d.deposit_date || "--"} • ${formatNaira(d.amount)} • ${d.reference_number || "SUSP-" + d.id} — ${String(d.narration || "").slice(0, 55)}</option>`;
    let html = '<option value="">Select Suspense Transaction...</option>';
    if (exactMatches.length > 0) {
      html += `<optgroup label="Matching Date (${targetDate || 'All'})">` + exactMatches.map(fmtOpt).join("") + "</optgroup>";
    } else if (targetDate) {
      html += `<option value="" disabled>No floating deposits on ${targetDate} — showing other dates below</option>`;
    }
    if (otherItems.length > 0) {
      html += `<optgroup label="Other Dates in Suspense">` + otherItems.map(fmtOpt).join("") + "</optgroup>";
    }
    sel.innerHTML = html;
  } catch (e) {
    sel.innerHTML = `<option value="">Error loading suspense: ${e.message}</option>`;
  }
}
window.loadRemitSuspenseOptions = loadRemitSuspenseOptions;

function handleRemitSuspenseSelection() {
  const sel = document.getElementById("remit-suspense-select");
  if (!sel || !sel.value) return;
  const item = (window._cachedRemitSuspenseItems || []).find(d => String(d.id) === String(sel.value));
  if (!item) return;

  const amtEl = document.getElementById("remit-total-amount");
  const refEl = document.getElementById("remit-reference");
  const narrEl = document.getElementById("remit-narration");
  const dateEl = document.getElementById("remit-date");

  if (dateEl && item.deposit_date && !dateEl.value) dateEl.value = String(item.deposit_date).slice(0, 10);
  if (amtEl) {
    amtEl.value = parseFloat(item.amount || 0).toFixed(2);
    amtEl.dispatchEvent(new Event("input", { bubbles: true }));
  }
  if (refEl) refEl.value = item.reference_number || item.reference || `SUSP-${item.id}`;
  if (narrEl) narrEl.value = item.narration || `Cleared from GL 2040 Suspense (${item.reference_number || item.id})`;
}
window.handleRemitSuspenseSelection = handleRemitSuspenseSelection;

async function handleSimplifiedRemittanceSubmit(e) {
  e.preventDefault();
  const submitBtn = document.getElementById("btn-submit-simplified-remittance");
  const footerBtn = document.getElementById("btn-submit-simplified-remittance-footer");
  const modifyRef = (document.getElementById("remit-modify-ref") ? document.getElementById("remit-modify-ref").value : "").trim();
  const isModify = !!modifyRef;

  const source = document.getElementById("remit-source").value;
  const isInternal = source === "INTERNAL_TRANSFER";
  const isAdmin = !!(document.getElementById("remit-is-admin") && document.getElementById("remit-is-admin").checked && !isInternal);
  const transferScope = document.getElementById("remit-transfer-scope") ? document.getElementById("remit-transfer-scope").value : "MEMBER";
  const needsMember = !isAdmin && !(isInternal && transferScope === "COOP_GL");

  const rawMemberVal = document.getElementById("remit-member").value;
  const memberId = (needsMember && rawMemberVal) ? parseInt(rawMemberVal) : null;
  const type = document.getElementById("remit-type").value;
  const date = document.getElementById("remit-date").value;
  const totalAmount = parseFloat(document.getElementById("remit-total-amount").value || 0);
  const reference = document.getElementById("remit-reference").value;
  const narration = document.getElementById("remit-narration").value;
  const linkedPaymentId = document.getElementById("remit-linked-payment-id").value ? parseInt(document.getElementById("remit-linked-payment-id").value) : null;

  const debitCategory = (!isInternal && !isAdmin && type === "DEBIT" && document.getElementById("remit-debit-category"))
    ? document.getElementById("remit-debit-category").value
    : null;
  const loanId = (debitCategory === "LOAN_DISBURSEMENT" && document.getElementById("remit-loan-id") && document.getElementById("remit-loan-id").value)
    ? parseInt(document.getElementById("remit-loan-id").value, 10)
    : null;
  const adminGlCode = (isAdmin && document.getElementById("remit-admin-gl"))
    ? document.getElementById("remit-admin-gl").value
    : null;
  const transferSource = (isInternal && document.getElementById("remit-transfer-source"))
    ? document.getElementById("remit-transfer-source").value
    : null;
  const transferDest = (isInternal && document.getElementById("remit-transfer-dest"))
    ? document.getElementById("remit-transfer-dest").value
    : null;

  const suspenseDepositId = (source === "SUSPENSE_2040" && document.getElementById("remit-suspense-select")?.value)
    ? parseInt(document.getElementById("remit-suspense-select").value, 10)
    : null;
  if (source === "SUSPENSE_2040" && (window._cachedRemitSuspenseItems || []).length > 0 && !suspenseDepositId && !isModify) {
    alert("Please select a Suspense transaction from the dropdown to link and clear GL 2040.");
    return;
  }

  if (needsMember && !memberId) {
    alert("Please select a member.");
    return;
  }
  if (debitCategory === "LOAN_DISBURSEMENT" && !loanId) {
    alert("Please select an APPROVED loan to withdraw.");
    return;
  }
  if (isAdmin && !adminGlCode) {
    alert("Please select an admin GL account.");
    return;
  }
  if (isInternal) {
    if (!transferSource || !transferDest) {
      alert("Please select both Source and Destination accounts for the Internal Transfer.");
      return;
    }
    if (transferSource === transferDest) {
      alert("Source and Destination accounts cannot be the same for an Internal Transfer.");
      return;
    }
  }
  if (totalAmount <= 0) {
    alert("Please enter a valid transaction amount greater than zero.");
    return;
  }

  const allocations = {};
  if (!isInternal && !isAdmin && type === "CREDIT") {
    const inputs = document.querySelectorAll(".remit-alloc-input");
    inputs.forEach(inp => {
      allocations[inp.dataset.key] = parseFloat(inp.value || 0) || 0;
    });
  }

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.innerHTML = "<span>⏳ Processing...</span>";
  }
  if (footerBtn) {
    footerBtn.disabled = true;
    footerBtn.innerHTML = "<span>⏳ Processing...</span>";
  }

  try {
    const endpoint = isModify
      ? `${API_BASE_URL}/treasury/modify-remittance`
      : `${API_BASE_URL}/treasury/process-remittance`;

    const bodyObj = isModify
      ? {
          member_id: memberId,
          group_reference: modifyRef,
          source: source,
          transaction_type: type,
          payment_date: date,
          total_amount: totalAmount,
          payment_reference: reference,
          narration: narration,
          allocations: allocations,
          reason: "Chairman modification (reverse & repost)"
        }
      : {
          member_id: memberId,
          source: source,
          transaction_type: type,
          payment_date: date,
          total_amount: totalAmount,
          payment_reference: reference,
          narration: narration,
          allocations: allocations,
          linked_payment_id: linkedPaymentId,
          suspense_deposit_id: suspenseDepositId,
          debit_category: debitCategory,
          loan_id: loanId,
          is_administrative: isAdmin,
          admin_gl_code: adminGlCode,
          transfer_source_account: transferSource,
          transfer_dest_account: transferDest,
          idempotency_key: window.activeRemitIdempotencyKey || null,
          apply_bank_charges: (!isInternal && !isAdmin && type === "DEBIT" && document.getElementById("remit-apply-bank-charges"))
            ? document.getElementById("remit-apply-bank-charges").checked
            : false
        };

    const res = await authenticatedFetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(bodyObj)
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || data.message || "Failed to process transaction");
    }

    alert(`✅ ${isModify ? "Payment Modified Successfully!" : "Payment Posted Successfully!"}\n\n${data.message || 'Payment saved successfully.'}`);
    closeSimplifiedRemittanceModal();
    loadInwardUploadsQueue();
    if (typeof loadFinancialDeskAdvices === "function") loadFinancialDeskAdvices();
    if (typeof loadVerifiedRemittancesTable === "function") loadVerifiedRemittancesTable();
    if (typeof loadAdminDashboard === "function") loadAdminDashboard();

  } catch (err) {
    console.error("Remittance error:", err);
    alert(`❌ Transaction Error: ${err.message}`);
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.innerHTML = `<span id="remit-submit-label">${isModify ? "💾 Save Modification" : "💾 Submit Payment"}</span>`;
    }
    if (footerBtn) {
      footerBtn.disabled = false;
      footerBtn.innerHTML = `<span id="remit-footer-submit-label">${isModify ? "💾 Save Modification" : "💾 Submit Payment"}</span>`;
    }
  }
}
window.handleSimplifiedRemittanceSubmit = handleSimplifiedRemittanceSubmit;

async function verifyManualBankPayment(paymentId) {
  if (!confirm("Confirm Polaris bank deposit verification? Funds will be distributed automatically (Ordinary Savings, Shares, Welfare).")) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/manual-payments/${paymentId}/verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        officer_id: currentUser ? currentUser.id : 1,
        officer_notes: "Polaris Bank branch deposit verified by Treasury"
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert("✅ Transfer Verified & Distributed successfully!");
      loadPendingManualPayments();
      loadExecutiveMetrics();
    } else {
      alert("Verification Error: " + (data.detail || "Failed"));
    }
  } catch (err) {
    alert("Connection error while verifying bank transfer.");
  }
}
window.verifyManualBankPayment = verifyManualBankPayment;

async function rejectManualBankPayment(paymentId) {
  const reason = prompt("Enter a reason for rejecting this deposit receipt:");
  if (!reason) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/manual-payments/${paymentId}/reject`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        officer_id: currentUser ? currentUser.id : 1,
        rejection_reason: reason
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert("Transfer rejected.");
      loadPendingManualPayments();
    } else {
      alert("Rejection Error: " + (data.detail || "Failed"));
    }
  } catch (err) {
    alert("Connection error while rejecting deposit.");
  }
}
window.rejectManualBankPayment = rejectManualBankPayment;

async function populateDirectCreditMembers() {
  const select = document.getElementById("direct-credit-member-id");
  if (!select) return;

  try {
    const res = await fetch(`${API_BASE_URL}/members`);
    if (res.ok) {
      const members = await res.json();
      select.innerHTML = '<option value="">Select Member...</option>' + 
        members.map(m => `<option value="${m.id}">${m.first_name} ${m.last_name} (${m.member_code})</option>`).join("");
    }
  } catch (e) {
    console.warn("Could not populate members for direct credit:", e);
  }
}
window.populateDirectCreditMembers = populateDirectCreditMembers;

async function handleDirectCreditSubmit(e) {
  e.preventDefault();
  const memberId = parseInt(document.getElementById("direct-credit-member-id").value);
  const destAccount = document.getElementById("direct-credit-dest-account").value;
  const amount = parseFloat(document.getElementById("direct-credit-amount").value);
  const bankRef = document.getElementById("direct-credit-bank-ref").value.trim();
  const narration = document.getElementById("direct-credit-narration").value.trim();

  if (!confirm(`Confirm posting direct credit of ₦${amount.toLocaleString()} to ${destAccount}?`)) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/manual-payments/direct-credit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        member_id: memberId,
        destination_account: destAccount,
        amount: amount,
        bank_reference: bankRef,
        narration: narration,
        officer_id: currentUser ? currentUser.id : 1
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert(`✅ Direct credit adjustment drafted successfully (Draft #${data.request_id || ''})!\nStatus: PENDING_APPROVAL.\n\nUnder Maker-Checker rules, a different authorized executive must review and approve this transaction before accounts are credited.`);
      document.getElementById("form-direct-credit").reset();
      if (typeof loadPendingExecutiveAdjustments === "function") loadPendingExecutiveAdjustments();
      loadExecutiveMetrics();
    } else {
      alert("Credit Error: " + (data.detail || "Failed"));
    }
  } catch (err) {
    alert("Connection error while posting direct credit.");
  }
}
window.handleDirectCreditSubmit = handleDirectCreditSubmit;

// -----------------------------------------------------------------------------
// DIRECT EXECUTIVE DEBIT & OUTWARD BANK PAYOUT DESK (DYNAMIC BANK CHARGES)
// -----------------------------------------------------------------------------
async function populateDirectDebitMembers() {
  const select = document.getElementById("direct-debit-member-id");
  if (!select) return;

  try {
    const res = await fetch(`${API_BASE_URL}/members`);
    if (res.ok) {
      const data = await res.json();
      const members = Array.isArray(data) ? data : (data.data || []);
      select.innerHTML = '<option value="">Select Member...</option>' + 
        members.map(m => `<option value="${m.id}">${m.first_name} ${m.last_name} (${m.member_code})</option>`).join("");
    }
  } catch (e) {
    console.warn("Could not populate members for direct debit:", e);
  }
}
window.populateDirectDebitMembers = populateDirectDebitMembers;

async function updateDirectDebitMemberBalance() {
  const select = document.getElementById("direct-debit-member-id");
  const balSpan = document.getElementById("direct-debit-member-bal");
  if (!select || !balSpan) return;
  const mId = select.value;
  if (!mId) {
    balSpan.textContent = "";
    return;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/members/${mId}/profile`);
    if (res.ok) {
      const data = await res.json();
      const profile = data.data || data;
      const savBal = profile.savings_balance || profile.savings || 0;
      balSpan.textContent = `Ordinary Savings Balance: ₦${parseFloat(savBal).toLocaleString('en-NG', {minimumFractionDigits: 2})}`;
    }
  } catch (e) {
    balSpan.textContent = "";
  }
}
window.updateDirectDebitMemberBalance = updateDirectDebitMemberBalance;

let debitPreviewTimer = null;
async function calculateDebitChargesPreview() {
  clearTimeout(debitPreviewTimer);
  debitPreviewTimer = setTimeout(async () => {
    const amtInput = document.getElementById("direct-debit-amount");
    const previewBox = document.getElementById("direct-debit-charges-preview");
    if (!amtInput || !previewBox) return;

    const amt = parseFloat(amtInput.value);
    if (!amt || amt <= 0) {
      previewBox.classList.add("hidden");
      return;
    }

    try {
      const res = await fetch(`${API_BASE_URL}/accounting/bank-debit-charges?amount=${amt}`);
      if (res.ok) {
        const body = await res.json();
        const c = body.data || body;
        previewBox.classList.remove("hidden");
        document.getElementById("preview-charges-bearer").textContent = `BEARER: ${c.charges_bearer}`;
        document.getElementById("preview-gross-amt").textContent = `₦${c.gross_amount.toLocaleString('en-NG', {minimumFractionDigits: 2})}`;
        document.getElementById("preview-camf-amt").textContent = `₦${c.camf_amount.toLocaleString('en-NG', {minimumFractionDigits: 2})}`;
        document.getElementById("preview-stamp-amt").textContent = `₦${c.stamp_duty_amount.toLocaleString('en-NG', {minimumFractionDigits: 2})}`;
        document.getElementById("preview-vat-amt").textContent = `₦${c.vat_amount.toLocaleString('en-NG', {minimumFractionDigits: 2})}`;
        document.getElementById("preview-total-charges").textContent = `₦${c.total_bank_charges.toLocaleString('en-NG', {minimumFractionDigits: 2})}`;
        document.getElementById("preview-total-outflow").textContent = `₦${c.total_debit_from_polaris.toLocaleString('en-NG', {minimumFractionDigits: 2})}`;
      }
    } catch (e) {
      console.warn("Error calculating bank debit charges preview:", e);
    }
  }, 250);
}
window.calculateDebitChargesPreview = calculateDebitChargesPreview;

async function handleDirectDebitSubmit(e) {
  e.preventDefault();
  const memberId = parseInt(document.getElementById("direct-debit-member-id").value);
  const category = document.getElementById("direct-debit-category").value;
  const amount = parseFloat(document.getElementById("direct-debit-amount").value);
  const bankName = (document.getElementById("direct-debit-bank-name")?.value || "").trim();
  const accountNumber = (document.getElementById("direct-debit-account-number")?.value || "").trim();
  const narration = document.getElementById("direct-debit-narration").value.trim();

  if (!memberId || !amount || amount <= 0 || !narration) {
    alert("Please fill in all mandatory fields with valid values.");
    return;
  }

  if (!confirm(`Confirm paying out direct debit of ₦${amount.toLocaleString()} from ${category}? Polaris Bank debit charges will be automatically posted.`)) return;

  const btn = document.getElementById("btn-submit-direct-debit");
  if (btn) btn.disabled = true;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/manual-payments/direct-debit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        member_id: memberId,
        amount: amount,
        debit_category: category,
        narration: narration,
        bank_name: bankName || null,
        account_number: accountNumber || null
      })
    });

    const data = await res.json();
    if (res.ok) {
      const netStr = data.net_payout != null ? `\nNet Payout: ₦${Number(data.net_payout).toLocaleString('en-NG', {minimumFractionDigits: 2})}` : '';
      alert(`✅ Direct debit payout drafted successfully (Draft #${data.request_id || ''})!\nStatus: PENDING_APPROVAL.${netStr}\n\nUnder Maker-Checker rules, a different authorized executive must review and approve this transaction before funds are paid out.`);
      document.getElementById("form-direct-debit").reset();
      document.getElementById("direct-debit-charges-preview").classList.add("hidden");
      document.getElementById("direct-debit-member-bal").textContent = "";
      if (typeof loadPendingExecutiveAdjustments === "function") loadPendingExecutiveAdjustments();
      if (typeof loadExecutiveMetrics === "function") loadExecutiveMetrics();
    } else {
      alert("Debit Error: " + (data.detail || "Failed to post payout"));
    }
  } catch (err) {
    alert("Connection error while posting direct debit payout.");
  } finally {
    if (btn) btn.disabled = false;
  }
}
window.handleDirectDebitSubmit = handleDirectDebitSubmit;

// -----------------------------------------------------------------------------
// DUAL-CONTROL MAKER-CHECKER ADJUSTMENTS QUEUE & WORKFLOW
// -----------------------------------------------------------------------------
async function loadPendingExecutiveAdjustments() {
  const tbody = document.getElementById("table-pending-adjustments-body");
  if (!tbody) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/manual-payments/adjustments/pending`);
    if (!res.ok) {
      tbody.innerHTML = `<tr><td colspan="7" class="py-4 text-center text-rose-500 italic">Failed to load pending adjustments queue.</td></tr>`;
      return;
    }
    const json = await res.json();
    const adjustments = json.data || [];
    if (adjustments.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="py-6 text-center text-slate-400 italic">No adjustments pending executive review.</td></tr>`;
      return;
    }

    tbody.innerHTML = adjustments.map(adj => {
      const isCredit = adj.request_type === "DIRECT_CREDIT";
      const typeBadge = isCredit 
        ? `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 text-emerald-800 border border-emerald-300">CREDIT</span>`
        : `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-rose-100 text-rose-800 border border-rose-300">DEBIT</span>`;
      
      const isMaker = currentUser && currentUser.id === adj.maker_id;
      const bankDetails = adj.bank_details || {};
      const netPayout = bankDetails.net_payout != null ? ` (Net: ₦${Number(bankDetails.net_payout).toLocaleString('en-NG', {minimumFractionDigits: 2})})` : '';

      let actionCell = "";
      if (isMaker) {
        actionCell = `<span class="px-2 py-1 rounded text-[10px] font-bold bg-slate-100 text-slate-600 border border-slate-300 inline-block" title="Maker cannot approve their own adjustment">⏳ You are Maker (Awaiting Checker)</span>`;
      } else {
        actionCell = `
          <div class="flex items-center justify-end gap-1.5">
            <button onclick="handleApproveAdjustment(${adj.id})" class="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[11px] shadow-sm transition active:scale-95 flex items-center gap-1">
              <span>✅ Approve & Post</span>
            </button>
            <button onclick="handleRejectAdjustment(${adj.id})" class="px-2 py-1 rounded-lg bg-slate-200 hover:bg-rose-100 text-slate-700 hover:text-rose-700 font-bold text-[11px] transition active:scale-95">
              <span>Reject</span>
            </button>
          </div>
        `;
      }

      const dateStr = adj.created_at ? adj.created_at.split('T')[0] : 'N/A';

      return `
        <tr class="hover:bg-amber-50/40 transition">
          <td class="py-2.5 px-3 font-mono text-slate-600">
            <div class="font-bold text-slate-800">#${adj.id}</div>
            <div class="text-[10px] text-slate-400">${dateStr}</div>
          </td>
          <td class="py-2.5 px-3">${typeBadge}</td>
          <td class="py-2.5 px-3">
            <div class="font-bold text-slate-900">${adj.first_name} ${adj.last_name}</div>
            <div class="text-[10px] font-mono text-slate-500">${adj.member_code}</div>
          </td>
          <td class="py-2.5 px-3 font-mono">
            <div class="font-bold text-slate-900">₦${adj.amount.toLocaleString('en-NG', {minimumFractionDigits: 2})}</div>
            <div class="text-[10px] text-slate-500 font-sans">${adj.category.replace(/_/g, ' ')}${netPayout}</div>
          </td>
          <td class="py-2.5 px-3 max-w-xs text-slate-600 truncate" title="${adj.narration}">
            <span class="block truncate">${adj.narration}</span>
            <span class="text-[10px] text-slate-400 font-mono">Ref: ${adj.bank_reference || 'N/A'}</span>
          </td>
          <td class="py-2.5 px-3 text-slate-600">
            <div class="font-medium text-slate-800">${adj.maker_name || ('Officer #' + adj.maker_id)}</div>
            <div class="text-[10px] text-slate-400">${adj.maker_role || 'Executive'}</div>
          </td>
          <td class="py-2.5 px-3 text-right">${actionCell}</td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    console.warn("Error loading pending adjustments:", err);
    tbody.innerHTML = `<tr><td colspan="7" class="py-4 text-center text-rose-500 italic">Error connecting to adjustments service.</td></tr>`;
  }
}
window.loadPendingExecutiveAdjustments = loadPendingExecutiveAdjustments;

async function handleApproveAdjustment(requestId) {
  if (!confirm(`Are you sure you want to APPROVE and POST adjustment #${requestId} to the General Ledger and member account?`)) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/manual-payments/adjustments/${requestId}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "APPROVE" })
    });
    const data = await res.json();
    if (res.ok) {
      alert(`✅ Adjustment #${requestId} approved and posted successfully! Both Maker and Checker have been recorded for audit.`);
      loadPendingExecutiveAdjustments();
      loadExecutiveMetrics();
    } else {
      alert(`Approval Error: ${data.detail || "Failed to approve adjustment."}`);
    }
  } catch (err) {
    alert("Connection error while approving adjustment.");
  }
}
window.handleApproveAdjustment = handleApproveAdjustment;

async function handleRejectAdjustment(requestId) {
  const reason = prompt("Enter a rejection reason (min 5 chars):");
  if (!reason || reason.trim().length < 5) {
    alert("Rejection cancelled: A valid rejection reason is mandatory.");
    return;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/admin/manual-payments/adjustments/${requestId}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "REJECT", rejection_reason: reason.trim() })
    });
    const data = await res.json();
    if (res.ok) {
      alert(`Adjustment #${requestId} has been rejected.`);
      loadPendingExecutiveAdjustments();
    } else {
      alert(`Rejection Error: ${data.detail || "Failed to reject adjustment."}`);
    }
  } catch (err) {
    alert("Connection error while rejecting adjustment.");
  }
}
window.handleRejectAdjustment = handleRejectAdjustment;


// -----------------------------------------------------------------------------
// 6. PAYMENT ADVICE MODIFICATION DESK
// -----------------------------------------------------------------------------
async function loadFinancialDeskAdvices() {
  const tbody = document.getElementById("exec-advices-tbody");
  if (!tbody) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/payment-advices`, {
      credentials: "include",
      headers: getAuthHeaders()
    });
    if (!res.ok) throw new Error("Could not load payment advices from server");
    const json = await res.json();
    const advices = (json.data && json.data.advices) ? json.data.advices : (Array.isArray(json.data) ? json.data : []);

    if (advices.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="p-6 text-center text-slate-400">No payment advices generated yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = advices.slice(0, 30).map(a => {
      const b = a.breakdown || {};
      const savings = (b.regular_savings && b.regular_savings.expected) || 0;
      const shares = (b.share_capital && b.share_capital.expected) || 0;
      const welfare = (b.welfare && b.welfare.expected) || 0;
      const loans = (b.loan_repayment && b.loan_repayment.expected) || 0;
      const reg = (b.registration_fee && b.registration_fee.expected) || 0;
      const total = (a.totals && a.totals.total_expected) || 0;
      const statusBadge = a.status === "FULLY_SETTLED"
        ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800">FULLY SETTLED</span>`
        : (a.status === "PARTIALLY_PAID"
          ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-100 text-blue-800">PARTIALLY PAID</span>`
          : `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800">DUE</span>`);

      const escapedMemberName = (a.member_name || 'Member').replace(/'/g, "\\'");

      return `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100">
          <td class="p-3 font-mono text-indigo-900 font-bold">${a.advice_reference}</td>
          <td class="p-3 font-bold text-slate-900">
            <div>${a.member_name}</div>
            <span class="text-[10px] font-mono text-slate-400">${a.member_code} &bull; ${a.tier || 'STANDARD'}</span>
          </td>
          <td class="p-3 font-mono font-bold text-slate-800">${formatNaira(savings)}</td>
          <td class="p-3 font-mono font-bold text-slate-800">${formatNaira(shares)}</td>
          <td class="p-3 font-mono font-bold text-slate-800">${formatNaira(welfare)}</td>
          <td class="p-3 font-mono font-bold text-emerald-700">${formatNaira(total)}</td>
          <td class="p-3">${statusBadge}</td>
          <td class="p-3 text-right">
            <button onclick="openModifyAdviceModal(${a.id}, '${escapedMemberName}', ${savings}, ${shares}, ${welfare}, ${loans}, ${reg})" class="px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-[10px] transition shadow-sm">
              ✏️ Modify
            </button>
          </td>
        </tr>
      `;
    }).join("");

  } catch (err) {
    console.warn("Could not load advices:", err);
    tbody.innerHTML = `<tr><td colspan="8" class="p-4 text-center text-rose-500">Error loading payment advices from server: ${err.message}</td></tr>`;
  }
}
window.loadFinancialDeskAdvices = loadFinancialDeskAdvices;

function openModifyAdviceModal(adviceId, memberName, currSavings, currShares, currWelfare, currLoan, currReg) {
  const modal = document.getElementById("modal-modify-advice");
  if (!modal) return;

  const idInput = document.getElementById("modify-advice-id");
  const memberDisplay = document.getElementById("modify-advice-member-name");
  const savingsInput = document.getElementById("mod-advice-savings") || document.getElementById("modify-advice-savings");
  const sharesInput = document.getElementById("mod-advice-shares") || document.getElementById("modify-advice-shares");
  const welfareInput = document.getElementById("mod-advice-welfare") || document.getElementById("modify-advice-welfare");
  const loanInput = document.getElementById("mod-advice-loan");
  const targetsInput = document.getElementById("mod-advice-targets");
  const finesInput = document.getElementById("mod-advice-fines");
  const regInput = document.getElementById("mod-advice-registration");

  if (idInput) idInput.value = adviceId || 1;
  if (memberDisplay) memberDisplay.textContent = memberName || "Member";
  if (savingsInput) savingsInput.value = currSavings !== undefined ? currSavings : 21500;
  if (sharesInput) sharesInput.value = currShares !== undefined ? currShares : 2500;
  if (welfareInput) welfareInput.value = currWelfare !== undefined ? currWelfare : 1000;
  if (loanInput) loanInput.value = currLoan !== undefined ? currLoan : 0;
  if (targetsInput) targetsInput.value = 0;
  if (finesInput) finesInput.value = 0;
  if (regInput) regInput.value = currReg !== undefined ? currReg : 0;

  modal.classList.remove("hidden");
}
window.openModifyAdviceModal = openModifyAdviceModal;

function closeModifyAdviceModal() {
  const modal = document.getElementById("modal-modify-advice");
  if (modal) modal.classList.add("hidden");
}
window.closeModifyAdviceModal = closeModifyAdviceModal;

async function handleModifyAdviceSubmit(e) {
  e.preventDefault();
  const token = localStorage.getItem("token") || (currentUser && currentUser.token);
  const adviceId = document.getElementById("modify-advice-id").value;
  const savings = parseFloat((document.getElementById("mod-advice-savings") || document.getElementById("modify-advice-savings") || {}).value || 0);
  const shares = parseFloat((document.getElementById("mod-advice-shares") || document.getElementById("modify-advice-shares") || {}).value || 0);
  const welfare = parseFloat((document.getElementById("mod-advice-welfare") || document.getElementById("modify-advice-welfare") || {}).value || 0);
  const loan = parseFloat((document.getElementById("mod-advice-loan") || {}).value || 0);
  const targets = parseFloat((document.getElementById("mod-advice-targets") || {}).value || 0);
  const fines = parseFloat((document.getElementById("mod-advice-fines") || {}).value || 0);
  const regFee = parseFloat((document.getElementById("mod-advice-registration") || {}).value || 0);

  const scopeRadio = document.querySelector('input[name="advice-scope"]:checked');
  const scope = scopeRadio ? scopeRadio.value : ((document.getElementById("modify-advice-scope") || {}).value || "THIS_MONTH_ONLY");
  const justification = ((document.getElementById("mod-advice-justification") || document.getElementById("modify-advice-justification") || {}).value || "").trim();

  try {
    const res = await fetch(`${API_BASE_URL}/admin/payment-advices/${adviceId}/modify`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { "Authorization": `Bearer ${token}` } : {})
      },
      body: JSON.stringify({
        scope: scope,
        statutory_justification: justification,
        amount_regular_savings: savings,
        amount_share_capital: shares,
        amount_welfare: welfare,
        amount_loan_repayment: loan,
        amount_target_savings: targets,
        amount_fines: fines,
        amount_registration_fee: regFee
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert("✅ Payment advice modified successfully and logged in the audit trail.");
      closeModifyAdviceModal();
      loadFinancialDeskAdvices();
    } else {
      alert("Modification Error: " + (data.detail || "Failed"));
    }
  } catch (err) {
    alert("Connection error while modifying payment advice.");
  }
}
window.handleModifyAdviceSubmit = handleModifyAdviceSubmit;


// -----------------------------------------------------------------------------
// 7. DYNAMIC RBAC & OPERATIONAL ROLE ALLOCATION (DESK-RBAC)
// -----------------------------------------------------------------------------
let cachedSystemRoles = [];
let cachedSystemPermissions = [];

async function loadRbacDesk() {
  const rolesContainer = document.getElementById("rbac-roles-grid");
  const roleSelect = document.getElementById("rbac-assign-role-id");
  const memberSelect = document.getElementById("rbac-assign-member-id");

  try {
    // 1. Fetch Roles
    const rolesRes = await fetch(`${API_BASE_URL}/admin/roles`, {
      headers: { ...getAuthHeaders() }
    });
    if (rolesRes.ok) {
      const rolesJson = await rolesRes.json();
      cachedSystemRoles = Array.isArray(rolesJson) ? rolesJson : (rolesJson.data || []);

      if (rolesContainer) {
        if (cachedSystemRoles.length === 0) {
          rolesContainer.innerHTML = `
            <div class="p-6 rounded-2xl bg-slate-50 border border-slate-200 text-center text-xs text-slate-400 col-span-3">
              No operational roles configured.
            </div>
          `;
        } else {
          rolesContainer.innerHTML = cachedSystemRoles.map(r => `
            <div class="glass-panel p-5 rounded-2xl border border-slate-200 shadow-sm space-y-3.5 hover:shadow-md transition">
              <div class="flex justify-between items-start gap-2">
                <div>
                  <span class="px-2 py-0.5 rounded text-[10px] font-black uppercase tracking-wider ${r.is_system_role ? 'bg-indigo-100 text-indigo-900 border border-indigo-200' : 'bg-purple-100 text-purple-900 border border-purple-200'}">
                    ${r.is_system_role ? 'Standard' : 'Custom'}
                  </span>
                  <h4 class="font-bold text-sm text-wmcNavy-950 mt-1.5">${escapeHTML(r.role_name || '')}</h4>
                  <span class="font-mono text-[10px] text-slate-400 block">${escapeHTML(r.role_code || '')}</span>
                </div>
                <span class="px-2 py-1 rounded-full text-[10px] font-bold bg-slate-100 text-slate-700 whitespace-nowrap">
                  ${r.permission_count || (r.permissions ? r.permissions.length : 0)} Perms
                </span>
              </div>
              <p class="text-xs text-slate-500 leading-relaxed min-h-[32px]">${escapeHTML(r.description || 'Standard role.')}</p>
              
              <div class="pt-2.5 border-t border-slate-100 flex items-center justify-between text-xs">
                <div class="flex items-center gap-2 w-full justify-between">
                  <button type="button" onclick="openEditRoleModal(${r.id})" class="px-3 py-1.5 rounded-lg bg-purple-50 hover:bg-purple-100 text-purple-700 font-bold transition flex items-center gap-1 active:scale-95 shadow-xs">
                    <span>✏️</span><span>Modify</span>
                  </button>
                  ${!r.is_system_role ? `
                    <button type="button" onclick="handleDeleteRole(${r.id}, '${(r.role_name || '').replace(/'/g, "\\'")}')" class="px-3 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-600 font-bold transition flex items-center gap-1 active:scale-95 shadow-xs">
                      <span>🗑️</span><span>Delete</span>
                    </button>
                  ` : `
                    <span class="text-[10px] text-slate-400 font-medium flex items-center gap-1">
                      <span>🔒</span><span>Protected System Role</span>
                    </span>
                  `}
                </div>
              </div>
            </div>
          `).join("");
        }
      }

      if (roleSelect) {
        const excludedOfficerCodes = [
          "PRESIDENT", "GENERAL_SECRETARY", "FINANCIAL_SECRETARY", 
          "TREASURER", "SUPER_ADMIN", "LEGAL_COMPLIANCE_LEAD", 
          "TECHNOLOGY_SYSTEMS_LEAD", "MEMBER"
        ];
        const assignableRoles = cachedSystemRoles.filter(r => !excludedOfficerCodes.includes(r.role_code));
        roleSelect.innerHTML = '<option value="">Select a committee or operational role to assign...</option>' + 
          assignableRoles.map(r => `<option value="${r.id}">${escapeHTML(r.role_name || '')} (${escapeHTML(r.role_code || '')})</option>`).join("");
      }
    } else {
      if (rolesRes.status === 401) {
        if (rolesContainer) {
          rolesContainer.innerHTML = `
            <div class="p-6 rounded-2xl bg-amber-50 border border-amber-200 text-center text-xs text-amber-800 col-span-3">
              ⚠️ Your session has expired. Please <a href="javascript:void(0)" onclick="openLoginModal()" class="font-bold underline text-amber-950 hover:text-amber-800">Sign In Again</a> to load operational roles.
            </div>
          `;
        }
        if (roleSelect) roleSelect.innerHTML = '<option value="">Session expired - please sign in</option>';
      } else if (rolesRes.status === 403) {
        if (rolesContainer) {
          rolesContainer.innerHTML = `
            <div class="p-6 rounded-2xl bg-rose-50 border border-rose-200 text-center text-xs text-rose-700 col-span-3">
              ⚠️ Executive clearance required to view operational roles.
            </div>
          `;
        }
      } else {
        if (rolesContainer) {
          rolesContainer.innerHTML = `
            <div class="p-6 rounded-2xl bg-rose-50 border border-rose-200 text-center text-xs text-rose-700 col-span-3">
              Failed to load roles (Server error ${rolesRes.status}).
            </div>
          `;
        }
      }
    }

    // 2. Fetch Members for assignment dropdown
    if (memberSelect) {
      const memRes = await fetch(`${API_BASE_URL}/members`, {
        headers: { ...getAuthHeaders() }
      });
      if (memRes.ok) {
        const memData = await memRes.json();
        const members = Array.isArray(memData) ? memData : (memData.data || memData.members || []);
        memberSelect.innerHTML = '<option value="">Choose a member...</option>' +
          members.map(m => {
            const name = m.full_name || `${m.first_name || ''} ${m.last_name || ''}`.trim() || 'Member';
            return `<option value="${m.id}">${escapeHTML(name)} (${escapeHTML(m.member_code || '')})</option>`;
          }).join("");
      } else {
        if (memRes.status === 401) {
          memberSelect.innerHTML = '<option value="">Session expired - please sign in</option>';
        } else {
          memberSelect.innerHTML = '<option value="">Failed to load member list</option>';
        }
      }
    }

  } catch (err) {
    console.warn("Could not load RBAC desk:", err);
    if (rolesContainer) rolesContainer.innerHTML = `<div class="p-4 text-center text-rose-500 col-span-3">Failed to load roles: ${err.message || 'Network error'}</div>`;
  }

  // Always load executive users table and profile card for RBAC desk
  try {
    if (typeof loadAdminUsers === "function") {
      await loadAdminUsers();
    }
  } catch (e) {
    console.warn("loadAdminUsers error during loadRbacDesk:", e);
  }
  try {
    if (typeof renderAdminMyProfileCard === "function") {
      renderAdminMyProfileCard();
    }
  } catch (e) {
    console.warn("renderAdminMyProfileCard error during loadRbacDesk:", e);
  }
}
window.loadRbacDesk = loadRbacDesk;

async function openCreateRoleModal(roleToEdit = null) {
  const modal = document.getElementById("modal-create-role");
  if (!modal) return;

  const permsContainer = document.getElementById("role-permissions-checklist") || document.getElementById("modal-create-role-permissions-list");
  const editIdInput = document.getElementById("edit-role-id");
  const codeInput = document.getElementById("new-role-code") || document.getElementById("create-role-code");
  const nameInput = document.getElementById("new-role-name") || document.getElementById("create-role-name");
  const descInput = document.getElementById("new-role-desc") || document.getElementById("create-role-desc");
  const titleEl = document.getElementById("modal-role-title");
  const subtitleEl = document.getElementById("modal-role-subtitle");
  const submitTextEl = document.getElementById("btn-save-custom-role-text");

  let activePermKeys = [];
  if (roleToEdit) {
    if (editIdInput) editIdInput.value = roleToEdit.id;
    const isStatutory = !!roleToEdit.is_system_role;
    if (titleEl) titleEl.textContent = isStatutory ? `Modify System Role: ${roleToEdit.role_name}` : `Modify Custom Role: ${roleToEdit.role_name}`;
    if (subtitleEl) subtitleEl.textContent = isStatutory 
      ? `Update permissions for protected role ${roleToEdit.role_code}.`
      : `Update permissions for ${roleToEdit.role_code}.`;
    if (codeInput) {
      codeInput.value = roleToEdit.role_code;
      codeInput.readOnly = true;
      codeInput.disabled = false;
      codeInput.classList.add("bg-slate-100", "cursor-not-allowed");
    }
    if (nameInput) nameInput.value = roleToEdit.role_name;
    if (descInput) descInput.value = roleToEdit.description || "";
    if (submitTextEl) submitTextEl.textContent = "Save Changes & Update Permissions";

    if (roleToEdit.permissions && Array.isArray(roleToEdit.permissions)) {
      activePermKeys = roleToEdit.permissions.map(p => typeof p === "string" ? p : (p.perm_key || p.permission_code));
    }
  } else {
    if (editIdInput) editIdInput.value = "";
    if (titleEl) titleEl.textContent = "Create Custom Operational Role";
    if (subtitleEl) subtitleEl.textContent = "Define a new access role and select granular permissions across cooperative modules.";
    if (codeInput) {
      codeInput.value = "";
      codeInput.disabled = false;
      codeInput.readOnly = false;
      codeInput.classList.remove("bg-slate-100", "cursor-not-allowed");
    }
    if (nameInput) nameInput.value = "";
    if (descInput) descInput.value = "";
    if (submitTextEl) submitTextEl.textContent = "Create Role & Bind Permissions";
  }

  if (permsContainer) {
    try {
      permsContainer.innerHTML = '<span class="text-slate-400 p-2">Loading permissions matrix...</span>';
      const res = await fetch(`${API_BASE_URL}/admin/permissions`, {
        headers: { ...getAuthHeaders() }
      });
      if (res.ok) {
        const permsData = await res.json();
        cachedSystemPermissions = Array.isArray(permsData) ? permsData : (permsData.data || []);
        const totalPermsEl = document.getElementById("rbac-total-permissions-count");
        if (totalPermsEl && cachedSystemPermissions.length > 0) {
          totalPermsEl.textContent = `${cachedSystemPermissions.length} Permissions Active`;
        }
        
        permsContainer.innerHTML = cachedSystemPermissions.map(p => {
          const permKey = p.perm_key || p.permission_code;
          const permName = p.perm_name || p.permission_name || permKey;
          const moduleName = p.module || p.module_name || "GENERAL";
          const desc = p.description || "";
          const isChecked = activePermKeys.includes(permKey);

          return `
            <label class="flex items-start gap-2.5 p-2.5 rounded-xl border border-slate-200 bg-white hover:bg-purple-50/50 hover:border-purple-300 cursor-pointer transition select-none shadow-xs">
              <input type="checkbox" name="role_perms" value="${permKey}" class="mt-0.5 rounded border-slate-300 text-purple-600 focus:ring-purple-500" ${isChecked ? "checked" : ""} />
              <div class="flex-1 min-w-0">
                <div class="flex items-center justify-between gap-1">
                  <span class="font-bold text-xs text-slate-800 truncate">${escapeHTML(permName)}</span>
                  <span class="text-[9px] font-black uppercase px-1.5 py-0.2 rounded bg-slate-100 text-slate-600 tracking-wider">${escapeHTML(moduleName)}</span>
                </div>
                <span class="text-[10px] text-slate-400 font-mono block mt-0.5">${escapeHTML(permKey)}</span>
                ${desc ? `<p class="text-[10px] text-slate-500 mt-1 leading-snug line-clamp-2">${escapeHTML(desc)}</p>` : ''}
              </div>
            </label>
          `;
        }).join("");
      } else {
        permsContainer.innerHTML = '<span class="text-rose-500 p-2">Failed to load permissions matrix.</span>';
      }
    } catch (e) {
      console.warn("Could not load permissions list:", e);
      permsContainer.innerHTML = '<span class="text-rose-500 p-2">Connection error loading permissions.</span>';
    }
  }

  modal.classList.remove("hidden");
}
window.openCreateRoleModal = openCreateRoleModal;

async function openEditRoleModal(roleId) {
  let role = cachedSystemRoles.find(r => r.id == roleId);
  if (!role) {
    try {
      const rolesRes = await fetch(`${API_BASE_URL}/admin/roles`, {
        headers: { ...getAuthHeaders() }
      });
      if (rolesRes.ok) {
        const rolesJson = await rolesRes.json();
        cachedSystemRoles = Array.isArray(rolesJson) ? rolesJson : (rolesJson.data || []);
        role = cachedSystemRoles.find(r => r.id == roleId);
      }
    } catch (e) {
      console.warn("Error refetching roles:", e);
    }
  }
  if (!role) {
    alert("Role not found in current cache.");
    return;
  }
  openCreateRoleModal(role);
}
window.openEditRoleModal = openEditRoleModal;

function toggleAllRolePerms(checkAll) {
  const checkboxes = document.querySelectorAll('input[name="role_perms"]');
  checkboxes.forEach(cb => cb.checked = checkAll);
}
window.toggleAllRolePerms = toggleAllRolePerms;

async function handleDeleteRole(roleId, roleName) {
  if (!confirm(`⚠️ Delete the custom role '${roleName}'?\n\nMembers with this role lose its access immediately.`)) {
    return;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/admin/roles/${roleId}`, {
      method: "DELETE",
      headers: { ...getAuthHeaders() }
    });
    const data = await res.json();
    if (res.ok) {
      alert(`✅ Custom role '${roleName}' deleted successfully.`);
      loadRbacDesk();
    } else {
      alert(`Error deleting role: ${data.detail || "Action failed."}`);
    }
  } catch (err) {
    alert("Connection error while deleting role.");
  }
}
window.handleDeleteRole = handleDeleteRole;

function closeCreateRoleModal() {
  const modal = document.getElementById("modal-create-role");
  if (modal) modal.classList.add("hidden");
  const form = document.getElementById("form-create-role");
  if (form) form.reset();
  const editIdInput = document.getElementById("edit-role-id");
  if (editIdInput) editIdInput.value = "";
  const codeInput = document.getElementById("new-role-code") || document.getElementById("create-role-code");
  if (codeInput) {
    codeInput.disabled = false;
    codeInput.readOnly = false;
    codeInput.classList.remove("bg-slate-100", "cursor-not-allowed");
  }
}
window.closeCreateRoleModal = closeCreateRoleModal;

async function handleCreateRoleSubmit(e) {
  e.preventDefault();
  const editIdInput = document.getElementById("edit-role-id");
  const editRoleId = editIdInput && editIdInput.value ? parseInt(editIdInput.value) : null;

  const codeInput = document.getElementById("new-role-code") || document.getElementById("create-role-code");
  const nameInput = document.getElementById("new-role-name") || document.getElementById("create-role-name");
  const descInput = document.getElementById("new-role-desc") || document.getElementById("create-role-desc");

  const code = codeInput ? codeInput.value.trim().toUpperCase() : "";
  const name = nameInput ? nameInput.value.trim() : "";
  const desc = descInput ? descInput.value.trim() : "";

  const checkedCheckboxes = document.querySelectorAll('input[name="role_perms"]:checked');
  const perms = Array.from(checkedCheckboxes).map(c => c.value);

  if (!editRoleId && !code) {
    alert("Role Code is required.");
    return;
  }
  if (!name) {
    alert("Role Name is required.");
    return;
  }
  if (perms.length === 0) {
    alert("Please select at least one permission for this operational role.");
    return;
  }

  try {
    let res;
    if (editRoleId) {
      res = await fetch(`${API_BASE_URL}/admin/roles/${editRoleId}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify({
          role_name: name,
          description: desc,
          permission_keys: perms,
          permission_codes: perms
        })
      });
    } else {
      res = await fetch(`${API_BASE_URL}/admin/roles`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify({
          role_code: code,
          role_name: name,
          description: desc,
          permission_keys: perms,
          permission_codes: perms
        })
      });
    }

    const data = await res.json();
    if (res.ok) {
      const actionMsg = editRoleId ? "updated" : "created";
      alert(`✅ Operational Role '${name}' ${actionMsg} successfully with ${perms.length} permissions!`);
      closeCreateRoleModal();
      loadRbacDesk();
    } else {
      alert("Role Save Error: " + (data.detail || "Failed"));
    }
  } catch (err) {
    alert("Connection error while saving custom role.");
  }
}
window.handleCreateRoleSubmit = handleCreateRoleSubmit;

async function loadMemberRoleBadges(memberId) {
  const container = document.getElementById("rbac-member-roles-list");
  if (!container) return;
  if (!memberId) {
    container.innerHTML = "Select a member above to inspect and manage roles.";
    return;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/members/${memberId}/roles`, {
      headers: { ...getAuthHeaders() }
    });
    if (res.ok) {
      const rolesData = await res.json();
      const roles = Array.isArray(rolesData) ? rolesData : (rolesData.data || []);
      if (!roles || roles.length === 0) {
        container.innerHTML = `<span class="text-slate-400 italic">No specialized operational roles assigned (Standard Member).</span>`;
        return;
      }

      container.innerHTML = roles.map(r => `
        <span class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-purple-100 text-purple-900 border border-purple-200">
          <span>🛡️ ${escapeHTML(r.role_name || '')}</span>
          <button type="button" onclick="revokeRoleFromMember(${memberId}, ${r.id})" class="text-rose-600 hover:text-rose-800 font-bold ml-1" title="Revoke role">✕</button>
        </span>
      `).join("");
    }
  } catch (e) {
    console.warn("Could not load member roles:", e);
  }
}
window.loadMemberRoleBadges = loadMemberRoleBadges;

async function handleAssignRoleClick() {
  const memberId = document.getElementById("rbac-assign-member-id").value;
  const roleId = document.getElementById("rbac-assign-role-id").value;
  const notes = document.getElementById("rbac-assign-notes").value.trim();

  if (!memberId || !roleId) {
    alert("Select a member and a role.");
    return;
  }

  try {
    const assignerId = currentUser && currentUser.id ? currentUser.id : 1;

    const res = await fetch(`${API_BASE_URL}/admin/members/${memberId}/roles`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify({
        role_id: parseInt(roleId),
        appointment_notes: notes,
        assigned_by_id: assignerId
      })
    });

    const data = await res.json();
    if (res.ok) {
      alert("✅ Role allocated successfully!");
      document.getElementById("rbac-assign-notes").value = "";
      loadMemberRoleBadges(memberId);
    } else {
      const err = formatApiErrorMessage(data.detail, "Role allocation failed.");
      alert(`⚠️ ${err}`);
    }
  } catch (err) {
    alert("⚠️ Connection error while assigning role.");
  }
}
window.handleAssignRoleClick = handleAssignRoleClick;

async function revokeRoleFromMember(memberId, roleId) {
  if (!confirm("Revoke this role from the member?")) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/members/${memberId}/roles/${roleId}`, {
      method: "DELETE",
      headers: { ...getAuthHeaders() }
    });

    if (res.ok) {
      alert("✅ Role revoked successfully.");
      loadMemberRoleBadges(memberId);
    } else {
      const data = await res.json();
      const err = formatApiErrorMessage(data.detail, "Role revocation failed.");
      alert(`⚠️ ${err}`);
    }
  } catch (err) {
    alert("⚠️ Connection error while revoking role.");
  }
}
window.revokeRoleFromMember = revokeRoleFromMember;


// -----------------------------------------------------------------------------
// 8. TAMPER-EVIDENT FORENSIC AUDIT TRAIL (DESK-AUDIT)
// -----------------------------------------------------------------------------
let cachedAuditLogs = [];

async function loadAuditLogs() {
  const tbody = document.getElementById("audit-logs-tbody");
  if (!tbody) return;

  const actionFilter = document.getElementById("audit-filter-action") ? document.getElementById("audit-filter-action").value : "";
  const resourceFilter = document.getElementById("audit-filter-resource") ? document.getElementById("audit-filter-resource").value : "";

  let url = `${API_BASE_URL}/admin/audit-logs?limit=50`;
  if (actionFilter) url += `&action=${encodeURIComponent(actionFilter)}`;
  if (resourceFilter) url += `&resource_type=${encodeURIComponent(resourceFilter)}`;

  try {
    const res = await fetch(url);
    const countDisplay = document.getElementById("audit-log-count");
    if (!res.ok) {
      if (res.status === 403) {
        tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-amber-700 font-sans font-medium">⛔ Restricted: Forensic audit trail is restricted to Executive Officers (President, Treasurer, Secretary) and Internal Auditor.</td></tr>`;
        if (countDisplay) countDisplay.textContent = "Restricted Access";
        return;
      }
      throw new Error(`HTTP ${res.status}`);
    }
    const resp = await res.json();
    cachedAuditLogs = resp.data?.logs || resp.logs || resp.data || [];

    if (countDisplay) countDisplay.textContent = `${resp.data?.total || cachedAuditLogs.length} Events Tracked`;

    if (!cachedAuditLogs || cachedAuditLogs.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-slate-400 font-sans">No audit records match your filters.</td></tr>`;
      return;
    }

    tbody.innerHTML = cachedAuditLogs.map(l => `
      <tr class="hover:bg-slate-50 transition border-b border-slate-100">
        <td class="p-3 text-slate-500 whitespace-nowrap">${(l.created_at || '').substring(0, 19).replace('T', ' ')}</td>
        <td class="p-3 font-sans font-bold text-slate-800">
          <div>${l.actor_name || 'System Operator'}</div>
          <span class="text-[10px] text-slate-400 font-mono">${l.actor_code || `USER-${l.user_id || l.actor_id}`}</span>
        </td>
        <td class="p-3"><span class="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-700">${l.actor_role || 'SYSTEM'}</span></td>
        <td class="p-3 font-bold text-indigo-900">${l.action}</td>
        <td class="p-3 text-slate-600">${l.resource_type} #${l.resource_id || ''}</td>
        <td class="p-3">
          <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800">
            ${l.status || 'RECORDED'}
          </span>
        </td>
        <td class="p-3 text-right">
          <button onclick="openAuditDiffModal(${l.id})" class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-900 text-white font-sans font-bold text-[10px] transition shadow-sm inline-flex items-center gap-1">
            <span>🔍</span><span>View Diff</span>
          </button>
        </td>
      </tr>
    `).join("");

  } catch (err) {
    console.warn("Could not load audit logs:", err);
    tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-rose-500 font-sans">Failed to load audit trail.</td></tr>`;
  }
}
window.loadAuditLogs = loadAuditLogs;

function openAuditDiffModal(logId) {
  const modal = document.getElementById("modal-view-audit-diff");
  if (!modal) return;

  const log = (cachedAuditLogs || []).find(l => Number(l.id) === Number(logId));
  if (!log) return;

  const summaryEl = document.getElementById("audit-diff-summary");
  const actionEl = document.getElementById("audit-diff-action");
  const actorEl = document.getElementById("audit-diff-actor");
  const resourceEl = document.getElementById("audit-diff-resource");
  const timestampEl = document.getElementById("audit-diff-timestamp");
  const beforeEl = document.getElementById("audit-diff-before");
  const afterEl = document.getElementById("audit-diff-after");

  if (summaryEl) summaryEl.textContent = log.summary || "No summary recorded.";
  if (actionEl) actionEl.textContent = log.action || "--";
  if (actorEl) actorEl.textContent = `${log.actor_name || "System"} (${log.actor_role || "ADMIN"})`;
  if (resourceEl) resourceEl.textContent = `${log.resource_type || "--"}${log.resource_id ? " #" + log.resource_id : ""}`;
  if (timestampEl) {
    const ts = log.created_at ? String(log.created_at).substring(0, 19).replace("T", " ") : "--";
    timestampEl.textContent = ts;
  }

  const formatJson = (val) => {
    if (val === null || val === undefined || val === "") return "null";
    try {
      if (typeof val === "string") val = JSON.parse(val);
      return JSON.stringify(val, null, 2);
    } catch (e) {
      return String(val);
    }
  };

  if (beforeEl) beforeEl.textContent = formatJson(log.details_before ?? log.before_state_json);
  if (afterEl) afterEl.textContent = formatJson(log.details_after ?? log.after_state_json);

  modal.classList.remove("hidden");
  modal.style.display = "flex";
}
window.openAuditDiffModal = openAuditDiffModal;

function closeAuditDiffModal() {
  const modal = document.getElementById("modal-view-audit-diff");
  if (modal) {
    modal.classList.add("hidden");
    modal.style.display = "none";
  }
}
window.closeAuditDiffModal = closeAuditDiffModal;

function exportAuditLogsCsv() {
  window.open(`${API_BASE_URL}/admin/audit-logs/export`, "_blank");
}
window.exportAuditLogsCsv = exportAuditLogsCsv;


// =============================================================================
// MEMBER OPERATIONS EXTENSIONS: GUARANTOR CONSENT, EXITS & BULK CSV
// =============================================================================

let cachedGuarantorRequests = [];
let activeConsentRequestId = null;
let cachedPendingExits = [];
let activeApproveExitId = null;

// --- 1. GUARANTOR IN-PORTAL DIGITAL CONSENT ---
async function loadIncomingGuarantorRequests() {
  if (!currentUser) return;
  const container = document.getElementById("incoming-guarantor-requests-list");
  if (!container) return;

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/guarantor-requests`, {
      headers: { ...getAuthHeaders() }
    });
    if (!res.ok) throw new Error("Failed to load guarantor requests.");
    const json = await res.json();
    cachedGuarantorRequests = json.data || [];

    if (cachedGuarantorRequests.length === 0) {
      container.innerHTML = `
        <div class="p-6 rounded-2xl bg-slate-50 border border-slate-200 text-center text-xs text-slate-400">
          You currently have no incoming peer loan guarantee requests or active guarantee liabilities.
        </div>
      `;
      return;
    }

    container.innerHTML = cachedGuarantorRequests.map(req => {
      const isPending = req.consent_status === "PENDING_CONSENT" || req.status === "PENDING_CONSENT";
      const statusBadge = isPending
        ? `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase bg-amber-100 text-amber-800 border border-amber-300">Action Required</span>`
        : (req.consent_status === "ACCEPTED" || req.status === "ACCEPTED"
            ? `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase bg-emerald-100 text-emerald-800 border border-emerald-300">Collateral Lien Active</span>`
            : `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase bg-slate-100 text-slate-600">${req.consent_status || req.status}</span>`);

      return `
        <div class="p-5 rounded-2xl border ${isPending ? 'border-amber-300 bg-amber-50/30' : 'border-slate-200 bg-white'} shadow-sm space-y-3">
          <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2 border-b border-slate-200/80">
            <div class="flex items-center gap-2">
              <span class="font-bold text-sm text-wmcNavy-950">${req.borrower_name} (${req.borrower_code})</span>
              ${statusBadge}
            </div>
            <span class="font-mono text-xs text-slate-500 font-bold">${req.loan_reference}</span>
          </div>

          <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <span class="text-[10px] text-slate-500 block uppercase">Product</span>
              <strong class="text-slate-800">${req.product_name || 'Ordinary Loan'}</strong>
            </div>
            <div>
              <span class="text-[10px] text-slate-500 block uppercase">Total Facility</span>
              <strong class="text-slate-800">${formatNaira(req.principal_amount)}</strong>
            </div>
            <div>
              <span class="text-[10px] text-amber-700 block uppercase">Requested Guarantee</span>
              <strong class="text-amber-800">${formatNaira(req.guaranteed_amount)}</strong>
            </div>
            <div>
              <span class="text-[10px] text-slate-500 block uppercase">Borrower Savings</span>
              <strong class="text-slate-700">${formatNaira(req.borrower_savings_balance)}</strong>
            </div>
          </div>

          ${isPending ? `
            <div class="pt-2 flex items-center justify-end gap-2 border-t border-slate-200/60">
              <button type="button" onclick="openGuarantorConsentModal(${req.guarantor_request_id || req.id})" class="px-4 py-2 rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-400 hover:to-amber-500 text-slate-950 font-black text-xs shadow transition flex items-center gap-1.5 active:scale-95">
                <span>✍️</span>
                <span>Review &amp; Sign Digital Consent</span>
              </button>
            </div>
          ` : `
            <div class="text-[11px] text-slate-500 flex items-center justify-between pt-1">
              <span>Lien Encumbered: <strong class="text-slate-700 font-mono">${formatNaira(req.lien_encumbered_amount || req.guaranteed_amount)}</strong></span>
              <span>Loan Stage: <strong class="text-indigo-800">${req.current_approval_stage}</strong></span>
            </div>
          `}
        </div>
      `;
    }).join("");

  } catch (err) {
    container.innerHTML = `<div class="p-4 rounded-xl bg-rose-50 text-rose-700 text-xs">${err.message}</div>`;
  }
}
window.loadIncomingGuarantorRequests = loadIncomingGuarantorRequests;

function openGuarantorConsentModal(requestId) {
  const req = cachedGuarantorRequests.find(r => (r.guarantor_request_id || r.id) === requestId);
  if (!req) return;
  activeConsentRequestId = requestId;

  const detailsEl = document.getElementById("guar-consent-details");
  if (detailsEl) {
    detailsEl.innerHTML = `
      <div class="flex justify-between border-b pb-1.5">
        <span class="text-slate-500">Applicant:</span>
        <strong class="text-slate-900">${req.borrower_name} (${req.borrower_code})</strong>
      </div>
      <div class="flex justify-between border-b pb-1.5">
        <span class="text-slate-500">Loan Facility:</span>
        <span class="font-mono">${req.loan_reference} (${req.product_name})</span>
      </div>
      <div class="flex justify-between border-b pb-1.5">
        <span class="text-slate-500">Total Loan Amount:</span>
        <strong class="text-slate-900">${formatNaira(req.principal_amount)}</strong>
      </div>
      <div class="flex justify-between border-b pb-1.5">
        <span class="text-amber-800 font-bold">Guaranteed Collateral Pledge:</span>
        <strong class="text-amber-900 text-sm">${formatNaira(req.guaranteed_amount)}</strong>
      </div>
      <div class="flex justify-between">
        <span class="text-slate-500">Applicant Savings Equity:</span>
        <span class="text-slate-700">${formatNaira(req.borrower_savings_balance)}</span>
      </div>
    `;
  }

  const commentInput = document.getElementById("guar-consent-comment");
  if (commentInput) commentInput.value = "";

  const modal = document.getElementById("modal-guarantor-consent");
  if (modal) modal.classList.remove("hidden");
}
window.openGuarantorConsentModal = openGuarantorConsentModal;

function closeGuarantorConsentModal() {
  const modal = document.getElementById("modal-guarantor-consent");
  if (modal) modal.classList.add("hidden");
  activeConsentRequestId = null;
}
window.closeGuarantorConsentModal = closeGuarantorConsentModal;

async function submitGuarantorDecision(decision) {
  if (!activeConsentRequestId || !currentUser) return;
  const comment = document.getElementById("guar-consent-comment")?.value?.trim() || "";

  if (decision === "DECLINE" && !confirm("Are you sure you want to decline guaranteeing this loan application?")) {
    return;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/guarantor-requests/${activeConsentRequestId}/respond`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision, comments: comment })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to submit decision.");

    alert(data.message || `Decision recorded: ${decision}`);
    closeGuarantorConsentModal();
    loadIncomingGuarantorRequests();
    if (typeof loadMemberSavingsSummary === "function") loadMemberSavingsSummary();
  } catch (err) {
    alert("Error: " + err.message);
  }
}
window.submitGuarantorDecision = submitGuarantorDecision;


// --- 2. COOPERATOR EXIT, WITHDRAWAL & SETTLEMENT DESK ---
async function loadPendingExitsDesk() {
  const tbody = document.getElementById("exec-exits-tbody");
  const badge = document.getElementById("tab-exits-badge");
  if (!tbody) return;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/exits/pending`);
    if (!res.ok) throw new Error("Failed to load pending exits.");
    const json = await res.json();
    cachedPendingExits = json.data || [];

    if (badge) badge.textContent = cachedPendingExits.length;

    if (cachedPendingExits.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="6" class="p-6 text-center text-slate-400">
            No pending exit requests or settlements at this time.
          </td>
        </tr>
      `;
      return;
    }

    tbody.innerHTML = cachedPendingExits.map(ex => {
      const isCleared = (ex.outstanding_loans_at_exit === 0 && ex.active_guarantor_commitments_count === 0);
      const clearanceBadge = isCleared
        ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800">Clear (0 Loans, 0 Guars)</span>`
        : `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-100 text-rose-800">Blocked: ${formatNaira(ex.outstanding_loans_at_exit)} Loans / ${ex.active_guarantor_commitments_count} Active Guars</span>`;

      return `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100">
          <td class="p-3">
            <strong class="text-slate-900 block">${ex.first_name} ${ex.last_name}</strong>
            <span class="font-mono text-slate-500 text-[11px]">${ex.member_code} (Exit #${ex.id})</span>
          </td>
          <td class="p-3">
            <span class="font-bold text-slate-800 block">${ex.exit_type}</span>
            <span class="text-[11px] text-slate-500">Notice: ${ex.notice_date} &bull; Expiry: ${ex.statutory_notice_expiry_date || 'N/A'}</span>
          </td>
          <td class="p-3 text-slate-700">
            <div>Savings: <strong>${formatNaira(ex.total_savings_at_exit + ex.total_target_savings_at_exit)}</strong></div>
            <div>Shares: <strong>${formatNaira(ex.total_shares_at_exit)}</strong></div>
          </td>
          <td class="p-3">
            ${clearanceBadge}
          </td>
          <td class="p-3">
            <strong class="text-emerald-700 text-sm font-mono block">${formatNaira(ex.net_refund_amount)}</strong>
            <span class="text-[10px] text-slate-400">Exit Fee: -${formatNaira(ex.exit_processing_fee)}</span>
          </td>
          <td class="p-3 text-right">
            <button type="button" onclick="openApproveExitModal(${ex.id})" class="px-3.5 py-1.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white font-bold text-xs shadow-sm transition active:scale-95">
              Approve Settlement
            </button>
          </td>
        </tr>
      `;
    }).join("");

  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-rose-600">${err.message}</td></tr>`;
  }
}
window.loadPendingExitsDesk = loadPendingExitsDesk;

function openApproveExitModal(exitId) {
  const exitRec = cachedPendingExits.find(e => e.id === exitId);
  if (!exitRec) return;
  activeApproveExitId = exitId;

  const summaryEl = document.getElementById("approve-exit-summary");
  if (summaryEl) {
    summaryEl.innerHTML = `
      <div class="flex justify-between border-b pb-1.5">
        <span class="text-slate-500">Exiting Member:</span>
        <strong class="text-slate-900">${exitRec.first_name} ${exitRec.last_name} (${exitRec.member_code})</strong>
      </div>
      <div class="flex justify-between border-b pb-1.5">
        <span class="text-slate-500">Exit Classification:</span>
        <span class="font-bold text-slate-800">${exitRec.exit_type}</span>
      </div>
      <div class="flex justify-between border-b pb-1.5">
        <span class="text-slate-500">Ordinary &amp; Target Savings:</span>
        <span>${formatNaira(exitRec.total_savings_at_exit + exitRec.total_target_savings_at_exit)}</span>
      </div>
      <div class="flex justify-between border-b pb-1.5">
        <span class="text-slate-500">Paid-Up Share Equity:</span>
        <span>${formatNaira(exitRec.total_shares_at_exit)}</span>
      </div>
      <div class="flex justify-between border-b pb-1.5">
        <span class="text-slate-500">Exit Administrative Fee:</span>
        <span class="text-rose-600 font-mono">-${formatNaira(exitRec.exit_processing_fee)}</span>
      </div>
      <div class="flex justify-between pt-1">
        <span class="text-emerald-800 font-bold text-sm">Net Refund Payable:</span>
        <strong class="text-emerald-900 font-mono text-base">${formatNaira(exitRec.net_refund_amount)}</strong>
      </div>
      <div class="pt-2 text-[11px] text-slate-500">
        Designated Bank: <strong>${exitRec.bank_name || 'Polaris Bank'}</strong> &bull; Acc: <strong>${exitRec.bank_account_number || 'N/A'}</strong> (${exitRec.bank_account_name || ''})
      </div>
    `;
  }

  const refInput = document.getElementById("approve-exit-payout-ref");
  if (refInput) {
    refInput.value = `POLARIS-EXIT-${Date.now().toString().slice(-6)}`;
  }

  const modal = document.getElementById("modal-approve-exit-settlement");
  if (modal) modal.classList.remove("hidden");
}
window.openApproveExitModal = openApproveExitModal;

function closeApproveExitModal() {
  const modal = document.getElementById("modal-approve-exit-settlement");
  if (modal) modal.classList.add("hidden");
  activeApproveExitId = null;
}
window.closeApproveExitModal = closeApproveExitModal;

async function confirmApproveExitSettlement() {
  if (!activeApproveExitId) return;
  const refCode = document.getElementById("approve-exit-payout-ref")?.value?.trim() || "";

  if (!confirm("This will zero the member's accounts and set status to EXITED. Proceed?")) {
    return;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/admin/exits/${activeApproveExitId}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refund_payment_ref: refCode })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to approve exit settlement.");

    alert(data.message || "Exit settlement successfully approved and finalized.");
    closeApproveExitModal();
    loadPendingExitsDesk();
  } catch (err) {
    alert("Error: " + err.message);
  }
}
window.confirmApproveExitSettlement = confirmApproveExitSettlement;

function openMemberExitModal() {
  if (!currentUser) return;
  recalculateExitEstimates();
  const modal = document.getElementById("modal-member-exit-request");
  if (modal) modal.classList.remove("hidden");
}
window.openMemberExitModal = openMemberExitModal;

function closeMemberExitModal() {
  const modal = document.getElementById("modal-member-exit-request");
  if (modal) modal.classList.add("hidden");
}
window.closeMemberExitModal = closeMemberExitModal;

function recalculateExitEstimates() {
  const exitType = document.getElementById("member-exit-type")?.value || "VOLUNTARY_WITHDRAWAL";
  const nokFields = document.getElementById("member-exit-nok-fields");
  if (nokFields) {
    if (exitType === "DEATH_ESTATE_SETTLEMENT") {
      nokFields.classList.remove("hidden");
    } else {
      nokFields.classList.add("hidden");
    }
  }

  const container = document.getElementById("member-exit-estimates");
  if (!container || !currentUser) return;

  const savings = parseFloat(currentUser.savings_balance || 0);
  const shares = parseFloat(currentUser.share_equity_paid || 0);
  const exitFee = exitType === "DEATH_ESTATE_SETTLEMENT" ? 0 : 5000;
  const bereavement = exitType === "DEATH_ESTATE_SETTLEMENT" ? 100000 : 0;
  const net = (savings + shares + bereavement) - exitFee;

  container.innerHTML = `
    <div class="flex justify-between border-b pb-1 text-slate-600">
      <span>Regular Savings Balance:</span>
      <strong>${formatNaira(savings)}</strong>
    </div>
    <div class="flex justify-between border-b pb-1 text-slate-600">
      <span>Paid-Up Share Equity:</span>
      <strong>${formatNaira(shares)}</strong>
    </div>
    ${bereavement > 0 ? `
      <div class="flex justify-between border-b pb-1 text-purple-700">
        <span>Bereavement Welfare Grant:</span>
        <strong>+${formatNaira(bereavement)}</strong>
      </div>
    ` : ''}
    <div class="flex justify-between border-b pb-1 text-rose-600">
      <span>Administrative Exit Fee:</span>
      <span>-${formatNaira(exitFee)}</span>
    </div>
    <div class="flex justify-between pt-1">
      <span class="font-bold text-slate-900 text-sm">Estimated Net Refund:</span>
      <strong class="font-mono text-emerald-700 text-sm">${formatNaira(net)}</strong>
    </div>
    <div class="text-[10px] text-slate-400 pt-1">
      *Welfare contributions are non-refundable mutual aid (Article 23.4). All active debt and peer guarantees must be cleared.
    </div>
  `;
}
window.recalculateExitEstimates = recalculateExitEstimates;

async function submitExitRequestForm() {
  if (!currentUser) return;
  const exitType = document.getElementById("member-exit-type")?.value || "VOLUNTARY_WITHDRAWAL";
  const reason = document.getElementById("member-exit-reason")?.value?.trim() || "";

  if (!reason) {
    alert("Please provide a reason for the membership withdrawal or exit notice.");
    return;
  }

  let nok = null;
  if (exitType === "DEATH_ESTATE_SETTLEMENT") {
    nok = {
      name: document.getElementById("member-exit-nok-name")?.value?.trim(),
      phone: document.getElementById("member-exit-nok-phone")?.value?.trim(),
      relationship: document.getElementById("member-exit-nok-rel")?.value?.trim()
    };
  }

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/exit-request`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        exit_type: exitType,
        reason: reason,
        nok_claimant: nok
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to submit exit notice.");

    alert(data.message || "Exit request lodged successfully. The Secretariat has received your file.");
    closeMemberExitModal();
  } catch (err) {
    alert("Error: " + err.message);
  }
}
window.submitExitRequestForm = submitExitRequestForm;


// --- 3. BULK COOPERATOR CSV IMPORT & DIRECTORY EXPORT ---
async function downloadMembersDirectoryCsv() {
  const token = localStorage.getItem("wmc_token") || (currentUser ? currentUser.token : "");
  if (!token) {
    alert("Authentication required. Please sign in as General Secretary or President.");
    return;
  }
  try {
    const res = await fetch(`${API_BASE_URL}/admin/members/export-csv`, {
      headers: { "Authorization": `Bearer ${token}` }
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Access denied. Only General Secretary or President can export directory.");
    }
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `Wealthbridge_Members_Directory_${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  } catch (e) {
    alert(e.message);
  }
}
window.downloadMembersDirectoryCsv = downloadMembersDirectoryCsv;

async function downloadMemberImportTemplate() {
  const token = localStorage.getItem("wmc_token") || (currentUser ? currentUser.token : "");
  if (!token) {
    alert("Authentication required. Please sign in as General Secretary or President.");
    return;
  }
  try {
    const res = await fetch(`${API_BASE_URL}/admin/members/template-csv`, {
      headers: { "Authorization": `Bearer ${token}` }
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Access denied. Only General Secretary or President can download template.");
    }
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "Wealthbridge_Member_Import_Template.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  } catch (e) {
    alert(e.message);
  }
}
window.downloadMemberImportTemplate = downloadMemberImportTemplate;

async function handleBulkMemberCsvUpload(event) {
  const file = event.target.files && event.target.files[0];
  if (!file) return;

  if (!confirm(`Import members from '${file.name}'?`)) {
    event.target.value = "";
    return;
  }

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch(`${API_BASE_URL}/admin/members/bulk-import`, {
      method: "POST",
      body: formData
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Bulk import failed.");

    alert(`Bulk Import Complete:\n• Successfully Imported: ${data.imported_count}\n• Skipped / Duplicate: ${data.skipped_count}`);
    event.target.value = "";
    if (typeof loadExecMembersRegistry === "function") loadExecMembersRegistry();
  } catch (err) {
    alert("Bulk Import Error: " + err.message);
    event.target.value = "";
  }
}
window.handleBulkMemberCsvUpload = handleBulkMemberCsvUpload;

// =============================================================================
// MODULE 4: DOUBLE-ENTRY GENERAL LEDGER & FINANCIAL CONTROL DESK
// =============================================================================

let cachedCoaAccounts = [];

function switchAccountingSubTab(subTabKey) {
  const subtabs = ["coa", "tb", "ie", "bs", "cf", "je", "admin-ledgers"];
  subtabs.forEach(st => {
    const el = document.getElementById(`subview-${st}`);
    const btn = document.getElementById(`btn-subtab-${st}`);
    if (el) {
      if (st === subTabKey) el.classList.remove("hidden");
      else el.classList.add("hidden");
    }
    if (btn) {
      if (st === subTabKey) {
        btn.className = "px-3 py-1.5 rounded-lg text-xs font-bold bg-wmcNavy-900 text-white transition flex items-center gap-1.5";
      } else {
        btn.className = "px-3 py-1.5 rounded-lg text-xs font-bold bg-slate-100 text-slate-600 hover:bg-slate-200 transition flex items-center gap-1.5";
      }
    }
  });

  if (subTabKey === "coa") loadChartOfAccounts();
  else if (subTabKey === "tb") loadTrialBalance();
  else if (subTabKey === "ie") loadIncomeExpenditure();
  else if (subTabKey === "bs") loadBalanceSheet();
  else if (subTabKey === "cf") loadCashFlowStatement();
  else if (subTabKey === "je") loadJournalEntriesDesk();
  else if (subTabKey === "admin-ledgers") loadAdministrativeLedgersDesk();
}
window.switchAccountingSubTab = switchAccountingSubTab;

async function loadAccountingDesk() {
  const todayStr = new Date().toISOString().split("T")[0];
  const yearStartStr = `${new Date().getFullYear()}-01-01`;

  const tbDate = document.getElementById("tb-date-input");
  if (tbDate && !tbDate.value) tbDate.value = todayStr;

  const bsDate = document.getElementById("bs-date-input");
  if (bsDate && !bsDate.value) bsDate.value = todayStr;

  const ieFrom = document.getElementById("ie-date-from");
  if (ieFrom && !ieFrom.value) ieFrom.value = yearStartStr;

  const ieTo = document.getElementById("ie-date-to");
  if (ieTo && !ieTo.value) ieTo.value = todayStr;

  loadChartOfAccounts();
  checkPendingManualJournalsBadge();
}
window.loadAccountingDesk = loadAccountingDesk;

async function loadChartOfAccounts() {
  const tbody = document.getElementById("coa-tbody");
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-slate-400">Loading Chart of Accounts...</td></tr>`;

  try {
    const res = await fetch(`${API_BASE_URL}/accounting/chart-of-accounts`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load Chart of Accounts.");

    cachedCoaAccounts = data.data || [];
    renderCoaRows(cachedCoaAccounts);
    populateLedgerFeeGlSelect(cachedCoaAccounts);
    loadLinkedLedgerFeeRules();
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-rose-500 font-semibold">Error: ${err.message}</td></tr>`;
  }
}

function populateLedgerFeeGlSelect(accounts) {
  const sel = document.getElementById("lfr-fee-gl");
  if (!sel || !accounts || accounts.length === 0) return;
  const incAccounts = accounts.filter(a => a.account_type === "INCOME" && a.is_active !== false);
  if (incAccounts.length > 0) {
    sel.innerHTML = incAccounts.map(a => `<option value="${a.account_code}">${a.account_code} - ${a.account_name}</option>`).join("");
  }
}

async function loadLinkedLedgerFeeRules() {
  const tbody = document.getElementById("ledger-fee-rules-tbody");
  if (!tbody) return;
  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/accounting/ledger-fee-rules`);
    if (!res.ok) return;
    const json = await res.json();
    const rules = json.data || [];
    if (rules.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="p-4 text-center text-slate-400">No linked fee rules configured yet.</td></tr>`;
      return;
    }
    tbody.innerHTML = rules.map(r => `
      <tr class="hover:bg-slate-50">
        <td class="p-2.5 font-bold text-slate-800">${r.rule_name}</td>
        <td class="p-2.5 font-mono text-[11px] text-indigo-700">${r.trigger_category}</td>
        <td class="p-2.5 font-mono text-[11px] text-slate-600">DR ${r.receivable_gl_code} → CR ${r.fee_gl_code}</td>
        <td class="p-2.5 text-right font-mono font-bold text-slate-900">${r.calc_mode === "PERCENTAGE" ? r.fee_value + "%" : "₦" + Number(r.fee_value).toLocaleString(undefined, {minimumFractionDigits:2})}</td>
        <td class="p-2.5 text-right">
          <button type="button" onclick="deleteLedgerFeeRule(${r.id})" class="px-2 py-1 rounded bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold text-[10px]">Remove</button>
        </td>
      </tr>
    `).join("");
  } catch (err) {
    console.warn("Could not load ledger fee rules:", err);
  }
}

async function handleCreateLedgerFeeRule(e) {
  e.preventDefault();
  const trigger = document.getElementById("lfr-trigger").value;
  const recMap = {
    "LOAN_DISBURSEMENT": "1030",
    "SAVINGS_WITHDRAWAL": "2010",
    "TARGET_SAVINGS_WITHDRAWAL": "2020",
    "WELFARE_WITHDRAWAL": "2030"
  };
  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/accounting/ledger-fee-rules`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        rule_name: document.getElementById("lfr-name").value,
        trigger_category: trigger,
        fee_gl_code: document.getElementById("lfr-fee-gl").value,
        receivable_gl_code: recMap[trigger] || "1030",
        calc_mode: document.getElementById("lfr-calc-mode").value,
        fee_value: parseFloat(document.getElementById("lfr-value").value || 0),
        collection_mode: "ADD_TO_RECEIVABLE"
      })
    });
    const json = await res.json();
    if (!res.ok) throw new Error(json.detail || "Failed to create rule");
    document.getElementById("lfr-name").value = "";
    document.getElementById("lfr-value").value = "";
    loadLinkedLedgerFeeRules();
  } catch (err) {
    alert("Error creating linked fee rule: " + err.message);
  }
}
window.handleCreateLedgerFeeRule = handleCreateLedgerFeeRule;

async function deleteLedgerFeeRule(ruleId) {
  if (!confirm("Remove this linked ledger fee rule?")) return;
  const res = await authenticatedFetch(`${API_BASE_URL}/accounting/ledger-fee-rules/${ruleId}`, { method: "DELETE" });
  if (res.ok) loadLinkedLedgerFeeRules();
}
window.deleteLedgerFeeRule = deleteLedgerFeeRule;

// =============================================================================
// LOAN PRODUCTS & PARAMETERS MANAGER (EXECUTIVE CREDIT DESK)
// =============================================================================
window.cachedAdminLoanProducts = [];

async function loadAdminLoanProducts() {
  const tbody = document.getElementById("loan-products-admin-tbody");
  if (!tbody) return;

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/loan-products`);
    const json = await res.json();
    if (!res.ok) throw new Error(json.detail || "Failed to load loan products");
    const products = Array.isArray(json) ? json : (json.data || []);
    window.cachedAdminLoanProducts = products;

    if (products.length === 0) {
      tbody.innerHTML = `<tr><td colspan="10" class="p-4 text-center text-slate-400">No loan products configured yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = products.map(p => {
      const statusBadge = p.is_active
        ? `<span class="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-bold text-[10px]">ACTIVE</span>`
        : `<span class="px-2 py-0.5 rounded-full bg-slate-200 text-slate-600 font-bold text-[10px]">INACTIVE</span>`;
      const multText = Number(p.max_multiplier_of_savings || 0) > 0 ? `${p.max_multiplier_of_savings}×` : "Fixed / 0×";
      const formFeeText = `₦${Number(p.form_fee ?? 1000).toLocaleString()}`;
      return `
        <tr class="hover:bg-slate-50 transition">
          <td class="p-3 font-mono font-bold text-indigo-700">${p.product_code}</td>
          <td class="p-3 font-semibold text-slate-800">
            ${p.product_name}
            ${p.description ? `<div class="text-[10px] text-slate-400 font-normal">${p.description}</div>` : ""}
          </td>
          <td class="p-3 text-center font-medium">${p.min_membership_months} mo</td>
          <td class="p-3 text-center font-bold">${multText}</td>
          <td class="p-3 text-center font-mono font-semibold">₦${Number(p.max_principal_ceiling || 0).toLocaleString()}</td>
          <td class="p-3 text-center font-bold text-amber-700">${Number(p.admin_cost_fee_percent || 0)}%</td>
          <td class="p-3 text-center font-mono font-semibold text-slate-700">${formFeeText}</td>
          <td class="p-3 text-center font-medium">${p.min_tenure_months}–${p.max_tenure_months} mo</td>
          <td class="p-3 text-center">${statusBadge}</td>
          <td class="p-3 text-right">
            <button type="button" onclick="openEditLoanProductModal(${p.id})" class="px-2.5 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-bold text-[11px] transition">
              Edit
            </button>
          </td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    console.error("loadAdminLoanProducts error:", err);
    tbody.innerHTML = `<tr><td colspan="10" class="p-4 text-center text-rose-500">Error loading loan products: ${err.message}</td></tr>`;
  }
}
window.loadAdminLoanProducts = loadAdminLoanProducts;

function openCreateLoanProductModal() {
  const modal = document.getElementById("modal-loan-product");
  if (!modal) return;
  document.getElementById("loan-product-modal-title").textContent = "Create New Loan Product";
  document.getElementById("lp-edit-id").value = "";
  document.getElementById("lp-product-name").value = "";
  document.getElementById("lp-product-code").value = "";
  document.getElementById("lp-min-membership").value = "0";
  document.getElementById("lp-max-multiplier").value = "2.0";
  document.getElementById("lp-max-ceiling").value = "1000000";
  document.getElementById("lp-profit-percent").value = "0.0";
  document.getElementById("lp-form-fee").value = "1000";
  document.getElementById("lp-min-tenure").value = "1";
  document.getElementById("lp-max-tenure").value = "12";
  document.getElementById("lp-description").value = "";
  document.getElementById("lp-is-active").checked = true;
  modal.classList.remove("hidden");
}
window.openCreateLoanProductModal = openCreateLoanProductModal;

function openEditLoanProductModal(productId) {
  const modal = document.getElementById("modal-loan-product");
  const p = (window.cachedAdminLoanProducts || []).find(item => Number(item.id) === Number(productId));
  if (!modal || !p) return;
  document.getElementById("loan-product-modal-title").textContent = `Edit Loan Product: ${p.product_name}`;
  document.getElementById("lp-edit-id").value = String(p.id);
  document.getElementById("lp-product-name").value = p.product_name || "";
  document.getElementById("lp-product-code").value = p.product_code || "";
  document.getElementById("lp-min-membership").value = String(p.min_membership_months ?? 0);
  document.getElementById("lp-max-multiplier").value = String(p.max_multiplier_of_savings ?? 0);
  document.getElementById("lp-max-ceiling").value = String(p.max_principal_ceiling ?? 0);
  document.getElementById("lp-profit-percent").value = String(p.admin_cost_fee_percent ?? 0);
  document.getElementById("lp-form-fee").value = String(p.form_fee ?? 1000);
  document.getElementById("lp-min-tenure").value = String(p.min_tenure_months ?? 1);
  document.getElementById("lp-max-tenure").value = String(p.max_tenure_months ?? 12);
  document.getElementById("lp-description").value = p.description || "";
  document.getElementById("lp-is-active").checked = Boolean(p.is_active);
  modal.classList.remove("hidden");
}
window.openEditLoanProductModal = openEditLoanProductModal;

function closeLoanProductModal() {
  const modal = document.getElementById("modal-loan-product");
  if (modal) modal.classList.add("hidden");
}
window.closeLoanProductModal = closeLoanProductModal;

async function handleLoanProductSubmit(e) {
  e.preventDefault();
  const editId = document.getElementById("lp-edit-id").value.trim();
  const minTenure = parseInt(document.getElementById("lp-min-tenure").value || "1", 10);
  const maxTenure = parseInt(document.getElementById("lp-max-tenure").value || "12", 10);
  if (minTenure > maxTenure) {
    alert("Min Tenure cannot exceed Max Tenure.");
    return;
  }

  const payload = {
    product_name: document.getElementById("lp-product-name").value.trim(),
    product_code: document.getElementById("lp-product-code").value.trim().toUpperCase(),
    min_membership_months: parseInt(document.getElementById("lp-min-membership").value || "0", 10),
    max_multiplier_of_savings: parseFloat(document.getElementById("lp-max-multiplier").value || "0"),
    max_principal_ceiling: parseFloat(document.getElementById("lp-max-ceiling").value || "0"),
    admin_cost_fee_percent: parseFloat(document.getElementById("lp-profit-percent").value || "0"),
    form_fee: parseFloat(document.getElementById("lp-form-fee").value || "0"),
    min_tenure_months: minTenure,
    max_tenure_months: maxTenure,
    description: document.getElementById("lp-description").value.trim(),
    is_active: document.getElementById("lp-is-active").checked
  };

  const url = editId
    ? `${API_BASE_URL}/admin/loan-products/${editId}`
    : `${API_BASE_URL}/admin/loan-products`;
  const method = editId ? "PUT" : "POST";

  try {
    const res = await authenticatedFetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const json = await res.json();
    if (!res.ok) throw new Error(json.detail || "Failed to save loan product");
    closeLoanProductModal();
    loadAdminLoanProducts();
    loadLoanProductsDropdown();
  } catch (err) {
    alert("Error saving loan product: " + err.message);
  }
}
window.handleLoanProductSubmit = handleLoanProductSubmit;
window.loadChartOfAccounts = loadChartOfAccounts;

function renderCoaRows(accounts) {
  const tbody = document.getElementById("coa-tbody");
  if (!tbody) return;

  if (!accounts || accounts.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-slate-400">No matching accounts found.</td></tr>`;
    return;
  }

  const typeBadges = {
    ASSET: "bg-blue-100 text-blue-800 border-blue-200",
    LIABILITY: "bg-purple-100 text-purple-800 border-purple-200",
    EQUITY: "bg-emerald-100 text-emerald-800 border-emerald-200",
    INCOME: "bg-amber-100 text-amber-900 border-amber-200",
    EXPENSE: "bg-rose-100 text-rose-800 border-rose-200"
  };

  tbody.innerHTML = accounts.map(a => `
    <tr class="hover:bg-slate-50 transition">
      <td class="p-3 font-mono font-bold text-slate-900">${a.account_code}</td>
      <td class="p-3">
        <span class="font-bold text-slate-900 block">${a.account_name}</span>
        <span class="text-[11px] text-slate-400 block">${a.description || ""}</span>
      </td>
      <td class="p-3">
        <span class="px-2 py-0.5 rounded text-[10px] font-extrabold uppercase border ${typeBadges[a.account_type] || 'bg-slate-100 text-slate-700'}">${a.account_type}</span>
      </td>
      <td class="p-3 text-right font-mono text-slate-600">${formatNaira(a.total_debit)}</td>
      <td class="p-3 text-right font-mono text-slate-600">${formatNaira(a.total_credit)}</td>
      <td class="p-3 text-right font-mono font-bold ${a.net_balance >= 0 ? 'text-slate-900' : 'text-rose-600'}">
        ${formatNaira(a.net_balance)}
      </td>
    </tr>
  `).join("");
}

function filterCoaTable() {
  const q = (document.getElementById("coa-search-input")?.value || "").toLowerCase().trim();
  const t = (document.getElementById("coa-type-filter")?.value || "").toUpperCase().trim();

  const filtered = cachedCoaAccounts.filter(a => {
    const matchQ = !q || a.account_code.toLowerCase().includes(q) || a.account_name.toLowerCase().includes(q) || (a.description || "").toLowerCase().includes(q);
    const matchT = !t || a.account_type === t;
    return matchQ && matchT;
  });

  renderCoaRows(filtered);
}
window.filterCoaTable = filterCoaTable;

async function loadTrialBalance() {
  const tbody = document.getElementById("tb-tbody");
  const asOf = document.getElementById("tb-date-input")?.value;
  if (!tbody) return;

  tbody.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-slate-400">Computing Trial Balance equilibrium...</td></tr>`;

  try {
    const url = asOf ? `${API_BASE_URL}/accounting/trial-balance?as_of_date=${asOf}` : `${API_BASE_URL}/accounting/trial-balance`;
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load Trial Balance.");

    const tb = data.data;
    document.getElementById("tb-grand-dr").textContent = formatNaira(tb.grand_total_debit);
    document.getElementById("tb-grand-cr").textContent = formatNaira(tb.grand_total_credit);

    const badge = document.getElementById("tb-balanced-badge");
    if (badge) {
      if (tb.is_balanced) {
        badge.className = "px-3 py-1 rounded-full text-xs font-extrabold bg-emerald-100 text-emerald-800 border border-emerald-300 flex items-center gap-1.5";
        badge.innerHTML = `<span>✓</span><span>General Ledger In Equilibrium (Debits == Credits)</span>`;
      } else {
        badge.className = "px-3 py-1 rounded-full text-xs font-extrabold bg-rose-100 text-rose-800 border border-rose-300 flex items-center gap-1.5";
        badge.innerHTML = `<span>⚠️</span><span>Unbalanced Ledger Variance: ${formatNaira(tb.variance)}</span>`;
      }
    }

    if (!tb.accounts || tb.accounts.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-slate-400">No active posted accounts.</td></tr>`;
      return;
    }

    tbody.innerHTML = tb.accounts.map(a => `
      <tr class="hover:bg-slate-50 transition">
        <td class="p-3 font-mono font-bold text-slate-900">${a.account_code}</td>
        <td class="p-3 font-bold text-slate-900">${a.account_name}</td>
        <td class="p-3 text-[11px] font-bold text-slate-500">${a.account_type}</td>
        <td class="p-3 text-right font-mono font-bold text-slate-800">${a.trial_debit > 0 ? formatNaira(a.trial_debit) : "-"}</td>
        <td class="p-3 text-right font-mono font-bold text-slate-800">${a.trial_credit > 0 ? formatNaira(a.trial_credit) : "-"}</td>
      </tr>
    `).join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-rose-500 font-semibold">Error: ${err.message}</td></tr>`;
  }
}
window.loadTrialBalance = loadTrialBalance;

async function loadIncomeExpenditure() {
  const dFrom = document.getElementById("ie-date-from")?.value;
  const dTo = document.getElementById("ie-date-to")?.value;

  try {
    let url = `${API_BASE_URL}/accounting/income-expenditure`;
    const params = [];
    if (dFrom) params.push(`date_from=${dFrom}`);
    if (dTo) params.push(`date_to=${dTo}`);
    if (params.length) url += `?${params.join("&")}`;

    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load Income Statement.");

    const ie = data.data;
    document.getElementById("ie-stat-income").textContent = formatNaira(ie.total_income);
    document.getElementById("ie-stat-expense").textContent = formatNaira(ie.total_expenditure);
    document.getElementById("ie-stat-surplus").textContent = formatNaira(ie.net_surplus);
    document.getElementById("ie-stat-reserve-note").textContent = `50% Reserve: ${formatNaira(ie.statutory_reserve_50pct)}`;

    const incList = document.getElementById("ie-income-list");
    if (incList) {
      if (!ie.income_items || ie.income_items.length === 0) {
        incList.innerHTML = `<span class="text-slate-400 italic">No revenue recorded in this period.</span>`;
      } else {
        incList.innerHTML = ie.income_items.map(item => `
          <div class="flex justify-between items-center py-1.5 border-b border-slate-100 last:border-0">
            <div>
              <span class="font-bold text-slate-800 block">${item.account_name}</span>
              <span class="text-[10px] text-slate-400 font-mono">${item.account_code}</span>
            </div>
            <span class="font-mono font-bold text-emerald-700">${formatNaira(item.amount)}</span>
          </div>
        `).join("");
      }
    }

    const expList = document.getElementById("ie-expense-list");
    if (expList) {
      if (!ie.expense_items || ie.expense_items.length === 0) {
        expList.innerHTML = `<span class="text-slate-400 italic">No expenses recorded in this period.</span>`;
      } else {
        expList.innerHTML = ie.expense_items.map(item => `
          <div class="flex justify-between items-center py-1.5 border-b border-slate-100 last:border-0">
            <div>
              <span class="font-bold text-slate-800 block">${item.account_name}</span>
              <span class="text-[10px] text-slate-400 font-mono">${item.account_code}</span>
            </div>
            <span class="font-mono font-bold text-rose-700">${formatNaira(item.amount)}</span>
          </div>
        `).join("");
      }
    }
  } catch (err) {
    alert("Error loading Income Statement: " + err.message);
  }
}
window.loadIncomeExpenditure = loadIncomeExpenditure;

async function loadBalanceSheet() {
  const asOf = document.getElementById("bs-date-input")?.value;
  try {
    const url = asOf ? `${API_BASE_URL}/accounting/balance-sheet?as_of_date=${asOf}` : `${API_BASE_URL}/accounting/balance-sheet`;
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load Balance Sheet.");

    const bs = data.data;
    document.getElementById("bs-total-assets").textContent = formatNaira(bs.total_assets);
    document.getElementById("bs-total-liab").textContent = formatNaira(bs.total_liabilities);
    document.getElementById("bs-total-equity").textContent = formatNaira(bs.total_equity);
    document.getElementById("bs-total-liab-eq").textContent = formatNaira(bs.total_liabilities_and_equity);

    const bBadge = document.getElementById("bs-balanced-badge");
    if (bBadge) {
      if (bs.is_balanced) {
        bBadge.className = "px-3 py-1 rounded-full text-xs font-extrabold bg-emerald-100 text-emerald-800 border border-emerald-300";
        bBadge.textContent = "Assets = Liabilities + Equity (Balanced)";
      } else {
        bBadge.className = "px-3 py-1 rounded-full text-xs font-extrabold bg-rose-100 text-rose-800 border border-rose-300";
        bBadge.textContent = `⚠️ Unbalanced Equation (Diff: ${formatNaira(bs.difference)})`;
      }
    }

    const aList = document.getElementById("bs-assets-list");
    if (aList) {
      aList.innerHTML = bs.assets.map(a => `
        <div class="flex justify-between items-center py-1 border-b border-slate-100 last:border-0">
          <div>
            <span class="font-bold text-slate-800 block">${a.account_name}</span>
            <span class="text-[10px] text-slate-400 font-mono">${a.account_code}</span>
          </div>
          <span class="font-mono font-bold text-slate-900">${formatNaira(a.balance)}</span>
        </div>
      `).join("");
    }

    const lList = document.getElementById("bs-liab-list");
    if (lList) {
      lList.innerHTML = bs.liabilities.map(l => `
        <div class="flex justify-between items-center py-1 border-b border-slate-100 last:border-0">
          <div>
            <span class="font-bold text-slate-800 block">${l.account_name}</span>
            <span class="text-[10px] text-slate-400 font-mono">${l.account_code}</span>
          </div>
          <span class="font-mono font-bold text-slate-900">${formatNaira(l.balance)}</span>
        </div>
      `).join("");
    }

    const eqList = document.getElementById("bs-equity-list");
    if (eqList) {
      eqList.innerHTML = bs.equity.map(e => `
        <div class="flex justify-between items-center py-1 border-b border-slate-100 last:border-0">
          <div>
            <span class="font-bold text-slate-800 block">${e.account_name}</span>
            <span class="text-[10px] text-slate-400 font-mono">${e.account_code}</span>
          </div>
          <span class="font-mono font-bold text-slate-900">${formatNaira(e.balance)}</span>
        </div>
      `).join("");
    }
  } catch (err) {
    alert("Error loading Balance Sheet: " + err.message);
  }
}
window.loadBalanceSheet = loadBalanceSheet;

async function loadCashFlowStatement() {
  const dFrom = document.getElementById("ie-date-from")?.value;
  const dTo = document.getElementById("ie-date-to")?.value;

  try {
    let url = `${API_BASE_URL}/accounting/cash-flow`;
    const params = [];
    if (dFrom) params.push(`date_from=${dFrom}`);
    if (dTo) params.push(`date_to=${dTo}`);
    if (params.length) url += `?${params.join("&")}`;

    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load Cash Flow Statement.");

    const cf = data.data;
    document.getElementById("cf-closing-cash").textContent = formatNaira(cf.closing_cash_balance);
    document.getElementById("cf-stat-op").textContent = formatNaira(cf.operating_net);
    document.getElementById("cf-stat-inv").textContent = formatNaira(cf.investing_net);
    document.getElementById("cf-stat-fin").textContent = formatNaira(cf.financing_net);

    const cont = document.getElementById("cf-activities-container");
    if (cont) {
      const allActs = [
        ...(cf.operating_activities || []),
        ...(cf.investing_activities || []),
        ...(cf.financing_activities || [])
      ];
      if (allActs.length === 0) {
        cont.innerHTML = `<span class="text-slate-400 italic">No cash flow movements recorded in period.</span>`;
      } else {
        cont.innerHTML = allActs.map(a => `
          <div class="flex justify-between items-center py-2 border-b border-slate-100">
            <div>
              <span class="font-bold text-slate-800 block">${a.activity}</span>
              <span class="text-[10px] text-slate-400">Cash In: ${formatNaira(a.cash_in)} &bull; Cash Out: ${formatNaira(a.cash_out)}</span>
            </div>
            <span class="font-mono font-bold ${a.net >= 0 ? 'text-emerald-700' : 'text-rose-700'}">
              ${a.net >= 0 ? '+' : ''}${formatNaira(a.net)}
            </span>
          </div>
        `).join("");
      }
    }
  } catch (err) {
    alert("Error loading Cash Flow Statement: " + err.message);
  }
}
window.loadCashFlowStatement = loadCashFlowStatement;

// --- MAKER-CHECKER MANUAL JOURNALS ---
function openManualJournalModal() {
  const modal = document.getElementById("modal-manual-journal");
  if (!modal) return;

  const dateInput = document.getElementById("mj-entry-date");
  if (dateInput) dateInput.value = new Date().toISOString().split("T")[0];

  const tbody = document.getElementById("mj-lines-tbody");
  if (tbody) {
    tbody.innerHTML = "";
    addManualJournalRow();
    addManualJournalRow();
  }
  recalculateManualJournalBalance();
  modal.classList.remove("hidden");
}
window.openManualJournalModal = openManualJournalModal;

function closeManualJournalModal() {
  const modal = document.getElementById("modal-manual-journal");
  if (modal) modal.classList.add("hidden");
}
window.closeManualJournalModal = closeManualJournalModal;

function addManualJournalRow() {
  const tbody = document.getElementById("mj-lines-tbody");
  if (!tbody) return;

  const tr = document.createElement("tr");
  tr.className = "hover:bg-slate-50 transition";

  const optionsHtml = (cachedCoaAccounts.length > 0 ? cachedCoaAccounts : [
    { account_code: "1010", account_name: "Polaris Bank Current Escrow Account" },
    { account_code: "2010", account_name: "Member Regular Savings Deposits" },
    { account_code: "3010", account_name: "Member Paid-Up Share Capital" },
    { account_code: "4060", account_name: "Sundry & Incidental Income" },
    { account_code: "5050", account_name: "Technology Infrastructure & SMS Alerting" }
  ]).map(a => `<option value="${a.account_code}">${a.account_code} - ${a.account_name}</option>`).join("");

  tr.innerHTML = `
    <td class="p-2">
      <select class="mj-acc-code w-full p-1.5 border border-slate-300 rounded-lg text-xs bg-white">
        ${optionsHtml}
      </select>
    </td>
    <td class="p-2">
      <select class="mj-line-type w-full p-1.5 border border-slate-300 rounded-lg text-xs bg-white font-bold" onchange="recalculateManualJournalBalance()">
        <option value="DEBIT">DEBIT</option>
        <option value="CREDIT">CREDIT</option>
      </select>
    </td>
    <td class="p-2">
      <input type="number" min="0.01" step="0.01" placeholder="0.00" class="mj-amount w-full p-1.5 border border-slate-300 rounded-lg text-xs font-mono" oninput="recalculateManualJournalBalance()">
    </td>
    <td class="p-2">
      <input type="text" placeholder="Line memo" class="mj-memo w-full p-1.5 border border-slate-300 rounded-lg text-xs">
    </td>
    <td class="p-2 text-center">
      <button type="button" onclick="removeManualJournalRow(this)" class="text-rose-500 hover:text-rose-700 font-bold text-sm">✕</button>
    </td>
  `;
  tbody.appendChild(tr);
  recalculateManualJournalBalance();
}
window.addManualJournalRow = addManualJournalRow;

function removeManualJournalRow(btn) {
  const tr = btn.closest("tr");
  if (tr) tr.remove();
  recalculateManualJournalBalance();
}
window.removeManualJournalRow = removeManualJournalRow;

function recalculateManualJournalBalance() {
  const rows = document.querySelectorAll("#mj-lines-tbody tr");
  let totalDr = 0;
  let totalCr = 0;

  rows.forEach(r => {
    const type = r.querySelector(".mj-line-type")?.value || "DEBIT";
    const amt = parseFloat(r.querySelector(".mj-amount")?.value) || 0;
    if (type === "DEBIT") totalDr += amt;
    else totalCr += amt;
  });

  const drEl = document.getElementById("mj-live-dr");
  if (drEl) drEl.textContent = formatNaira(totalDr);

  const crEl = document.getElementById("mj-live-cr");
  if (crEl) crEl.textContent = formatNaira(totalCr);

  const diff = Math.abs(totalDr - totalCr);
  const statusEl = document.getElementById("mj-live-balance-status");
  const submitBtn = document.getElementById("btn-submit-manual-journal");

  if (statusEl) {
    if (diff < 0.01 && totalDr > 0) {
      statusEl.className = "px-3 py-1 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800";
      statusEl.textContent = "✓ Balanced (NGN 0.00 Difference)";
      if (submitBtn) submitBtn.disabled = false;
    } else {
      statusEl.className = "px-3 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-800";
      statusEl.textContent = `⚠️ Difference: ${formatNaira(diff)}`;
      if (submitBtn) submitBtn.disabled = true;
    }
  }
}
window.recalculateManualJournalBalance = recalculateManualJournalBalance;

async function submitManualJournalForm(e) {
  if (e) e.preventDefault();

  const entryDate = document.getElementById("mj-entry-date")?.value;
  const narration = document.getElementById("mj-narration")?.value?.trim();
  const docUrl = document.getElementById("mj-doc-url")?.value?.trim() || null;

  const rows = document.querySelectorAll("#mj-lines-tbody tr");
  const lines = [];

  rows.forEach(r => {
    const code = r.querySelector(".mj-acc-code")?.value;
    const type = r.querySelector(".mj-line-type")?.value;
    const amt = parseFloat(r.querySelector(".mj-amount")?.value) || 0;
    const memo = r.querySelector(".mj-memo")?.value?.trim() || null;
    if (amt > 0) {
      lines.push({ account_code: code, line_type: type, amount: amt, memo: memo });
    }
  });

  if (lines.length < 2) {
    alert("Please provide at least 2 valid debit/credit line items.");
    return;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/accounting/journal-entries`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        entry_date: entryDate,
        narration: narration,
        supporting_doc_url: docUrl,
        lines: lines
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to submit journal entry.");

    alert(`Manual Journal Draft #${data.entry_number} submitted successfully!\nAwaiting Checker (President / Auditor) approval.`);
    closeManualJournalModal();
    loadJournalEntriesDesk();
  } catch (err) {
    alert("Submission Error: " + err.message);
  }
}
window.submitManualJournalForm = submitManualJournalForm;

async function loadJournalEntriesDesk() {
  loadPendingManualJournals();
  loadJournalEntries();
}
window.loadJournalEntriesDesk = loadJournalEntriesDesk;

async function checkPendingManualJournalsBadge() {
  try {
    const res = await fetch(`${API_BASE_URL}/accounting/journal-entries?status=DRAFT`);
    const data = await res.json();
    const count = (data.data || []).length;
    const badge = document.getElementById("badge-pending-je");
    if (badge) {
      if (count > 0) {
        badge.textContent = count;
        badge.classList.remove("hidden");
      } else {
        badge.classList.add("hidden");
      }
    }
  } catch (e) {
    // quiet catch
  }
}

async function loadPendingManualJournals() {
  const tbody = document.getElementById("je-pending-tbody");
  if (!tbody) return;

  try {
    const res = await fetch(`${API_BASE_URL}/accounting/journal-entries?status=DRAFT`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load pending journals.");

    const entries = data.data || [];
    checkPendingManualJournalsBadge();

    if (entries.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-slate-400">No pending manual journal entries awaiting checker sign-off.</td></tr>`;
      return;
    }

    tbody.innerHTML = entries.map(e => `
      <tr class="hover:bg-amber-50/50 transition">
        <td class="p-3 font-mono font-bold text-slate-900">${e.entry_number}</td>
        <td class="p-3 text-slate-600">${e.entry_date}</td>
        <td class="p-3">
          <span class="font-bold text-slate-900 block">${e.narration}</span>
          <span class="text-[10px] text-slate-400">Drafted by: ${e.creator_name || 'Finance Officer'}</span>
        </td>
        <td class="p-3 text-right font-mono font-bold text-blue-700">${formatNaira(e.total_debit)}</td>
        <td class="p-3 text-right font-mono font-bold text-purple-700">${formatNaira(e.total_credit)}</td>
        <td class="p-3 text-center font-bold text-slate-500">${(e.lines || []).length}</td>
        <td class="p-3 text-right">
          <div class="flex items-center justify-end gap-1.5">
            <button type="button" onclick="reviewManualJournalEntry(${e.id}, 'APPROVE')" class="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[11px] shadow-sm">
              Approve
            </button>
            <button type="button" onclick="reviewManualJournalEntry(${e.id}, 'REJECT')" class="px-2.5 py-1 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-bold text-[11px] shadow-sm">
              Reject
            </button>
          </div>
        </td>
      </tr>
    `).join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-rose-500">Error: ${err.message}</td></tr>`;
  }
}

async function loadJournalEntries() {
  const tbody = document.getElementById("je-history-tbody");
  const stFilter = document.getElementById("je-history-status")?.value || "";
  if (!tbody) return;

  try {
    const url = stFilter ? `${API_BASE_URL}/accounting/journal-entries?status=${stFilter}` : `${API_BASE_URL}/accounting/journal-entries`;
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load journal stream.");

    const entries = data.data || [];
    if (entries.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-slate-400">No journal entries recorded.</td></tr>`;
      return;
    }

    tbody.innerHTML = entries.map(e => `
      <tr class="hover:bg-slate-50 transition">
        <td class="p-3 font-mono font-bold text-slate-900">${e.entry_number}</td>
        <td class="p-3 text-slate-600">${e.entry_date}</td>
        <td class="p-3">
          <span class="px-1.5 py-0.5 rounded text-[10px] font-extrabold uppercase bg-slate-100 text-slate-700 block w-max">${e.source_module.replace(/_/g, ' ')}</span>
          <span class="text-[10px] text-slate-400 font-mono">${e.source_reference || '-'}</span>
        </td>
        <td class="p-3 text-slate-800 font-medium max-w-xs truncate">${e.narration}</td>
        <td class="p-3 text-right font-mono text-slate-700 font-bold">${formatNaira(e.total_debit)}</td>
        <td class="p-3 text-right font-mono text-slate-700 font-bold">${formatNaira(e.total_credit)}</td>
        <td class="p-3">
          <span class="px-2 py-0.5 rounded text-[10px] font-extrabold uppercase ${e.status === 'CONFIRMED' ? 'bg-emerald-100 text-emerald-800 border border-emerald-300' : e.status === 'POSTED' ? 'bg-blue-100 text-blue-800' : e.status === 'DRAFT' ? 'bg-amber-100 text-amber-800' : 'bg-rose-100 text-rose-800'}">
            ${e.status === 'CONFIRMED' ? '🛡️ CONFIRMED' : e.status}
          </span>
        </td>
      </tr>
    `).join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-rose-500">Error: ${err.message}</td></tr>`;
  }
}
window.loadJournalEntries = loadJournalEntries;

async function reviewManualJournalEntry(entryId, action) {
  let reason = null;
  if (action === "REJECT") {
    reason = prompt("Please provide a factual rejection reason for the audit log:");
    if (!reason) return;
  } else {
    if (!confirm(`Are you sure you want to approve and post Journal Entry #${entryId} to the General Ledger?`)) return;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/accounting/journal-entries/${entryId}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: action, rejection_reason: reason })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Review action failed.");

    alert(data.message || `Journal entry ${action === 'APPROVE' ? 'posted' : 'rejected'} successfully.`);
    loadJournalEntriesDesk();
  } catch (err) {
    alert("Review Error: " + err.message);
  }
}
window.reviewManualJournalEntry = reviewManualJournalEntry;

async function syncGeneralLedger() {
  if (!confirm("Reconcile and sync any unposted historical transactions into the double-entry General Ledger?")) return;
  try {
    const res = await fetch(`${API_BASE_URL}/accounting/sync-transactions`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Sync failed.");

    alert(`Reconciliation Complete: Synced ${data.synced_transactions_count || 0} transaction(s) to General Ledger.`);
    loadAccountingDesk();
  } catch (err) {
    alert("Reconciliation Error: " + err.message);
  }
}
window.syncGeneralLedger = syncGeneralLedger;


// =============================================================================
// MODULE 5: ANNUAL SURPLUS & DIVIDEND DISTRIBUTION ENGINE
// =============================================================================

let currentDividendSimulation = null;

async function loadDividendsDesk() {
  try {
    const res = await fetch(`${API_BASE_URL}/accounting/income-expenditure`);
    const data = await res.json();
    if (res.ok && data.data) {
      const surplusInput = document.getElementById("div-param-surplus");
      if (surplusInput && !surplusInput.value && data.data.net_surplus > 0) {
        surplusInput.placeholder = `Live GL Net Surplus: ₦${data.data.net_surplus.toLocaleString()}`;
      }
    }
  } catch (e) {
    // quiet catch
  }
  loadDividendPeriods();
}
window.loadDividendsDesk = loadDividendsDesk;

async function triggerDividendSimulation() {
  const fyStart = document.getElementById("div-param-fy-start")?.value;
  const fyEnd = document.getElementById("div-param-fy-end")?.value;
  const periodName = document.getElementById("div-param-name")?.value || "Annual Surplus Distribution";
  const surplusVal = document.getElementById("div-param-surplus")?.value;
  const reservePct = parseFloat(document.getElementById("div-param-reserve-pct")?.value) || 50.00;
  const wShare = parseFloat(document.getElementById("div-param-weight-share")?.value) || 60.00;
  const wSavings = parseFloat(document.getElementById("div-param-weight-savings")?.value) || 40.00;
  const wPatronage = parseFloat(document.getElementById("div-param-weight-patronage")?.value) || 0.00;
  const minShares = parseInt(document.getElementById("div-param-min-shares")?.value) || 5;
  const minMonths = parseInt(document.getElementById("div-param-min-months")?.value) || 0;
  const disqArrears = document.getElementById("div-param-disqualify-arrears")?.checked ?? true;

  const payload = {
    period_name: periodName,
    financial_year_start: fyStart,
    financial_year_end: fyEnd,
    net_surplus: surplusVal ? parseFloat(surplusVal) : null,
    statutory_reserve_pct: reservePct,
    weight_share_pct: wShare,
    weight_savings_pct: wSavings,
    weight_patronage_pct: wPatronage,
    min_shares: minShares,
    min_months: minMonths,
    disqualify_arrears: disqArrears
  };

  try {
    const res = await fetch(`${API_BASE_URL}/dividends/simulate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Simulation calculation failed.");

    currentDividendSimulation = data.data;
    renderDividendSimulation(currentDividendSimulation);
  } catch (err) {
    alert("Simulation Error: " + err.message);
  }
}
window.triggerDividendSimulation = triggerDividendSimulation;

function renderDividendSimulation(sim) {
  const card = document.getElementById("div-sim-results-card");
  if (!card) return;

  card.classList.remove("hidden");
  document.getElementById("div-sim-title").textContent = sim.period_name;
  document.getElementById("div-stat-surplus").textContent = formatNaira(sim.net_surplus_amount);
  document.getElementById("div-stat-reserve").textContent = formatNaira(sim.statutory_reserve_amount);
  document.getElementById("div-stat-pool").textContent = formatNaira(sim.distributable_pool_amount);
  document.getElementById("div-stat-qualified").textContent = sim.summary.total_qualified_members;
  document.getElementById("div-stat-disqualified").textContent = sim.summary.total_disqualified_members;
  document.getElementById("div-stat-allocated").textContent = formatNaira(sim.summary.total_allocated_pool);

  renderDividendAllocationsTable(sim.allocations || []);
}

function renderDividendAllocationsTable(allocations) {
  const tbody = document.getElementById("div-allocations-tbody");
  if (!tbody) return;

  if (!allocations || allocations.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" class="p-6 text-center text-slate-400">No member allocations generated.</td></tr>`;
    return;
  }

  tbody.innerHTML = allocations.map(a => `
    <tr class="hover:bg-slate-50 transition">
      <td class="p-3">
        <span class="font-bold text-slate-900 block">${a.full_name}</span>
        <span class="text-[10px] text-slate-400 font-mono">${a.member_code}</span>
      </td>
      <td class="p-3 text-right font-mono font-bold text-slate-800">${a.shares_held}</td>
      <td class="p-3 text-right font-mono text-slate-700">${formatNaira(a.savings_balance)}</td>
      <td class="p-3">
        <span class="px-2 py-0.5 rounded text-[10px] font-extrabold uppercase ${a.is_qualified ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}">
          ${a.is_qualified ? 'QUALIFIED' : 'DISQUALIFIED'}
        </span>
        ${!a.is_qualified ? `<span class="text-[10px] text-rose-500 block mt-0.5">${a.disqualification_reason || ''}</span>` : ''}
      </td>
      <td class="p-3 text-right font-mono text-slate-700">${formatNaira(a.dividend_from_shares)}</td>
      <td class="p-3 text-right font-mono text-slate-700">${formatNaira(a.dividend_from_savings)}</td>
      <td class="p-3 text-right font-mono font-bold text-emerald-700">${formatNaira(a.total_dividend_payable)}</td>
      <td class="p-3 text-slate-600 text-[11px] font-semibold">
        ${a.payout_preference === 'SAVINGS_CREDIT' ? '🏦 Savings Credit' : '💳 Bank Transfer'}
      </td>
    </tr>
  `).join("");
}

function filterDividendTable() {
  if (!currentDividendSimulation) return;
  const q = (document.getElementById("div-table-search")?.value || "").toLowerCase().trim();
  const f = document.getElementById("div-table-filter")?.value;

  const filtered = (currentDividendSimulation.allocations || []).filter(a => {
    const matchQ = !q || a.member_code.toLowerCase().includes(q) || a.full_name.toLowerCase().includes(q);
    const matchF = !f || (f === "QUALIFIED" && a.is_qualified) || (f === "DISQUALIFIED" && !a.is_qualified);
    return matchQ && matchF;
  });

  renderDividendAllocationsTable(filtered);
}
window.filterDividendTable = filterDividendTable;

async function saveDividendSimulationDraft() {
  if (!currentDividendSimulation) {
    alert("Please run a simulation calculation first.");
    return;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/dividends/save-simulation`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ simulation_data: currentDividendSimulation })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to save dividend period.");

    alert(data.message || `Saved dividend distribution run as Period #${data.period_id} (AUDIT_REVIEW).`);
    loadDividendPeriods();
  } catch (err) {
    alert("Save Error: " + err.message);
  }
}
window.saveDividendSimulationDraft = saveDividendSimulationDraft;

async function approveAndPostLiveSimulation() {
  if (!currentDividendSimulation) {
    alert("Please run a simulation calculation first.");
    return;
  }

  if (!confirm(`PRESIDENTIAL SIGN-OFF:\n\nApprove and execute this distribution?\n• Total Net Surplus: ${formatNaira(currentDividendSimulation.net_surplus_amount)}\n• 50% Reserve: ${formatNaira(currentDividendSimulation.statutory_reserve_amount)}\n• Total Allocated to Members: ${formatNaira(currentDividendSimulation.summary.total_allocated_pool)}\n\nMember savings will be credited and ledger entries posted.`)) {
    return;
  }

  try {
    const saveRes = await fetch(`${API_BASE_URL}/dividends/save-simulation`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ simulation_data: currentDividendSimulation })
    });
    const saveData = await saveRes.json();
    if (!saveRes.ok) throw new Error(saveData.detail || "Failed to persist dividend simulation.");

    const periodId = saveData.period_id;

    const postRes = await fetch(`${API_BASE_URL}/dividends/periods/${periodId}/approve`, {
      method: "POST"
    });
    const postData = await postRes.json();
    if (!postRes.ok) throw new Error(postData.detail || "Presidential sign-off execution failed.");

    alert(`🎉 Sign-off complete!\n\n${postData.message}\n• Savings Credited: ${formatNaira(postData.total_savings_credited)}\n• Bank Payments: ${formatNaira(postData.total_bank_disbursed)}\n• Reserve Retained: ${formatNaira(postData.statutory_reserve_retained)}`);
    loadDividendPeriods();
    loadAccountingDesk();
  } catch (err) {
    alert("Execution Error: " + err.message);
  }
}
window.approveAndPostLiveSimulation = approveAndPostLiveSimulation;

async function loadDividendPeriods() {
  const tbody = document.getElementById("div-periods-tbody");
  if (!tbody) return;

  try {
    const res = await fetch(`${API_BASE_URL}/dividends/periods`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load dividend periods.");

    const periods = data.data || [];
    if (periods.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="p-6 text-center text-slate-400">No annual dividend distribution periods created yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = periods.map(p => `
      <tr class="hover:bg-slate-50 transition">
        <td class="p-3">
          <span class="font-bold text-slate-900 block">${p.period_name}</span>
          <span class="text-[10px] text-slate-400 font-mono">Period #${p.id}</span>
        </td>
        <td class="p-3 text-slate-600 font-mono text-[11px]">${p.financial_year_start} to ${p.financial_year_end}</td>
        <td class="p-3 text-right font-mono font-bold text-slate-900">${formatNaira(p.net_surplus_amount)}</td>
        <td class="p-3 text-right font-mono text-amber-700">${formatNaira(p.statutory_reserve_amount)}</td>
        <td class="p-3 text-right font-mono text-emerald-700 font-bold">${formatNaira(p.distributable_pool_amount)}</td>
        <td class="p-3 text-center">
          <span class="font-bold text-emerald-700">${p.total_qualified_members}</span> / <span class="text-slate-400">${p.total_qualified_members + p.total_disqualified_members}</span>
        </td>
        <td class="p-3">
          <span class="px-2 py-0.5 rounded text-[10px] font-extrabold uppercase ${p.status === 'APPROVED_POSTED' ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}">
            ${p.status}
          </span>
        </td>
        <td class="p-3 text-right">
          <div class="flex items-center justify-end gap-1.5">
            <button type="button" onclick="viewDividendPeriodDetails(${p.id})" class="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-[11px]">
              View Audit File
            </button>
            ${p.status === 'AUDIT_REVIEW' ? `
              <button type="button" onclick="approveExistingDividendPeriod(${p.id})" class="px-2.5 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-black text-[11px] shadow-sm">
                Sign &amp; Post
              </button>
            ` : ''}
          </div>
        </td>
      </tr>
    `).join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="8" class="p-6 text-center text-rose-500">Error: ${err.message}</td></tr>`;
  }
}
window.loadDividendPeriods = loadDividendPeriods;

async function viewDividendPeriodDetails(periodId) {
  try {
    const res = await fetch(`${API_BASE_URL}/dividends/periods/${periodId}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load period details.");

    const p = data.data;
    document.getElementById("modal-div-title").textContent = p.period_name;
    document.getElementById("modal-div-subtitle").textContent = `Financial Year: ${p.financial_year_start} to ${p.financial_year_end}`;
    document.getElementById("modal-div-surplus").textContent = formatNaira(p.net_surplus_amount);
    document.getElementById("modal-div-reserve").textContent = formatNaira(p.statutory_reserve_amount);
    document.getElementById("modal-div-pool").textContent = formatNaira(p.distributable_pool_amount);
    document.getElementById("modal-div-status").textContent = p.status;

    const tbody = document.getElementById("modal-div-allocations-tbody");
    if (tbody) {
      tbody.innerHTML = (p.allocations || []).map(a => `
        <tr class="hover:bg-slate-50 transition">
          <td class="p-2.5">
            <span class="font-bold text-slate-900 block">${a.full_name}</span>
            <span class="text-[10px] text-slate-400 font-mono">${a.member_code}</span>
          </td>
          <td class="p-2.5 text-right font-mono">${a.shares_held}</td>
          <td class="p-2.5 text-right font-mono">${formatNaira(a.savings_balance)}</td>
          <td class="p-2.5">
            <span class="px-2 py-0.5 rounded text-[10px] font-bold ${a.is_qualified ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}">
              ${a.is_qualified ? 'QUALIFIED' : 'DISQUALIFIED'}
            </span>
          </td>
          <td class="p-2.5 text-right font-mono">${formatNaira(a.dividend_from_shares)}</td>
          <td class="p-2.5 text-right font-mono">${formatNaira(a.dividend_from_savings)}</td>
          <td class="p-2.5 text-right font-mono font-bold text-emerald-700">${formatNaira(a.total_dividend_payable)}</td>
          <td class="p-2.5 text-[10px] font-bold text-slate-600">${a.payout_status}</td>
        </tr>
      `).join("");
    }

    const modal = document.getElementById("modal-dividend-period-details");
    if (modal) modal.classList.remove("hidden");
  } catch (err) {
    alert("Audit File Error: " + err.message);
  }
}
window.viewDividendPeriodDetails = viewDividendPeriodDetails;

function closeDividendPeriodModal() {
  const modal = document.getElementById("modal-dividend-period-details");
  if (modal) modal.classList.add("hidden");
}
window.closeDividendPeriodModal = closeDividendPeriodModal;

async function approveExistingDividendPeriod(periodId) {
  if (!confirm(`Are you sure you want to approve & post Dividend Period #${periodId}?\nThis will credit member regular savings accounts and write double-entry General Ledger postings.`)) return;

  try {
    const res = await fetch(`${API_BASE_URL}/dividends/periods/${periodId}/approve`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Approval failed.");

    alert(data.message || "Dividend period approved and posted successfully.");
    loadDividendPeriods();
    loadAccountingDesk();
  } catch (err) {
    alert("Sign-Off Error: " + err.message);
  }
}
window.approveExistingDividendPeriod = approveExistingDividendPeriod;


// --- MEMBER PROFILE: DIVIDEND PREFERENCE & STATEMENT ---
async function loadMemberDividendSection() {
  if (!currentUser || !currentUser.id) return;

  try {
    const resPref = await fetch(`${API_BASE_URL}/members/${currentUser.id}/dividend-preference`);
    const dataPref = await resPref.json();
    if (resPref.ok && dataPref.data) {
      const pref = dataPref.data.dividend_payout_preference || "SAVINGS_CREDIT";
      const radSavings = document.getElementById("pref-savings-credit");
      const radBank = document.getElementById("pref-bank-transfer");
      if (pref === "BANK_TRANSFER" && radBank) radBank.checked = true;
      else if (radSavings) radSavings.checked = true;
    }

    const tbody = document.getElementById("member-dividend-history-tbody");
    if (!tbody) return;

    const resHist = await fetch(`${API_BASE_URL}/members/${currentUser.id}/dividend-history`);
    const dataHist = await resHist.json();
    const records = dataHist.data || [];

    if (records.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-slate-400">No annual dividend statements recorded for your membership yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = records.map(r => `
      <tr class="hover:bg-slate-50 transition">
        <td class="p-2.5 font-bold text-slate-900">${r.period_name}</td>
        <td class="p-2.5 text-slate-600 font-mono">${formatNaira(r.dividend_from_shares)}</td>
        <td class="p-2.5 text-slate-600 font-mono">${formatNaira(r.dividend_from_savings)}</td>
        <td class="p-2.5 text-emerald-700 font-mono font-bold">${formatNaira(r.total_dividend_payable)}</td>
        <td class="p-2.5">
          <span class="font-bold text-slate-700 block">${r.payout_preference === 'SAVINGS_CREDIT' ? '🏦 Savings Credit' : '💳 Bank Transfer'}</span>
          <span class="text-[10px] text-slate-400 font-mono">${r.payout_reference || '-'}</span>
        </td>
        <td class="p-2.5">
          <span class="px-2 py-0.5 rounded text-[10px] font-extrabold uppercase ${r.payout_status === 'CREDITED_TO_SAVINGS' ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-700'}">
            ${r.payout_status.replace(/_/g, ' ')}
          </span>
        </td>
      </tr>
    `).join("");
  } catch (err) {
    console.warn("Could not load member dividend section:", err);
  }
}
window.loadMemberDividendSection = loadMemberDividendSection;

async function saveMemberDividendPreference() {
  if (!currentUser || !currentUser.id) return;

  const radBank = document.getElementById("pref-bank-transfer");
  const selectedPref = radBank && radBank.checked ? "BANK_TRANSFER" : "SAVINGS_CREDIT";

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/dividend-preference`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ payout_preference: selectedPref })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to update preference.");

    alert(`✅ Annual Dividend Preference Saved!\nSelected Payout Mode: ${selectedPref === 'SAVINGS_CREDIT' ? 'Auto-Credit to Regular Savings' : 'Direct Electronic Bank Transfer'}`);
  } catch (err) {
    alert("Preference Error: " + err.message);
  }
}
window.saveMemberDividendPreference = saveMemberDividendPreference;

// =========================================================================
// STATUTORY NOTICES & LOGIN PROMPTS ENGINE
// =========================================================================

function renderLoginPrompts(prompts) {
  if (!prompts || prompts.length === 0) return;

  const container = document.getElementById("login-prompts-container");
  const modal = document.getElementById("modal-login-prompts");
  if (!container || !modal) return;

  container.innerHTML = prompts.map(p => {
    let borderClass = "border-amber-300 bg-amber-50 text-amber-950";
    let badgeClass = "bg-amber-600 text-white";
    let icon = "⚠️";

    if (p.severity === "CRITICAL") {
      borderClass = "border-orange-300 bg-orange-50 text-orange-950";
      badgeClass = "bg-orange-600 text-white";
      icon = "🚨";
    } else if (p.severity === "DANGER") {
      borderClass = "border-red-300 bg-red-50 text-red-950";
      badgeClass = "bg-red-600 text-white";
      icon = "⛔";
    } else if (p.severity === "INFO") {
      borderClass = "border-blue-300 bg-blue-50 text-blue-950";
      badgeClass = "bg-blue-600 text-white";
      icon = "ℹ️";
    }

    let actionBtn = "";
    if (p.type === "LOAN_FORECLOSURE_ACTION_REQUIRED" && p.loan_id) {
      actionBtn = `
        <button type="button" onclick="openForeclosureModal(${p.loan_id}, '${p.title}', '${p.borrower_name}', ${p.outstanding_balance}, 0, 0); closeLoginPromptsModal();" class="mt-2.5 px-3 py-1.5 rounded-lg bg-red-600 hover:bg-red-700 text-white font-bold text-xs shadow transition">
          ⚖️ Open Foreclosure Offset Desk
        </button>
      `;
    } else if (p.action_url) {
      actionBtn = `
        <a href="${p.action_url}" onclick="closeLoginPromptsModal()" class="inline-block mt-2.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-bold text-xs shadow transition">
          ${p.action_label || 'View Details'} →
        </a>
      `;
    }

    return `
      <div class="p-4 rounded-2xl border ${borderClass} space-y-1.5 text-xs shadow-sm">
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-1.5 font-bold">
            <span>${icon}</span>
            <span>${p.title}</span>
          </div>
          <span class="px-2 py-0.5 rounded text-[10px] font-extrabold uppercase ${badgeClass}">${p.severity}</span>
        </div>
        <p class="leading-relaxed text-slate-700">${p.message}</p>
        ${actionBtn}
      </div>
    `;
  }).join("");

  modal.classList.remove("hidden");
}
window.renderLoginPrompts = renderLoginPrompts;

function closeLoginPromptsModal() {
  const modal = document.getElementById("modal-login-prompts");
  if (modal) modal.classList.add("hidden");
}
window.closeLoginPromptsModal = closeLoginPromptsModal;

function openForeclosureModal(loanId, loanRef, borrowerName, outBal, borrowerSav, guarSav) {
  const idEl = document.getElementById("fcl-loan-id");
  if (!idEl) return;
  idEl.value = loanId;
  document.getElementById("fcl-loan-ref").textContent = loanRef || `Loan #${loanId}`;
  document.getElementById("fcl-borrower-name").textContent = borrowerName || "Borrower";
  document.getElementById("fcl-out-bal").textContent = "₦" + (parseFloat(outBal) || 0).toLocaleString(undefined, {minimumFractionDigits: 2});
  document.getElementById("fcl-borrower-sav").textContent = "₦" + (parseFloat(borrowerSav) || 0).toLocaleString(undefined, {minimumFractionDigits: 2});
  document.getElementById("fcl-guar-sav").textContent = "₦" + (parseFloat(guarSav) || 0).toLocaleString(undefined, {minimumFractionDigits: 2});
  
  document.getElementById("fcl-offset-borrower").value = Math.min(parseFloat(outBal) || 0, parseFloat(borrowerSav) || 0);
  document.getElementById("fcl-offset-guarantor").value = 0;
  recalcForeclosureTotal();

  const modal = document.getElementById("modal-foreclosure-offset");
  if (modal) modal.classList.remove("hidden");
}
window.openForeclosureModal = openForeclosureModal;

function closeForeclosureModal() {
  const modal = document.getElementById("modal-foreclosure-offset");
  if (modal) modal.classList.add("hidden");
}
window.closeForeclosureModal = closeForeclosureModal;

function recalcForeclosureTotal() {
  const bAmt = parseFloat(document.getElementById("fcl-offset-borrower").value) || 0;
  const gAmt = parseFloat(document.getElementById("fcl-offset-guarantor").value) || 0;
  const tot = bAmt + gAmt;
  document.getElementById("fcl-total-offset").textContent = "₦" + tot.toLocaleString(undefined, {minimumFractionDigits: 2});
}
window.recalcForeclosureTotal = recalcForeclosureTotal;

async function submitForeclosureOffset() {
  const loanId = document.getElementById("fcl-loan-id").value;
  const offsetBorrower = parseFloat(document.getElementById("fcl-offset-borrower").value) || 0;
  const offsetGuarantor = parseFloat(document.getElementById("fcl-offset-guarantor").value) || 0;
  const notes = document.getElementById("fcl-notes").value.trim();

  if ((offsetBorrower + offsetGuarantor) <= 0) {
    alert("Please enter a valid offset amount greater than ₦0.00.");
    return;
  }

  if (!confirm(`Are you sure you want to execute a foreclosure offset of ₦${(offsetBorrower + offsetGuarantor).toLocaleString()} against this loan? This action debits savings accounts and permanently updates the General Ledger.`)) {
    return;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/admin/loans/${loanId}/foreclosure-offset`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        offset_borrower_amount: offsetBorrower,
        offset_guarantor_amount: offsetGuarantor,
        officer_notes: notes
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Foreclosure offset failed.");

    alert(`✅ ${data.message}`);
    closeForeclosureModal();
    if (typeof loadExecutiveLoans === "function") loadExecutiveLoans();
    if (typeof loadExecutiveData === "function") loadExecutiveData();
  } catch (err) {
    alert("Foreclosure Error: " + err.message);
  }
}
window.submitForeclosureOffset = submitForeclosureOffset;






/* ============================================================================
   MODULE 4 & 6: DYNAMIC CHART OF ACCOUNTS & MEMBER ADMINISTRATIVE LEDGERS
   ============================================================================ */

// 1. CHART OF ACCOUNTS CUSTOM GL MODAL CONTROLLERS
function openCreateCoaAccountModal() {
  const modal = document.getElementById("modal-create-coa-account");
  if (!modal) return;
  const form = document.getElementById("form-create-coa-account");
  if (form) form.reset();
  const alertEl = document.getElementById("alert-create-coa");
  if (alertEl) {
    alertEl.classList.add("hidden");
    alertEl.textContent = "";
  }
  modal.classList.remove("hidden");
}
window.openCreateCoaAccountModal = openCreateCoaAccountModal;

function closeCreateCoaAccountModal() {
  const modal = document.getElementById("modal-create-coa-account");
  if (modal) modal.classList.add("hidden");
}
window.closeCreateCoaAccountModal = closeCreateCoaAccountModal;

async function handleCreateCoaAccount(event) {
  event.preventDefault();
  const code = (document.getElementById("new-coa-code")?.value || "").trim();
  const name = (document.getElementById("new-coa-name")?.value || "").trim();
  const type = document.getElementById("new-coa-type")?.value || "EXPENSE";
  const desc = (document.getElementById("new-coa-desc")?.value || "").trim();
  const alertEl = document.getElementById("alert-create-coa");
  const submitBtn = document.getElementById("btn-submit-coa-account");

  if (!code || !name) {
    if (alertEl) {
      alertEl.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-900 border border-red-200";
      alertEl.textContent = "Please fill in all required fields (Account Code and Title).";
      alertEl.classList.remove("hidden");
    }
    return;
  }

  try {
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "Saving GL Account...";
    }

    const officerId = (typeof currentUser !== "undefined" && currentUser && currentUser.id) ? currentUser.id : null;
    const res = await fetch(`${API_BASE_URL}/accounting/chart-of-accounts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        account_code: code,
        account_name: name,
        account_type: type,
        description: desc,
        officer_id: officerId
      })
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Failed to register custom GL account.");
    }

    if (alertEl) {
      alertEl.className = "p-3 rounded-xl text-xs font-semibold bg-emerald-50 text-emerald-900 border border-emerald-200";
      alertEl.textContent = `✅ Account [${code}] ${name} registered successfully.`;
      alertEl.classList.remove("hidden");
    }

    setTimeout(() => {
      closeCreateCoaAccountModal();
      if (typeof loadChartOfAccounts === "function") loadChartOfAccounts();
    }, 900);
  } catch (err) {
    if (alertEl) {
      alertEl.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-900 border border-red-200";
      alertEl.textContent = `⚠️ Error: ${err.message}`;
      alertEl.classList.remove("hidden");
    }
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Save GL Account";
    }
  }
}
window.handleCreateCoaAccount = handleCreateCoaAccount;


// 2. ADMINISTRATIVE LEDGERS DESK CONTROLLERS
async function loadAdministrativeLedgersDesk() {
  const tbody = document.getElementById("admin-ledgers-tbody");
  if (!tbody) return;

  tbody.innerHTML = `<tr><td colspan="8" class="p-6 text-center text-slate-400">Loading administrative ledgers registry...</td></tr>`;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/administrative-ledgers`);
    const result = await res.json();
    if (!res.ok) throw new Error(result.detail || "Failed to load administrative ledgers.");

    const ledgers = result.data || [];
    const summary = result.summary || {
      active_ledgers: ledgers.filter(l => l.status === "ACTIVE").length,
      total_billed: ledgers.reduce((sum, l) => sum + (parseFloat(l.total_billed) || 0), 0),
      total_collected: ledgers.reduce((sum, l) => sum + (parseFloat(l.total_collected) || 0), 0),
      total_outstanding: ledgers.reduce((sum, l) => sum + (parseFloat(l.total_outstanding) || 0), 0)
    };

    // Update summary metrics
    const metricActive = document.getElementById("adm-metric-active-count");
    if (metricActive) metricActive.textContent = summary.active_ledgers || 0;

    const metricBilled = document.getElementById("adm-metric-total-billed");
    if (metricBilled) metricBilled.textContent = formatNaira(summary.total_billed || 0);

    const metricCollected = document.getElementById("adm-metric-total-collected");
    if (metricCollected) metricCollected.textContent = formatNaira(summary.total_collected || 0);

    const metricArrears = document.getElementById("adm-metric-total-arrears");
    if (metricArrears) metricArrears.textContent = formatNaira(summary.total_outstanding || 0);

    const metricPct = document.getElementById("adm-metric-collection-pct");
    if (metricPct) {
      const b = summary.total_billed || 0;
      const c = summary.total_collected || 0;
      const pct = b > 0 ? ((c / b) * 100).toFixed(1) : "0.0";
      metricPct.textContent = `${pct}% recovered`;
    }

    if (ledgers.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="p-8 text-center text-slate-400">
        <div class="max-w-md mx-auto">
          <p class="font-bold text-slate-600 mb-1">No Administrative Levies Configured</p>
          <p class="text-xs text-slate-400 mb-3">Society administrative levies, building project funds, and special purpose levies will appear here.</p>
          <button onclick="openCreateAdminLedgerModal()" class="px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-600 text-slate-950 font-bold text-xs">
            + Create First Administrative Ledger
          </button>
        </div>
      </td></tr>`;
      return;
    }

    tbody.innerHTML = ledgers.map(l => {
      const isMonthly = l.levy_type === "RECURRING_MONTHLY";
      const cadenceBadge = isMonthly
        ? `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-100 text-blue-800 border border-blue-200">Monthly</span>`
        : `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-100 text-purple-800 border border-purple-200">One-Off</span>`;

      const statusBadge = l.status === "ACTIVE"
        ? `<span class="px-2 py-0.5 rounded text-[10px] font-extrabold bg-emerald-100 text-emerald-800 border border-emerald-200">ACTIVE</span>`
        : l.status === "PAUSED"
        ? `<span class="px-2 py-0.5 rounded text-[10px] font-extrabold bg-amber-100 text-amber-800 border border-amber-200">PAUSED</span>`
        : `<span class="px-2 py-0.5 rounded text-[10px] font-extrabold bg-slate-200 text-slate-700">CONCLUDED</span>`;

      const nextStatusAction = l.status === "ACTIVE"
        ? `<button onclick="toggleAdminLedgerStatus(${l.id}, 'PAUSED')" class="px-2 py-1 rounded bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 font-bold text-[10px] transition">⏸ Pause</button>`
        : l.status === "PAUSED"
        ? `<button onclick="toggleAdminLedgerStatus(${l.id}, 'ACTIVE')" class="px-2 py-1 rounded bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 font-bold text-[10px] transition">▶ Resume</button>`
        : `<span class="text-slate-400 text-[10px]">Closed</span>`;

      const safeTitle = (l.title || "").replace(/'/g, "\\'");

      return `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100">
          <td class="p-3 font-mono font-bold text-slate-900">${l.ledger_code}</td>
          <td class="p-3">
            <div class="font-bold text-slate-800">${l.title}</div>
            <div class="text-[10px] text-slate-400 truncate max-w-xs" title="${l.description || ''}">
              ${l.description || 'Linked GL: ' + l.linked_account_code}
            </div>
          </td>
          <td class="p-3">${cadenceBadge}</td>
          <td class="p-3 text-right font-mono font-bold text-slate-800">${formatNaira(l.billing_amount)}</td>
          <td class="p-3 text-right font-mono text-slate-600">
            ${l.target_amount > 0 ? formatNaira(l.target_amount) : '<span class="text-slate-400 text-[10px]">Ongoing</span>'}
          </td>
          <td class="p-3 text-right">
            <div class="font-mono font-bold text-emerald-700">${formatNaira(l.total_collected)}</div>
            <div class="text-[10px] text-slate-400 font-mono">of ${formatNaira(l.total_billed)} (${l.collection_pct || 0}%)</div>
          </td>
          <td class="p-3 text-center">${statusBadge}</td>
          <td class="p-3 text-right space-x-1 whitespace-nowrap">
            <button onclick="viewAdminLedgerMembers(${l.id}, '${safeTitle}')" class="px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-[10px] transition">
              👥 Members (${l.enrolled_members})
            </button>
            ${nextStatusAction}
          </td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="8" class="p-6 text-center text-rose-600">Failed to load administrative ledgers: ${err.message}</td></tr>`;
  }
}
window.loadAdministrativeLedgersDesk = loadAdministrativeLedgersDesk;


// 3. CREATE ADMINISTRATIVE LEDGER MODAL & HANDLER
function openCreateAdminLedgerModal() {
  const modal = document.getElementById("modal-create-admin-ledger");
  if (!modal) return;
  const form = document.getElementById("form-create-admin-ledger");
  if (form) form.reset();
  const alertEl = document.getElementById("alert-create-adm");
  if (alertEl) {
    alertEl.classList.add("hidden");
    alertEl.textContent = "";
  }

  // Populate GL codes if cachedCoaAccounts exists
  const glSelect = document.getElementById("new-adm-gl-code");
  if (glSelect && typeof cachedCoaAccounts !== "undefined" && Array.isArray(cachedCoaAccounts) && cachedCoaAccounts.length > 0) {
    const revenueAndLiab = cachedCoaAccounts.filter(a => ["INCOME", "LIABILITY", "EQUITY"].includes(a.account_type));
    if (revenueAndLiab.length > 0) {
      glSelect.innerHTML = revenueAndLiab.map(a => `<option value="${a.account_code}">${a.account_code} - ${a.account_name} (${a.account_type})</option>`).join("");
    }
  }

  modal.classList.remove("hidden");
}
window.openCreateAdminLedgerModal = openCreateAdminLedgerModal;

function closeCreateAdminLedgerModal() {
  const modal = document.getElementById("modal-create-admin-ledger");
  if (modal) modal.classList.add("hidden");
}
window.closeCreateAdminLedgerModal = closeCreateAdminLedgerModal;

async function handleCreateAdminLedger(event) {
  event.preventDefault();
  const code = (document.getElementById("new-adm-code")?.value || "").trim().toUpperCase();
  const title = (document.getElementById("new-adm-title")?.value || "").trim();
  const desc = (document.getElementById("new-adm-desc")?.value || "").trim();
  const type = document.getElementById("new-adm-type")?.value || "RECURRING_MONTHLY";
  const billing = parseFloat(document.getElementById("new-adm-billing")?.value || 0);
  const target = parseFloat(document.getElementById("new-adm-target")?.value || 0);
  const glCode = document.getElementById("new-adm-gl-code")?.value || "4060";
  const isMandatory = document.getElementById("new-adm-mandatory")?.checked ?? true;
  const alertEl = document.getElementById("alert-create-adm");
  const submitBtn = document.getElementById("btn-submit-admin-ledger");

  if (!code || !title || !billing || billing <= 0) {
    if (alertEl) {
      alertEl.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-900 border border-red-200";
      alertEl.textContent = "Please provide a valid code, title, and billing amount (> ₦0).";
      alertEl.classList.remove("hidden");
    }
    return;
  }

  try {
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "Creating Fund & Auto-Enrolling Members...";
    }

    const officerId = (typeof currentUser !== "undefined" && currentUser && currentUser.id) ? currentUser.id : null;
    const res = await fetch(`${API_BASE_URL}/admin/administrative-ledgers`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ledger_code: code,
        title: title,
        description: desc,
        levy_type: type,
        billing_amount: billing,
        target_amount: target,
        linked_account_code: glCode,
        is_mandatory: isMandatory,
        created_by: officerId
      })
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Failed to create administrative ledger.");
    }

    if (alertEl) {
      alertEl.className = "p-3 rounded-xl text-xs font-semibold bg-emerald-50 text-emerald-900 border border-emerald-200";
      alertEl.textContent = `✅ Fund [${code}] created! ${data.enrolled_count || 0} active members enrolled.`;
      alertEl.classList.remove("hidden");
    }

    setTimeout(() => {
      closeCreateAdminLedgerModal();
      loadAdministrativeLedgersDesk();
    }, 1000);
  } catch (err) {
    if (alertEl) {
      alertEl.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-900 border border-red-200";
      alertEl.textContent = `⚠️ Error: ${err.message}`;
      alertEl.classList.remove("hidden");
    }
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Create & Enroll Active Members";
    }
  }
}
window.handleCreateAdminLedger = handleCreateAdminLedger;


// 4. TOGGLE ADMINISTRATIVE LEDGER LIFECYCLE
async function toggleAdminLedgerStatus(ledgerId, newStatus) {
  const actionLabel = newStatus === "PAUSED" ? "pause" : "resume";
  if (!confirm(`Are you sure you want to ${actionLabel} this administrative levy?`)) return;

  try {
    const officerId = (typeof currentUser !== "undefined" && currentUser && currentUser.id) ? currentUser.id : null;
    const res = await fetch(`${API_BASE_URL}/admin/administrative-ledgers/${ledgerId}/status`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        status: newStatus,
        officer_id: officerId
      })
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || `Failed to update status to ${newStatus}.`);

    loadAdministrativeLedgersDesk();
  } catch (err) {
    alert("Update Error: " + err.message);
  }
}
window.toggleAdminLedgerStatus = toggleAdminLedgerStatus;


// 5. VIEW PARTICIPATING MEMBERS IN ADMINISTRATIVE LEDGER
async function viewAdminLedgerMembers(ledgerId, ledgerTitle) {
  const modal = document.getElementById("modal-admin-ledger-members");
  if (!modal) return;

  const titleEl = document.getElementById("modal-adm-members-title");
  if (titleEl) titleEl.textContent = `${ledgerTitle} — Member Compliance Breakdown`;

  const tbody = document.getElementById("admin-ledger-members-tbody");
  if (tbody) tbody.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-slate-400">Loading enrolled members...</td></tr>`;

  modal.classList.remove("hidden");

  try {
    const res = await fetch(`${API_BASE_URL}/admin/administrative-ledgers/${ledgerId}/members`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load ledger members.");

    const members = (data.data && data.data.members) ? data.data.members : (data.data || []);
    if (!tbody) return;

    if (members.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-slate-400">No members currently enrolled in this ledger.</td></tr>`;
      return;
    }

    tbody.innerHTML = members.map(m => {
      const statusBadge = m.status === "COMPLIANT"
        ? `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 text-emerald-800">COMPLIANT</span>`
        : m.status === "PARTIAL"
        ? `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-100 text-blue-800">PARTIAL</span>`
        : m.status === "IN_ARREARS"
        ? `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-rose-100 text-rose-800">IN ARREARS</span>`
        : `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-600">${m.status}</span>`;

      return `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100">
          <td class="p-3">
            <div class="font-bold text-slate-900">${m.full_name || 'Member #' + m.member_id}</div>
            <div class="text-[10px] text-slate-400 font-mono">${m.member_id_str || m.email || ''}</div>
          </td>
          <td class="p-3 text-right font-mono font-bold text-slate-700">${formatNaira(m.total_billed)}</td>
          <td class="p-3 text-right font-mono font-bold text-emerald-700">${formatNaira(m.total_paid)}</td>
          <td class="p-3 text-right font-mono font-bold ${m.outstanding_balance > 0 ? 'text-rose-600' : 'text-slate-400'}">
            ${formatNaira(m.outstanding_balance)}
          </td>
          <td class="p-3 text-center">${statusBadge}</td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    if (tbody) tbody.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-rose-600">Error: ${err.message}</td></tr>`;
  }
}
window.viewAdminLedgerMembers = viewAdminLedgerMembers;

function closeAdminLedgerMembersModal() {
  const modal = document.getElementById("modal-admin-ledger-members");
  if (modal) modal.classList.add("hidden");
}
window.closeAdminLedgerMembersModal = closeAdminLedgerMembersModal;


// 6. MEMBER-FACING ADMINISTRATIVE LEVIES & SPECIAL PURPOSE BALANCES
async function loadMemberAdministrativeLedgers() {
  if (typeof currentUser === "undefined" || !currentUser || currentUser.is_admin_only) return;
  const container = document.getElementById("member-admin-ledgers-container");
  if (!container) return;

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/administrative-ledgers`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load administrative ledgers.");

    const accounts = data.data || [];
    if (accounts.length === 0) {
      container.innerHTML = `
        <div class="col-span-full py-6 text-center text-slate-400 text-xs bg-slate-50 rounded-2xl border border-dashed border-slate-200">
          No active administrative levies assigned to your membership account.
        </div>
      `;
      return;
    }

    container.innerHTML = accounts.map(a => {
      const isMonthly = a.levy_type === "RECURRING_MONTHLY";
      const cadenceText = isMonthly ? "Monthly Deduction" : "One-Off Levy";
      const progressPct = a.total_billed > 0 ? Math.min(100, Math.round((a.total_paid / a.total_billed) * 100)) : 100;

      const statusBadge = a.status === "COMPLIANT"
        ? `<span class="px-2 py-0.5 rounded text-[10px] font-extrabold bg-emerald-100 text-emerald-800">COMPLIANT</span>`
        : a.status === "PARTIAL"
        ? `<span class="px-2 py-0.5 rounded text-[10px] font-extrabold bg-blue-100 text-blue-800">PARTIAL</span>`
        : `<span class="px-2 py-0.5 rounded text-[10px] font-extrabold bg-rose-100 text-rose-800">IN ARREARS</span>`;

      return `
        <div class="bg-white rounded-2xl p-5 border border-slate-200 shadow-sm flex flex-col justify-between hover:border-amber-400 transition">
          <div>
            <div class="flex justify-between items-start mb-2">
              <span class="px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 font-mono text-[10px] font-bold">
                ${a.ledger_code}
              </span>
              ${statusBadge}
            </div>
            <h5 class="text-sm font-bold text-slate-900 leading-snug">${a.title}</h5>
            <p class="text-[11px] text-slate-500 mt-1 line-clamp-2">${a.description || 'Member fund.'}</p>
            <div class="mt-2 text-[10px] text-slate-400 font-semibold flex items-center gap-1.5">
              <span>📅 ${cadenceText}</span>
              <span>•</span>
              <span>Billed on Monthly Advice</span>
            </div>
          </div>

          <div class="mt-4 pt-3 border-t border-slate-100">
            <div class="space-y-1.5 text-xs">
              <div class="flex justify-between text-slate-500">
                <span>Total Billed:</span>
                <span class="font-mono font-bold text-slate-800">${formatNaira(a.total_billed)}</span>
              </div>
              <div class="flex justify-between text-slate-500">
                <span>Total Paid:</span>
                <span class="font-mono font-bold text-emerald-700">${formatNaira(a.total_paid)}</span>
              </div>
              <div class="flex justify-between text-slate-500">
                <span>Outstanding Arrears:</span>
                <span class="font-mono font-bold ${a.outstanding_balance > 0 ? 'text-rose-600' : 'text-slate-400'}">
                  ${formatNaira(a.outstanding_balance)}
                </span>
              </div>
            </div>

            <div class="w-full bg-slate-100 rounded-full h-1.5 mt-3 overflow-hidden">
              <div class="bg-gradient-to-r from-amber-500 to-emerald-600 h-1.5 rounded-full transition-all duration-500" style="width: ${progressPct}%"></div>
            </div>
            <div class="text-right text-[10px] text-slate-400 mt-1 font-mono">${progressPct}% Settled</div>
          </div>
        </div>
      `;
    }).join("");
  } catch (err) {
    container.innerHTML = `
      <div class="col-span-full py-4 text-center text-rose-500 text-xs">
        Failed to load administrative ledgers: ${err.message}
      </div>
    `;
  }
}
window.loadMemberAdministrativeLedgers = loadMemberAdministrativeLedgers;



// =============================================================================
// STREAMLINED SUITE: DYNAMIC SHORTCUTS, DOWNLOADS, WATERFALL & FINANCIAL HEALTH
// =============================================================================

// 1. Dynamic Shortcuts & Favorites
const AVAILABLE_SHORTCUTS = [
  { id: "dues", icon: "💳", label: "Dues & Payments", route: "dues" },
  { id: "marketplace", icon: "🛒", label: "CO-CARE Marketplace", route: "marketplace" },
  { id: "health", icon: "🩺", label: "Financial Health", route: "health" },
  { id: "loans", icon: "🤝", label: "Apply for Loan", route: "loans" },
  { id: "targets", icon: "🎯", label: "Target Savings", route: "targets" },
  { id: "id_card", icon: "🪪", label: "Digital ID Card", action: "openElectronicIdModal" },
  { id: "profile", icon: "👤", label: "My Profile & KYC", route: "profile" }
];

function getMemberShortcuts() {
  if (!currentUser) return ["dues", "health", "loans", "id_card", "targets"];
  const key = `wb_member_shortcuts_${currentUser.id}`;
  try {
    const saved = localStorage.getItem(key);
    if (saved) return JSON.parse(saved);
  } catch (e) {}
  return ["dues", "health", "loans", "id_card", "targets"];
}

function renderDashboardShortcuts() {
  const container = document.getElementById("dashboard-shortcuts-container");
  if (!container) return;

  const activeIds = getMemberShortcuts();
  const activeItems = AVAILABLE_SHORTCUTS.filter(s => activeIds.includes(s.id));

  container.innerHTML = activeItems.map(item => {
    const clickHandler = item.route ? `navigateTo('${item.route}')` : `${item.action}()`;
    return `
      <button type="button" onclick="${clickHandler}" class="px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/20 text-white font-bold text-xs transition flex items-center gap-1.5 border border-white/15 shadow-sm active:scale-95">
        <span>${item.icon}</span>
        <span>${item.label}</span>
      </button>
    `;
  }).join("");
}
window.renderDashboardShortcuts = renderDashboardShortcuts;

function openCustomizeShortcutsModal() {
  const modal = document.getElementById("modal-customize-shortcuts");
  const listEl = document.getElementById("customize-shortcuts-list");
  if (!modal || !listEl) return;

  const currentActive = getMemberShortcuts();

  listEl.innerHTML = AVAILABLE_SHORTCUTS.map(s => `
    <label class="flex items-center justify-between p-3 rounded-xl border border-slate-200 bg-slate-50/70 hover:bg-indigo-50/50 cursor-pointer transition">
      <div class="flex items-center gap-2.5">
        <span class="text-base">${s.icon}</span>
        <span class="font-bold text-slate-800 text-xs">${s.label}</span>
      </div>
      <input type="checkbox" value="${s.id}" ${currentActive.includes(s.id) ? "checked" : ""} class="w-4 h-4 rounded text-indigo-600 focus:ring-indigo-500 shortcut-checkbox">
    </label>
  `).join("");

  modal.classList.remove("hidden");
}
window.openCustomizeShortcutsModal = openCustomizeShortcutsModal;

function closeCustomizeShortcutsModal() {
  const modal = document.getElementById("modal-customize-shortcuts");
  if (modal) modal.classList.add("hidden");
}
window.closeCustomizeShortcutsModal = closeCustomizeShortcutsModal;

function saveCustomizedShortcuts() {
  if (!currentUser) return;
  const checkboxes = document.querySelectorAll(".shortcut-checkbox:checked");
  const selected = Array.from(checkboxes).map(c => c.value);
  if (selected.length === 0) {
    alert("Please select at least one shortcut.");
    return;
  }
  const key = `wb_member_shortcuts_${currentUser.id}`;
  localStorage.setItem(key, JSON.stringify(selected));
  renderDashboardShortcuts();
  closeCustomizeShortcutsModal();
}
window.saveCustomizedShortcuts = saveCustomizedShortcuts;


// 2. Account Statements & Records Download Center (PDF & CSV)
// =========================================================================
// DOCUMENT PREVIEW & EXPORT ENGINE (PDF & CSV PREVIEWS IN SEPARATE WINDOW)
// =========================================================================

function parseCSV(text) {
  if (!text) return [];
  const lines = text.trim().split(/\r?\n/);
  return lines.map(line => {
    const row = [];
    let insideQuotes = false;
    let entry = '';
    for (let i = 0; i < line.length; i++) {
      const char = line[i];
      if (char === '"' || char === "'") {
        insideQuotes = !insideQuotes;
      } else if (char === ',' && !insideQuotes) {
        row.push(entry.trim().replace(/^["']|["']$/g, ''));
        entry = '';
      } else {
        entry += char;
      }
    }
    row.push(entry.trim().replace(/^["']|["']$/g, ''));
    return row;
  });
}
window.parseCSV = parseCSV;

function renderPdfPreviewWindow(win, { title, filename, blobUrl }) {
  const safeTitle = String(title || 'Wealthbridge Document').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const safeFilename = String(filename || 'document.pdf').replace(/"/g, '&quot;');

  win.document.open();
  win.document.write(`<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>${safeTitle} - Preview</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #071224; color: #f8fafc; height: 100vh; display: flex; flex-direction: column; overflow: hidden; }
    .topbar { height: 60px; background: #071224; border-bottom: 1px solid rgba(255,255,255,0.12); padding: 0 20px; display: flex; align-items: center; justify-content: space-between; flex-shrink: 0; }
    .brand { display: flex; align-items: center; gap: 12px; }
    .crest { width: 34px; height: 34px; border-radius: 9px; background: linear-gradient(135deg, #f59e0b, #d97706); color: #071224; display: flex; align-items: center; justify-content: center; font-weight: 900; font-size: 17px; box-shadow: 0 2px 8px rgba(245,158,11,0.3); }
    .doc-title { font-size: 14px; font-weight: 700; color: #fff; line-height: 1.2; }
    .doc-sub { font-size: 11px; color: #94a3b8; margin-top: 2px; }
    .actions { display: flex; align-items: center; gap: 10px; }
    .btn { padding: 8px 16px; border-radius: 9px; font-size: 12px; font-weight: 700; cursor: pointer; border: 0; display: inline-flex; align-items: center; gap: 6px; transition: all 0.15s ease; text-decoration: none; }
    .btn-download { background: linear-gradient(135deg, #f59e0b, #d97706); color: #071224; box-shadow: 0 2px 10px rgba(245,158,11,0.3); }
    .btn-download:hover { background: #fbbf24; transform: translateY(-1px); }
    .btn-print { background: rgba(255,255,255,0.12); color: #fff; }
    .btn-print:hover { background: rgba(255,255,255,0.2); }
    .btn-close { background: transparent; color: #94a3b8; }
    .btn-close:hover { color: #fff; }
    .preview-container { flex: 1; width: 100%; height: calc(100vh - 60px); background: #525659; }
    iframe { width: 100%; height: 100%; border: 0; }
  </style>
</head>
<body>
  <div class="topbar">
    <div class="brand">
      <div class="crest">W</div>
      <div>
        <div class="doc-title">${safeTitle}</div>
        <div class="doc-sub">Wealthbridge Multipurpose Cooperative Society &bull; Official Document Preview</div>
      </div>
    </div>
    <div class="actions">
      <button class="btn btn-print" onclick="window.print()">🖨️ Print</button>
      <a class="btn btn-download" id="btn-dl" href="${blobUrl}" download="${safeFilename}">📥 Download PDF</a>
      <button class="btn btn-close" onclick="window.close()">✕ Close</button>
    </div>
  </div>
  <div class="preview-container">
    <iframe src="${blobUrl}#toolbar=1&navpanes=0"></iframe>
  </div>
</body>
</html>`);
  win.document.close();
}
window.renderPdfPreviewWindow = renderPdfPreviewWindow;

function renderCsvPreviewWindow(win, { title, filename, csvText }) {
  const safeTitle = String(title || 'Wealthbridge Data').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const safeFilename = String(filename || 'data.csv').replace(/"/g, '&quot;');

  const rows = parseCSV(csvText);
  const headers = rows.length > 0 ? rows[0] : [];
  const bodyRows = rows.length > 1 ? rows.slice(1) : [];

  const headerHtml = headers.map(h => {
    const safeH = String(h || '').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    return `<th style="padding: 12px 16px; text-align: left; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; background: #0b1a30; color: #f59e0b; font-weight: 800; border-bottom: 2px solid #1e3a5f; position: sticky; top: 0; white-space: nowrap;">${safeH}</th>`;
  }).join('');

  const rowsHtml = bodyRows.map((r, idx) => {
    const bg = idx % 2 === 0 ? '#ffffff' : '#f8fafc';
    const cells = r.map((c, cIdx) => {
      const valStr = String(c || '').trim();
      const isNum = /^[₦$€£]?\s*[\d,]+(\.\d+)?%?$/.test(valStr) && !/^\d{4}-\d{2}-\d{2}$/.test(valStr);
      const isCredit = /credit|deposit|remittance|inflow/i.test(valStr);
      const isDebit = /debit|withdrawal|outflow|disbursement/i.test(valStr);
      const align = isNum ? 'right' : 'left';
      let color = '#1e293b';
      if (isCredit) color = '#059669';
      if (isDebit) color = '#e11d48';

      const safeVal = valStr.replace(/</g, '&lt;').replace(/>/g, '&gt;');
      return `<td style="padding: 11px 16px; font-size: 12px; border-bottom: 1px solid #e2e8f0; text-align: ${align}; color: ${color}; font-family: ${isNum ? 'ui-monospace, SFMono-Regular, Menlo, monospace' : 'inherit'}; font-weight: ${isNum ? '600' : 'normal'}; white-space: nowrap;">${safeVal}</td>`;
    }).join('');
    return `<tr style="background: ${bg}; transition: background 0.15s ease;" class="data-row" onmouseover="this.style.background='#f1f5f9'" onmouseout="this.style.background='${bg}'">${cells}</tr>`;
  }).join('');

  const csvBlob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
  const csvBlobUrl = URL.createObjectURL(csvBlob);

  win.document.open();
  win.document.write(`<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>${safeTitle} - CSV Preview</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f8fafc; color: #0f172a; height: 100vh; display: flex; flex-direction: column; overflow: hidden; }
    .topbar { height: 60px; background: #071224; border-bottom: 1px solid rgba(255,255,255,0.12); padding: 0 20px; display: flex; align-items: center; justify-content: space-between; flex-shrink: 0; color: #fff; }
    .brand { display: flex; align-items: center; gap: 12px; }
    .crest { width: 34px; height: 34px; border-radius: 9px; background: linear-gradient(135deg, #10b981, #059669); color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 900; font-size: 17px; box-shadow: 0 2px 8px rgba(16,185,129,0.3); }
    .doc-title { font-size: 14px; font-weight: 700; color: #fff; line-height: 1.2; }
    .doc-sub { font-size: 11px; color: #94a3b8; margin-top: 2px; }
    .center-tools { display: flex; align-items: center; gap: 12px; }
    .search-box { padding: 7px 14px; border-radius: 8px; border: 1px solid #334155; background: #0b1a30; color: #fff; font-size: 12px; outline: none; width: 240px; transition: border-color 0.15s ease; }
    .search-box:focus { border-color: #f59e0b; }
    .badge { background: #1e293b; color: #38bdf8; padding: 4px 10px; border-radius: 6px; font-size: 11px; font-weight: 700; font-family: ui-monospace, monospace; border: 1px solid #334155; }
    .actions { display: flex; align-items: center; gap: 10px; }
    .btn { padding: 8px 16px; border-radius: 9px; font-size: 12px; font-weight: 700; cursor: pointer; border: 0; display: inline-flex; align-items: center; gap: 6px; transition: all 0.15s ease; text-decoration: none; }
    .btn-download { background: linear-gradient(135deg, #10b981, #059669); color: #fff; box-shadow: 0 2px 10px rgba(16,185,129,0.3); }
    .btn-download:hover { background: #34d399; transform: translateY(-1px); }
    .btn-print { background: rgba(255,255,255,0.12); color: #fff; }
    .btn-print:hover { background: rgba(255,255,255,0.2); }
    .btn-close { background: transparent; color: #94a3b8; }
    .btn-close:hover { color: #fff; }
    .table-container { flex: 1; overflow: auto; padding: 24px; background: #f1f5f9; }
    table { width: 100%; border-collapse: separate; border-spacing: 0; background: #fff; border-radius: 14px; overflow: hidden; box-shadow: 0 4px 12px rgba(0,0,0,0.06); border: 1px solid #cbd5e1; }
    @media print {
      .topbar { display: none; }
      .table-container { padding: 0; overflow: visible; background: #fff; }
      body { background: #fff; }
    }
  </style>
  <script>
    function filterRows(q) {
      const query = (q || '').trim().toLowerCase();
      const rows = document.querySelectorAll('.data-row');
      let count = 0;
      rows.forEach(r => {
        const match = !query || r.innerText.toLowerCase().includes(query);
        r.style.display = match ? '' : 'none';
        if (match) count++;
      });
      document.getElementById('row-count').innerText = count + ' Records';
    }
  <\/script>
</head>
<body>
  <div class="topbar">
    <div class="brand">
      <div class="crest">📊</div>
      <div>
        <div class="doc-title">${safeTitle}</div>
        <div class="doc-sub">Wealthbridge Multipurpose Cooperative Society &bull; CSV Data Preview</div>
      </div>
    </div>
    <div class="center-tools">
      <input type="text" class="search-box" placeholder="🔍 Filter rows (dates, codes, amounts)..." oninput="filterRows(this.value)">
      <span class="badge" id="row-count">${bodyRows.length} Records</span>
    </div>
    <div class="actions">
      <button class="btn btn-print" onclick="window.print()">🖨️ Print</button>
      <a class="btn btn-download" id="btn-dl" href="${csvBlobUrl}" download="${safeFilename}">📥 Download CSV</a>
      <button class="btn btn-close" onclick="window.close()">✕ Close</button>
    </div>
  </div>
  <div class="table-container">
    <table>
      <thead>
        <tr>${headerHtml}</tr>
      </thead>
      <tbody>
        ${rowsHtml || '<tr><td colspan="' + (headers.length || 1) + '" style="padding: 40px; text-align: center; color: #64748b; font-size: 13px;">No records found for this period.</td></tr>'}
      </tbody>
    </table>
  </div>
</body>
</html>`);
  win.document.close();
}
window.renderCsvPreviewWindow = renderCsvPreviewWindow;

async function previewAndDownloadRecord({ category, format, title, filename, url }) {
  const previewWin = window.open('', '_blank');
  if (!previewWin) {
    alert("Popup window was blocked by your browser. Please allow popups for this site to view previews.");
    return;
  }

  previewWin.document.open();
  previewWin.document.write(`<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Preparing ${escapeHtml(title || 'Document')} - Wealthbridge</title>
  <style>
    body { margin: 0; padding: 0; background: #071224; color: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; display: flex; align-items: center; justify-content: center; height: 100vh; }
    .spinner { width: 44px; height: 44px; border: 4px solid rgba(255,255,255,0.12); border-top-color: #f59e0b; border-radius: 50%; animation: spin 0.8s linear infinite; margin: 0 auto 16px; }
    @keyframes spin { to { transform: rotate(360deg); } }
  </style>
</head>
<body>
  <div style="text-align: center;">
    <div class="spinner"></div>
    <div style="font-size: 18px; font-weight: 800; color: #f59e0b;">WEALTHBRIDGE</div>
    <div style="font-size: 13px; color: #94a3b8; margin-top: 6px;">Preparing your statement preview...</div>
  </div>
</body>
</html>`);
  previewWin.document.close();

  try {
    const res = await fetch(url, { method: "GET" });
    if (!res.ok) {
      let errDetail = "Failed to load document from server.";
      try {
        const errJson = await res.json();
        errDetail = errJson.detail || errDetail;
      } catch (_) {}
      previewWin.document.body.innerHTML = `
        <div style="padding: 40px; text-align: center; color: #fff; font-family: sans-serif;">
          <div style="font-size: 36px; margin-bottom: 12px;">⚠️</div>
          <h2 style="color: #f87171; margin: 0 0 8px;">Unable to Generate Preview</h2>
          <p style="color: #94a3b8; font-size: 13px; max-width: 420px; margin: 0 auto 16px;">${escapeHtml(errDetail)}</p>
          <button onclick="window.close()" style="padding: 8px 20px; background: #334155; color: #fff; border: 0; border-radius: 8px; cursor: pointer; font-weight: bold;">Close Window</button>
        </div>
      `;
      return;
    }

    if (format === 'pdf') {
      const blob = await res.blob();
      const blobUrl = URL.createObjectURL(blob);
      renderPdfPreviewWindow(previewWin, { title, filename, blobUrl });
    } else {
      const csvText = await res.text();
      renderCsvPreviewWindow(previewWin, { title, filename, csvText });
    }
  } catch (err) {
    previewWin.document.body.innerHTML = `
      <div style="padding: 40px; text-align: center; color: #fff; font-family: sans-serif;">
        <div style="font-size: 36px; margin-bottom: 12px;">⚠️</div>
        <h2 style="color: #f87171; margin: 0 0 8px;">Network Error</h2>
        <p style="color: #94a3b8; font-size: 13px;">Could not connect to the cooperative server. Please try again.</p>
        <button onclick="window.close()" style="padding: 8px 20px; background: #334155; color: #fff; border: 0; border-radius: 8px; cursor: pointer; font-weight: bold;">Close Window</button>
      </div>
    `;
  }
}
window.previewAndDownloadRecord = previewAndDownloadRecord;

async function downloadMemberRecord(category, format) {
  if (!currentUser) return;
  const yearSelect = document.getElementById("dues-download-year");
  const year = yearSelect ? yearSelect.value : "";

  let endpoint = "";
  let defFilename = "";
  let title = "";
  const mCode = currentUser.member_code || `MEMBER-${currentUser.id}`;

  if (category === "lodgements") {
    endpoint = format === "csv" ? `/members/${currentUser.id}/reports/lodgements/csv` : `/members/${currentUser.id}/reports/credits/pdf`;
    defFilename = `Wealthbridge_Deposits_${mCode}.${format}`;
    title = `All Deposits & Incoming Payments (${mCode})`;
  } else if (category === "withdrawals") {
    endpoint = format === "csv" ? `/members/${currentUser.id}/reports/withdrawals/csv` : `/members/${currentUser.id}/reports/debits/pdf`;
    defFilename = `Wealthbridge_Withdrawals_${mCode}.${format}`;
    title = `All Withdrawals & Outflows (${mCode})`;
  } else if (category === "passbook") {
    endpoint = format === "csv" ? `/members/${currentUser.id}/reports/passbook/csv` : `/members/${currentUser.id}/reports/passbook/pdf`;
    defFilename = `Wealthbridge_Passbook_${mCode}.${format}`;
    title = `Statement of Account (Passbook) (${mCode})`;
  } else if (category === "targets") {
    endpoint = format === "csv" ? `/members/${currentUser.id}/reports/targets/csv` : `/members/${currentUser.id}/reports/targets/pdf`;
    defFilename = `Wealthbridge_Target_Savings_${mCode}.${format}`;
    title = `Target Savings Vaults & Logs (${mCode})`;
  }

  let url = `${API_BASE_URL}${endpoint}`;
  if (year && category !== "targets") {
    url += `?year=${encodeURIComponent(year)}`;
    title += ` - FY ${year}`;
  }

  await previewAndDownloadRecord({
    category,
    format,
    title,
    filename: defFilename,
    url
  });
}
window.downloadMemberRecord = downloadMemberRecord;

async function downloadCurrentAdvicePDF(targetMemberId) {
  const memberId = targetMemberId || (currentUser ? currentUser.id : null);
  if (!memberId) {
    alert("Sign in to preview your payment advice PDF.");
    return;
  }

  const period = (cachedCurrentAdvice && cachedCurrentAdvice.billing_period) || currentAdviceBillingPeriod || "2026-11";
  const refCode = (cachedCurrentAdvice && cachedCurrentAdvice.advice_reference) || `WMC-ADV-${period}-${memberId}`;
  const defFilename = `Wealthbridge_Payment_Advice_${refCode}.pdf`;
  const url = `${API_BASE_URL}/members/${memberId}/payment-advice/current/pdf?period=${encodeURIComponent(period)}`;

  await previewAndDownloadRecord({
    category: "advice",
    format: "pdf",
    title: `Official Payment Advice (${refCode})`,
    filename: defFilename,
    url
  });
}
window.downloadCurrentAdvicePDF = downloadCurrentAdvicePDF;



// 3. Payment Waterfall Breakdown Modal
async function openPaymentWaterfallModal(refOrId, totalAmount) {
  const modal = document.getElementById("modal-payment-waterfall");
  if (!modal || !currentUser) return;

  const refBadge = document.getElementById("waterfall-ref-badge");
  const totalAmountEl = document.getElementById("waterfall-total-amount");
  const dateLabel = document.getElementById("waterfall-date-label");
  const methodBadge = document.getElementById("waterfall-method-badge");
  const tbody = document.getElementById("waterfall-tbody");

  if (refBadge) refBadge.textContent = `REF: ${refOrId}`;
  if (totalAmountEl) totalAmountEl.textContent = `₦${parseFloat(totalAmount || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
  if (tbody) tbody.innerHTML = `<tr><td colspan="2" class="p-4 text-center text-slate-400">Loading payment distribution...</td></tr>`;

  modal.classList.remove("hidden");

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/payments/${encodeURIComponent(refOrId)}/waterfall`, {
      headers: getAuthHeaders()
    });
    if (!res.ok) throw new Error("Could not retrieve payment distribution.");
    const json = await res.json();
    const data = json.data || {};

    if (totalAmountEl && data.total_payment_received) {
      totalAmountEl.textContent = `₦${parseFloat(data.total_payment_received).toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
    }
    if (dateLabel && data.date) {
      dateLabel.textContent = data.date.split("T")[0];
    }
    if (methodBadge && data.payment_method) {
      methodBadge.textContent = data.payment_method.replace(/_/g, " ");
    }

    const allocs = data.allocations || {};
    const items = [
      { priority: "1. Disciplinary Fines", amount: allocs.fines || 0, badge: "PENALTIES" },
      { priority: "2. Entrance / Registration Fee", amount: allocs.registration || 0, badge: "EQUITY ENTRY" },
      { priority: "3. Active Loan Amortization", amount: allocs.loan || 0, badge: "0% LOAN" },
      { priority: "4. Welfare Solidarity Fund", amount: allocs.welfare || 0, badge: "SOLIDARITY" },
      { priority: "5. Administrative Levies", amount: allocs.admin_levy || 0, badge: "LEVY" },
      { priority: "6. Share Capital Subscription", amount: allocs.shares || 0, badge: "EQUITY" },
      { priority: "7. Mandatory Regular Savings", amount: allocs.regular_savings || 0, badge: "COLLATERAL" },
      { priority: "8. Target Savings Auto-Save", amount: allocs.targets || 0, badge: "GOAL VAULT" },
      { priority: "9. Surplus Inward Settlement", amount: allocs.surplus || 0, badge: "SAVINGS SURPLUS" }
    ];

    tbody.innerHTML = items.map(item => `
      <tr class="hover:bg-slate-50 transition">
        <td class="p-2.5">
          <span class="font-bold text-slate-800 block">${item.priority}</span>
          <span class="text-[9px] font-mono text-slate-400">${item.badge}</span>
        </td>
        <td class="p-2.5 text-right font-bold ${item.amount > 0 ? 'text-emerald-700' : 'text-slate-400'}">
          ₦${parseFloat(item.amount).toLocaleString(undefined, { minimumFractionDigits: 2 })}
        </td>
      </tr>
    `).join("");

  } catch (err) {
    console.warn("Waterfall lookup fallback:", err);
    if (tbody) {
      tbody.innerHTML = `
        <tr>
          <td colspan="2" class="p-4 text-center text-xs text-slate-500">
            Payment reference recorded directly into ledger. (Allocated 100% to Regular Savings Ledger).
          </td>
        </tr>
      `;
    }
  }
}
window.openPaymentWaterfallModal = openPaymentWaterfallModal;

function closePaymentWaterfallModal() {
  const modal = document.getElementById("modal-payment-waterfall");
  if (modal) modal.classList.add("hidden");
}
window.closePaymentWaterfallModal = closePaymentWaterfallModal;


// 4. Member Financial Health & Net Worth Suite (Fiscal Year Oct - Sep)
async function loadMemberFinancialHealth(fiscalYear) {
  if (!currentUser) return;
  const userIdStr = String(currentUser.id || "").trim();
  if (userIdStr.startsWith("admin-") && !currentUser.linked_member_id) {
    return;
  }
  const targetMemberId = currentUser.linked_member_id || currentUser.id;
  const fySelect = document.getElementById("health-select-fy");
  const fy = fiscalYear || (fySelect ? fySelect.value : "2027");

  try {
    const res = await fetch(`${API_BASE_URL}/members/${targetMemberId}/financial-health?fiscal_year=${fy}`, {
      headers: getAuthHeaders()
    });
    if (!res.ok) throw new Error("Could not load financial health dataset");
    const json = await res.json();
    const data = json.data;

    // Render Net Worth Banner
    const nw = data.net_worth || {};
    const netWorthEl = document.getElementById("health-net-worth-amount");
    const indicatorEl = document.getElementById("health-takeaway-indicator");
    const periodLabelEl = document.getElementById("health-matrix-period-label");

    if (netWorthEl) {
      const val = parseFloat(nw.net_worth_amount || 0);
      netWorthEl.textContent = `${val >= 0 ? '+' : '-'}₦${Math.abs(val).toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
      netWorthEl.className = val >= 0 ? "text-3xl sm:text-4xl font-black text-emerald-400 font-mono" : "text-3xl sm:text-4xl font-black text-rose-400 font-mono";
    }

    if (indicatorEl) {
      indicatorEl.textContent = nw.status === "POSITIVE" ? "POSITIVE TAKEAWAY REFUND" : (nw.status === "NEGATIVE" ? "BALANCE DUE TO COOPERATIVE" : "BALANCED EXPOSURE");
      indicatorEl.className = nw.status === "POSITIVE" 
        ? "inline-block text-[10px] font-black uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 mt-1" 
        : "inline-block text-[10px] font-black uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-rose-500/20 text-rose-300 mt-1";
    }

    if (periodLabelEl) {
      periodLabelEl.textContent = data.fiscal_period_label || `Fiscal Year ${data.fiscal_year}`;
    }

    // Update Stats
    const savEl = document.getElementById("health-stat-savings");
    const shrEl = document.getElementById("health-stat-shares");
    const tgtEl = document.getElementById("health-stat-targets");
    const lonEl = document.getElementById("health-stat-loans");
    const finEl = document.getElementById("health-stat-fines");

    if (savEl) savEl.textContent = `₦${parseFloat(nw.regular_savings || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
    if (shrEl) shrEl.textContent = `₦${parseFloat(nw.share_equity || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })} (${nw.share_units || 0} units)`;
    if (tgtEl) tgtEl.textContent = `₦${parseFloat(nw.target_savings || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
    if (lonEl) lonEl.textContent = `₦${parseFloat(nw.outstanding_loans || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
    if (finEl) finEl.textContent = `₦${parseFloat(nw.unpaid_fines || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}`;

    // Populate Matrix Grid (October through September)
    const grid = document.getElementById("health-matrix-grid");
    if (grid) {
      grid.innerHTML = (data.monthly_matrix || []).map(m => {
        let cardBg = "bg-slate-50 border-slate-200 text-slate-500";
        let statusBadge = `<span class="px-2 py-0.5 rounded text-[9px] font-bold bg-slate-200 text-slate-600">UPCOMING</span>`;
        const payCount = Number(m.payment_count ?? m.transactions_count ?? 0);
        const countBadge = payCount > 0
          ? `<span class="px-1.5 py-0.5 rounded text-[9px] font-black bg-emerald-700 text-white" title="${payCount} payment(s) made this month">x${payCount}</span>`
          : "";

        if (m.status === "PAID") {
          cardBg = "bg-emerald-50/70 border-emerald-300 text-emerald-950 shadow-sm";
          statusBadge = `<span class="px-2 py-0.5 rounded text-[9px] font-black bg-emerald-100 text-emerald-800">✅ PAID</span>`;
        } else if (m.status === "MISSED") {
          cardBg = "bg-rose-50/70 border-rose-300 text-rose-950 shadow-sm";
          statusBadge = `<span class="px-2 py-0.5 rounded text-[9px] font-black bg-rose-100 text-rose-800">❌ DEFAULT</span>`;
        }

        return `
          <div class="p-4 rounded-2xl border ${cardBg} flex flex-col justify-between space-y-3 transition">
            <div class="flex items-center justify-between">
              <div>
                <span class="text-[9px] font-mono text-slate-400 block uppercase">Month ${m.fiscal_month_index}</span>
                <h4 class="font-black text-sm text-slate-900">${m.month_name} ${m.calendar_year}</h4>
              </div>
              <div class="flex items-center gap-1">${statusBadge}${countBadge}</div>
            </div>

            <div class="pt-2 border-t border-slate-200/50 flex items-center justify-between text-xs">
              <span class="text-slate-500">Paid:</span>
              <span class="font-black ${m.total_paid > 0 ? 'text-emerald-700' : 'text-slate-400'}">
                ₦${parseFloat(m.total_paid).toLocaleString(undefined, { minimumFractionDigits: 2 })}
              </span>
            </div>
          </div>
        `;
      }).join("");
    }

  } catch (err) {
    console.warn("Could not load financial health:", err);
  }
}
window.loadMemberFinancialHealth = loadMemberFinancialHealth;

function handleHealthYearChange() {
  const sel = document.getElementById("health-select-fy");
  if (sel) loadMemberFinancialHealth(sel.value);
}
window.handleHealthYearChange = handleHealthYearChange;

// Admin Financial Health Diagnostic Modal
let adminInspectingMemberId = null;

async function openAdminMemberFinancialHealth(memberId) {
  const mId = parseInt(memberId, 10);
  if (!mId) {
    alert("Invalid member identifier provided.");
    return;
  }
  adminInspectingMemberId = mId;

  const modal = document.getElementById("modal-admin-financial-health");
  if (!modal) {
    alert("Financial health diagnostic modal is not available in DOM.");
    return;
  }

  // Force modal display immediately (both classes and inline style for 100% guarantee)
  modal.classList.remove("hidden");
  modal.style.display = "flex";

  const codeEl = document.getElementById("admin-health-code");
  const nameEl = document.getElementById("admin-health-name");
  const netEl = document.getElementById("admin-health-networth");
  const takeEl = document.getElementById("admin-health-takeaway");
  const grid = document.getElementById("admin-health-matrix-grid");
  const ledgersContainer = document.getElementById("admin-health-ledgers-container");

  if (codeEl) codeEl.textContent = `Member #${mId}`;
  if (nameEl) nameEl.textContent = "Loading financial diagnostic metrics...";
  if (netEl) { netEl.textContent = "Calculating..."; netEl.className = "text-2xl sm:text-3xl font-black font-mono text-amber-400 mt-1"; }
  if (takeEl) takeEl.textContent = "Querying live member accounts...";
  if (grid) grid.innerHTML = `<div class="col-span-full py-6 text-center text-slate-400 text-xs animate-pulse">Loading 12-month payment history...</div>`;
  if (ledgersContainer) ledgersContainer.innerHTML = `<div class="p-6 text-center text-slate-400 text-xs animate-pulse">Loading member balances...</div>`;

  const yearSelect = document.getElementById("admin-health-year-select");
  const fy = yearSelect ? yearSelect.value : "2027";

  try {
    const res = await fetch(`${API_BASE_URL}/members/${mId}/financial-health?fiscal_year=${fy}`, {
      headers: getAuthHeaders()
    });
    if (!res.ok) {
      const errJson = await res.json().catch(() => ({}));
      throw new Error(errJson.detail || "Could not load member financial health");
    }
    const json = await res.json();
    const data = json.data;

    if (codeEl) codeEl.textContent = data.member.member_code;
    if (nameEl) nameEl.textContent = `${data.member.first_name} ${data.member.last_name}`;

    const val = parseFloat((data.net_worth && data.net_worth.net_worth_amount) || 0);
    if (netEl) {
      netEl.textContent = `${val >= 0 ? '+' : '-'}₦${Math.abs(val).toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
      netEl.className = val >= 0 ? "text-2xl sm:text-3xl font-black font-mono text-emerald-400 mt-1" : "text-2xl sm:text-3xl font-black font-mono text-rose-400 mt-1";
    }

    if (takeEl) takeEl.textContent = (data.net_worth && data.net_worth.takeaway_label) || "Member in good standing";

    // 1. Fiscal Consistency Matrix (Calendar)
    if (grid) {
      grid.innerHTML = (data.monthly_matrix || []).map(m => {
        let bgClass = "bg-slate-50 border-slate-200 text-slate-500";
        let status = `<span class="text-[9px] font-bold text-slate-400">UPCOMING</span>`;
        const payCount = Number(m.payment_count ?? m.transactions_count ?? 0);
        const countBadge = payCount > 0
          ? `<span class="px-1.5 py-0.2 rounded text-[9px] font-black bg-emerald-700 text-white" title="${payCount} payment(s)">x${payCount}</span>`
          : "";
        if (m.status === "PAID") {
          bgClass = "bg-emerald-50 border-emerald-300 text-emerald-900";
          status = `<span class="text-[9px] font-black text-emerald-700">PAID</span>`;
        } else if (m.status === "MISSED") {
          bgClass = "bg-rose-50 border-rose-300 text-rose-900";
          status = `<span class="text-[9px] font-black text-rose-700">MISSED</span>`;
        }

        return `
          <div class="p-3 rounded-xl border ${bgClass} space-y-1">
            <div class="flex justify-between items-center text-xs">
              <span class="font-bold">${m.month_name.slice(0, 3)} ${m.calendar_year}</span>
              <span class="inline-flex items-center gap-1">${status}${countBadge}</span>
            </div>
            <div class="text-[11px] font-mono font-bold">₦${parseFloat(m.total_paid).toLocaleString(undefined, { minimumFractionDigits: 2 })}</div>
          </div>
        `;
      }).join("");
    }

    // 2. Cooperator Ledger Balances with Key Lifecycle Dates
    if (ledgersContainer && data.ledger_balances) {
      const lb = data.ledger_balances;
      const sav = lb.savings || {};
      const sh = lb.shares || {};
      const ln = lb.loans || {};
      const tg = lb.targets || {};
      const wf = lb.welfare || {};

      let html = `
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <!-- A. Regular Savings Ledger -->
          <div class="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-2">
            <div class="flex items-center justify-between pb-2 border-b border-slate-200">
              <span class="font-bold text-slate-800 flex items-center gap-1.5">
                <span>💰</span>
                <span>Ordinary Regular Savings</span>
              </span>
              <span class="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 text-emerald-800">Liquid Collateral</span>
            </div>
            <div class="grid grid-cols-2 gap-2 text-xs">
              <div>
                <span class="text-[10px] text-slate-400 uppercase font-bold block">Total Balance</span>
                <span class="font-mono font-black text-sm text-slate-900">₦${parseFloat(sav.total_balance || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
              </div>
              <div>
                <span class="text-[10px] text-slate-400 uppercase font-bold block">Available</span>
                <span class="font-mono font-bold text-xs text-emerald-700">₦${parseFloat(sav.available_balance || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
              </div>
            </div>
            <div class="pt-2 border-t border-slate-200/80 text-[11px] text-slate-600 flex items-center justify-between">
              <span>📅 <strong>Last Payment Date:</strong></span>
              <span class="font-mono font-bold text-slate-900">${sav.last_payment_date ? `${sav.last_payment_date} (₦${parseFloat(sav.last_payment_amount || 0).toLocaleString()})` : '— No payments recorded'}</span>
            </div>
          </div>

          <!-- B. Share Capital (Equity) Ledger -->
          <div class="p-4 rounded-2xl bg-amber-50/50 border border-amber-200 space-y-2">
            <div class="flex items-center justify-between pb-2 border-b border-amber-200">
              <span class="font-bold text-amber-950 flex items-center gap-1.5">
                <span>🏛️</span>
                <span>Share Capital (Equity)</span>
              </span>
              <span class="px-2 py-0.5 rounded text-[10px] font-bold ${sh.is_minimum_met ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-900'}">
                ${sh.units_held || 0} Units Held
              </span>
            </div>
            <div class="grid grid-cols-2 gap-2 text-xs">
              <div>
                <span class="text-[10px] text-amber-800/70 uppercase font-bold block">Total Value</span>
                <span class="font-mono font-black text-sm text-amber-950">₦${parseFloat(sh.total_value || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
              </div>
              <div>
                <span class="text-[10px] text-amber-800/70 uppercase font-bold block">Minimum</span>
                <span class="font-bold text-xs ${sh.is_minimum_met ? 'text-emerald-700' : 'text-amber-700'}">
                  ${sh.is_minimum_met ? '✓ Met (Min 20 Units)' : 'Pending (Min 20 Units)'}
                </span>
              </div>
            </div>
            <div class="pt-2 border-t border-amber-200/80 text-[11px] text-amber-900 flex items-center justify-between">
              <span>📅 <strong>Last Subscription Date:</strong></span>
              <span class="font-mono font-bold">${sh.last_subscription_date ? `${sh.last_subscription_date} (₦${parseFloat(sh.last_subscription_amount || 0).toLocaleString()})` : '— Initial Subscription'}</span>
            </div>
          </div>
        </div>

        <!-- C. Active Credit & Loan Facilities -->
        <div class="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-3">
          <div class="flex items-center justify-between pb-2 border-b border-slate-200">
            <span class="font-bold text-slate-800 flex items-center gap-1.5">
              <span>💳</span>
              <span>Credit Facilities &amp; Loan Accounts</span>
            </span>
            <span class="px-2 py-0.5 rounded text-[10px] font-bold ${ln.total_outstanding > 0 ? 'bg-rose-100 text-rose-800' : 'bg-emerald-100 text-emerald-800'}">
              Total Outstanding: ₦${parseFloat(ln.total_outstanding || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}
            </span>
          </div>

          ${ln.items && ln.items.length > 0 ? `
            <div class="space-y-2.5">
              ${ln.items.map(l => `
                <div class="p-3 rounded-xl bg-white border border-slate-200 space-y-1.5">
                  <div class="flex justify-between items-center text-xs">
                    <div>
                      <span class="font-bold text-slate-900">${l.product_name}</span>
                      <span class="font-mono text-[10px] text-slate-400 ml-1.5">${l.loan_reference}</span>
                    </div>
                    <span class="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">${l.status}</span>
                  </div>
                  <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs pt-1">
                    <div>
                      <span class="text-[10px] text-slate-400 block">Principal</span>
                      <span class="font-mono font-bold text-slate-800">₦${parseFloat(l.principal_amount).toLocaleString()}</span>
                    </div>
                    <div>
                      <span class="text-[10px] text-slate-400 block">Outstanding</span>
                      <span class="font-mono font-bold text-rose-700">₦${parseFloat(l.outstanding_balance).toLocaleString()}</span>
                    </div>
                    <div>
                      <span class="text-[10px] text-slate-400 block">📅 Date of Collection</span>
                      <span class="font-mono font-bold text-slate-900">${l.disbursement_date || l.application_date || '—'}</span>
                    </div>
                    <div>
                      <span class="text-[10px] text-slate-400 block">📅 Maturity Date</span>
                      <span class="font-mono font-bold text-slate-900">${l.maturity_date || '—'}</span>
                    </div>
                  </div>
                </div>
              `).join("")}
            </div>
          ` : `
            <div class="p-3 rounded-xl bg-white border border-slate-200 text-center text-slate-400 text-xs">
              ✓ No active or outstanding loans.
            </div>
          `}
        </div>

        <!-- D. Target Savings Portfolios (Voluntary Goal-Based) -->
        <div class="p-4 rounded-2xl bg-teal-50/40 border border-teal-200 space-y-3">
          <div class="flex items-center justify-between pb-2 border-b border-teal-200">
            <span class="font-bold text-teal-950 flex items-center gap-1.5">
              <span>🎯</span>
              <span>Target Savings Ledgers (Voluntary Goal-Based)</span>
            </span>
            <span class="px-2 py-0.5 rounded text-[10px] font-bold bg-teal-100 text-teal-900">
              Total Target Balance: ₦${parseFloat(tg.total_balance || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}
            </span>
          </div>

          ${tg.items && tg.items.filter(t => ['ACTIVE', 'MATURED'].includes(t.status)).length > 0 ? `
            <div class="space-y-2.5">
              ${tg.items.filter(t => ['ACTIVE', 'MATURED'].includes(t.status)).map(t => `
                <div class="p-3 rounded-xl bg-white border border-teal-100 space-y-1.5">
                  <div class="flex justify-between items-center text-xs">
                    <span class="font-bold text-slate-900">${t.title}</span>
                    <span class="px-2 py-0.5 rounded text-[10px] font-bold ${t.status === 'MATURED' ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'}">
                      ${t.status}
                    </span>
                  </div>
                  <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs pt-1">
                    <div>
                      <span class="text-[10px] text-slate-400 block">Accumulated Balance</span>
                      <span class="font-mono font-bold text-teal-800">₦${parseFloat(t.current_balance).toLocaleString()}</span>
                    </div>
                    <div>
                      <span class="text-[10px] text-slate-400 block">Target Goal (${t.progress_percent}%)</span>
                      <span class="font-mono font-bold text-slate-800">₦${parseFloat(t.target_amount).toLocaleString()}</span>
                    </div>
                    <div>
                      <span class="text-[10px] text-slate-400 block">📅 Start Date</span>
                      <span class="font-mono font-bold text-slate-900">${t.start_date || '—'}</span>
                    </div>
                    <div>
                      <span class="text-[10px] text-slate-400 block">📅 Maturity Date</span>
                      <span class="font-mono font-bold text-slate-900">${t.maturity_date || '—'}</span>
                    </div>
                  </div>
                </div>
              `).join("")}
            </div>
          ` : `
            <div class="p-3 rounded-xl bg-white border border-teal-100 text-center text-slate-400 text-xs">
              No active voluntary target savings accounts opened.
            </div>
          `}
        </div>

        <!-- E. Welfare Solidarity Pool -->
        <div class="p-3.5 rounded-2xl bg-purple-50/40 border border-purple-200 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <span class="font-bold text-purple-950 block">🤝 Welfare Solidarity Pool Contributions</span>
            <span class="text-[11px] text-purple-800">Non-refundable solidarity welfare coverage under Article 13.</span>
          </div>
          <div class="text-right">
            <span class="text-[10px] text-purple-700 uppercase font-bold block">Total Contributed</span>
            <span class="font-mono font-black text-sm text-purple-950">₦${parseFloat(wf.total_contributed || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
            ${wf.last_payment_date ? `<span class="text-[10px] text-slate-500 block">Last: ${wf.last_payment_date}</span>` : ''}
          </div>
        </div>
      `;
      ledgersContainer.innerHTML = html;
    }

  } catch (err) {
    console.error("Financial health loading error:", err);
    if (takeEl) takeEl.textContent = `Notice: ${err.message}`;
    if (netEl) { netEl.textContent = "Unavailable"; netEl.className = "text-2xl font-mono text-rose-400 mt-1"; }
    if (ledgersContainer) ledgersContainer.innerHTML = `<div class="p-4 rounded-xl bg-rose-50 text-rose-700 text-center text-xs">Could not retrieve detailed ledger balances: ${err.message}</div>`;
  }
}

function closeAdminFinancialHealthModal() {
  const modal = document.getElementById("modal-admin-financial-health");
  if (modal) {
    modal.classList.add("hidden");
    modal.style.display = "none";
  }
}
window.closeAdminFinancialHealthModal = closeAdminFinancialHealthModal;

function handleAdminHealthYearChange() {
  if (adminInspectingMemberId) {
    openAdminMemberFinancialHealth(adminInspectingMemberId);
  }
}
window.handleAdminHealthYearChange = handleAdminHealthYearChange;


// 5. Loan Cancellation & Modification Handlers
window.editingLoanId = null;

async function cancelLoanRequest(loanId) {
  if (!confirm("Are you sure you want to cancel this loan application?")) return;

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/loans/${loanId}/cancel`, {
      method: "POST",
      headers: getAuthHeaders()
    });
    const result = await res.json();
    if (res.ok) {
      if (typeof showToast === "function") {
        showToast("Loan application successfully cancelled and moved to archives.", "success");
      } else {
        alert("Loan application successfully cancelled.");
      }
      loadMemberLoanApplications();
    } else {
      if (typeof showToast === "function") {
        showToast(result.detail || "Could not cancel loan application.", "error");
      } else {
        alert(result.detail || "Could not cancel loan application.");
      }
    }
  } catch (err) {
    if (typeof showToast === "function") {
      showToast("Connection error while cancelling loan request.", "error");
    } else {
      alert("Connection error while cancelling loan request.");
    }
  }
}
window.cancelLoanRequest = cancelLoanRequest;

function openModifyLoanModal(loanId, principal, tenure, purpose, productId) {
  window.editingLoanId = loanId;
  const modal = document.getElementById("modal-loan");
  if (!modal) return;

  const amtInput = document.getElementById("loan-request-amount");
  const tenureInput = document.getElementById("loan-tenure");
  const purposeInput = document.getElementById("loan-purpose");
  const prodSelect = document.getElementById("loan-product");
  const submitBtn = document.querySelector("#loan-form button[type='submit']");

  if (amtInput) amtInput.value = principal;
  if (tenureInput) tenureInput.value = tenure;
  if (purposeInput) purposeInput.value = purpose;
  if (prodSelect) prodSelect.value = productId;
  if (submitBtn) submitBtn.textContent = "Resubmit Modified Loan Application";

  modal.classList.remove("hidden");
}
window.openModifyLoanModal = openModifyLoanModal;


// 6. Executive Console 5 Unified Desks Management



function switchExecutiveDesk(deskKey, defaultSubKey) {
  activeExecutiveDesk = deskKey;
  const deskConfig = EXECUTIVE_DESKS[deskKey];
  if (!deskConfig) return;

  // 1. Highlight Parent Desk Button
  ["members", "treasury", "credit", "accounting", "governance"].forEach(k => {
    const btn = document.getElementById(`tab-btn-exec-${k}`);
    if (btn) {
      if (k === deskKey) {
        btn.className = "px-4 py-2.5 rounded-xl text-xs font-black bg-wmcNavy-950 text-white shadow-md flex items-center gap-2 transition active:scale-95";
      } else {
        btn.className = "px-4 py-2.5 rounded-xl text-xs font-bold bg-slate-100 text-slate-700 hover:bg-slate-200 transition flex items-center gap-2 active:scale-95";
      }
    }
  });

  // 2. Populate Sub-pills bar
  const subContainer = document.getElementById("exec-subpills-container");
  if (subContainer) {
    const activeSub = defaultSubKey || deskConfig.subtabs[0].key;
    subContainer.innerHTML = deskConfig.subtabs.map(sub => `
      <button type="button" id="subpill-${sub.key}" onclick="activateExecutiveSubtab('${sub.key}')" class="px-3 py-1.5 rounded-xl text-xs font-bold transition flex items-center gap-1.5 ${sub.key === activeSub ? 'bg-amber-400 text-slate-950 shadow-sm' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}">
        <span>${sub.label}</span>
      </button>
    `).join("");
  }

  // 3. Switch to subtab view
  activateExecutiveSubtab(defaultSubKey || deskConfig.subtabs[0].key);
}
window.switchExecutiveDesk = switchExecutiveDesk;

function activateExecutiveSubtab(subKey) {
  // Update subpill styles
  const deskConfig = EXECUTIVE_DESKS[activeExecutiveDesk];
  if (deskConfig) {
    deskConfig.subtabs.forEach(sub => {
      const pill = document.getElementById(`subpill-${sub.key}`);
      if (pill) {
        if (sub.key === subKey) {
          pill.className = "px-3 py-1.5 rounded-xl text-xs font-bold bg-amber-400 text-slate-950 shadow-sm flex items-center gap-1.5 transition";
        } else {
          pill.className = "px-3 py-1.5 rounded-xl text-xs font-bold bg-slate-100 text-slate-600 hover:bg-slate-200 flex items-center gap-1.5 transition";
        }
      }
    });
  }

  // Call internal desk switcher
  switchExecutiveTab(subKey);
}
window.activateExecutiveSubtab = activateExecutiveSubtab;



// =============================================================================
// PHASE 4: RBAC EXECUTIVE USER MANAGEMENT & PROFILE SWITCHER
// =============================================================================

// ─────────────────────────────────────────────────────────────────────────────
// ADMIN USERS TABLE — Load & Render
// ─────────────────────────────────────────────────────────────────────────────
async function loadAdminUsers() {
  const tbody = document.getElementById('admin-users-tbody');
  if (!tbody) return;
  tbody.innerHTML = '<tr><td colspan="6" class="px-4 py-8 text-center text-slate-400">Loading...</td></tr>';

  try {
    const res = await fetch(`${API_BASE_URL}/admin/users`, {
      headers: { ...getAuthHeaders() }
    });
    if (!res.ok) {
      if (res.status === 403) {
        tbody.innerHTML = '<tr><td colspan="6" class="px-4 py-8 text-center text-slate-400">⛔ You do not have permission to view executive user accounts.</td></tr>';
        return;
      }
      throw new Error(`HTTP ${res.status}`);
    }
    const data = await res.json();
    renderAdminUsersTable(data.users || data.data || []);
  } catch (err) {
    console.error('loadAdminUsers error:', err);
    tbody.innerHTML = `<tr><td colspan="6" class="px-4 py-8 text-center text-red-500">Error loading users: ${err.message}</td></tr>`;
  }
}
window.loadAdminUsers = loadAdminUsers;

function renderAdminUsersTable(users) {
  const tbody = document.getElementById('admin-users-tbody');
  if (!tbody) return;

  const canManage = currentUser && (currentUser.is_admin_only || (currentUser.roles && (currentUser.roles.includes('SUPER_ADMIN') || currentUser.roles.includes('PRESIDENT') || currentUser.roles.includes('TECHNOLOGY_SYSTEMS_LEAD'))) || (currentUser.permissions && currentUser.permissions.includes('manage_admin_users')));

  // Show/hide create button based on permission
  const createBtn = document.getElementById('btn-create-admin-user');
  if (createBtn) {
    if (canManage) createBtn.classList.remove('hidden');
    else createBtn.classList.add('hidden');
  }

  if (!users.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="px-4 py-8 text-center text-slate-400">No executive users found.</td></tr>';
    return;
  }

  const ROLE_COLORS = {
    SUPER_ADMIN: 'bg-slate-900 text-amber-300',
    PRESIDENT: 'bg-amber-100 text-amber-800',
    TREASURER: 'bg-green-100 text-green-800',
    GENERAL_SECRETARY: 'bg-blue-100 text-blue-800',
    FINANCIAL_SECRETARY: 'bg-indigo-100 text-indigo-800',
    CREDIT_OFFICER: 'bg-purple-100 text-purple-800',
    INTERNAL_AUDITOR: 'bg-orange-100 text-orange-800',
    WELFARE_OFFICER: 'bg-pink-100 text-pink-800',
    LEGAL_COMPLIANCE_LEAD: 'bg-red-100 text-red-800',
    TECHNOLOGY_SYSTEMS_LEAD: 'bg-cyan-100 text-cyan-800',
  };

  tbody.innerHTML = users.map(u => {
    const roleClass = ROLE_COLORS[u.role] || 'bg-slate-100 text-slate-700';
    const statusBadge = u.is_active
      ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-emerald-100 text-emerald-800">Active</span>'
      : '<span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-red-100 text-red-700">Inactive</span>';

    const meFlag = currentUser && (currentUser.admin_id === u.id || currentUser.username === u.username);
    const meBadge = meFlag ? ' <span class="px-1.5 py-0.5 rounded bg-amber-400 text-slate-950 text-[9px] font-black">YOU</span>' : '';
    const isRootAdmin = u.username && u.username.toLowerCase() === 'admin';

    const deleteBtn = (canManage && !meFlag && !isRootAdmin) ? `
      <button type="button" onclick="deleteAdminUser(${u.id}, '${(u.full_name||'').replace(/'/g,"\\'")}', '${u.username||''}')"
        class="px-2.5 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 text-[10px] font-bold transition">
        🗑️ Delete
      </button>` : '';

    const actionBtns = canManage ? `
      <button type="button" onclick="openEditAdminUserModal(${u.id}, '${(u.full_name||'').replace(/'/g,"\\'")}', '${u.role}', ${u.is_active})"
        class="px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-[10px] font-bold transition">✏️ Edit</button>
      <button type="button" onclick="openResetAdminPasswordModal(${u.id}, '${(u.full_name||'').replace(/'/g,"\\'")}', '${u.username||''}')"
        class="px-2.5 py-1.5 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-700 text-[10px] font-bold transition">🔑 Reset</button>
      <button type="button" onclick="toggleAdminUserStatus(${u.id}, ${u.is_active})"
        class="px-2.5 py-1.5 rounded-lg ${u.is_active ? 'bg-red-50 hover:bg-red-100 text-red-700' : 'bg-green-50 hover:bg-green-100 text-green-700'} text-[10px] font-bold transition">
        ${u.is_active ? '🚫 Deactivate' : '✅ Activate'}
      </button>
      ${deleteBtn}` : '<span class="text-slate-400 text-[10px]">No action</span>';

    return `<tr class="border-b border-slate-100 hover:bg-slate-50 transition">
      <td class="px-4 py-3 font-semibold text-slate-900">${u.full_name || u.username}${meBadge}</td>
      <td class="px-4 py-3 text-slate-600">
        <span class="font-mono text-[11px] block">${u.username}</span>
        <span class="text-slate-400 text-[10px]">${u.email || '—'}</span>
      </td>
      <td class="px-4 py-3">
        <span class="px-2 py-0.5 rounded text-[10px] font-black ${roleClass}">${(u.role||'').replace(/_/g,' ')}</span>
      </td>
      <td class="px-4 py-3">${statusBadge}</td>
      <td class="px-4 py-3">
        <div class="flex flex-wrap gap-1.5">${actionBtns}</div>
      </td>
    </tr>`;
  }).join('');
}
window.renderAdminUsersTable = renderAdminUsersTable;


// ─────────────────────────────────────────────────────────────────────────────
// CREATE ADMIN USER MODAL
// ─────────────────────────────────────────────────────────────────────────────
function openCreateAdminUserModal() {
  const modal = document.getElementById('modal-create-admin-user');
  if (!modal) return;
  const form = modal.querySelector('form');
  if (form) form.reset();
  handleAdminRoleSelectChange("");
  modal.style.display = 'flex';
  modal.classList.remove('hidden');
}
window.openCreateAdminUserModal = openCreateAdminUserModal;

function closeCreateAdminUserModal() {
  const modal = document.getElementById('modal-create-admin-user');
  if (!modal) return;
  modal.style.display = 'none';
  modal.classList.add('hidden');
}
window.closeCreateAdminUserModal = closeCreateAdminUserModal;

async function submitCreateAdminUser(e) {
  e.preventDefault();
  const form = e.target || document.getElementById('form-create-admin-user');
  const btn = form ? form.querySelector('button[type="submit"]') : null;
  if (btn) { btn.disabled = true; btn.textContent = 'Creating...'; }

  const selectedDesks = [];
  ["members", "treasury", "credit", "accounting", "governance"].forEach(d => {
    const cb = document.getElementById(`desk-check-${d}`);
    if (cb && cb.checked) selectedDesks.push(`desk:${d}`);
  });

  const payload = {
    full_name: (document.getElementById('new-admin-fullname') || {}).value,
    username: (document.getElementById('new-admin-username') || {}).value,
    email: (document.getElementById('new-admin-email') || {}).value,
    role: (document.getElementById('new-admin-role') || {}).value,
    password: (document.getElementById('new-admin-password') || {}).value,
    extra_permissions: selectedDesks
  };

  try {
    const res = await fetch('/api/admin/users', {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${localStorage.getItem('wmc_token')}`,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to create user');
    closeCreateAdminUserModal();
    showToast('Executive user created successfully!', 'success');
    loadAdminUsers();
  } catch (err) {
    showToast(`Error: ${err.message}`, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = 'Create Account'; }
  }
}
window.submitCreateAdminUser = submitCreateAdminUser;


// ─────────────────────────────────────────────────────────────────────────────
// EDIT ADMIN USER MODAL
// ─────────────────────────────────────────────────────────────────────────────
let _editingAdminUserId = null;

function openEditAdminUserModal(adminId, fullName, role, isActive) {
  const modal = document.getElementById('modal-edit-admin-user');
  if (!modal) return;
  _editingAdminUserId = adminId;
  const nameEl = document.getElementById('edit-admin-fullname');
  const roleEl = document.getElementById('edit-admin-role');
  const activeEl = document.getElementById('edit-admin-is-active');
  if (nameEl) nameEl.value = fullName;
  if (roleEl) roleEl.value = role;
  if (activeEl) activeEl.checked = isActive;
  modal.style.display = 'flex';
  modal.classList.remove('hidden');
}
window.openEditAdminUserModal = openEditAdminUserModal;

function closeEditAdminUserModal() {
  const modal = document.getElementById('modal-edit-admin-user');
  if (!modal) return;
  modal.style.display = 'none';
  modal.classList.add('hidden');
  _editingAdminUserId = null;
}
window.closeEditAdminUserModal = closeEditAdminUserModal;

async function submitEditAdminUser(e) {
  e.preventDefault();
  if (!_editingAdminUserId) return;
  const btn = e.target ? e.target.querySelector('button[type="submit"]') : null;
  if (btn) { btn.disabled = true; btn.textContent = 'Saving...'; }

  const payload = {
    full_name: (document.getElementById('edit-admin-fullname') || {}).value,
    role: (document.getElementById('edit-admin-role') || {}).value,
    is_active: (document.getElementById('edit-admin-is-active') || {}).checked,
  };

  try {
    const res = await fetch(`/api/admin/users/${_editingAdminUserId}`, {
      method: 'PUT',
      headers: {
        'Authorization': `Bearer ${localStorage.getItem('wmc_token')}`,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to update user');
    closeEditAdminUserModal();
    showToast('Executive user updated successfully!', 'success');
    loadAdminUsers();
  } catch (err) {
    showToast(`Error: ${err.message}`, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = 'Save Changes'; }
  }
}
window.submitEditAdminUser = submitEditAdminUser;


// ─────────────────────────────────────────────────────────────────────────────
// RESET ADMIN PASSWORD MODAL
// ─────────────────────────────────────────────────────────────────────────────
let _resetAdminUserId = null;

function openResetAdminPasswordModal(adminId, fullName, username) {
  const modal = document.getElementById('modal-reset-admin-password');
  if (!modal) return;
  _resetAdminUserId = adminId;
  const labelEl = document.getElementById('reset-admin-name-label');
  const idEl = document.getElementById('reset-admin-id');
  const pwEl = document.getElementById('reset-admin-new-password');
  if (labelEl) labelEl.textContent = `Reset password for: ${fullName} (${username})`;
  if (idEl) idEl.value = adminId;
  if (pwEl) pwEl.value = '';
  modal.style.display = 'flex';
  modal.classList.remove('hidden');
}
window.openResetAdminPasswordModal = openResetAdminPasswordModal;

function closeResetAdminPasswordModal() {
  const modal = document.getElementById('modal-reset-admin-password');
  if (!modal) return;
  modal.style.display = 'none';
  modal.classList.add('hidden');
  _resetAdminUserId = null;
}
window.closeResetAdminPasswordModal = closeResetAdminPasswordModal;

async function submitResetAdminPassword(e) {
  e.preventDefault();
  if (!_resetAdminUserId) return;
  const btn = e.target ? e.target.querySelector('button[type="submit"]') : null;
  if (btn) { btn.disabled = true; btn.textContent = 'Resetting...'; }

  const newPw = (document.getElementById('reset-admin-new-password') || {}).value;
  try {
    const res = await fetch(`/api/admin/users/${_resetAdminUserId}/reset-password`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${localStorage.getItem('wmc_token')}`,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({ new_password: newPw })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to reset password');
    closeResetAdminPasswordModal();
    showToast('Password reset successfully. User must change on next login.', 'success');
  } catch (err) {
    showToast(`Error: ${err.message}`, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = 'Reset Password'; }
  }
}
window.submitResetAdminPassword = submitResetAdminPassword;


// ─────────────────────────────────────────────────────────────────────────────
// TOGGLE ADMIN USER STATUS (Activate / Deactivate)
// ─────────────────────────────────────────────────────────────────────────────
async function toggleAdminUserStatus(adminId, currentStatus) {
  const action = currentStatus ? 'deactivate' : 'activate';
  if (!confirm(`Are you sure you want to ${action} this executive user?`)) return;

  try {
    const res = await fetch(`/api/admin/users/${adminId}`, {
      method: 'PUT',
      headers: {
        'Authorization': `Bearer ${localStorage.getItem('wmc_token')}`,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({ is_active: !currentStatus })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || `Failed to ${action} user`);
    showToast(`User ${action}d successfully.`, 'success');
    loadAdminUsers();
  } catch (err) {
    showToast(`Error: ${err.message}`, 'error');
  }
}
window.toggleAdminUserStatus = toggleAdminUserStatus;

async function deleteAdminUser(adminId, fullName, username) {
  const confirmMsg = `⚠️ Are you sure you want to permanently delete the executive account for:\n\n"${fullName || username}" (${username})?\n\nThis will completely revoke their executive access. This action cannot be undone.`;
  if (!confirm(confirmMsg)) return;

  try {
    const res = await fetch(`/api/admin/users/${adminId}`, {
      method: 'DELETE',
      headers: {
        'Authorization': `Bearer ${localStorage.getItem('wmc_token')}`,
        'Content-Type': 'application/json'
      }
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to delete executive account.');
    showToast(`🗑️ ${data.message || 'Executive account permanently deleted.'}`, 'success');
    loadAdminUsers();
  } catch (err) {
    console.error('Delete admin user error:', err);
    showToast(`Error: ${err.message}`, 'error');
  }
}
window.deleteAdminUser = deleteAdminUser;


// ─────────────────────────────────────────────────────────────────────────────
// ADMIN MY PROFILE CARD (in RBAC Desk)
// ─────────────────────────────────────────────────────────────────────────────
function renderAdminMyProfileCard() {
  const card = document.getElementById('admin-my-profile-card');
  if (!card || !currentUser) return;

  const nameEl = document.getElementById('admin-profile-name');
  const roleEl = document.getElementById('admin-profile-role');

  if (nameEl) nameEl.textContent = currentUser.full_name || currentUser.username || '';
  if (roleEl) roleEl.textContent = (currentUser.primary_role || currentUser.role || '').replace(/_/g, ' ');

  card.classList.remove('hidden');
}
window.renderAdminMyProfileCard = renderAdminMyProfileCard;

// Legacy no-op stubs for link/delink/switcher
function openLinkMemberModal() {}
function closeLinkMemberModal() {}
async function submitLinkMember(e) { if (e && e.preventDefault) e.preventDefault(); }
async function unlinkMemberFromAdmin() {}
function updateSwitcherButton() {}
async function switchToCooperatorProfile() {}
function returnToExecutiveConsole() {}

window.openLinkMemberModal = openLinkMemberModal;
window.closeLinkMemberModal = closeLinkMemberModal;
window.submitLinkMember = submitLinkMember;
window.unlinkMemberFromAdmin = unlinkMemberFromAdmin;
window.updateSwitcherButton = updateSwitcherButton;
window.switchToCooperatorProfile = switchToCooperatorProfile;
window.returnToExecutiveConsole = returnToExecutiveConsole;


// RBAC desk hydration (loadAdminUsers and renderAdminMyProfileCard) is directly integrated into loadRbacDesk()



// =============================================================================
// REGISTRATION ONBOARDING, BANK PROMPT & VERIFICATION ENGINE
// =============================================================================

function selectTierAndRegister(tier) {
  openRegistrationModal();
  // Note: tier selection removed from registration form.
  // Backend auto-assigns tier from 4-month average remittance. This button
  // now just opens the registration modal; the tier param is intentionally ignored.
}
window.selectTierAndRegister = selectTierAndRegister;

function openRegistrationBankPromptModal(memberCode, bankDetails) {
  const modal = document.getElementById("modal-registration-bank-prompt");
  if (!modal) return;
  const codeEl = document.getElementById("prompt-assigned-code");
  const narrEl = document.getElementById("prompt-bank-narration");
  const code = memberCode || window._pendingRegisteredMemberCode || (currentUser ? currentUser.member_code : "WMC-MEMBER");
  if (codeEl) codeEl.textContent = code;
  if (narrEl) narrEl.textContent = code;

  const details = bankDetails || window._pendingBankDetails || (window._memberOnboardingStatus ? window._memberOnboardingStatus.bank_details : null);
  if (details) {
    const bName = document.getElementById("prompt-bank-name");
    const aNum = document.getElementById("prompt-account-num");
    const aName = document.getElementById("prompt-account-name");
    if (bName && details.bank_name) bName.textContent = details.bank_name;
    if (aNum && details.account_number) aNum.textContent = details.account_number;
    if (aName && details.account_name) aName.textContent = details.account_name;

    const total = details.total_amount || (window._memberOnboardingStatus ? window._memberOnboardingStatus.fee_breakdown?.total_amount : null);
    const ent = details.entrance_fee || (window._memberOnboardingStatus ? window._memberOnboardingStatus.fee_breakdown?.entrance_fee : null);
    const pass = details.passbook_id_fee || details.passbook_fee || (window._memberOnboardingStatus ? window._memberOnboardingStatus.fee_breakdown?.passbook_fee : null);

    const feeEl = document.getElementById("prompt-fee-total");
    const breakdownEl = document.getElementById("prompt-fee-breakdown");
    if (feeEl && total) feeEl.textContent = `₦${Number(total).toLocaleString(undefined, {minimumFractionDigits: 2})}`;
    if (breakdownEl && ent && pass) {
      breakdownEl.innerHTML = `Your membership activates upon payment of the <strong>₦${Number(ent).toLocaleString()} Entrance Fee</strong> and <strong>₦${Number(pass).toLocaleString()} Passbook/Digital ID Fee</strong>.`;
    }
  }

  modal.classList.remove("hidden");
}
window.openRegistrationBankPromptModal = openRegistrationBankPromptModal;

function closeRegistrationBankPromptModal() {
  const modal = document.getElementById("modal-registration-bank-prompt");
  if (modal) modal.classList.add("hidden");
}
window.closeRegistrationBankPromptModal = closeRegistrationBankPromptModal;

function proceedFromBankPromptToLogin() {
  closeRegistrationBankPromptModal();
  openLoginModal();
  const idInput = document.getElementById("login-identifier");
  const pwdInput = document.getElementById("login-password");
  if (idInput && window._pendingRegisteredMemberCode) {
    idInput.value = window._pendingRegisteredMemberCode;
  }
  if (pwdInput && window._pendingRegisteredPassword) {
    pwdInput.value = window._pendingRegisteredPassword;
  }
}
window.proceedFromBankPromptToLogin = proceedFromBankPromptToLogin;

async function hydrateOnboardingStatusCard() {
  if (!currentUser) return;
  const card = document.getElementById("onboarding-status-card");
  if (!card) return;

  if (currentUser.is_admin_only) {
    card.classList.add("hidden");
    return;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/onboarding-status`);
    if (!res.ok) return;
    const data = await res.json();
    
    // Sync current user state
    currentUser.registration_fee_paid = Boolean(data.registration_fee_paid);
    currentUser.registration_verification_status = data.registration_verification_status;
    localStorage.setItem("wmc_user", JSON.stringify(currentUser));

    const badge = document.getElementById("onboarding-badge-status");
    const detailBox = document.getElementById("onboarding-status-detail-text");
    const squadBtn = document.getElementById("btn-onboarding-squad-pay");
    const uploadBtn = document.getElementById("btn-onboarding-upload-receipt");
    const previewBox = document.getElementById("onboarding-receipt-preview-box");
    const filenameEl = document.getElementById("onboarding-receipt-filename");

    const totalFee = data.fee_breakdown?.total_amount || 3000.00;
    const entFee = data.fee_breakdown?.entrance_fee || 2000.00;
    const passFee = data.fee_breakdown?.passbook_fee || 1000.00;

    // Dynamically update custody bank details
    if (data.bank_details) {
      const bName = document.getElementById("onboarding-custody-bank-name");
      const aNum = document.getElementById("onboarding-custody-account-num");
      const aName = document.getElementById("onboarding-custody-account-name");
      if (bName) bName.textContent = data.bank_details.bank_name;
      if (aNum) aNum.textContent = data.bank_details.account_number;
      if (aName) aName.textContent = `Name: ${data.bank_details.account_name}`;
    }

    // Dynamically update fee breakdown card
    const entEl = document.getElementById("onboarding-entrance-fee-amount");
    const passEl = document.getElementById("onboarding-passbook-fee-amount");
    const totalEl = document.getElementById("onboarding-total-fee-amount");
    if (entEl) entEl.textContent = `₦${Number(entFee).toLocaleString(undefined, {minimumFractionDigits: 2})}`;
    if (passEl) passEl.textContent = `₦${Number(passFee).toLocaleString(undefined, {minimumFractionDigits: 2})}`;
    if (totalEl) totalEl.textContent = `₦${Number(totalFee).toLocaleString(undefined, {minimumFractionDigits: 2})}`;

    // Update navigation locking state
    updateNavigationLockingUI(!currentUser.registration_fee_paid);

    if (currentUser.registration_fee_paid) {
      if (badge) {
        badge.textContent = "CONFIRMED & ACTIVE ✓";
        badge.className = "text-[10px] font-black uppercase tracking-wider px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 border border-emerald-300";
      }
      if (detailBox) {
        detailBox.innerHTML = `
          <p class="font-bold text-emerald-700">✅ Standing Confirmed</p>
          <p class="text-[11px] text-slate-500">Your ₦${Number(totalFee).toLocaleString()} onboarding fee (₦${Number(entFee).toLocaleString()} Entrance + ₦${Number(passFee).toLocaleString()} Passbook/ID) has been verified. All cooperative facilities are active.</p>
        `;
      }
      if (squadBtn) squadBtn.classList.add("hidden");
      if (uploadBtn) uploadBtn.classList.add("hidden");
      if (previewBox && data.registration_receipt_url) {
        previewBox.classList.remove("hidden");
        if (filenameEl) filenameEl.textContent = data.registration_receipt_filename || "View Verified Receipt";
      }
    } else if (data.registration_verification_status === "RECEIPT_UPLOADED") {
      if (badge) {
        badge.textContent = "RECEIPT UNDER REVIEW ⏳";
        badge.className = "text-[10px] font-black uppercase tracking-wider px-2 py-0.5 rounded bg-blue-100 text-blue-800 border border-blue-300";
      }
      if (detailBox) {
        detailBox.innerHTML = `
          <p class="font-bold text-blue-700">⏳ Audit Reconciliation in Progress</p>
          <p class="text-[11px] text-slate-600">Transfer Ref: <strong class="font-mono">${data.registration_payment_reference || 'BANK'}</strong>. The Secretariat is matching your credit on the statement. You may complete your KYC biodata below.</p>
        `;
      }
      if (squadBtn) squadBtn.classList.add("hidden");
      if (uploadBtn) {
        uploadBtn.textContent = "Re-upload Receipt";
        uploadBtn.classList.remove("hidden");
      }
      if (previewBox && data.registration_receipt_url) {
        previewBox.classList.remove("hidden");
        if (filenameEl) filenameEl.textContent = data.registration_receipt_filename || "View Uploaded Receipt";
      }
    } else {
      if (badge) {
        badge.textContent = `PAYMENT REQUIRED (₦${Number(totalFee).toLocaleString()}) ⚠️`;
        badge.className = "text-[10px] font-black uppercase tracking-wider px-2 py-0.5 rounded bg-rose-100 text-rose-800 border border-rose-300";
      }
      if (detailBox) {
        detailBox.innerHTML = `
          <p class="font-bold text-rose-700">⚠️ Fee Unconfirmed</p>
          <p class="text-[11px] text-slate-500">All financial facilities (loans, dues, targets) remain restricted until verified. You may complete your KYC biodata below.</p>
        `;
      }
      if (squadBtn) {
        squadBtn.textContent = `⚡ Pay ₦${Number(totalFee).toLocaleString()} Online`;
        squadBtn.classList.remove("hidden");
      }
      if (uploadBtn) uploadBtn.classList.remove("hidden");
      if (previewBox) previewBox.classList.add("hidden");
    }

    // Cache latest status
    window._memberOnboardingStatus = data;
  } catch (err) {
    console.warn("Could not hydrate onboarding status card:", err);
  }
}
window.hydrateOnboardingStatusCard = hydrateOnboardingStatusCard;

function updateNavigationLockingUI(isLocked) {
  const restrictedPages = ["dashboard", "dues", "targets", "loans", "health"];
  restrictedPages.forEach(p => {
    // 1. Desktop sidebar link
    const sideLink = document.getElementById(`sidebar-link-${p}`);
    if (sideLink) {
      if (isLocked) {
        sideLink.classList.add("nav-locked");
        sideLink.title = "Locked: Onboarding Fee Required";
      } else {
        sideLink.classList.remove("nav-locked");
        sideLink.title = "";
      }
    }
    // 2. Mobile bottom nav button
    const map = { dashboard: "home", dues: "dues", health: "health" };
    const navId = map[p];
    if (navId) {
      const bBtn = document.getElementById(`mobile-nav-${navId}`);
      if (bBtn) {
        if (isLocked) {
          bBtn.classList.add("nav-locked");
          bBtn.title = "Locked: Onboarding Fee Required";
        } else {
          bBtn.classList.remove("nav-locked");
          bBtn.title = "";
        }
      }
    }
  });
}
window.updateNavigationLockingUI = updateNavigationLockingUI;

function openUploadRegistrationReceiptModal() {
  const modal = document.getElementById("modal-upload-registration-receipt");
  if (!modal) return;
  const refInput = document.getElementById("receipt-upload-ref");
  if (refInput && currentUser) {
    refInput.value = `${currentUser.member_code}-TRF`;
  }
  const dateInput = document.getElementById("receipt-upload-date");
  if (dateInput && !dateInput.value) {
    dateInput.value = new Date().toISOString().split("T")[0];
  }
  const amtInput = document.getElementById("receipt-upload-amount");
  const helperEl = document.getElementById("receipt-upload-amount-helper");
  const status = window._memberOnboardingStatus;
  if (status && status.fee_breakdown) {
    const total = status.fee_breakdown.total_amount;
    const ent = status.fee_breakdown.entrance_fee;
    const pass = status.fee_breakdown.passbook_fee;
    if (amtInput) {
      amtInput.value = total;
      amtInput.min = total;
    }
    if (helperEl) {
      helperEl.textContent = `₦${Number(ent).toLocaleString()} entrance fee + ₦${Number(pass).toLocaleString()} passbook/ID = ₦${Number(total).toLocaleString()}`;
    }
  }
  const alertBox = document.getElementById("receipt-upload-alert");
  if (alertBox) alertBox.classList.add("hidden");
  modal.classList.remove("hidden");
}
window.openUploadRegistrationReceiptModal = openUploadRegistrationReceiptModal;

function closeUploadRegistrationReceiptModal() {
  const modal = document.getElementById("modal-upload-registration-receipt");
  if (modal) modal.classList.add("hidden");
}
window.closeUploadRegistrationReceiptModal = closeUploadRegistrationReceiptModal;

async function handleRegistrationReceiptUploadSubmit(e) {
  e.preventDefault();
  if (!currentUser) return;

  const btn = document.getElementById("btn-submit-receipt-upload");
  const alertBox = document.getElementById("receipt-upload-alert");
  const ref = document.getElementById("receipt-upload-ref").value.trim();
  const method = document.getElementById("receipt-upload-method").value;
  const fileInput = document.getElementById("receipt-upload-file");
  const file = fileInput.files[0];

  if (!file) {
    alert("Please select a receipt document or screenshot to upload.");
    return;
  }

  if (btn) {
    btn.disabled = true;
    btn.textContent = "Uploading Receipt Document...";
  }
  if (alertBox) alertBox.classList.add("hidden");

  try {
    // 1. Upload File via /api/upload
    const formData = new FormData();
    formData.append("file", file);

    const upRes = await fetch(`${API_BASE_URL}/upload`, {
      method: "POST",
      body: formData
    });

    if (!upRes.ok) {
      const err = await upRes.json();
      throw new Error(err.detail || "Failed to upload file to cooperative storage.");
    }

    const upData = await upRes.json();
    const fileUrl = upData.file_url;
    const filename = upData.filename || file.name;

    // 2. Submit receipt record to /api/members/{id}/upload-registration-receipt
    if (btn) btn.textContent = "Submitting Proof of Transfer to Secretariat...";

    const paymentDate = document.getElementById("receipt-upload-date")?.value || new Date().toISOString().split("T")[0];

    const regRes = await fetch(`${API_BASE_URL}/members/${currentUser.id}/upload-registration-receipt`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        payment_reference: ref,
        receipt_url: fileUrl,
        receipt_filename: filename,
        payment_method: method,
        amount: parseFloat(document.getElementById("receipt-upload-amount")?.value || "3000"),
        payment_date: paymentDate
      })
    });

    if (!regRes.ok) {
      const err = await regRes.json();
      throw new Error(err.detail || "Failed to record payment receipt.");
    }

    if (alertBox) {
      alertBox.className = "p-3 rounded-xl text-xs font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200 block";
      alertBox.textContent = "✅ Receipt uploaded successfully! Secretariat verification is now in progress.";
    }

    setTimeout(() => {
      closeUploadRegistrationReceiptModal();
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Submit Proof of Transfer →";
      }
      hydrateOnboardingStatusCard();
    }, 1200);

  } catch (err) {
    console.error("Receipt upload error:", err);
    if (alertBox) {
      alertBox.className = "p-3 rounded-xl text-xs font-semibold bg-red-50 text-red-800 border border-red-200 block";
      alertBox.textContent = `⚠️ ${err.message || 'Error uploading receipt.'}`;
    }
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Submit Proof of Transfer →";
    }
  }
}
window.handleRegistrationReceiptUploadSubmit = handleRegistrationReceiptUploadSubmit;

function launchSquadRegistrationPayment() {
  if (!currentUser) return;

  const email = currentUser.email;
  const totalAmount = window._memberOnboardingStatus?.fee_breakdown?.total_amount || 3000.00;
  const amountKobo = Math.round(totalAmount * 100);
  const txRef = `WMC_REG_${currentUser.member_code}_${Date.now()}`;

  // Check if Squad widget is loaded
  if (typeof Squad === "undefined" && typeof SquadWidget === "undefined") {
    alert("Online Payment Gateway is initializing or offline. Please use the Polaris Bank transfer option and upload your receipt.");
    openUploadRegistrationReceiptModal();
    return;
  }

  try {
    const squadInstance = new Squad({
      onClose: () => {
        console.log("Squad widget closed.");
      },
      onLoad: () => {
        console.log("Squad widget loaded.");
      },
      onSuccess: async (transaction) => {
        console.log("Squad payment success:", transaction);
        try {
          const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/squad-registration-success`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              transaction_ref: transaction.reference || txRef,
              amount: totalAmount
            })
          });
          if (res.ok) {
            currentUser.registration_fee_paid = true;
            currentUser.registration_verification_status = "CONFIRMED";
            localStorage.setItem("wmc_user", JSON.stringify(currentUser));
            alert("🎉 Payment confirmed instantly via Squad! Welcome to Wealthbridge. All cooperative facilities are now active.");
            navigateTo("dashboard");
          } else {
            alert("Payment processed by gateway. Reconciling with cooperative servers...");
            hydrateOnboardingStatusCard();
          }
        } catch (e) {
          console.error("Squad confirmation callback error:", e);
          hydrateOnboardingStatusCard();
        }
      },
      key: "test_pk_sample_key_wmc", // Standard Squad Public Key parameter
      email: email,
      amount: amountKobo,
      currency_code: "NGN",
      transaction_ref: txRef
    });
    squadInstance.setup();
    squadInstance.open();
  } catch (err) {
    console.warn("Squad launcher error:", err);
    alert("Online Checkout could not be opened directly. Please use the Polaris Bank Direct Transfer option.");
    openUploadRegistrationReceiptModal();
  }
}
window.launchSquadRegistrationPayment = launchSquadRegistrationPayment;

function viewUploadedRegistrationReceipt() {
  const status = window._memberOnboardingStatus;
  if (!status || !status.registration_receipt_url) {
    alert("No receipt document found.");
    return;
  }
  openViewReceiptModal(status.registration_receipt_url, status.registration_receipt_filename, status.registration_payment_reference);
}
window.viewUploadedRegistrationReceipt = viewUploadedRegistrationReceipt;

function openViewReceiptModal(fileUrl, filename, reference) {
  const modal = document.getElementById("modal-view-receipt");
  if (!modal) return;

  const titleEl = document.getElementById("view-receipt-title");
  const refLabel = document.getElementById("view-receipt-ref-label");
  const imgEl = document.getElementById("view-receipt-img");
  const iframeEl = document.getElementById("view-receipt-iframe");
  const fallbackEl = document.getElementById("view-receipt-fallback");
  const dlLink = document.getElementById("view-receipt-download-link");

  if (titleEl) titleEl.textContent = `Payment Receipt: ${filename || 'Document'}`;
  if (refLabel) refLabel.textContent = `Ref: ${reference || 'N/A'}`;

  // Hide all display modes initially
  if (imgEl) imgEl.classList.add("hidden");
  if (iframeEl) iframeEl.classList.add("hidden");
  if (fallbackEl) fallbackEl.classList.add("hidden");

  const ext = (fileUrl || "").split(".").pop().toLowerCase();
  const isImg = ["jpg", "jpeg", "png", "webp", "gif"].includes(ext);
  const isPdf = ext === "pdf";

  if (isImg && imgEl) {
    imgEl.src = fileUrl;
    imgEl.classList.remove("hidden");
  } else if (isPdf && iframeEl) {
    iframeEl.src = fileUrl;
    iframeEl.classList.remove("hidden");
  } else if (fallbackEl) {
    if (dlLink) dlLink.href = fileUrl;
    fallbackEl.classList.remove("hidden");
  }

  modal.classList.remove("hidden");
}
window.openViewReceiptModal = openViewReceiptModal;

function closeViewReceiptModal() {
  const modal = document.getElementById("modal-view-receipt");
  if (modal) modal.classList.add("hidden");
}
window.closeViewReceiptModal = closeViewReceiptModal;

// --- EXECUTIVE CONSOLE: REGISTRATION PAYMENTS QUEUE ---
async function loadPendingRegistrationPayments() {
  const tbody = document.getElementById("table-regpayments-tbody");
  const badge = document.getElementById("tab-regpayments-badge");
  if (!tbody) return;

  tbody.innerHTML = `<tr><td colspan="8" class="p-4 text-center text-slate-400">Loading pending registration fee queue...</td></tr>`;

  try {
    const res = await fetch(`${API_BASE_URL}/admin/pending-registration-payments`);
    if (!res.ok) {
      tbody.innerHTML = `<tr><td colspan="8" class="p-4 text-center text-red-600 font-bold">Failed to load registration queue.</td></tr>`;
      return;
    }
    const data = await res.json();
    const rows = Array.isArray(data) ? data : (data.data || []);

    if (badge) badge.textContent = rows.length;

    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="p-5 text-center text-slate-400 font-medium">No pending registration payments.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows.map(r => {
      const isUploaded = r.registration_verification_status === "RECEIPT_UPLOADED";
      const statusBadge = isUploaded 
        ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-blue-100 text-blue-800">RECEIPT UPLOADED</span>`
        : `<span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-amber-100 text-amber-800">AWAITING RECEIPT</span>`;
      
      const receiptAction = r.registration_receipt_url
        ? `<button type="button" onclick="openViewReceiptModal('${r.registration_receipt_url}', '${r.registration_receipt_filename || 'Receipt'}', '${r.registration_payment_reference || ''}')" class="px-2.5 py-1 rounded-lg bg-indigo-50 border border-indigo-200 text-indigo-700 hover:bg-indigo-100 font-bold text-[10px] flex items-center gap-1">
            <span>📄</span><span>View Proof</span>
           </button>`
        : `<span class="text-[10px] text-slate-400 italic">None</span>`;

      return `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100 text-xs">
          <td class="p-3 font-mono font-bold text-slate-900">${r.member_code}</td>
          <td class="p-3">
            <span class="font-bold text-wmcNavy-950 block">${r.full_name}</span>
            <span class="text-[10px] text-slate-400 font-bold uppercase">${r.contribution_tier} TIER</span>
          </td>
          <td class="p-3 text-slate-600">
            <div>${r.phone || 'No phone'}</div>
            <div class="text-[10px] text-slate-400">${r.email || ''}</div>
          </td>
          <td class="p-3">
            <span class="px-2 py-0.5 rounded text-[10px] font-semibold bg-slate-100 text-slate-700">${(r.registration_payment_method || 'TRANSFER').replace(/_/g, ' ')}</span>
          </td>
          <td class="p-3 font-mono text-slate-700 font-bold">${r.registration_payment_reference || 'N/A'}</td>
          <td class="p-3">${statusBadge}</td>
          <td class="p-3">${receiptAction}</td>
          <td class="p-3 text-right space-x-1.5 whitespace-nowrap">
            <button type="button" onclick="verifyRegistrationPayment(${r.id}, 'APPROVE')" class="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs shadow-sm active:scale-95 transition">
              ✓ Confirm Payment
            </button>
            <button type="button" onclick="verifyRegistrationPayment(${r.id}, 'REJECT')" class="px-2.5 py-1.5 rounded-xl border border-red-200 text-red-600 hover:bg-red-50 font-bold text-xs active:scale-95 transition">
              ✕
            </button>
          </td>
        </tr>
      `;
    }).join("");

  } catch (err) {
    console.error("Error loading pending registration payments:", err);
    tbody.innerHTML = `<tr><td colspan="8" class="p-4 text-center text-red-600">Network error fetching queue.</td></tr>`;
  }
}
window.loadPendingRegistrationPayments = loadPendingRegistrationPayments;

async function verifyRegistrationPayment(memberId, action) {
  const actionLabel = action === "APPROVE" 
    ? "confirm this registration payment (member will remain in KYC queue for General Secretary checklist verification)" 
    : "decline this registration payment";
  if (!confirm(`Are you sure you want to ${actionLabel}?`)) return;

  let notes = "";
  if (action === "REJECT") {
    notes = prompt("Please provide reason for declining (e.g. invalid teller reference, amount mismatch):") || "Declined by Secretariat";
  }

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/members/${memberId}/verify-registration-payment`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: action, notes: notes })
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to process verification.");
    }

    const data = await res.json();
    alert(`✅ ${data.message || 'Payment confirmed successfully!'}`);
    loadPendingRegistrationPayments();
    fetchAllMembers();
  } catch (err) {
    alert(`⚠️ Error: ${err.message || 'Could not verify payment'}`);
  }
}
window.verifyRegistrationPayment = verifyRegistrationPayment;


// =========================================================================
// COOPERATIVE BYE-LAWS & CONSTITUTIONAL VIEWER
// =========================================================================
function openByeLawsModal(targetModule) {
  const modal = document.getElementById("modal-byelaws");
  if (!modal) return;
  modal.classList.remove("hidden");
  document.body.classList.add("overflow-hidden");

  const searchInput = document.getElementById("byelaw-search-input");
  if (searchInput) searchInput.value = "";

  if (targetModule) {
    filterByeLawsModule(targetModule);
  } else {
    filterByeLawsModule("ALL");
  }
}
window.openByeLawsModal = openByeLawsModal;

function closeByeLawsModal() {
  const modal = document.getElementById("modal-byelaws");
  if (!modal) return;
  modal.classList.add("hidden");
  document.body.classList.remove("overflow-hidden");
}
window.closeByeLawsModal = closeByeLawsModal;

function filterByeLawsModule(modCode) {
  document.querySelectorAll(".byelaw-tab-btn").forEach(btn => {
    if (btn.getAttribute("data-mod") === modCode) {
      btn.classList.add("active", "bg-wmcNavy-950", "text-white");
      btn.classList.remove("bg-slate-100", "text-slate-600");
    } else {
      btn.classList.remove("active", "bg-wmcNavy-950", "text-white");
      btn.classList.add("bg-slate-100", "text-slate-600");
    }
  });

  const groups = document.querySelectorAll(".byelaw-module-group");
  groups.forEach(group => {
    if (modCode === "ALL" || group.getAttribute("data-module") === modCode) {
      group.classList.remove("hidden");
    } else {
      group.classList.add("hidden");
    }
  });

  document.querySelectorAll(".byelaw-card").forEach(card => card.classList.remove("hidden"));
}
window.filterByeLawsModule = filterByeLawsModule;

function filterByeLaws(query) {
  const q = (query || "").trim().toLowerCase();
  const cards = document.querySelectorAll(".byelaw-card");
  const groups = document.querySelectorAll(".byelaw-module-group");

  if (!q) {
    cards.forEach(card => card.classList.remove("hidden"));
    const activeTab = document.querySelector(".byelaw-tab-btn.active");
    const modCode = activeTab ? activeTab.getAttribute("data-mod") : "ALL";
    filterByeLawsModule(modCode);
    return;
  }

  groups.forEach(group => group.classList.remove("hidden"));

  cards.forEach(card => {
    const searchMeta = card.getAttribute("data-search") || "";
    const cardText = card.innerText.toLowerCase();
    if (searchMeta.includes(q) || cardText.includes(q)) {
      card.classList.remove("hidden");
    } else {
      card.classList.add("hidden");
    }
  });

  groups.forEach(group => {
    const visibleCards = group.querySelectorAll(".byelaw-card:not(.hidden)");
    if (visibleCards.length === 0) {
      group.classList.add("hidden");
    } else {
      group.classList.remove("hidden");
    }
  });
}
window.filterByeLaws = filterByeLaws;


// =============================================================================
// REMITTANCE RESTRUCTURING: DUES, MULTI-BANK & UNIFIED LEDGER
// =============================================================================
async function loadCooperativeBankAccounts() {
  try {
    const res = await fetch(`${API_BASE_URL}/cooperative-bank-accounts`);
    const data = await res.json();
    if (data.status === "success" && data.data) {
      cachedCoopBankAccounts = data.data;
      renderCooperativeBankAccounts(data.data);
    }
  } catch (err) {
    console.error("Failed to load cooperative bank accounts:", err);
  }
}
window.loadCooperativeBankAccounts = loadCooperativeBankAccounts;

function renderCooperativeBankAccounts(accounts) {
  const cardContainer = document.getElementById("coop-bank-accounts-card-container");
  const modalContainer = document.getElementById("modal-coop-bank-accounts-container");

  if (!accounts || accounts.length === 0) {
    const emptyHtml = `<div class="p-3 bg-slate-50 border border-slate-200 rounded-xl text-slate-500 text-xs">No active cooperative bank accounts configured.</div>`;
    if (cardContainer) cardContainer.innerHTML = emptyHtml;
    if (modalContainer) modalContainer.innerHTML = emptyHtml;
    return;
  }

  let cardHtml = "";
  let modalHtml = "";

  accounts.forEach((acc, idx) => {
    const isPrimaryBadge = acc.is_primary ? `<span class="px-2 py-0.5 rounded text-[10px] font-black uppercase tracking-wider bg-emerald-100 text-emerald-800">Primary Escrow</span>` : "";
    const copyBtnId = `copy-btn-acc-${acc.id}`;
    
    cardHtml += `
      <div class="p-4 rounded-2xl ${acc.is_primary ? 'bg-amber-50/80 border-amber-300' : 'bg-slate-50 border-slate-200'} border text-slate-900 space-y-2">
        <div class="flex justify-between items-start">
          <div>
            <span class="text-[10px] font-bold text-slate-500 uppercase block">${acc.bank_name}</span>
            <span class="font-mono font-black text-base text-slate-900 tracking-wider">${acc.account_number}</span>
          </div>
          <div class="flex items-center gap-1.5">
            ${isPrimaryBadge}
            <button type="button" id="${copyBtnId}" onclick="copyAccountNumberToClipboard('${acc.account_number}', '${copyBtnId}')" class="px-2.5 py-1 rounded-lg bg-white border border-slate-300 hover:bg-slate-100 text-[11px] font-bold text-slate-700 shadow-sm transition active:scale-95 flex items-center gap-1">
              📋 <span>Copy</span>
            </button>
          </div>
        </div>
        <div class="text-[11px] text-slate-600 font-medium">
          <span>Account Name: <strong>${acc.account_name}</strong></span>
          ${acc.sort_code_or_branch ? `<span class="text-slate-400 block text-[10px]">Branch: ${acc.sort_code_or_branch}</span>` : ''}
        </div>
      </div>
    `;

    modalHtml += `
      <div class="p-3 rounded-xl ${acc.is_primary ? 'bg-indigo-50 border-indigo-200' : 'bg-slate-50 border-slate-200'} border text-xs flex items-center justify-between">
        <div>
          <span class="text-[10px] font-bold text-indigo-900 uppercase block">${acc.bank_name}</span>
          <span class="font-mono font-black text-sm text-slate-900">${acc.account_number}</span>
          <span class="text-[10px] text-slate-500 block">${acc.account_name}</span>
        </div>
        <button type="button" id="modal-copy-${acc.id}" onclick="copyAccountNumberToClipboard('${acc.account_number}', 'modal-copy-${acc.id}')" class="px-2.5 py-1 rounded-lg bg-white border border-slate-300 hover:bg-slate-100 text-[10px] font-bold text-slate-700 shadow-sm transition active:scale-95">
          Copy
        </button>
      </div>
    `;
  });

  if (cardContainer) cardContainer.innerHTML = cardHtml;
  if (modalContainer) modalContainer.innerHTML = modalHtml;
}

function copyAccountNumberToClipboard(num, btnId) {
  navigator.clipboard.writeText(num).then(() => {
    const btn = document.getElementById(btnId);
    if (btn) {
      const orig = btn.innerHTML;
      btn.innerHTML = "✓ Copied!";
      btn.classList.add("bg-emerald-100", "text-emerald-800", "border-emerald-300");
      setTimeout(() => {
        btn.innerHTML = orig;
        btn.classList.remove("bg-emerald-100", "text-emerald-800", "border-emerald-300");
      }, 2000);
    }
    showToast(`Account number ${num} copied to clipboard!`, "success");
  }).catch(() => {
    showToast(`Account: ${num}`, "info");
  });
}
window.copyAccountNumberToClipboard = copyAccountNumberToClipboard;

// Admin Management of Bank Accounts
async function loadAdminCooperativeBankAccounts() {
  const tbody = document.getElementById("exec-coop-bank-accounts-tbody");
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-slate-400">Loading bank accounts...</td></tr>`;

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/cooperative-bank-accounts`);
    const data = await res.json();
    if (data.status === "success" && data.data) {
      if (data.data.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-slate-400">No bank accounts configured. Click "+ Add Bank Account" above.</td></tr>`;
        return;
      }
      let html = "";
      data.data.forEach(acc => {
        const isPrimary = acc.is_primary;
        const isActive = acc.is_active;
        html += `
          <tr class="hover:bg-slate-50 transition border-b border-slate-100">
            <td class="p-3 font-bold text-slate-800">${acc.bank_name}</td>
            <td class="p-3 text-slate-600">${acc.account_name}</td>
            <td class="p-3 font-mono font-bold text-slate-900">${acc.account_number}</td>
            <td class="p-3 text-center">
              ${isPrimary ? '<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800 border border-amber-200">Primary Escrow</span>' : '<span class="text-slate-400 text-[10px]">Secondary</span>'}
            </td>
            <td class="p-3 text-center">
              <span class="px-2 py-0.5 rounded text-[10px] font-bold ${isActive ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-500'}">
                ${isActive ? 'Active' : 'Inactive'}
              </span>
            </td>
            <td class="p-3 text-right space-x-1.5">
              ${!isPrimary && isActive ? `<button type="button" onclick="setCoopBankAccountPrimary(${acc.id})" class="text-[11px] font-bold text-amber-700 hover:underline">Set Primary</button>` : ''}
              <button type="button" onclick="toggleCoopBankAccountStatus(${acc.id}, ${!isActive})" class="text-[11px] font-bold ${isActive ? 'text-slate-600 hover:text-slate-800' : 'text-emerald-700 hover:underline'}">
                ${isActive ? 'Disable' : 'Enable'}
              </button>
              ${!isPrimary ? `<button type="button" onclick="deleteCoopBankAccount(${acc.id})" class="text-[11px] font-bold text-rose-600 hover:underline">Delete</button>` : ''}
            </td>
          </tr>
        `;
      });
      tbody.innerHTML = html;
    }
  } catch (err) {
    console.error("Failed to load admin bank accounts:", err);
    tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-rose-500">Error loading bank accounts.</td></tr>`;
  }
}
window.loadAdminCooperativeBankAccounts = loadAdminCooperativeBankAccounts;

function openAddCoopBankAccountModal() {
  const m = document.getElementById("modal-manage-coop-bank-account");
  if (m) m.classList.remove("hidden");
}
window.openAddCoopBankAccountModal = openAddCoopBankAccountModal;

function closeCoopBankAccountModal() {
  const m = document.getElementById("modal-manage-coop-bank-account");
  if (m) m.classList.add("hidden");
}
window.closeCoopBankAccountModal = closeCoopBankAccountModal;

async function handleCoopBankAccountSubmit(e) {
  e.preventDefault();
  const bankName = document.getElementById("coop-bank-name").value.trim();
  const accName = document.getElementById("coop-account-name").value.trim();
  const accNum = document.getElementById("coop-account-num").value.trim();
  const branch = document.getElementById("coop-bank-branch").value.trim();
  const isPrimary = document.getElementById("coop-bank-is-primary").checked;

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/cooperative-bank-accounts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        bank_name: bankName,
        account_name: accName,
        account_number: accNum,
        sort_code_or_branch: branch || null,
        is_primary: isPrimary,
        is_active: true
      })
    });
    const data = await res.json();
    if (res.ok) {
      showToast("Cooperative bank account added successfully!", "success");
      closeCoopBankAccountModal();
      loadAdminCooperativeBankAccounts();
      loadCooperativeBankAccounts();
      document.getElementById("form-manage-coop-bank-account").reset();
    } else {
      showToast(data.detail || "Failed to add bank account", "error");
    }
  } catch (err) {
    console.error("Cooperative bank account submit error:", err);
    showToast("Network error saving bank account: " + (err.message || err), "error");
  }
}
window.handleCoopBankAccountSubmit = handleCoopBankAccountSubmit;

async function setCoopBankAccountPrimary(accId) {
  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/cooperative-bank-accounts/${accId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ is_primary: true })
    });
    if (res.ok) {
      showToast("Primary account updated!", "success");
      loadAdminCooperativeBankAccounts();
      loadCooperativeBankAccounts();
    }
  } catch (err) {
    showToast("Error updating account", "error");
  }
}
window.setCoopBankAccountPrimary = setCoopBankAccountPrimary;

async function toggleCoopBankAccountStatus(accId, newStatus) {
  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/cooperative-bank-accounts/${accId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ is_active: newStatus })
    });
    if (res.ok) {
      showToast("Account status updated!", "success");
      loadAdminCooperativeBankAccounts();
      loadCooperativeBankAccounts();
    }
  } catch (err) {
    showToast("Error updating account", "error");
  }
}
window.toggleCoopBankAccountStatus = toggleCoopBankAccountStatus;

async function deleteCoopBankAccount(accId) {
  if (!confirm("Are you sure you want to delete this bank account?")) return;
  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/cooperative-bank-accounts/${accId}`, {
      method: "DELETE"
    });
    if (res.ok) {
      showToast("Bank account deleted.", "success");
      loadAdminCooperativeBankAccounts();
      loadCooperativeBankAccounts();
    }
  } catch (err) {
    showToast("Error deleting account", "error");
  }
}
window.deleteCoopBankAccount = deleteCoopBankAccount;


// =============================================================================
// COMPULSORY DUES & LEVIES MANAGEMENT (DYNAMIC)
// =============================================================================
async function loadAdminCompulsoryDues() {
  const tbody = document.getElementById("exec-compulsory-dues-tbody");
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="8" class="p-4 text-center text-slate-400">Loading compulsory dues...</td></tr>`;

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/compulsory-dues`);
    const data = await res.json();
    if (data.status === "success" && data.data) {
      if (data.data.length === 0) {
        tbody.innerHTML = `<tr><td colspan="8" class="p-4 text-center text-slate-400">No compulsory dues configured. Click "+ Add Compulsory Due" above.</td></tr>`;
        return;
      }
      let html = "";
      data.data.forEach(due => {
        const isActive = due.status === "ACTIVE";
        html += `
          <tr class="hover:bg-slate-50 transition border-b border-slate-100">
            <td class="p-3">
              <span class="font-bold text-slate-900 block">${due.title}</span>
              <span class="font-mono text-[10px] text-slate-400">${due.ledger_code}</span>
            </td>
            <td class="p-3 font-semibold text-slate-600">${due.levy_type === 'RECURRING_MONTHLY' ? 'Monthly' : 'One-Off'}</td>
            <td class="p-3 text-right font-mono font-bold text-slate-900">${formatNaira(due.billing_amount)}</td>
            <td class="p-3 text-right font-mono text-slate-600">${formatNaira(due.total_billed_sum)}</td>
            <td class="p-3 text-right font-mono font-bold text-emerald-600">${formatNaira(due.total_collected_sum)}</td>
            <td class="p-3 text-right font-mono font-bold ${due.total_arrears_sum > 0 ? 'text-amber-700' : 'text-slate-400'}">${formatNaira(due.total_arrears_sum)}</td>
            <td class="p-3 text-center">
              <span class="px-2 py-0.5 rounded text-[10px] font-bold ${isActive ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-500'}">
                ${due.status}
              </span>
            </td>
            <td class="p-3 text-right space-x-1.5">
              <button type="button" onclick="toggleCompulsoryDueStatus(${due.id}, '${isActive ? 'PAUSED' : 'ACTIVE'}')" class="text-[11px] font-bold ${isActive ? 'text-amber-700 hover:underline' : 'text-emerald-700 hover:underline'}">
                ${isActive ? 'Pause' : 'Activate'}
              </button>
            </td>
          </tr>
        `;
      });
      tbody.innerHTML = html;
    }
  } catch (err) {
    console.error("Failed to load compulsory dues:", err);
    tbody.innerHTML = `<tr><td colspan="8" class="p-4 text-center text-rose-500">Error loading dues.</td></tr>`;
  }
}
window.loadAdminCompulsoryDues = loadAdminCompulsoryDues;

function openAddCompulsoryDueModal() {
  const m = document.getElementById("modal-manage-compulsory-due");
  if (m) m.classList.remove("hidden");
}
window.openAddCompulsoryDueModal = openAddCompulsoryDueModal;

function closeCompulsoryDueModal() {
  const m = document.getElementById("modal-manage-compulsory-due");
  if (m) m.classList.add("hidden");
}
window.closeCompulsoryDueModal = closeCompulsoryDueModal;

async function handleCompulsoryDueSubmit(e) {
  e.preventDefault();
  const title = document.getElementById("compulsory-due-title").value.trim();
  const code = document.getElementById("compulsory-due-code").value.trim();
  const type = document.getElementById("compulsory-due-type").value;
  const amount = parseFloat(document.getElementById("compulsory-due-amount").value);
  const cap = parseFloat(document.getElementById("compulsory-due-cap").value || "0");
  const desc = document.getElementById("compulsory-due-desc").value.trim();

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/compulsory-dues`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        due_code: code,
        title: title,
        description: desc,
        billing_type: type,
        billing_amount: amount,
        target_amount: cap,
        is_mandatory: true
      })
    });
    const data = await res.json();
    if (res.ok) {
      showToast(`Compulsory due '${title}' created and enrolled across all active members!`, "success");
      closeCompulsoryDueModal();
      loadAdminCompulsoryDues();
      document.getElementById("form-manage-compulsory-due").reset();
    } else {
      showToast(data.detail || "Failed to create compulsory due", "error");
    }
  } catch (err) {
    showToast("Network error saving compulsory due", "error");
  }
}
window.handleCompulsoryDueSubmit = handleCompulsoryDueSubmit;

async function toggleCompulsoryDueStatus(dueId, newStatus) {
  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/compulsory-dues/${dueId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: newStatus })
    });
    if (res.ok) {
      showToast(`Due status updated to ${newStatus}`, "success");
      loadAdminCompulsoryDues();
    }
  } catch (err) {
    showToast("Error updating due status", "error");
  }
}
window.toggleCompulsoryDueStatus = toggleCompulsoryDueStatus;


// =============================================================================
// REMITTANCE REDISTRIBUTION / RESHARING
// =============================================================================
let cachedRedistributionData = null;

let cachedGroupedTransactions = [];
let execTxnsSearchTimer = null;

function debounceExecTxnsSearch() {
  clearTimeout(execTxnsSearchTimer);
  execTxnsSearchTimer = setTimeout(() => {
    loadVerifiedRemittancesTable();
  }, 350);
}
window.debounceExecTxnsSearch = debounceExecTxnsSearch;

function isChairmanOrSuperAdmin() {
  if (!currentUser) return false;
  if (currentUser.is_super_admin) return true;
  const roles = new Set(currentUser.roles || []);
  if (currentUser.primary_role) roles.add(currentUser.primary_role);
  return roles.has("PRESIDENT") || roles.has("SUPER_ADMIN");
}
window.isChairmanOrSuperAdmin = isChairmanOrSuperAdmin;

async function loadVerifiedRemittancesTable() {
  const tbody = document.getElementById("exec-verified-remittances-tbody");
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-slate-400">Loading consolidated transactions...</td></tr>`;

  try {
    const searchVal = document.getElementById("exec-txns-search-input") ? document.getElementById("exec-txns-search-input").value.trim() : "";
    const searchParam = searchVal ? `&search=${encodeURIComponent(searchVal)}` : "";
    
    // Request grouped/consolidated transactions (single parent transaction per deposit)
    const res = await authenticatedFetch(`${API_BASE_URL}/transactions?limit=100&consolidated=true${searchParam}`);
    const data = await res.json();
    const txs = Array.isArray(data) ? data : (data.data || []);
    cachedGroupedTransactions = txs;

    if (txs.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-slate-400">No transactions recorded matching query.</td></tr>`;
      return;
    }

    const isChairman = isChairmanOrSuperAdmin();

    let html = "";
    txs.forEach((t, idx) => {
      const amt = parseFloat(t.amount || 0);
      const ref = t.channel_reference || t.group_key || `TXN-${t.id}`;
      const memCode = t.member_code || `ID-${t.member_id}`;
      const memName = t.member_name || "Member";
      const isInflow = t.transaction_type === "CREDIT";

      // Render distribution pill badges
      let distBadges = "";
      if (t.distributions && Array.isArray(t.distributions)) {
        const pills = t.distributions.map(d => {
          const catShort = d.category.replace('_FUND', '').replace('_CAPITAL', '').replace('_FEE', '').replace('_REPAYMENT', '');
          return `<span class="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200 text-[10px] font-mono">${catShort}: ${formatNaira(d.amount)}</span>`;
        });
        distBadges = `<div class="flex flex-wrap gap-1 mt-1 max-w-xs">${pills.join('')}</div>`;
      }

      // Status badge
      const isReversed = t.status === "REVERSED";
      const statusBadge = isReversed
        ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-rose-100 text-rose-800 border border-rose-300">REVERSED</span>`
        : `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 border border-emerald-300">VERIFIED</span>`;

      // Actions: All executives can inspect breakdown; ONLY Chairman can edit/reverse
      let actions = `
        <div class="flex items-center justify-end gap-1.5">
          <button type="button" onclick="openTxnDistributionModal(${idx})" class="px-2.5 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 text-[11px] font-bold transition flex items-center gap-1 active:scale-95" title="Inspect itemized breakdown">
            <span>📊</span><span>Breakdown</span>
          </button>
      `;

      if (isChairman && !isReversed) {
        actions += `
          <button type="button" onclick="openEditGroupedTxnModal(${idx})" class="px-2.5 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 text-[11px] font-bold transition flex items-center gap-1 active:scale-95" title="Chairman: Modify payment (date, amount, type &amp; allocation) via reverse &amp; repost">
            <span>✏️</span><span>Modify</span>
          </button>
          <button type="button" onclick="promptReverseGroupedTxn(${idx})" class="px-2.5 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-[11px] font-bold transition flex items-center gap-1 active:scale-95" title="Chairman: Reverse/Delete Transaction">
            <span>🗑️</span><span>Reverse</span>
          </button>
        `;
      } else if (!isChairman) {
        actions += `
          <span class="text-[10px] text-slate-400 font-semibold italic ml-1">Read-Only</span>
        `;
      }

      actions += `</div>`;

      html += `
        <tr class="hover:bg-slate-50 transition border-b border-slate-100 ${isReversed ? 'opacity-60 bg-slate-50/50' : ''}">
          <td class="p-3">
            <span class="font-mono font-bold text-slate-900 block text-xs">${ref}</span>
            <span class="text-[10px] text-slate-400">${t.transaction_date ? String(t.transaction_date).substring(0, 16) : ''}</span>
          </td>
          <td class="p-3">
            <span class="font-bold text-slate-800 block">${memName}</span>
            <span class="font-mono text-[10px] text-slate-500">${memCode}</span>
          </td>
          <td class="p-3 text-slate-700 text-xs">
            <span class="font-semibold block">${t.payment_method || 'BANK_TRANSFER'}</span>
            <span class="text-[10px] font-bold uppercase tracking-wider ${isInflow ? 'text-emerald-700' : 'text-rose-700'}">${t.transaction_type}</span>
          </td>
          <td class="p-3 text-right font-mono font-black ${isInflow ? 'text-emerald-700' : 'text-rose-700'} text-sm">
            ${formatNaira(amt)}
          </td>
          <td class="p-3">
            ${distBadges}
          </td>
          <td class="p-3 text-center">
            ${statusBadge}
          </td>
          <td class="p-3 text-right">
            ${actions}
          </td>
        </tr>
      `;
    });

    tbody.innerHTML = html;
  } catch (err) {
    console.error("Failed to load verified transactions:", err);
    tbody.innerHTML = `<tr><td colspan="7" class="p-6 text-center text-rose-500">Error loading verified transactions.</td></tr>`;
  }
}
window.loadVerifiedRemittancesTable = loadVerifiedRemittancesTable;

// Drill-down Modal: Itemized Distribution Inspector
function openTxnDistributionModal(idx) {
  const t = cachedGroupedTransactions[idx];
  if (!t) return;

  const modal = document.getElementById("modal-view-txn-distribution");
  if (!modal) return;

  document.getElementById("modal-dist-ref").textContent = t.channel_reference || t.group_key;
  document.getElementById("modal-dist-member").textContent = `${t.member_name} (${t.member_code})`;
  document.getElementById("modal-dist-channel").textContent = `${t.payment_method} (${t.transaction_type})`;
  document.getElementById("modal-dist-amount").textContent = formatNaira(t.amount);

  const tbody = document.getElementById("modal-dist-tbody");
  const isChairman = isChairmanOrSuperAdmin();

  if (t.distributions && t.distributions.length > 0) {
    tbody.innerHTML = t.distributions.map(d => {
      const editBtn = isChairman && d.status !== 'REVERSED'
        ? `<button type="button" onclick="closeTxnDistributionModal(); openEditSubTxnModal(${d.id}, '${d.ref}', ${d.amount}, '${(d.narration || '').replace(/'/g, '')}', '${d.category}', '${t.member_name.replace(/'/g, '')}')" class="px-2 py-0.5 text-[10px] rounded bg-amber-50 border border-amber-200 text-amber-800 font-bold hover:bg-amber-100">✏️ Edit Row</button>`
        : `<span class="text-[10px] text-slate-400 font-mono">${d.status}</span>`;

      return `
        <tr class="hover:bg-slate-50 border-b border-slate-100">
          <td class="p-2.5 font-bold text-slate-800">${d.category}</td>
          <td class="p-2.5 font-mono text-[11px] text-slate-500">${d.ref}</td>
          <td class="p-2.5 text-right font-mono font-bold text-emerald-700">${formatNaira(d.amount)}</td>
          <td class="p-2.5 text-center">${editBtn}</td>
        </tr>
      `;
    }).join("");
  } else {
    tbody.innerHTML = `<tr><td colspan="4" class="p-3 text-center text-slate-400">Single ledger transaction (no sub-split).</td></tr>`;
  }

  modal.classList.remove("hidden");
}
window.openTxnDistributionModal = openTxnDistributionModal;

function closeTxnDistributionModal() {
  const modal = document.getElementById("modal-view-txn-distribution");
  if (modal) modal.classList.add("hidden");
}
window.closeTxnDistributionModal = closeTxnDistributionModal;

// Chairman Single Row Edit Modal
function openEditSubTxnModal(id, ref, amount, narration, category, memberName) {
  const modal = document.getElementById("modal-edit-transaction");
  if (!modal) return;

  document.getElementById("edit-txn-id").value = id;
  document.getElementById("edit-txn-ref").textContent = ref;
  document.getElementById("edit-txn-member").textContent = memberName;
  document.getElementById("edit-txn-category").textContent = category;
  document.getElementById("edit-txn-amount").value = amount;
  document.getElementById("edit-txn-narration").value = narration || `Corrected by Chairman`;

  modal.classList.remove("hidden");
}
window.openEditSubTxnModal = openEditSubTxnModal;

// Chairman Full Modification: reopens the complete Simplified Remittance modal (reverse & repost),
// pre-filled with this remittance's source, type, date, member, amount and existing bucket allocations.
function openEditGroupedTxnModal(idx) {
  const t = cachedGroupedTransactions[idx];
  if (!t) return;

  if (!isChairmanOrSuperAdmin()) {
    showToast("Only the Chairman / President can modify payments.", "error");
    return;
  }
  if (t.status === "REVERSED") {
    showToast("This payment is already reversed and cannot be modified.", "error");
    return;
  }

  const catKeyMap = {
    DISCIPLINARY_FINE: "fines",
    FINE: "fines",
    FINES: "fines",
    REGISTRATION_FEE: "registration_fee",
    REGISTRATION: "registration_fee",
    LOAN_REPAYMENT: "loan_repayment",
    LOAN: "loan_repayment",
    WELFARE_FUND: "welfare",
    WELFARE: "welfare",
    ADMINISTRATIVE_LEVY: "admin_levies",
    ADMIN_LEVY: "admin_levies",
    SHARE_CAPITAL: "shares",
    SHARES: "shares",
    SAVINGS: "savings",
    REGULAR_SAVINGS: "savings",
    TARGET_SAVINGS: "target_savings"
  };

  const allocations = {};
  if (t.distribution && typeof t.distribution === "object") {
    Object.assign(allocations, t.distribution);
  }
  (t.distributions || []).forEach(d => {
    const rawCat = String(d.category || d.ledger_category || "").toUpperCase().trim();
    const key = catKeyMap[rawCat] || rawCat.toLowerCase();
    if (key) allocations[key] = (allocations[key] || 0) + parseFloat(d.amount || 0);
  });

  let source = "Polaris Bank Limited - 1140591312";
  if ((t.payment_method || "").toUpperCase().includes("INTERNAL")) {
    source = "INTERNAL_TRANSFER";
  }

  const groupRef = t.channel_reference || t.group_key || `TXN-${t.id}`;

  openSimplifiedRemittanceModal({
    modify_mode: true,
    group_ref: groupRef,
    member_id: t.member_id,
    member_name: t.member_name,
    member_code: t.member_code,
    amount: parseFloat(t.amount || 0),
    payment_date: t.transaction_date,
    payment_reference: groupRef,
    narration: t.narration,
    transaction_type: t.transaction_type || "CREDIT",
    source: source,
    allocations: allocations
  });
}
window.openEditGroupedTxnModal = openEditGroupedTxnModal;

function closeEditTransactionModal() {
  const modal = document.getElementById("modal-edit-transaction");
  if (modal) modal.classList.add("hidden");
}
window.closeEditTransactionModal = closeEditTransactionModal;

async function handleEditTransactionSubmit(e) {
  e.preventDefault();
  const id = document.getElementById("edit-txn-id").value;
  const amount = parseFloat(document.getElementById("edit-txn-amount").value);
  const narration = document.getElementById("edit-txn-narration").value.trim();
  const saveBtn = document.getElementById("btn-save-edit-txn");

  if (!id || isNaN(amount) || amount < 0) {
    alert("Please provide a valid transaction amount.");
    return;
  }

  try {
    saveBtn.disabled = true;
    saveBtn.textContent = "Saving...";

    const res = await authenticatedFetch(`${API_BASE_URL}/transactions/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ amount: amount, narration: narration })
    });
    const d = await res.json();

    if (res.ok) {
      showToast("Transaction updated successfully by Chairman!", "success");
      closeEditTransactionModal();
      loadVerifiedRemittancesTable();
    } else {
      showToast(d.detail || "Failed to update transaction", "error");
    }
  } catch (err) {
    showToast("Network error modifying transaction.", "error");
  } finally {
    saveBtn.disabled = false;
    saveBtn.textContent = "Save Modifications";
  }
}
window.handleEditTransactionSubmit = handleEditTransactionSubmit;

// Chairman Reversal Handler
async function promptReverseGroupedTxn(idx) {
  const t = cachedGroupedTransactions[idx];
  if (!t) return;

  const reason = prompt(`[CHAIRMAN OVERRIDE]\n\nAre you sure you want to REVERSE transaction '${t.channel_reference || t.group_key}' for ${t.member_name} (Total: ${formatNaira(t.amount)})?\n\nThis will subtract the funds from the member's live account balances and log to the audit trail.\n\nPlease type the audit reason:`);
  
  if (!reason || reason.trim().length < 3) {
    if (reason !== null) alert("Reversal cancelled: A valid audit reason is required.");
    return;
  }

  try {
    // Reverse all child distributions belonging to this group
    const items = (t.distributions && t.distributions.length > 0) ? t.distributions : [{ id: t.id }];
    
    let successCount = 0;
    for (const it of items) {
      const res = await authenticatedFetch(`${API_BASE_URL}/transactions/${it.id}`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reason: reason.trim() })
      });
      if (res.ok) successCount++;
    }

    if (successCount > 0) {
      showToast(`Successfully reversed ${successCount} transaction ledger line(s)!`, "success");
      loadVerifiedRemittancesTable();
      if (currentUser) {
        loadMemberUnifiedLedger(currentUser.id);
      }
    } else {
      showToast("Could not complete reversal. Check permissions.", "error");
    }
  } catch (err) {
    showToast("Network error executing reversal.", "error");
  }
}
window.promptReverseGroupedTxn = promptReverseGroupedTxn;
window.loadVerifiedRemittancesTable = loadVerifiedRemittancesTable;

async function prepareAndOpenRedistribution(ref, memberCode, memberName, totalPaid, memberId) {
  // Fetch unified ledger to find distribution id
  let distId = 1;
  let alloc = { savings: totalPaid, shares: 0, welfare: 0, admin: 0, loan: 0, fines: 0 };

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/members/${memberId}/unified-ledger`);
    const d = await res.json();
    if (d.status === "success" && d.data && d.data.entries) {
      const match = d.data.entries.find(e => e.transaction_ref === ref || e.channel_reference === ref);
      if (match && match.distribution) {
        distId = match.distribution.distribution_id;
        alloc = {
          savings: match.distribution.savings || 0,
          shares: match.distribution.shares || 0,
          welfare: match.distribution.welfare || 0,
          admin: match.distribution.admin_levy || 0,
          loan: match.distribution.loan || 0,
          fines: match.distribution.fines || 0
        };
      }
    }
  } catch (e) {
    console.warn("Could not fetch detailed split, defaulting to total paid:", e);
  }

  document.getElementById("redist-dist-id").value = distId;
  document.getElementById("redist-target-total").value = totalPaid;
  document.getElementById("redist-member-label").textContent = `${memberName} (${memberCode})`;
  document.getElementById("redist-ref-label").textContent = ref;
  document.getElementById("redist-total-received").textContent = formatNaira(totalPaid);

  document.getElementById("redist-savings").value = alloc.savings;
  document.getElementById("redist-shares").value = alloc.shares;
  document.getElementById("redist-welfare").value = alloc.welfare;
  document.getElementById("redist-admin").value = alloc.admin;
  document.getElementById("redist-loan").value = alloc.loan;
  document.getElementById("redist-fines").value = alloc.fines;
  document.getElementById("redist-reason").value = "";

  calculateRedistributionMath();
  const m = document.getElementById("modal-redistribute-remittance");
  if (m) m.classList.remove("hidden");
}
window.prepareAndOpenRedistribution = prepareAndOpenRedistribution;

function closeRedistributeRemittanceModal() {
  const m = document.getElementById("modal-redistribute-remittance");
  if (m) m.classList.add("hidden");
}
window.closeRedistributeRemittanceModal = closeRedistributeRemittanceModal;

function calculateRedistributionMath() {
  const target = parseFloat(document.getElementById("redist-target-total").value || "0");
  const sav = parseFloat(document.getElementById("redist-savings").value || "0");
  const shr = parseFloat(document.getElementById("redist-shares").value || "0");
  const wlf = parseFloat(document.getElementById("redist-welfare").value || "0");
  const adm = parseFloat(document.getElementById("redist-admin").value || "0");
  const lon = parseFloat(document.getElementById("redist-loan").value || "0");
  const fin = parseFloat(document.getElementById("redist-fines").value || "0");

  const currentSum = Math.round((sav + shr + wlf + adm + lon + fin) * 100) / 100;
  const diff = Math.round((currentSum - target) * 100) / 100;

  const fb = document.getElementById("redist-math-feedback");
  const btn = document.getElementById("btn-submit-redistribution");

  if (Math.abs(diff) <= 0.01) {
    fb.className = "p-3 rounded-xl text-xs font-bold text-center bg-emerald-50 text-emerald-800 border border-emerald-200";
    fb.textContent = `✓ Sum: ${formatNaira(currentSum)} / ${formatNaira(target)} (Balanced)`;
    if (btn) btn.disabled = false;
  } else if (diff > 0) {
    fb.className = "p-3 rounded-xl text-xs font-bold text-center bg-rose-50 text-rose-800 border border-rose-200";
    fb.textContent = `⚠ Over-allocated by +${formatNaira(diff)} (Sum: ${formatNaira(currentSum)} | Expected: ${formatNaira(target)})`;
    if (btn) btn.disabled = true;
  } else {
    fb.className = "p-3 rounded-xl text-xs font-bold text-center bg-amber-50 text-amber-800 border border-amber-200";
    fb.textContent = `⚠ Under-allocated by ${formatNaira(Math.abs(diff))} (Sum: ${formatNaira(currentSum)} | Expected: ${formatNaira(target)})`;
    if (btn) btn.disabled = true;
  }
}
window.calculateRedistributionMath = calculateRedistributionMath;

async function handleRedistributeRemittanceSubmit(e) {
  e.preventDefault();
  const distId = document.getElementById("redist-dist-id").value;
  const sav = parseFloat(document.getElementById("redist-savings").value || "0");
  const shr = parseFloat(document.getElementById("redist-shares").value || "0");
  const wlf = parseFloat(document.getElementById("redist-welfare").value || "0");
  const adm = parseFloat(document.getElementById("redist-admin").value || "0");
  const lon = parseFloat(document.getElementById("redist-loan").value || "0");
  const fin = parseFloat(document.getElementById("redist-fines").value || "0");
  const reason = document.getElementById("redist-reason").value.trim();

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/admin/remittances/${distId}/redistribute`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        new_allocations: {
          allocated_savings: sav,
          allocated_shares: shr,
          allocated_welfare: wlf,
          allocated_admin_levy: adm,
          allocated_loan: lon,
          allocated_fines: fin,
          allocated_targets: 0
        },
        reason: reason
      })
    });
    const data = await res.json();
    if (res.ok) {
      showToast("Payment successfully redistributed across member accounts!", "success");
      closeRedistributeRemittanceModal();
      loadVerifiedRemittancesTable();
      if (currentUser) {
        loadMemberUnifiedLedger(currentUser.id);
        loadMemberCurrentPaymentAdvice(currentUser.id);
      }
    } else {
      showToast(data.detail || "Redistribution failed", "error");
    }
  } catch (err) {
    showToast("Network error submitting redistribution", "error");
  }
}
window.handleRedistributeRemittanceSubmit = handleRedistributeRemittanceSubmit;


// =============================================================================
// SINGLE UNIFIED MEMBER LEDGER
// =============================================================================
async function loadMemberUnifiedLedger(memberId) {
  const mId = memberId || (currentUser ? currentUser.id : null);
  if (!mId) return;

  const tbody = document.getElementById("unified-ledger-tbody");
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-slate-400">Loading consolidated member ledger...</td></tr>`;

  try {
    const res = await authenticatedFetch(`${API_BASE_URL}/members/${mId}/unified-ledger`);
    const data = await res.json();

    if (data.status === "success" && data.data) {
      const { balances, entries } = data.data;

      // Update balance strip
      if (balances) {
        const setBal = (id, val) => {
          const el = document.getElementById(id);
          if (el) el.textContent = formatNaira(val);
        };
        setBal("uni-bal-savings", balances.savings);
        setBal("uni-bal-shares", balances.shares);
        setBal("uni-bal-welfare", balances.welfare);
        setBal("uni-bal-targets", balances.targets);
        setBal("uni-bal-loan", balances.active_loan);
        setBal("uni-bal-dues-arrears", balances.admin_dues_arrears);
        setBal("uni-bal-net-equity", balances.net_equity);
      }

      if (!entries || entries.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-slate-400">No transactions recorded in your ledger yet.</td></tr>`;
        return;
      }

      let html = "";
      entries.forEach(it => {
        const isInflow = it.direction === "INFLOW";
        const amt = parseFloat(it.amount || 0);

        let splitBadges = "";
        if (it.distribution) {
          const d = it.distribution;
          const pills = [];
          if (d.registration > 0) pills.push(`Registration: ${formatNaira(d.registration)}`);
          if (d.welfare > 0) pills.push(`Welfare: ${formatNaira(d.welfare)}`);
          if (d.shares > 0) pills.push(`Shares: ${formatNaira(d.shares)}`);
          if (d.savings > 0) pills.push(`Savings: ${formatNaira(d.savings)}`);
          if (d.admin_levy > 0) pills.push(`Dev Due: ${formatNaira(d.admin_levy)}`);
          if (d.loan > 0) pills.push(`Loan: ${formatNaira(d.loan)}`);
          if (d.fines > 0) pills.push(`Fines: ${formatNaira(d.fines)}`);
          if (d.targets > 0) pills.push(`Target: ${formatNaira(d.targets)}`);
          splitBadges = `<div class="flex flex-wrap gap-1 mt-1 text-[10px] text-slate-600">${pills.map(p => `<span class="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-100">${p}</span>`).join('')}</div>`;
        }

        const statusBadge = it.status === 'VERIFIED'
          ? '<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 text-emerald-800">Verified</span>'
          : '<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">Pending Review</span>';

        html += `
          <tr class="hover:bg-slate-50 transition border-b border-slate-100">
            <td class="p-3">
              <span class="font-mono font-bold text-slate-900 block text-xs">${it.transaction_ref}</span>
              <span class="text-[10px] text-slate-400">${it.date || ''}</span>
            </td>
            <td class="p-3">
              <span class="px-2 py-0.5 rounded text-[10px] font-black uppercase tracking-wider ${isInflow ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}">
                ${it.direction}
              </span>
            </td>
            <td class="p-3 text-slate-600 font-semibold text-xs">${it.channel}</td>
            <td class="p-3 text-right font-mono font-bold ${isInflow ? 'text-emerald-700' : 'text-slate-300'}">
              ${isInflow ? formatNaira(amt) : '—'}
            </td>
            <td class="p-3 text-right font-mono font-bold ${!isInflow ? 'text-rose-700' : 'text-slate-300'}">
              ${!isInflow ? formatNaira(amt) : '—'}
            </td>
            <td class="p-3">
              <span class="text-xs font-medium text-slate-800 block">${it.narration || it.category}</span>
              ${splitBadges}
            </td>
            <td class="p-3 text-center">${statusBadge}</td>
          </tr>
        `;
      });
      tbody.innerHTML = html;
    }
  } catch (err) {
    console.error("Failed to load member unified ledger:", err);
    tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-rose-500">Error loading ledger.</td></tr>`;
  }
}
window.loadMemberUnifiedLedger = loadMemberUnifiedLedger;



// EXPLICIT WINDOW BINDINGS FOR EXECUTIVE & MODAL ACTIONS
window.openAdminAddMemberModal = typeof openAdminAddMemberModal !== "undefined" ? openAdminAddMemberModal : () => {};
window.closeAdminAddMemberModal = typeof closeAdminAddMemberModal !== "undefined" ? closeAdminAddMemberModal : () => {};
window.openAdminEditMemberModal = typeof openAdminEditMemberModal !== "undefined" ? openAdminEditMemberModal : () => {};
window.closeAdminEditMemberModal = typeof closeAdminEditMemberModal !== "undefined" ? closeAdminEditMemberModal : () => {};
window.openAdminResetPasswordModal = typeof openAdminResetPasswordModal !== "undefined" ? openAdminResetPasswordModal : () => {};
window.closeAdminResetPasswordModal = typeof closeAdminResetPasswordModal !== "undefined" ? closeAdminResetPasswordModal : () => {};
window.confirmAdminResetPassword = typeof confirmAdminResetPassword !== "undefined" ? confirmAdminResetPassword : () => {};
window.openAdminMemberFinancialHealth = typeof openAdminMemberFinancialHealth !== "undefined" ? openAdminMemberFinancialHealth : () => {};
window.closeAdminFinancialHealthModal = typeof closeAdminFinancialHealthModal !== "undefined" ? closeAdminFinancialHealthModal : () => {};
window.openApplicantDossier = typeof openApplicantDossier !== "undefined" ? openApplicantDossier : () => {};
window.closeApplicantDossier = typeof closeApplicantDossier !== "undefined" ? closeApplicantDossier : () => {};
window.closeApplicantDossierModal = typeof closeApplicantDossier !== "undefined" ? closeApplicantDossier : () => {};
window.switchExecutiveDesk = typeof switchExecutiveDesk !== "undefined" ? switchExecutiveDesk : () => {};
window.activateExecutiveSubtab = typeof activateExecutiveSubtab !== "undefined" ? activateExecutiveSubtab : () => {};
window.switchExecutiveTab = typeof switchExecutiveTab !== "undefined" ? switchExecutiveTab : () => {};
window.loadExecMembersRegistry = typeof loadExecMembersRegistry !== "undefined" ? loadExecMembersRegistry : () => {};
window.confirmResetDatabase = typeof confirmResetDatabase !== "undefined" ? confirmResetDatabase : () => {};
window.confirmSeedDatabase = typeof confirmSeedDatabase !== "undefined" ? confirmSeedDatabase : () => {};
window.openLoginModal = typeof openLoginModal !== "undefined" ? openLoginModal : () => {};
window.closeLoginModal = typeof closeLoginModal !== "undefined" ? closeLoginModal : () => {};
window.openRegistrationModal = typeof openRegistrationModal !== "undefined" ? openRegistrationModal : () => {};
window.closeRegistrationModal = typeof closeRegistrationModal !== "undefined" ? closeRegistrationModal : () => {};
window.openContributionModal = typeof openContributionModal !== "undefined" ? openContributionModal : () => {};
window.closeContributionModal = typeof closeContributionModal !== "undefined" ? closeContributionModal : () => {};
window.handleLogout = typeof handleLogout !== "undefined" ? handleLogout : () => {};
window.navigateTo = typeof navigateTo !== "undefined" ? navigateTo : () => {};
window.navigateToPage = typeof navigateTo !== "undefined" ? navigateTo : () => {};


// =============================================================================
// PREFERRED MONTHLY SAVINGS MODAL & HANDLERS
// =============================================================================

function openUpdateSavingsModal() {
  const modal = document.getElementById("modal-update-preferred-savings");
  if (!modal) return;
  
  const currentPref = (currentUser && currentUser.preferred_monthly_savings != null && currentUser.preferred_monthly_savings > 0)
    ? currentUser.preferred_monthly_savings
    : (cachedCurrentAdvice && cachedCurrentAdvice.breakdown && cachedCurrentAdvice.breakdown.regular_savings ? cachedCurrentAdvice.breakdown.regular_savings.expected : 20000);

  const baseline = 20000;
  const baseEl = document.getElementById("pref-savings-baseline-display");
  if (baseEl) baseEl.textContent = formatAdviceNaira(baseline);

  const curEl = document.getElementById("pref-savings-current-display");
  if (curEl) {
    if (currentUser && currentUser.preferred_monthly_savings && currentUser.preferred_monthly_savings > 0) {
      curEl.textContent = formatAdviceNaira(currentUser.preferred_monthly_savings);
    } else {
      curEl.textContent = `Tier Baseline (${formatAdviceNaira(baseline)})`;
    }
  }

  const input = document.getElementById("input-preferred-savings");
  if (input) {
    input.value = currentPref;
    input.disabled = false;
  }

  const check = document.getElementById("check-reset-savings-baseline");
  if (check) check.checked = false;

  modal.classList.remove("hidden");
  modal.style.display = "flex";
}

function closeUpdateSavingsModal() {
  const modal = document.getElementById("modal-update-preferred-savings");
  if (modal) {
    modal.classList.add("hidden");
    modal.style.display = "none";
  }
}

function toggleResetSavingsBaseline(isReset) {
  const input = document.getElementById("input-preferred-savings");
  if (!input) return;
  if (isReset) {
    input.value = 20000;
    input.disabled = true;
  } else {
    input.disabled = false;
  }
}

async function handleUpdatePreferredSavingsSubmit(e) {
  if (e) e.preventDefault();
  if (!currentUser || !currentUser.id) {
    showToast("Please sign in to update your savings advice.", "warning");
    return;
  }

  const isReset = document.getElementById("check-reset-savings-baseline")?.checked;
  const inputVal = document.getElementById("input-preferred-savings")?.value;
  let newAmount = isReset ? null : parseFloat(inputVal);

  if (!isReset && (isNaN(newAmount) || newAmount < 0)) {
    showToast("Please enter a valid savings amount.", "error");
    return;
  }

  const btn = document.getElementById("btn-submit-preferred-savings");
  const origText = btn ? btn.innerHTML : "";
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span>⏳</span><span>Updating...</span>`;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/members/${currentUser.id}/preferred-savings`, {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        "Authorization": `Bearer ${sessionStorage.getItem("wmc_token") || localStorage.getItem("wmc_token") || ""}`
      },
      body: JSON.stringify({
        preferred_monthly_savings: isReset ? null : newAmount
      })
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || data.error || "Failed to update savings advice.");
    }

    // Update currentUser in memory & localStorage
    currentUser.preferred_monthly_savings = data.preferred_monthly_savings;
    try {
      const stored = localStorage.getItem("wmc_user");
      if (stored) {
        const u = JSON.parse(stored);
        u.preferred_monthly_savings = data.preferred_monthly_savings;
        localStorage.setItem("wmc_user", JSON.stringify(u));
      }
    } catch (_) {}

    closeUpdateSavingsModal();
    showToast(
      data.preferred_monthly_savings 
        ? `Monthly regular savings updated to ${formatAdviceNaira(data.preferred_monthly_savings)}.`
        : "Monthly savings reset to standard tier baseline.",
      "success"
    );

    // Refresh payment advice immediately
    await loadMemberCurrentPaymentAdvice(currentUser.id);

  } catch (err) {
    console.error("Error updating preferred savings:", err);
    showToast(err.message || "Failed to update savings advice.", "error");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = origText;
    }
  }
}


// =============================================================================
// STATUTORY REPORTING & COOPERATIVE DATA BACKUP PORTAL (13 OFFICIAL REPORTS)
// =============================================================================

var REPORT_SCHEMAS = {
  "MEMBER_REGISTER": {
    number: 1,
    title: "Membership Register",
    category: "Membership & Governance",
    description: "Full member roster with KYC, next of kin, employment, and status.",
    filters: ["status"]
  },
  "TRANSACTION_JOURNAL": {
    number: 2,
    title: "Transaction Journal & Audit Trail",
    category: "Audit & Compliance",
    description: "Chronological audit trail of all transactions with bank references and verifier.",
    filters: ["date_range", "status"]
  },
  "REMITTANCE_RECORD": {
    number: 3,
    title: "Consolidated Payment Schedule",
    category: "Treasury & Payments",
    description: "Multi-member payment batch across monthly savings, share capital, and admin fees.",
    filters: ["date_range", "status"]
  },
  "DEDUCTION_SCHEDULE": {
    number: 4,
    title: "Monthly Contribution & Deduction Schedule",
    category: "Savings & Payroll",
    description: "Monthly member payment and deduction breakdown.",
    filters: ["month_year", "status", "hide_zero_cols", "zero_balances"]
  },
  "PAYMENT_ADVICE": {
    number: 5,
    title: "Payment Advice Register",
    category: "Treasury & Billing",
    description: "Issued monthly payment notices with breakdown of savings, shares, dues, and loans.",
    filters: ["date_range", "member_id", "status"]
  },
  "DAILY_TRANSACTIONS": {
    number: 6,
    title: "Daily Cash Book & Transaction Audit",
    category: "Cash & Treasury",
    description: "Granular day-to-day cash receipts and outflows with cashier and counterparty details.",
    filters: ["date_range", "status"]
  },
  "ACCOUNT_STATEMENT": {
    number: 7,
    title: "Member Account Statement (Passbook)",
    category: "Member Statements",
    description: "Official statement showing savings, share capital, loan account, and running balances.",
    filters: ["date_range", "member_id"]
  },
  "LOAN_AGING": {
    number: 8,
    title: "Loan Portfolio & Aging Analysis",
    category: "Credit & Risk Management",
    description: "Outstanding loans, principal withdrawn, repaid amounts, arrears, and aging buckets (0-30, 31-60, 61-90, 90+ days).",
    filters: ["as_at_date", "loan_product", "status"]
  },
  "MEMBER_BALANCES": {
    number: 9,
    title: "Member Balances Summary Schedule",
    category: "Member Balances",
    description: "Cross-sectional snapshot of all members' total savings, shares, active loan liabilities, and net equity.",
    filters: ["as_at_date", "zero_balances"]
  },
  "MONTHLY_SUMMARY": {
    number: 10,
    title: "Monthly Cash Inflow & Outflow Analysis",
    category: "Financial Summaries",
    description: "Month-by-month summary of total collections, loan withdrawals, repayments, fees, and net cash flow.",
    filters: ["date_range"]
  },
  "TRIAL_BALANCE": {
    number: 11,
    title: "General Ledger Trial Balance",
    category: "Financial Accounting",
    description: "Double-entry accounting trial balance verifying debit/credit equality across all Chart of Accounts categories.",
    filters: ["as_at_date"]
  },
  "BALANCE_SHEET": {
    number: 12,
    title: "Statement of Financial Position (Balance Sheet)",
    category: "Financial Accounting",
    description: "Assets, Liabilities, and Members' Equity in full compliance with Lagos State Cooperative Societies Law.",
    filters: ["as_at_date"]
  },
  "ACCOUNTING_PACK": {
    number: 13,
    title: "Master Accounting & Audit Pack (10-Tab Excel)",
    category: "Master Audit Pack",
    description: "Complete cooperative data backup and regulatory audit pack in an all-in-one 10-tab Excel workbook.",
    filters: ["as_at_date", "include_journal"]
  }
};

var currentStatutoryReportData = null;
var activeReportRows = [];
var isReportPortalInitialized = false;

function getCoopToken() {
  return localStorage.getItem("wmc_token") || localStorage.getItem("token") || localStorage.getItem("wbmf_session_token") || "";
}

function formatReportCurrency(val) {
  if (val === null || val === undefined || val === "") return "₦0.00";
  var num = typeof val === "number" ? val : parseFloat(String(val).replace(/[^0-9.-]/g, ""));
  if (isNaN(num)) return "₦0.00";
  return "₦" + num.toLocaleString("en-NG", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function initReportPortal() {
  if (!isReportPortalInitialized) {
    var today = new Date().toISOString().split("T")[0];
    var asAtInput = document.getElementById("report-filter-as-at-date");
    if (asAtInput && !asAtInput.value) {
      asAtInput.value = today;
    }
    
    var startInput = document.getElementById("report-filter-start-date");
    if (startInput && !startInput.value) {
      startInput.value = "2026-01-01";
    }
    
    var endInput = document.getElementById("report-filter-end-date");
    if (endInput && !endInput.value) {
      endInput.value = today;
    }

    var now = new Date();
    var moSel = document.getElementById("report-filter-month");
    if (moSel && !moSel.value) moSel.value = String(now.getMonth() + 1);
    var yrSel = document.getElementById("report-filter-year");
    if (yrSel && !yrSel.value) yrSel.value = String(now.getFullYear());

    populateReportMemberDropdown();
    isReportPortalInitialized = true;
  }

  onReportTypeChanged();
  generateReportPreview();
}
window.initReportPortal = initReportPortal;

async function populateReportMemberDropdown() {
  var sel = document.getElementById("report-filter-member");
  if (!sel) return;
  try {
    var rawRes = await authenticatedFetch(API_BASE_URL + "/admin/members");
    if (!rawRes.ok) return;
    var res = await rawRes.json();
    if (res && res.members && Array.isArray(res.members)) {
      var currentVal = sel.value;
      sel.innerHTML = '<option value="">All Members</option>' + res.members.map(function(m) {
        var name = (m.first_name || "") + " " + (m.last_name || "");
        var code = m.member_code || ("WMC-" + m.id);
        return '<option value="' + m.id + '">' + code + ' — ' + name.trim() + '</option>';
      }).join("");
      if (currentVal) sel.value = currentVal;
    }
  } catch (err) {
    console.warn("[REPORT PORTAL] Member dropdown notice:", err);
  }
}

function onReportTypeChanged() {
  var sel = document.getElementById("report-select-type");
  if (!sel) return;
  var rtype = sel.value;
  var schema = REPORT_SCHEMAS[rtype] || REPORT_SCHEMAS["MEMBER_BALANCES"];

  // Update Description Strip
  var descEl = document.getElementById("report-description-text");
  if (descEl) descEl.textContent = schema.description;
  var catBadge = document.getElementById("report-category-badge");
  if (catBadge) catBadge.textContent = schema.category;

  var filters = schema.filters || [];

  // Toggle Date Range
  var hasDateRange = filters.indexOf("date_range") !== -1;
  var grpStart = document.getElementById("filter-group-start-date");
  var grpEnd = document.getElementById("filter-group-end-date");
  if (grpStart) grpStart.classList.toggle("hidden", !hasDateRange);
  if (grpEnd) grpEnd.classList.toggle("hidden", !hasDateRange);

  // Toggle As At Date
  var hasAsAt = filters.indexOf("as_at_date") !== -1;
  var grpAsAt = document.getElementById("filter-group-as-at-date");
  if (grpAsAt) grpAsAt.classList.toggle("hidden", !hasAsAt);

  // Toggle Member Selector
  var hasMember = filters.indexOf("member_id") !== -1;
  var grpMember = document.getElementById("filter-group-member");
  if (grpMember) grpMember.classList.toggle("hidden", !hasMember);

  // Toggle Status Filter
  var hasStatus = filters.indexOf("status") !== -1;
  var grpStatus = document.getElementById("filter-group-status");
  if (grpStatus) grpStatus.classList.toggle("hidden", !hasStatus);

  // Toggle Loan Product Filter
  var hasLoanProduct = filters.indexOf("loan_product") !== -1;
  var grpLoan = document.getElementById("filter-group-loan-product");
  if (grpLoan) grpLoan.classList.toggle("hidden", !hasLoanProduct);

  // Toggle Month & Year Filters
  var hasMonthYear = filters.indexOf("month_year") !== -1;
  var grpMonth = document.getElementById("filter-group-month");
  var grpYear = document.getElementById("filter-group-year");
  if (grpMonth) grpMonth.classList.toggle("hidden", !hasMonthYear);
  if (grpYear) grpYear.classList.toggle("hidden", !hasMonthYear);

  // Toggle Zero Balances
  var hasZeroBal = filters.indexOf("zero_balances") !== -1;
  var wrapZero = document.getElementById("toggle-zero-balances-wrap");
  if (wrapZero) wrapZero.classList.toggle("hidden", !hasZeroBal);

  // Toggle Hide Zero Columns
  var hasHideZeroCols = filters.indexOf("hide_zero_cols") !== -1;
  var wrapHideZeroCols = document.getElementById("toggle-hide-zero-cols-wrap");
  if (wrapHideZeroCols) wrapHideZeroCols.classList.toggle("hidden", !hasHideZeroCols);

  // Toggle Journal In Backup
  var hasJournal = filters.indexOf("include_journal") !== -1;
  var wrapJournal = document.getElementById("toggle-journal-wrap");
  if (wrapJournal) wrapJournal.classList.toggle("hidden", !hasJournal);
}
window.onReportTypeChanged = onReportTypeChanged;

function buildReportFilterParams() {
  var sel = document.getElementById("report-select-type");
  var rtype = sel ? sel.value : "MEMBER_BALANCES";
  var schema = REPORT_SCHEMAS[rtype] || {};
  var filters = schema.filters || [];

  var params = {
    report_type: rtype
  };

  if (filters.indexOf("date_range") !== -1) {
    var s = document.getElementById("report-filter-start-date");
    var e = document.getElementById("report-filter-end-date");
    if (s && s.value) params.start_date = s.value;
    if (e && e.value) params.end_date = e.value;
  }

  if (filters.indexOf("as_at_date") !== -1) {
    var a = document.getElementById("report-filter-as-at-date");
    if (a && a.value) params.as_at_date = a.value;
  }

  if (filters.indexOf("member_id") !== -1) {
    var m = document.getElementById("report-filter-member");
    if (m && m.value) params.member_id = parseInt(m.value, 10);
  }

  if (filters.indexOf("status") !== -1) {
    var st = document.getElementById("report-filter-status");
    if (st && st.value) params.status = st.value;
  }

  if (filters.indexOf("loan_product") !== -1) {
    var lp = document.getElementById("report-filter-loan-product");
    if (lp && lp.value) params.loan_product = lp.value;
  }

  if (filters.indexOf("month_year") !== -1) {
    var mo = document.getElementById("report-filter-month");
    var yr = document.getElementById("report-filter-year");
    if (mo && mo.value) params.month = parseInt(mo.value, 10);
    if (yr && yr.value) params.year = parseInt(yr.value, 10);
  }

  if (filters.indexOf("zero_balances") !== -1) {
    var zb = document.getElementById("report-filter-zero-balances");
    params.include_zero_balances = zb ? zb.checked : false;
  }

  if (filters.indexOf("hide_zero_cols") !== -1) {
    var hzc = document.getElementById("report-filter-hide-zero-cols");
    params.hide_zero_cols = hzc ? hzc.checked : false;
  }

  if (filters.indexOf("include_journal") !== -1) {
    var ij = document.getElementById("report-filter-journal");
    params.include_journal = ij ? ij.checked : true;
  }

  return params;
}

async function generateReportPreview() {
  var tbody = document.getElementById("report-preview-tbody");
  var thead = document.getElementById("report-preview-thead");
  var tfoot = document.getElementById("report-preview-tfoot");
  var kpiContainer = document.getElementById("report-preview-kpi-container");
  var countBadge = document.getElementById("report-preview-count-badge");

  if (tbody) {
    tbody.innerHTML = '<tr><td colspan="12" class="p-8 text-center text-slate-500">' +
      '<div class="flex flex-col items-center justify-center gap-2">' +
      '<span class="inline-block animate-spin text-2xl">⏳</span>' +
      '<span class="font-bold text-xs">Compiling report data...</span>' +
      '</div></td></tr>';
  }

  var params = buildReportFilterParams();

  try {
    var rawRes = await authenticatedFetch(API_BASE_URL + "/reports/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params)
    });
    if (!rawRes.ok) {
      var errData = await rawRes.json().catch(function() { return {}; });
      throw new Error(errData.detail || "Failed to load report data.");
    }
    var res = await rawRes.json();

    if (!res || !res.report) {
      throw new Error(res && res.detail ? res.detail : "Failed to load report data.");
    }

    var report = res.report;
    currentStatutoryReportData = report;
    activeReportRows = report.rows || [];

    renderReportPreview(report);
  } catch (err) {
    console.error("[REPORT PREVIEW ERROR]", err);
    if (tbody) {
      tbody.innerHTML = '<tr><td colspan="12" class="p-8 text-center text-rose-600">' +
        '<div class="flex flex-col items-center justify-center gap-2">' +
        '<span class="text-2xl">⚠️</span>' +
        '<span class="font-bold text-xs">Report Generation Error</span>' +
        '<span class="text-xs text-slate-500">' + (err.message || String(err)) + '</span>' +
        '</div></td></tr>';
    }
  }
}
window.generateReportPreview = generateReportPreview;

function renderReportPreview(report) {
  // 1. Update Title and Metadata
  var numPill = document.getElementById("report-preview-number-pill");
  if (numPill) numPill.textContent = "REPORT " + (report.number || "");
  var titleEl = document.getElementById("report-preview-title");
  if (titleEl) titleEl.textContent = report.title || "Report";
  var subEl = document.getElementById("report-preview-subtitle");
  if (subEl) subEl.textContent = report.subtitle || "";
  var timeEl = document.getElementById("report-preview-timestamp");
  if (timeEl) timeEl.textContent = "Generated: " + (report.generated_at ? new Date(report.generated_at).toLocaleString() : new Date().toLocaleString());
  var countBadge = document.getElementById("report-preview-count-badge");
  var rowCount = (report.rows || []).length;
  if (countBadge) countBadge.textContent = rowCount + " Record" + (rowCount === 1 ? "" : "s");

  // 2. Render KPI Summary Cards
  var kpiContainer = document.getElementById("report-preview-kpi-container");
  if (kpiContainer) {
    var kpis = report.kpis || [];
    if (!Array.isArray(kpis) || kpis.length === 0) {
      kpiContainer.innerHTML = "";
      kpiContainer.classList.add("hidden");
    } else {
      kpiContainer.classList.remove("hidden");
      kpiContainer.innerHTML = kpis.map(function(item) {
        var label = item.label || "";
        var val = item.value || "";
        return '<div class="p-3 rounded-xl bg-slate-50 border border-slate-200/90 flex flex-col justify-between shadow-2xs">' +
          '<span class="text-[10px] font-bold uppercase text-slate-500 tracking-wider truncate" title="' + label + '">' + label + '</span>' +
          '<span class="text-sm font-black text-slate-900 mt-1 truncate" title="' + val + '">' + val + '</span>' +
          '</div>';
      }).join("");
    }
  }

  // 3. Render Table Thead
  var thead = document.getElementById("report-preview-thead");
  var columns = report.columns || [];
  if (thead) {
    thead.innerHTML = '<tr>' + columns.map(function(col, idx) {
      var colLabel = (typeof col === "object" && col.label) ? col.label : String(col);
      var colLower = colLabel.toLowerCase();
      var isAmount = (typeof col === "object" && col.is_numeric) || colLower.includes("amount") || colLower.includes("balance") || colLower.includes("debit") || colLower.includes("credit") || colLower.includes("fee") || colLower.includes("savings") || colLower.includes("shares") || colLower.includes("equity") || colLower.includes("disbursed") || colLower.includes("repaid") || colLower.includes("arrears") || colLower.includes("total");
      var alignClass = (typeof col === "object" && col.align) ? ("text-" + col.align) : (isAmount ? "text-right" : (colLower.includes("date") || colLower.includes("status") || colLower.includes("code") ? "text-center" : "text-left"));
      return '<th class="px-3.5 py-3 text-white font-extrabold text-[11px] uppercase tracking-wider ' + alignClass + '">' + colLabel + '</th>';
    }).join("") + '</tr>';
  }

  // 4. Render Table Rows
  renderReportRows(report.rows || [], columns);

  // 5. Render Table Tfoot Totals
  var tfoot = document.getElementById("report-preview-tfoot");
  if (tfoot) {
    var totals = report.totals;
    if (totals && Array.isArray(totals) && totals.length > 0) {
      tfoot.classList.remove("hidden");
      tfoot.innerHTML = '<tr>' + totals.map(function(tot, idx) {
        var colObj = columns[idx] || "";
        var colLabel = (typeof colObj === "object" && colObj.label) ? colObj.label : String(colObj);
        var isAmount = typeof tot === "number" || (tot && (String(tot).includes("₦") || !isNaN(parseFloat(String(tot).replace(/,/g, "")))));
        var alignClass = isAmount ? "text-right font-mono" : "text-left";
        var displayTot = (typeof tot === "number") ? formatReportCurrency(tot) : (tot || "");
        return '<td class="px-3.5 py-3 text-slate-900 font-black text-xs ' + alignClass + '">' + displayTot + '</td>';
      }).join("") + '</tr>';
    } else {
      tfoot.innerHTML = "";
      tfoot.classList.add("hidden");
    }
  }

  // Reset search box and match count
  var searchInput = document.getElementById("report-global-search");
  if (searchInput) searchInput.value = "";
  var clearBtn = document.getElementById("report-clear-search-btn");
  if (clearBtn) clearBtn.classList.add("hidden");
  var matchCount = document.getElementById("report-filter-match-count");
  if (matchCount) matchCount.textContent = "Showing all " + rowCount + " records";
}

function renderReportRows(rows, columns) {
  var tbody = document.getElementById("report-preview-tbody");
  if (!tbody) return;

  if (!rows || rows.length === 0) {
    tbody.innerHTML = '<tr><td colspan="' + Math.max(columns.length, 1) + '" class="p-8 text-center text-slate-400 font-bold">No records match the current filter criteria.</td></tr>';
    return;
  }

  tbody.innerHTML = rows.map(function(row, rIdx) {
    var zebra = rIdx % 2 === 0 ? "bg-white" : "bg-slate-50/60";
    return '<tr class="' + zebra + ' hover:bg-amber-50/50 transition border-b border-slate-100">' +
      columns.map(function(col, cIdx) {
        var colKey = (typeof col === "object" && col.key) ? col.key : String(col);
        var colLabel = (typeof col === "object" && col.label) ? col.label : String(col);
        var colLower = colLabel.toLowerCase();
        var val = Array.isArray(row) ? row[cIdx] : row[colKey];
        var isAmount = (typeof col === "object" && col.is_numeric) || colLower.includes("amount") || colLower.includes("balance") || colLower.includes("debit") || colLower.includes("credit") || colLower.includes("fee") || colLower.includes("savings") || colLower.includes("shares") || colLower.includes("equity") || colLower.includes("disbursed") || colLower.includes("repaid") || colLower.includes("arrears") || colLower.includes("total");
        var isStatus = colLower.includes("status");
        var isDate = colLower.includes("date");
        var isCode = colLower.includes("code") || colLower.includes("reference") || colLower.includes("number") || colLower.includes("batch");

        var cellContent = "";
        var alignClass = isAmount ? "text-right font-mono font-medium" : (isStatus || isDate || isCode ? "text-center" : "text-left");

        if (val === null || val === undefined || val === "") {
          cellContent = '<span class="text-slate-300">-</span>';
        } else if (isStatus) {
          var sStr = String(val).toUpperCase();
          var badgeColor = "bg-slate-100 text-slate-700";
          if (sStr === "ACTIVE" || sStr === "VERIFIED" || sStr === "POSTED" || sStr === "APPROVED") {
            badgeColor = "bg-emerald-100 text-emerald-800";
          } else if (sStr === "PENDING" || sStr === "PENDING_KYC" || sStr === "DRAFT") {
            badgeColor = "bg-amber-100 text-amber-800";
          } else if (sStr === "REVERSED" || sStr === "REJECTED" || sStr === "DEFAULTED") {
            badgeColor = "bg-rose-100 text-rose-800";
          }
          cellContent = '<span class="px-2 py-0.5 rounded-full text-[10px] font-black uppercase ' + badgeColor + '">' + sStr + '</span>';
        } else if (isAmount && typeof val === "number") {
          cellContent = formatReportCurrency(val);
        } else if (isDate && String(val).length === 10) {
          cellContent = '<span class="font-mono text-slate-600">' + String(val) + '</span>';
        } else if (isCode) {
          cellContent = '<span class="font-mono font-bold text-slate-800 text-[11px]">' + String(val) + '</span>';
        } else {
          cellContent = String(val);
        }

        return '<td class="px-3.5 py-2.5 ' + alignClass + '">' + cellContent + '</td>';
      }).join("") +
    '</tr>';
  }).join("");
}

function filterReportTableGlobally() {
  var searchInput = document.getElementById("report-global-search");
  var clearBtn = document.getElementById("report-clear-search-btn");
  var matchCount = document.getElementById("report-filter-match-count");
  if (!searchInput || !currentStatutoryReportData) return;

  var query = searchInput.value.trim().toLowerCase();
  if (clearBtn) {
    clearBtn.classList.toggle("hidden", query.length === 0);
  }

  var columns = currentStatutoryReportData.columns || [];
  if (!query) {
    renderReportRows(activeReportRows, columns);
    if (matchCount) matchCount.textContent = "Showing all " + activeReportRows.length + " records";
    return;
  }

  var filtered = activeReportRows.filter(function(row) {
    if (Array.isArray(row)) {
      return row.some(function(cell) {
        return cell !== null && cell !== undefined && String(cell).toLowerCase().includes(query);
      });
    }
    return Object.values(row).some(function(cell) {
      return cell !== null && cell !== undefined && String(cell).toLowerCase().includes(query);
    });
  });

  renderReportRows(filtered, columns);
  if (matchCount) {
    matchCount.textContent = "Found " + filtered.length + " of " + activeReportRows.length + " matching records";
  }
}
window.filterReportTableGlobally = filterReportTableGlobally;

function clearReportGlobalSearch() {
  var searchInput = document.getElementById("report-global-search");
  if (searchInput) searchInput.value = "";
  filterReportTableGlobally();
}
window.clearReportGlobalSearch = clearReportGlobalSearch;

function buildReportDownloadUrl(format) {
  var params = buildReportFilterParams();
  var rtype = params.report_type;
  var token = getCoopToken();

  var queryParts = [];
  if (token) queryParts.push("token=" + encodeURIComponent(token));
  if (params.start_date) queryParts.push("start_date=" + encodeURIComponent(params.start_date));
  if (params.end_date) queryParts.push("end_date=" + encodeURIComponent(params.end_date));
  if (params.as_at_date) queryParts.push("as_at_date=" + encodeURIComponent(params.as_at_date));
  if (params.member_id) queryParts.push("member_id=" + encodeURIComponent(params.member_id));
  if (params.status) queryParts.push("status=" + encodeURIComponent(params.status));
  if (params.loan_product) queryParts.push("loan_product=" + encodeURIComponent(params.loan_product));
  if (params.include_zero_balances) queryParts.push("include_zero_balances=true");
  if (params.include_journal !== undefined) queryParts.push("include_journal=" + (params.include_journal ? "true" : "false"));
  if (params.month) queryParts.push("month=" + encodeURIComponent(params.month));
  if (params.year) queryParts.push("year=" + encodeURIComponent(params.year));
  if (params.hide_zero_cols) queryParts.push("hide_zero_cols=true");

  var qStr = queryParts.length > 0 ? "?" + queryParts.join("&") : "";
  return API_BASE_URL + "/reports/" + encodeURIComponent(rtype) + "/" + format + qStr;
}

async function downloadCurrentReportPdf() {
  var sel = document.getElementById("report-select-type");
  var rtype = sel ? sel.value : "";
  if (rtype === "ACCOUNTING_PACK") {
    alert("Notice: The Master Accounting & Audit Pack is exclusively exported as a 10-Tab publication-styled Excel workbook (.xlsx). Please use the 'Download Excel' or 'Download 10-Tab Master Pack' button.");
    return;
  }
  var url = buildReportDownloadUrl("pdf");
  await downloadAuthenticatedFile(url);
}
window.downloadCurrentReportPdf = downloadCurrentReportPdf;

async function downloadCurrentReportExcel() {
  var url = buildReportDownloadUrl("excel");
  await downloadAuthenticatedFile(url);
}
window.downloadCurrentReportExcel = downloadCurrentReportExcel;

async function downloadMasterAccountingPack() {
  var today = new Date().toISOString().split("T")[0];
  var token = getCoopToken();
  var url = API_BASE_URL + "/reports/ACCOUNTING_PACK/excel?as_at_date=" + encodeURIComponent(today) + "&include_journal=true" + (token ? "&token=" + encodeURIComponent(token) : "");
  await downloadAuthenticatedFile(url, "Wealthbridge_Master_Accounting_Pack_" + today.replace(/-/g, "") + ".xlsx");
}
window.downloadMasterAccountingPack = downloadMasterAccountingPack;

