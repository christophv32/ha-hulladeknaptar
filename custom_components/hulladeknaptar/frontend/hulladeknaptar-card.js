/* Hulladéknaptár – Lovelace card. Bundled with the integration, no resource setup needed. */
const PLATFORM = "hulladeknaptar";
const KIND = {
  vegyes: ["Vegyes", "#5f6b7a", "mdi:trash-can"], szelektiv: ["Szelektív", "#f2b90c", "mdi:recycle"], zold: ["Zöldhulladék", "#4a9d3f", "mdi:leaf"],
  bio: ["Biohulladék", "#8a5a2b", "mdi:sprout"], fenyofa: ["Fenyőfa", "#1f7a5a", "mdi:pine-tree"], papir: ["Papír", "#2f7fe0", "mdi:newspaper-variant"], muanyag: ["Műanyag", "#f08a24", "mdi:bottle-soda"],
  uveg: ["Üveg", "#12a594", "mdi:bottle-wine"], konyhai: ["Konyhai hulladék", "#9a6236", "mdi:food-apple"], lom: ["Lomtalanítás", "#8b5cf6", "mdi:sofa"] };
const MONTHS = ["január", "február", "március", "április", "május", "június", "július", "augusztus", "szeptember", "október", "november", "december"];
const SHORT = ["jan.", "febr.", "márc.", "ápr.", "máj.", "jún.", "júl.", "aug.", "szept.", "okt.", "nov.", "dec."];
const DAYS = ["vasárnap", "hétfő", "kedd", "szerda", "csütörtök", "péntek", "szombat"];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const at = (iso) => new Date(`${iso}T12:00`);
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const noon = () => { const n = new Date(); n.setHours(12, 0, 0, 0); return n; };
const away = (s) => Math.round((at(s) - noon()) / 864e5);
const when = (n) => (n === 0 ? "ma" : n === 1 ? "holnap" : `${n} nap múlva`);
const dark = (k) => k === "szelektiv"; // white is hard to read on yellow

// a wheelie bin in the colour of the type
const bin = (k) => {
  const [name, color, icon] = KIND[k] || [k, "#888", "mdi:trash-can"];
  return `<div class="bin" style="--c:${color}" title="${esc(name)}"><svg viewBox="0 0 64 76" aria-hidden="true">
    <path class="lid" d="M6 15c0-3 2-5 5-5h12l2-4h14l2 4h12c3 0 5 2 5 5v4H6z"/><path class="body" d="M9 22h46l-4 44c-.3 3-2 5-5 5H18c-3 0-4.7-2-5-5z"/>
    <circle cx="19" cy="71" r="5" fill="#20262e"/><circle cx="45" cy="71" r="5" fill="#20262e"/></svg><ha-icon class="${dark(k) ? "dk" : ""}" icon="${icon}"></ha-icon></div>`;
};

class HulladeknaptarCard extends HTMLElement {
  static getStubConfig() { return {}; }

  static getConfigForm() {
    const labels = { title: "Cím", entity: "Melyik naptár", design: "Megjelenés", calendar: "Havi naptár", list: "Következő napok típusonként", button: "„Kitettem” gomb" };
    const helpers = { entity: "Üresen hagyva az elsőt mutatja.", title: "Üresen hagyva a település és az utca." };
    return {
      schema: [
        { name: "entity", selector: { entity: { filter: { integration: PLATFORM, domain: "sensor" } } } },
        { type: "grid", name: "", schema: [
          { name: "title", selector: { text: {} } },
          { name: "design", selector: { select: { mode: "dropdown", options: [{ value: "szines", label: "Színes" }, { value: "minimal", label: "Minimalista" }, { value: "tema", label: "A felület témája szerint" }] } } }] },
        { type: "grid", name: "", schema: [
          { name: "list", default: true, selector: { boolean: {} } }, { name: "calendar", selector: { boolean: {} } }, { name: "button", default: true, selector: { boolean: {} } }] },
      ],
      computeLabel: (s) => labels[s.name], computeHelper: (s) => helpers[s.name],
    };
  }

  setConfig(config) {
    this._config = { list: true, calendar: false, button: true, design: "szines", ...config };
    this._key = ""; if (this._hass) this.hass = this._hass;
  }
  getCardSize() { return (this._config?.calendar ? 5 : 0) + (this._config?.design === "minimal" ? 2 : 4); }
  connectedCallback() { this._timer = setInterval(() => { if (this._hass) this.hass = this._hass; }, 60000); }
  disconnectedCallback() { clearInterval(this._timer); }

