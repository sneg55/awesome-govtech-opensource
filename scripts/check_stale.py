import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

STALE_DAYS = 365
GONE_STATUSES = {404, 410, 451}
REPO_LINK = re.compile(r"^\s*- \[[^\]]+\]\(https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)/?(?:#readme)?\)")


def fetch(slug, token):
    request = urllib.request.Request(f"https://api.github.com/repos/{slug}")
    request.add_header("Accept", "application/vnd.github+json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def assess(slug, token, now):
    try:
        repo = fetch(slug, token)
    except urllib.error.HTTPError as error:
        return f"HTTP {error.code}", error.code in GONE_STATUSES
    if repo["archived"]:
        return "archived", True
    pushed = datetime.fromisoformat(repo["pushed_at"].replace("Z", "+00:00"))
    idle_days = (now - pushed).days
    if idle_days > STALE_DAYS:
        return f"no push in {idle_days} days", True
    return None, False


def prune(path, lines, removable):
    kept = [line for line in lines if not ((m := REPO_LINK.match(line)) and m.group(1) in removable)]
    with open(path, "w") as handle:
        handle.writelines(kept)


def write_report(report_path, removed, kept):
    repo = os.environ.get("GITHUB_REPOSITORY", "sneg55/awesome-govtech-opensource")
    criteria = f"https://github.com/{repo}/blob/main/contributing.md#inclusion-criteria"
    out = [f"The scheduled health check flagged these entries as no longer meeting the [inclusion criteria]({criteria}), so this pull request removes them.", ""]
    out += [f"- [{slug}](https://github.com/{slug}): {reason}" for slug, reason in removed]
    if kept:
        out += ["", "Also flagged but left in place, since the error may be transient:", ""]
        out += [f"- [{slug}](https://github.com/{slug}): {reason}" for slug, reason in kept]
    with open(report_path, "w") as handle:
        handle.write("\n".join(out) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", default="readme.md")
    parser.add_argument("--prune-report")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN", "")
    now = datetime.now(timezone.utc)
    with open(args.path) as handle:
        lines = handle.readlines()
    slugs = [m.group(1) for line in lines if (m := REPO_LINK.match(line))]

    removed, kept = [], []
    for slug in slugs:
        reason, removable = assess(slug, token, now)
        if reason:
            (removed if removable else kept).append((slug, reason))

    print(f"checked {len(slugs)} repositories")
    for slug, reason in removed + kept:
        print(f"{slug}: {reason}")

    if args.prune_report and removed:
        prune(args.path, lines, {slug for slug, _ in removed})
        write_report(args.prune_report, removed, kept)
        print(f"removed {len(removed)} entries from {args.path}")

    return 1 if removed or kept else 0


if __name__ == "__main__":
    sys.exit(main())
