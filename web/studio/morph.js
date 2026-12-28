import { make, year } from "./tools.js";

const quiet = matchMedia("(prefers-reduced-motion: reduce)");
const plain = (word) => word.toLowerCase().replace(/[^\p{L}\p{N}%$]/gu, "");

export function compareWords(old, now) {
  const [a, b] = [old.split(/\s+/).filter(Boolean), now.split(/\s+/).filter(Boolean)];
  const table = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i -= 1) {
    for (let j = b.length - 1; j >= 0; j -= 1) {
      table[i][j] = plain(a[i]) === plain(b[j]) ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
    }
  }
  const parts = [];
  const push = (kind, word) => {
    if (parts.at(-1)?.kind === kind) parts.at(-1).words.push(word);
    else parts.push({ kind, words: [word] });
  };
  let [i, j] = [0, 0];
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && plain(a[i]) === plain(b[j])) {
      push("same", b[j]);
      i += 1;
      j += 1;
    } else if (i < a.length && (j === b.length || table[i + 1][j] >= table[i][j + 1])) {
      push("old", a[i]);
      i += 1;
    } else {
      push("now", b[j]);
      j += 1;
    }
  }
  return parts;
}

export const partsOf = (finding) => (finding.old && finding.new ? compareWords(finding.old, finding.new)
  : [{ kind: finding.new ? "now" : "old", words: (finding.new || finding.old).split(/\s+/) }]);

export function snippet(finding, reach = 9) {
  const parts = partsOf(finding);
  if (parts.length === 1) {
    const words = parts[0].words;
    return make("span", { className: "snippet" }, make(parts[0].kind === "now" ? "ins" : "del", { textContent: words.slice(0, 34).join(" ") + (words.length > 34 ? " \u2026" : "") }));
  }
  const nodes = [];
  parts.forEach((part, place) => {
    if (part.kind !== "same") {
      nodes.push(make(part.kind === "now" ? "ins" : "del", { textContent: part.words.join(" ") }), " ");
      return;
    }
    const [first, last] = [place === 0, place === parts.length - 1];
    const words = part.words;
    if (first && words.length > reach) nodes.push(`\u2026 ${words.slice(-reach).join(" ")} `);
    else if (last && words.length > reach) nodes.push(`${words.slice(0, reach).join(" ")} \u2026`);
    else if (!first && !last && words.length > reach * 2) nodes.push(`${words.slice(0, reach).join(" ")} \u2026 ${words.slice(-reach).join(" ")} `);
    else nodes.push(`${words.join(" ")} `);
  });
  return make("span", { className: "snippet" }, nodes);
}

export function morph(company, finding, play = true) {
  const parts = partsOf(finding);
  const whole = parts.length === 1;
  const total = whole ? parts[0].words.length : 0;
  const words = parts.flatMap((part) => part.words.map((word, place) => {
    const node = make("span", { className: whole ? `ink ${part.kind}` : place ? part.kind : `${part.kind} first`, textContent: whole || part.kind === "same" ? `${word} ` : `${word}\u00a0` });
    if (whole) node.style.setProperty("--place", place);
    return node;
  }));
  const length = (finding.new || finding.old).length;
  const text = make("p", { className: `sentence ${length > 520 ? "long" : length > 260 ? "middle" : ""}` }, words);
  text.style.setProperty("--total", total);
  const range = make("input", { type: "range", min: 0, max: 1000, value: play && !quiet.matches ? 0 : 1000 });
  range.setAttribute("aria-label", "Move between the two reports");
  const sides = [["before", 0], ["now", 1000]].map(([name, value]) => {
    const button = make("button", { type: "button", className: name }, year(company[name]));
    button.addEventListener("click", () => slide(value));
    return button;
  });
  const box = make("div", { className: "morph" }, text, make("div", { className: "time" }, sides[0], range, sides[1]));
  let frame = 0;
  const place = () => {
    const at = range.value / 1000;
    box.style.setProperty("--t", at);
    range.setAttribute("aria-valuetext", at < 0.5 ? year(company.before) : year(company.now));
    sides[0].classList.toggle("on", at < 0.5);
    sides[1].classList.toggle("on", at >= 0.5);
  };
  const slide = (goal, wait = 0) => {
    cancelAnimationFrame(frame);
    if (quiet.matches) {
      range.value = goal;
      place();
      return;
    }
    const from = Number(range.value);
    let start;
    const step = (now) => {
      start ??= now + wait;
      const part = Math.min(1, Math.max(0, (now - start) / 1300));
      range.value = from + (goal - from) * (part < 0.5 ? 2 * part * part : 1 - (2 - 2 * part) ** 2 / 2);
      place();
      if (part < 1 && box.isConnected) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
  };
  range.addEventListener("input", () => { cancelAnimationFrame(frame); place(); });
  box.measure = () => {
    for (const word of words) if (!word.classList.contains("same") && !whole) {
      word.style.maxWidth = "none";
      word.style.setProperty("--w", `${Math.ceil(word.getBoundingClientRect().width + 1)}px`);
      word.style.maxWidth = "";
    }
  };
  place();
  document.fonts.ready.then(() => {
    box.measure();
    if (play && !quiet.matches) slide(1000, 900);
  });
  box.toggle = () => slide(range.value > 500 ? 0 : 1000);
  return box;
}
