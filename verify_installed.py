import json
import os
from pathlib import Path
import subprocess
import tempfile


EXPECTED = Path.home() / ".config/git/authorship-guard/hooks"


def main():
    environment = os.environ.copy()
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
        environment.pop(name, None)
    environment.update({"GIT_TERMINAL_PROMPT": "0", "GIT_EDITOR": "true"})
    with tempfile.TemporaryDirectory(prefix="installed authorship guard ") as directory:
        repository = Path(directory)

        def git(*arguments, success=True):
            result = subprocess.run(
                ["git", "-C", str(repository), *arguments],
                env=environment, capture_output=True, check=False,
            )
            if success and result.returncode:
                raise RuntimeError(result.stderr.decode(errors="replace"))
            return result

        git("init", "-q")
        effective = git("config", "--get", "core.hooksPath").stdout.decode().strip()
        assert Path(effective).resolve() == EXPECTED.resolve(), effective
        policy = (EXPECTED.parent / "policy").read_text().strip()
        assert policy in ("all", "known-ai"), policy
        hooks = repository / ".git/hooks"
        hooks.mkdir(parents=True, exist_ok=True)
        marker = repository / "preserved-precommit"
        native = hooks / "pre-commit"
        native.write_bytes(b'#!/bin/sh\nprintf checked > preserved-precommit\n')
        native.chmod(0o755)
        retained = "Co-authored-by: Future Agent <unknown@future.invalid>\nCo-authored-by: Human <human@example.invalid>\nCo-authored-by: Claude Martin <claude.martin@example.invalid>"
        message = "Installed guard proof\n\nCo-authored-by: Claude <noreply@anthropic.com>\n" + retained
        expected_body = ("Installed guard proof\n\n" + retained + "\n").encode() if policy == "known-ai" else b"Installed guard proof\n"
        proofs = []
        for operation, arguments in (
            ("ordinary commit", ()),
            ("amend", ("--amend",)),
            ("no-verify initial message", ("--no-verify",)),
        ):
            git("-c", "commit.gpgSign=false", "commit", "--allow-empty", "-q", "-m", message, *arguments)
            body = git("cat-file", "commit", "HEAD").stdout.split(b"\n\n", 1)[1]
            assert body == expected_body, body
            proofs.append(operation)
        assert marker.read_bytes() == b"checked"
        head = git("rev-parse", "HEAD").stdout.strip()
        native.write_bytes(b"#!/bin/sh\nexit 19\n")
        failed = git("-c", "commit.gpgSign=false", "commit", "--allow-empty", "-q", "-m", "Must fail", success=False)
        assert failed.returncode != 0
        assert git("rev-parse", "HEAD").stdout.strip() == head
        proofs.append("preserved repository validation and rejection")
        proofs.append("known AI removed and human identities preserved" if policy == "known-ai" else "all coauthor records removed")
        print(json.dumps({
            "effective_hooks_path": effective,
            "policy": policy,
            "git_version": git("--version").stdout.decode().strip(),
            "passed": proofs,
            "scope": "Disposable repository inheriting the real Windows user Git configuration. No network or existing repository changes.",
        }, indent=2))


if __name__ == "__main__":
    main()
