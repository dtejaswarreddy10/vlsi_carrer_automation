import sqlite3, json
conn = sqlite3.connect('data/jobs.db')
conn.row_factory = sqlite3.Row
rows = conn.execute("SELECT c.name company, j.title, j.location, j.apply_url, j.first_seen_at FROM jobs j JOIN companies c on j.company_id=c.id WHERE j.is_new=1 ORDER BY c.name, j.title LIMIT 50").fetchall()
print(json.dumps([dict(r) for r in rows], indent=2))
