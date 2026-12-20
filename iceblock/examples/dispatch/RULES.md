# Dispatch rule R13

Accept a JSON array of messages written as `tenant/job`. Send each distinct job at most once per tenant in a batch. A job with the same name in a different tenant is a separate delivery. Return the number of deliveries as a JSON integer.

An empty batch delivers zero jobs. Repeating `north/7` delivers one job. Sending both `north/7` and `south/7` delivers two jobs.
