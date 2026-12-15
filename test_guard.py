import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parent
AI = "Co-authored-by: Claude <noreply@anthropic.com>"
HUMAN = "Co-authored-by: Human <human@example.org>"


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="git authorship test ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.env = os.environ.copy()
        for name in list(self.env):
            if name.startswith("GIT_"):
                del self.env[name]
        self.env.update({
            "HOME": str(self.root), "USERPROFILE": str(self.root),
            "XDG_CONFIG_HOME": str(self.root / "xdg"),
            "GIT_CONFIG_GLOBAL": str(self.root / "global.config"),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "Test User", "GIT_AUTHOR_EMAIL": "test@example.org",
            "GIT_COMMITTER_NAME": "Test User", "GIT_COMMITTER_EMAIL": "test@example.org",
            "GIT_EDITOR": "true", "GIT_SEQUENCE_EDITOR": "true",
            "LC_ALL": "C",
        })
        self.target = self.root / "installed guard"
        self.repo = self.root / "repository space"
        self.repo.mkdir()
        self.run_git("init", "-q")
        self.install()

    def command(self, args, cwd=None, data=None, ok=True):
        result = subprocess.run(args, cwd=cwd or self.repo, env=self.env,
                                input=data, capture_output=True, timeout=90)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        return result

    def run_git(self, *args, ok=True, data=None, cwd=None):
        return self.command(["git", *args], cwd=cwd, data=data, ok=ok)

    def install(self, policy="all", ok=True):
        return self.command([sys.executable, str(SOURCE / "install.py"),
                             "--target", str(self.target), "--policy", policy], ok=ok)

    def commit(self, message="Subject", *args):
        return self.run_git("commit", "--allow-empty", "-q", "-m", message, *args)

    def message(self):
        raw = self.run_git("cat-file", "commit", "HEAD").stdout
        return raw.split(b"\n\n", 1)[1]

    def hook(self, name, body):
        hooks = self.repo / ".git/hooks"
        path = hooks / name
        path.write_bytes(("#!/bin/sh\n" + body + "\n").encode())
        path.chmod(0o755)
        return path

    def filter(self, data):
        message = self.repo / "message fixture"
        message.write_bytes(data)
        self.run_git("hook", "run", "prepare-commit-msg", "--", str(message))
        return message.read_bytes()

    def test_message_inputs_amend_and_no_verify(self):
        message = f"Subject\n\n{AI}\n{HUMAN}"
        self.commit(message)
        self.assertEqual(self.message(), b"Subject\n")
        path = self.repo / "input message"
        path.write_text(message, encoding="utf-8")
        self.run_git("commit", "--allow-empty", "-q", "-F", str(path))
        self.assertEqual(self.message(), b"Subject\n")
        self.commit(message, "--amend", "--no-verify")
        self.assertEqual(self.message(), b"Subject\n")

    def test_editor_and_no_verify_bypass(self):
        editor = self.root / "editor.sh"
        editor.write_text(f'#!/bin/sh\nprintf "\\n{AI}\\n" >> "$1"\n', encoding="utf-8")
        self.env["GIT_EDITOR"] = f'"{editor.as_posix()}"'
        self.commit("Subject", "--edit")
        self.assertNotIn(b"Co-authored-by", self.message())
        self.commit("Subject", "--edit", "--no-verify")
        self.assertIn(AI.encode(), self.message())

    def test_native_message_hooks_additions_and_arguments(self):
        self.hook("prepare-commit-msg", f'printf "\\n{AI}\\n" >> "$1"\nprintf "%s\\n" "$2" > prepare-source')
        self.hook("commit-msg", f'printf "\\n{AI}\\n" >> "$1"')
        self.commit("Subject")
        self.assertNotIn(b"Co-authored-by", self.message())
        self.assertEqual((self.repo / "prepare-source").read_text().strip(), "message")

    def test_native_precommit_failure(self):
        self.hook("pre-commit", "echo preserved-failure >&2\nexit 17")
        result = self.run_git("commit", "--allow-empty", "-m", "Subject", ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"preserved-failure", result.stderr)
        self.assertNotEqual(self.run_git("rev-parse", "--verify", "HEAD", ok=False).returncode, 0)

    def test_stdin_status_and_worktree_native_hook(self):
        self.hook("pre-push", 'cat > forwarded-stdin\nprintf "%s\\n" "$@" > forwarded-args\nexit 23')
        self.commit()
        remote = self.root / "local remote.git"
        self.run_git("init", "--bare", "-q", remote.as_posix())
        result = self.run_git("push", remote.as_posix(), "HEAD:refs/heads/main", ok=False)
        self.assertNotEqual(result.returncode, 0)
        oid = self.run_git("rev-parse", "HEAD").stdout.strip()
        payload = b"HEAD " + oid + b" refs/heads/main " + b"0" * 40 + b"\n"
        self.assertEqual((self.repo / "forwarded-stdin").read_bytes(), payload)
        self.assertEqual((self.repo / "forwarded-args").read_text().splitlines(), [remote.as_posix()] * 2)
        result = self.run_git("hook", "run", "pre-push", "--", "origin", "local-url", ok=False)
        self.assertEqual(result.returncode, 23)
        self.hook("pre-commit", "printf called > native-hook-called")
        worktree = self.root / "linked worktree"
        self.run_git("worktree", "add", "-q", "-b", "linked", str(worktree))
        self.run_git("commit", "--allow-empty", "-q", "-m", f"Linked\n\n{AI}", cwd=worktree)
        self.assertEqual((worktree / "native-hook-called").read_text(), "called")
        raw = self.run_git("log", "-1", "--format=%B", cwd=worktree).stdout
        self.assertNotIn(b"Co-authored-by", raw)
        self.run_git("worktree", "remove", "--force", str(worktree))

    def test_byte_preservation_and_terminal_records(self):
        unchanged = [
            b"Subject", b"Subject\r\n\r\nUnicode \xe2\x98\x83\r\n",
            b"Subject\n\nExample mentions Co-authored-by: in prose\n",
            b"Subject\n\n> Co-authored-by: Claude <noreply@anthropic.com>\n",
            b"Subject\n\n    Co-authored-by: Claude <noreply@anthropic.com>\n",
        ]
        for message in unchanged:
            with self.subTest(message=message):
                self.assertEqual(self.filter(message), message)
        message = f"Subject\r\n\r\nSigned-off-by: Human <h@example.org>\r\n{AI}\r\n continuation\r\nReviewed-by: Reviewer <r@example.org>\r\n\r\n# tail\r\n".encode()
        expected = b"Subject\r\n\r\nSigned-off-by: Human <h@example.org>\r\nReviewed-by: Reviewer <r@example.org>\r\n\r\n# tail\r\n"
        self.assertEqual(self.filter(message), expected)
        self.assertEqual(self.filter(b"Subject\n\nCo-Authored-By: malformed"), b"Subject\n\n")
        self.assertEqual(self.filter(b"Subject\n\nCo-authored-by: Future <unknown@future.example>\n"), b"Subject\n\n")
        self.assertEqual(self.filter(b"Subject\n\nBody text\nCo-authored-by: malformed\nMore text\n\nCo-authored-by: Another\n"), b"Subject\n\nBody text\nMore text\n\n")

    def test_known_ai_policy(self):
        self.install("known-ai")
        for email in ("noreply@anthropic.com", "NOREPLY@OPENAI.COM",
                      "198982749+Copilot@users.noreply.github.com",
                      "158243242+devin-ai-integration[bot]@users.noreply.github.com"):
            message = f"Subject\n\nCo-authored-by: Agent <{email}>\n{HUMAN}\n".encode()
            self.assertEqual(self.filter(message), f"Subject\n\n{HUMAN}\n".encode())
        for value in ("unknown@future.example", "noreply@anthropic.com.example"):
            message = f"Subject\n\nCo-authored-by: Agent <{value}>\n".encode()
            self.assertEqual(self.filter(message), message)
        malformed = b"Subject\n\nCo-authored-by: malformed\n"
        self.assertEqual(self.filter(malformed), malformed)

    def test_comment_tail_and_verbatim(self):
        message = f"Subject\n\n{AI}\n\n# retained verbatim comment\n"
        self.commit(message, "--cleanup=verbatim")
        self.assertNotIn(b"Co-authored-by", self.message())
        self.assertIn(b"# retained verbatim comment", self.message())
        self.run_git("config", "core.commentString", ";;")
        data = f"Subject\n\n{AI}\n\n;; custom comment\n".encode()
        self.assertEqual(self.filter(data), b"Subject\n\n\n;; custom comment\n")

    def test_merge_cherry_pick_and_rebase(self):
        self.commit("Base")
        self.run_git("branch", "topic")
        self.run_git("checkout", "-q", "topic")
        self.commit("Topic")
        topic = self.run_git("rev-parse", "HEAD").stdout.strip().decode()
        self.run_git("checkout", "-q", "-")
        self.commit("Main")
        self.run_git("merge", "--no-ff", "-q", "-m", f"Merge\n\n{AI}", "topic")
        self.assertNotIn(b"Co-authored-by", self.message())
        self.run_git("checkout", "-q", "-b", "unfiltered", topic)
        self.run_git("-c", "core.hooksPath=", "commit", "--allow-empty", "-q", "-m", f"Picked\n\n{AI}")
        picked = self.run_git("rev-parse", "HEAD").stdout.strip().decode()
        self.run_git("checkout", "-q", "-")
        self.run_git("cherry-pick", "--allow-empty", picked)
        self.assertNotIn(b"Co-authored-by", self.message())
        self.run_git("checkout", "-q", "unfiltered")
        self.assertIn(AI.encode(), self.message())
        self.hook("prepare-commit-msg", 'printf called > rebase-hook-called')
        self.run_git("rebase", "--force-rebase", "--keep-empty", "--onto", "HEAD~1", "HEAD~1")
        self.assertNotIn(AI.encode(), self.message())
        self.assertEqual((self.repo / "rebase-hook-called").read_text(), "called")

    def test_am_and_no_verify_bypass(self):
        self.commit("Base")
        base = self.run_git("rev-parse", "HEAD").stdout.strip().decode()
        (self.repo / "patch-file").write_text("Patch content\n")
        self.run_git("add", "patch-file")
        self.run_git("-c", "core.hooksPath=", "commit", "-q", "-m", f"Patch\n\n{AI}")
        patch = self.run_git("format-patch", "-1", "--stdout").stdout
        self.run_git("reset", "--hard", "-q", base)
        self.run_git("am", "--empty=keep", data=patch)
        self.assertNotIn(b"Co-authored-by", self.message())
        self.run_git("reset", "--hard", "-q", base)
        self.run_git("am", "--no-verify", "--empty=keep", data=patch)
        self.assertIn(AI.encode(), self.message())

    def test_install_idempotency_refusal_backup_and_bypass(self):
        first = self.target / "dispatch"
        self.assertTrue(first.is_file())
        self.install()
        configured = self.run_git("config", "--global", "--get-all", "core.hooksPath").stdout.decode().strip()
        self.assertEqual(Path(configured).resolve(), (self.target / "hooks").resolve())
        self.commit(f"Bypass\n\n{AI}")
        self.assertNotIn(AI.encode(), self.message())
        self.run_git("-c", "core.hooksPath=", "commit", "--allow-empty", "-q", "-m", f"Bypass\n\n{AI}")
        self.assertIn(AI.encode(), self.message())
        before = first.read_bytes()
        self.run_git("config", "--global", "core.hooksPath", "some-other-hooks")
        self.assertNotEqual(self.install(ok=False).returncode, 0)
        self.assertEqual(first.read_bytes(), before)
        self.run_git("config", "--global", "--unset", "core.hooksPath")
        self.run_git("config", "--global", "user.name", "Backup fixture")
        previous = Path(self.env["GIT_CONFIG_GLOBAL"]).read_bytes()
        result = json.loads(self.install().stdout)
        self.assertEqual(Path(result["backups"][0]).read_bytes(), previous)

    def test_invalid_policy_blocks_commit(self):
        (self.target / "policy").write_text("bad\n")
        result = self.run_git("commit", "--allow-empty", "-m", f"Subject\n\n{AI}", ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"invalid policy", result.stderr)
        self.assertFalse(list(self.repo.glob("*.authorship-guard.*")))

    def test_included_and_system_hook_paths_refused(self):
        self.run_git("config", "--global", "--unset", "core.hooksPath")
        included = self.root / "included global.config"
        included.write_text("[core]\n\thooksPath = included-hooks\n")
        self.run_git("config", "--global", "include.path", included.as_posix())
        before = Path(self.env["GIT_CONFIG_GLOBAL"]).read_bytes()
        self.assertNotEqual(self.install(ok=False).returncode, 0)
        self.assertEqual(Path(self.env["GIT_CONFIG_GLOBAL"]).read_bytes(), before)
        self.assertEqual(included.read_text(), "[core]\n\thooksPath = included-hooks\n")
        self.assertEqual(self.run_git("config", "--get", "core.hooksPath").stdout.strip(), b"included-hooks")
        self.run_git("config", "--global", "--unset", "include.path")
        self.env.pop("GIT_CONFIG_NOSYSTEM")
        self.env["GIT_CONFIG_SYSTEM"] = str(self.root / "system.config")
        Path(self.env["GIT_CONFIG_SYSTEM"]).write_text("[core]\n\thooksPath = system-hooks\n")
        before = Path(self.env["GIT_CONFIG_GLOBAL"]).read_bytes()
        self.assertNotEqual(self.install(ok=False).returncode, 0)
        self.assertEqual(Path(self.env["GIT_CONFIG_GLOBAL"]).read_bytes(), before)
        self.assertEqual(self.run_git("config", "--get", "core.hooksPath").stdout.strip(), b"system-hooks")

    def test_conditional_include_from_other_repository_refused(self):
        self.run_git("config", "--global", "--unset", "core.hooksPath")
        other = self.root / "other repository"
        self.run_git("init", "-q", other.as_posix())
        included = self.root / "conditional.config"
        included.write_text("[core]\n\thooksPath = conditional-hooks\n")
        gitdir = self.run_git("rev-parse", "--absolute-git-dir", cwd=other).stdout.decode().strip()
        key = f"includeIf.gitdir:{gitdir}.path"
        self.run_git("config", "--global", key, included.as_posix())
        self.assertEqual(self.run_git("config", "--get", "core.hooksPath", cwd=other).stdout.strip(), b"conditional-hooks")
        before = Path(self.env["GIT_CONFIG_GLOBAL"]).read_bytes()
        self.assertNotEqual(self.install(ok=False).returncode, 0)
        self.assertEqual(Path(self.env["GIT_CONFIG_GLOBAL"]).read_bytes(), before)
        self.assertEqual(self.run_git("config", "--get", "core.hooksPath", cwd=other).stdout.strip(), b"conditional-hooks")

    def test_conditional_system_include_refused(self):
        self.run_git("config", "--global", "--unset", "core.hooksPath")
        other = self.root / "other system repository"
        self.run_git("init", "-q", other.as_posix())
        included = self.root / "conditional system.config"
        included.write_text("[core]\n\thooksPath = conditional-system-hooks\n")
        self.env.pop("GIT_CONFIG_NOSYSTEM")
        self.env["GIT_CONFIG_SYSTEM"] = str(self.root / "system.config")
        gitdir = self.run_git("rev-parse", "--absolute-git-dir", cwd=other).stdout.decode().strip()
        key = f"includeIf.gitdir:{gitdir}.path"
        self.run_git("config", "--system", key, included.as_posix())
        self.assertEqual(self.run_git("config", "--get", "core.hooksPath", cwd=other).stdout.strip(), b"conditional-system-hooks")
        before = Path(self.env["GIT_CONFIG_GLOBAL"]).read_bytes()
        system_before = Path(self.env["GIT_CONFIG_SYSTEM"]).read_bytes()
        self.assertNotEqual(self.install(ok=False).returncode, 0)
        self.assertEqual(Path(self.env["GIT_CONFIG_GLOBAL"]).read_bytes(), before)
        self.assertEqual(Path(self.env["GIT_CONFIG_SYSTEM"]).read_bytes(), system_before)
        self.assertEqual(self.run_git("config", "--get", "core.hooksPath", cwd=other).stdout.strip(), b"conditional-system-hooks")

    def test_registry_and_filter_failures(self):
        registry = self.target / "known-ai-emails"
        registry.unlink()
        self.assertEqual(self.filter(f"Subject\n\n{AI}\n".encode()), b"Subject\n\n")
        (self.target / "policy").write_text("known-ai\n")
        result = self.run_git("commit", "--allow-empty", "-m", "Subject", ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(list((self.repo / ".git").glob("*.authorship-guard.*")))

    def test_new_repository_initialization_preserves_template_hooks(self):
        template = self.root / "template"
        (template / "hooks").mkdir(parents=True)
        native = template / "hooks/reference-transaction"
        native.write_text('#!/bin/sh\nprintf "%s\\n" "$1" >> "$GIT_DIR/init-hook-states"\n')
        native.chmod(0o755)
        for bare in (False, True):
            destination = self.root / ("new bare.git" if bare else "new working repository")
            options = ["--bare"] if bare else []
            self.run_git("init", "-q", f"--template={template.as_posix()}", *options, destination.as_posix())
            gitdir = destination if bare else destination / ".git"
            states = (gitdir / "init-hook-states").read_text().splitlines()
            self.assertIn(states, (["prepared", "committed"], ["preparing", "prepared", "committed"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
