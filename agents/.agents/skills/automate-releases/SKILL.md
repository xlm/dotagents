---
name: automate-releases
description: Set up gated semver releases on GitHub with git-cliff notes and optional build artifacts.
disable-model-invocation: true
---

# Automate releases

Install only these [templates](templates/) in the target repo:

| Template | Goes to |
| --- | --- |
| `cliff.toml` | `cliff.toml` |
| `release.py` | `scripts/release.py` |
| `test_release.py` | `scripts/test_release.py` |
| `release.yml` | `.github/workflows/release.yml` |

## Steps

1. **Decide.** Read the target repo's workflows, version files and history,
   and check the **Repo rules** below. Ask the user one numbered list,
   each item with a recommended answer:
   - Default branch, and the workflow that gates a release. The gate must
     run on push to the default branch.
   - Where the version lives: files bumped in a `release: X.Y.Z` commit, or
     tag only.
   - First version, and the tag or commit release notes start after when
     earlier history is not conventional.
   - Artifacts to build and attach, including which files to exclude.
   - Bump policy. Default: `feat` bumps minor, breaking changes bump minor
     while on 0.x.

   Done when every item has an answer and any conflicting or unconfirmed
   repo settings have been reported.
2. **Install.** Copy the templates to their destinations and adapt them:
   - `release.py`: set `BRANCH`, `GATE_WORKFLOW` (the gate's file name),
     `FIRST_VERSION`, `NOTES_START` and `VERSION_FILES`. Each regex must
     match once and capture only the project's version, not a parent or
     dependency version. Examples: `('pyproject.toml', r'(?m)^version = "([^"]+)"')`
     and `('package.json', r'"version": "([^"]+)"')`. If the build supports a
     development suffix, keep it out of release builds.
   - `release.yml`: set `workflows: [...]` to the gate's `name:`. Set
     `branches` and the tag job's checkout `ref` to the default branch.
     Keep the build and publish refs on the release tag.
   - With artifacts, write `.github/workflows/build.yml` as a reusable
     workflow (`workflow_call` with a `ref` input) that checks out `ref`.
     It selects the output files and gives them their final names, with
     the version where appropriate. Release builds at the tag, after
     `VERSION_FILES` are bumped. Call the workflow from the gate too.
     Upload the selected files at the artifact root via
     `actions/upload-artifact`, with a name like `release-asset-packages`
     and `if-no-files-found: error`. Use include patterns in `path` such
     as `dist/*.whl` or `build/*.tar.gz`, and exclude unwanted files with
     patterns such as `!**/*-sources.*`.
   - Without artifacts, delete the `build` job, remove it from
     `publish.needs`, and delete the release artifact download step and
     the publish command's asset glob. Keep the release notes download.
   - Make the gate run `python3 -m unittest discover -s scripts -p "test_*.py"`.
   - Add a README "Releases" section for maintainers, covering how to cut a
     release, how to recover one, and the repo rules below.

   Done when all four templates are in place, the workflow matches the
   chosen branch, gate and artifact setup, and the invariants below hold.
3. **Verify locally.** Done when all of these pass, with output shown:
   - `actionlint .github/workflows/*.yml`
   - `python3 -m unittest discover -s scripts -p "test_*.py"` from the repo
     root. Install the workflow's git-cliff version so the notes test runs.
   - With a release tag, `git-cliff --bumped-version` prints the expected
     version. Without one, `git-cliff --tag <FIRST_VERSION> --strip all`
     prints the expected first notes. Pass `<NOTES_START>..HEAD` before
     `--tag` only when a baseline is set.
4. **Verify the first release** after the PR merges. Done when the Release
   run has pushed the tag and any version-file commit, and the GitHub
   release has the expected notes and all configured artifacts. Confirm
   that a `release:` commit did not start another release.

## Invariants

**Trigger**
- Release listens for `workflow_run` of the gate on the default branch.
  The tag job runs only after a successful `push` gate run whose head
  commit does not start with `release:`. A push using the default
  `GITHUB_TOKEN` does not trigger CI. Keep the `release:` guard for pushes
  using a PAT or GitHub App token, which can trigger CI again.
- `concurrency` sits on the `tag` job, not the workflow. A group holds one
  pending run, and skipped runs at workflow level take that slot and cancel
  a queued real release.
- Permissions stay at `contents: write` and `actions: read`.

**Script**
- `python3 scripts/release.py prepare` works on the fetched branch head
  and checks for recovery first. Before tagging a new release, it rechecks
  CI for that SHA because the triggering run may be for an older commit.
  On success it writes `release-notes.md` and emits `version=X` to
  `GITHUB_OUTPUT` when set or to stdout otherwise. Use the local checks
  above to preview a release. `prepare` can push.
- Keep the drift test: the release trigger uses the gate's `name:`,
  while `GATE_WORKFLOW` uses its filename.
- Versions come only from `git-cliff --bumped-version` (or `FIRST_VERSION`)
  and must pass the strict semver check. `cliff.toml` skips `release:`
  commits and its `tag_pattern` matches release tags only. For a `v` prefix,
  change `SEMVER`, the tag commands and `tag_pattern` together.
- Notes list breaking changes first, then features, fixes, performance,
  documentation and other changes. Show each breaking commit only once.
  Use the first message line with a bold scope when present.
  Omit `Merge ` subjects and non-breaking `ci`, `build`, `chore`, `test`,
  `refactor` and `style` commits from the notes.
- The bot commits as `github-actions[bot]` and pushes the commit and tag
  with `git push --atomic`, so they land together or not at all.

**Artifacts**
- A tag or release created with `GITHUB_TOKEN` does not trigger other
  workflows, so artifacts are built inside Release, at the new tag.
- The publish job checks out the release tag and downloads the notes to
  the repo root. Keep build artifacts in runner temp so checked-in files
  aren't shipped. `python3 scripts/release.py publish VERSION [FILE ...]`
  uses the prepared tag and notes via `gh` and attaches exactly the files
  passed to it, without renaming. The shell expands globs before calling
  the script. Keep publishing after a successful build when artifacts
  are configured.

**Recovery**
- Use `gh run rerun <release-run-id>` to retry a failed Release or restore
  a missing release. A retry deletes a leftover draft and keeps its tag.
- On a full rerun, `prepare` recovers the same version only while its tag
  is on the default branch head. Once the branch advances past that tag,
  the next eligible push follows the normal version bump instead of
  publishing the old tag.
- A push while publishing can start a second build and publish for the
  same version. One publish can fail even if the release already exists.

**Workflow hygiene**
- Fixed, sentence-case job names. GitHub shows a skipped job's `${{ }}`
  name as raw text, so the version goes in the run summary.
- Every step is named for what it does.
- git-cliff and the runner image are pinned. When installing, update each
  action to its current major version
  (`gh api repos/actions/<name>/releases/latest`), since older ones run on
  deprecated Node versions.

**Repo rules** (check them and report any conflict before installing)
- The bot pushes straight to the default branch, so rulesets requiring PRs
  or signed commits on that branch block it unless the bot can bypass them.
- Ruleset and default workflow permission APIs can return HTTP 403 for
  non-admin tokens. Have an admin confirm the effective settings before
  installing. A 403 alone does not mean releases are blocked.
- Merge PRs with rebase merge so commit types survive and pick the bump.
- Never force-push the default branch. Rewriting a `release:` commit can
  leave its tag off the branch and block releases until fixed by hand.
