# Encode Lessons in Structure

Encode recurring fixes in tools, code, metadata or automation when the rule can be checked mechanically.

## Why

Textual instructions ("do not use subagents", "always run fmt") are routinely ignored. They require the reader to notice, remember, and comply. Structural mechanisms - lint rules, frontmatter flags, runtime reads, automation scripts - enforce the rule without cooperation.

## Pattern

When you catch yourself writing the same instruction a second time:

1. Ask: can this be a lint rule, a metadata flag, a runtime check, or a script?
2. If yes, encode it. Delete the instruction.
3. If no (genuinely requires judgment), make the instruction more prominent and add an example of the failure mode.

**Corollary - don't paper over symptoms.** If the fix is structural, ONLY use the structural fix. The instruction IS the symptom - if you're writing "don't do X" in a prompt, ask whether you can make X impossible instead.

## Feedback Loop

- Apply a correction within its stated scope. A one-time exception applies to that task. An explicit standing preference applies to future decisions within its scope. If repeated corrections suggest a default and the distinction matters, ask about the concrete decision it would change.
- When preserving a decision for future use, record the evidence that justified it and the conditions under which it should be reconsidered.

## Anti-Patterns

- **Losing an explicit preference.** A chat acknowledgment alone leaves the next agent without the rule or its scope.
- **Leaving a known failure unchecked.** Documenting a mechanically detectable error still leaves each person responsible for catching it.
- **Fixing without generalizing.** Fixing one instance while leaving the recurring pattern intact.

## Relationship to Other Principles

[Decision boundaries](never-block-on-the-human.md#boundaries) govern which fixes the agent can apply.
