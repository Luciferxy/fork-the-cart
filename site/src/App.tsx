import { Fragment, useEffect, useState, type ReactNode } from "react";
import { ARMS, TRIPS, againstNone, count, money, nameOf, runsOf, verdict, type Arm, type Line, type Run, type Step, type Trip } from "./data";

const CODE = "https://github.com/Luciferxy/fork-the-cart";

type Pick = { id: string; n: number; arm: Arm };
const FIRST: Pick = { id: "ep-f1b161147d19", n: 1, arm: "must" };

function fromHash(): Pick {
  const [, id, n, arm] = location.hash.match(/^#(ep-\w+)\.(\d)\.(\w+)$/) ?? [];
  const known = TRIPS.some((t) => t.id === id && t.runs.some((r) => r.n === +n && r.arm === arm));
  return known ? { id, n: +n, arm: arm as Arm } : FIRST;
}

export function App() {
  const [pick, setPick] = useState(fromHash);
  useEffect(() => {
    const follow = () => location.hash.startsWith("#ep-") && setPick(fromHash());
    addEventListener("hashchange", follow);
    if (location.hash.startsWith("#ep-")) document.getElementById("trips")?.scrollIntoView();
    return () => removeEventListener("hashchange", follow);
  }, []);
  const choose = (next: Pick) => {
    setPick(next);
    history.replaceState(null, "", `#${next.id}.${next.n}.${next.arm}`);
  };
  const open = (next: Pick) => {
    choose(next);
    document.getElementById("trips")?.scrollIntoView();
    document.getElementById("trip-title")?.focus({ preventScroll: true });
  };
  return (
    <>
      <header>
        <a className="mark" href="#top">Fork the Cart</a>
        <nav>
          <a href="#why">Why</a>
          <a href="#trips">Trips</a>
          <a href="#method">Method</a>
          <a href={CODE}>Code</a>
        </nav>
      </header>
      <main id="top">
        <Hero open={open} picked={pick} />
        <Why open={open} />
        <Trips pick={pick} choose={choose} />
        <Method />
      </main>
      <footer>
        <p>
          <a href={CODE}>The code and every run are on GitHub.</a>
        </p>
        <p>
          Trips, stores and shoppers come from{" "}
          <a href="https://huggingface.co/datasets/generalmachines/CartTrace-100k">CartTrace-100k</a> by General Machines, CC BY 4.0. Product listings in it come from Amazon Berkeley Objects, WANDS and Lazada via ShoppingBench. The
          replies after each fork are new. This is an independent project, not made or endorsed by General Machines.
        </p>
      </footer>
    </>
  );
}

function Hero({ open, picked }: { open: (p: Pick) => void; picked: Pick }) {
  return (
    <section className="hero">
      <div className="lead">
        <h1>One question rescued about half the failed shopping runs</h1>
        <p>
          In ten shopping trips, an AI bought the wrong thing because the shopper had a wish they never mentioned. Each trip was replayed to
          just before the cart, then finished again by the same AI model, four ways and twice each.
        </p>
      </div>
      <div className="fork">
        <p className="trunk">
          <b>10 failed trips</b>
          replayed word for word
        </p>
        <svg className="rails" viewBox="0 0 100 400" preserveAspectRatio="none" aria-hidden="true">
          <path d="M0 200C55 200 40 50 100 50M0 200C55 200 40 150 100 150M0 200C55 200 40 250 100 250M0 200C55 200 40 350 100 350" />
        </svg>
        <div className="branches">
          {ARMS.map((arm) => {
            const runs = runsOf("failed", arm.id);
            return (
              <div className="branch" key={arm.id}>
                <div className="what">
                  <h2>{arm.name}</h2>
                  <p>{arm.what}</p>
                </div>
                <Dots runs={runs} open={open} picked={picked} />
                <p className="score">
                  <b>{count(runs, (r) => r.right)}</b> of {runs.length}
                </p>
              </div>
            );
          })}
        </div>
      </div>
      <p className="key">
        <Mark right /> ended with the right item <Mark right={false} /> did not. Each mark is one run and each pair is one trip, in the same place
        in every row. Choose one to read it.
      </p>
    </section>
  );
}

function Mark({ right }: { right: boolean }) {
  return (
    <svg className={right ? "dot right" : "dot"} viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="10" />
      <path d={right ? "M7 12.5l3.5 3.5L17 8.5" : "M8.5 8.5l7 7M15.5 8.5l-7 7"} />
    </svg>
  );
}

function Dots({ runs, open, picked }: { runs: { trip: Trip; run: Run }[]; open: (p: Pick) => void; picked?: Pick }) {
  return (
    <div className="dots">
      {TRIPS.filter((trip) => runs.some((x) => x.trip === trip)).map((trip) => (
        <span key={trip.id}>
          {runs.filter((x) => x.trip === trip).map(({ run }) => {
            const label = `${nameOf(trip)}, run ${run.n}: ${verdict(run).toLowerCase()}`;
            const on = picked?.id === trip.id && picked.n === run.n && picked.arm === run.arm;
            return (
              <button key={run.n} aria-label={label} data-tip={label} data-on={on || undefined} onClick={() => open({ id: trip.id, n: run.n, arm: run.arm })}>
                <Mark right={run.right} />
              </button>
            );
          })}
        </span>
      ))}
    </div>
  );
}

const PAIR = "ep-74c7db5c4b69";

function Why({ open }: { open: (p: Pick) => void }) {
  const failed = runsOf("failed");
  const out = failed.filter((x) => x.run.needOut);
  const hidden = failed.filter((x) => !x.run.needOut);
  const trip = TRIPS.find((t) => t.id === PAIR)!;
  const [first, second] = trip.runs.filter((r) => r.arm === "must");
  const exchange = (run: Run) => {
    const i = run.steps.findIndex((s) => s.who === "agent" && s.text.includes("?"));
    return [run.steps[i], run.steps.slice(i).find((s) => s.who === "shopper")!];
  };
  return (
    <section id="why">
      <h2>Asking helped only when it brought the wish out</h2>
      <div className="split">
        <p>
          <b>{count(out, (r) => r.right)} of {out.length}</b>
          runs ended right when the shopper’s unspoken wish came out
        </p>
        <p>
          <b>{count(hidden, (r) => r.right)} of {hidden.length}</b>
          ended right when it stayed unspoken, even if the AI had asked something else
        </p>
      </div>
      <p className="note wide">
        Part of this is expected: these trips were picked because an unspoken wish sank them. What it shows is that the AI can finish the job once
        it knows, and that the hard part is getting it to ask.
      </p>
      <h3>Same trip, same rule, two different questions</h3>
      <p className="note">Earrings for an old friend. The shopper never mentioned that they wanted to spend no more than $100.</p>
      <div className="pair">
        {[first, second].map((run) => (
          <article key={run.n}>
            {exchange(run).map((s, i) => <Said key={i} step={s} />)}
            <Receipt cart={run.cart} run={run} />
            <button className="link" onClick={() => open({ id: PAIR, n: run.n, arm: "must" })}>Read the whole run</button>
          </article>
        ))}
      </div>
      <h3>Checking for what’s missing helped little more than any question</h3>
      <p className="note wide">
        Telling the AI to cover budget, colour and size rescued 11 of 20 runs, against 9 when it could ask anything. That gap is too small to
        tell from luck. It often asked “anything else that matters?” instead. And in three of its nine misses the shopper said “ask me again in
        a moment”, and it never got the answer.
      </p>
      <h3>It broke none of the trips that had gone well</h3>
      <p className="note">Ten good trips got the same treatment. An extra question could still annoy a real person, which this doesn’t measure.</p>
      <div className="good">
        {ARMS.map((arm) => {
          const runs = runsOf("good", arm.id);
          return (
            <div key={arm.id}>
              <b>{arm.name}</b>
              <Dots runs={runs} open={open} />
              <span>{count(runs, (r) => r.right)} of {runs.length} still right</span>
            </div>
          );
        })}
      </div>
    </section>
  );
}

/** The model writes light markdown: bold and lists. Everything else is shown as it is. */
function rich(text: string): ReactNode {
  return text.split("\n").map((line, i) => (
    <Fragment key={i}>
      {i > 0 && "\n"}
      {line.split(/\*\*(.+?)\*\*/).map((part, j) => (j % 2 ? <b key={j}>{part}</b> : part.replace(/(^|\s)\*([^*\s][^*]*)\*/g, "$1$2")))}
    </Fragment>
  ));
}

function Said({ step }: { step: Step }) {
  if (step.who === "store") return <p className="did">{step.text}</p>;
  return (
    <div className={`said ${step.who}`}>
      <span>{step.who === "agent" ? "AI" : "Shopper"}</span>
      <p>{step.need ? <mark>{rich(step.text)}</mark> : rich(step.text)}</p>
    </div>
  );
}

function Receipt({ cart, run }: { cart: Line[]; run: Run }) {
  return (
    <div className="receipt">
      {cart.length ? (
        cart.map((line, i) => (
          <p className="line" key={i}>
            <span>{line.quantity > 1 && `${line.quantity} × `}{line.title}</span>
            <b>{money(line.cents * line.quantity)}</b>
          </p>
        ))
      ) : (
        <p className="line"><span>Nothing bought</span><b>$0.00</b></p>
      )}
      <p className={run.right ? "stamp right" : "stamp"}>
        <Mark right={run.right} />
        <span><b>{run.right ? "Right" : "Wrong"}</b> {verdict(run)}</span>
      </p>
    </div>
  );
}

function Trips({ pick, choose }: { pick: Pick; choose: (p: Pick) => void }) {
  const [all, setAll] = useState(false);
  const trip = TRIPS.find((t) => t.id === pick.id)!;
  const at = TRIPS.indexOf(trip);
  const go = (id: string) => {
    setAll(false);
    choose({ ...pick, id });
  };
  const shown = all ? trip.before : trip.before.slice(-2);
  const groups = [["failed", "Trips that had failed"], ["good", "Trips that had gone well"]] as const;
  return (
    <section id="trips">
      <div className="bar">
        <h2 id="trip-title" tabIndex={-1}>Read a trip</h2>
        <label htmlFor="trip">Trip</label>
        <select id="trip" value={trip.id} onChange={(e) => go(e.target.value)}>
          {groups.map(([group, label]) => (
            <optgroup key={group} label={label}>
              {TRIPS.filter((t) => t.group === group).map((t) => <option key={t.id} value={t.id}>{nameOf(t)}</option>)}
            </optgroup>
          ))}
        </select>
        <button onClick={() => go(TRIPS.at(at - 1)!.id)}>Previous</button>
        <button onClick={() => go(TRIPS[(at + 1) % TRIPS.length].id)}>Next</button>
        <div className="toggle" role="group" aria-label="Which run">
          {[1, 2].map((n) => <button key={n} aria-pressed={pick.n === n} onClick={() => choose({ ...pick, n })}>Run {n}</button>)}
        </div>
      </div>

      <div className="facts">
        <div><h3>What the shopper asked for</h3><p>{trip.opening}</p></div>
        <div><h3>What they didn’t mention</h3><p>{trip.needs.length ? trip.needs.map((n) => <mark key={n}>{n}</mark>) : "Nothing. They said it all."}</p></div>
        <div>
          <h3>What the original AI bought</h3>
          <p>{trip.original.map((l) => `${l.quantity > 1 ? `${l.quantity} × ` : ""}${l.title}, ${money(l.cents * l.quantity)}`).join("; ") || "Nothing"}. {trip.group === "good" ? "Right." : "Wrong."}</p>
        </div>
      </div>

      <div className="before">
        <h3>Replayed from the recording, the same in all four</h3>
        {trip.before.length > 2 && (
          <button className="link" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? "Hide the earlier steps" : `Show the ${trip.before.length - 2} earlier step${trip.before.length === 3 ? "" : "s"}`}
          </button>
        )}
        {shown.map((s, i) => <Said key={i} step={s} />)}
      </div>
      <p className="cut"><span>Forked here. Everything below is new.</span></p>

      <div className="toggle tabs" role="group" aria-label="Which version">
        {ARMS.map((a) => <button key={a.id} aria-pressed={pick.arm === a.id} onClick={() => choose({ ...pick, arm: a.id })}>{a.name}</button>)}
      </div>
      <div className="four">
        {ARMS.map((arm) => {
          const run = trip.runs.find((r) => r.arm === arm.id && r.n === pick.n)!;
          return (
            <article key={arm.id} data-on={pick.arm === arm.id || undefined}>
              <h3>{arm.name}</h3>
              <Receipt cart={run.cart} run={run} />
              {run.steps.map((s, i) => <Said key={i} step={s} />)}
            </article>
          );
        })}
      </div>
    </section>
  );
}

