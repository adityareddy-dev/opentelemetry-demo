<!-- Copyright The OpenTelemetry Authors -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# GenAI conformance

Checks what the agent and the MCP server export against the
[GenAI semantic conventions](https://github.com/open-telemetry/semantic-conventions-genai),
using the runner, registry version and policies of the
[conformance suite](https://github.com/open-telemetry/semantic-conventions-conformance).
It needs no API key, no Demo images and no other service. The tests in
[`test/telemetry`](../telemetry/README.md) check that telemetry arrives in the
running Demo. This check looks at what it contains.

- `conformance.yaml` declares two scenarios, one with MCP off and one with MCP on,
  and how many model and tool call spans each must produce.
- `scenario.py` starts the services from `src`, asks four questions and stops the
  services. The model's answers are replayed from `src/agent/fixtures`. One
  question has no recorded answer and the ads request fails, both on purpose, to
  cover a failing model call and a failing tool call.
- `compare.py` prints what differs between two runs: the findings, how many spans
  and metric data points of each kind there are, and how many of them have each
  attribute.

The `GenAI Conformance` workflow runs this for a pull request and for its base,
and writes the difference to the job summary. Findings are information for the
review and never fail the job. The job fails when a service crashes or hangs,
when any other question has no recorded answer, or when the expected model and
tool call spans do not arrive.

## Read the difference

Both scenarios count together, and spans with the same operation count as one
kind, whatever their name. This line says that 12 of the 14 model call spans had
the attribute on the base, and 6 of 14 have it with the change:

> client span `chat`, `gen_ai.usage.input_tokens`: 12 of 14 -> 6 of 14

A finding counts once for each kind of span or metric it is on. An attribute that
the registry does not know shows up only as a finding, and a changed value only if
it changes a finding. The run does not read `.env` or the Compose files, so a
setting changed there does not show up.

## Run it locally

Install [uv](https://docs.astral.sh/uv/), clone the conformance suite next to the
Demo at the commit named in the workflow, and install the
[Weaver](https://github.com/open-telemetry/weaver/releases) version named in the
suite's `tools/runner/src/opentelemetry/conformance/versions.env`. Then compare
your working tree with `main`:

```shell
suite=../semantic-conventions-conformance/tools/gen-ai/runner
git worktree add ../demo-main main
uv run --locked --project $suite otel-conformance ../demo-main/test/genai-conformance --report-only
uv run --locked --project $suite otel-conformance test/genai-conformance --report-only
python3 test/genai-conformance/compare.py ../demo-main/test/genai-conformance test/genai-conformance
```

Each run writes Weaver's full reports to `output`, which `compare.py` reads, and a
short `data.json`. Git ignores both.
