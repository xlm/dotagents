"""Release tests. Install alongside release.py in scripts/."""

import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import release


@unittest.skipUnless(shutil.which('git-cliff'), 'git-cliff is not installed')
class NotesTests(unittest.TestCase):
    def test_breaking_changes_appear_first_and_only_once(self):
        expected = [
            '## Unreleased',
            '### Breaking changes',
            '- remove the old parser',
            '- replace the hook',
            '### Fixes',
            '- retain the upload',
        ]
        actual = self.notes_for(
            'fix: retain the upload',
            'refactor!: remove the old parser',
            'feat: replace the hook\n\nBREAKING CHANGE: migrate the old hook',
        )
        self.assertEqual(expected, actual)

    def test_scope_is_bold(self):
        expected = ['## Unreleased', '### Features', '- **api:** add a release endpoint']
        actual = self.notes_for('feat(api): add a release endpoint')
        self.assertEqual(expected, actual)

    def test_merge_subject_is_omitted(self):
        expected = ['## Unreleased', '### Fixes', '- retain the upload']
        actual = self.notes_for('Merge branch main', 'fix: retain the upload')
        self.assertEqual(expected, actual)

    def test_release_commit_is_omitted(self):
        expected = ['## Unreleased', '### Fixes', '- retain the upload']
        actual = self.notes_for('release: 1.1.0', 'fix: retain the upload')
        self.assertEqual(expected, actual)

    def test_non_breaking_internal_types_are_hidden(self):
        expected = ['## Unreleased', '### Fixes', '- retain the upload']
        actual = self.notes_for(
            'ci: internal only', 'build: internal only', 'chore: internal only',
            'test: internal only', 'refactor: internal only', 'style: internal only',
            'fix: retain the upload',
        )
        self.assertEqual(expected, actual)

    def test_body_text_is_omitted(self):
        expected = ['## Unreleased', '### Other changes', '- Polish the release summary']
        actual = self.notes_for('Polish the release summary\n\nStand-alone body text')
        self.assertEqual(expected, actual)

    def test_sections_follow_release_note_order(self):
        expected = [
            '## Unreleased',
            '### Features',
            '- add an endpoint',
            '### Fixes',
            '- retain the upload',
            '### Performance',
            '- cache the version',
            '### Documentation',
            '- document retries',
            '### Other changes',
            '- Polish the release summary',
        ]
        actual = self.notes_for(
            'Polish the release summary', 'docs: document retries', 'perf: cache the version',
            'fix: retain the upload', 'feat: add an endpoint',
        )
        self.assertEqual(expected, actual)

    def notes_for(self, *commits):
        with tempfile.TemporaryDirectory() as work:
            def git(*args):
                subprocess.run(['git', *args], cwd=work, check=True, capture_output=True)

            def commit(message):
                git('-c', 'user.name=Notes Test', '-c', 'user.email=test@example.com',
                    'commit', '-q', '--allow-empty', '-m', message)

            git('init', '-q')
            commit('chore: baseline')
            git('tag', '1.0.0')
            for message in commits:
                commit(message)

            notes = subprocess.run(
                ['git-cliff', '--config', str(release.ROOT / 'cliff.toml'),
                 '--unreleased', '--strip', 'all'],
                cwd=work, check=True, capture_output=True, text=True,
            ).stdout
        return [re.sub(r' \([0-9a-f]{7}\)$', '', line) for line in notes.splitlines() if line]


