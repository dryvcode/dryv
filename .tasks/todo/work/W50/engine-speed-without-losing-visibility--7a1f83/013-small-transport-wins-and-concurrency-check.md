---
{id: TSK-FF0E34C8CB04,name: Small transport wins and concurrency check,type: task,status: completed,priority: medium,created_at: 2026-12-08T15:11:30.942Z,updated_at: 2026-12-08T16:53:56.423Z,order: 13312,extra: {status_history: [{from: planned,to: completed,at: 2026-12-08T16:53:56.423Z}]}}
---

# Small transport wins and concurrency check

## Goal

Collect the small speed gains that are cheap to take once the larger changes are in, and settle whether the render concurrency limit matters.

## Context

The performance notes list two small items. aiohttp compresses WebSocket frames, about 1.5 percent of main-thread time, which gives little when the CLI and the Engine are on the same host. The render concurrency limit is 64; with the Engine as the bottleneck it probably does not matter, but it should be measured again once projection is cheaper or moves to processes. Both are measured separately and kept only if they help and output stays identical. Remote clients must keep working, so compression is only turned off for loopback connections.

## Acceptance checklist

- [x] Turn off WebSocket compression for loopback connections only and measure it.
- [x] Measure render time at several concurrency limits on the large project.
- [x] Keep each change only if it gives a clear gain with identical output.
- [x] Record the numbers in the performance notes, including changes that were dropped.

## Comments

### 2026-12-08T16:48:03.215Z · Alidantech

Measured on SokoBeauty, two dry-runs per setting, Engine total in seconds (cold, warm): WebSocket compression on 14.7 and 11.1; compression off on loopback 14.8 and 19.0; render concurrency 16: 23.1 and 12.6; concurrency 256: 18.4 and 13.3; default 64 as in the baseline 10 to 14. Run-to-run noise is larger than any effect, so none of the three changes shows a clear gain. Both changes were reverted and nothing was kept (no env knobs left in the code).
