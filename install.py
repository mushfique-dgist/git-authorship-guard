import argparse
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


HOOKS = (
    "applypatch-msg", "pre-applypatch", "post-applypatch", "pre-commit",
    "pre-merge-commit", "prepare-commit-msg", "commit-msg", "post-commit",
    "pre-rebase", "post-checkout", "post-merge", "pre-push", "pre-receive",
    "update", "proc-receive", "post-receive", "post-update",
    "reference-transaction", "push-to-checkout", "pre-auto-gc", "post-rewrite",
    "sendemail-validate", "fsmonitor-watchman", "p4-changelist",
    "p4-prepare-changelist", "p4-post-changelist", "p4-pre-submit",
    "post-index-change",
)
OWNER = "git-authorship-guard-v1\n"


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False)


def config_files():
    if os.environ.get("GIT_CONFIG_GLOBAL"):
        return [Path(os.environ["GIT_CONFIG_GLOBAL"])]
    xdg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return [Path.home() / ".gitconfig", xdg / "git" / "config"]


def install(target, policy):
    target = target.expanduser().resolve()
    hooks = target / "hooks"
    conditional = git("config", "--includes", "--show-scope", "--name-only", "--get-regexp",
                      r"^includeif\..*\.path$")
    if conditional.returncode not in (0, 1):
        raise RuntimeError("cannot inspect conditional global configuration")
    if any(line.startswith(("system\t", "global\t")) for line in conditional.stdout.splitlines()):
        raise RuntimeError("conditional global or system includes require manual hook review; no changes made")
    configured = git("config", "--global", "--includes", "--get-all", "core.hooksPath")
    if configured.returncode not in (0, 1):
        raise RuntimeError("cannot read global core.hooksPath")
    values = configured.stdout.splitlines()
    if not values:
        inherited = git("config", "--includes", "--show-scope", "--get-all", "core.hooksPath")
        if inherited.returncode not in (0, 1):
            raise RuntimeError("cannot read inherited core.hooksPath")
        values = [line.split("\t", 1)[1] for line in inherited.stdout.splitlines()
                  if line.startswith("system\t")]
    if values and (len(values) != 1 or
                   Path(values[0]).expanduser().resolve() != hooks):
        raise RuntimeError("a different global or system core.hooksPath is configured; no changes made")
    marker = target / ".owner"
    if target.exists() and (not marker.is_file() or marker.read_text() != OWNER):
        raise RuntimeError("the target is not an owned installation; no changes made")
    source = Path(__file__).resolve().parent
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    hooks.mkdir(exist_ok=True)
    backups = []
    if not values:
        backup_dir = target / "backups"
        backup_dir.mkdir(exist_ok=True, mode=0o700)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        for index, config in enumerate(config_files()):
            if config.is_file():
                backup = backup_dir / f"{stamp}-{index}.config"
                shutil.copyfile(config, backup)
                backup.chmod(0o600)
                backups.append(str(backup))
    files = {name: (source / name).read_bytes()
             for name in ("dispatch", "filter.awk", "known-ai-emails")}
    files.update({".owner": OWNER.encode(), "policy": (policy + "\n").encode()})
    wrapper = '#!/bin/sh\nexec "$(dirname -- "$0")/../dispatch" "{hook}" "$@"\n'
    files.update({f"hooks/{hook}": wrapper.format(hook=hook).encode() for hook in HOOKS})
    for name, data in files.items():
        destination = target / name
        descriptor, temporary = tempfile.mkstemp(prefix=".install-", dir=destination.parent)
        try:
            with os.fdopen(descriptor, "wb") as output:
                output.write(data)
            os.chmod(temporary, 0o755 if name == "dispatch" or name.startswith("hooks/") else 0o600)
            os.replace(temporary, destination)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    result = git("config", "--global", "--replace-all", "core.hooksPath", hooks.as_posix())
    if result.returncode:
        raise RuntimeError("runtime copied, but setting global core.hooksPath failed")
    return {"target": str(target), "policy": policy, "backups": backups}


def main():
    parser = argparse.ArgumentParser(description="Install the Git coauthor trailer filter.")
    parser.add_argument("--target", type=Path, default=Path.home() / ".config/git/authorship-guard")
    parser.add_argument("--policy", choices=("all", "known-ai"), default="known-ai")
    args = parser.parse_args()
    try:
        print(json.dumps(install(args.target, args.policy)))
    except (OSError, RuntimeError) as error:
        parser.exit(1, f"authorship-guard: {error}\n")


if __name__ == "__main__":
    main()
