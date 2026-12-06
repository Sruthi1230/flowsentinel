# FlowSentinel fault taxonomy

| Label | What it means | How we inject it | Caught by |
|---|---|---|---|
| missing_error_handler | Flow has no error-handler | Delete the error-handler element | Graph model |
| unbounded_retry | Connection retries forever | Turn reconnect into reconnect-forever | Graph model |
| missing_timeout | HTTP request has no responseTimeout | Delete the attribute | Graph model |
| schema_mismatch | Transform reads a field the input doesn't declare | Change a field name in the DataWeave script | Code model |
| (none) | Clean flow | No injection | |

A sample can have 0, 1 or 2 faults, so labels are multi-hot.