class PrepareTests(unittest.TestCase):
    def setUp(self):
        self.checkout = self.enterContext(mock.patch.object(release, 'check_out_latest_commit'))
        self.tag_at_head = self.enterContext(mock.patch.object(release, 'release_tag_at_head', return_value=None))
        self.ci_passed = self.enterContext(mock.patch.object(release, 'ci_passed', return_value=True))
        self.has_commits = self.enterContext(mock.patch.object(release, 'has_unreleased_commits', return_value=True))
        self.release_next = self.enterContext(mock.patch.object(release, 'release_next_version'))

    def test_prepare_command_releases_an_eligible_head(self):
        release.main(['prepare'])

        self.checkout.assert_called_once_with()
        self.release_next.assert_called_once_with()

    def test_prepare_recovers_a_tag_at_head_without_checking_ci(self):
        self.tag_at_head.return_value = '0.2.0'
        with mock.patch.object(release, 'recover_missing_release') as recover:
            release.prepare()

        recover.assert_called_once_with('0.2.0')
        self.ci_passed.assert_not_called()

    def test_failed_ci_prevents_a_new_release(self):
        self.ci_passed.return_value = False

        release.prepare()

        self.release_next.assert_not_called()

    def test_no_unreleased_commits_prevents_a_new_release(self):
        self.has_commits.return_value = False

        release.prepare()

        self.release_next.assert_not_called()

    def test_ci_lookup_error_prevents_a_new_release(self):
        self.ci_passed.side_effect = subprocess.CalledProcessError(1, 'gh')

        with self.assertRaises(subprocess.CalledProcessError):
            release.prepare()

        self.release_next.assert_not_called()


class ReleaseStepsTests(unittest.TestCase):
    def test_checkout_fetches_the_branch_and_tags_first(self):
        with mock.patch.object(release, 'run') as git:
            release.check_out_latest_commit()

        expected = [
            mock.call('git', 'fetch', 'origin', release.BRANCH, '--tags'),
            mock.call('git', 'checkout', '--detach', f'origin/{release.BRANCH}'),
        ]
        self.assertEqual(expected, git.call_args_list)

    def test_tag_and_branch_are_pushed_atomically(self):
        with mock.patch.object(release, 'run') as git:
            release.tag_and_push('0.2.0')

        expected = [
            mock.call('git', 'tag', '0.2.0'),
            mock.call('git', 'push', '--atomic', 'origin', f'HEAD:{release.BRANCH}', '0.2.0'),
        ]
        self.assertEqual(expected, git.call_args_list)

    def test_unreleased_commits_are_counted_after_the_latest_tag(self):
        with mock.patch.object(release, 'release_tags', return_value=['0.1.0']), \
                mock.patch.object(release, 'run', return_value='0') as git:
            actual = release.has_unreleased_commits()

        self.assertFalse(actual)
        git.assert_called_once_with('git', 'rev-list', '--count', '0.1.0..HEAD')

    def test_handoff_saves_the_notes(self):
        with tempfile.TemporaryDirectory() as directory:
            notes = Path(directory) / 'notes.md'
            with mock.patch.object(release, 'NOTES', notes), mock.patch.dict(os.environ, clear=True):
                release.hand_off_to_publish('0.2.0', '## Notes')

            self.assertEqual('## Notes\n', notes.read_text())

    def test_handoff_writes_version_to_workflow_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'output'
            with mock.patch.object(release, 'NOTES', Path(directory) / 'notes.md'), \
                    mock.patch.dict(os.environ, {'GITHUB_OUTPUT': str(output)}):
                release.hand_off_to_publish('0.2.0', '## Notes')

            self.assertEqual('version=0.2.0\n', output.read_text())

    def test_handoff_prints_version_without_workflow_output(self):
        with mock.patch.object(release, 'NOTES'), mock.patch.dict(os.environ, clear=True), \
                mock.patch('sys.stdout', new_callable=io.StringIO) as output:
            release.hand_off_to_publish('0.2.0', '## Notes')

        expected = ['version=0.2.0', 'Prepared release 0.2.0.']
        actual = output.getvalue().splitlines()
        self.assertEqual(expected, actual)


class NextReleaseTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(release, 'next_version', return_value='0.2.0'))
        self.notes = self.enterContext(mock.patch.object(release, 'release_notes', return_value='## Notes'))
        self.enterContext(mock.patch.object(release, 'commit_version_bump'))
        self.push = self.enterContext(mock.patch.object(release, 'tag_and_push'))
        self.handoff = self.enterContext(mock.patch.object(release, 'hand_off_to_publish'))

    def test_next_version_and_notes_are_handed_off(self):
        release.release_next_version()

        self.handoff.assert_called_once_with('0.2.0', '## Notes')

    def test_notes_failure_does_not_hand_off_a_version(self):
        self.notes.side_effect = subprocess.CalledProcessError(1, 'git-cliff')

        with self.assertRaises(subprocess.CalledProcessError):
            release.release_next_version()

        self.handoff.assert_not_called()

    def test_push_failure_does_not_hand_off_a_version(self):
        self.push.side_effect = subprocess.CalledProcessError(1, 'git push')

        with self.assertRaises(subprocess.CalledProcessError):
            release.release_next_version()

        self.handoff.assert_not_called()