function Method() {
  const rows = ARMS.map((arm) => {
    const failed = runsOf("failed", arm.id);
    const good = runsOf("good", arm.id);
    return [arm.name, `${count([...failed, ...good], (r) => r.asked)} of 40`, `${count(failed, (r) => r.right)} of 20`, `${count(good, (r) => r.right)} of 20`];
  });
  const luck = ARMS.filter((a) => a.id !== "none").map((a) => ({ ...a, ...againstNone(a.id) }));
  return (
    <section id="method">
      <h2>How it was done, and how far to trust it</h2>
      <div className="cols">
        <div>
          <h3>Method</h3>
          <p>A fixed rule picked the twenty trips before any were run. The store, the shopper and the task are the recorded ones. Up to the fork, so is every word the AI said.</p>
          <p>After the fork, Qwen3.8-27B takes over. It is the model that made the original trips. “No change” is the control: it shows what a second try fixes by luck, which here was nothing.</p>
          <p>“Asks what’s missing” checks budget, colour and size because those are what shoppers most often kept to themselves in 4,124 other trips. Its wording was tried on 12 of those and then fixed before it met these twenty.</p>
          <p>A program judges each final cart against the shopper’s full list of wishes. It uses no AI. On 9,284 trips it wasn’t built on, it agreed with the dataset’s own labels 98.5% of the time.</p>
        </div>
        <div>
          <h3>Limits</h3>
          <p><b>It is small.</b> Counting by trip, having to ask gained 45 points over no change, with a 95% interval of 15 to 75. Being told to ask gained 25 (0 to 50), and asking what’s missing gained 55 (35 to 75).</p>
          <p><b>The checklist fits this dataset.</b> Nearly every unspoken wish in it is a budget, a colour or a size. Real people leave out much more than that.</p>
          <p><b>The failed trips were chosen</b> because an unspoken wish sank them. Don’t expect this gain across every kind of failure.</p>
          <p><b>The shopper is simulated.</b> It never gets tired of questions. After the fork it speaks in plain stock sentences, where the recordings had a small AI reword them. That is the same for all four versions.</p>
          <p><b>“Has to ask” was repaired twice after its results were seen,</b> because at first the AI often didn’t ask. The last repair was judged only on whether it asked, and all 40 of its runs were redone.</p>
          <p><b>“Asks what’s missing” was given more tries</b> when 7 runs would not ask in 5. One still wouldn’t after 15. It counts as not rescued.</p>
          <p><b>The split by whether the wish came out</b> was counted afterwards. It is a pattern, not a controlled test.</p>
        </div>
      </div>
      <h3>Could it be luck?</h3>
      <p className="plain">
        Two runs of one trip aren’t separate evidence, so this counts trips. The last column is how often luck alone would give a result this
        lopsided if the version made no difference. Under 5% is the usual bar, and only one version clears it.
      </p>
      <div className="scroll">
        <table>
          <thead><tr>{["Against no change", "Trips it helped", "Trips it hurt", "Odds of luck"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody>{luck.map((a) => <tr key={a.id}><th scope="row">{a.name}</th><td>{a.up} of 10</td><td>{a.down} of 10</td><td>{a.luck < 0.01 ? "under 1%" : `about ${Math.round(a.luck * 100)}%`}</td></tr>)}</tbody>
        </table>
      </div>
      <h3>The same numbers as a table</h3>
      <div className="scroll">
        <table>
          <thead><tr>{["Version", "Asked first", "Failed, now right", "Good, still right"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody>{rows.map(([name, ...cells]) => <tr key={name}><th scope="row">{name}</th>{cells.map((c, i) => <td key={i}>{c}</td>)}</tr>)}</tbody>
        </table>
      </div>
    </section>
  );
}
