---
name: acme-pull-request
description: Pull request rules of Acme - branch name, the QA/HML/PRD targets and the text of every pull request.
# The feature's branch, with {key} (the card). Never main/master. Without it: the configuration (worktree.branch / sdlc.branch).
branch: "feature/{key}"
# One pull request per target branch, all from the feature's branch. Without targets: the configuration (pr.base).
targets:
  - base: qa
    labels: [qa]
  - base: hml
    labels: [hml]
    reviewers: [acme/hml-team]        # org/team = a team reviewer; a plain name = a user
  - base: main
    labels: [prd]
    draft: true                       # true = always a draft; false = ready at once; absent = a draft until the CI is green
    title: "[PRD] {title}"            # {title} = the heading of the text, {key} = the card, {base} = the target branch
---

# Pull request rules of Acme

These rules win over the default template of Jarvis for the text of every pull request of the company. They never win
over the rules of Jarvis: it never merges, approves or turns on auto-merge, and never commits, merges or pushes into
main/master - the merge is always a person's.

## Title

- `[<card key>] <type>: <short description>` - e.g. `[NN-1234] feat: approval of orders above the limit`.
- At most 72 characters.

## Description

Write these sections, in this order, in Portuguese:

1. **Contexto** - the problem, in two or three sentences, for someone who never saw the card.
2. **O que mudou** - one bullet per behaviour change, written for the business.
3. **Como testar** - numbered steps a QA analyst can follow in the QA environment.
4. **Checklist**
   - [ ] Migrations reviewed
   - [ ] Feature flag documented
   - [ ] Monitoring dashboards updated

## What to leave out

- No secrets, tokens, customer data or internal URLs of production.
- No reference to files that only exist on the developer's machine.
