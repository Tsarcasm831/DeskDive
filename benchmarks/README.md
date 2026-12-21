# Local UI benchmark

The fixture and harness use Python's standard library and a loopback-only HTTP
server. No external service or added dependency is involved. The task is one
click: change **Not ready** to **Ready**.

## Equivalent attempts

Run one invocation per attempt, with matching task wording, machine, browser,
display scale, timeout and initial state:

```sh
python3 benchmarks/run.py DeskDive --run-id ui-ready-001
python3 benchmarks/run.py Skydive --run-id ui-ready-001
```

Start the harness, then open the printed token-scoped fixture URL in the
browser and verify **Not ready** before pressing Enter at the start prompt.
The fixture and completion endpoint use the same loopback origin. The random
token is unique to that attempt; keep both printed URLs private to it. The
server serves only `/fixture/TOKEN` and accepts completion only at
`/complete/TOKEN`; it does not map URL paths to filesystem paths. The
completion body is JSON sent as a simple POST, avoiding a CORS preflight.
Prepare the tool and page before pressing Enter at the start prompt. The
monotonic timer starts immediately after that Enter is accepted. It stops at
the loopback server's receipt of the first valid POST from the fixture click
handler, or at the configured timeout (default 120 seconds). The button sets
the visible status and sends the event; a fixture loaded without the completion
URL cannot report success and will time out.

Fixture opening, loading, verification of the initial state, and the start
keypress are excluded. Tool setup before the start key is excluded. During the
measured interval, operator interaction and observation, agent/tool latency,
and network scheduling on the local machine are included. Do not use a manual
stop key or extend an attempt after timeout. Each run has a random token and a
new ephemeral port; stale or cross-run events cannot complete another attempt.

Raw outcomes are appended as one JSON object per line (default
`benchmarks/results.jsonl`; override with `--results /tmp/bench.jsonl`). Keep
this raw file intact. Outcomes distinguish `success`, `timeout`, and
`interrupted`. A success means only that the fixture's click handler submitted
the expected status to the local server. This is a self-reported UI event, not
an independent correctness oracle; it does not verify the rendered page or
prove task correctness beyond that event. There is no `correct` flag. The
measurement covers one local click interaction and cannot establish broad
agent parity, reliability, general task correctness, native desktop coverage,
cost, or superiority. Report individual records, sample counts, and identical
conditions; do not infer broad parity from these attempts.

## Focused tests

The tests cover accepted completion, absence of completion at timeout, token
isolation across reset/new runs, and append-only JSONL behavior:

```sh
python3 -m unittest benchmarks/test_run.py
```
