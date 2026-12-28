import { find, make } from "./tools.js";

const AGENTS = [["planner", "Planner", "decides what to look for"], ["researcher", "Researcher", "uses the tools"], ["writer", "Writer", "writes from the evidence"], ["auditor", "Auditor", "checks every sentence"]];
const TOOLS = { figures: "Figures", compare: "Comparison", ranking: "Ranking", read_report: "Report search", read_all_reports: "Search in all reports", changes: "Changed wording", changes_everywhere: "Changed wording" };

export function startLog() {
  const agents = make("ol", { className: "agents" }, AGENTS.map(([name, title, text]) => {
    const node = make("li", {}, make("strong", { textContent: title }), make("span", { textContent: text }));
    node.dataset.agent = name;
    return node;
  }));
  const steps = make("ol", { className: "steps" });
  const status = make("p", { className: "doing", textContent: "Starting" });
  find("log").replaceChildren(agents, status, steps);
  const active = (name) => agents.querySelectorAll("li").forEach((node) => {
    if (node.classList.contains("on") && node.dataset.agent !== name) node.classList.add("done");
    node.classList.toggle("on", node.dataset.agent === name);
  });
  const add = (node) => {
    steps.append(node);
    find("log").scrollTop = find("log").scrollHeight;
    return node;
  };
  const open = new Map();
  return {
    status(event) { active(event.agent); status.textContent = event.text; },
    thinking(event) { add(make("li", { className: "thought", textContent: event.text })); },
    action(event) {
      active("researcher");
      status.textContent = "Collecting evidence";
      open.set(event.id, add(make("li", { className: "step" }, make("strong", { textContent: TOOLS[event.tool] ?? "Step" }), make("span", { textContent: event.text }))));
    },
    result(event, jump) {
      const node = open.get(event.id);
      node.classList.add(event.evidence.length ? "good" : "empty");
      node.append(make("small", {}, event.evidence.length ? event.evidence.map((one) => {
        const button = make("button", { type: "button", className: "tag", textContent: one.id.slice(1), title: one.title });
        button.addEventListener("click", () => jump(one.id));
        return button;
      }) : event.text));
    },
    finish(text, good = true) {
      active("");
      agents.querySelectorAll("li").forEach((node) => node.classList.remove("on"));
      status.textContent = text;
      status.classList.add(good ? "finished" : "failed");
    },
  };
}
