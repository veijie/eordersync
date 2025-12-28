Usage
-----
1. Copy `.env.template` to `.env` and fill in database credentials.
2. Install dependencies: `pip install -r requirements.txt`
3. Run the sync script:

```bash
python supplier.py
```

Additional flags
-
- `--check` : only verify mappings, do not write any changes to MySQL. Useful to validate which rows would be updated.
- `--test-connections` : only test MySQL and MSSQL connections and exit (returns non-zero on failure).
- `--limit N` or `-n N` : limit processing to N rows.
 - `--supplier-code` or `-c` : check a specific supplier by `customer_code` (prints xo_customer, sync_key_map, btype; if one side is missing it will be reported).
 - `--eorder-id` or `-i` : check a specific supplier by `xo_customer.ID` (same behavior as `--supplier-code`).
 - `--log-file` : write log output to the given file (in addition to console).
 - `--report-csv` : path to save a CSV report for the checked rows.
 - `--show-sql` : when checking a single supplier, print the SQL queries and parameters used (helpful for debugging).

Usage
-----

1. Copy `.env.template` to `.env` and fill in database credentials.
2. Install dependencies: `pip install -r requirements.txt`
3. Run the sync script:

```bash
python supplier.py
```

Additional flags
----------------

- `--check` : only verify mappings, do not write any changes to MySQL. Useful to validate which rows would be updated.
- `--test-connections` : only test MySQL and MSSQL connections and exit (returns non-zero on failure).
- `--limit N` or `-n N` : limit processing to N rows.
- `--supplier-code` or `-c` : check a specific supplier by `customer_code` (prints xo_customer, sync_key_map, btype; if one side is missing it will be reported).
- `--eorder-id` or `-i` : check a specific supplier by `xo_customer.ID` (same behavior as `--supplier-code`).
- `--log-file` : write log output to the given file (in addition to console).
- `--report-csv` : path to save a CSV report for the checked rows.
- `--show-sql` : when checking a single supplier, print the SQL queries and parameters used (helpful for debugging).

What it does
------------

- Scans `sync_key_map` rows where `TABLE_KEY='CUSTOMER_INFO'` and `GRASP_ID` is null/empty.
- Joins to `xo_customer` to obtain `customer_code` and `customer_name`.
- Queries MSSQL `btype` table for a matching `userCode` and `FullName`.
- If found, writes `GRASP_ID` (the `typeId`) into `sync_key_map`, sets `sync_status=1`, `opera_time` and `result_msg='ok'`.
- If not found or error, writes `result_msg` and leaves `GRASP_ID` null.

Docker
------

Build images and run with docker-compose (this project does not auto-create production databases; provide a `.env` with DB settings):

```bash
# build and start services
docker-compose build
docker-compose up -d

# backend available at http://localhost:8000/api/health
# frontend (nginx serving built app) available at http://localhost:5173/
```

Notes:

- The backend reads configuration from `.env` (same as local run). Do not commit secrets.
- The compose file does not include DB containers by default; connect to your existing MySQL/MSSQL instances.

Publish to GitHub
-----------------

Quick steps to create a GitHub repo and push (optional — requires `gh` CLI or use manual remote setup):

```bash
# initialize and push (already done locally by the helper script below)
git init
git add .
git commit -m "Initial commit"

# If you have GitHub CLI and are authenticated:
gh repo create eordersync --public --source=. --remote=origin --push

# Or create a repo on GitHub, then:
git remote add origin https://github.com/<your-user>/eordersync.git
git branch -M main
git push -u origin main
```
