"""Build the activity cards from the GitHub API, one source for every number."""
import datetime
import json
import os
import urllib.request

LOGIN = os.environ["LOGIN"]
QUERY = """
query($login: String!, $merged: String!, $prs: String!, $issues: String!) {
  user(login: $login) {
    contributionsCollection { contributionCalendar { totalContributions } }
  }
  merged: search(query: $merged, type: ISSUE) { issueCount }
  prs: search(query: $prs, type: ISSUE) { issueCount }
  issues: search(query: $issues, type: ISSUE) { issueCount }
}
"""


def fetch():
    base = f"author:{LOGIN} is:public"
    body = {"query": QUERY, "variables": {
        "login": LOGIN,
        "merged": f"{base} is:pr is:merged",
        "prs": f"{base} is:pr",
        "issues": f"{base} is:issue",
    }}
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"bearer {os.environ['GH_TOKEN']}"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        reply = json.load(response)
    if reply.get("errors"):
        raise SystemExit(reply["errors"])
    data = reply["data"]
    calendar = data["user"]["contributionsCollection"]["contributionCalendar"]
    return [calendar["totalContributions"], data["prs"]["issueCount"],
            data["merged"]["issueCount"], data["issues"]["issueCount"]]


HIDE_PARTS = [p for p in os.environ.get("HIDE_PARTS", "").lower().split(",") if p]
ACTIVITY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar { totalContributions weeks { contributionDays { date weekday contributionLevel } } }
      totalCommitContributions totalIssueContributions
      totalPullRequestContributions totalPullRequestReviewContributions
      commitContributionsByRepository(maxRepositories: 100) { repository { nameWithOwner isPrivate } }
      pullRequestContributionsByRepository(maxRepositories: 100) { repository { nameWithOwner isPrivate } }
      issueContributionsByRepository(maxRepositories: 100) { repository { nameWithOwner isPrivate } }
    }
  }
}
"""
LEVELS = {"NONE": "#161b22", "FIRST_QUARTILE": "#0e4429", "SECOND_QUARTILE": "#006d32",
          "THIRD_QUARTILE": "#26a641", "FOURTH_QUARTILE": "#39d353"}
MONTHS = "Янв Фев Мар Апр Май Июн Июл Авг Сен Окт Ноя Дек".split()


def activity():
    """Contribution map: calendar, repositories and the split by contribution type."""
    body = {"query": ACTIVITY, "variables": {"login": LOGIN}}
    request = urllib.request.Request("https://api.github.com/graphql", data=json.dumps(body).encode(),
                                     headers={"Authorization": f"bearer {os.environ['GH_TOKEN']}"})
    with urllib.request.urlopen(request, timeout=60) as response:
        reply = json.load(response)
    if reply.get("errors"):
        raise SystemExit(reply["errors"])
    data = reply["data"]["user"]["contributionsCollection"]
    calendar = data["contributionCalendar"]

    def text(x, y, value, color="#e6edf3", size=12, anchor="start"):
        return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}">{value}</text>'

    out = [text(16, 26, f"Вклады за последний год: {calendar['totalContributions']}", size=16)]
    month, label_x = None, -100
    for i, week in enumerate(calendar["weeks"]):
        x = 52 + i * 14
        current = int(week["contributionDays"][0]["date"][5:7])
        if current != month:
            if month is not None and x - label_x > 28:
                out.append(text(x, 52, MONTHS[current - 1]))
                label_x = x
            month = current
        for day in week["contributionDays"]:
            out.append(f'<rect x="{x}" y="{60 + day["weekday"] * 14}" width="11" height="11" rx="2" '
                       f'fill="{LEVELS[day["contributionLevel"]]}"/>')
    out += [text(16, y, name, "#8b949e") for y, name in ((83, "Пн"), (111, "Ср"), (139, "Пт"))]
    out.append('<path d="M16 176H784M420 192V388" stroke="#30363d"/>')

    repos = {}
    for kind in ("commit", "pullRequest", "issue"):
        for item in data[f"{kind}ContributionsByRepository"]:
            repo = item["repository"]
            if not repo["isPrivate"] and not any(part in repo["nameWithOwner"].lower() for part in HIDE_PARTS):
                repos[repo["nameWithOwner"]] = None
    names = list(repos)
    out.append(text(24, 214, "Участие в репозиториях", size=14))
    out += [text(24, 242 + i * 22, name, "#58a6ff", 13) for i, name in enumerate(names[:4])]
    if len(names) > 4:
        out.append(text(24, 242 + 4 * 22, f"и ещё {len(names) - 4}", "#8b949e", 13))

    values = [data["totalPullRequestReviewContributions"], data["totalIssueContributions"],
              data["totalPullRequestContributions"], data["totalCommitContributions"]]
    total, top = sum(values) or 1, max(values) or 1
    cx, cy, radius = 600, 288, 70
    axes = ((0, -1), (1, 0), (0, 1), (-1, 0))
    points = " ".join(f"{cx + dx * radius * v / top:.0f},{cy + dy * radius * v / top:.0f}"
                      for (dx, dy), v in zip(axes, values))
    out.append(f'<path d="M{cx - radius} {cy}H{cx + radius}M{cx} {cy - radius}V{cy + radius}" stroke="#39d353" stroke-width="2"/>')
    out.append(f'<polygon points="{points}" fill="#39d353" fill-opacity="0.45" stroke="#39d353"/>')
    places = ((cx, cy - radius - 24, "middle"), (cx + radius + 12, cy - 4, "start"),
              (cx, cy + radius + 18, "middle"), (cx - radius - 12, cy - 4, "end"))
    for (x, y, anchor), value, name in zip(places, values, ("Code review", "Issues", "Pull requests", "Commits")):
        out.append(text(x, y, f"{round(100 * value / total)}%", anchor=anchor))
        out.append(text(x, y + 16, name, "#8b949e", anchor=anchor))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400">'
            '<rect width="800" height="400" rx="8" fill="#0d1117" stroke="#30363d"/>'
            "<g font-family=\"'Segoe UI', Roboto, Helvetica, Arial, sans-serif\">" + "".join(out) + "</g></svg>\n")


def card(values, labels, footer):
    cells = "".join(
        f'<text x="{100 + i * 200}" y="70" font-size="38" font-weight="700" fill="#ffd23f">{value}</text>'
        f'<text x="{100 + i * 200}" y="102" font-size="15" fill="#ffffff">{label}</text>'
        for i, (value, label) in enumerate(zip(values, labels))
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 150">'
        '<rect width="800" height="150" rx="12" fill="#0d1b2a"/>'
        "<g font-family=\"'Segoe UI', Roboto, Helvetica, Arial, sans-serif\" text-anchor=\"middle\">"
        f'{cells}<text x="400" y="132" font-size="12" fill="#c9d6df">{footer}</text></g></svg>\n'
    )


values = fetch()
today = datetime.datetime.now(datetime.timezone.utc).strftime("%d.%m.%Y")
cards = {
    "assets/stats.svg": (["вклады за год", "pull requests", "принятые PR", "issues"],
                         f"Только публичные репозитории · обновлено {today}"),
    "assets/stats.en.svg": (["contributions, last year", "pull requests", "merged PRs", "issues"],
                            f"Public repositories only · updated {today}"),
}
for path, (labels, footer) in cards.items():
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write(card(values, labels, footer))
with open("assets/activity.svg", "w", encoding="utf-8", newline="\n") as file:
    file.write(activity())
print(values)