class NotesRangeTests(unittest.TestCase):
    def test_first_notes_use_all_history_without_a_baseline(self):
        with mock.patch.object(release, 'release_tags', return_value=[]), \
                mock.patch.object(release, 'NOTES_START', None), mock.patch.object(release, 'run') as cliff:
            release.release_notes('0.1.0')

        cliff.assert_called_once_with('git-cliff', '--tag', '0.1.0', '--strip', 'all')

    def test_first_notes_start_after_the_configured_baseline(self):
        with mock.patch.object(release, 'release_tags', return_value=[]), \
                mock.patch.object(release, 'NOTES_START', 'original'), mock.patch.object(release, 'run') as cliff:
            release.release_notes('0.1.0')

        cliff.assert_called_once_with('git-cliff', 'original..HEAD', '--tag', '0.1.0', '--strip', 'all')

    def test_later_notes_use_unreleased_commits_and_the_bump(self):
        with mock.patch.object(release, 'release_tags', return_value=['0.1.0']), \
                mock.patch.object(release, 'run') as cliff:
            release.release_notes('0.2.0')

        cliff.assert_called_once_with('git-cliff', '--unreleased', '--bump', '--strip', 'all')

    def test_recovery_notes_start_after_the_previous_release(self):
        with mock.patch.object(release, 'release_tags', return_value=['0.2.0', '0.1.0']), \
                mock.patch.object(release, 'run') as cliff:
            release.recovery_notes('0.2.0')

        cliff.assert_called_once_with('git-cliff', '0.1.0..HEAD', '--strip', 'all')

    def test_first_release_recovery_uses_all_history_without_a_baseline(self):
        with mock.patch.object(release, 'release_tags', return_value=['0.1.0']), \
                mock.patch.object(release, 'NOTES_START', None), mock.patch.object(release, 'run') as cliff:
            release.recovery_notes('0.1.0')

        cliff.assert_called_once_with('git-cliff', '--strip', 'all')

    def test_first_release_recovery_starts_after_the_baseline(self):
        with mock.patch.object(release, 'release_tags', return_value=['0.1.0']), \
                mock.patch.object(release, 'NOTES_START', 'original'), mock.patch.object(release, 'run') as cliff:
            release.recovery_notes('0.1.0')

        cliff.assert_called_once_with('git-cliff', 'original..HEAD', '--strip', 'all')

    def test_recovery_hands_off_notes_without_changing_the_tag(self):
        with mock.patch.object(release, 'release_published', return_value=False), \
                mock.patch.object(release, 'recovery_notes', return_value='## Recovered'), \
                mock.patch.object(release, 'hand_off_to_publish') as handoff, \
                mock.patch.object(release, 'run') as command:
            release.recover_missing_release('0.2.0')

        handoff.assert_called_once_with('0.2.0', '## Recovered')
        command.assert_not_called()

    def test_existing_release_does_not_render_recovery_notes(self):
        with mock.patch.object(release, 'release_published', return_value=True), \
                mock.patch.object(release, 'recovery_notes') as notes, \
                mock.patch.object(release, 'hand_off_to_publish') as handoff:
            release.recover_missing_release('0.2.0')

        notes.assert_not_called()
        handoff.assert_not_called()


