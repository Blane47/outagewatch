# ADR 0004: ingress-nginx for the course, Gateway API next

**Status:** accepted · **Date:** 2026-12-20

## Context
The lab manual (Session 9) teaches ingress-nginx with cert-manager. The Kubernetes project
announced the retirement of ingress-nginx in November 2025, with best-effort maintenance
ending in March 2026; the Gateway API is the recommended successor.

## Decision
Use ingress-nginx (chart 4.15.1, pinned in Terraform) because it is what the course
assesses and what the lab steps use. Keep everything controller-specific in two places,
`ingress.yaml` in the chart and `platform.tf`, so a later move to a Gateway API
implementation touches only those files.

## Consequences
- Matches the lab; nothing new to learn mid-course.
- A known limitation we can explain in the viva instead of hiding it.
