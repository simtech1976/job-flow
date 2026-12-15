import db

db.init_db()
db.upsert_job({
    "title": "Python Developer", "company": "Northwind", "location": "Remote"
    })
db.upsert_job({
    "title": "Data Engineer", "company": "Cumbria Council", "location": "Carlise"
})

jobs = db.list_jobs()
print(len(jobs), "jobs:", [job["title"] for job in jobs])

first = jobs[0]["id"]
db.update_job(first, status="applied", notes="Sent CV")
print(db.get_job(first)["status"], db.get_job(first)["applied_at"][:10])

print(db.status_counts())
print([j["title"] for j in db.list_jobs(search="carlise")])

# SQL injection attempt
print(db.list_jobs(search="x'; DELETE FROM jobs; --"), len(db.list_jobs()))

db.mark_email("msg-1", "New jobs for you", "alerts@reed.co.uk", "", 2)
print(db.email_seen("msg-1"), db.email_seen("msg-2"), db.email_stats())