class VersionTests(unittest.TestCase):
    @mock.patch.object(release, 'release_tags', return_value=[])
    def test_untagged_release_uses_the_configured_version(self, tags):
        with mock.patch.object(release, 'FIRST_VERSION', '0.1.0'):
            actual = release.next_version()

        self.assertEqual('0.1.0', actual)

    @mock.patch.object(release, 'release_tags', return_value=[])
    def test_invalid_first_version_is_rejected(self, tags):
        with mock.patch.object(release, 'FIRST_VERSION', 'v1.0.0'), self.assertRaises(ValueError):
            release.next_version()

    def test_non_release_tags_are_ignored(self):
        with mock.patch.object(release, 'run', return_value='v9.0.0\n0.1.0\noriginal'):
            actual = release.release_tags()

        self.assertEqual(['0.1.0'], actual)

    def test_tagged_release_uses_the_git_cliff_bump(self):
        with mock.patch.object(release, 'release_tags', return_value=['0.1.0']), \
                mock.patch.object(release, 'run', return_value='0.2.0') as cliff:
            actual = release.next_version()

        self.assertEqual('0.2.0', actual)
        cliff.assert_called_once_with('git-cliff', '--bumped-version')

    def test_invalid_bump_stops_before_editing_version_files(self):
        with mock.patch.object(release, 'release_tags', return_value=['0.1.0']), \
                mock.patch.object(release, 'run', return_value='v1.0.0'), \
                mock.patch.object(release, 'write_version_files') as write:
            with self.assertRaises(ValueError):
                release.release_next_version()

        write.assert_not_called()

    def test_accepts_bare_versions(self):
        for version in ('0.0.0', '1.2.3', '12.34.56'):
            self.assertEqual(version, release.validate_version(version))

    def test_rejects_versions_outside_the_release_format(self):
        for version in ('', 'v1.0.0', '01.0.0', '1.00.0', '1.0.00', '1.0', '1.0.0\n',
                        '１.0.0', '-1.0.0', '1.0.0-beta', '1.0.0+build', ' 1.0.0',
                        '1x0x0', '"1.0.0"'):
            with self.assertRaises(ValueError, msg=repr(version)):
                release.validate_version(version)


class VersionFileTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.root / 'version.txt'
        self.enterContext(mock.patch.object(release, 'ROOT', self.root))
        self.enterContext(mock.patch.object(release, 'VERSION_FILES', [('version.txt', r'version=([^\r\n]*)')]))

    def test_changes_only_the_captured_version_bytes(self):
        self.file.write_bytes(b'prefix\r\nversion=0.1.0\r\n\xffsuffix\n')

        changed_files = release.write_version_files('0.2.0')

        self.assertEqual(['version.txt'], changed_files)
        self.assertEqual(b'prefix\r\nversion=0.2.0\r\n\xffsuffix\n', self.file.read_bytes())

    def test_unchanged_version_files_are_not_committed(self):
        self.file.write_text('version=0.2.0')
        with mock.patch.object(release, 'run') as git:
            release.commit_version_bump('0.2.0')

        git.assert_not_called()

    def test_tag_only_release_does_not_commit(self):
        with mock.patch.object(release, 'VERSION_FILES', []), mock.patch.object(release, 'run') as git:
            release.commit_version_bump('0.2.0')

        git.assert_not_called()

    def test_rejects_a_file_without_a_version_match(self):
        original = 'none'
        self.file.write_text(original)

        with self.assertRaises(ValueError):
            release.write_version_files('1.0.0')

        self.assertEqual(original, self.file.read_text())

    def test_rejects_a_file_with_two_version_matches(self):
        original = 'version=1\nversion=2'
        self.file.write_text(original)

        with self.assertRaises(ValueError):
            release.write_version_files('1.0.0')

        self.assertEqual(original, self.file.read_text())

    def test_rejects_a_pattern_without_a_capture_group(self):
        original = 'version='
        self.file.write_text(original)

        with mock.patch.object(release, 'VERSION_FILES', [('version.txt', r'version=.*')]), \
                self.assertRaises(ValueError):
            release.write_version_files('1.0.0')

        self.assertEqual(original, self.file.read_text())

    def test_rejects_a_pattern_with_two_capture_groups(self):
        original = 'version='
        self.file.write_text(original)

        with mock.patch.object(release, 'VERSION_FILES', [('version.txt', r'(version)=(.*)')]), \
                self.assertRaises(ValueError):
            release.write_version_files('1.0.0')

        self.assertEqual(original, self.file.read_text())

    def test_rejects_a_pattern_with_an_unmatched_capture_group(self):
        original = 'version='
        self.file.write_text(original)

        with mock.patch.object(release, 'VERSION_FILES', [('version.txt', r'version=(1)?')]), \
                self.assertRaises(ValueError):
            release.write_version_files('1.0.0')

        self.assertEqual(original, self.file.read_text())

    def test_validates_all_files_before_changing_any(self):
        original = 'version=0.1.0'
        self.file.write_text(original)
        (self.root / 'other.txt').write_text('missing')
        files = [('version.txt', r'version=(.*)'), ('other.txt', r'version=(.*)')]

        with mock.patch.object(release, 'VERSION_FILES', files), self.assertRaises(ValueError):
            release.write_version_files('0.2.0')

        self.assertEqual(original, self.file.read_text())

    def test_only_the_release_commit_uses_the_bot_identity(self):
        self.file.write_text('version=0.1.0')
        with mock.patch.object(release, 'run') as git:
            release.commit_version_bump('0.2.0')

        stage, commit = git.call_args_list
        self.assertEqual(mock.call('git', 'add', '--', 'version.txt'), stage)
        self.assertEqual(('git', 'commit', '-m', 'release: 0.2.0'), commit.args)
        env = commit.kwargs['env']
        for role in ('AUTHOR', 'COMMITTER'):
            self.assertEqual(release.BOT_NAME, env[f'GIT_{role}_NAME'])
            self.assertEqual(release.BOT_EMAIL, env[f'GIT_{role}_EMAIL'])


