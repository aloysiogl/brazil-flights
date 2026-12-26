# Flight data

The site reads `brazil-flights.routes.routes` in BigQuery (location `EU`, no
table expiration). To rebuild it from ANAC's open data:

```bash
uv run --with pandas scripts/build_routes.py
bq load --project_id=brazil-flights --replace --source_format=CSV --skip_leading_rows=1 \
  --schema=origin_airport:STRING,destination_airport:STRING,date:DATE,type:INTEGER,airline:STRING,origin_state:STRING,destination_state:STRING,count:INTEGER,duration:INTEGER,delay:INTEGER \
  brazil-flights:routes.routes data/routes_counts.csv
node scripts/snapshot_defaults.js  # saved answers for unfiltered visits; then redeploy
```

The map outlines were reduced once with `python3 scripts/shrink_maps.py`.
