# benchmark - Check classification and actual task outcomes

## Goal and non-goals

Keep a permanent, offline, deterministic contract benchmark and a separate procedure for matched live work. Neither promotes models or changes priorities. This work does not run the earlier E1-E8 program. The editor's pricing estimate is an input to comparison, never proof of completion cost.

## Evidence behind the design

- [Anthropic's review workflow](https://github.com/anthropics/claude-plugins-official/blob/main/plugins/code-review/commands/code-review.md) separates instruction discovery from deeper review. [Uber's skills report](https://www.uber.com/us/en/blog/optimizing-ubers-agent-skills/) separates lookup from correlation. [OpenAI's subagent guidance](https://learn.chatgpt.com/docs/agent-configuration/subagents) distinguishes narrow repeatable work from complex investigation. Test subtasks independently.
- [Google's experiment](https://developers.googleblog.com/cost-per-task-using-cheap-classifiers-to-route-across-gemini-models-and-thinking-levels/) found concrete questions about dependent reasoning more useful than vague difficulty judgments on a small set. [Cloudflare](https://blog.cloudflare.com/auto-router/) separates ambiguity and stakes. [Microsoft Foundry](https://learn.microsoft.com/en-us/azure/foundry/openai/concepts/model-router-how-it-works) and [GitHub Copilot](https://github.blog/changelog/2026-05-20-auto-model-selection-now-routes-based-on-your-task-in-vs-code/) give precedents for capability filtering and task-aware selection. These findings inform the rubric. They do not establish the best local thresholds.
- [Stripe's Minions](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2) and [Shopify's task specialists](https://shopify.engineering/open-model-task-experts) illustrate isolating bounded steps. [OpenAI's routing example](https://github.com/openai/openai-agents-python/blob/main/examples/agent_patterns/routing.py) routes by language, a useful reminder that specialization and difficulty are different. [vLLM Semantic Router](https://github.com/vllm-project/semantic-router) and [RouteLLM](https://github.com/lm-sys/RouteLLM) offer alternatives if future measurements warrant more complexity.
- [Router robustness](https://aclanthology.org/2026.eacl-long.351/) documents topic shortcuts. [LLMRouterBench](https://aclanthology.org/2026.findings-acl.1881/) and the [RouteMatrix preprint](https://arxiv.org/abs/2612.09311) motivate simple baselines and repeating tests when the model pool changes. [Uber's coding benchmark](https://www.uber.com/gh/en/blog/uber-swe-benchmark/) illustrates why billed rates and completed work can rank models differently.

## Implementation notes

Under `scripts/tests/tooling/model_routing/` store de-identified, self-contained prompts, expected observations, category, eligibility, ordering, blockers, independent acceptance criteria and stable IDs in `benchmark.json`. Document usage in `README.md`. Include all three levels within each family. Use paraphrases, held-out cases and pairs whose length or domain would mislead a shortcut.

| Family | Simple | Normal | Hard |
| --- | --- | --- | --- |
| Research | Locate one documented fact | Compare documented options | Resolve contradictory evidence |
| Planning | Extract a checklist | Sequence a known process | Choose architecture under trade-offs |
| Exploration | Locate definitions | Trace a known feature | Reconstruct hidden cross-service behavior |
| Coding | Prescribed rename | Implement a specified feature | Design a novel algorithm |
| Debugging | Find a failed assertion | Fix a reproducible defect | Diagnose a race |
| Review | Formatting | Ordinary behavior | Tenant isolation or consequential correctness |
| Testing | Run a command | Add specified coverage | Design failure-mode coverage |
| Refactoring | Exact transformation | Restructure one module | Redesign interconnected abstractions |
| Documentation | Typo | Explain verified behavior | Reconcile inconsistent contracts |
| Migration | Verified replacement | Adapt a documented API | Preserve compatibility across releases |

Include all four policy dimensions individually, explicit Premium versus merely high stakes, exact pins, conflicting effort, no eligible models, empty categories, repeated IDs and higher-effort retries. Check host rejection, unsupported effort, environmental failure and newly discovered risk separately. Track both the parent's assessment from the natural prompt and the deterministic result given known observations.

Implement `python3 scripts/tests/tooling/model_routing/grade.py --cases FILE --observations FILE`. Read strict JSON with case IDs, source revision, catalog hash, host, model and effort, timestamps, attempts, route, dispatch trace references, grade and usage. Emit JSON per-case discrepancies and aggregates on stdout. Exit 0 for complete passing data, 1 for a proven failure, 2 for malformed or insufficient evidence with diagnostics. Missing prices remain unknown. Never count unobserved workers as verified. `scripts/tests/tooling/test_routing_benchmark.py` must call the grader and CLI with offline fixtures and known positive and negative outcomes.

## Verification

Before any live run freeze the rubric, sample, allowed conditions, attempt budget, graders and what improvement would justify a recommendation. For a minimal pilot take matched representatives of Simple, Normal and Hard from the same family plus an easy coding and difficult documentation contrast. Use Codex Luna as the default parent. Collect actual worker outcomes for the proposed policy, the old automatic policy within today's authorization limits, one fixed eligible model and a role-only rule. Keep the checkout, tools, prompts, acceptance criteria and evidence requirements fixed. Use fresh sessions and record controls or exclusions if an old route would require unauthorized Premium. Use only permitted models. Never spend Copilot credits for general comparisons.

Report classification accuracy, false escalations, insufficient escalation, disallowed attempts, observed configuration mismatches, verified task success, retries, latency, token usage and total cost per accepted task including verification. Grade lookups against file evidence, patches with hidden acceptance and regression checks, reviews by validated findings and false positives, and analysis using independent criteria. Retain failures and unknowns. Any deterministic routing, authorization or order violation fails the corresponding check. A measured unsuccessful worker is a benchmark outcome. A small pilot cannot establish superiority. Report repetitions, variability and inconclusive comparisons rather than optimizing for a favorable result.

For `benchmark` prove that wrong order, wrong worker, unauthorized Premium, missing evidence and incorrect cost calculations are detected. For `final-evidence` attach the selected cases, actual controls, redacted run references, results and limitations for the final revision. Repeat the affected slice when the tested model pool or policy changes.
