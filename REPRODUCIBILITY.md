# Reproduction and release gates

## Local checks

Run from the project root with Python 3.11 or newer. Use a virtual environment outside the source tree. CI pins the core toolchain in `.github/constraints.txt`.

```sh
python -m pip install -c .github/constraints.txt setuptools wheel build ".[dev]"
python -m pytest -q --cov=phosphene_audit --cov-branch --cov-report=term-missing --cov-report=json
python .github/scripts/check_coverage.py
ruff check src tests scripts .github/scripts --extend-select C408,C405,PLW1510,B023,I001
mypy --strict src
python -m build --no-isolation
python .github/scripts/check_release.py dist/phosphene_audit-1.0.0-py3-none-any.whl dist/phosphene_audit-1.0.0.tar.gz
python .github/scripts/installed.py
```

The installed check creates a new environment, changes to a temporary directory, clears PYTHONPATH and exercises both entry points, replay and optional-dependency degradation. Each job requires ≥95% statements and ≥95% branches separately. Run the same tests in a separate environment with `python -m pip install ".[dev,p2p]"`. The adapter integration tests instantiate real trains, GridImplant and Implant. They must run in this job. No external video download is part of CI.

## Candidate CI evidence

For a candidate commit, use the push run or dispatch the offline audit workflow on its branch. Require six successful core jobs (Windows and Ubuntu, Python 3.11–3.13) and the Ubuntu 3.12 upstream job. Retain the Actions run URL and seven evidence artifacts. Match their commit, run ID and attempt to the successful run. Each JSON summary includes test totals and coverage. Core jobs also record both distribution hashes. Local checks alone leave this gate pending.

The same test cases support `python -B -m unittest discover -s tests` with the package installed. In a source-only environment put `src` on PYTHONPATH. This runner does not certify the pytest coverage gates. The deterministic differential seed is 20261213. The fresh-process test compares canonical bytes and digests at two hash seeds.

## Public independent rebuild

Use Python 3.12 and install `python -m pip install ".[evidence]"`. Obtain the [pinned Lee checkout and original DAVIS archive](UPSTREAM_ATTRIBUTION.md) under their terms. Preserve the original notebook and config bytes, including line endings. Pass the directory containing `notebooks/` and `summary/`, and the unmodified ZIP.

```sh
python -B scripts/rebuild_public.py --lee-dir LEE_CHECKOUT --davis DAVIS-2017-trainval-480p.zip
```

This mode needs no host logs, historical arrays, witnesses or Windows environment. It checks the three input digests in [the public checklist](scripts/public_results.json), shuffles the sorted training list with seed 20261213, and takes four development and sixteen smoke videos. For each of the first sixteen frames it recomputes temporal then rate encoding, perturbation, repair and rolling results. Each split must match its public counts and the SHA-256 of its complete canonical JSONL stream, including line feeds. It also reruns the paired shared-return control. The report contains no images. A match reproduces the encoding experiment and control. Historical provenance and the 1,001 logged schedules require the private check below.

## Private frozen host verification

Use a separate Python 3.12 environment with the evidence dependencies. Keep the original evidence tree read-only. The sibling path is the default. Pass `--root` to select the same immutable tree in a different location.

```sh
python -m pip install ".[evidence]"
python -B scripts/verify_frozen_evidence.py --root ../phosphene_audit_smoke
```

The script prints JSON to stdout. It does not modify the evidence, call the smoke driver or download inputs. Run against trusted local evidence only. It checks the report and lock before loading the allowlisted notebook definitions. It verifies 169 artifact hashes and 209 frozen package source/binary hashes. The original Windows environment is evidence on disk. It need not be activated. The data pass reopens the archive, checks the shuffled training list and 320 unique JPEG digests, validates 640 logs against new upstream calls and checks the 136 Lee witnesses and one paired structured witness. A mismatch aborts. PASS means historical observations reproduced, including failures.

| Reference | Pinned value |
| --- | --- |
| Original interpreter | CPython 3.12.10 |
| NumPy / SciPy / Pillow / pulse2percept | 2.5.5 / 1.18.1 / 13.0.0 / 0.11.0 |
| Lock file SHA-256 | `c1b194cd48272c03a4a7da8c0dd4f893594420c1f2adfaa28e4f6e0243a5cf4d` |
| Canonical lock body | `b814a0ad2cdcd921e55fdb1255cb9b704554baf6c50c1853dd75471a5adf12f2` |
| Development freeze | `0a2b1350f6d80eac2d42dd94092effd8b4b88ce9a474fcc0b7f0a62a4b6a96a3` |
| DAVIS archive, 832766765 bytes | `e3d0b5b77c3d031b000a19e0e25e3e2cac65d183755601bc2cf066df1a2aa492` |
| Lee notebook | `1afdaa16c8625dfa1d054f15ff16e525a265f4a1abb714a3d604c4fdb6caa98d` |
| Lee config | `8343d71280e4fab62364bd28687e5b3c62cf8eb2c743fccf7f31732e8cd9efed` |

The experiment has spent both splits. The package verifier covers the delivery evidence. It does not rerun the abandoned visual comparison or fit a model. Do not publish or tag v1.0.0 until all matrix, packaging, integrity, integration and full evidence gates pass.
