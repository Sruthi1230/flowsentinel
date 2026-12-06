# FlowSentinel fault taxonomy

A sample can have 0, 1 or 2 faults, so labels are multi-hot.

| Label | What it means | How we inject it | Caught by |
|---|---|---|---|
| missing_error_handler | Flow has no error handler | Delete the error-handler element | Graph model |
| unbounded_retry | Connection retries forever | reconnect becomes reconnect-forever | Graph model |
| missing_timeout | HTTP request has no responseTimeout | Delete the attribute | Graph model |
| schema_mismatch | Transform reads a field the input doesn't declare | Change a field name in the DataWeave script | Code model |
| mq_missing_ack | Subscriber uses manual acknowledgement but never acks, so messages redeliver | Delete the ack operation | Graph model |
| sfdc_unbounded_query | SOQL query has no LIMIT and can return huge result sets | Strip the LIMIT clause | Code model |
| hardcoded_credentials | Secret written in plain text instead of a ${property} placeholder | Replace the placeholder with a literal | Code model |
| scatter_gather_no_timeout | Scatter-Gather has no timeout, so one slow route can block the flow | Delete the timeout attribute | Graph model |
| parallel_foreach_unbounded | Parallel For Each has no maxConcurrency, so it can exhaust threads | Delete maxConcurrency | Graph model |
| batch_unlimited_failures | Batch job never stops on failed records | Set maxFailedRecords to -1 | Code model |
| error_swallowed | Error is swallowed and the caller sees success | on-error-propagate becomes on-error-continue | Graph model |
| objectstore_no_ttl | Object store entries never expire | Delete entryTtl | Graph model |
| file_overwrite | File write silently overwrites existing files | mode CREATE_NEW becomes OVERWRITE | Code model |
| sftp_no_host_verification | SFTP skips host key verification | Delete knownHostsFile | Graph model |
| missing_reconnection | Any connection with no reconnection strategy | Delete the reconnection block | Graph model |
| insecure_protocol | Connection uses HTTP instead of HTTPS | protocol HTTPS becomes HTTP | Code model |
| excessive_retries | Retry count in the hundreds hammers a failing system | Set the retry count to 1000 | Code model |
| payload_logging | Logger prints the whole payload, which can leak personal data | Set logger message to the payload | Code model |