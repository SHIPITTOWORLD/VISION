# Contributing to VISION

Start with a small, reproducible task. Describe the expected result and what you observed. Include the operating system, mode, provider name and model ID. Remove any credentials, launch links and private content.

## Run the checks

```sh
uv sync --locked
uv run playwright install chromium
uv run ruff check vision tests
uv run ruff format --check vision tests
uv run pytest -q
uv build --wheel
```

Tests use simulated provider responses. Browser integration tests use real Chromium with a local fixture and skip if a browser is unavailable. To refresh the README captures, set `VISION_SCREENSHOTS` to a temporary directory and run `uv run pytest tests/test_console.py`. Inspect images before committing them.

Keep model retries separate from actions. For a provider change, test rate limits, failures, key redaction and billing gates. For a target change, cover cancellation and stale observations. Preserve upstream notices and document new imports in [the architecture guide](docs/architecture.md).

See [SECURITY.md](SECURITY.md) for private reports.
