## gmapi-audit

CLI that checks whether a Google API key (`AIza…`) is valid and **which Google APIs it can use**: Google Maps Platform (modern and legacy endpoints), Gemini and other commonly co-enabled Google Cloud APIs. Every usable API gets a ready-to-run PoC and a cost estimate.

It supports **HTTP referrer / Origin restricted keys** by letting you supply the headers a browser would send.

### Install (recommended: venv)

```bash
cd gmapi-audit
python3 -m venv .venv
. .venv/bin/activate
pip install -U pip
pip install -e .
```

### Usage

```bash
gmapi-audit run --api-key "YOUR_KEY"            # or: export GMAPI_KEY=...

# Browser-restricted key
gmapi-audit run -k "YOUR_KEY" --referer "https://example.com/" --origin "https://example.com"

# Subset: probe ids and/or categories
gmapi-audit run -k "YOUR_KEY" --only places,routes
gmapi-audit run -k "YOUR_KEY" --category gemini,tiles
gmapi-audit list-probes

# Report formats
gmapi-audit run -k "YOUR_KEY" -o markdown > report.md   # paste into a report / SysReptor
gmapi-audit run -k "YOUR_KEY" -o json | jq .summary
gmapi-audit run -k "YOUR_KEY" --html report.html     # shareable HTML report
gmapi-audit run -k "YOUR_KEY" --poc-file pocs.txt

# Preview the output without a key or any network traffic
gmapi-audit run --test
```

| Option | Description |
|---|---|
| `-k, --api-key` | Key to audit (env `GMAPI_KEY`) |
| `-r, --referer` / `--origin` | Headers to send for referrer-restricted keys |
| `--only` / `-C, --category` | Limit to probe ids / categories (`list-probes`) |
| `-o, --output` | `table` (default), `json`, `markdown` |
| `-v, --verbose` | Add Google's raw error messages and full endpoints |
| `--hide-denied` | Leave denied probes out of the results table |
| `--show-poc/--no-poc`, `--poc-all` | PoCs for usable APIs (default) or for every probe |
| `--poc-file FILE` | Also write PoCs to a file |
| `--html FILE` | Also save the results as a self-contained HTML report |
| `--redact` | Mask the key everywhere, including PoCs |
| `-c, --concurrency` | Parallel requests (default 8, `1` = sequential) |
| `--test` | Synthetic results; no key, no requests |

### Output

The terminal report has two tables:

1. **Endpoint results**: one row per probe with status, API, endpoint and impact. Usable APIs come first, ranked by risk and cost, showing price, free tier and why they matter. Then manual checks and errors, then denied probes (dimmed, with the reason). `--hide-denied` drops denied rows; `-v` adds Google's raw error messages and full endpoints.
2. **Proof of concept**: numbered to match the PoC column of the first table. The PoC column is printed raw (never cropped or wrapped by the tool), so it copies cleanly: a URL when a plain browser GET reproduces the request, otherwise a multi-line `curl` (or a two-step shell snippet for Map Tiles sessions) with only the headers that matter.

Each probe gets one status:

- **ENABLED**: the key can use this API (a finding).
- **DENIED**: the API is disabled, restricted, needs billing, or needs OAuth (the expected, secure result).
- **ERROR**: invalid key, quota exceeded, network error or an unexpected response.
- **MANUAL**: cannot be decided server-side (Maps JavaScript API). An HTML PoC is provided.

GCP project numbers leaked in Google's error messages are shown in the header.

`--html FILE` writes the same report as a single offline HTML file: both tables, a copy button per PoC, a toggle to hide denied probes, light/dark mode. All values from Google's responses are HTML-escaped.

Exit codes: `0` no API usable, `1` at least one API usable, `2` invalid key / inconclusive.

### Notes

- **IP-restricted keys** can't be tested from an arbitrary machine (the source IP can't be spoofed). The tool explains this case. Android/iOS app restrictions are detected as well.
- **Maps JavaScript API** keys are validated in the browser only. Serve the HTML PoC from an allowed origin and watch for `gm_authFailure`.
- Modern and legacy surfaces are enabled independently in a project, so both are probed where they exist (e.g. Places API (New) `places.googleapis.com` vs legacy `maps/api/place/*`, Routes API v2 vs Directions/Distance Matrix).
- **Gemini / Generative Language API**: `AIza…` keys used for Maps/Firebase can also reach Gemini if the API is enabled in the same project ([Truffle Security](https://trufflesecurity.com/blog/google-api-keys-werent-secrets-but-then-gemini-changed-the-rules)). Besides listing models, the tool checks whether uploaded **files** and **cached contents** are readable (data exposure). These are flagged as high risk (⚠).
- **Pricing** illustrates the potential cost impact of a leaked key (lowest paid tier, hardcoded in `pricing.py`). Some probes (notably Places) intentionally request a richer field set to reflect costlier SKUs. Always verify against the official pricing list.
- Probes send minimal requests, but billable APIs may incur a few billable events on the key owner's project.