class GateTests(unittest.TestCase):
    def test_completed_success_passes_the_gate(self):
        actual = self.gate_result({'status': 'completed', 'conclusion': 'success'})
        self.assertTrue(actual)

    def test_completed_failure_does_not_pass_the_gate(self):
        actual = self.gate_result({'status': 'completed', 'conclusion': 'failure'})
        self.assertFalse(actual)

    def test_in_progress_run_does_not_pass_the_gate(self):
        actual = self.gate_result({'status': 'in_progress', 'conclusion': 'success'})
        self.assertFalse(actual)

    def test_missing_run_does_not_pass_the_gate(self):
        actual = self.gate_result(None)
        self.assertFalse(actual)

    def test_newest_ci_run_can_be_last_in_the_response(self):
        older = self.push_run(1, conclusion='success')
        newer = self.push_run(2, conclusion='failure')
        actual = self.newest_run(older, newer)
        self.assertEqual(newer, actual)

    def test_newest_ci_run_can_be_first_in_the_response(self):
        older = self.push_run(1, conclusion='success')
        newer = self.push_run(2, conclusion='failure')
        actual = self.newest_run(newer, older)
        self.assertEqual(newer, actual)

    def test_newest_ci_run_ignores_runs_for_other_commits(self):
        expected = self.push_run(1)
        actual = self.newest_run(expected, self.push_run(2, head_sha='def'))
        self.assertEqual(expected, actual)

    def test_newest_ci_run_ignores_runs_on_other_branches(self):
        expected = self.push_run(1)
        actual = self.newest_run(expected, self.push_run(2, head_branch='other'))
        self.assertEqual(expected, actual)

    def test_newest_ci_run_ignores_non_push_events(self):
        expected = self.push_run(1)
        actual = self.newest_run(expected, self.push_run(2, event='pull_request'))
        self.assertEqual(expected, actual)

    def test_gate_queries_push_runs_for_the_requested_commit(self):
        with mock.patch.object(release, 'run', return_value='{"workflow_runs": []}') as gh:
            release.newest_ci_run('abc')

        endpoint = urlsplit(gh.call_args.args[2])
        expected_path = f'repos/{{owner}}/{{repo}}/actions/workflows/{release.GATE_WORKFLOW}/runs'
        expected_query = {'branch': [release.BRANCH], 'event': ['push'], 'head_sha': ['abc'], 'per_page': ['100']}
        self.assertEqual(expected_path, endpoint.path)
        self.assertEqual(expected_query, parse_qs(endpoint.query))

    def test_workflow_gate_name_does_not_drift(self):
        workflows = Path(__file__).resolve().parent.parent / '.github/workflows'
        trigger = re.search(r'^\s+workflows:\s*\[([^\]]+)\]',
                            (workflows / 'release.yml').read_text(), re.M)
        name = re.search(r'^name:\s*(.+)$',
                         (workflows / release.GATE_WORKFLOW).read_text(), re.M)
        self.assertIsNotNone(trigger)
        self.assertIsNotNone(name)
        expected = name[1].strip().strip('\'"')
        actual = trigger[1].strip().strip('\'"')
        self.assertEqual(expected, actual)

    def gate_result(self, run):
        with mock.patch.object(release, 'latest_commit', return_value='abc'), \
                mock.patch.object(release, 'newest_ci_run', return_value=run):
            return release.ci_passed()

    def push_run(self, run_id, **overrides):
        run = dict(id=run_id, head_sha='abc', head_branch=release.BRANCH, event='push')
        return {**run, **overrides}

    def newest_run(self, *runs):
        with mock.patch.object(release, 'run', return_value=json.dumps({'workflow_runs': runs})):
            return release.newest_ci_run('abc')


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.notes = self.root / 'release-notes.md'
        self.enterContext(mock.patch.object(release, 'ROOT', self.root))
        self.enterContext(mock.patch.object(release, 'NOTES', self.notes))

    def test_publish_attaches_only_the_explicit_files_without_renaming(self):
        jar = self.root / 'app 0.2.0.jar'
        checksum = self.root / 'app.sha256'
        jar.touch()
        checksum.touch()
        (self.root / 'not-selected.jar').touch()

        with mock.patch.object(release, 'release_draft_status', return_value=None), \
                mock.patch.object(release, 'run', return_value='') as gh:
            release.main(['publish', '0.2.0', jar.name, str(checksum)])

        gh.assert_called_once_with('gh', 'release', 'create', '0.2.0', str(jar), str(checksum),
                                   '--verify-tag', '--notes-file', str(self.notes))
        self.assertTrue(jar.is_file())

    def test_publish_accepts_one_jar(self):
        jar = self.root / 'app.jar'
        jar.touch()
        with mock.patch.object(release, 'release_draft_status', return_value=None), \
                mock.patch.object(release, 'create_release') as create:
            release.main(['publish', '0.2.0', str(jar)])

        create.assert_called_once_with('0.2.0', [jar])

    def test_publish_creates_a_release_without_assets(self):
        with mock.patch.object(release, 'release_draft_status', return_value=None), \
                mock.patch.object(release, 'run', return_value='') as gh:
            release.main(['publish', '0.2.0'])

        gh.assert_called_once_with('gh', 'release', 'create', '0.2.0',
                                   '--verify-tag', '--notes-file', str(self.notes))

    def test_publish_rejects_a_missing_asset(self):
        expected = f'Release asset is not a file: {self.root / "missing.jar"}'
        actual = self.rejected_asset('missing.jar')
        self.assertEqual(expected, actual)

    def test_publish_rejects_a_directory_as_an_asset(self):
        dist = self.root / 'dist'
        dist.mkdir()

        expected = f'Release asset is not a file: {dist}'
        actual = self.rejected_asset(str(dist))
        self.assertEqual(expected, actual)

    def test_publish_rejects_an_unexpanded_glob(self):
        dist = self.root / 'dist'
        dist.mkdir()
        (dist / 'app.jar').touch()

        expected = f'Release asset is not a file: {dist / "*"}'
        actual = self.rejected_asset(str(dist / '*'))
        self.assertEqual(expected, actual)

    def test_publish_deletes_a_leftover_draft_before_creating_the_release(self):
        with mock.patch.object(release, 'release_draft_status', return_value='true'), \
                mock.patch.object(release, 'run', return_value='') as gh:
            release.publish('0.2.0', [])

        delete, create = gh.call_args_list
        self.assertEqual(mock.call('gh', 'release', 'delete', '0.2.0', '--yes'), delete)
        self.assertEqual(('gh', 'release', 'create', '0.2.0'), create.args[:4])

    def test_publish_does_not_delete_an_already_published_release(self):
        error = subprocess.CalledProcessError(1, 'gh', stderr='release already exists')
        with mock.patch.object(release, 'release_draft_status', return_value='false'), \
                mock.patch.object(release, 'run', side_effect=error) as gh:
            with self.assertRaises(subprocess.CalledProcessError):
                release.publish('0.2.0', [])

        gh.assert_called_once_with('gh', 'release', 'create', '0.2.0',
                                   '--verify-tag', '--notes-file', str(self.notes))

    def test_publish_stops_when_the_release_lookup_fails(self):
        error = subprocess.CalledProcessError(1, 'gh', stderr='HTTP 403\n')
        with mock.patch.object(release, 'run', side_effect=error) as gh, \
                mock.patch('sys.stderr', new_callable=io.StringIO) as stderr:
            with self.assertRaises(subprocess.CalledProcessError) as raised:
                release.publish('0.2.0', [])

        self.assertIs(error, raised.exception)
        self.assertEqual('HTTP 403\n', stderr.getvalue())
        gh.assert_called_once_with('gh', 'release', 'view', '0.2.0', '--json', 'isDraft',
                                   '--jq', '.isDraft', log_errors=False)

    def test_release_lookup_recognizes_a_published_release(self):
        with mock.patch.object(release, 'run', return_value='false'):
            actual = release.release_published('0.2.0')

        self.assertTrue(actual)

    def test_release_lookup_does_not_count_a_draft_as_published(self):
        with mock.patch.object(release, 'run', return_value='true'):
            actual = release.release_published('0.2.0')

        self.assertFalse(actual)

    def test_publish_creates_a_release_after_a_not_found_message(self):
        expected = ['view', 'create']
        actual = self.publish_commands_after_lookup_error('release not found')
        self.assertEqual(expected, actual)

    def test_publish_creates_a_release_after_an_http_404(self):
        expected = ['view', 'create']
        actual = self.publish_commands_after_lookup_error('HTTP 404')
        self.assertEqual(expected, actual)

    def test_release_lookup_propagates_other_errors(self):
        error = subprocess.CalledProcessError(1, 'gh', stderr='network failure')
        with mock.patch.object(release, 'run', side_effect=error), \
                mock.patch('sys.stderr', new_callable=io.StringIO), self.assertRaises(subprocess.CalledProcessError):
            release.release_published('0.2.0')

    def rejected_asset(self, file):
        with mock.patch.object(release, 'run') as gh, self.assertRaises(SystemExit) as error:
            release.main(['publish', '0.2.0', file])

        gh.assert_not_called()
        return error.exception.code

    def publish_commands_after_lookup_error(self, stderr):
        error = subprocess.CalledProcessError(1, 'gh', stderr=stderr)
        with mock.patch.object(release, 'run', side_effect=[error, '']) as gh:
            release.publish('0.2.0', [])

        return [call.args[2] for call in gh.call_args_list]


