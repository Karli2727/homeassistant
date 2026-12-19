/* Interaktive Deal-Inbox Card für Home Assistant (Willhaben + eBay Watcher) */

const CATEGORY_META = {
  Alle: { icon: "📦", label: "Alle" },
  Gemerkt: { icon: "★", label: "Gemerkt" },
  PC: { icon: "💻", label: "PC" },
  DNP: { icon: "🖨️", label: "DNP" },
  Kamera: { icon: "📷", label: "Kamera" },
  Karten: { icon: "💳", label: "Karten" },
  Kunstdruck: { icon: "🎨", label: "Kunstdruck" },
  Manuell: { icon: "📝", label: "Manuell" },
};

const CATEGORY_ORDER = ["PC", "DNP", "Kamera", "Karten", "Kunstdruck", "Manuell"];

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function safeUrl(url) {
  const s = String(url ?? "").trim();
  if (/^https?:\/\//i.test(s)) return s;
  return "#";
}

function safeImgUrl(url) {
  const s = String(url ?? "").trim();
  if (/^https?:\/\//i.test(s)) return s;
  return "";
}

class WillhabenDealsCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {
      entity: "sensor.willhaben_watcher",
      toggle_entity: "input_boolean.willhaben_watcher_aktiv",
      feed_url: "/local/willhaben_feed.json",
      triage_url: "/local/willhaben_triage.json",
      title: "Deal-Inbox",
    };
    this._hass = null;
    this._feed = null;
    this._triage = { dismissed: [], starred: [], updated_at: "" };
    this._tab = "inbox";
    this._category = "Alle";
    this._showDismissed = false;
    this._expandedSearches = new Set();
    this._lastCheckSeen = null;
    this._loading = false;
    this._initialLoadDone = false;
    this._triageBusy = false;
    this._toast = "";
    this._toastTimer = null;
  }

  setConfig(config) {
    this._config = {
      ...this._config,
      ...(config || {}),
    };
    this._render();
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return {
      columns: "full",
      min_columns: 6,
      rows: "auto",
    };
  }

  set hass(hass) {
    this._hass = hass;
    const entity = hass.states[this._config.entity];
    const lastCheck = entity?.attributes?.last_check || null;
    const shouldLoad = !this._initialLoadDone || (lastCheck && lastCheck !== this._lastCheckSeen);
    if (shouldLoad && !this._loading) {
      this._lastCheckSeen = lastCheck;
      this._fetchData(false);
    } else {
      this._renderHeaderToggleOnly();
    }
  }

  connectedCallback() {
    this._bindEvents();
    this._render();
  }

  _bindEvents() {
    if (this._bound) return;
    this._bound = true;
    this.shadowRoot.addEventListener("click", (ev) => {
      const btn = ev.target.closest("[data-action]");
      if (!btn) return;
      const action = btn.getAttribute("data-action");
      const id = btn.getAttribute("data-id") || "";
      const value = btn.getAttribute("data-value") || "";

      if (action === "tab") {
        this._tab = value;
        this._render();
        return;
      }
      if (action === "category") {
        this._category = value;
        this._render();
        return;
      }
      if (action === "toggle_dismissed") {
        this._showDismissed = !this._showDismissed;
        this._render();
        return;
      }
      if (action === "refresh") {
        this._fetchData(true);
        return;
      }
      if (action === "toggle_watcher") {
        if (this._hass && this._config.toggle_entity) {
          this._hass.callService("input_boolean", "toggle", {
            entity_id: this._config.toggle_entity,
          });
        }
        return;
      }
      if (action === "expand_search") {
        if (this._expandedSearches.has(id)) {
          this._expandedSearches.delete(id);
        } else {
          this._expandedSearches.add(id);
        }
        this._render();
        return;
      }
      if (action === "dismiss" && id) {
        this._applyTriage("dismiss", [id]);
        return;
      }
      if (action === "restore" && id) {
        this._applyTriage("restore", [id]);
        return;
      }
      if (action === "star" && id) {
        this._applyTriage("star", [id]);
        return;
      }
      if (action === "unstar" && id) {
        this._applyTriage("unstar", [id]);
        return;
      }
      if (action === "dismiss_all_rejected") {
        const dismissedSet = new Set(this._triage.dismissed || []);
        const ids = this._getRejectedItems()
          .filter((item) => this._matchesCategory(item) && !dismissedSet.has(item.id))
          .map((item) => item.id);
        if (ids.length > 0) {
          this._applyTriage("dismiss_many", ids);
        }
        return;
      }
      if (action === "clear_dismissed") {
        if ((this._triage.dismissed || []).length > 0) {
          this._applyTriage("clear_dismissed", []);
        }
        return;
      }
    });
  }

  _showToast(msg) {
    this._toast = msg;
    if (this._toastTimer) clearTimeout(this._toastTimer);
    this._renderToast();
    this._toastTimer = setTimeout(() => {
      this._toast = "";
      this._renderToast();
    }, 2200);
  }

  async _fetchData(manual = false) {
    if (this._loading) return;
    this._loading = true;
    const bust = `?v=${Date.now()}`;
    try {
      const [feedRes, triageRes] = await Promise.allSettled([
        fetch(`${this._config.feed_url}${bust}`, { cache: "no-store" }),
        fetch(`${this._config.triage_url}${bust}`, { cache: "no-store" }),
      ]);
      if (feedRes.status === "fulfilled" && feedRes.value.ok) {
        this._feed = await feedRes.value.json();
      }
      if (triageRes.status === "fulfilled" && triageRes.value.ok) {
        const td = await triageRes.value.json();
        this._triage = {
          dismissed: Array.isArray(td.dismissed) ? td.dismissed : [],
          starred: Array.isArray(td.starred) ? td.starred : [],
          updated_at: td.updated_at || "",
        };
      }
      this._initialLoadDone = true;
      if (manual) this._showToast("Aktualisiert");
    } catch (_err) {
      if (manual) this._showToast("Fehler beim Laden");
    } finally {
      this._loading = false;
      this._render();
    }
  }

  async _applyTriage(action, ids) {
    if (!this._hass) return;
    const prev = {
      dismissed: [...(this._triage.dismissed || [])],
      starred: [...(this._triage.starred || [])],
      updated_at: this._triage.updated_at || "",
    };

    // Optimistic UI Update (0 ms)
    const disSet = new Set(prev.dismissed);
    const starSet = new Set(prev.starred);
    if (action === "dismiss" || action === "dismiss_many") {
      ids.forEach((x) => {
        if (!disSet.has(x)) {
          this._triage.dismissed.unshift(x);
          disSet.add(x);
        }
      });
      this._showToast(ids.length > 1 ? `${ids.length} ausgeblendet` : "Ausgeblendet");
    } else if (action === "restore") {
      const rm = new Set(ids);
      this._triage.dismissed = prev.dismissed.filter((x) => !rm.has(x));
      this._showToast("Wiederhergestellt");
    } else if (action === "star") {
      ids.forEach((x) => {
        if (!starSet.has(x)) {
          this._triage.starred.unshift(x);
          starSet.add(x);
        }
      });
      this._showToast("Gemerkt");
    } else if (action === "unstar") {
      const rm = new Set(ids);
      this._triage.starred = prev.starred.filter((x) => !rm.has(x));
      this._showToast("Aus Gemerkt entfernt");
    } else if (action === "clear_dismissed") {
      this._triage.dismissed = [];
      this._showToast("Alle wiederhergestellt");
    }
    this._render();

    try {
      this._triageBusy = true;
      await this._hass.callService("shell_command", "willhaben_deal_action", {
        action,
        ids: ids.join(","),
      });
    } catch (_err) {
      // Rollback bei Fehler
      this._triage = prev;
      this._showToast("Speichern fehlgeschlagen");
      this._render();
    } finally {
      this._triageBusy = false;
    }
  }

  _getSourceData() {
    const sensor = this._hass?.states?.[this._config.entity];
    const attrs = sensor?.attributes || {};
    return {
      state: this._feed?.state || sensor?.state || "–",
      lastCheck: this._feed?.generated_at || attrs.last_check || "–",
      activeCount: this._feed?.active_count ?? attrs.active_count ?? 0,
      ebayActive: this._feed?.ebay_active ?? attrs.ebay_active ?? false,
      recentNew: Array.isArray(this._feed?.recent_new)
        ? this._feed.recent_new
        : Array.isArray(attrs.recent_new)
          ? attrs.recent_new
          : [],
      recentRejected: Array.isArray(this._feed?.recent_rejected)
        ? this._feed.recent_rejected
        : Array.isArray(attrs.recent_rejected)
          ? attrs.recent_rejected
          : [],
      searches: Array.isArray(this._feed?.searches)
        ? this._feed.searches
        : Array.isArray(attrs.searches)
          ? attrs.searches
          : [],
    };
  }

  _fallbackId(item) {
    if (item?.id) return String(item.id);
    const url = String(item?.url || "");
    const mWh = url.match(/-(\d{6,14})\/?(?:\?.*)?$/);
    if (mWh) return mWh[1];
    return `${item?.title || ""}|${item?.price || ""}`;
  }

  _fallbackSource(item) {
    if (item?.source) return String(item.source);
    const lbl = String(item?.search_label || item?.label || "").toLowerCase();
    const url = String(item?.url || "").toLowerCase();
    return lbl.startsWith("ebay:") || url.includes("ebay.") ? "ebay" : "willhaben";
  }

  _fallbackCategory(item) {
    if (item?.category) return String(item.category);
    const lbl = String(item?.search_label || item?.label || "").toLowerCase();
    if (/thinkcentre|m720|m920|m70q|m75q|tiny/.test(lbl)) return "PC";
    if (/dnp|rx1|ds620|ds820|ds40|ds80/.test(lbl)) return "DNP";
    if (/canon eos|100d|200d|1300d|2000d/.test(lbl)) return "Kamera";
    if (/zebra|evolis|primacy|kartendrucker|zc100|zc300/.test(lbl)) return "Karten";
    if (/surecolor|imageprograf|surelab|fine-art|drylab/.test(lbl)) return "Kunstdruck";
    return "Manuell";
  }

  _normalizeItems(items) {
    return items.map((it) => ({
      ...it,
      id: this._fallbackId(it),
      source: this._fallbackSource(it),
      category: this._fallbackCategory(it),
      image: it.image || "",
      specs: it.specs || "",
      market_hint: it.market_hint || "",
      location: it.location || "",
      red_flags: Array.isArray(it.red_flags) ? it.red_flags : [],
    }));
  }

  _getInboxItems() {
    return this._normalizeItems(this._getSourceData().recentNew);
  }

  _getRejectedItems() {
    return this._normalizeItems(this._getSourceData().recentRejected);
  }

  _matchesCategory(item) {
    if (this._category === "Alle") return true;
    if (this._category === "Gemerkt") {
      return (this._triage.starred || []).includes(item.id);
    }
    return item.category === this._category;
  }

  _renderHeaderToggleOnly() {
    const toggleBtn = this.shadowRoot?.querySelector(".watcher-toggle");
    if (!toggleBtn || !this._hass) return;
    const isOn = this._hass.states[this._config.toggle_entity]?.state === "on";
    toggleBtn.classList.toggle("is-on", isOn);
    toggleBtn.textContent = isOn ? "Aktiv" : "Pausiert";
  }

  _renderToast() {
    const el = this.shadowRoot?.querySelector(".toast");
    if (!el) return;
    el.textContent = this._toast;
    el.classList.toggle("show", Boolean(this._toast));
  }

  _scoreClass(score, verdict, isRejected) {
    if (isRejected || verdict === "SKIP") return "score-skip";
    if ((score ?? 0) >= 8 || verdict === "KAUFEN") return "score-buy";
    if ((score ?? 0) >= 6 || verdict === "PRÜFEN") return "score-check";
    return "score-skip";
  }

  _renderDealCard(item, isRejected, dismissedSet, starredSet) {
    const isDismissed = dismissedSet.has(item.id);
    const isStarred = starredSet.has(item.id);
    const score = item.score;
    const verdict = item.verdict || (isRejected ? "SKIP" : "");
    const scoreCls = this._scoreClass(score, verdict, isRejected);
    const scoreLabel = score != null ? `${score}/10${verdict ? ` ${verdict}` : ""}` : verdict || "NEU";
    const srcCls = item.source === "ebay" ? "badge-ebay" : "badge-wh";
    const srcLabel = item.source === "ebay" ? "eBay" : "Willhaben";
    const catMeta = CATEGORY_META[item.category] || { icon: "📦", label: item.category };
    const imgUrl = safeImgUrl(item.image);
    const metaParts = [item.location, item.specs, item.market_hint].filter((x) => String(x || "").trim());
    const redFlags = Array.isArray(item.red_flags) ? item.red_flags.filter(Boolean) : [];

    return `
      <div class="deal-card ${isDismissed ? "is-dismissed" : ""} ${isStarred ? "is-starred" : ""}">
        <div class="thumb-wrap">
          ${
            imgUrl
              ? `<img class="thumb" src="${esc(imgUrl)}" alt="" loading="lazy" />`
              : `<div class="thumb thumb-fallback">${esc(catMeta.icon)}</div>`
          }
        </div>
        <div class="deal-body">
          <div class="deal-top">
            <div class="badges">
              <span class="badge ${scoreCls}">${esc(scoreLabel)}</span>
              <span class="badge ${srcCls}">${esc(srcLabel)}</span>
              <span class="badge badge-cat">${esc(catMeta.icon)} ${esc(item.category)}</span>
              ${item.found_at ? `<span class="time">${esc(item.found_at)}</span>` : ""}
            </div>
            <div class="price">${esc(item.price || "–")}</div>
          </div>
          <a class="deal-title" href="${esc(safeUrl(item.url))}" target="_blank" rel="noopener noreferrer">
            ${esc(item.title || "(Ohne Titel)")}
          </a>
          ${metaParts.length ? `<div class="deal-meta">${esc(metaParts.join(" · "))}</div>` : ""}
          ${item.reason ? `<div class="deal-reason">${esc(item.reason)}</div>` : ""}
          ${
            redFlags.length
              ? `<div class="deal-warn">⚠ ${esc(redFlags.join(" · "))}</div>`
              : ""
          }
          <div class="deal-actions">
            <a class="btn btn-primary" href="${esc(safeUrl(item.url))}" target="_blank" rel="noopener noreferrer">
              Öffnen ↗
            </a>
            <button class="btn ${isStarred ? "btn-star-active" : ""}" data-action="${isStarred ? "unstar" : "star"}" data-id="${esc(item.id)}">
              ${isStarred ? "★ Gemerkt" : "☆ Merken"}
            </button>
            ${
              isDismissed
                ? `<button class="btn btn-restore" data-action="restore" data-id="${esc(item.id)}">↺ Zurück</button>`
                : `<button class="btn btn-dismiss" data-action="dismiss" data-id="${esc(item.id)}">✕ Ausblenden</button>`
            }
          </div>
        </div>
      </div>
    `;
  }

  _renderFilterBar(items, dismissedSet, isRejectedTab) {
    const visibleForCounts = items.filter((it) => this._showDismissed || !dismissedSet.has(it.id));
    const hiddenCount = items.filter((it) => dismissedSet.has(it.id)).length;
    const starSet = new Set(this._triage.starred || []);
    const counts = {
      Alle: visibleForCounts.length,
      Gemerkt: visibleForCounts.filter((it) => starSet.has(it.id)).length,
    };
    for (const c of CATEGORY_ORDER) {
      counts[c] = visibleForCounts.filter((it) => it.category === c).length;
    }

    const chipKeys = ["Alle", "Gemerkt", ...CATEGORY_ORDER.filter((c) => counts[c] > 0 || this._category === c)];
    const chipsHtml = chipKeys
      .map((key) => {
        const meta = CATEGORY_META[key] || { icon: "", label: key };
        const active = this._category === key ? "active" : "";
        return `
          <button class="chip ${active}" data-action="category" data-value="${esc(key)}">
            ${esc(meta.icon)} ${esc(meta.label)} <span class="chip-n">${counts[key] ?? 0}</span>
          </button>
        `;
      })
      .join("");

    const openFilteredCount = items.filter((it) => this._matchesCategory(it) && !dismissedSet.has(it.id)).length;
    return `
      <div class="filters-row">
        <div class="chips">${chipsHtml}</div>
        <div class="filter-tools">
          <button class="tool-btn ${this._showDismissed ? "active" : ""}" data-action="toggle_dismissed">
            👁️ Ausgeblendete (${hiddenCount})
          </button>
          ${
            isRejectedTab && openFilteredCount > 0
              ? `<button class="tool-btn tool-danger" data-action="dismiss_all_rejected">🧹 Alle ausblenden (${openFilteredCount})</button>`
              : ""
          }
          ${
            this._showDismissed && (this._triage.dismissed || []).length > 0
              ? `<button class="tool-btn" data-action="clear_dismissed">↺ Alle zurück</button>`
              : ""
          }
        </div>
      </div>
    `;
  }

  _renderSearchesTab(searches) {
    if (!searches.length) {
      return `<div class="empty">Keine aktiven Suchprofile gefunden.</div>`;
    }
    const groups = {};
    for (const s of searches) {
      const cat = this._fallbackCategory(s);
      if (!groups[cat]) groups[cat] = [];
      groups[cat].push(s);
    }
    const orderedCats = [...CATEGORY_ORDER.filter((c) => groups[c]?.length), ...Object.keys(groups).filter((c) => !CATEGORY_ORDER.includes(c))];
    return orderedCats
      .map((cat) => {
        const meta = CATEGORY_META[cat] || { icon: "📦", label: cat };
        const rows = groups[cat]
          .map((s) => {
            const key = `${s.slot || ""}:${s.label || ""}`;
            const expanded = this._expandedSearches.has(key);
            const isEbay = this._fallbackSource(s) === "ebay";
            const topAds = Array.isArray(s.top_ads) ? s.top_ads : [];
            const topAdsHtml = expanded
              ? `<div class="search-ads">
                  ${
                    topAds.length
                      ? topAds
                          .map(
                            (ad) => `
                              <a class="mini-ad" href="${esc(safeUrl(ad.url))}" target="_blank" rel="noopener noreferrer">
                                <span class="mini-ad-title">${esc(ad.title)}</span>
                                <span class="mini-ad-price">${esc(ad.price || "")}</span>
                              </a>
                            `
                          )
                          .join("")
                      : `<div class="mini-ad-empty">Keine aktuellen Detail-Treffer im letzten Lauf (evtl. 10-Min.-eBay-Takt).</div>`
                  }
                </div>`
              : "";
            return `
              <div class="search-row">
                <div class="search-main" data-action="expand_search" data-id="${esc(key)}">
                  <span class="badge ${isEbay ? "badge-ebay" : "badge-wh"}">${isEbay ? "eBay" : "WH"}</span>
                  <div class="search-info">
                    <div class="search-label">${esc(s.label || s.query || s.slot)}</div>
                    <div class="search-status">${esc(s.status || "")}${s.total_found ? ` · ${esc(s.total_found)} Treffer` : ""}</div>
                  </div>
                  <span class="chev">${expanded ? "▾" : "▸"}</span>
                </div>
                <a class="search-link" href="${esc(safeUrl(s.search_url))}" target="_blank" rel="noopener noreferrer" title="Live-Suche öffnen">↗</a>
              </div>
              ${topAdsHtml}
            `;
          })
          .join("");
        return `
          <div class="search-group">
            <div class="group-title">${esc(meta.icon)} ${esc(meta.label)} <span class="group-n">${groups[cat].length}</span></div>
            <div class="search-list">${rows}</div>
          </div>
        `;
      })
      .join("");
  }

  _render() {
    if (!this.shadowRoot) return;
    const data = this._getSourceData();
    const inboxItems = this._getInboxItems();
    const rejectedItems = this._getRejectedItems();
    const dismissedSet = new Set(this._triage.dismissed || []);
    const starredSet = new Set(this._triage.starred || []);

    const inboxOpenCount = inboxItems.filter((it) => !dismissedSet.has(it.id)).length;
    const rejectedOpenCount = rejectedItems.filter((it) => !dismissedSet.has(it.id)).length;
    const watcherOn = this._hass?.states?.[this._config.toggle_entity]?.state === "on";

    let contentHtml = "";
    if (this._tab === "inbox") {
      const visible = inboxItems.filter(
        (it) => this._matchesCategory(it) && (this._showDismissed || !dismissedSet.has(it.id))
      );
      contentHtml = `
        ${this._renderFilterBar(inboxItems, dismissedSet, false)}
        ${
          visible.length
            ? `<div class="deals-list">${visible.map((it) => this._renderDealCard(it, false, dismissedSet, starredSet)).join("")}</div>`
            : `<div class="empty">Alles abgearbeitet 🎉 Keine offenen Deals in dieser Ansicht.${dismissedSet.size ? " (Tipp: Ausgeblendete oben wieder einblendbar.)" : ""}</div>`
        }
      `;
    } else if (this._tab === "rejected") {
      const visible = rejectedItems.filter(
        (it) => this._matchesCategory(it) && (this._showDismissed || !dismissedSet.has(it.id))
      );
      contentHtml = `
        ${this._renderFilterBar(rejectedItems, dismissedSet, true)}
        ${
          visible.length
            ? `<div class="deals-list">${visible.map((it) => this._renderDealCard(it, true, dismissedSet, starredSet)).join("")}</div>`
            : `<div class="empty">Keine offenen aussortierten Inserate.</div>`
        }
      `;
    } else {
      contentHtml = this._renderSearchesTab(data.searches);
    }

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          font-family: var(--paper-font-body1_-_font-family, Roboto, system-ui, sans-serif);
          color: var(--primary-text-color, #e6e6e6);
        }
        ha-card {
          background: var(--ha-card-background, var(--card-background-color, #1c1c1e));
          border-radius: var(--ha-card-border-radius, 12px);
          border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color, rgba(255,255,255,0.1)));
          overflow: hidden;
          position: relative;
        }
        .header {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          padding: 14px 16px 10px;
          border-bottom: 1px solid var(--divider-color, rgba(255,255,255,0.1));
        }
        .header-left {
          display: flex;
          flex-direction: column;
          gap: 2px;
        }
        .title {
          font-size: 1.15rem;
          font-weight: 700;
          letter-spacing: -0.01em;
        }
        .subtitle {
          font-size: 0.78rem;
          color: var(--secondary-text-color, #9aa0a6);
        }
        .header-right {
          display: flex;
          align-items: center;
          gap: 8px;
        }
        .icon-btn, .watcher-toggle {
          border: 1px solid var(--divider-color, rgba(255,255,255,0.15));
          background: rgba(127,127,127,0.12);
          color: var(--primary-text-color, #e6e6e6);
          border-radius: 999px;
          padding: 6px 12px;
          font-size: 0.8rem;
          font-weight: 600;
          cursor: pointer;
        }
        .watcher-toggle.is-on {
          background: rgba(46, 160, 67, 0.2);
          border-color: rgba(46, 160, 67, 0.55);
          color: #4ade80;
        }
        .tabs {
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 6px;
          padding: 10px 14px 6px;
        }
        .tab {
          border: 1px solid var(--divider-color, rgba(255,255,255,0.12));
          background: transparent;
          color: var(--secondary-text-color, #9aa0a6);
          border-radius: 10px;
          padding: 8px 6px;
          font-size: 0.84rem;
          font-weight: 600;
          cursor: pointer;
          transition: all 0.15s ease;
          white-space: nowrap;
        }
        .tab.active {
          background: var(--primary-color, #03a9f4);
          border-color: var(--primary-color, #03a9f4);
          color: #fff;
        }
        .tab-count {
          display: inline-block;
          margin-left: 4px;
          padding: 1px 6px;
          border-radius: 999px;
          font-size: 0.72rem;
          background: rgba(0,0,0,0.2);
        }
        .body {
          padding: 8px 14px 14px;
        }
        .filters-row {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          margin-bottom: 10px;
        }
        .chips {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
        }
        .chip, .tool-btn {
          border: 1px solid var(--divider-color, rgba(255,255,255,0.14));
          background: rgba(127,127,127,0.1);
          color: var(--primary-text-color, #e6e6e6);
          border-radius: 999px;
          padding: 5px 10px;
          font-size: 0.76rem;
          font-weight: 500;
          cursor: pointer;
        }
        .chip.active, .tool-btn.active {
          background: rgba(3,169,244,0.22);
          border-color: var(--primary-color, #03a9f4);
          color: var(--primary-text-color, #fff);
        }
        .tool-danger {
          border-color: rgba(244,67,54,0.45);
          color: #f87171;
        }
        .chip-n {
          opacity: 0.75;
          font-weight: 700;
        }
        .filter-tools {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
        }
        .deals-list {
          display: flex;
          flex-direction: column;
          gap: 10px;
        }
        .deal-card {
          display: flex;
          gap: 12px;
          padding: 12px;
          border-radius: 12px;
          border: 1px solid var(--divider-color, rgba(255,255,255,0.12));
          background: rgba(127,127,127,0.06);
        }
        .deal-card.is-starred {
          border-color: rgba(245, 197, 24, 0.65);
        }
        .deal-card.is-dismissed {
          opacity: 0.55;
        }
        .thumb-wrap {
          flex: 0 0 68px;
        }
        .thumb {
          width: 68px;
          height: 68px;
          border-radius: 10px;
          object-fit: cover;
          display: block;
          background: rgba(127,127,127,0.16);
        }
        .thumb-fallback {
          display: flex;
          align-items: center;
          justify-content: center;
          font-size: 1.7rem;
        }
        .deal-body {
          flex: 1 1 auto;
          min-width: 0;
          display: flex;
          flex-direction: column;
          gap: 5px;
        }
        .deal-top {
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          gap: 8px;
        }
        .badges {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          gap: 5px;
        }
        .badge {
          font-size: 0.69rem;
          font-weight: 700;
          padding: 2px 7px;
          border-radius: 999px;
          line-height: 1.3;
          white-space: nowrap;
        }
        .score-buy { background: rgba(34,197,94,0.22); color: #4ade80; border: 1px solid rgba(34,197,94,0.45); }
        .score-check { background: rgba(245,158,11,0.22); color: #fbbf24; border: 1px solid rgba(245,158,11,0.45); }
        .score-skip { background: rgba(148,163,184,0.2); color: #cbd5e1; border: 1px solid rgba(148,163,184,0.35); }
        .badge-wh { background: rgba(59,130,246,0.2); color: #60a5fa; }
        .badge-ebay { background: rgba(239,68,68,0.2); color: #f87171; }
        .badge-cat { background: rgba(127,127,127,0.16); color: var(--primary-text-color, #e6e6e6); }
        .time {
          font-size: 0.7rem;
          color: var(--secondary-text-color, #9aa0a6);
        }
        .price {
          font-size: 1rem;
          font-weight: 800;
          white-space: nowrap;
          color: var(--primary-text-color, #fff);
        }
        .deal-title {
          font-size: 0.94rem;
          font-weight: 600;
          color: var(--primary-text-color, #fff);
          text-decoration: none;
          line-height: 1.3;
          word-break: break-word;
        }
        .deal-title:hover {
          text-decoration: underline;
        }
        .deal-meta {
          font-size: 0.78rem;
          color: var(--secondary-text-color, #9aa0a6);
        }
        .deal-reason {
          font-size: 0.8rem;
          line-height: 1.35;
        }
        .deal-warn {
          font-size: 0.76rem;
          padding: 5px 8px;
          border-radius: 8px;
          background: rgba(245,158,11,0.14);
          border: 1px solid rgba(245,158,11,0.38);
          color: #fbbf24;
        }
        .deal-actions {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
          margin-top: 3px;
        }
        .btn {
          border: 1px solid var(--divider-color, rgba(255,255,255,0.16));
          background: rgba(127,127,127,0.12);
          color: var(--primary-text-color, #e6e6e6);
          border-radius: 8px;
          padding: 6px 10px;
          font-size: 0.78rem;
          font-weight: 600;
          text-decoration: none;
          cursor: pointer;
          line-height: 1.2;
        }
        .btn-primary {
          background: var(--primary-color, #03a9f4);
          border-color: var(--primary-color, #03a9f4);
          color: #fff;
        }
        .btn-star-active {
          background: rgba(245,197,24,0.22);
          border-color: rgba(245,197,24,0.65);
          color: #facc15;
        }
        .btn-dismiss {
          color: #f87171;
          border-color: rgba(248,113,113,0.4);
        }
        .btn-restore {
          color: #4ade80;
          border-color: rgba(74,222,128,0.45);
        }
        .empty {
          text-align: center;
          padding: 26px 12px;
          font-size: 0.88rem;
          color: var(--secondary-text-color, #9aa0a6);
        }
        .search-group {
          margin-bottom: 12px;
        }
        .group-title {
          font-size: 0.82rem;
          font-weight: 700;
          margin-bottom: 6px;
          color: var(--secondary-text-color, #9aa0a6);
        }
        .group-n {
          opacity: 0.7;
        }
        .search-list {
          display: flex;
          flex-direction: column;
          border: 1px solid var(--divider-color, rgba(255,255,255,0.12));
          border-radius: 10px;
          overflow: hidden;
        }
        .search-row {
          display: flex;
          align-items: center;
          border-bottom: 1px solid var(--divider-color, rgba(255,255,255,0.08));
          background: rgba(127,127,127,0.04);
        }
        .search-row:last-child {
          border-bottom: none;
        }
        .search-main {
          flex: 1 1 auto;
          display: flex;
          align-items: center;
          gap: 8px;
          padding: 9px 10px;
          cursor: pointer;
          min-width: 0;
        }
        .search-info {
          flex: 1 1 auto;
          min-width: 0;
        }
        .search-label {
          font-size: 0.85rem;
          font-weight: 600;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .search-status {
          font-size: 0.73rem;
          color: var(--secondary-text-color, #9aa0a6);
        }
        .search-link {
          padding: 9px 12px;
          color: var(--primary-color, #03a9f4);
          text-decoration: none;
          font-weight: 700;
          border-left: 1px solid var(--divider-color, rgba(255,255,255,0.08));
        }
        .chev {
          opacity: 0.6;
          font-size: 0.85rem;
        }
        .search-ads {
          padding: 6px 10px 8px;
          background: rgba(0,0,0,0.14);
          border-bottom: 1px solid var(--divider-color, rgba(255,255,255,0.08));
          display: flex;
          flex-direction: column;
          gap: 5px;
        }
        .mini-ad {
          display: flex;
          justify-content: space-between;
          gap: 8px;
          font-size: 0.78rem;
          color: var(--primary-text-color, #e6e6e6);
          text-decoration: none;
          padding: 3px 0;
        }
        .mini-ad-title {
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .mini-ad-price {
          font-weight: 700;
          white-space: nowrap;
        }
        .mini-ad-empty {
          font-size: 0.75rem;
          color: var(--secondary-text-color, #9aa0a6);
        }
        .toast {
          position: fixed;
          bottom: 18px;
          left: 50%;
          transform: translateX(-50%) translateY(20px);
          background: rgba(20,20,24,0.92);
          color: #fff;
          padding: 8px 16px;
          border-radius: 999px;
          font-size: 0.8rem;
          font-weight: 600;
          opacity: 0;
          pointer-events: none;
          transition: all 0.2s ease;
          z-index: 9999;
        }
        .toast.show {
          opacity: 1;
          transform: translateX(-50%) translateY(0);
        }
        @media (max-width: 520px) {
          .deal-card { gap: 10px; padding: 10px; }
          .thumb-wrap { flex: 0 0 56px; }
          .thumb { width: 56px; height: 56px; }
          .tab { font-size: 0.78rem; padding: 7px 4px; }
          .price { font-size: 0.92rem; }
        }
      </style>
      <ha-card>
        <div class="header">
          <div class="header-left">
            <div class="title">${esc(this._config.title || "Deal-Inbox")}</div>
            <div class="subtitle">${esc(data.state)} · Stand ${esc(data.lastCheck)}${data.ebayActive ? " · eBay aktiv" : ""}</div>
          </div>
          <div class="header-right">
            <button class="icon-btn" data-action="refresh" title="Neu laden">↻</button>
            <button class="watcher-toggle ${watcherOn ? "is-on" : ""}" data-action="toggle_watcher">${watcherOn ? "Aktiv" : "Pausiert"}</button>
          </div>
        </div>
        <div class="tabs">
          <button class="tab ${this._tab === "inbox" ? "active" : ""}" data-action="tab" data-value="inbox">
            🔥 Inbox<span class="tab-count">${inboxOpenCount}</span>
          </button>
          <button class="tab ${this._tab === "rejected" ? "active" : ""}" data-action="tab" data-value="rejected">
            🚫 Aussortiert<span class="tab-count">${rejectedOpenCount}</span>
          </button>
          <button class="tab ${this._tab === "searches" ? "active" : ""}" data-action="tab" data-value="searches">
            ⚙️ Suchen<span class="tab-count">${data.searches.length}</span>
          </button>
        </div>
        <div class="body">
          ${contentHtml}
        </div>
      </ha-card>
      <div class="toast ${this._toast ? "show" : ""}">${esc(this._toast)}</div>
    `;
  }
}

if (!customElements.get("willhaben-deals-card")) {
  customElements.define("willhaben-deals-card", WillhabenDealsCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "willhaben-deals-card")) {
  window.customCards.push({
    type: "willhaben-deals-card",
    name: "Willhaben Deal-Inbox",
    description: "Interaktive Deal-Inbox mit Tabs, Kategorie-Filtern, Ausblenden und Merken für Willhaben & eBay.",
  });
}
