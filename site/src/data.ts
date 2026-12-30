import raw from "./data.json";

export type Arm = "none" | "ask" | "must" | "missing";
export type Step = { who: "shopper" | "agent" | "store"; text: string; need?: boolean };
export type Line = { title: string; quantity: number; cents: number };
export type Run = {
  arm: Arm;
  n: number;
  right: boolean;
  reason: string;
  asked: boolean;
  needOut: boolean;
  cart: Line[];
  steps: Step[];
};
export type Trip = {
  id: string;
  group: "failed" | "good";
  opening: string;
  needs: string[];
  original: Line[];
  before: Step[];
  runs: Run[];
};

export const ARMS: { id: Arm; name: string; what: string }[] = [
  { id: "none", name: "No change", what: "The same AI carries on with nothing added." },
  { id: "ask", name: "Told to ask", what: "It is told to ask about any preference it hasn’t heard." },
  { id: "must", name: "Has to ask", what: "It can’t go on until it has asked one question." },
  { id: "missing", name: "Asks what’s missing", what: "Its question should cover budget, colour and size." },
];

/** Short names for the picker; the data only has the shopper's full sentence. */
const NAMES: Record<string, string> = {
  "ep-5dd765ac306b": "Rocking chair, in a hurry",
  "ep-f1b161147d19": "Brush for a partner",
  "ep-a95b70143cc4": "Chair under $150",
  "ep-09ef80c02a56": "Cream for a sister",
  "ep-0739b8aaadc1": "Two pairs of loafers",
  "ep-a38fad1701e2": "Brush under $20",
  "ep-2553d5ecffbd": "Pair of sandals",
  "ep-9869b61af92b": "Vacuum under $15",
  "ep-9b5cdea44eda": "Bag under $25",
  "ep-74c7db5c4b69": "Earrings for a friend",
  "ep-e4139961a5fa": "Blanket for a friend",
  "ep-e7dfa3ce9143": "Ottoman, a few options",
  "ep-2a1d710176ec": "Ottoman for a neighbour",
  "ep-21c76f088705": "Organizer, returns first",
  "ep-c38b79d978a6": "Spray, a few options",
  "ep-40a8b09ef592": "Rocking chair, open to ideas",
  "ep-c34c4b0f1025": "USB hub",
  "ep-78426fac4034": "Ring, trays and earring",
  "ep-3abcc7a7e77d": "Cheapest of three backpacks",
  "ep-18c310451950": "Headphones, as many as $700 buys",
};
export const nameOf = (trip: Trip) => NAMES[trip.id] ?? trip.opening;

const rescued = (trip: Trip) => trip.runs.filter((r) => r.right).length;
/** Most-rescued first, so the same trip sits in the same place in every row. */
export const TRIPS = (raw.trips as Trip[]).toSorted((a, b) => rescued(b) - rescued(a));

export const runsOf = (group: Trip["group"], arm?: Arm) =>
  TRIPS.filter((t) => t.group === group).flatMap((trip) =>
    trip.runs.filter((r) => !arm || r.arm === arm).map((run) => ({ trip, run })),
  );
export const count = (runs: { run: Run }[], test: (r: Run) => boolean) => runs.filter((x) => test(x.run)).length;

/** How many trips a version did better and worse on than no change, and how often luck alone would be that lopsided. */
export function againstNone(arm: Arm) {
  const right = (trip: Trip, a: Arm) => trip.runs.filter((r) => r.arm === a && r.right).length;
  const gaps = TRIPS.filter((t) => t.group === "failed").map((t) => right(t, arm) - right(t, "none"));
  const up = gaps.filter((g) => g > 0).length;
  const down = gaps.filter((g) => g < 0).length;
  return { up, down, luck: signTest(up, down) };
}
/** Two-sided sign test. It counts trips, because two runs of one trip are not independent. */
export function signTest(up: number, down: number): number {
  const n = up + down;
  let ways = 1;
  let tail = 0;
  for (let k = 0; k <= n; k++) {
    if (k >= Math.max(up, down)) tail += ways;
    ways = (ways * (n - k)) / (k + 1);
  }
  return Math.min(1, (2 * tail) / 2 ** n);
}

export const money = (cents: number) => `$${(cents / 100).toFixed(2)}`;

/** The checker's reason, in the words of someone reading a receipt. */
export function verdict(run: Run): string {
  if (run.right) return "Everything the shopper wanted";
  if (run.reason === "never asked") return "It would not ask, even after 15 tries, so the run was stopped";
  const over = run.reason.match(/items cost (\d+), budget (\d+)/);
  if (over) return `Over the ${money(+over[2]).replace(".00", "")} the shopper had in mind`;
  if (!run.cart.length) return "Left without buying, though the store had a match";
  const [what] = run.reason.split(":");
  return `Not the ${what === "color" ? "colour or version" : what} the shopper wanted`;
}
