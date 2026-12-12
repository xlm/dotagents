# dotagents

_dot agents, not [no ~asians~ agents](https://www.youtube.com/watch?v=0YM9Ereg2Zo)_

Version-controlled home for general agent rules and skills.

This repo can be used in six ways:

1. Devin plugin
2. Claude Code plugin
3. Codex plugin
4. Copilot CLI plugin
5. Cursor plugin
6. Stow package

| | Devin plugin | Claude Code plugin | Codex plugin | Copilot CLI plugin | Cursor plugin | Stow package |
|---|---|---|---|---|---|---|
| What it gives | A global, always-on `AGENTS.md` for Devin, plus namespaced skills | A global, always-on `AGENTS.md` for Claude Code, plus namespaced skills | A global `AGENTS.md` for Codex via a hook you trust once, plus namespaced skills | A global, always-on `AGENTS.md` for Copilot CLI, plus skills | A global `AGENTS.md` for Cursor outside Cloud Agents, plus skills | Only skills, symlinked into `~/.agents/skills` for any `.agents`-aware tool |
| How skills appear | `/xlm:<skill>` (e.g. `/xlm:code-review`) | `/xlm:<skill>` (e.g. `/xlm:code-review`) | `xlm:<skill>` (e.g. `xlm:code-review`) in the skill picker | `/<skill>` (e.g. `/code-review`) | `/<skill>` (e.g. `/code-review`) in Cursor CLI. The IDE is unchecked | `/<skill>` (e.g. `/code-review`) |
| `AGENTS.md` | Included: the repo root `AGENTS.md` is loaded by Devin | Included: its own `SessionStart` hook injects the repo root `AGENTS.md` | Included: its own `SessionStart` hook injects it once trusted via `/hooks` | Included: its own `sessionStart` hook wraps the repo root `AGENTS.md` in JSON | Included outside Cloud Agents: its own `sessionStart` hook wraps the repo root `AGENTS.md` in JSON | Not included: there is no universal global `AGENTS.md` path. Devin uses `~/.config/devin/AGENTS.md`, Claude `~/.claude/CLAUDE.md`, Cursor `~/.cursor/rules/*.mdc`, and so on. Stow only handles skills. |
| Install (CLI) | `devin plugins install --local .` | `claude plugin marketplace add ./` then `claude plugin install xlm@dotagents` | `codex plugin marketplace add ./` then `codex plugin add xlm@dotagents` | `copilot plugin marketplace add ./` then `copilot plugin install xlm@dotagents` | `agent --plugin-dir .` for one session | `stow -t ~ -S agents` |
| Install (Cloud) | `devin plugins install <owner>/dotagents` plus an account/enterprise/org/repo manifest. See details below | Not covered here | Not covered here | Not covered here | Not covered here | Not available - Stow is a local symlink |

If your tool has a plugin here, the plugin is the simplest path: one install, global rules, and skills. If you want unnamespaced skills or use another `.agents`-aware tool, use Stow. Do not combine a plugin and Stow in the same tool. Devin, Claude Code and Codex show each skill twice (`/code-review` and `/xlm:code-review`). Copilot CLI hides the plugin copy behind the Stow one, and Cursor's docs suggest it lists both without a prefix.

Inside this repo, Claude Code, Codex and Copilot CLI also load `AGENTS.md` as project instructions, so the rules appear twice here and nowhere else. Cursor's docs say it does the same.

## Devin plugin

### Local only

From the repo root:
```bash
# Install via local clone
devin plugins install --local .

# Or install via git repo
devin plugins install xlm/dotagents

# Verify
devin plugins list
# Should list xlm

# Remove
devin plugins remove xlm
```

Installing makes the repo's root `AGENTS.md` an always-on rule in every Devin session and exposes the skills in `agents/.agents/skills` under the `xlm:` namespace, e.g. `/xlm:code-review`.

Local plugins are linked directly to the source folder, so edits to `AGENTS.md` or skill files take effect on the next Devin session - no reinstall or `devin plugins update` needed.

### Cloud

Install plugin via the Devin web app and set appropriate scopes. It is recommended to use the GitHub repo. This will propagate to Devin CLI too.

A Devin cloud session with the plugin installed from the GitHub repo was seen to load the root `AGENTS.md` as an always-on rule and offer the plugin skills.

See https://docs.devin.ai/product-guides/plugins

## Claude Code plugin

Tested with Claude Code 2.1.330. The manifest is `.claude-plugin/plugin.json`. `.claude-plugin/marketplace.json` makes the repo a one-plugin marketplace named `dotagents`, which is how Claude Code installs plugins.

From the repo root:
```bash
# Install via local clone
claude plugin marketplace add ./
claude plugin install xlm@dotagents

# Or install via git repo
claude plugin marketplace add xlm/dotagents
claude plugin install xlm@dotagents

# Verify
claude plugin list
# Should list xlm@dotagents

# Remove
claude plugin uninstall xlm@dotagents
claude plugin marketplace remove dotagents
```

Inside a session, `/plugin` offers the same actions.

Installing injects the repo's root `AGENTS.md` into every Claude Code session through a `SessionStart` hook (it runs again after `/clear` and compaction), and exposes the skills in `agents/.agents/skills` under the `xlm:` namespace, e.g. `/xlm:code-review`. The namespace also keeps this repo's `code-review` apart from Claude Code's built-in `/code-review`.

A plugin installed from a local clone is read from that folder. Skill edits take effect on the next session or after `/reload-plugins`. `AGENTS.md` edits take effect on the next session, or after `/clear` or compaction, because `/reload-plugins` does not rerun the `SessionStart` hook. To try the plugin without installing it, run `claude --plugin-dir .`.

The hook is `.claude-plugin/hooks.json`, named in the manifest's `hooks` field. It prints `AGENTS.md` from `${CLAUDE_PLUGIN_ROOT}` as plain text. The repo has no `hooks/hooks.json`, because Claude Code would load that file in addition to the manifest's hook.

The manifest sets `"agents": []`. Without it Claude Code treats the stow package's `agents/` folder as its default subagent folder and registers every rule and skill doc as a subagent.

## Codex plugin

Tested with Codex CLI 0.171.0. The manifest is `.codex-plugin/plugin.json`, and `.agents/plugins/marketplace.json` is the native Codex marketplace named `dotagents`. Codex prefers these over the Claude manifest and marketplace when both exist. Unlike Claude, Codex keeps the marketplace outside its manifest folder. See [Repo layout](#repo-layout).

From the repo root:
```bash
# Install via local clone
codex plugin marketplace add ./
codex plugin add xlm@dotagents

# Or install via git repo
codex plugin marketplace add xlm/dotagents
codex plugin add xlm@dotagents

# Verify
codex plugin list
# Should list xlm@dotagents as installed and enabled
codex debug prompt-input hi | grep -oE 'xlm:[a-z-]+' | sort -u

# Remove
codex plugin remove xlm@dotagents
codex plugin marketplace remove dotagents
```

The prompt lists implicitly invocable skills. Codex reads `policy.allow_implicit_invocation` from each skill's `agents/openai.yaml`, not Claude's `disable-model-invocation` frontmatter. Skills with that policy set to `false` remain available for explicit invocation but are absent from the prompt's skill list.

The manifest's `hooks` field points at `.codex-plugin/hooks.json`, which replaces Codex's default `hooks/hooks.json`. The hook prints `AGENTS.md` from `${PLUGIN_ROOT}` as plain text.

Open `/hooks` in a Codex session and trust the plugin's session-start hook once. Newly installed plugin hooks are untrusted, so installing alone does not inject rules. Start a new session after trusting it. Codex tracks both the hook command and the installed plugin bundle, so updating even `AGENTS.md` alone requires renewed trust.

Codex installs are cached copies in `$CODEX_HOME/plugins/cache/`, even for local clones, so follow [Deploying changes](#deploying-changes) after editing or pulling updates.

A signed-in Codex session with the earlier shared hook trusted was seen to receive the root `AGENTS.md` rules with no `~/.codex/AGENTS.md` present. With the current hook, `codex exec --dangerously-bypass-hook-trust` without a login recorded the root `AGENTS.md` as session context once, also with a stray `PLUGIN_ROOT` exported.

## Copilot CLI plugin

Tested with Copilot CLI 1.0.114. The manifest is `.github/plugin/plugin.json`, the legacy Copilot format, with skills at `agents/.agents/skills`. Copilot reads `.claude-plugin/marketplace.json`, so the repo is also a one-plugin `dotagents` marketplace for Copilot and no separate marketplace file is needed.

From the repo root:
```bash
# Install via local clone
copilot plugin marketplace add ./
copilot plugin install xlm@dotagents

# Or install via git repo
copilot plugin marketplace add xlm/dotagents
copilot plugin install xlm@dotagents

# Verify
copilot plugin list
# Should list xlm@dotagents

# Remove
copilot plugin uninstall xlm@dotagents
copilot plugin marketplace remove dotagents
```

Copilot's `sessionStart` ignores plain text and only injects rules from a JSON `additionalContext` object, so the manifest points at its own hook in `.github/plugin/hooks.json` that wraps `AGENTS.md` from `${PLUGIN_ROOT}` with `jq`. Copilot ignores a `hooks` object inlined in the manifest. `jq` must be on `PATH`.

Skills appear unnamespaced under "Plugin skills" in `copilot skill list`, e.g. `/code-review`. A same-named personal skill, such as the stow package's at `~/.agents/skills`, wins the collision and the plugin copy is not listed.

A plugin installed from a local clone is loaded live from that folder, so edits take effect on the next session. `copilot plugin install <path>` instead copies the plugin under `~/.copilot/installed-plugins/` and is deprecated in favour of the marketplace route.

Uninstalling a live plugin only disables it, because nothing was copied. Removing the marketplace completes removal.

A signed-in Copilot CLI 1.0.114 session was seen to receive the root `AGENTS.md` rules from both a local clone and a git install.

## Cursor plugin

Tested with Cursor CLI (`agent`) 2026.11.22. The Cursor IDE, Cloud Agents and installs from GitHub are untested, see [#13](https://github.com/xlm/dotagents/issues/13) and [#14](https://github.com/xlm/dotagents/issues/14). The rest of this section follows the [Cursor plugin docs](https://cursor.com/docs/plugins.md).

The manifest is `.cursor-plugin/plugin.json`, with skills at `agents/.agents/skills` and `"agents": []` for the same reason as the [Claude Code plugin](#claude-code-plugin). `.cursor-plugin/marketplace.json` makes the repo a one-plugin marketplace named `dotagents`, which the Cursor IDE needs to import it from GitHub.

From the repo root:
```bash
# Install via git repo in the Cursor IDE (untested)
# Customize > import xlm/dotagents with "From GitHub Repository", then install xlm

# Or install via git repo in Cursor CLI, then install xlm with /plugin in a session
agent plugin marketplace add https://github.com/xlm/dotagents

# Or load a local clone for one CLI session
agent --plugin-dir .

# Or install a local clone as a copy, because Cursor skips symlinks that leave this folder
mkdir -p ~/.cursor/plugins/local
rsync -a --delete --exclude .git ./ ~/.cursor/plugins/local/xlm/
# Then restart Cursor or run Developer: Reload Window

# Verify
# Cursor IDE (untested): Customize lists xlm with its skills under Agent Decides
agent plugin marketplace list
# Should list dotagents if installed via git repo

# Remove
agent plugin marketplace remove dotagents
rm -rf ~/.cursor/plugins/local/xlm
```

The manifest names its own hook in `.cursor-plugin/hooks.json`, in Cursor's hook format. It wraps `AGENTS.md` from `${CURSOR_PLUGIN_ROOT}`, the variable the Cursor docs give plugin hooks, in a JSON `additional_context` object with `jq`, because Cursor ignores plain-text hook output. `jq` must be on `PATH`. Hooks have these gaps, according to the Cursor docs:

- Cursor runs `sessionStart` fire-and-forget, so the agent loop does not wait for the hook.
- Cloud Agents do not run `sessionStart`, so a Cloud Agent gets the skills but not the rules ([#14](https://github.com/xlm/dotagents/issues/14)).

Plugin rules (`.mdc` files with `alwaysApply: true`) are not used, because Cursor CLI 2026.11.22 ignored them. It skipped them both from the manifest's `rules` path and from the default `rules/` folder, while the same files worked as project rules in `.cursor/rules/`.

In Cursor CLI, skills appear without an `xlm:` prefix, e.g. `/code-review`. The Cursor docs say Cursor also loads skills from `~/.agents/skills`, so the plugin and Stow together would show each skill twice.

A signed-in Cursor CLI 2026.11.22 session on a free plan was seen to receive the root `AGENTS.md` rules from this hook from a local copy in `~/.cursor/plugins/local/xlm`, and the agent followed the path in `AGENTS.md` to read an on-demand rule doc. Later runs with an earlier shared hook in Claude Code format also listed the skills with `agent --plugin-dir`.

## Stow package

From the repo root:
```bash
# Install
stow -t ~ -S agents

# Verify
ls -al ~ | grep agents

# Remove
stow -t ~ -D agents
# The files in the repo are unaffected
```

Installing makes `~/.agents` a symlink to `agents/.agents` in the repo. Any `.agents`-aware tool, such as Devin, sees the skills at `~/.agents/skills` and exposes them unnamespaced, e.g. `/code-review`.

The Codex app writes synced skills into `~/.agents/skills/synced/`, which is `agents/.agents/skills/synced/` when stowed. A local plugin install from that checkout bundles those skills too, even though the folder is gitignored.

## Updating `AGENTS.md` and skills

### External skills

To add or update external skills you'll need to stow first so they write to the repo.

From the repo root:
```bash
# Stow first i.e. ensure ~/.agents is symlinked to the repo's stow package (if applicable)
stow -t ~ -S agents

# Added or updated skills land in ~/.agents
npx skills add <pack> -g -a universal -s <skill>
npx skills update

# Unstow (if applicable)
stow -t ~ -D agents
```

### Versioning

All five plugin manifests carry the same semver version. After each push to `main` passes Check plugins, [release.yml](.github/workflows/release.yml) bumps it automatically with git-cliff, commits the manifests, tags the commit and publishes a GitHub release. While on 0.x, breaking changes or `feat:` commits bump minor, and other commit types bump patch. Moving to 1.0.0 is a manual decision. Release commits do not trigger another release.

The plugin list command in all four CLIs shows the installed version (`devin plugins list`, or `claude`, `codex` and `copilot plugin list`). Where Cursor shows it has not been checked ([#13](https://github.com/xlm/dotagents/issues/13)). Compare it with the [latest GitHub release](https://github.com/xlm/dotagents/releases/latest) to check whether you are up to date. Merge PRs with rebase merge so conventional commit types survive and determine the bump.

Pull `main` before branching or pushing to it. The bot adds a `release: X.Y.Z` commit after each release.
Never force-push `main`. Rewriting a `release:` commit can leave its tag off main and block releases until the tag is fixed by hand.
If publication fails after pushing, rerun the Release workflow run while that `release:` commit is still main's head to recover the missing GitHub release.
A push to `main` mid-release can cause an expected failure. The next run releases all changes once their checks pass.

### Deploying changes

#### Devin

If you have installed the Devin plugin [locally](#local-only), you can directly update the repo. New sessions will pick up new rules/skills immediately.

If you have installed via [Cloud](#cloud) then new Cloud sessions will automatically pick up changes but Devin CLI will need an update:
```bash
devin plugins update xlm
```

Starting a Devin CLI session does not refresh an installed git plugin. In 3000.14.30821 a session start left a local git install on its old commit, and only installed newly required organization plugins.

#### Claude Code

If you have installed the [Claude Code plugin](#claude-code-plugin) from a local clone, you can directly update the repo. New sessions will pick up new rules/skills immediately.

If you have installed the Claude Code plugin from the git repo, refresh it after pushing:
```bash
claude plugin marketplace update dotagents
claude plugin update xlm@dotagents
```

Claude Code can do this itself at session start, but auto-update is off by default for third-party marketplaces. Turn it on under `/plugin` > Marketplaces > dotagents. See [Claude Code plugin docs](https://code.claude.com/docs/en/discover-plugins.md).

Before deploying plugin changes, run `scripts/check-plugins.py`.

#### Codex

For the [Codex plugin](#codex-plugin), local clone edits need a reinstall because Codex caches a copy:
```bash
codex plugin remove xlm@dotagents
codex plugin add xlm@dotagents
```

For a Codex git install, refresh after pushing:
```bash
codex plugin marketplace upgrade dotagents
```

The upgrade command refreshes installed plugins too. It is only for git marketplaces, not local clones. A reinstall is also possible after refreshing the git marketplace. Reinstalling without refreshing can reuse the old marketplace snapshot.

The Codex docs describe no automatic refresh. The 0.171.0 config schema does have `marketplaces.<name>.auto_update`, default `false`, but this was not tested.

Start a new Codex session after updating. Use `/hooks` to renew trust when the installed plugin bundle changes, including edits to `AGENTS.md` or the hook command. Before deploying plugin changes, run `scripts/check-plugins.py`.

#### Copilot CLI

If you have installed the [Copilot CLI plugin](#copilot-cli-plugin) from a local clone via the marketplace, you can directly update the repo. The plugin loads live from the folder, so edits take effect on the next session and there is nothing to refresh.

If you have installed the Copilot CLI plugin from the git repo, refresh it after pushing:
```bash
copilot plugin marketplace update dotagents
copilot plugin update xlm@dotagents
```

`copilot plugin marketplace update dotagents` only re-fetches the catalog. `copilot plugin update xlm@dotagents` pulls the new plugin files.

Custom marketplaces do not auto-update by default. Set `autoUpdate: true` on the `dotagents` entry of `extraKnownMarketplaces` in your user settings to update at the start of each interactive or `-p` session. See the [Copilot CLI plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference).

Before deploying plugin changes, run `scripts/check-plugins.py`.

#### Cursor

If you load the [Cursor plugin](#cursor-plugin) with `agent --plugin-dir .`, it is read from the folder, so the next session picks up edits. A local install in `~/.cursor/plugins/local` is a copy, so rerun the `rsync` install command and reload the window.

If you have installed the Cursor plugin from the git repo in Cursor CLI, re-index it after pushing:
```bash
agent plugin marketplace update dotagents
```

How a GitHub import in the Cursor IDE refreshes has not been checked ([#13](https://github.com/xlm/dotagents/issues/13)). The docs describe a **Refresh** button and Auto Refresh only for team marketplaces.

Before deploying plugin changes, run `scripts/check-plugins.py`.

#### Stow

If you are using [stow](#stow-package), you can directly update the repo. New sessions will pick up new rules/skills immediately.

## Repo layout

Each tool reads its own manifest and, where it uses one, its own marketplace. The rules and skills are shared. Each tool with a hook has its own.

| Path | Purpose | Read by |
|---|---|---|
| `AGENTS.md` | Global rules | Devin directly, Claude Code, Codex, Copilot CLI and Cursor via their hooks |
| `agents/` | Stow package. `stow -t ~ -S agents` links `~/.agents` to `agents/.agents/` | Stow |
| `agents/.agents/skills/` | Shared skills | Every plugin, and Stow users |
| `agents/.agents/rules/` | Shared rule docs, listed in the `AGENTS.md` index. Skills reference them as `../../rules/<doc>.md` | Agents, on demand |
| `.devin-plugin/plugin.json` | Devin manifest | Devin |
| `.claude-plugin/plugin.json` | Claude Code manifest | Claude Code, and Codex as a fallback |
| `.claude-plugin/hooks.json` | Claude Code `SessionStart` hook | Claude Code |
| `.claude-plugin/marketplace.json` | Claude Code marketplace `dotagents` | Claude Code, Copilot CLI, and Codex as a fallback |
| `.codex-plugin/plugin.json` | Codex manifest | Codex |
| `.codex-plugin/hooks.json` | Codex `SessionStart` hook | Codex |
| `.agents/plugins/marketplace.json` | Codex marketplace `dotagents` | Codex |
| `.github/plugin/plugin.json` | Copilot CLI manifest | Copilot CLI |
| `.github/plugin/hooks.json` | Copilot CLI `sessionStart` hook | Copilot CLI |
| `.cursor-plugin/plugin.json` | Cursor manifest | Cursor |
| `.cursor-plugin/hooks.json` | Cursor `sessionStart` hook | Cursor |
| `.cursor-plugin/marketplace.json` | Cursor marketplace `dotagents` | Cursor, and Codex as a fallback |
| `scripts/check-plugins.py` | Shared metadata, Codex, Claude Code and Copilot CLI install, skill and hook checks, and Cursor's hook command, also run by `.github/workflows/check-plugins.yml` | You and GitHub Actions |

Where each tool looks:

| Tool | Manifest | Marketplace |
|---|---|---|
| Devin | `.devin-plugin/plugin.json` | None. `devin plugins install` takes the repo directly |
| Claude Code | `.claude-plugin/plugin.json` | `.claude-plugin/marketplace.json` |
| Codex | `.codex-plugin/plugin.json` | `.agents/plugins/marketplace.json` |
| Copilot CLI | `.github/plugin/plugin.json` | `.claude-plugin/marketplace.json` (shared with Claude Code) |
| Cursor | `.cursor-plugin/plugin.json` | `.cursor-plugin/marketplace.json` |

Things that are easy to get wrong:

- **The Codex marketplace is not in `.codex-plugin/`.** Claude keeps its manifest and marketplace together, but Codex only reads a marketplace from `.agents/plugins/marketplace.json`, or the Claude or Cursor marketplace as a fallback. Codex 0.171.0 rejects a `.codex-plugin/marketplace.json`.
- **Root `.agents/` is not `agents/.agents/`.** The root `.agents/` holds only the Codex marketplace, and any other root `.agents/` state is gitignored. Skills and rules go in `agents/.agents/`. Anything else under the root `.agents/` is not exposed by any plugin.
- **Shared metadata is repeated.** `name`, `version`, `description` and `author` appear in all five manifests, and the marketplace name and plugin list appear in all three marketplaces. Change them together. `scripts/check-plugins.py` fails if they differ.

### Hooks

Each tool has its own session-start hook. Each hook reads only that tool's plugin root and prints the root `AGENTS.md` in the shape the tool reads.

| Tool | Hook | Root | Output | Needs `jq` |
|---|---|---|---|---|
| Claude Code | `.claude-plugin/hooks.json` | `CLAUDE_PLUGIN_ROOT` | Plain text | No |
| Codex | `.codex-plugin/hooks.json` | `PLUGIN_ROOT` | Plain text | No |
| Copilot CLI | `.github/plugin/hooks.json` | `PLUGIN_ROOT` | JSON `additionalContext` | Yes |
| Cursor | `.cursor-plugin/hooks.json` | `CURSOR_PLUGIN_ROOT` | JSON `additional_context` | Yes |

The tool sets the root variable for the hook process only. A hook also inherits the environment of the shell that started the tool. Claude Code and Codex replace an inherited value of their own root variable, so a stray export cannot point their hooks at another `AGENTS.md`. Cursor CLI 2026.11.22 keeps an inherited value, so its hook reads the wrong `AGENTS.md` only if something exports `CURSOR_PLUGIN_ROOT` before Cursor starts. Copilot's handling of an inherited `PLUGIN_ROOT` is untested.

Each manifest names its tool's hook file, next to the manifest. The repo has no `hooks/hooks.json`, because Claude Code would load it as well as the manifest's hook, and other tools such as Copilot CLI and Cursor look for it by default. Copilot's plugin reference names `PLUGIN_ROOT` for bundled MCP and LSP servers but not for hooks. A signed-in Copilot session showed it is set for hooks too. Tools such as Gemini need their own manifest and hook.

## Checking plugins

To check metadata for all five manifests and all three marketplaces, install, skill discovery and hook output for Codex, Claude Code and Copilot CLI, and hook output for Cursor, without logging in:
```bash
# Requires Python 3 with PyYAML, codex, claude, copilot, bash and jq on PATH
scripts/check-plugins.py
```

For a fast version-only check without the CLIs, run `python3 scripts/check-plugins.py --versions-only`. To set all five versions together, run `python3 scripts/set-version.py X.Y.Z`. The release workflow uses these after computing the next version with `git cliff --bumped-version`.

The check uses throwaway Codex, Claude Code and Copilot CLI homes and removes them afterwards. Set `CODEX_BIN`, `CLAUDE_BIN` or `COPILOT_BIN` to test binaries outside `PATH`. Claude Code's no-login session lists user-invocable skills, including manual-only skills, and fires the hook before authentication fails. Copilot CLI lists all plugin skills without invocation-policy filtering. Its hook command is run directly and checked for JSON `additionalContext` containing the root `AGENTS.md`. Cursor's hook command is checked the same way for `additional_context`, after checking the manifest names `.cursor-plugin/hooks.json`. Cursor CLI refuses every command that loads a plugin until you log in, so Cursor installs and skill discovery are not checked. For Claude Code and Codex, the check also fails unless exactly one session-start hook loads, and for Codex it must come from `.codex-plugin/hooks.json`. The check does not call a model, so it cannot show that a trusted Codex session receives the rules or that Copilot injects them into a session. GitHub Actions runs the same check with Codex pinned to 0.171.0, Claude Code to 2.1.330 and Copilot CLI to 1.0.114. The Ubuntu runner includes `jq`.