  set hass(hass) {
    this._hass = hass;
    const mine = Object.values(hass.entities || {}).filter((e) => e.platform === PLATFORM && e.translation_key === "kovetkezo");
    // any sensor of the calendar will do
    const device = this._config.entity && hass.entities?.[this._config.entity]?.device_id;
    const id = (device ? mine.find((e) => e.device_id === device) : this._config.entity ? null : mine[0])?.entity_id;
    const state = id && hass.states[id];
    const key = JSON.stringify([id, state?.last_updated, this._config, iso(new Date()), this._month]);
    if (key === this._key) return;
    this._key = key; this._name = hass.devices?.[hass.entities?.[id]?.device_id]; this._render(state);
  }

  _render(state) {
    const root = this.shadowRoot || this.attachShadow({ mode: "open" }), c = this._config, a = state?.attributes || {};
    const days = (a.naptar || []).filter((d) => away(d.nap) >= 0), next = days[0], n = next && away(next.nap);
    const title = c.title || this._name?.name_by_user || this._name?.name || "Hulladéknaptár";
    const main = next?.tipusok[0], [, color] = KIND[main] || ["", "#4a9d3f"];
    const date = next && at(next.nap);
    const names = next ? next.tipusok.map((k, i) => (i ? KIND[k][0].toLowerCase() : KIND[k][0])).join(", ").replace(/, ([^,]*)$/, " és $1") : "";
    const seen = new Set(), rows = [];
    days.forEach((d) => d.tipusok.forEach((k) => { if (!seen.has(k)) { seen.add(k); rows.push([k, d.nap]); } }));
    if (c.design === "minimal") root.innerHTML = `<style>${CSS}</style><ha-card class="minimal">
      <div class="line"><div class="mi">${(next?.tipusok || ["vegyes"]).slice(0, 3).map((k) => `<ha-icon style="color:color-mix(in srgb,${KIND[k][1]} 78%,var(--primary-text-color))" icon="${KIND[k][2]}"></ha-icon>`).join("")}</div>
        <div class="txt">${c.title ? `<div class="t">${esc(c.title)}</div>` : ""}
          <div class="mb">${!state ? "Nincs beállítva a hulladéknaptár" : !next ? "Nincs ismert szállítási nap" : esc(names)}</div>
          ${next ? `<div class="ms"><b class="${n <= 1 && !a.kint ? "near" : ""}">${n === 0 ? "Ma" : n === 1 ? "Holnap" : `${n} nap múlva`}</b> · ${SHORT[date.getMonth()]} ${date.getDate()}., ${DAYS[date.getDay()]}</div>` : ""}</div>
        ${next && c.button && n <= 1 ? `<button class="out ${a.kint ? "on" : ""}" title="${a.kint ? "Már kint van" : "Kitettem"}" aria-label="${a.kint ? "Már kint van" : "Kitettem"}"><ha-icon icon="mdi:check"></ha-icon></button>` : ""}</div>
      ${c.list && rows.some(([, d]) => d !== next.nap) ? `<div class="later">${rows.filter(([, d]) => d !== next.nap).map(([k, d]) => `<span title="${when(away(d))}"><i style="background:${KIND[k][1]}"></i>${KIND[k][0]} <em>${SHORT[at(d).getMonth()]} ${at(d).getDate()}.</em></span>`).join("")}</div>` : ""}
      ${c.calendar && state ? this._calendar(a.naptar || []) : ""}</ha-card>`;
    else root.innerHTML = `<style>${CSS}</style><ha-card class="${esc(c.design)}">
      <div class="hero ${n <= 1 && !a.kint ? "soon" : ""} ${dark(main) ? "yellow" : ""}" style="--h:${color}"><div class="txt"><div class="t">${esc(title)}</div>
        ${!state ? `<div class="big">Nincs beállítva a hulladéknaptár</div>` : !next ? `<div class="big">Nincs ismert szállítási nap</div>`
      : `<div class="big">${n === 0 ? "Ma" : n === 1 ? "Holnap" : `${n} nap múlva`}</div><div class="s"><b>${esc(names)}</b></div>
          <div class="s">${MONTHS[date.getMonth()]} ${date.getDate()}., ${DAYS[date.getDay()]}</div>`}
        ${next && c.button && n <= 1 ? `<button class="out ${a.kint ? "on" : ""}"><ha-icon icon="mdi:${a.kint ? "check-circle" : "trash-can-outline"}"></ha-icon>${a.kint ? "Már kint van" : "Kitettem"}</button>` : ""}</div>
        ${next ? `<div class="bins">${next.tipusok.slice(0, 3).map(bin).join("")}</div>` : ""}</div>
      ${c.list && rows.length ? `<div class="list">${rows.map(([k, d]) => this._row(k, d)).join("")}</div>` : ""}
      ${c.calendar && state ? this._calendar(a.naptar || []) : ""}</ha-card>`;
    root.querySelector(".out")?.addEventListener("click", (e) => {
      e.currentTarget.disabled = true;
      this._hass.callService(PLATFORM, "kitettem", { azonosito: a.azonosito, kint: !a.kint });
    });
    root.querySelectorAll("[data-m]").forEach((b) => b.addEventListener("click", () => { this._month = (this._month || 0) + Number(b.dataset.m); this.hass = this._hass; }));
  }

