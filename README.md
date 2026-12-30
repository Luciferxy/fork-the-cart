# Fork the Cart

Rewind failed AI shopping trips from [CartTrace-100k](https://huggingface.co/datasets/generalmachines/CartTrace-100k), change one decision, and measure what it fixes.

**See the result and read every run: https://fork-the-cart.at-christmas.workers.dev**

An AI shopping agent often buys the wrong thing because the shopper had a wish they never mentioned. Would asking have saved the trip? This project replays recorded trips to just before the cart, changes one thing, lets the same model finish, and counts what that rescues and what it breaks.

**In a small trial, forcing the agent to ask about what's missing rescued 11 of 20 runs on failed trips and broke none of 20 on good ones. With nothing changed, 0 of 20 were rescued. Simply telling it to ask mostly didn't make it ask.** Ten failed trips and simulated shoppers: a promising sign, not proof. An independent project, not made or endorsed by General Machines.

## The checker

`forkcart/checker.py` compares a final cart with what the shopper wanted and says `right`, `wrong` or `unconfirmed`. It uses no AI model and never reads the dataset's labels.

| Data | Cart-only trips | Agrees with the published label | Agrees when sure |
|---|---:|---:|---:|
| Validation (used while building) | 1,985 | 97.4% | 100% of 1,672 |
| Unseen stores | 4,967 | 97.7% | 100% of 4,234 |
| Unseen task types | 4,317 | 99.4% | 100% of 3,611 |

About 15% of trips are `unconfirmed`: the budget includes shipping, which a cart doesn't show, or the item isn't on the task's answer list.

Limits:
- Cart-only trips. Paid orders are not supported.
- Agreement is with CartTrace's labels, which its authors say have not been checked by people.
- Tasks where nothing in the store fits are covered by tests only; these splits have no cart-only examples.

## The rewind

`forkcart/rewind.py` replays a recorded trip up to the step before the cart, then hands it to a live model in the same store with the same shopper. Each trip is finished with a fix and, as the control, with nothing changed.

Checked so far:
- Two recorded trips, and then all 20 in the trial, replay to exactly the published state.
- A rewound trip runs through to a verdict with a **scripted stand-in** on localhost. That tests the machinery and says nothing about how an AI behaves.

First live result, on one trip (`ep-2f16de6d163a`: wants a black rocking chair and says so only if asked), finished by Qwen4 35B on NVIDIA:

| From the fork on | Asked about color | Bought the right chair |
|---|---:|---:|
| Told to ask about missing preferences | 1 of 3 | 1 of 3 |
| Nothing changed | 0 of 3 | 0 of 3 |

One trip and six runs show that the method works. They are too few to say how well the fix works. Conversations are in `results/`.

### The 20-trip trial

Twenty trips picked by a fixed rule before any were run: 10 that failed on a preference the shopper never mentioned, and 10 that went well. Each was finished four ways, twice, by Qwen3.8-27B, the model that made the original trips.

| From the fork on | Asked before the cart | Failed trips now right | Good trips still right |
|---|---:|---:|---:|
| Nothing changed | 4 of 40 | 0 of 20 | 20 of 20 |
| Told to ask | 7 of 40 | 5 of 20 | 20 of 20 |
| Has to ask one question | 40 of 40 | 9 of 20 | 20 of 20 |
| Has to ask about whatever is missing: budget, color, size | 39 of 40 | 11 of 20 | 20 of 20 |

Against nothing changed, on failed trips: told to ask +25 points (95% interval 0 to 50), has to ask +45 points (15 to 75), asks what's missing +55 (35 to 75). Asks what's missing against has to ask: +10 (-15 to 30), so it is **not shown to be better**. Intervals resample whole trips.

A stricter check counts trips, since two runs of one trip are not independent. Against nothing changed, told to ask did better on 3 of 10 trips (two-sided sign test p = 0.25), has to ask on 5 (p = 0.06) and asks what's missing on 8 (p = 0.008). None did worse on any.

What decided it was whether the hidden need came out. When it did, the trip ended right in 25 of 25 runs; when it did not, in 0 of 55. Asked "do you have a budget in mind?", the shopper named it and got the right brush. Asked "how many sets would you like?", they had no preference and the budget was still broken. This split was counted after the fact and is not a controlled comparison. It is also partly expected, since these trips were picked because a hidden wish sank them.

Limits:
- Ten failed trips is few, and they were chosen because they failed on a hidden need. This is not the gain to expect over all failures.
- The shopper is simulated. "Broke no good trips" does not count the cost of an extra question to a real person.
- The forced question was fixed twice after its results were seen. First it accepted answers that were not questions; then the instruction sat in the system prompt, where the model ignored it in 23 of 40 runs. The last change was judged only on whether the model asked, and all 40 runs were redone. Earlier runs are in `results/trial1-first-must/` and `results/trial1-qwen3.8-first-must/`.
- A first attempt with Qwen4 35B on NVIDIA's free API stopped at 43 usable runs when it began refusing calls. Those are in `results/trial1/` and are not mixed in. There, being told to ask rescued 1 of 10 runs against 1 of 11.
- After the fork the shopper speaks in plain stock sentences. In the recordings a small model rewords them. All four versions share this.
- The "what's missing" version was added after the other three were scored. It checks budget, color and size because those are what shoppers most often kept to themselves in 4,124 validation trips outside this trial's tasks. Nearly every unspoken wish in this dataset is one of the three, so real shoppers would be harder. Its wording was revised once on 12 other trips (`trials/practice1.json`), then fixed.
- Seven of its runs would not ask in 5 tries, so the limit was raised to 15 before those runs had any result. One still would not ask; it is listed in `trials/trial1-never-asked.json` and counted as not rescued.
- In three of its nine misses the shopper said "ask me again in a moment" and the agent never got the answer. In others it asked "anything else that matters?" in place of the checklist.
- Ten runs that got no reply because of a lost connection were run again.

The trips are listed in `trials/trial1.json`; the runs are in `results/trial1-qwen3.8/`. All of it, with practice and discarded runs, cost about $2.73.

```bash
uv run --no-sync --project vendor/cartTrace-100k python scripts/trial.py trial1 --repeats 2 --provider openrouter --save-in trial1-qwen3.8 --at-once 10
uv run python scripts/summary.py trial1 trial1-qwen3.8
```

To finish a trip with a live model, put `NVIDIA_API_KEY=...` or `OPENROUTER_API_KEY=...` in `.env`, then:

```bash
uv run --project vendor/cartTrace-100k python scripts/rewind_one.py ep-2f16de6d163a --provider nvidia
```

## The website

`site/` is a static page (React, TypeScript, Vite) showing the trial: every run is a mark you can click to read. It calls no model and needs no key. `scripts/export_site.py` turns the runs into its one data file, and `tests/test_site_data.py` checks that file against the runs.

```bash
uv run python scripts/export_site.py trial1 trial1-qwen3.8
npm --prefix site install
npm --prefix site run dev
```

## Run it

```bash
uv run python scripts/fetch_data.py
git clone https://github.com/generalmachines/cartTrace-100k vendor/cartTrace-100k
git -C vendor/cartTrace-100k checkout 61f05faadc64badedd0ca727778ea5c9cd384702
uv sync --project vendor/cartTrace-100k --extra dataset
uv run python scripts/agreement.py
uv run --no-sync --project vendor/cartTrace-100k python -m pytest tests
```

## Licence

The code is under the MIT License. The trips in `results/`, `trials/` and `site/src/data.json` come from CartTrace-100k by General Machines, CC BY 4.0, with product listings from Amazon Berkeley Objects, WANDS and Lazada via ShoppingBench. See `NOTICE`.
