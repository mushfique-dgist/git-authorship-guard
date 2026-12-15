<div align="center">

<img src="docs/media/icon.svg" width="76" alt="">

# Git Authorship Guard

**Your commits, credited to the people who wrote them.**

One global Git hook that removes AI `Co-authored-by:` lines from commit messages before each
local commit is made. Human co-authors stay. Your repositories' own hooks keep running.

[![CI](https://img.shields.io/github/actions/workflow/status/mushfique-dgist/git-authorship-guard/ci.yml?branch=main&style=for-the-badge&label=CI)](https://github.com/mushfique-dgist/git-authorship-guard/actions/workflows/ci.yml)
[![Runtime](https://img.shields.io/badge/runtime-sh%20%2B%20GNU%20awk-B45309?style=for-the-badge&logo=gnubash&logoColor=white)](dispatch)
[![Tests](https://img.shields.io/badge/tests-17%20Git%20integration-B45309?style=for-the-badge&logo=git&logoColor=white)](test_guard.py)
[![License](https://img.shields.io/github/license/mushfique-dgist/git-authorship-guard?style=for-the-badge&color=B45309)](LICENSE)

[Install](#install) · [How it works](#how-it-works) · [Policies](#policies) · [Limits](#limits) · [Design notes](DESIGN.md)

</div>

## What it does

Coding agents often append a `Co-authored-by:` trailer with their own address to every commit
they help write. GitHub then lists the agent as a co-author. This guard removes those trailers
on your machine, before the commit object is written.

<table>
<tr><th>Message you or an agent wrote</th><th>Message Git records</th></tr>
<tr>
<td>

```text
Fix off-by-one in pager

Co-authored-by: Claude <noreply@anthropic.com>
Co-authored-by: Dana Kim <dana@example.org>
```

</td>
<td>

```text
Fix off-by-one in pager

Co-authored-by: Dana Kim <dana@example.org>
```

</td>
</tr>
</table>

| It changes | It leaves alone |
| --- | --- |
| `Co-authored-by:` trailers whose email is on the known AI list | Human co-authors, and anyone whose email is not on the list |
| Folded continuation lines that belong to a removed trailer | Your author and committer identities |
| Nothing else | Every other byte of the message, including CRLF endings and a missing final newline |
| | Your repositories' own `pre-commit`, `commit-msg`, Git LFS and template hooks |

At commit time it runs only `sh` and GNU `awk`, both shipped with Git for Windows. No Python, Node
or agent application is involved. Python 3 is needed only to install and to run the tests.

## Install

```sh
git clone https://github.com/mushfique-dgist/git-authorship-guard
cd git-authorship-guard
python install.py --policy known-ai
```

The installer copies the runtime to `~/.config/git/authorship-guard` and points your global
`core.hooksPath` at its `hooks` folder. Every existing and future repository picks it up, unless
the repository sets its own `core.hooksPath`. Use `--target <dir>` to install somewhere else.
Running the installer again updates the installed copy.

Before it changes anything, it checks that the change is safe:

| Check | What happens |
| --- | --- |
| **Backup** | Your global Git config files are copied to `~/.config/git/authorship-guard/backups/` before the first change. |
| **Existing hook path** | If a global or system `core.hooksPath` already points somewhere else, it stops and changes nothing. |
| **Foreign folder** | If the target folder exists and was not created by this installer, it stops. |
| **Conditional includes** | If your global or system config uses `includeIf`, it stops, because the hook path could then differ per repository. |

Confirm a repository uses the guard by running this inside it:

```sh
git config --show-origin --show-scope --get core.hooksPath
```

The value should end in `authorship-guard/hooks`. A repository or worktree setting overrides it.

## How it works

Each hook in the installed `hooks/` folder is a two-line wrapper that calls `dispatch` with its
own name. `dispatch` filters the three message hooks and passes every other hook straight to the
repository's own copy in `.git/hooks`, if one exists.

```mermaid
flowchart LR
    G["git commit"] --> W["hooks/&lt;name&gt;<br/>wrapper"]
    W --> D{"dispatch"}
    D -- "prepare-commit-msg<br/>commit-msg<br/>applypatch-msg" --> F1["filter.awk"]
    F1 --> N1[".git/hooks/&lt;name&gt;<br/>if present"]
    N1 --> F2["filter.awk<br/>again"]
    F2 --> M["message written"]
    D -- "every other hook" --> N2[".git/hooks/&lt;name&gt;<br/>exec as-is"]
```

The filter runs before and after the repository's hook, so a project hook that adds a trailer is
caught too. The hook's exit status is kept: a failing project hook still blocks the commit.

| Hook | When it filters |
| --- | --- |
| `prepare-commit-msg` | Before the editor opens, including with `--no-verify` |
| `commit-msg` | After the editor closes |
| `applypatch-msg` | On an ordinary `git am` |

## Policies

| Policy | Removes | Default |
| --- | --- | :---: |
| `known-ai` | Trailers whose email exactly matches a line in `known-ai-emails`, ignoring case | ✓ |
| `all` | Every `Co-authored-by:` trailer, human ones included | |

The shipped list covers these addresses:

| Email | Used by |
| --- | --- |
| `noreply@anthropic.com` | Claude |
| `noreply@openai.com` | OpenAI agents |
| `198982749+Copilot@users.noreply.github.com` | GitHub Copilot |
| `158243242+devin-ai-integration[bot]@users.noreply.github.com` | Devin |

Matching is by email only. A person named Claude who commits from their own address keeps their
credit. To add an address, edit `known-ai-emails` in the repository and run the installer again;
the installer overwrites the installed copy.

## Verify

```sh
python test_guard.py
```

17 integration tests run real Git commands against throwaway repositories with isolated Git
config. They cover amend, `--no-verify`, editors, merges, cherry-picks, rebase, `git am`,
worktrees, byte preservation, both policies, install refusals and backups. The push test uses a
local folder as the remote; nothing goes to GitHub. CI runs the same suite on every push
([`ci.yml`](.github/workflows/ci.yml)).

```sh
python verify_installed.py
```

This checks your real installation. It uses your actual Git config and makes one commit in a
new temporary repository.

## Limits

- **It only knows the emails on its list.** A new agent address passes through until you add it.
  A standalone line in the message that quotes a listed address as a trailer is also removed.
  Indented or quoted lines and ordinary prose are left alone. File contents are never touched.
- **Local hooks can be bypassed.** `--no-verify` skips `commit-msg`, so an editor can add a
  trailer after `prepare-commit-msg` ran. `git am --no-verify`, plumbing commands, and a
  repository-level `core.hooksPath` all skip the guard.
- **Only this machine.** Commits made on GitHub's website, by cloud agents, on other computers,
  or by clients that do not run native Git hooks are outside its reach.
- **Old commits keep their trailers.** Removing one changes that commit's ID and every commit
  after it, which needs a history rewrite and a force push. The guard does neither, and
  `.mailmap` cannot hide a trailer. [GitHub explains why](https://docs.github.com/en/pull-requests/committing-changes-to-your-project/creating-and-editing-commits/changing-a-commit-message).
- **Rebase coverage is tested for the common path,** not every rebase strategy.
- **`awk` must be GNU awk.** The filter relies on GNU's `RT` to keep line endings exact. Git for
  Windows provides it and CI tests only Windows. On macOS the system `awk` is BSD awk; do not
  install there without putting `gawk` first on the hook's `PATH`.
- **It does not change author or committer names.** It edits trailers only.

## Uninstall

Remove the global setting. The installed files and backups stay for you to inspect or delete.

```sh
git config --global --get core.hooksPath
git config --global --unset core.hooksPath
```

Run the first line to confirm the value ends in `authorship-guard/hooks` before unsetting it.
To restore your earlier config exactly, copy the newest file from
`~/.config/git/authorship-guard/backups/` back over your `.gitconfig`.

## License

[MIT](LICENSE)
