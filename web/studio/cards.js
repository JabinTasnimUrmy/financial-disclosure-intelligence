import { morph } from "./morph.js";
import { draw, make, source, year } from "./tools.js";

const short = (point, quarters) => {
  const end = new Date(`${point.end}T00:00:00Z`);
  return end.toLocaleDateString("en-GB", quarters ? { month: "short", year: "2-digit", timeZone: "UTC" } : { year: "numeric", timeZone: "UTC" });
};
const brief = (text) => text.replace(/[\d,]+\.\d\d(?= )/, (found) => Number(found.replaceAll(",", "")).toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 })).replace(" trillion", " tn").replace(" billion", " bn").replace(" million", " m");

function series(card) {
  const [width, height, top, bottom] = [360, 170, 22, 22];
  const values = card.points.map((point) => point.value);
  const [low, high] = [Math.min(0, ...values), Math.max(0, ...values)];
  const y = (value) => top + ((high - value) / (high - low || 1)) * (height - top - bottom);
  const step = width / card.points.length;
  const wide = Math.min(step * 0.62, 46);
  const svg = draw("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": card.text });
  card.points.forEach((point, place) => {
    const middle = step * (place + 0.5);
    const last = place === card.points.length - 1;
    const bar = draw("rect", { x: middle - wide / 2, y: Math.min(y(point.value), y(0)), width: wide, height: Math.max(Math.abs(y(point.value) - y(0)), 1.5), rx: 3, class: last ? "last" : "" });
    const title = draw("title");
    title.textContent = `${point.shown} ${point.when}`;
    bar.append(title);
    const amount = draw("text", { x: middle, y: Math.min(y(point.value), y(0)) - 6, "text-anchor": "middle", class: "amount" });
    amount.textContent = card.points.length > 6 && place % 2 === (card.points.length % 2) ? "" : brief(point.shown);
    const label = draw("text", { x: middle, y: height - 5, "text-anchor": "middle" });
    label.textContent = short(point, card.quarters);
    svg.append(bar, amount, label);
  });
  const latest = card.points.at(-1);
  const move = latest.change === null || latest.change === undefined ? "" : `, ${latest.change > 0 ? "+" : "\u2212"}${Math.abs(latest.change).toFixed(1)}% against a year before`;
  return [svg, make("p", {}, `${latest.shown} ${latest.when}${move}. `, source(latest.url, `Form ${latest.form}`))];
}

function table(card) {
  const most = Math.max(...card.rows.map((row) => Math.abs(row.value)), 1e-9);
  return make("ol", { className: "bars" }, card.rows.map((row) => {
    const bar = make("i");
    bar.style.width = `${Math.max((Math.abs(row.value) / most) * 100, 0.6)}%`;
    if (row.value < 0) bar.className = "minus";
    return make("li", {}, make("span", { textContent: row.name }), make("b", { textContent: brief(row.shown) }), make("span", { className: "track" }, bar));
  }));
}

function passage(card) {
  const lines = card.passage.split("\n").filter((line) => line.trim()).map((line) => line.split(" | "));
  const width = Math.max(...lines.map((cells) => cells.length));
  const text = width === 1 ? lines.map(([line]) => make("p", { textContent: line }))
    : make("table", {}, make("tbody", {}, lines.map((cells) => make("tr", {}, cells.length === 1 ? make("td", { colSpan: width, textContent: cells[0] })
      : [make("td", { textContent: cells[0] }), ...Array.from({ length: width - cells.length }, () => make("td")), ...cells.slice(1).map((cell) => make("td", { textContent: cell }))]))));
  const box = make("div", { className: "quote" }, text);
  const more = make("button", { type: "button", className: "link", textContent: "Show the whole passage" });
  more.addEventListener("click", () => {
    const open = box.classList.toggle("open");
    more.textContent = open ? "Show less" : "Show the whole passage";
  });
  return [box, make("p", {}, more, " ", source(card.url, "Open the report"))];
}

function change(card) {
  return [morph(card, card, false), make("p", {}, `${card.why} `, source(card.now.url, `Report of ${year(card.now)}`))];
}

const list = (card) => make("ol", { className: "names" }, card.rows.map((row) => make("li", {}, make("b", { textContent: row.name }), make("span", { textContent: row.shown }))));

const KINDS = { series, table, passage, change, list };

export function makeCard(card) {
  const node = make("section", { className: `card ${card.kind}`, tabIndex: -1 }, make("h3", {}, make("span", { className: "tag", textContent: card.id.slice(1) }), card.title), KINDS[card.kind](card));
  node.dataset.card = card.id;
  return node;
}
