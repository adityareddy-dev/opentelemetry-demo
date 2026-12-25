# Copyright The OpenTelemetry Authors
# SPDX-License-Identifier: Apache-2.0

"""Prints as Markdown what differs between two runs, given their conformance directories.

Weaver's registry coverage and the suite's data.json only tell whether an attribute was seen at all.
This also shows one that is missing from some of the spans.
"""

import json
import re
import sys
from collections import Counter
from itertools import groupby
from operator import itemgetter
from pathlib import Path


def violations(node):
    """Yields what Weaver objects to anywhere in a signal."""
    if isinstance(node, dict):
        if node.get("level") == "violation":
            yield node
        node = list(node.values())
    if isinstance(node, list):
        for item in node:
            yield from violations(item)


def read(directory):
    """Returns the findings of a run, and how many signals of each kind have which details."""
    findings, counts = set(), Counter()
    for report in (directory / "output" / "weaver-reports").iterdir():
        samples = json.loads(report.read_text())["samples"]
        # A resource or a scope comes again with every export, so drop the copies.
        for sample in {json.dumps(sample): sample for sample in samples}.values():
            ((signal_type, signal),) = sample.items()
            values = {attribute["name"]: attribute.get("value") for attribute in signal.get("attributes", [])}
            name = signal.get("name") or signal.get("event_name") or "-"
            # The operation comes before the name, so a renamed span stays the same kind.
            operation = values.get("mcp.method.name") or values.get("gen_ai.operation.name") or name
            kind = " ".join(filter(None, [signal.get("kind"), signal_type, f"`{operation}`"]))
            for violation in violations(signal):
                # Without the name and quoted JSON, the same finding reads the same in both runs.
                message = " ".join(violation["message"].split()).replace(f"'{name}'", "'...'")
                findings.add((re.sub(r"\{.*\}", "{...}", message), kind))
            for record in signal.get("data_points") or [signal]:
                details = {"", f"name `{name}`"}  # the empty one counts the signals themselves
                if "parent_span_id" not in record:
                    details.add("no parent")
                if (record.get("status") or {}).get("code") == "error":
                    details.add("error status")
                for holder in [record, *record.get("span_events", [])]:
                    for attribute in holder.get("attributes", []):
                        # An attribute the registry does not know is a finding already.
                        if not any(violation["id"] == "missing_attribute" for violation in violations(attribute)):
                            details.add(f"`{attribute['name']}`")
                counts.update((kind, detail) for detail in details)
    return findings, counts


def differences(before, after):
    for kind, detail in sorted(before | after):
        old, new, all_old, all_new = before[kind, detail], after[kind, detail], before[kind, ""], after[kind, ""]
        if not detail and old != new:
            yield f"{kind}: {old} -> {new}"
        elif old * all_new != new * all_old:  # the share changed
            yield f"{kind}, {detail}: {old} of {all_old} -> {new} of {all_new}"


def by_message(findings):
    for message, group in groupby(sorted(findings), key=itemgetter(0)):
        yield f"{message} ({', '.join(kind for _, kind in group)})"


def section(title, lines):
    if lines := [f"- {line}" for line in lines]:
        print(f"\n{title}\n", *lines, sep="\n")


(base, before), (change, after) = (read(Path(argument)) for argument in sys.argv[1:])
gone = {(message, kind) for message, kind in base - change if not after[kind, ""]}
cleared, added = base - change - gone, change - base

print("## GenAI conformance\n")
print(f"Findings cleared: {len(cleared)}, added: {len(added)}, total: {len(change)}.")
if gone:
    print(f"Another {len(gone)} are gone because what they were on is no longer recorded.")
section("### Spans and metrics", differences(before, after))
section("### Findings cleared", by_message(cleared))
section("### Findings added", by_message(added))
section("### Findings on what is no longer recorded", by_message(gone))
section("<details><summary>All findings</summary>", by_message(change))
print("\n</details>")
