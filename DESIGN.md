# Design decision

The goal is automatic removal of co-author attribution before future local Git commits, outside agent applications. Existing Git commits and source files stay untouched.

## Git execution path

Git reads system, user, repository, worktree, and command configuration. Higher-priority configuration can override a global hook path. Native Git runs `pre-commit` before preparing the commit message. `prepare-commit-msg` can edit the message before the editor and runs even with `--no-verify`. `commit-msg` can edit the final message after the editor, but `--no-verify` skips it.

The installed hook directory uses an absolute user-owned path. Message hooks filter before and after any repository hook. This lets a validator see the filtered message and removes trailers added by an existing hook. Other supported Git hooks forward to the repository's original common hook directory. Existing hooks execute at their original paths with their original arguments, working directory, environment, input, and exit status. `applypatch-msg` also filters messages imported through ordinary `git am`.

## Alternatives

| Candidate | Coverage | Maintenance | Decision |
| --- | --- | --- | --- |
| Global hook path with forwarding | Existing and future native Git repositories that inherit user configuration | One runtime outside the agents. Forwarders preserve currently supported repository hooks. | Selected. |
| Repository installer and Git templates | Enumerated repositories plus future repositories using the template | Existing occupied hooks need individual integration. Templates do not retrofit existing repositories. | Rejected for incomplete default coverage. |
| PATH wrapper around Git | Processes that invoke that wrapper | Absolute Git paths, embedded Git, and editor messages escape argument interception. | Rejected. |

Two read-only agents produced distinct global-dispatch and repository-install designs. Both identified configuration overrides and hook-bypassing clients as enforcement limits. The primary selected global dispatch for existing and future default coverage. The repository design contributed explicit byte-preservation tests. Conservative terminal-paragraph parsing was rejected for the all policy because mixed prose and alternate paragraph placement could leave co-author records behind. The selected filter removes standalone co-author records wherever they occur in the message.

The arena cross-family judging step is skipped because the configured Codex judge pool contains only the same GPT model family as the primary. A fresh code reviewer checks the implementation and evidence separately.

## Policy choice

Removing every `Co-authored-by` record handles unknown future agent names and emails. It also removes human co-author credit. Filtering only an explicit registry of AI emails preserves human credit but cannot recognize every future AI identity. This choice is exposed as a policy rather than a name heuristic.

The user selected AI-only filtering after the initial all-policy installation. The installed policy and installer default are now `known-ai`. Human co-author records and unmatched identities are preserved.

## Limits

- A user-level hook cannot be unbypassable. Repository overrides, command configuration, lower-level Git commands, embedded Git implementations, other computers, and GitHub web commits can escape it.
- `--no-verify` still runs preparation. It skips final message filtering, so an editor can reintroduce attribution afterward.
- Fetch, fast-forward, and reused commits preserve existing objects and attribution. Hooks do not rewrite imported history.
- Native tests filtered the tested forced rebase and ordinary cherry-pick paths. This does not establish coverage for every rebase strategy. `git am --no-verify` skips its message hook.
- The filter targets commit-message co-author records. It does not infer whether the primary author or committer is human.
- Future Git versions could add new hook types. A static set of forwarding wrappers cannot guarantee forwarding an unknown future hook name.
- Repository checks run only when that repository has configured them and the selected Git operation invokes them. This installation does not create project-specific code tests.

## Primary references

- [Git hooks](https://git-scm.com/docs/githooks).
- [Git configuration](https://git-scm.com/docs/git-config).
- [GitHub co-author trailers](https://docs.github.com/en/pull-requests/committing-changes-to-your-project/creating-and-editing-commits/creating-a-commit-with-multiple-authors).
- [GitHub commit-message changes](https://docs.github.com/en/pull-requests/committing-changes-to-your-project/creating-and-editing-commits/changing-a-commit-message).

Native installed documentation was also inspected for Git 2.46.0.windows.1. The ordinary web fetch returned the relevant hook and GitHub text. Browser fallback for truncated Git documentation failed with a stale browser session. Installed documentation supplied the missing configuration details.
