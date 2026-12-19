---
trigger: always_on
description: Ban Gemini Carbon and Hydrogen across subagent, swarm, and CLI model choices
---
- Never select Gemini Carbon or Gemini Hydrogen (including `Orchestrator (Carbon)`, `gemini-4-carbon-*`, `gemini-4-hydrogen-*`, and `gemini-pro-orchestrator`) in `invoke_subagent`, `swarm`, CLI commands, or configs.
- Allowed model families: Gemini Neon, Gemini Helium, Claude Opus, Claude Sonnet, and `Orchestrator (Neon)` (with a non-Hydrogen executor).
- In `invoke_subagent`, do not use abstract tiers (`flash`, `flash_lite`, `pro`); pass `inherit` or an explicit allowed model (e.g., `Gemini Helium (High)`, `Gemini Neon (High)`).
