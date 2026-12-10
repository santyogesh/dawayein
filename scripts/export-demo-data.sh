#!/usr/bin/env bash
# Export the published snapshot of a tenant from a running backend into public-web/src/demo-data.json.
# Usage: scripts/export-demo-data.sh [slug] [api_base]
set -euo pipefail
SLUG="${1:-sant-medical}"
API="${2:-http://localhost:8000}"
OUT="$(dirname "$0")/../public-web/src/demo-data.json"
python3 - "$API" "$SLUG" "$OUT" <<'PY'
import json, sys, urllib.request
api, slug, out = sys.argv[1:]
get = lambda p: json.load(urllib.request.urlopen(api + p))
data = {"pharmacy": get(f"/api/v1/public/pharmacies/{slug}"),
        "stock": get(f"/api/v1/public/pharmacies/{slug}/stock?page_size=200")}
json.dump(data, open(out, "w"), indent=1, ensure_ascii=False)
print(f"wrote {out}: {data['stock']['total']} items")
PY
