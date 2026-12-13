"use strict";
const tg = window.Telegram.WebApp;
const view = document.getElementById("view");
const tabs = document.getElementById("tabs");
const TERMS = [["", "Без срока"], ["1h", "1 час"], ["12h", "12 ч"], ["1d", "1 день"], ["7d", "7 дней"], ["30d", "30 дней"], ["4w", "4 недели"]];
let token = "", role = "", current = "home", back = null;

// Только textContent: данные с сервера никогда не становятся разметкой
function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.flat(Infinity).filter(c => c != null && c !== false));
  return node;
}
const card = (...c) => el("div", { class: "card" }, c);
const row = (a, b, attrs) => el("div", { class: "row", ...attrs }, el("span", {}, a), el("span", { class: "hint" }, b));

function size(n) {
  const units = ["Б", "КБ", "МБ", "ГБ", "ТБ"];
  let i = 0;
  while (n >= 1024 && i < 4) { n /= 1024; i++; }
  return (i ? n.toFixed(1) : n) + " " + units[i];
}
function duration(s) {
  const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  return d ? `${d} д ${h} ч` : h ? `${h} ч ${m} мин` : `${m} мин`;
}
const ago = ts => ts ? duration(Math.max(0, Date.now() / 1000 - ts)) + " назад" : "не было";
const date = ts => ts ? new Date(ts * 1000).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" }) : "без срока";

