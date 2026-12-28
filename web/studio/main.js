import { showAudit, showBrief, showWaiting } from "./brief.js";
import { makeCard } from "./cards.js";
import { showCompanies } from "./companies.js";
import { startLog } from "./log.js";
import { events, find, load, make, RECORDED } from "./tools.js";

const MISSIONS = [
  ["Dependence", "How dependent is NVIDIA on China, and what has changed in the last year?"],
  ["Turnaround", "Is Intel recovering? Look at the figures and at what the company now admits."],
  ["Rivals", "Compare Microsoft and Alphabet: growth, profitability and what limits their AI plans."],
  ["Credit view", "What should worry a lender to Boeing?"],
  ["Whole market", "For which companies have tariffs turned from a possible risk into a real cost?"],
  ["Strategy", "What does the planned acquisition mean for the finances of Netflix?"],
];
const state = { run: 0, id: null, brief: null };
let busy = false;

class Cards extends Map {
  copy(label) {
    const node = makeCard(this.get(label));
    node.removeAttribute("data-card");
    return node;
  }
}

function room(open) {
  find("home").hidden = open;
  find("room").hidden = !open;
  find("fresh").hidden = !open;
}

function jump(label, gentle = false) {
  const card = document.querySelector(`[data-card="${label}"]`);
  document.querySelectorAll(".card.lit").forEach((node) => node.classList.remove("lit"));
  if (!card) return;
  card.classList.add("lit");
  const board = find("cards");
  if (board.scrollHeight > board.clientHeight + 4) board.scrollTo({ top: card.offsetTop - board.offsetTop - 12, behavior: "smooth" });
  else if (!gentle) card.scrollIntoView({ block: "center", behavior: "smooth" });
}

function player(question) {
  const mine = (state.run += 1);
  const log = startLog();
  const cards = new Cards();
  room(true);
  state.id = null;
  find("cards").replaceChildren();
  showWaiting(question);
  scrollTo(0, 0);
  const put = (list) => {
    for (const card of list) {
      cards.set(card.id, card);
      find("cards").append(makeCard(card));
    }
    find("board").querySelector("h2").textContent = cards.size ? `Evidence, ${cards.size} pieces` : "Evidence";
  };
  return {
    current: () => mine === state.run,
    play(event) {
      if (event.type === "start") put(event.evidence);
      if (event.type === "status") log.status(event);
      if (event.type === "thinking") log.thinking(event);
      if (event.type === "action") log.action(event);
      if (event.type === "result") {
        put(event.evidence);
        log.result(event, jump);
      }
      if (event.type === "brief") {
        state.brief = event.brief;
        showBrief(question, event.brief, cards, jump, (next) => research(next, state.id));
      }
      if (event.type === "audit") showAudit(question, state.brief, event.results);
      if (event.type === "done") log.finish(`Finished in ${event.seconds} seconds with ${event.calls} model calls`);
      if (event.type === "saved") {
        state.id = event.id;
        history.replaceState(null, "", `#${event.id}`);
      }
      if (event.type === "problem") this.fail(event.detail);
    },
    fail(text) {
      log.finish("Stopped", false);
      find("brief").replaceChildren(make("p", { className: "question", textContent: question }), make("p", { className: "problem", textContent: text }));
    },
  };
}

async function research(question, follows = null) {
  if (busy) return;
  busy = true;
  const show = player(question);
  try {
    const answer = await load("/api/investigations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question, follows }) });
    for await (const event of events(answer)) if (show.current()) show.play(event);
  } catch (error) {
    if (show.current()) show.fail(error.message);
  } finally {
    busy = false;
  }
}

const pause = (ms) => new Promise((done) => { setTimeout(done, ms); });
const WAIT = { status: 650, thinking: 900, action: 280, result: 420, brief: 1300, audit: 300 };

async function replay(id) {
  const run = await (await load(`/api/investigations/${id}`)).json();
  const show = player(run.question);
  const fast = matchMedia("(prefers-reduced-motion: reduce)").matches;
  for (const event of run.events) {
    if (!show.current()) return;
    show.play(event);
    if (!fast) await pause(WAIT[event.type] ?? 0);
  }
  if (show.current()) state.id = id;
}

async function home() {
  state.run += 1;
  room(false);
  const runs = await load("/api/investigations").then((answer) => answer.json()).catch(() => []);
  if (RECORDED) {
    find("form").hidden = true;
    find("recorded").hidden = false;
    find("about").textContent = "Recorded research";
    find("missions").replaceChildren(...runs.map((run) => {
      const button = make("button", { type: "button" }, make("strong", { textContent: run.question }), make("span", { textContent: run.title }));
      button.addEventListener("click", () => { location.hash = run.id; });
      return button;
    }));
    return;
  }
  find("earlier").hidden = !runs.length;
  find("runs").replaceChildren(...runs.map((run) => make("li", {}, make("a", { href: `#${run.id}` }, make("strong", { textContent: run.title }), make("span", { textContent: run.question })))));
}

function route() {
  const id = location.hash.slice(1);
  if (id && id === state.id) return;
  if (/^[0-9a-f]{12}$/.test(id)) replay(id).catch(home);
  else home();
}

const root = document.documentElement;
const theme = () => { find("theme").textContent = root.dataset.theme === "dark" ? "Light" : "Dark"; };
find("theme").addEventListener("click", () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  theme();
  try {
    localStorage.setItem("theme", root.dataset.theme);
  } catch {
    return;
  }
});
theme();

function offer(list) {
  find("missions").replaceChildren(...list.map(([name, text]) => {
    const button = make("button", { type: "button" }, make("strong", { textContent: name }), make("span", { textContent: text }));
    button.addEventListener("click", () => { find("question").value = text; research(text); });
    return button;
  }));
}

function choose(company, questions) {
  find("about").textContent = `Questions about ${company.name}`;
  offer(questions);
  find("question").value = `${company.name}: `;
  find("question").focus({ preventScroll: true });
  scrollTo({ top: 0, behavior: "smooth" });
}

if (!RECORDED) offer(MISSIONS);
showCompanies(choose);
find("which").addEventListener("click", (event) => {
  event.preventDefault();
  find("companies").scrollIntoView({ behavior: "smooth" });
  find("search").focus({ preventScroll: true });
});
find("form").addEventListener("submit", (event) => { event.preventDefault(); research(find("question").value); });
find("question").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey) return;
  event.preventDefault();
  find("form").requestSubmit();
});
find("fresh").addEventListener("click", () => { state.id = null; if (!location.hash || location.hash === "#") home(); });
addEventListener("hashchange", route);
route();
