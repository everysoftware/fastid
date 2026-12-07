# Performance, with the evidence

FastID publishes its benchmark tooling and measurements in the separate [FastID Benchmark repository](https://github.com/everysoftware/fastid-benchmark). The December 4, 2026 study measures repeated OAuth `client_credentials` token issuance. It helps describe this specific workload and configuration. It does not measure interactive login, password verification or the maximum capacity of an installation.

## Observed token throughput

Successful requests per second, rounded to the nearest whole request. Each row summarizes the included trials for that system and CPU quota. Where several trials exist, values are their median; the range is the observed minimum and maximum.

| IAM CPU quota | FastID successful req/s | Included trials | Observed range | Keycloak successful req/s | Included trials | Observed range |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3,803 | 1 | 3,803 | 705 | 3 | 673-750 |
| 4 | 10,706 | 2 | 10,253-11,159 | 12,739 | 2 | 11,923-13,555 |
| 8 | 11,187 | 1 | 11,187 | 14,385 | 1 | 14,385 |

FastID had higher observed throughput at one CPU; Keycloak had higher observed throughput at four and eight CPUs. Sparse, unequal repetition limits the strength of the comparison. A single trial provides no estimate of between-trial variation.

### Latency and memory

| System | IAM CPU quota | HTTP p95, ms | Mean IAM working set, MiB | Measured failures |
| --- | ---: | ---: | ---: | ---: |
| FastID | 1 | 580 | 241 | 0 |
| FastID | 4 | 225 | 703 | 0 |
| FastID | 8 | 330 | 1,314 | 0 |
| Keycloak | 1 | 3,800 | 1,140 | 0 |
| Keycloak | 4 | 235 | 1,315 | 0 |
| Keycloak | 8 | 300 | 1,369 | 0 |

Latency values are medians of the per-trial Locust percentiles, not percentiles pooled across requests. Memory is the median of the per-trial mean Docker working set, not RSS or total deployment memory. PostgreSQL, Redis and other supporting services are excluded from the IAM memory column. All included FastID and Keycloak measurement windows had zero recorded failures.

### Authentik and excluded runs

The main cohort also contains three Authentik trials at one CPU. They recorded **zero successful token requests**, a 100% measured failure rate, and median total throughput of 337 req/s. Failed responses do not count as successful throughput. This result is an observed failure condition of that configuration, not a useful estimate of Authentik's normal serving capacity. There are no included Authentik points at four or eight CPUs in the summary.

The manifest excludes two diagnostic FastID sessions with different worker configurations and timeouts. They are retained in the benchmark evidence. The included FastID one-CPU result has only one trial, despite three expected trials in the summary. Do not treat the planned repeat count as the completed sample count.

## What was measured

- **Host:** ARM64 macOS and local Docker. Shared-host scheduling and virtualization affect the results.
- **Request:** OAuth `client_credentials`, form-based client authentication, empty scopes, HS256 access tokens and approximately 300-second lifetime.
- **Load:** 2,000 concurrent Locust clients, no intentional pause, ten load-generator worker processes. This is a closed workload: request arrival rate depends on response time.
- **Window:** 120 seconds of warmup after client spawning, followed by 60 seconds of measurement.
- **Resources:** IAM CPU quotas of 1, 4 and 8, with a 4 GiB IAM memory limit. PostgreSQL is connected directly, without PgBouncer. Supporting services consume additional resources.
- **Versions:** the study records trial configuration hashes and container identities in its provenance artifacts. These are historical observations, not measurements of every later release.

The common grant, signing algorithm and resource quotas do not make the products perform identical work. Native token claims, response sizes, caching and credential validation differ. The pinned Authentik policy includes an additional ID token even with empty scopes. Consult the recorded token policy before interpreting comparisons.

Success means HTTP 200, valid JSON and a nonempty `access_token`; it is not cryptographic verification of every issued token. The workload has a ten-second request timeout. Latency and throughput describe the requests this closed model actually sent; they do not establish behavior under a fixed external request rate or production service-level objectives.

## Evidence

The landing page and tables use the `main` role of cohort `hs256-direct-saturation-2000-uvloop` in the following immutable snapshot of the benchmark repository, commit `f6730ad35ed722a90ebfec3ab889ee8d13c77ead`:

- [Summary CSV: exact values, trial counts and ranges](https://github.com/everysoftware/fastid-benchmark/blob/f6730ad35ed722a90ebfec3ab889ee8d13c77ead/results/studies/2026-12-04/analyzed/summary.csv)
- [Trial manifest: included and excluded sessions](https://github.com/everysoftware/fastid-benchmark/blob/f6730ad35ed722a90ebfec3ab889ee8d13c77ead/results/studies/2026-12-04/manifest.json)
- [Provenance: recorded trial configurations](https://github.com/everysoftware/fastid-benchmark/blob/f6730ad35ed722a90ebfec3ab889ee8d13c77ead/results/studies/2026-12-04/analyzed/provenance.csv)
- [Analysis semantics and limitations](https://github.com/everysoftware/fastid-benchmark/blob/f6730ad35ed722a90ebfec3ab889ee8d13c77ead/results/studies/2026-12-04/analyzed/METHOD.md)
- [Study method and interpretation boundaries](https://github.com/everysoftware/fastid-benchmark/blob/f6730ad35ed722a90ebfec3ab889ee8d13c77ead/notes/benchmark/2026-12-04-methods.md)
- [Recorded token policy](https://github.com/everysoftware/fastid-benchmark/blob/f6730ad35ed722a90ebfec3ab889ee8d13c77ead/token-policy.json)

Reproduce the benchmark on infrastructure and workloads representative of your deployment. Start with the [benchmark repository instructions](https://github.com/everysoftware/fastid-benchmark), then retain the session configuration and raw results alongside any conclusions.
