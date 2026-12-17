# AI development harness

Keep always-loaded project instructions short; place specialized guidance in
on-demand skills only when a recurring need warrants it. The layers are:

1. Existing personal instructions, managed by the user.
2. [Project instructions](../AGENTS.md), including financial-data boundaries.
3. [Core roadmap](core-roadmap.md), the current scope and story sequence.
4. The on-demand [improve-harness skill](../.github/skills/improve-harness/SKILL.md).

These practices are adapted from wearable-vision; personal settings are not
copied or modified. Existing project instructions and skills must be inspected
before adding or changing them. Do not add hosted tools or integrations without
reviewing permissions and financial-data flows.

## Evaluate changes

Choose a representative synthetic task and its acceptance checks before
comparing a harness change. Where feasible, run baseline and candidate in
separate fresh sessions from the same repository state with comparable model,
settings, prompt, and available time. Independently check correctness, missed
requirements, privacy, tests, and rework. Record actual token and cost metrics
only when available; do not infer savings from prompt length. One run is not
proof of a general improvement.

In a new Copilot session, verify that project instructions and the skill are
discovered in the relevant customization views. Their presence on disk alone
does not prove they are loaded.
