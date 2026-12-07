# Observability

FastID includes Prometheus request metrics and OpenTelemetry tracing. It emits application/access logs; tracing adds trace and span identifiers for correlation. Grafana, Prometheus, Tempo and Loki are external tools, not embedded services.

## Metrics and tracing

```dotenv
FASTID_METRICS_ENABLED=true
FASTID_TRACING_ENABLED=true
FASTID_OTLP_ENDPOINT=http://127.0.0.1:4317
FASTID_BRANDING_SERVICE_NAME=fastid
FASTID_ENVIRONMENT=production
```

`FASTID_OTLP_ENDPOINT` is the current setting; `FASTID_TEMPO_URL` is not used. The exporter uses OTLP over gRPC with an insecure connection, so use a trusted collector connection appropriate to this implementation. The branding service name and environment setting become telemetry resource attributes. `FASTID_SERVICE_NAME` exists in the telemetry settings model but is not used by the current app factory; set `FASTID_BRANDING_SERVICE_NAME` instead.

`/metrics` exposes OpenMetrics output. Request instrumentation reports counts, in-progress requests, response status, processing time and exceptions, with route/method/application labels and trace exemplars. Tracing instruments FastAPI, HTTPX, logging and SQLAlchemy where configured in the app factories.

The production entrypoint prepares `PROMETHEUS_MULTIPROC_DIR` for Gunicorn workers. When running outside that entrypoint, set up a writable multiprocess directory before starting the process if scraping this endpoint; do not share stale worker metric files across independent runs.

## Health endpoints

| Path | Actual behavior |
| --- | --- |
| `/readiness` | Returns `{"status":"ok"}`; does not probe dependencies |
| `/liveness` | Probes database and cache, returning `{"db":true,"cache":true}` or false values on failure |

The names do not imply Kubernetes-style readiness semantics. Inspect the JSON values from `/liveness`; dependency failures are reported in the body rather than a failure HTTP status. The base Compose healthcheck uses `/readiness`.

## Dashboards and logs

The companion [fastid-observability repository](https://github.com/everysoftware/fastid-observability) contains example infrastructure and dashboards. Connect your own collection, storage and visualization stack to the exposed telemetry.

![Example metrics dashboard](../img/grafana_metrics.png)

Logs, traces and webhook records may contain request context or personal information. Configure collection access and retention for your deployment. Avoid recording application secrets and bearer tokens in downstream tools.
