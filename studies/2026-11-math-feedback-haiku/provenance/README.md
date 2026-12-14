# When the registration was made: the evidence

The registration is `REGISTRATION.md` at commit `64abcd7d920bb8f702f42db50a726fd8b899943d`
(SHA-256 `6a9a3ed682b77ad4861ec2c453e2ff044c022b6de6802508d157a058cbd754b0`). It was not lodged
with a registry (OSF or other). Commit times are set by the committer, so they prove nothing on
their own. What dates the registration is GitHub's record of the push.

## GitHub's record of the push (saved 2026-12-14)

Both responses were readable without a GitHub account on 2026-12-14 (checked with an
unauthenticated request).

| File | What it is | The entry for the registration |
|---|---|---|
| `github_events_api_2026-12-14.json` | `GET https://api.github.com/repos/bilgin-kocak/harness-lab/events?per_page=100` | event `28335764507`, `PushEvent`, `created_at` 2026-11-25T07:22:23Z, `ref` `refs/heads/claude/bold-goldberg-ir2hpm`, `head` `64abcd7…`, `before` `30787e2…` (entry 55 of 91) |
| `github_activity_api_branch_2026-12-14.json` | `GET https://api.github.com/repos/bilgin-kocak/harness-lab/activity?ref=refs/heads/claude/bold-goldberg-ir2hpm&per_page=100` | push `51783145684`, `timestamp` 2026-11-25T07:22:22Z, `after` `64abcd7…`, `before` `30787e2…` (entry 64 of 78; the list goes back to the branch's creation) |

GitHub keeps the event list for 90 days at most, so event `28335764507` drops out by about
2027-02-23, sooner if many events follow it. We do not know how long GitHub keeps the activity
log. These saved copies are our own; they are not a third party's record.

**Not yet done:** a third-party snapshot of the two URLs above (for example with the Wayback
Machine at https://web.archive.org/save). The session that prepared this folder could not reach
web.archive.org, so the owner should take the snapshots from a browser, then check that the
archived JSON holds the entries in the table, and add the snapshot URLs here.

GH Archive (https://www.gharchive.org) was checked for the hours 2026-11-25 07:00 and 08:00 UTC
(files `2026-11-25-7.json.gz`, SHA-256 `a0a1b0e2…`, and `2026-11-25-8.json.gz`, `9f456968…`).
Neither has any event of this repository; those files held only 3,638 and 4,115 events.

## Software Heritage (archived 2026-12-14)

Software Heritage archived the repository on request (save request `2759763`, visit
2026-12-14T06:57:03Z, snapshot `swh:1:snp:d5eb2fa0be344897deb6ec9d1caa5327f1bfbcf1`). It holds:

- the registration commit: `swh:1:rev:64abcd7d920bb8f702f42db50a726fd8b899943d`
  (`swh_revision_64abcd7.json`);
- `REGISTRATION.md` as registered: `swh:1:cnt:80bb2cdd23426e0a6434a06f92ced9b03b460794`, whose
  SHA-256 is the one above (`swh_content_REGISTRATION_md.json`).

This keeps the commit and the file reachable for good, whatever happens to the branch. It does not
date them: the visit was made after the study ran.

## Tag

An annotated tag `prereg-math-feedback-haiku` on `64abcd7` was made in the session's clone, but the
session's git access refused to push tags. The owner can create it from a clone of the repository:

```bash
git fetch origin claude/bold-goldberg-ir2hpm
git tag -a prereg-math-feedback-haiku 64abcd7d920bb8f702f42db50a726fd8b899943d -m "Pre-registration of studies/2026-11-math-feedback-haiku (REGISTRATION.md SHA-256 6a9a3ed682b77ad4861ec2c453e2ff044c022b6de6802508d157a058cbd754b0); pushed 2026-11-25T07:22:23Z, GitHub event 28335764507. This tag was made later and dates nothing."
git push origin prereg-math-feedback-haiku
```

A tag made now dates nothing; it only keeps the commit reachable from a name.
