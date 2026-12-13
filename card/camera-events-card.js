/* camera-events-card: lists clips saved by tapo-h500-recordings, with thumbnails.
 * Click an event to play the clip inside the card.
 * Data: the sensor published by the sync service (attribute "events").
 * Options: entity (default sensor.camera_events), camera (filter by camera name),
 *          count (default 8), title.
 */
const TYPE_ICON = {
  "Person": "mdi:walk", "Vehicle": "mdi:car", "Fordon": "mdi:car", "Pet": "mdi:paw", "Djur": "mdi:paw",
  "Motion": "mdi:motion-sensor", "Rörelse": "mdi:motion-sensor",
  "Known face": "mdi:account-check", "Känt ansikte": "mdi:account-check",
  "Unknown face": "mdi:account-question", "Okänt ansikte": "mdi:account-question",
  "Doorbell": "mdi:doorbell", "Ringklocka": "mdi:doorbell", "Tamper": "mdi:alert", "Sabotage": "mdi:alert",
};
const TEXT = {
  en: { empty: "No saved events yet.", yesterday: "Yesterday", close: "Close", failed: "Could not play the clip." },
  sv: { empty: "Inga sparade händelser ännu.", yesterday: "Igår", close: "Stäng", failed: "Kunde inte spela klippet." },
};

class CameraEventsCard extends HTMLElement {
  setConfig(config) {
    this._config = { entity: "sensor.camera_events", count: 8, ...config };
    this._urls = {};
    this._playing = null;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
  }

  getCardSize() { return 4; }
  getGridOptions() { return { columns: 12, min_columns: 6 }; }

  set hass(hass) {
    this._hass = hass;
    const st = hass.states[this._config.entity];
    const sig = st ? st.attributes.updated + "|" + (st.attributes.events || []).length : "none";
    if (sig !== this._sig) { this._sig = sig; this._render(); }
  }

  _events() {
    const st = this._hass && this._hass.states[this._config.entity];
    let ev = (st && st.attributes.events) || [];
    if (this._config.camera) ev = ev.filter((e) => e.camera === this._config.camera);
    return ev.slice(0, this._config.count);
  }

  async _resolve(id) {
    if (this._urls[id]) return this._urls[id];
    const r = await this._hass.callWS({ type: "media_source/resolve_media", media_content_id: id, expires: 3600 });
    const url = this._hass.hassUrl(r.url);
    this._urls[id] = url;
    return url;
  }

  _when(e) {
    const day = (t) => { const x = new Date(t); return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`; };
    const today = day(Date.now());
    const d = e.time.slice(0, 10);
    const time = e.time.slice(11, 16);
    if (d === today) return time;
    const yest = day(Date.now() - 864e5);
    if (d === yest) return this._t("yesterday") + " " + time;
    return `${+d.slice(8, 10)}/${+d.slice(5, 7)} ${time}`;
  }

  _t(key) {
    const lang = ((this._hass && this._hass.language) || "en").slice(0, 2);
    return (TEXT[lang] || TEXT.en)[key];
  }

  _render() {
    if (!this.shadowRoot || !this._hass) return;
    const events = this._events();
    const showCam = !this._config.camera;
    const prefix = (e) => e.media.slice(0, e.media.length - e.file.length);
    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding: 12px 12px 6px; }
        .title { font-size: 16px; font-weight: 500; margin: 2px 4px 10px; color: var(--primary-text-color); }
        .player { position: relative; margin-bottom: 10px; border-radius: 12px; overflow: hidden; background: #000; }
        .player video { width: 100%; display: block; max-height: 60vh; }
        .player .close { position: absolute; top: 6px; right: 6px; background: rgba(0,0,0,.55); color: #fff;
          border: 0; border-radius: 50%; width: 32px; height: 32px; cursor: pointer; font-size: 18px; line-height: 32px; }
        .row { display: flex; align-items: center; gap: 12px; padding: 6px 4px; border-radius: 10px; cursor: pointer; }
        .row:hover { background: var(--secondary-background-color); }
        .row.active { background: rgba(var(--rgb-primary-color, 3,169,244), .15); }
        .thumb { width: 96px; height: 54px; border-radius: 8px; object-fit: cover; flex: none;
          background: var(--secondary-background-color); }
        .info { display: flex; flex-direction: column; min-width: 0; }
        .time { font-weight: 500; color: var(--primary-text-color); font-size: 14px; }
        .type { display: flex; align-items: center; gap: 4px; color: var(--secondary-text-color); font-size: 13px; }
        .type ha-icon { --mdc-icon-size: 16px; }
        .empty { color: var(--secondary-text-color); padding: 8px 4px 12px; }
      </style>
      <ha-card>
        ${this._config.title ? `<div class="title">${this._config.title}</div>` : ""}
        <div id="player"></div>
        ${events.length ? "" : `<div class="empty">${this._t("empty")}</div>`}
        ${events.map((e, i) => `
          <div class="row ${this._playing === e.media ? "active" : ""}" data-i="${i}">
            <img class="thumb" data-thumb="${prefix(e)}${e.image}" alt="">
            <div class="info">
              <span class="time">${this._when(e)}${showCam ? " · " + e.camera : ""}</span>
              <span class="type"><ha-icon icon="${TYPE_ICON[e.type] || "mdi:motion-sensor"}"></ha-icon>${
                (e.types && e.types.length ? e.types : [e.type]).join(", ")} · ${Math.max(1, e.end - e.start)} s</span>
            </div>
          </div>`).join("")}
      </ha-card>`;
    this.shadowRoot.querySelectorAll("img[data-thumb]").forEach(async (img) => {
      try { img.src = await this._resolve(img.dataset.thumb); } catch (_) { /* no thumbnail */ }
    });
    this.shadowRoot.querySelectorAll(".row").forEach((row) => {
      row.addEventListener("click", () => this._play(events[+row.dataset.i]));
    });
    if (this._playing) {
      const e = events.find((x) => x.media === this._playing);
      if (e) this._play(e, true); else this._playing = null;
    }
  }

  async _play(e, keep) {
    const box = this.shadowRoot.getElementById("player");
    if (!keep && this._playing === e.media) { this._stop(); return; }
    this._playing = e.media;
    this.shadowRoot.querySelectorAll(".row").forEach((r) => r.classList.remove("active"));
    const idx = this._events().findIndex((x) => x.media === e.media);
    const row = this.shadowRoot.querySelector(`.row[data-i="${idx}"]`);
    if (row) row.classList.add("active");
    if (keep && box.querySelector("video")) return;
    box.innerHTML = `<div class="player"><video controls playsinline></video>
      <button class="close" title="${this._t("close")}">✕</button></div>`;
    box.querySelector(".close").addEventListener("click", (ev) => { ev.stopPropagation(); this._stop(); });
    try {
      const v = box.querySelector("video");
      v.src = await this._resolve(e.media);
      v.play().catch(() => { v.muted = true; v.play().catch(() => {}); });
    } catch (err) {
      box.innerHTML = `<div class="empty">${this._t("failed")}</div>`;
    }
  }

  _stop() {
    this._playing = null;
    const box = this.shadowRoot.getElementById("player");
    if (box) box.innerHTML = "";
    this.shadowRoot.querySelectorAll(".row").forEach((r) => r.classList.remove("active"));
  }
}

customElements.define("camera-events-card", CameraEventsCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "camera-events-card", name: "Camera events", description: "Tapo H500 clips with inline playback" });
