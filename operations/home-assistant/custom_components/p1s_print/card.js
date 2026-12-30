// Print desk card: choose a sliced file, a plate and a filament slot, confirm, print.
// The server repeats every check; this page only explains them early.
const time = (s) => {
  const m = Math.max(1, Math.round(s / 60));
  return m < 60 ? `${m} นาที` : `${Math.floor(m / 60)} ชม. ${m % 60} นาที`;
};
const make = (tag, props = {}, ...children) => {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...children.filter((c) => c !== null && c !== undefined));
  return el;
};
const CSS = `
  .body { padding: 16px; display: grid; gap: 14px; }
  .job { display: grid; grid-template-columns: 72px 1fr; gap: 12px; align-items: center; width: 100%;
    text-align: start; padding: 8px; border: 1px solid var(--divider-color); border-radius: 12px;
    background: none; color: inherit; font: inherit; cursor: pointer; }
  .job[aria-pressed="true"] { border: 2px solid var(--primary-color); padding: 7px; }
  .job img, .job .none { width: 72px; height: 72px; object-fit: contain; border-radius: 8px;
    background: var(--secondary-background-color); }
  .name { font-weight: 600; overflow-wrap: anywhere; }
  .small { color: var(--secondary-text-color); font-size: 0.9em; }
  label.field { display: grid; gap: 4px; }
  select { font: inherit; min-height: 44px; padding: 0 10px; border-radius: 8px; color: inherit;
    border: 1px solid var(--divider-color); background: var(--card-background-color); }
  label.tick { display: flex; gap: 10px; align-items: center; min-height: 44px; }
  label.tick input { width: 22px; height: 22px; flex: none; }
  button.main { font: inherit; font-weight: 600; min-height: 48px; border: 0; border-radius: 12px;
    background: var(--primary-color); color: var(--text-primary-color); cursor: pointer; }
  button.main:disabled { background: var(--secondary-background-color);
    color: var(--secondary-text-color); cursor: not-allowed; }
  button.add { font: inherit; min-height: 44px; border-radius: 12px; cursor: pointer; color: inherit;
    border: 1px dashed var(--divider-color); background: none; }
  button:focus-visible, select:focus-visible, input:focus-visible {
    outline: 3px solid var(--primary-color); outline-offset: 2px; }
  .bad { color: var(--error-color); }
`;

