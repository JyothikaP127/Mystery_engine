import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import halvard from "../../test/fixtures/cases/halvard-station.json";
import wexcombe from "../../test/fixtures/cases/wexcombe-sapphire.json";
import { renderApp } from "../../test/helpers";
import { apiError, json, mockApi } from "../../test/mockApi";
import { caseStorageKey } from "./useCaseProgress";

const DETAIL = "GET /api/cases/wexcombe-sapphire";
const ACCUSE = "POST /api/cases/wexcombe-sapphire/accuse";
const HINT = "POST /api/cases/wexcombe-sapphire/hint";

const ANSWER: Record<string, Record<string, string>> = {
  "Where was each guest at 22:00?": {
    "Delphine Moreau": "Conservatory", "Rufus Hale": "Terrace", "Priya Nandakumar": "Library", "Tobias Wren": "Kitchen",
  },
  "In what order did the guests arrive?": {
    "Delphine Moreau": "4th to arrive", "Rufus Hale": "2nd to arrive", "Priya Nandakumar": "3rd to arrive", "Tobias Wren": "1st to arrive",
  },
};

type User = ReturnType<typeof userEvent.setup>;

async function openCase(routes: Parameters<typeof mockApi>[0] = {}) {
  const api = mockApi({ [DETAIL]: () => json(wexcombe), ...routes });
  renderApp("/cases/wexcombe-sapphire");
  await screen.findByRole("heading", { level: 1, name: "The Wexcombe Sapphire" });
  return api;
}

const tab = (name: string) => screen.getByRole("tab", { name });

async function fillAccusation(user: User, answers = ANSWER) {
  await user.click(tab("Accusation"));
  for (const [question, rows] of Object.entries(answers)) {
    const group = screen.getByRole("group", { name: question });
    for (const [suspect, option] of Object.entries(rows)) {
      const select = within(group).getByRole("combobox", { name: suspect });
      await user.selectOptions(select, within(select).getByRole("option", { name: new RegExp(`^${option}`) }));
    }
  }
}

describe("Case workspace: loading and navigation", () => {
  it("shows the briefing with objectives and the culprit question", async () => {
    await openCase();
    expect(tab("Briefing")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText(/Lady Imelda Wexcombe invited four guests/)).toBeInTheDocument();
    expect(screen.getByText("Name the guest who took the sapphire.")).toBeInTheDocument();
    expect(screen.getByText("Who took the Wexcombe Sapphire?")).toBeInTheDocument();
  });

  it("switches sections with the keyboard without losing notes", async () => {
    const user = userEvent.setup();
    await openCase();
    await user.type(screen.getByLabelText("Case notes"), "Check the pollen");
    tab("Briefing").focus();
    await user.keyboard("{ArrowRight}");
    expect(tab("Suspects")).toHaveFocus();
    expect(tab("Suspects")).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{ArrowRight}{ArrowRight}");
    expect(tab("Timeline")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByLabelText("Case notes")).toHaveValue("Check the pollen");
  });

  it("retries a failed load and reports unknown cases", async () => {
    const user = userEvent.setup();
    mockApi({ [DETAIL]: [() => new TypeError("Failed to fetch"), () => json(wexcombe)] });
    renderApp("/cases/wexcombe-sapphire");
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be reached");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { level: 1, name: "The Wexcombe Sapphire" })).toBeInTheDocument();
  });

  it("does not offer a retry for a case that does not exist", async () => {
    mockApi({ "GET /api/cases/nope": () => apiError(404, "case_not_found", "No published case has that name.") });
    renderApp("/cases/nope");
    expect(await screen.findByRole("alert")).toHaveTextContent("No published case has that name.");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });
});

