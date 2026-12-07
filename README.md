# tap-didomi

Singer tap for the [Didomi API](https://developers.didomi.io/api-and-platform/introduction). Full-table syncs of `consent_users` (latest consent state per user), `purposes` and `notices` for one organization. Auth exchanges the private API key + secret for a 1h bearer token via `POST /sessions`.

```bash
cp .env.example .env
uv sync
uv run meltano install
uv run meltano run tap-didomi target-jsonl
```