class P1sPrintCard extends HTMLElement {
  setConfig(config) {
    this.config = config;
    this.data = { jobs: [], printer: null };
    this.pictures = {};
    this.pick = { slot: 1 };
    this.message = null;
    this.busy = false;
    // True until the latest refresh succeeds: nothing can be confirmed or started on old data.
    this.stale = true;
    this.requests = 0;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
  }
  getCardSize() {
    return 6;
  }
  getGridOptions() {
    return { columns: "full" };
  }
  set hass(hass) {
    this._hass = hass;
    // Reload when the printer or a slot changes, not on every state change in the house.
    const watch = new Set(this.data.printer?.watch);
    const now = Object.keys(hass.states)
      .filter((id) => /_print_status$/.test(id) || watch.has(id))
      .map((id) => hass.states[id].last_updated)
      .join();
    if (now !== this.seen) {
      this.seen = now;
      // A clear-bed confirmation is only good for the printer as it was when it was ticked.
      this.pick.bed = false;
      this.pick.near = false;
      this.load();
    }
  }
  disconnectedCallback() {
    for (const url of Object.values(this.pictures)) if (url) URL.revokeObjectURL(url);
    this.pictures = {};
    this.seen = undefined;
  }
  async call(path, options = {}) {
    const res = await this._hass.fetchWithAuth(`/api/p1s_print/${path}`, options);
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.error || "ระบบตอบกลับผิดปกติ");
    return body;
  }
  async load() {
    const request = ++this.requests;
    this.stale = true;
    this.draw();
    try {
      const data = await this.call("jobs");
      if (request !== this.requests) return; // a newer refresh is on its way
      this.data = data;
      this.loaded = true;
      this.stale = false;
    } catch (err) {
      if (request !== this.requests) return;
      this.say(err.message, true);
    }
    this.draw();
    for (const job of this.data.jobs) {
      for (const p of job.plates) {
        const name = `${job.id}/${p.plate}`;
        if (!p.picture || name in this.pictures) continue;
        this.pictures[name] = null;
        const res = await this._hass.fetchWithAuth(`/api/p1s_print/picture/${name}`);
        if (res.ok) {
          this.pictures[name] = URL.createObjectURL(await res.blob());
          this.draw();
        }
      }
    }
  }
  say(text, bad = false) {
    this.message = { text, bad };
  }
  async upload(file) {
    this.busy = true;
    this.say("กำลังเพิ่มไฟล์...");
    this.draw();
    try {
      await this.call(`jobs?name=${encodeURIComponent(file.name)}`, { method: "POST", body: file });
      this.say("เพิ่มไฟล์แล้ว");
    } catch (err) {
      this.say(err.message, true);
    }
    this.busy = false;
    await this.load();
  }
  async start() {
    const { job, plate, slot, bed, near } = this.pick;
    this.busy = true;
    this.say("กำลังส่งงานเข้าเครื่อง อาจใช้เวลาสักครู่...");
    this.draw();
    try {
      await this.call("start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: job,
          plate,
          slot,
          bed_clear: bed === true,
          nearby: near === true,
        }),
      });
      this.say("เครื่องเริ่มทำงานแล้ว ดูชั้นแรกให้ติดฐานดีก่อนเดินออกไป");
    } catch (err) {
      this.say(err.message, true);
    }
    // Every print needs a fresh confirmation.
    this.pick.bed = false;
    this.pick.near = false;
    this.busy = false;
    await this.load();
  }
  row(job, p) {
    const { pick } = this;
    const url = this.pictures[`${job.id}/${p.plate}`];
    const facts = [
      time(p.seconds),
      `${p.grams.toFixed(0)} กรัม`,
      p.filaments.map((f) => f.type).join(", "),
    ];
    const row = make(
      "button",
      { className: "job", type: "button", disabled: this.busy },
      url ? make("img", { src: url, alt: "" }) : make("div", { className: "none" }),
      make(
        "div",
        {},
        make("div", {
          className: "name",
          textContent: job.title + (job.plates.length > 1 ? ` (แผ่น ${p.plate})` : ""),
        }),
        make("div", { className: "small", textContent: facts.join(" · ") }),
        p.bed ? make("div", { className: "small", textContent: `แผ่นฐาน: ${p.bed}` }) : null,
      ),
    );
    row.setAttribute("aria-pressed", String(pick.job === job.id && pick.plate === p.plate));
    row.onclick = () => {
      Object.assign(pick, { job: job.id, plate: p.plate, bed: false, near: false });
      this.message = null;
      this.draw();
    };
    return row;
  }
  controls(printer) {
    const { pick } = this;
    const select = make("select", { disabled: this.busy });
    for (const n of [1, 2, 3, 4]) {
      const tray = printer.trays[n];
      const full = tray?.empty === false;
      select.append(
        make("option", {
          value: n,
          selected: n === pick.slot,
          disabled: !full,
          textContent: `ช่อง ${n}: ${full ? tray.name : "ว่าง"}`,
        }),
      );
    }
    select.onchange = () => {
      pick.slot = Number(select.value);
      this.draw();
    };
    const parts = [make("label", { className: "field" }, "ใช้เส้นจาก", select)];
    for (const [name, text] of [
      ["bed", "ฐานพิมพ์ว่างและสะอาดแล้ว"],
      ["near", "มีคนอยู่ใกล้เครื่องตอนเริ่มพิมพ์"],
    ]) {
      const box = make("input", {
        type: "checkbox",
        checked: pick[name] === true,
        disabled: this.busy || this.stale,
      });
      box.onchange = () => {
        pick[name] = box.checked;
        this.draw();
      };
      parts.push(make("label", { className: "tick" }, box, text));
    }
    const ready =
      ["idle", "finish", "failed"].includes(printer.status) && printer.online === "on";
    const go = make("button", {
      className: "main",
      type: "button",
      textContent: ready ? "เริ่มพิมพ์" : "เครื่องยังไม่ว่าง",
      disabled: this.busy || this.stale || !ready || !pick.bed || !pick.near,
    });
    go.onclick = () => this.start();
    return [...parts, go];
  }
  draw() {
    if (!this.shadowRoot) return;
    const { jobs, printer } = this.data;
    const { pick } = this;
    const body = make("div", { className: "body" });
    if (this.loaded && !jobs.length) {
      body.append(
        make("div", {
          className: "small",
          textContent: "ยังไม่มีไฟล์พร้อมพิมพ์ เพิ่มไฟล์ .3mf ที่สไลซ์สำหรับ P1S แล้ว",
        }),
      );
    }
    for (const job of jobs) for (const p of job.plates) body.append(this.row(job, p));
    const file = make("input", { type: "file", accept: ".3mf", hidden: true });
    file.onchange = () => file.files[0] && this.upload(file.files[0]);
    const add = make("button", {
      className: "add",
      type: "button",
      textContent: "เพิ่มไฟล์ .3mf",
      disabled: this.busy,
    });
    add.onclick = () => file.click();
    body.append(file, add);
    const chosen = jobs
      .find((j) => j.id === pick.job)
      ?.plates.find((p) => p.plate === pick.plate);
    if (chosen && printer) body.append(...this.controls(printer));
    const status = make("div", {
      className: this.message?.bad ? "bad" : "",
      textContent: this.message?.text || this.data.error || "",
    });
    status.setAttribute("role", "status");
    body.append(status);
    this.shadowRoot.replaceChildren(
      make("style", { textContent: CSS }),
      make("ha-card", { header: this.config.title || "เลือกงานพิมพ์" }, body),
    );
  }
}
if (!customElements.get("p1s-print-card")) customElements.define("p1s-print-card", P1sPrintCard);
