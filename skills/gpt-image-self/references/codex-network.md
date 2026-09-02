# Endpoint and Codex network notes

This file applies to the bundled CLI route used by `gpt-image-self`.

This guidance is intentionally isolated from `SKILL.md` because it can vary by environment and may become stale. Prefer the defaults in your environment when in doubt.

## Why am I asked to approve image generation calls?
The CLI contacts the URL in `~/.codex/gpt-image-self.yaml`, so it needs network access to that host. Some Codex setups disable network access by default or require confirmation before networked commands run.

## Endpoint troubleshooting

- Verify that `url` is the API base URL expected by the gateway, commonly ending in `/v1`, not a browser page or the full `/images/generations` route.
- Verify DNS, TLS trust, proxy, firewall, and gateway reachability without displaying the key.
- HTTP `401` or `403` usually proves the host is reachable but authentication or authorization failed.
- HTTP `404` commonly means the base URL or gateway route shape is wrong.
- An error naming the requested model may mean the gateway uses a different image-model identifier; do not switch models without confirming the intended mapping.
- Do not copy credentials into probe commands. Prefer the actual client or a redacted request when debugging.

## Important note about approvals vs network
- `--ask-for-approval never` suppresses approval prompts.
- It does **not** by itself enable network access.
- In `workspace-write`, network access still depends on your Codex configuration (for example `[sandbox_workspace_write] network_access = true`).

## How do I reduce repeated approval prompts?
If you trust the repo and want fewer prompts, use a configuration or profile that both:
- enables network for the sandbox mode you plan to use
- sets an approval policy that matches your risk tolerance

Example `~/.codex/config.toml` pattern:

```toml
approval_policy = "on-request"
sandbox_mode = "workspace-write"

[sandbox_workspace_write]
network_access = true
```

If you want quieter automation after network is enabled, you can choose a stricter approval policy, but do that intentionally and with care.

## Safety note
Enabling network and reducing approvals lowers friction, but increases risk if you run untrusted code or work in an untrusted repository. Only trust the configured endpoint with the configured credential.
