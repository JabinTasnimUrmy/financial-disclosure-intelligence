import { find, make, RECORDED } from "./tools.js";

export function showWaiting(question) {
  find("brief").replaceChildren(make("p", { className: "question", textContent: question }), make("div", { className: "waiting", ariaHidden: "true" }, Array.from({ length: 9 }, () => make("i"))));
}

let writeTags;

export function showBrief(question, brief, cards, jump, next) {
  const known = new Map(brief.sentences.map((sentence) => [sentence.id, sentence]));
  writeTags = (evidence) => evidence.map((label) => {
    const button = make("button", { type: "button", className: "tag", textContent: label.slice(1), title: cards.get(label)?.title ?? "" });
    button.addEventListener("click", () => jump(label));
    button.addEventListener("pointerenter", () => jump(label, true));
    return button;
  });
  const write = (id) => {
    const sentence = known.get(id);
    const node = make("span", { className: `said unchecked ${sentence.kind}` }, sentence.text, writeTags(sentence.evidence), " ");
    node.dataset.sentence = id;
    return node;
  };
  const used = new Set();
  const once = (label) => !used.has(label) && used.add(label);
  const sections = brief.sections.map((section) => make("section", {}, make("h2", { textContent: section.heading }), make("p", {}, section.sentences.map(write)),
    make("div", { className: "shown" }, section.show.filter((label) => cards.has(label) && cards.get(label).kind !== "passage" && once(label)).map((label) => cards.copy(label)))));
  const ask = make("form", { className: "follow" }, make("label", { htmlFor: "follow", textContent: "Continue this research" }), make("div", {}, make("input", { id: "follow", minLength: 10, maxLength: 500, required: true, autocomplete: "off", placeholder: "Ask the next question" }), make("button", { type: "submit", textContent: "Continue" })));
  ask.addEventListener("submit", (event) => { event.preventDefault(); next(ask.querySelector("input").value); });
  const more = brief.next_questions.map((text) => {
    const button = make("button", { type: "button", textContent: text });
    button.addEventListener("click", () => next(text));
    return button;
  });
  find("brief").replaceChildren(make("p", { className: "question", textContent: question }), make("h1", { textContent: brief.title }), make("p", { className: "answer" }, brief.answer.map(write)), make("div", { id: "verdict", className: "verdict", textContent: "The auditor has not finished yet." }), ...sections,
    brief.missing.length ? make("section", { className: "missing" }, make("h2", { textContent: "What this research does not cover" }), make("ul", {}, brief.missing.map((text) => make("li", { textContent: text })))) : "",
    RECORDED ? "" : make("div", { className: "next" }, more, ask));
}

const count = (number) => `${number} ${number === 1 ? "sentence" : "sentences"}`;

export function showAudit(question, brief, results) {
  const texts = new Map([["T", brief.title], ...brief.sentences.map((sentence) => [sentence.id, sentence.text])]);
  for (const { id, follows, corrected } of results) {
    if (id === "T") {
      if (!follows || corrected) document.querySelector("#brief h1").textContent = corrected ? corrected.text : question;
      continue;
    }
    const node = document.querySelector(`[data-sentence="${id}"]`);
    node.classList.remove("unchecked");
    if (corrected) node.replaceChildren(corrected.text, ...writeTags(corrected.evidence), " ");
    if (!follows) node.remove();
  }
  document.querySelectorAll("#brief > section > p").forEach((text) => { if (!text.children.length) text.parentElement.remove(); });
  const answer = document.querySelector("#brief .answer");
  if (!answer.children.length) answer.textContent = "No sentence of the short answer passed the audit.";
  const checked = results.filter((result) => result.id !== "T");
  const corrected = results.filter((result) => result.corrected);
  const failed = results.filter((result) => !result.follows);
  const lines = checked.filter((result) => result.corrected).length;
  const out = checked.filter((result) => !result.follows).length;
  const notes = [lines && `${count(lines)} corrected`, out && `${count(out)} taken out`].filter(Boolean);
  const box = find("verdict");
  box.classList.add("ready");
  box.replaceChildren(make("p", {}, make("strong", { textContent: `${checked.length - lines - out} of ${checked.length} sentences passed the audit at once. ` }), notes.length ? `${notes.join(", ")}.` : "Nothing had to be changed."));
  if (corrected.length || failed.length) {
    box.append(make("details", {}, make("summary", { textContent: "Show what the auditor changed and why" }), make("ul", {}, [...corrected, ...failed].map((result) => make("li", {},
      make("del", { textContent: texts.get(result.id) }), make("span", { textContent: ` ${result.reason}` }),
      result.corrected ? make("span", { className: "instead", textContent: `Now: ${result.corrected.text}` }) : "")))));
  }
}
