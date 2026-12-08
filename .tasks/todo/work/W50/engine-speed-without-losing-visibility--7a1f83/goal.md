---
{id: GOAL-GRP-D363707A1F83,name: Engine speed without losing visibility goal,type: documentation,extra: {created_at: 2026-12-08T15:11:25.038Z,group: GRP-D363707A1F83}}
---

# Goal

Make the Dryv Engine generate large projects much faster without giving up anything a person or an agent relies on while a generation runs. The measured case is a project with 318 operations, 802 schemas and 5452 planned artifacts. A cold generate takes about 13 to 14 seconds end to end, of which about 8 seconds is Engine work and about 5 seconds is parsing the request and encoding and sending a 195 MB completion event.

Success means three things. First, wall time and peak memory on that project fall clearly, with every change measured before and after. Second, the output is identical: the same artifact contents, the same `/v1/plan` bytes and the same `generation.completed` content. Third, clarity is kept. Live progress events, the per-artifact trace and the `why` and `explain` answers stay available. We only change how they are carried, never whether they exist.

This wave covers the Core tier only. The Rust engine and Rust renderers are recorded in the last task as Later tier work, to be started once contracts are stable.