class CommandTests(unittest.TestCase):
    usage = 'usage: release.py prepare | release.py publish VERSION [FILE ...]'

    def test_missing_command_exits_with_usage(self):
        self.assertEqual(self.usage, self.usage_for([]))

    def test_unknown_command_exits_with_usage(self):
        self.assertEqual(self.usage, self.usage_for(['unknown']))

    def test_prepare_with_extra_arguments_exits_with_usage(self):
        self.assertEqual(self.usage, self.usage_for(['prepare', 'extra']))

    def test_publish_without_a_version_exits_with_usage(self):
        self.assertEqual(self.usage, self.usage_for(['publish']))

    def test_run_returns_trimmed_stdout_and_inherits_the_environment(self):
        with mock.patch.object(release.subprocess, 'run') as command:
            command.return_value.stdout = ' value\n'

            actual = release.run('git', 'status')

        self.assertEqual('value', actual)
        self.assertIsNone(command.call_args.kwargs['env'])

    def test_failed_command_prints_stderr(self):
        expected = 'remote: push rejected\n'
        actual = self.stderr_from_failed_command(expected)
        self.assertEqual(expected, actual)

    def test_failed_command_with_empty_stderr_prints_nothing(self):
        actual = self.stderr_from_failed_command('')
        self.assertEqual('', actual)

    def test_failed_command_with_no_stderr_prints_nothing(self):
        actual = self.stderr_from_failed_command(None)
        self.assertEqual('', actual)

    def usage_for(self, args):
        with self.assertRaises(SystemExit) as error:
            release.main(args)
        return error.exception.code

    def stderr_from_failed_command(self, stderr):
        error = subprocess.CalledProcessError(1, 'git', stderr=stderr)
        with mock.patch.object(release.subprocess, 'run', side_effect=error), \
                mock.patch('sys.stderr', new_callable=io.StringIO) as output:
            with self.assertRaises(subprocess.CalledProcessError) as raised:
                release.run('git', 'push')

        self.assertIs(error, raised.exception)
        return output.getvalue()


if __name__ == '__main__':
    unittest.main()
