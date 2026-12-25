# Copyright The OpenTelemetry Authors
# SPDX-License-Identifier: Apache-2.0

"""Prints as Markdown what differs between two runs, given their conformance directories."""

import json
import sys
from collections import Counter
from itertools import groupby
from operator import itemgetter
from pathlib import Path


def findings(data):
    # A finding on a resource has no signal name.
    return {
        (" ".join(f["message"].split()), f"{f.get('signal_type', '-')} `{f.get('signal_name', '-')}`")
        for f in data["findings"]
    }


def by_message(found):
    groups = groupby(sorted(found), key=itemgetter(0))
    return [f"{message} ({', '.join(signal for _, signal in group)})" for message, group in groups]


def attributes(data):
    return {
        f"`{attribute}` on `{signal}`"
        for kind in ("spans", "metrics", "events")
        for signal, names in data[kind].items()
        for attribute in names
    }


def span_counts(directory):
    reports = (directory / "output" / "weaver-reports").glob("*.json")
    samples = [sample for report in reports for sample in json.loads(report.read_text())["samples"]]
    return Counter(sample["span"]["name"] for sample in samples if "span" in sample)


def section(title, lines):
    if lines:
        print(f"\n{title}\n")
        print("\n".join(f"- {line}" for line in sorted(lines)))


directories = [Path(argument) for argument in sys.argv[1:]]
base, change = (json.loads((directory / "data.json").read_text()) for directory in directories)
before, after = (span_counts(directory) for directory in directories)
moved = [name for name in before | after if before[name] != after[name]]
cleared, added = findings(base) - findings(change), findings(change) - findings(base)

print("## GenAI conformance\n")
print(f"Findings cleared: {len(cleared)}, added: {len(added)}, total: {len(findings(change))}.")
if moved:
    print("Renamed or missing spans also clear their findings, so read the span counts first.")
section("### Span counts", [f"`{name}`: {before[name]} -> {after[name]}" for name in moved])
section("### Findings cleared", by_message(cleared))
section("### Findings added", by_message(added))
section("### Attributes no longer recorded", attributes(base) - attributes(change))
section("### Attributes newly recorded", attributes(change) - attributes(base))
section("<details><summary>All findings</summary>", by_message(findings(change)))
print("\n</details>")
