# tap-didomi

Singer tap for the [Didomi API](https://developers.didomi.io/api-and-platform/introduction). Full-table snapshots of `consent_users` (latest consent state per user and regulation, `gdpr` by default), `purposes` and `notices` for one organization. Every stream sends `ACTIVATE_VERSION`, so targets can drop rows Didomi no longer returns. Auth exchanges the private API key + secret for a 1h bearer token via `POST /sessions`.

```bash
cp .env.example .env
uv sync
uv run meltano install
uv run meltano run tap-didomi target-jsonl
```
