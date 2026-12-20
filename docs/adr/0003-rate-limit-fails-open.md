# ADR 0003: The per-device limit fails open; the edge limit backs it up

**Status:** accepted · **Date:** 2026-12-20

## Context
F5 limits each device to 5 reports an hour. The counter lives in Redis. If Redis is down,
the API can either refuse every report (fail closed) or skip the check (fail open).

## Decision
**Fail open**, log it, and rely on two other layers: the ingress limit per client IP
(`limit-rpm`) and the admin "hide" endpoint (F6). The device id is a random value the
browser keeps; the server stores only a salted SHA-256 of it, so reports cannot be traced
back to a person.

## Consequences
- A Redis outage does not become a reporting outage, which is the failure that matters
  most for this app (people report *during* outages, often on bad connections).
- A determined spammer can clear their device id; the IP limit and moderation catch that.
- The ingress returns `429` (configured in Terraform), not nginx's default `503`, so
  throttled requests do not count against the availability SLO.
