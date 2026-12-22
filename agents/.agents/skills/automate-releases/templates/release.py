#!/usr/bin/env python3
"""Prepare gated releases and publish them with optional assets."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote, urlencode

BRANCH = 'main'  # Branch to release.
GATE_WORKFLOW = 'ci.yml'  # File name of the gating workflow.
FIRST_VERSION = '0.1.0'  # Version when no release tags exist.
NOTES_START = None  # Tag or commit to exclude from first notes, or all history.
VERSION_FILES = []  # (path, regex) pairs, each with one version capture group.

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / 'release-notes.md'
SEMVER = re.compile(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)')
BOT_NAME = 'github-actions[bot]'
BOT_EMAIL = '41898282+github-actions[bot]@users.noreply.github.com'


def main(args):
    """Prepare the next release, or publish one that is prepared."""
    match args:
        case ['prepare']:
            prepare()
        case ['publish', version, *files]:
            publish(version, files)
        case _:
            sys.exit('usage: release.py prepare | release.py publish VERSION [FILE ...]')


def prepare():
    """Release the latest branch head or recover a tagged, unpublished release."""
    check_out_latest_commit()
    if tag := release_tag_at_head():
        recover_missing_release(tag)
        return
    if not ci_passed():
        print(f'The latest {GATE_WORKFLOW} push run for {BRANCH} has not passed. Nothing to release.')
        return
    if not has_unreleased_commits():
        print('No commits since the last release.')
        return
    release_next_version()


def publish(version, files):
    """Replace a leftover draft and publish the release with the given files."""
    validate_version(version)
    assets = release_assets(files)
    delete_draft_release(version)
    create_release(version, assets)


def recover_missing_release(tag):
    """Hand off notes for an existing tag if it has no published release."""
    if release_published(tag):
        print(f'Release {tag} already exists.')
        return
    hand_off_to_publish(tag, recovery_notes(tag))


def release_next_version():
    """Bump, commit, tag and push the next version, then hand off to publishing."""
    version = next_version()
    notes = release_notes(version)
    commit_version_bump(version)
    tag_and_push(version)
    hand_off_to_publish(version, notes)


def ci_passed():
    """Require the newest CI push run on the latest commit to finish successfully."""
    latest_run = newest_ci_run(latest_commit())
    return (latest_run is not None and latest_run.get('status') == 'completed'
            and latest_run.get('conclusion') == 'success')


def has_unreleased_commits():
    """Treat an untagged history or commits after the newest release as unreleased."""
    tags = release_tags()
    return not tags or run('git', 'rev-list', '--count', f'{tags[0]}..HEAD') != '0'


def next_version():
    """Validate the git-cliff bump or the configured first version."""
    version = run('git-cliff', '--bumped-version') if release_tags() else FIRST_VERSION
    return validate_version(version)


def release_notes(version):
    """Render notes since the last release or the configured first-release baseline."""
    if release_tags():
        return run('git-cliff', '--unreleased', '--bump', '--strip', 'all')
    return run('git-cliff', *history_since(NOTES_START), '--tag', version, '--strip', 'all')


def recovery_notes(tag):
    """Render notes after the release before this tag or the first-release baseline."""
    tags = release_tags()
    previous_index = tags.index(tag) + 1
    previous = tags[previous_index] if previous_index < len(tags) else NOTES_START
    return run('git-cliff', *history_since(previous), '--strip', 'all')


# Building blocks


def check_out_latest_commit():
    """Fetch the release branch and tags, then check out the remote branch head."""
    run('git', 'fetch', 'origin', BRANCH, '--tags')
    run('git', 'checkout', '--detach', f'origin/{BRANCH}')


def release_tag_at_head():
    """Return the highest release tag at HEAD, if any."""
    tags = release_tags()
    head_tags = run('git', 'tag', '--points-at', 'HEAD').splitlines()
    return next((tag for tag in tags if tag in head_tags), None)


def release_published(version):
    """Return whether this version has a published release, not a draft."""
    return release_draft_status(version) == 'false'


def release_draft_status(version):
    """Read the release's draft flag, or return None if the release is missing."""
    try:
        return run('gh', 'release', 'view', version, '--json', 'isDraft',
                   '--jq', '.isDraft', log_errors=False)
    except subprocess.CalledProcessError as error:
        stderr = error.stderr or ''
        if 'release not found' in stderr or 'HTTP 404' in stderr:
            return None
        print(stderr, file=sys.stderr, end='')
        raise


