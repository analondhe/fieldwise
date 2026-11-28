# 09: MLflow tracing and cost tracking

**What to build:** Every document extraction is traced in MLflow: model calls, retries, and checks, with token usage and computed cost. The builder can open MLflow and inspect any document's extraction. Cost per document is persisted and visible in run results.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] MLflow runs as a service in Docker Compose
- [ ] Spans for document extraction, each model call (including retry), and checks
- [ ] Input/output tokens and cost recorded per call and per document
- [ ] Cost per document stored and returned in results
- [ ] Tracing can be disabled by configuration (used in tests and demo mode)
- [ ] README explains how to open and read traces
