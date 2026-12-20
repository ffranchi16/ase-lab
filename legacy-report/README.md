# legacy-report

A small report service, written "some years ago by a colleague", that you inherit in Lab 9.

## What is it for?

In Lab 9 you use security analysis tools (Bandit, pip-audit, Dependabot, trivy, Docker Scout).
A tool needs something to find. The code of the previous labs is already careful, so this service is
the **training target**: it works, it has tests, and it is **weak on purpose**.

> **Do not copy its patterns and do not run it on a real network.** Its weaknesses are real ones,
> the kind that are found in old code. Do not connect it to compose: you only analyse and fix it.

## What it does

It asks the `history` service for the last operation and turns it into a report.

| Request | Answer |
|---|---|
| `GET /report` | The report as one text line, with an `ETag` and an `X-Report-Signature` header. `304` if `If-None-Match` has the same ETag. `404` if there is no operation yet. |
| `GET /report/cached` | The last record, as it was saved by `/report`. |
| `POST /report/archive` | `{"name": "daily"}` makes `daily.tgz` with the saved record. Needs `Authorization: Bearer <admin token>`. |

Settings (the title of the report) are read from `settings.yaml`.

## Files

| Path | What it is |
|---|---|
| `app.py` | The service |
| `settings.yaml` | The title of the report |
| `requirements.txt`, `Dockerfile` | How it is installed and packaged (they are old, too) |
| `tests/test_report.py` | Behaviour tests. They do not need the other services |

## How to use it in the lab

1. The folder `legacy-report/` is already in the root of the starter, next to `calc/` and `gateway/`. It is not in the compose files: you only analyse it and fix it.
2. Run the tests, from inside the folder (`pip install flask requests pyyaml pytest` if you do not have them):
   `python -m pytest -q`. **Expected now: 7 passed, 3 failed.**
   - The 7 green tests describe what the service does. They **must stay green**: fixing is not rewriting.
   - The 3 red tests describe what it must **not** do. They turn green when you fix the right weaknesses.
3. Run the tools of the lab on this folder: Bandit on the code, pip-audit on `requirements.txt`, trivy and
   Docker Scout on the image you build from the `Dockerfile`.
4. For **each** finding choose one of three: fix it, explain why it is a false positive, or explain why
   you accept it. Write the reason; a tool is not always right and not always wrong.

## Try first, then compare

A possible solution, with a list of what is in the code and why, is in the reference solution
of Lab 9 (`legacy-report/FINDINGS.md`). Open it only after you have tried.
