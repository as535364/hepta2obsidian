"""Run report: counts, tag before->after, untruncated warnings (SPEC §4.5)."""


class Report:
    def __init__(self):
        self.counts = {}
        self.tag_records = []
        self.tag_warnings = []
        self.notes_lines = []

    def bump(self, key, n=1):
        self.counts[key] = self.counts.get(key, 0) + n

    def add_tag_records(self, records):
        self.tag_records.extend(records)

    def warn_tags(self, befores):
        self.tag_warnings.extend(befores)

    def note(self, line):
        self.notes_lines.append(line)

    def render(self):
        out = ["=== hepta2obsidian report ===", "", "Counts:"]
        for k in sorted(self.counts):
            out.append(f"  {k}: {self.counts[k]}")
        if self.tag_records:
            out.append("")
            out.append("Tag transforms (before -> after):")
            # dedupe preserving first-seen order, count occurrences
            seen_records = {}  # (before, after, status) -> count
            order_records = []
            for rec in self.tag_records:
                if rec not in seen_records:
                    seen_records[rec] = 0
                    order_records.append(rec)
                seen_records[rec] += 1
            for before, after, status in order_records:
                n = seen_records[(before, after, status)]
                suffix = f" (×{n})" if n > 1 else ""
                out.append(f"  {before} -> {after} [{status}]{suffix}")
        if self.tag_warnings:
            out.append("")
            # dedupe warnings preserving first-seen order
            seen_warns = {}  # value -> count
            order_warns = []
            for w in self.tag_warnings:
                if w not in seen_warns:
                    seen_warns[w] = 0
                    order_warns.append(w)
                seen_warns[w] += 1
            unique_lossy = len(order_warns)
            out.append(f"WARNING — {unique_lossy} lossy tag(s) "
                       "(consider adding to ALIAS map):")
            for w in order_warns:
                n = seen_warns[w]
                suffix = f" (×{n})" if n > 1 else ""
                out.append(f"  ⚠ {w}{suffix}")
        for line in self.notes_lines:
            out.append(line)
        return "\n".join(out)
