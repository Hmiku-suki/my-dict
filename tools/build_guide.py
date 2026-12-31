"""Generate the one-file, offline product guide from the same dictionary as the APK."""
import json
from build_dictionary import ROOT, entries, keys

template = (ROOT / "docs/guide.template.html").read_text(encoding="utf-8")
data = [{**row, "keys": keys(row)} for row in entries()]
encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
output = ROOT / "build" / "SanYu.html"
output.parent.mkdir(exist_ok=True)
output.write_text(template.replace("__ENTRIES__", encoded), encoding="utf-8")
print(output)