  _row(k, d) {
    const [name, color, icon] = KIND[k], day = at(d), n = away(d);
    return `<div class="row" style="--c:${color}"><div class="ic ${dark(k) ? "dk" : ""}"><ha-icon icon="${icon}"></ha-icon></div><div class="n">${name}</div>
      <div class="d">${SHORT[day.getMonth()]} ${day.getDate()}., ${DAYS[day.getDay()]}<span class="${n <= 1 ? "near" : ""}">${when(n)}</span></div></div>`;
  }

  _calendar(days) {
    const now = noon(), shift = this._month || 0, first = new Date(now.getFullYear(), now.getMonth() + shift, 1, 12);
    const by = Object.fromEntries(days.map((d) => [d.nap, d.tipusok])), last = days.length ? at(days[days.length - 1].nap) : now;
    const count = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate(), lead = (first.getDay() + 6) % 7;
    const cells = Array.from({ length: count }, (_, i) => {
      const d = new Date(first); d.setDate(i + 1);
      const kinds = by[iso(d)] || [], cls = [iso(d) === iso(now) ? "today" : "", d < now && iso(d) !== iso(now) ? "past" : ""].join(" ");
      return `<div class="c ${cls}" title="${esc(kinds.map((k) => KIND[k][0]).join(", "))}"><span>${i + 1}</span><div>${kinds.map((k) => `<i style="background:${KIND[k][1]}"></i>`).join("")}</div></div>`;
    });
    const more = new Date(first.getFullYear(), first.getMonth() + 1, 1, 0) <= last;
    return `<div class="cal"><div class="head"><button data-m="-1" title="Előző hónap" ${shift <= 0 ? "disabled" : ""}><ha-icon icon="mdi:chevron-left"></ha-icon></button><b>${first.getFullYear()}. ${MONTHS[first.getMonth()]}</b>
      <button data-m="1" title="Következő hónap" ${more ? "" : "disabled"}><ha-icon icon="mdi:chevron-right"></ha-icon></button></div>
      <div class="grid">${["H", "K", "Sze", "Cs", "P", "Szo", "V"].map((w) => `<em>${w}</em>`).join("")}${"<div></div>".repeat(lead)}${cells.join("")}</div></div>`;
  }
}

