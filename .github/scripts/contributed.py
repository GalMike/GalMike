"""Rebuild the contributed-repositories block of a README between the markers."""
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

LOGIN = os.environ.get("LOGIN", "GalMike")
HIDDEN = set(filter(None, os.environ.get("HIDDEN", "").split(",")))
START, END = "<!-- CONTRIBUTED_REPOS_START -->", "<!-- CONTRIBUTED_REPOS_END -->"
QUERY = """
query($q: String!, $after: String) {
  search(query: $q, type: ISSUE, first: 100, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes {
      ... on PullRequest { __typename state repository { ...repo } }
      ... on Issue { __typename repository { ...repo } }
    }
  }
}
fragment repo on Repository {
  nameWithOwner url description stargazerCount primaryLanguage { name }
}
"""


def token():
    return os.environ.get("GH_TOKEN") or subprocess.check_output(["gh", "auth", "token"], text=True).strip()


def search():
    after, auth = None, token()
    while True:
        body = {"query": QUERY, "variables": {"q": f"author:{LOGIN} is:public -user:{LOGIN}", "after": after}}
        request = urllib.request.Request("https://api.github.com/graphql", data=json.dumps(body).encode(),
                                         headers={"Authorization": f"bearer {auth}"})
        with urllib.request.urlopen(request, timeout=60) as response:
            reply = json.load(response)
        if reply.get("errors"):
            raise SystemExit(reply["errors"])
        page = reply["data"]["search"]
        yield from page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return
        after = page["pageInfo"]["endCursor"]


def is_contributor(name, auth):
    """True if LOGIN is in the repository's contributors list."""
    page = 1
    while True:
        request = urllib.request.Request(f"https://api.github.com/repos/{name}/contributors?per_page=100&page={page}",
                                         headers={"Authorization": f"bearer {auth}"})
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
        people = json.loads(body) if body else []
        if any(p.get("login", "").lower() == LOGIN.lower() for p in people):
            return True
        if len(people) < 100:
            return False
        page += 1


def cell(text, limit=60):
    text = " ".join((text or "Без описания").split())
    if len(text) > limit:
        text = text[:limit].rstrip() + "..."
    return text.replace("|", "\\|").replace("<", "&lt;")


def block():
    repos = {}
    for node in search():
        if not node or node["repository"]["nameWithOwner"] in HIDDEN:
            continue
        repo = node["repository"]
        row = repos.setdefault(repo["nameWithOwner"], {"repo": repo, "pr": 0, "merged": 0, "issue": 0})
        if node["__typename"] == "Issue":
            row["issue"] += 1
        else:
            row["pr"] += 1
            row["merged"] += node["state"] == "MERGED"
    auth = token()
    inside = {name for name in repos if is_contributor(name, auth)}
    order = sorted(repos.values(), key=lambda r: (-r["merged"], -r["pr"], -r["issue"], -r["repo"]["stargazerCount"]))
    badge = urllib.parse.quote(f"{len(inside)} проектах")
    lines = [f"![Контрибьютор](https://img.shields.io/badge/{urllib.parse.quote('контрибьютор в')}-{badge}-blue)", ""]
    lines += table([r for r in order if r["repo"]["nameWithOwner"] in inside])
    return "\n".join(lines)


def table(rows):
    lines = ["| Репозиторий | Описание | ⭐ | Язык |",
             "|---|---|--:|---|"]
    for row in rows:
        repo = row["repo"]
        lines.append(f"| [{repo['nameWithOwner']}]({repo['url']}) | {cell(repo['description'])} | "
                     f"{repo['stargazerCount']} | {(repo['primaryLanguage'] or {}).get('name', '—')} |")
    return lines


path = sys.argv[1] if len(sys.argv) > 1 else "README.md"
with open(path, encoding="utf-8") as file:
    text = file.read()
if START not in text or END not in text:
    print(f"{path}: no markers, skipped")
    raise SystemExit
head, rest = text.split(START, 1)
tail = rest.split(END, 1)[1]
with open(path, "w", encoding="utf-8", newline="\n") as file:
    file.write(f"{head}{START}\n\n{block()}\n\n{END}{tail}")
