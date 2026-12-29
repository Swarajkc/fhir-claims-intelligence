# Phase 3 · Raw resources

The source client performs read-only R4 searches against the public HAPI test server. Never point this demonstration at personal data. The synthetic source is isolated from HAPI under a separate data root. The server has no guarantee of test data quality. Treat staging files, transaction logs, checkpoints and tables as restricted.

## How a run works

1. The writer acquires an OS file lock and records the UTC upper bound of one batch. A baseline covers updates from 1900 up to this bound. Incremental windows begin five minutes before the last fully committed upper bound. The window is half open. Update timestamps refer to the server, independent of healthcare service dates.
2. Requests validates server metadata and uses paired update filters with an accurate total. Each resource type has its own sequence of opaque same-origin page links. Transient failures receive bounded retries. The log prints only counts, page ordinals and status codes.
3. A page parser locates each original resource substring inside validated UTF-8 JSON. Numeric spelling, whitespace and escapes survive. Missing or malformed entries keep their original text for rejection. Each completed resource window gets a private spool file. A restart replays the unfinished type with identical bounds.
4. Spark checks the digest and record count, deterministically chooses one occurrence of every exact payload, then uses an insert-only Delta MERGE on replays. Keys include the source, type, logical ID, opaque version and content digest. The job checks durable keys and records inserted and replayed counts. Malformed records that reached Bronze count as stored, then get reviewed in Silver.
5. A JSON pointer advances only after all five windows and the Delta batch audit table commit. The manifest pins the five input versions. An incomplete merge cannot change a previously published website. Committed spool payloads are removed after raw originals are in Delta. Batch diagnostics remain under the private run folder.

## Recovery and limits

Rerun the same command to resume a pending batch. An expired page restarts its type from the original bounded search. Unexpected response types, empty baselines, missing pages or inconsistent totals stop the run. The error file and logs identify the incomplete stage. A durable source outage requires a separately assessed synthetic source such as CMS Blue Button. The local generated fixtures demonstrate the program independently and are never reported as HAPI data.

The process conservatively blocks a full rescan that loses previously observed resource IDs. Investigate removals or a server reset before starting an isolated new baseline. Search cannot capture every intermediate change or deletion. An incremental run can be empty. Schedule periodic full comparisons manually and keep separate source directories. The code does not automatically retire records, start a scheduler or change infrastructure.

A successful group of windows must have five COMPLETE states. For each type, entries seen must equal inserted plus replayed plus pre-storage rejects. An independent identity count compares distinct identified versions plus repeated versions plus missing identifiers with the same observed count. Exact retries are excluded from occurrence totals. See the bronze_window query in [the SQL checks](../design/sql/checks.sql).
