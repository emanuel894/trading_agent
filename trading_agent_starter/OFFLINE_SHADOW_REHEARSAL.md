# Offline shadow rehearsal

Base: `5f8b850548e2f7786814086d5350a72a19d87459`.
This fixture-only entry point exercises the existing deterministic risk check
and local intent ledger together. It has no provider, broker, model, or order
path and cannot take account or market inputs.

From `trading_agent_starter`, in a Python 3.13 environment without credentials
and with network disabled, use a new scratch output directory:

```sh
out="$(mktemp -d)/shadow"
python3.13 -S -B -m agent shadow-fixture --output "$out" --phase initial
python3.13 -S -B -m agent shadow-fixture --output "$out" --phase restart
python3.13 -S -B -m unittest discover -s tests -p test_offline_shadow.py -v
```

Initial records one eligible `SHADOW_ONLY` intent and one stale-quote abstention,
then persists the stop latch. Restart reads the historical decision and records
a fresh `halt_latched` abstention. A second restart returns historical verdicts
with `replayed: true` and adds no rows. The decision and any shadow intent commit
in the same SQLite transaction. Missing setup, changed inputs or disagreement
between a verdict and its intent stops the command. Preserve the scratch ledger
if a stop needs diagnosis. Use a separate output directory from all other runs.

This demonstrates local fixture decision replay. It provides no allocation or
account reconciliation guarantee, outbound submission semantics, paper readiness,
or economic evidence. An actual paper gate would need separate approval and
evidence around reconciled account state, reconciliation after interruption, and
a reviewed execution boundary.
