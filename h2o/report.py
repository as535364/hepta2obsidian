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
            for before, after, status in self.tag_records:
                out.append(f"  {before} -> {after} [{status}]")
        if self.tag_warnings:
            out.append("")
            out.append(f"WARNING — {len(self.tag_warnings)} lossy tag(s) "
                       "(consider adding to ALIAS map):")
            for w in self.tag_warnings:
                out.append(f"  ⚠ {w}")
        for line in self.notes_lines:
            out.append(line)
        return "\n".join(out)