const CSS = `
ha-card{overflow:hidden;container-type:inline-size}
.hero{position:relative;display:flex;align-items:center;gap:12px;padding:18px;color:#fff;background:linear-gradient(135deg,color-mix(in srgb,var(--h) 86%,#000),color-mix(in srgb,var(--h) 55%,#0d1b2a))}
.txt{flex:1;min-width:0}.t{font-size:13px;opacity:.9}.big{font-size:32px;font-weight:800;letter-spacing:-.6px;line-height:1.15;margin-top:2px}.s{font-size:14.5px;margin-top:3px;opacity:.95}
.yellow{background:linear-gradient(135deg,#8a6a08,#3d3208)}
.tema .hero{background:none;color:var(--primary-text-color)}
.bins{display:flex;align-items:flex-end;flex:none}.bin{position:relative;width:74px;margin-left:-14px;filter:drop-shadow(0 4px 6px rgba(0,0,0,.35))}.bin:first-child{margin-left:0}
.bin svg{display:block;width:100%}.lid{fill:color-mix(in srgb,var(--c) 82%,#fff)}.body{fill:var(--c)}.bin svg path{stroke:rgba(255,255,255,.55);stroke-width:1.2}
.bin ha-icon{position:absolute;left:0;right:0;top:44%;text-align:center;--mdc-icon-size:28px;color:#fff;display:flex;justify-content:center}.bin .dk{color:#3a2d00}
.soon .bin:first-child{animation:wob 2.6s ease-in-out infinite;transform-origin:50% 95%}@keyframes wob{0%,72%,100%{transform:rotate(0)}78%{transform:rotate(-5deg)}84%{transform:rotate(4deg)}90%{transform:rotate(-2deg)}}
@media (prefers-reduced-motion:reduce){.soon .bin:first-child{animation:none}}
.out{display:inline-flex;align-items:center;gap:7px;margin-top:12px;height:38px;padding:0 15px;border:0;border-radius:19px;font:inherit;font-size:14px;font-weight:700;cursor:pointer;background:#fff;color:#1d2733;--mdc-icon-size:19px}
.out.on{background:rgba(255,255,255,.22);color:inherit}.tema .out{background:var(--primary-color);color:var(--text-primary-color,#fff)}.tema .out.on{background:var(--secondary-background-color);color:var(--primary-text-color)}.out:disabled{opacity:.6}
.list{padding:6px 0}.row{display:flex;align-items:center;gap:12px;padding:9px 16px}.row+.row{border-top:1px solid var(--divider-color)}
.ic{flex:none;width:36px;height:36px;border-radius:11px;display:grid;place-items:center;background:var(--c);color:#fff;--mdc-icon-size:21px}.ic.dk{color:#3a2d00}
.n{flex:1;min-width:0;font-weight:600;font-size:15px;color:var(--primary-text-color)}.d{text-align:right;font-size:13px;color:var(--primary-text-color)}.d span{display:block;color:var(--secondary-text-color);font-size:12.5px}.d .near{color:#e8890c;font-weight:700}
.cal{padding:6px 14px 16px;border-top:1px solid var(--divider-color)}.head{display:flex;align-items:center;justify-content:space-between;color:var(--primary-text-color);font-size:15px}
.head button{width:38px;height:38px;border:0;border-radius:50%;background:none;color:inherit;cursor:pointer;display:grid;place-items:center}.head button:disabled{opacity:.25;cursor:default}
.grid{display:grid;grid-template-columns:repeat(7,1fr);gap:3px;text-align:center}.grid em{font-style:normal;font-size:11.5px;color:var(--secondary-text-color);padding:2px 0}
.c{min-height:36px;border-radius:9px;padding-top:5px;font-size:13px;color:var(--primary-text-color);box-sizing:border-box}.c:has(i){background:var(--secondary-background-color);font-weight:700}.c.past{opacity:.4}.c.today{box-shadow:inset 0 0 0 2px var(--primary-color)}
.c div{display:flex;justify-content:center;gap:3px;margin-top:3px}.c i{width:9px;height:9px;border-radius:50%}
.line{display:flex;align-items:center;gap:14px;padding:14px 16px;color:var(--primary-text-color)}.mi{display:flex;gap:4px;--mdc-icon-size:26px}
.mb{font-size:16px;font-weight:600;line-height:1.3}.ms{font-size:13.5px;color:var(--secondary-text-color);margin-top:1px}.ms b{font-weight:600}.ms .near{color:#e8890c}
.minimal .t{color:var(--secondary-text-color);opacity:1}
.minimal .out{flex:none;margin:0;width:40px;height:40px;padding:0;justify-content:center;border-radius:50%;background:none;border:1.5px solid var(--divider-color);color:var(--secondary-text-color)}
.minimal .out.on{background:#43a047;border-color:#43a047;color:#fff}
.later{display:flex;flex-wrap:wrap;gap:4px 16px;padding:0 16px 14px;font-size:13px;color:var(--primary-text-color)}.later i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px}.later em{font-style:normal;color:var(--secondary-text-color)}
@container (max-width:340px){.big{font-size:26px}.bin{width:58px}.bin ha-icon{--mdc-icon-size:22px}}
`;

// Home Assistant swaps the element registry while it starts, so register once more afterwards.
const register = () => { if (!customElements.get("hulladeknaptar-card")) customElements.define("hulladeknaptar-card", class extends HulladeknaptarCard {}); };
register();
customElements.whenDefined("home-assistant").then(register);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "hulladeknaptar-card")) {
  window.customCards.push({ type: "hulladeknaptar-card", name: "Hulladéknaptár", description: "Melyik kukát kell kitenni, és mikor.", preview: true });
}