describe("Case workspace: suspects, evidence, timeline", () => {
  it("opens a suspect profile with alibi marked as an unverified claim", async () => {
    const user = userEvent.setup();
    await openCase();
    await user.click(tab("Suspects"));
    const toggle = screen.getByRole("button", { name: /Priya Nandakumar/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    const profile = screen.getByText(/admiring the orchids/).closest("p")!;
    expect(profile).toHaveTextContent("Their claim, unverified");
    expect(screen.getByText(/Recommended with Tobias Wren/)).toBeInTheDocument();
  });

  it("distinguishes evidence that bears on the solution from background", async () => {
    const user = userEvent.setup();
    await openCase();
    await user.click(tab("Evidence"));
    const list = screen.getByRole("list", { name: "Evidence" });
    expect(within(list).getByRole("button", { name: /The cook's statement/ })).toHaveTextContent("Case fact");
    expect(within(list).getByRole("button", { name: /A broken wine glass/ })).toHaveTextContent("Background");
    await user.click(within(list).getByRole("button", { name: /A broken wine glass/ }));
    expect(screen.getByText("Background: it does not change who did what.")).toBeInTheDocument();
  });

  it("creates and removes tentative connections, shown as hypotheses on the board", async () => {
    const user = userEvent.setup();
    await openCase();
    await user.click(tab("Evidence"));
    await user.click(screen.getByRole("button", { name: /Spotless evening shoes/ }));
    const form = screen.getByRole("group", { name: "Connect Spotless evening shoes" });
    await user.selectOptions(within(form).getByLabelText("This evidence"), "clears");
    await user.selectOptions(within(form).getByLabelText("Connect to"), "suspect:priya");
    await user.click(within(form).getByRole("button", { name: "Add connection" }));
    expect(screen.getByText("speaks for Priya Nandakumar")).toBeInTheDocument();

    const stored = JSON.parse(window.localStorage.getItem(caseStorageKey("wexcombe-sapphire", 1))!);
    expect(stored.hypotheses).toEqual([
      { id: "shoes:suspect:priya:clears", evidenceId: "shoes", targetType: "suspect", targetId: "priya", stance: "clears" },
    ]);

    await user.click(tab("Board"));
    const connections = screen.getByRole("heading", { name: "Your evidence connections" }).closest("section")!;
    expect(connections).toHaveTextContent("Spotless evening shoes speaks for Priya Nandakumar");
    expect(connections).toHaveTextContent("Your hypothesis");
    await user.click(within(connections).getByRole("button", { name: "Remove" }));
    expect(connections).toHaveTextContent("No connections yet");
  });

  it("orders the timeline and separates events of unknown order", async () => {
    const user = userEvent.setup();
    await openCase();
    await user.click(tab("Timeline"));
    const known = screen.getByRole("heading", { name: "Known sequence" }).closest("section")!;
    const titles = within(known).getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(titles).toEqual([
      "Guests arrive, one at a time", "The sapphire is shown", "Guests disperse", "The lights fail", "The alarm is raised",
    ]);
    const unknown = screen.getByRole("heading", { name: "Order not established" }).closest("section")!;
    expect(unknown).toHaveTextContent("The thief leaves the library");
    expect(unknown).toHaveTextContent("Time unknown");
  });

  it("keeps notes across visits", async () => {
    const user = userEvent.setup();
    await openCase();
    await user.type(screen.getByLabelText("Case notes"), "Doorman is reliable");
    document.body.innerHTML = "";
    await openCase();
    expect(screen.getByLabelText("Case notes")).toHaveValue("Doorman is reliable");
  });
});

describe("Case workspace: hints", () => {
  const proven = {
    status: "hint",
    message: "The evidence proves this:",
    hint: {
      kind: "assignment", entity: "kitchen", entity_name: "Kitchen", category: "room", suspect: "tobias",
      suspect_name: "Tobias Wren", explanation: "Kitchen must be with Tobias Wren.", evidence_ids: ["cook"], rule: null,
    },
  };

  it("sends the working theory, and adds the deduction to proven facts", async () => {
    const user = userEvent.setup();
    const { requests } = await openCase({ [HINT]: () => json(proven) });
    await user.click(tab("Accusation"));
    const rooms = screen.getByRole("group", { name: "Where was each guest at 22:00?" });
    await user.selectOptions(within(rooms).getByRole("combobox", { name: "Priya Nandakumar" }), "kitchen");

    await user.click(screen.getByRole("button", { name: "Hint" }));
    const panel = await screen.findByRole("region", { name: "Hint" });
    expect(requests.at(-1)!.body).toEqual({ version: 1, placed: { kitchen: "priya" }, ruled_out: [] });
    expect(panel).toHaveTextContent("Tobias Wren: Kitchen.");
    expect(panel).toHaveTextContent("Based on: The cook's statement.");

    await user.click(within(panel).getByRole("button", { name: "Add to proven facts" }));
    const facts = screen.getByRole("heading", { name: "Proven by the evidence" }).closest("section")!;
    expect(facts).toHaveTextContent("Tobias Wren: Kitchen");
    // The working theory now agrees with the proven fact.
    expect(within(rooms).getByRole("combobox", { name: "Priya Nandakumar" })).toHaveValue("");
    expect(within(rooms).getByRole("combobox", { name: /Tobias Wren/ })).toHaveValue("kitchen");
    expect(within(rooms).getByText("proven")).toBeInTheDocument();
  });

  it("explains when no justified hint is available", async () => {
    const user = userEvent.setup();
    await openCase({ [HINT]: () => json({ status: "none", message: "No further fact follows directly from the evidence.", hint: null }) });
    await user.click(screen.getByRole("button", { name: "Hint" }));
    const panel = await screen.findByRole("region", { name: "Hint" });
    expect(panel).toHaveTextContent("No further fact follows directly");
    expect(within(panel).queryByRole("button", { name: "Add to proven facts" })).not.toBeInTheDocument();
  });

  it("reports a hint network failure", async () => {
    const user = userEvent.setup();
    await openCase({ [HINT]: () => new TypeError("Failed to fetch") });
    await user.click(screen.getByRole("button", { name: "Hint" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be reached");
  });
});

describe("Case workspace: accusation and restart", () => {
  it("requires a complete account before accusing", async () => {
    const user = userEvent.setup();
    await openCase();
    await user.click(tab("Accusation"));
    expect(screen.getByRole("button", { name: "Make the accusation" })).toBeDisabled();
    expect(screen.getByText(/0 of 8 items placed/)).toBeInTheDocument();
  });

  it("a correct accusation closes the case and reveals the epilogue", async () => {
    const user = userEvent.setup();
    const { requests } = await openCase({
      [ACCUSE]: () =>
        json({
          correct: true, message: "Case closed. Your account fits every piece of evidence.", contradicted_evidence_count: 0,
          culprit_name: "Priya Nandakumar", epilogue: "Priya Nandakumar took the sapphire.",
        }),
    });
    await fillAccusation(user);
    expect(screen.getByText("Your account names:")).toHaveTextContent("Priya Nandakumar");
    await user.click(screen.getByRole("button", { name: "Make the accusation" }));

    const closed = await screen.findByRole("region", { name: "Case closed" });
    expect(closed).toHaveTextContent("Priya Nandakumar took the sapphire.");
    expect(requests.at(-1)!.body).toEqual({
      version: 1,
      assignment: {
        conservatory: "delphine", terrace: "rufus", library: "priya", kitchen: "tobias",
        fourth: "delphine", second: "rufus", third: "priya", first: "tobias",
      },
    });
    expect(screen.getByText("Solved")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Make the accusation" })).not.toBeInTheDocument();
    expect(screen.getAllByRole("combobox")[0]).toBeDisabled();
  });

  it("a wrong accusation keeps the case open without naming the culprit", async () => {
    const user = userEvent.setup();
    await openCase({
      [ACCUSE]: () =>
        json({
          correct: false, message: "Your account doesn't hold up: 2 pieces of evidence contradict it. Keep investigating.",
          contradicted_evidence_count: 2, culprit_name: null, epilogue: null,
        }),
    });
    await fillAccusation(user);
    await user.click(screen.getByRole("button", { name: "Make the accusation" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("2 pieces of evidence contradict it");
    expect(screen.queryByRole("region", { name: "Case closed" })).not.toBeInTheDocument();
    expect(screen.getByText("Accusations").nextSibling).toHaveTextContent("1");
    expect(screen.getByRole("button", { name: "Make the accusation" })).toBeEnabled();
  });

  it("offers a reload when the case changed on the server", async () => {
    const user = userEvent.setup();
    const { requests } = await openCase({
      [ACCUSE]: () => apiError(409, "version_mismatch", "This case has been updated since you opened it."),
    });
    await fillAccusation(user);
    await user.click(screen.getByRole("button", { name: "Make the accusation" }));
    await user.click(await screen.findByRole("button", { name: "Reload case" }));
    await waitFor(() => expect(requests.filter((r) => r.method === "GET")).toHaveLength(2));
  });

  it("restarts after confirmation, keeping notes", async () => {
    const user = userEvent.setup();
    await openCase();
    await user.type(screen.getByLabelText("Case notes"), "keep");
    await fillAccusation(user);
    await user.click(screen.getByRole("button", { name: "Restart" }));
    await user.click(screen.getByRole("button", { name: "Yes, restart" }));
    expect(screen.getByText(/0 of 8 items placed/)).toBeInTheDocument();
    expect(screen.getByLabelText("Case notes")).toHaveValue("keep");
    expect(screen.getByRole("status")).toHaveTextContent("Investigation restarted");
  });

  it("renders truth-and-lie statements as claims", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /api/cases/halvard-station": () => json(halvard) });
    renderApp("/cases/halvard-station");
    await screen.findByRole("heading", { level: 1, name: "Silence at Halvard Station" });
    await user.click(tab("Suspects"));
    await user.click(screen.getByRole("button", { name: /Mateo Ruiz/ }));
    expect(screen.getByText(/checking the radio/).closest("p")).toHaveTextContent("Their claim, unverified");
  });
});
