"""Synthetic knowledge-base seed: one entry per fault. Incidents go into the index;
queries are differently worded symptoms held out for evaluation."""

SEED = {
    "missing_error_handler": {
        "incidents": [
            "API returns a raw stack trace to callers when a downstream call fails.",
            "Flow failure leaves no log entry and the caller gets a generic 500 with internal details.",
            "Unhandled exception stops processing and nothing alerts the team.",
        ],
        "queries": [
            "customers see java exception text in the http response",
            "no logs or alerts when one of our flows blows up",
            "error escapes the flow and the consumer gets an unformatted failure",
        ],
        "cause": "The flow has no error handler, so errors propagate unhandled to the caller or the runtime.",
        "fix": "Add an error handler that logs the error with the correlation id and returns a clean error response.",
        "prevention": "Require an error handler on every flow in code review and lint checks.",
    },
    "unbounded_retry": {
        "incidents": [
            "Integration keeps reconnecting to the partner system for hours after it went down.",
            "Connection retry loop never ends and threads pile up during an outage.",
            "Application never gives up reconnecting and floods the target when it recovers.",
        ],
        "queries": [
            "service hammers a dead endpoint forever and will not stop retrying",
            "endless reconnect attempts keep the worker busy during the outage",
            "app retries indefinitely against a system that is down",
        ],
        "cause": "The connection uses reconnect-forever, so retries never stop.",
        "fix": "Replace reconnect-forever with a bounded reconnect count and frequency and fail to an error path.",
        "prevention": "Ban reconnect-forever in review and cap retries in connection templates.",
    },
    "missing_timeout": {
        "incidents": [
            "Requests to the downstream API hang for minutes and callers time out.",
            "Worker threads are blocked waiting for a response that never arrives.",
            "One slow dependency stalls the whole flow because the request has no response timeout.",
        ],
        "queries": [
            "calls to the backend sit there waiting and never return",
            "thread pool drained because a remote call has no deadline",
            "slow upstream freezes our endpoint",
        ],
        "cause": "The HTTP request has no responseTimeout, so it can wait indefinitely.",
        "fix": "Set an explicit responseTimeout on every HTTP request and handle the timeout error.",
        "prevention": "Make a response timeout part of the standard HTTP request template.",
    },
    "schema_mismatch": {
        "incidents": [
            "Transform output has null fields after the upstream payload field names changed.",
            "DataWeave mapping reads a field the input does not declare, so values come out empty.",
            "Downstream rejects messages because mapped attributes are missing.",
        ],
        "queries": [
            "mapped values are null because the script references a differently named field",
            "field names in the transformation do not line up with the declared input",
            "target system complains about missing attributes after the transform",
        ],
        "cause": "The DataWeave script references a field that is not in the declared input (the name or its case differs).",
        "fix": "Align field names with the input contract, including case, and add a contract test for the mapping.",
        "prevention": "Add contract tests that compare each transform with the declared input fields.",
    },
    "mq_missing_ack": {
        "incidents": [
            "Messages from the queue are redelivered over and over after processing succeeds.",
            "Subscriber processes each message but the queue still shows it in flight and redelivers.",
            "Duplicate processing because messages are never acknowledged.",
        ],
        "queries": [
            "same message keeps coming back from the queue",
            "in-flight count grows and messages reappear after the lock expires",
            "consumer handles messages twice because the broker never hears back",
        ],
        "cause": "The subscriber uses manual acknowledgement but no ack operation runs, so the broker redelivers.",
        "fix": "Add an ack operation after successful processing and a nack or dead-letter path on failure.",
        "prevention": "Use a standard subscriber template that includes ack, nack and a dead-letter queue.",
    },
    "sfdc_unbounded_query": {
        "incidents": [
            "Salesforce query returns hundreds of thousands of rows and the flow runs out of memory.",
            "Nightly sync slows down and hits API limits because the query has no row cap.",
            "Out of memory while reading all records of a Salesforce object.",
        ],
        "queries": [
            "heap errors after querying a big salesforce object",
            "sync job pulls the entire object and exceeds governor limits",
            "query without a row limit makes the worker crash",
        ],
        "cause": "The SOQL query has no LIMIT and no filter, so it can return an entire object.",
        "fix": "Add a LIMIT or filter, paginate large reads and use batch processing for bulk data.",
        "prevention": "Lint SOQL for a row cap and review any query on a large object.",
    },
    "hardcoded_credentials": {
        "incidents": [
            "Password found in plain text in the source repository.",
            "Security scan flags a connector config containing a literal secret.",
            "Credentials were rotated but the application still uses the old value written in the config.",
        ],
        "queries": [
            "secrets are committed in the application configuration",
            "audit found a connector password written directly in the xml",
            "changing the password needed a code change and a redeploy",
        ],
        "cause": "A secret is written as a literal value instead of a property placeholder.",
        "fix": "Move the value to a secure property, reference it with a placeholder and rotate the exposed secret.",
        "prevention": "Run a secret scanner in CI and fail the build on literal credentials.",
    },
    "scatter_gather_no_timeout": {
        "incidents": [
            "Parallel routes finish but one slow route holds the whole response for minutes.",
            "Scatter-gather hangs when a single branch calls a stalled service.",
            "Request never completes because one scatter-gather route does not return.",
        ],
        "queries": [
            "one branch of the parallel call blocks the combined response",
            "fan-out step waits forever for its slowest route",
            "gather step never finishes when a route stalls",
        ],
        "cause": "The scatter-gather has no timeout, so it waits for the slowest route indefinitely.",
        "fix": "Set a scatter-gather timeout and handle partial failures per route.",
        "prevention": "Require a timeout on every scatter-gather in review.",
    },
    "parallel_foreach_unbounded": {
        "incidents": [
            "Parallel For Each spawns hundreds of concurrent calls and overwhelms the target.",
            "Thread pool exhaustion when a large collection is processed in parallel.",
            "Backend rate limits triggered by unbounded parallel iteration.",
        ],
        "queries": [
            "too many simultaneous calls fired while looping over a large list",
            "parallel loop saturates threads and starves other flows",
            "downstream throttles us because the loop has no concurrency cap",
        ],
        "cause": "The parallel-foreach has no maxConcurrency, so concurrency is effectively unbounded.",
        "fix": "Set maxConcurrency to a value the target system and the worker can handle.",
        "prevention": "Set a default concurrency limit in the team template.",
    },
    "batch_unlimited_failures": {
        "incidents": [
            "Batch job keeps running while most records fail and nobody notices.",
            "Failed records pile up silently because the batch never stops on errors.",
            "Nightly batch reports success though large parts of the data failed.",
        ],
        "queries": [
            "batch carries on despite a huge share of failing records",
            "no failure threshold so the job never aborts on bad data",
            "job finished green but half the records errored",
        ],
        "cause": "maxFailedRecords is -1, so the batch job never stops on failures.",
        "fix": "Set a failure threshold, route failed records to a dead-letter store and alert on it.",
        "prevention": "Alert on failed record counts and set a threshold in every batch job.",
    },
    "error_swallowed": {
        "incidents": [
            "Caller receives HTTP 200 although the downstream call failed.",
            "Errors are logged but the flow reports success to the client.",
            "Data is silently lost because failures are caught and ignored.",
        ],
        "queries": [
            "client thinks the request worked but nothing was saved",
            "failures disappear and the response still says ok",
            "exception is caught and the flow continues as if nothing happened",
        ],
        "cause": "An on-error-continue handler catches the error and lets the flow return success.",
        "fix": "Use on-error-propagate for failures the caller must see and return an error response.",
        "prevention": "Review every on-error-continue and justify it in the pull request.",
    },
    "objectstore_no_ttl": {
        "incidents": [
            "Object store grows without bound until the application runs out of disk.",
            "Stale entries never expire and storage usage keeps rising.",
            "Persistent object store reaches its limit after weeks of running.",
        ],
        "queries": [
            "storage usage climbs steadily because cached entries are never removed",
            "persisted keys stay forever and the store fills up",
            "application disk fills over time from stored watermarks",
        ],
        "cause": "The object store has no entryTtl, so entries never expire.",
        "fix": "Set entryTtl and maxEntries on the object store and clean up old keys.",
        "prevention": "Require a TTL and a maximum number of entries on every object store.",
    },
    "file_overwrite": {
        "incidents": [
            "Output file is replaced by the next run and the previous data is gone.",
            "Overwrite mode destroys files that downstream jobs had not picked up yet.",
            "Reports were lost after a rerun wrote over the earlier file.",
        ],
        "queries": [
            "earlier export disappeared because the job rewrote the same file",
            "rerun replaced yesterday output with new data",
            "files get clobbered when two runs write the same path",
        ],
        "cause": "The file write uses OVERWRITE mode, so existing files are replaced.",
        "fix": "Use CREATE_NEW with unique file names such as a timestamp or correlation id, or archive before writing.",
        "prevention": "Default to CREATE_NEW with unique names in file write templates.",
    },
    "sftp_no_host_verification": {
        "incidents": [
            "Security review: the SFTP connection does not verify the server host key.",
            "Transfers could be intercepted because no known hosts file is configured.",
            "SFTP connector accepts any server identity.",
        ],
        "queries": [
            "we do not check which server we are really connecting to over sftp",
            "man in the middle risk on the file transfer connection",
            "no host key pinning on the secure file transfer",
        ],
        "cause": "knownHostsFile is not configured, so the server host key is not verified.",
        "fix": "Configure knownHostsFile with the trusted server key.",
        "prevention": "Keep a known hosts file for every SFTP connection and check for it in CI.",
    },
    "missing_reconnection": {
        "incidents": [
            "Connection drops after a network blip and the flow never recovers until restart.",
            "After the broker restarted the connector stayed disconnected.",
            "Intermittent failures persist because the connection has no reconnection strategy.",
        ],
        "queries": [
            "integration stays broken after a short outage until someone restarts it",
            "no automatic recovery when the connection is lost",
            "connector does not try to establish the connection again",
        ],
        "cause": "The connection has no reconnection strategy.",
        "fix": "Add a bounded reconnection strategy with a count and a frequency to the connection.",
        "prevention": "Include a bounded reconnection strategy in every connection template.",
    },
    "insecure_protocol": {
        "incidents": [
            "Traffic to the partner API goes over plain HTTP.",
            "Credentials are sent without TLS because the request config uses HTTP.",
            "Security scan: unencrypted connection to an external service.",
        ],
        "queries": [
            "data is sent in clear text to the external endpoint",
            "connection does not use TLS",
            "unencrypted calls to a third party api",
        ],
        "cause": "The connection uses protocol HTTP instead of HTTPS.",
        "fix": "Switch the protocol to HTTPS with a TLS context and valid certificates.",
        "prevention": "Fail CI on any connection configured with plain HTTP.",
    },
    "excessive_retries": {
        "incidents": [
            "Retry storm: each failed request is retried a thousand times against a struggling service.",
            "Until-successful with a huge retry count keeps the flow busy for hours.",
            "Outage made worse by aggressive retries from our integration.",
        ],
        "queries": [
            "our retries multiply the load on a system that is already failing",
            "flow keeps retrying a failing call far too many times",
            "retry count is so high the failure takes ages to surface",
        ],
        "cause": "The retry count is set to hundreds or thousands.",
        "fix": "Reduce retries to a small number, add backoff and surface the failure.",
        "prevention": "Cap retries at a small number in templates and review any higher value.",
    },
    "payload_logging": {
        "incidents": [
            "Customer personal data appears in the application logs.",
            "Logs contain full message bodies including sensitive fields.",
            "Compliance finding: payload logged at info level.",
        ],
        "queries": [
            "sensitive customer details show up in log files",
            "whole request body is printed to the logs",
            "pii leak through log statements",
        ],
        "cause": "A logger prints the entire payload.",
        "fix": "Log only identifiers and selected non-sensitive fields and mask the rest.",
        "prevention": "Ban logging the full payload and mask sensitive fields in log helpers.",
    },
}