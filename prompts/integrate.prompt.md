---
description: "Land a finished topic: verify it is pushed, review it, confirm CI, and record the integration cut that /release is allowed to deploy"
agent: "jarz"
---

# Integrate

The gate between "a topic chat pushed" and "the release chat may ship it".

A topic is not ready because it reached `main`. It is ready when someone has looked at
it and recorded a **cut**. Without that step, "deploy what's ready" degrades into
"deploy every commit since the last deploy" — which is how one topic's deploy ships
three chats' work, and how a production deploy planned at `4349631` shipped `778bb30`
on 2026-08-27.

Run this from the release chat, or from a topic chat that has finished and wants its
work marked ready. It never deploys.

## Topic
<!-- the Feature: slug to integrate, or `all` for every pending topic -->
{{ TOPIC }}

## Repos
<!-- jarz_pos | jarz_woo | mobile | ai_tooling; blank lets the manifest decide -->
{{ REPOS }}

## Steps
1. Read what is in flight:
   `python .claude/hooks/wip-manifest.py --report`
   It names the live peer sessions, each repo's branch / dirty / unpushed state, the
   current cut per repo, and how many commits sit past that cut.
2. **Refuse to integrate a repo holding unpushed commits or dirty paths that are not
   yours** — a peer session is mid-topic there. Name the session that owns them, stop
   for that repo, and carry on with the others. Never commit or stash a peer's work to
   clear the way.
3. Enumerate the candidates per repo and group them by topic:
   `git -C <repo> log --oneline <cut-sha>..origin/main`
   then `git -C <repo> log --grep "Feature: <slug>" --oneline`. A commit with no
   `Feature:` trailer predates `commit-topic-check.py`; attribute it by hand before
   continuing rather than cutting over it silently.
4. Review the topic's diff — `/review`, or the `code-reviewer` agent for anything
   touching money, GL, settlement, or a DocType schema. Findings get fixed in a topic
   chat and re-pushed; do not fix them here and do not cut over them.
5. Confirm CI is green **for the exact commit you intend to cut at**:
   `gh run list --repo <owner/repo> --limit 5`
   CI classifies the HEAD commit only, so a green run on an earlier commit says nothing
   about the ones after it. A run still in flight occupies the staging app volume — wait
   for it rather than cutting mid-run.
6. Record the cut. This is the only thing that makes a commit deployable:
   `python .claude/hooks/wip-manifest.py --cut <repo-label> <sha> --topics <slug,slug>`
   Repo labels: `jarz_pos`, `jarz_woo`, `mobile`, `ai_tooling`.
7. Report per repo: the cut SHA, the topics it covers, and anything deliberately left
   outside the cut with the reason. Then **stop** — deploying is `/release`, in the
   release chat, pinned with `-Commit <the cut sha>`.
