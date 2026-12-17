from kadr_common.cron import Job, main

JOBS = (
    Job("retention", "0 3 * * *", ("kadr_api.jobs.run", "retention")),
    Job("purge-uploads", "30 2 * * *", ("kadr_api.jobs.run", "purge")),
    Job("purge-idempotency", "15 * * * *", ("kadr_api.jobs.run", "purge_idempotency")),
    Job("still-reviewing", "0 10 * * *", ("kadr_api.jobs.run", "still_reviewing")),
)

if __name__ == "__main__":
    main(JOBS)