def delete_draft_release(version):
    """Delete an existing draft without deleting its tag."""
    if release_draft_status(version) == 'true':
        run('gh', 'release', 'delete', version, '--yes')


def release_assets(files):
    """Resolve and require each supplied asset file before publishing."""
    paths = [ROOT / file for file in files]
    for path in paths:
        if not path.is_file():
            raise SystemExit(f'Release asset is not a file: {path}')
    return paths


def create_release(version, assets):
    """Publish the notes and assets against an existing remote tag."""
    url = run('gh', 'release', 'create', version, *map(str, assets),
              '--verify-tag', '--notes-file', str(NOTES))
    if url:
        print(url)


def commit_version_bump(version):
    """Commit changed version files as the release bot."""
    changed = write_version_files(version)
    if not changed:
        return
    run('git', 'add', '--', *changed)
    env = {**os.environ,
           'GIT_AUTHOR_NAME': BOT_NAME, 'GIT_AUTHOR_EMAIL': BOT_EMAIL,
           'GIT_COMMITTER_NAME': BOT_NAME, 'GIT_COMMITTER_EMAIL': BOT_EMAIL}
    run('git', 'commit', '-m', f'release: {version}', env=env)


def tag_and_push(version):
    """Create the release tag and push HEAD and the tag atomically."""
    run('git', 'tag', version)
    run('git', 'push', '--atomic', 'origin', f'HEAD:{BRANCH}', version)


def hand_off_to_publish(version, notes):
    """Save the notes and write the version for the downstream publishing job."""
    NOTES.write_text(notes + '\n', encoding='utf-8')
    output = f'version={version}'
    if output_path := os.environ.get('GITHUB_OUTPUT'):
        with open(output_path, 'a', encoding='utf-8') as stream:
            stream.write(output + '\n')
    else:
        print(output)
    print(f'Prepared release {version}.')


def validate_version(version):
    """Accept only three bare, ASCII numeric components without leading zeros."""
    if not SEMVER.fullmatch(version):
        raise ValueError(f'Invalid release version: {version!r}')
    return version


def newest_ci_run(sha):
    """Find the highest-ID push run of the gate workflow for this branch and SHA."""
    query = urlencode({'branch': BRANCH, 'event': 'push', 'head_sha': sha,
                       'per_page': 100})
    endpoint = ('repos/{owner}/{repo}/actions/workflows/'
                f'{quote(GATE_WORKFLOW, safe="")}/runs?{query}')
    runs = json.loads(run('gh', 'api', endpoint))['workflow_runs']
    matching = (item for item in runs if item['head_sha'] == sha
                and item['head_branch'] == BRANCH and item['event'] == 'push')
    return max(matching, key=lambda item: item['id'], default=None)


def write_version_files(version):
    """Replace only the captured version bytes, validating all files first."""
    updates = {}
    for path, pattern in VERSION_FILES:
        regex = re.compile(pattern.encode('utf-8'))
        if regex.groups != 1:
            raise ValueError(f'Expected one version capture group for {path}')
        file = ROOT / path
        before = updates.get(file, file.read_bytes())
        matches = list(regex.finditer(before))
        if len(matches) != 1 or matches[0].start(1) < 0:
            raise ValueError(f'Expected one version match in {path}')
        start, end = matches[0].span(1)
        updates[file] = before[:start] + version.encode('ascii') + before[end:]
    changed = []
    for file, after in updates.items():
        if file.read_bytes() != after:
            file.write_bytes(after)
            changed.append(str(file.relative_to(ROOT)))
    return changed


def latest_commit():
    """Read the SHA of the checked-out branch head."""
    return run('git', 'rev-parse', 'HEAD')


def release_tags():
    """List reachable release tags in descending version order."""
    tags = run('git', 'tag', '--merged', 'HEAD', '--sort=-version:refname').splitlines()
    return [tag for tag in tags if SEMVER.fullmatch(tag)]


def history_since(baseline):
    """Return the git-cliff range arguments for an optional baseline."""
    return (f'{baseline}..HEAD',) if baseline else ()


def run(*args, env=None, log_errors=True):
    """Run a command in the repo and return stripped stdout."""
    try:
        return subprocess.run(args, cwd=ROOT, env=env, check=True,
                              capture_output=True, text=True).stdout.strip()
    except subprocess.CalledProcessError as error:
        if log_errors and error.stderr:
            print(error.stderr, file=sys.stderr, end='')
        raise


if __name__ == '__main__':
    main(sys.argv[1:])
