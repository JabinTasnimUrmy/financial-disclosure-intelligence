import { find, load, make, RECORDED, year } from "./tools.js";

const ABOUT = [
  ["Risks", (name) => `What are the biggest risks for ${name}, and which of them are new?`],
  ["What changed", (name) => `What does ${name} say differently in its annual report than a year ago?`],
  ["Growth", (name) => `How have the revenue and the profit of ${name} developed since 2021, and why?`],
  ["Credit view", (name) => `What should worry a lender to ${name}?`],
  ["Latest quarter", (name) => `Has ${name} become stronger or weaker in the latest quarters?`],
  ["Rivals", (name) => `How does ${name} compare with similar companies in growth and profitability?`],
];
const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

export async function showCompanies(choose) {
  const rows = await load("/api/companies").then((answer) => answer.json()).catch(() => []);
  find("companies").hidden = find("which").hidden = !rows.length;
  if (!rows.length) return;
  find("which").textContent = `See the ${rows.length} companies`;
  if (RECORDED) find("hint").textContent = "The full application answers questions about every company in this list.";
  find("companies").querySelector("h2").textContent = RECORDED ? `The ${rows.length} companies in the collection` : `The ${rows.length} companies you can ask about`;
  const groups = new Map();
  for (const row of rows) groups.set(row.sector, [...(groups.get(row.sector) ?? []), row]);
  const lines = [...groups].sort((one, two) => two[1].length - one[1].length).map(([sector, members]) => {
    const names = members.map((row) => {
      const button = make("button", { type: "button", disabled: RECORDED, textContent: row.name, title: `${row.ticker}, annual report for the year to ${year(row)}` });
      button.addEventListener("click", () => {
        find("sectors").querySelector(".chosen")?.classList.remove("chosen");
        button.classList.add("chosen");
        choose(row, ABOUT.map(([title, text]) => [title, text(row.name)]));
      });
      return { button, words: plain(`${row.name} ${row.ticker} ${sector}`) };
    });
    return { names, node: make("section", {}, make("h3", { textContent: sector }), make("div", {}, names.map((one) => one.button))) };
  });
  find("sectors").replaceChildren(...lines.map((line) => line.node));
  find("search").addEventListener("input", (event) => {
    const wanted = plain(event.target.value.trim());
    let left = 0;
    for (const { names, node } of lines) {
      for (const { button, words } of names) button.hidden = !words.includes(wanted);
      const shown = names.filter((one) => !one.button.hidden).length;
      node.hidden = !shown;
      left += shown;
    }
    find("nobody").hidden = left > 0;
  });
}
