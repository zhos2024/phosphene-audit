# phosphene-audit

An offline checker for phosphene encoder output and nominal event schedules. Version 1.0.0 targets the frozen `GO_SCOPED` contract. It has no hardware interface, network service, GPU requirement or leaderboard.

The question is concrete. If a projection keeps every channel tied at the cutoff, does it still meet a 40-channel budget? The included example retains 41. A seeded tie break drops one, and the report keeps both decisions and the removal cost.

## Try it locally

```sh
python -m pip install .
phosphene-audit --version
phosphene-audit demo --case lee-tie
phosphene-audit replay --witness demo-lee-tie/witness.json
```

The demo exits 0 after repair. Replay deliberately returns 1 because it reproduces the original failure. The fixture is synthetic and contains no video.

```sh
python -m pip install ".[p2p]"
python -m phosphene_audit demo --case shared-return
```

The second demo compares aligned and opposed trains on a declared ideal common return. The aligned run fails a synthetic budget and exits 1. The opposed control passes. Without the optional dependency the command returns 2. See the [contract](AUDIT_CONTRACT.md) for the JSON format and exit codes.

## Audit your own record

Use the two objects from the bundled example to try the separate commands.

```sh
python -c "import json,pathlib; from phosphene_audit.adapters.lee import fixture; [pathlib.Path(k+'.json').write_text(json.dumps(v)) for k,v in fixture().items()]"
phosphene-audit validate --input input.json --profile profile.json
phosphene-audit audit --input input.json --profile profile.json --out before
phosphene-audit repair --input input.json --profile profile.json --out after
phosphene-audit compare --before before --after after --out change
phosphene-audit replay --witness before/witness.json
```

The first two commands report the known failure. Use a separate output directory for each run. A bundle includes a manifest, a JSON audit and a Markdown report. A witness captures a failing input or a remaining failure. Keep the bundle private if its numeric data are sensitive.

## Evidence and limits

In the spent smoke split, exact arithmetic cleared 99 reported violations without changing any amplitudes. Trimming changed 20 outputs. Another 109 records still failed. The [evidence ledger](EVIDENCE.md) explains the denominators. These are proxy tests. They establish neither clinical safety nor a visual performance benefit.

- [中文说明](README_CN.md) and [30-minute study guide](STUDY_GUIDE_CN.md)
- [Reproduction and release checks](REPRODUCIBILITY.md)
- [Scientific limitations](SCIENTIFIC_LIMITATIONS.md)
- [Upstream materials](UPSTREAM_ATTRIBUTION.md) and [changes](CHANGELOG.md)

MIT license for this repository's code.

Code implemented with AI assistance; all tests, frozen evidence audits, and upstream verifications were executed and verified locally.
