export const find = (id) => document.getElementById(id);

export function make(tag, options = {}, ...children) {
  const node = Object.assign(document.createElement(tag), options);
  node.append(...children.flat().filter((child) => child !== null && child !== undefined && child !== false && child !== ""));
  return node;
}

export function draw(tag, attributes = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

export const year = (report) =>
  new Date(`${report.period_end}T00:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });

export const source = (url, text) => url && make("a", { href: url, target: "_blank", rel: "noopener", textContent: text });

export const RECORDED = location.hostname.endsWith("github.io") || location.search === "?recorded";
const FILES = { "/api/companies": "companies.json", "/api/investigations": "research.json" };

export async function load(address, options) {
  if (RECORDED) address = `recorded/${FILES[address] ?? `${address.split("/").pop()}.json`}`;
  let answer;
  try {
    answer = await fetch(address, options);
  } catch {
    throw new Error("The service does not answer. Check that it is running.");
  }
  if (!answer.ok) {
    const body = await answer.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "The question needs between 10 and 500 characters.");
  }
  return answer;
}

export async function* events(answer) {
  const reader = answer.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    const lines = (rest + value).split("\n");
    rest = lines.pop();
    for (const line of lines) if (line) yield JSON.parse(line);
  }
}
