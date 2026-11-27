# Skill tiers

Every skill declares a `tier` in its `spec.md`. The linter checks the value
(SK011) and the evidence each tier needs (SK012).

| Tier | Meaning | Lint rule |
|---|---|---|
| `domain` | Any area can start here. One reviewer is enough. | SK011: value must be a known tier |
| `core` | Widely used. Tested and maintained on purpose. | SK012: needs `docs/evals/<skill>.md` |
| `always-on` | Broadly useful, loaded for every session. | SK012, plus SK011: `description` of 300 characters or fewer |

The tiers follow the Uber article on Agent Skills ("Organizing the Madness").
The article describes them as governance levels. It gives no loading rules and
no numeric promotion thresholds.

## Why the 300-character limit

The article says a skill's name and description are always loaded, at about
100 tokens. An always-on skill pays that cost in every session, so its
description must stay short. 300 characters is this repository's assumption for
about that budget. It is a constant (`ALWAYS_ON_MAX_DESCRIPTION` in
`src/skillctl/rules/sk011_tier.py`), not a number from the article.

## Promotion checklist

Move a skill up only when all of these hold:

1. **Eval record.** `docs/evals/<skill>.md` lists model, Claude Code version,
   runs, scores with and without the plugin, delta, noise, cost and decision.
2. **Positive delta.** The skill beats "no plugin" on cases that matter, and
   stays quiet on unrelated requests.
3. **Papercuts handled.** Recorded failures for the skill are grouped, and each
   group is either fixed (with an eval case that fails before and passes after)
   or written down as accepted.
4. **Ablation.** Parts that do not move the score are removed (see
   `skillctl ablate`). Short skills cost less in every session.
5. **For `always-on`:** the description is within the limit and it triggers on
   the right situations and not on others.

The `platform` plugin's `log-papercut` is the candidate for `always-on`, as in
the article. It moves up once its eval record exists.
