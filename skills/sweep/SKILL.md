---
name: sweep
description: Complete a batch of cross-person backlog items or, when every backlog index is empty, clean up older work from the guard advisories, then the stalest context or hypothesis note. Invoke only for "/sweep", "work the backlog", or an explicitly requested backlog or staleness sweep.
---

# Sweep

Read `.toolkit/guidance/research.md` and `.toolkit/guidance/conventions.md` first.

**The backlog comes first.** Take a few related items from `02_Backlog/<Branch>/_<Branch>.md` and `02_Backlog/_Shared.md` (one, when it is large) and work each to completion across every file it touches. Delete each line once done. Never change a person's `research_status` because a cross-person item touched them.

**Then the advisories,** a few at a time from the first class that has any. Each item's fix is in its guard's message and its rule's home:

1. Resolved hypotheses (`validate_topics.py`).
2. Duplicate source notes (`validate_sources.py`).
3. Gravestone notes without a photo (`validate_sources.py`).
4. People without an avatar (`validate_citations.py`).
5. Children items out of shape (`validate_children_storage.py`).
6. A page's publish items (`.toolkit/scripts/cleanup_check.py --publish <slug>`), one page at a time.

**Then the stalest topic note:** the least recently committed `Context/` or `Hypotheses/` note gets one pass to bring it in line with the tree.

One batch, or one topic note, per invocation. `/autopilot` works the same classes unattended.
