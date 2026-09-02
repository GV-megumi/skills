# Connection configuration

`gpt-image-self` reads the image endpoint URL and credential exclusively from:

```text
~/.codex/gpt-image-self.yaml
```

On this Windows installation the path is:

```text
C:\Users\gv201\.codex\gpt-image-self.yaml
```

## Schema

The document must contain exactly two top-level string fields:

```yaml
url: "https://your-image-endpoint.example/v1"
key: "replace-this-locally"
```

- `url` must be an absolute `http://` or `https://` URL. For most OpenAI-compatible gateways it is the API root ending in `/v1`; use the exact base URL required by that gateway.
- `key` must be non-empty. It is passed as the SDK API key, which normally becomes an `Authorization: Bearer ...` header.
- A trailing slash on `url` is removed before the SDK client is created.
- Blank lines and full-line comments are allowed. Inline comments are allowed after an unquoted value when separated by whitespace.
- Single-quoted, double-quoted, and plain scalar values are accepted.
- Duplicate fields, unknown fields, nested YAML, empty values, and non-HTTP(S) URLs are rejected.

## Security rules

- Edit the file locally; never paste the secret into chat.
- Do not place credentials in `SKILL.md`, command-line arguments, source files, tests, logs, screenshots, or generated artifacts.
- Restrict local file permissions if other users can access the machine.
- The script does not consult environment variables, Codex authentication, provider configuration, or model-cache files for these values.

## Validation

Argument-only validation does not require a populated config:

```powershell
& 'D:\Documents\Codex\.conda-envs\gpt-image-self\python.exe' -s "$env:CODEX_HOME\skills\gpt-image-self\scripts\image_gen.py" generate --prompt "test" --dry-run
```

A live command validates the file before opening the API client. Errors identify the file and invalid field but never reveal the key.
