import db

db.init_db()
job = {"title": "Junior Data Analyst", "company": "Acme Ltd",
       "url": "https://example.com/job/1?utm_source=email", "source": "test"}

print(db.upsert_job(job)) # (1, True)  -> new
print(db.upsert_job(job)) # (1, False) -> duplicate
print(db.upsert_job({**job, "salary_text": "£30k",
                     "url": "https://other.com/x"})) # (1, False) -> same job, fills salary

with db.connect() as c:
    rows = c.execute("SELECT id, title, company, salary_text FROM jobs").fetchall()
    print([dict(r) for r in rows])
