<!-- Copyright The OpenTelemetry Authors -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# GenAI conformance

Checks what the agent and the MCP server export against the
[GenAI semantic conventions](https://github.com/open-telemetry/semantic-conventions-genai),
using the runner, registry version and policies of the
[conformance suite](https://github.com/open-telemetry/semantic-conventions-conformance).
It needs no API key, no Demo images and no other service.

- `conformance.yaml` declares two scenarios, one with MCP off and one with MCP on,
  and how many model and tool call spans each must produce.
- `scenario.py` starts the services from `src`, asks four questions and stops the
  services. The model's answers are replayed from `src/agent/fixtures`. One
  question has no recorded answer and the ads request fails, both on purpose, to
  cover a failing model call and a failing tool call.
- `compare.py` prints which findings, span counts and attribute names differ between
  two runs.

The `GenAI Conformance` workflow runs this for a pull request and for its base,
and writes the difference to the job summary. Findings are information for the
review and never fail the job. The job fails when a service crashes, when any
other question has no recorded answer, or when the expected model and tool call
spans do not arrive.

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

Each run writes `data.json`, with every finding once, and Weaver's full reports in
`output`. Git ignores both.
