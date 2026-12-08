---
{id: GRP-D363707A1F83,name: Engine speed without losing visibility,type: documentation,extra: {created_at: 2026-12-08T15:11:25.038Z}}
---

# Plan

The approach is to measure first, then remove waste in three groups, and only then change transports. Every task must keep output identical and must add a guard test that counts how often work runs, not how long it takes, so the guards do not depend on machine speed.

Milestone one is measurement and a language-neutral set of conformance fixtures, which protect every later change. Milestone two is wire size and memory: send the trace once, send each path once, stream the completion event and keep full evidence reachable on demand. Milestone three is removing repeated work inside the Engine: one loaded IR and one set of indexes per request, a cache of schema and operation projections, and no revalidation when public artifacts are built. Milestone four removes transports that are not needed: an in-process path for Jinja and a stdio path for the Node servers, behind the existing renderer interface, while HTTP stays for remote and third-party servers. Milestone five reruns the baseline, updates the performance notes and lets the starter CLI use the streamed event.

Risks: the projection cache may be unsafe if projection reads session state we did not key on; sharing one IR is unsafe while migration planning edits it in place; clients must accept new frames before the Engine sends them. Contracts are extended in place in `v1alpha1` with additive options, with no migration layers.