function toast(text) {
  const t = document.getElementById("toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.hidden = true), 3500);
}
const confirmBox = text => new Promise(done => tg.showConfirm(text, done));

async function api(path, data) {
  const res = await fetch("/api/" + path, {
    method: data === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(json.error || "Ошибка " + res.status);
  return json;
}

// Обёртка кнопки: блокирует повторное нажатие и показывает ошибку
const action = fn => async event => {
  const button = event.currentTarget;
  button.disabled = true;
  try { await fn(); tg.HapticFeedback.notificationOccurred("success"); }
  catch (e) { toast(e.message); tg.HapticFeedback.notificationOccurred("error"); }
  finally { button.disabled = false; }
};
const btn = (label, fn, kind) => el("button", { class: "btn " + (kind || ""), onclick: action(fn) }, label);

function render(...nodes) {
  view.replaceChildren(...nodes.flat(Infinity).filter(Boolean));
  window.scrollTo(0, 0);
}
function setBack(fn) {
  if (back) tg.BackButton.offClick(back);
  back = fn;
  if (fn) { tg.BackButton.onClick(fn); tg.BackButton.show(); } else tg.BackButton.hide();
}

function chart(history, value, title, format) {
  const max = Math.max(1, ...history.map(value));
  const bars = history.map(d => {
    const bar = el("i", { title: `${d.day}: ${format(value(d))}` });
    bar.style.height = (value(d) / max * 100) + "%";
    bar.addEventListener("click", () => toast(`${d.day}: ${format(value(d))}`));
    return bar;
  });
  return card(el("div", { class: "hint" }, `${title} за 30 дней, максимум ${format(max)}`), el("div", { class: "chart" }, bars));
}

function chips(options, selected, onPick) {
  const box = el("div", { class: "chips" });
  for (const [value, label] of options) {
    const b = el("button", { type: "button", class: value === selected ? "sel" : "" }, label);
    b.addEventListener("click", () => {
      box.querySelectorAll("button").forEach(x => x.classList.remove("sel"));
      b.classList.add("sel");
      onPick(value);
    });
    box.append(b);
  }
  return box;
}

function clientRow(c) {
  const state = c.blocked ? "off" : c.online ? "on" : "";
  const used = c.month_rx + c.month_tx;
  let bar = null;
  if (c.limit_bytes) {
    const fill = el("i");
    fill.style.width = Math.min(100, used / c.limit_bytes * 100) + "%";
    bar = el("div", { class: "bar" }, fill);
  }
  const sub = c.blocked ? (c.blocked === "limit" ? "отключён: лимит" : "отключён")
    : c.online ? "в сети" : ago(c.last_seen);
  return el("div", { class: "card tap", onclick: () => showClient(c.name) },
    el("div", { class: "row" },
      el("span", {}, el("span", { class: "dot " + state }), el("span", { class: "name" }, c.name), el("div", { class: "hint" }, sub)),
      el("span", { class: "hint" }, size(used), el("div", {}, duration(c.month_online)))), bar);
}

async function home() {
  const o = await api("overview");
  const up = o.check.service && o.check.service.active && o.check.ok;
  const s = o.system, month = o.clients.reduce((a, c) => a + c.month_rx + c.month_tx, 0);
  const tile = (value, label) => card(el("div", { class: "big" }, value), el("div", { class: "hint" }, label));
  render(
    el("h1", {}, (up ? "🟢 VPN работает" : "🔴 VPN не работает")),
    el("div", { class: "grid" },
      tile(`${o.clients.filter(c => c.online).length} / ${o.clients.length}`, "в сети / всего"),
      tile(size(month), "трафик за месяц"),
      tile(duration(s.uptime), "сервер без перезагрузки"),
      tile(s.load[0].toFixed(2), `нагрузка, ядер: ${s.cpus}`)),
    el("h2", {}, "Трафик"),
    chart(o.history, d => d.rx + d.tx, "Трафик", size),
    chart(o.history, d => d.online, "Время в сети (сумма по клиентам)", duration),
    el("h2", {}, "Сервер"),
    card(row("Адрес", `${o.check.endpoint}:${o.check.port.number}`), row("Протокол", "AmneziaWG " + o.check.protocol),
      row("Память", `${size(s.mem_used)} из ${size(s.mem_total)}`), row("Диск", `${size(s.disk_used)} из ${size(s.disk_total)}`),
      s.reboot ? row("⚠️ Нужна перезагрузка", "после обновления") : null));
}

async function clientsTab() {
  const list = await api("clients");
  const box = el("div");
  const search = el("input", { placeholder: "Поиск по имени", type: "search" });
  const draw = () => {
    const q = search.value.toLowerCase();
    const found = list.filter(c => c.name.toLowerCase().includes(q));
    box.replaceChildren(...(found.length ? found.map(clientRow) : [el("p", { class: "hint center" }, "Никого не найдено")]));
  };
  search.addEventListener("input", draw);
  render(el("h1", {}, `Клиенты: ${list.length}`), search, el("div", { class: "hint" }, "Трафик и время — за этот месяц"), box);
  draw();
}

async function showClient(name) {
  const path = "clients/" + encodeURIComponent(name);
  const c = await api(path);
  setBack(() => open(current));
  const act = (what, data) => api(`${path}/${what}`, data || {});
  const reload = () => showClient(name);
  const limit = el("input", { type: "number", min: "0", step: "1", inputmode: "decimal", placeholder: "ГБ в месяц, 0 — без лимита", value: c.limit_bytes ? +(c.limit_bytes / 1073741824).toFixed(2) : "" });
  const newName = el("input", { value: name, maxlength: "63", autocapitalize: "off", autocomplete: "off" });
  let term = "30d";
  const configBox = el("div");
  render(
    el("h1", {}, el("span", { class: "dot " + (c.blocked ? "off" : c.online ? "on" : "") }), name),
    card(row("Статус", c.blocked ? (c.blocked === "limit" ? "отключён по лимиту" : "отключён вручную") : c.online ? "в сети" : "не в сети"),
      row("Был в сети", ago(c.last_seen)), row("IP в VPN", c.ip), row("Действует до", date(c.expires_at))),
    el("h2", {}, "Использование"),
    card(row("Скачано за месяц", size(c.month_tx)), row("Отправлено за месяц", size(c.month_rx)),
      row("Время в сети за месяц", duration(c.month_online)), row("Всего трафика", size(c.total_rx + c.total_tx)),
      row("Всего времени", duration(c.total_online))),
    chart(c.history, d => d.rx + d.tx, "Трафик", size),
    chart(c.history, d => d.online, "Время в сети", duration),
    el("h2", {}, "Конфиг"),
    card(btn("Показать QR и текст", async () => {
      const cfg = await api(path + "/config");
      configBox.replaceChildren(cfg.qr ? el("img", { class: "qr", alt: "QR", src: "data:image/png;base64," + cfg.qr }) : "", el("pre", {}, cfg.conf));
    }), btn("Прислать файлом в чат", async () => { await act("send"); toast("Отправил в чат с ботом"); }, "soft"), configBox),
    el("h2", {}, "Срок"),
    card(chips(TERMS.slice(1), term, v => (term = v)),
      btn("Продлить на выбранное", async () => { await act("expiry", { mode: c.expires_at ? "extend" : "set", term }); await reload(); }),
      btn("Задать от сегодня", async () => { await act("expiry", { mode: "set", term }); await reload(); }, "soft"),
      c.expires_at ? btn("Сделать бессрочным", async () => { await act("expiry", { mode: "clear" }); await reload(); }, "soft") : null,
      el("p", { class: "hint" }, "Когда срок истечёт, клиент удаляется.")),
    el("h2", {}, "Лимит трафика"),
    card(limit, btn("Сохранить лимит", async () => { await act("limit", { limit_gb: limit.value || 0 }); await reload(); }),
      el("p", { class: "hint" }, "При превышении клиент отключается до начала следующего месяца.")),
    el("h2", {}, "Управление"),
    card(btn(c.blocked ? "Включить" : "Временно отключить", async () => { await act("block", { blocked: !c.blocked }); await reload(); }, "soft"),
      newName, btn("Переименовать", async () => { await act("rename", { new: newName.value.trim() }); await showClient(newName.value.trim()); }, "soft"),
      btn("Перевыпустить конфиг", async () => {
        if (await confirmBox("Перевыпустить? Конфиг нужно будет заново импортировать.")) { await act("regen"); toast("Готово"); }
      }, "soft"),
      btn("Удалить клиента", async () => {
        if (await confirmBox(`Удалить ${name}? Его конфиг перестанет работать.`)) { await act("delete"); open("clients"); }
      }, "red")));
}

async function addTab() {
  let term = "";
  const name = el("input", { placeholder: "Имя: например Ivan_Phone", maxlength: "63", autocapitalize: "off", autocomplete: "off" });
  const limit = el("input", { type: "number", min: "0", inputmode: "decimal", placeholder: "Лимит, ГБ в месяц (необязательно)" });
  render(el("h1", {}, "Новый клиент"),
    card(name, el("p", { class: "hint" }, "Латиница, цифры, _ и -")),
    el("h2", {}, "Срок"), card(chips(TERMS, term, v => (term = v)), el("p", { class: "hint" }, "Когда срок истечёт, клиент удаляется.")),
    el("h2", {}, "Лимит"), card(limit),
    btn("Создать", async () => {
      const value = name.value.trim();
      await api("clients", { name: value, term, limit_gb: limit.value || 0 });
      current = "clients";
      await showClient(value);
      toast("Клиент создан. Конфиг — ниже на этой странице");
    }));
}

async function settingsTab() {
  const s = await api("settings");
  const post = (what, data) => api("settings/" + what, data || {});
  const nodes = [el("h1", {}, "Настройки"), el("h2", {}, "VPN"),
    card(btn("Перезапустить VPN", async () => {
      if (await confirmBox("Перезапустить VPN? Клиенты ненадолго отключатся.")) { await post("restart"); toast("Перезапущен"); }
    }, "soft"))];
  if (s.role === "owner") {
    const password = el("input", { type: "password", placeholder: "Новый пароль бэкапа", autocomplete: "new-password" });
    const hour = el("select", {}, [...Array(24).keys()].map(h => el("option", { value: h, selected: h === s.backup_hour }, `${h}:00`)));
    hour.addEventListener("change", () => post("backup_hour", { hour: Number(hour.value) }).then(() => toast("Сохранено"), e => toast(e.message)));
    const admin = el("input", { inputmode: "numeric", placeholder: "Telegram ID нового админа" });
    nodes.push(el("h2", {}, "Бэкап моего сервера"),
      card(row("Последний", s.backup_last || "ещё не было"), el("p", { class: "hint" }, "Приходит каждый день в этот час (время сервера):"), hour,
        password, btn("Сохранить пароль", async () => { await post("backup_password", { password: password.value }); password.value = ""; toast("Пароль сохранён. Запомните его"); }, "soft"),
        btn("Прислать бэкап сейчас", async () => { await post("backup_now"); toast("Отправил в чат"); await settingsTab(); })),
      el("h2", {}, "Поделиться ботом"),
      card(el("p", { class: "hint" }, "Установщик без ваших ключей, клиентов и токена. Друг запускает его на своём сервере и отвечает на вопросы."),
        btn("Прислать установщик для друга", async () => { await post("installer"); toast("Отправил в чат"); })),
      el("h2", {}, "Админы"),
      card(s.admins.map(id => row(String(id), "удалить ✕", { class: "row tap", onclick: async () => {
          if (await confirmBox(`Удалить админа ${id}?`)) { await post("admin_del", { id }); await settingsTab(); }
        } })), admin, btn("Добавить админа", async () => { await post("admin_add", { id: admin.value.trim() }); await settingsTab(); }, "soft")),
      el("h2", {}, "Журнал"),
      card(s.journal.length ? s.journal.map(j => row(`${j[2]} ${j[3]}`, `${date(j[0])} · ${j[1]}`)) : el("p", { class: "hint" }, "Пусто")));
  }
  render(nodes);
}

const PAGES = { home, clients: clientsTab, add: addTab, settings: settingsTab };
async function open(tab) {
  current = tab;
  setBack(null);
  tabs.querySelectorAll("button").forEach(b => b.classList.toggle("sel", b.dataset.tab === tab));
  try { await PAGES[tab](); }
  catch (e) { render(el("p", { class: "center" }, e.message), btn("Повторить", () => open(tab))); }
}

(async () => {
  tg.ready();
  tg.expand();
  try {
    const session = await api("auth", { initData: tg.initData });
    token = session.token;
    role = session.role;
  } catch (e) {
    render(el("p", { class: "center" }, tg.initData ? e.message + ". Закройте и откройте панель снова." : "Откройте эту страницу из Telegram."));
    return;
  }
  tabs.hidden = false;
  tabs.querySelectorAll("button").forEach(b => b.addEventListener("click", () => open(b.dataset.tab)));
  open("home");
})();
