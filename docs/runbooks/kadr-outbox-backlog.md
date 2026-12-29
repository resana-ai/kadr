# KadrOutboxBacklog

**Severity:** page · **SLO:** status sync with Core p95 < 60 s; webhooks p95 < 60 s (product doc §12)

## What it means

The oldest unpublished row in `kadr_api.outbox` is more than two minutes old. Events are not reaching Kafka, so publishing, screening, notifications, Core sync and customer webhooks are all late.

## Diagnose

1. How far behind are we?
   ```sql
   SELECT topic, count(*), min(created_at) FROM kadr_api.outbox
   WHERE published_at IS NULL GROUP BY topic ORDER BY 3;
   ```
2. Is the relay running? It runs inside every `kadr-api` pod (`KADR_EMBEDDED_RELAY=true`). Look for `relay.failed` in the logs:
   ```bash
   kubectl -n kadr logs deploy/kadr-api --since=15m | grep relay
   ```
3. Is Kafka reachable and accepting writes? Check the broker health and the topic's ISR in your Kafka tooling (`rpk cluster health`, or the Strimzi status).

## Mitigate

- Kafka down: nothing is lost. Rows stay in the outbox and are sent in order once Kafka is back. Watch the backlog drain.
- One row that fails by itself: its id is in the `event.not_sent` or `audit.held` log entry (`waiting: true`). Only its own record waits. Fix the cause; don't delete the row, because the event matters to consumers.
- Relay stuck after a database failover: restart the API pods (`kubectl -n kadr rollout restart deploy/kadr-api`).

### Screening usage

With Core, a screening worker requests one credit after parsing and criteria checks, before model work. The reservation lasts 24 hours. A quota refusal leaves the application in `pending_quota`. A model failure triggers a release and a retry. If the release cannot reach Core, the reservation expires automatically.

Screening results and usage receipts share a transaction. The relay settles each completed screening with its original hold and `screen:<application>:<criteria_version>` key. A duplicate attempt that acquired another hold queues a release of that extra hold. Upgrade Core through migration 0040 and deploy the updated API and relay before upgrading screening workers. Keep older usage rows until they settle.

For a 409 on a usage row, review the original screening result, reservation, and Core usage receipt together. An expired or released hold cannot authorize new usage. The relay retains the row with `refused = 'entry'` for review. Do not strip the hold ID, change the key, or blindly replay a charge. Escalate unrecorded completed work to the billing owner for reconciliation.

## Escalate

If Kafka itself is the cause, page the platform team that runs the cluster.

## Set aside

An event, answer or audit entry that the receiver refuses for good (Core answers 403, 404 or 422, or it is too large for Kafka) is set aside so that the others go on. It keeps its content and a mark in the column `refused` of `kadr_api.outbox`. While Core or Kafka is away nothing is set aside: the rows wait and are sent in order when it is back.

| Mark | What it is | State | Alert |
| --- | --- | --- | --- |
| `entry` | anything else | closed until you send it again | `KadrOutboxRefused` (ticket) |
| `deletion` | about the deletion or export of a person's data | a request, or our answer to it, stays open and is tried again every minute; an audit entry waits for you | `KadrDeletionOpen` (page) |

`KadrOutboxBacklog` (page) rings when a row without a mark waits too long, `KadrOutboxMeasureMissing` (ticket) when nobody measures. The API reads the numbers from the database (`kadr_outbox_refused`, `kadr_outbox_oldest_age_seconds`), so they survive a restart.

Find the rows:

```sql
SELECT id, topic, key, refused, created_at, published_at IS NULL AS open
FROM kadr_api.outbox WHERE refused IS NOT NULL ORDER BY created_at;
```

The reason is in the log of the time, under the id of the row. Remove the cause first (the company removed the product, a scope is missing, a fault in our code). Then send the row again:

```sql
UPDATE kadr_api.outbox SET refused = NULL, published_at = NULL WHERE id = '...';
```

If it is refused again, the mark comes back. Never delete a row with the mark `deletion`: the person's request is not finished. If the company no longer exists in Core, write that down with the ticket and clear the mark.

An event that a worker (publisher, intake, screening) could not handle five times has the topic `kadr-int.again`, and its key is the topic it came from. When you send it again, only the workers that read that topic get it. A row about a deletion goes back to the worker every 60 seconds until it is handled; its mark stays, and rings, until you have seen in the worker's log that it is done and clear the mark yourself:

```sql
UPDATE kadr_api.outbox SET refused = NULL WHERE id = 'in_...' AND published_at IS NOT NULL;
```

An audit entry that Core refused is marked in `kadr_api.audit_events` in the same way; there the column that says it was sent is `forwarded_at`.

Before you go back to the version without the mark, finish the open rows: the step back closes the rows only this version can work on, and keeps them.
