# 0008 · Client address only from trusted proxies

- **Status:** accepted
- **Date:** 2026-10-21

## Context

Public endpoints (apply, uploads, portal links, captcha) are rate limited per client address. Taking the first `X-Forwarded-For` entry let anyone send a fake address on every request and bypass the limits.

## Decision

- `X-Forwarded-For` is honoured only when the direct peer is inside `KADR_TRUSTED_PROXY_CIDRS` (private ranges by default: the gateway, `kadr-careers` and `kadr-web` pods).
- The chain is read from the right, skipping trusted hops. The first untrusted address is the client.
- `kadr-careers` forwards the whole incoming chain to the API instead of picking an entry itself.

## Consequences

- Rate limits hold against spoofing. Load tests simulate many visitors by sending addresses through a trusted hop, exactly like the gateway.
- Deployments that put a proxy outside private ranges must add its CIDR.
