#!/usr/bin/env python3
"""Generate Swiss Brutalist technical blueprint SVGs for @jlsrngo profile README.

Zero third-party dependencies (Python 3 stdlib only).
Can fetch live data directly from the GitHub GraphQL API using GITHUB_TOKEN,
or read a local JSON snapshot passed via --input <file.json>.
"""

import argparse
import base64
import datetime
import json
import os
import sys
import urllib.error
import urllib.request
from xml.sax.saxutils import escape as xml_escape

USERNAME = os.environ.get("GITHUB_PROFILE_USER", "jlsrngo")
NEXT_API_URL = os.environ.get(
    "NEXT_CONTRIBUTIONS_API",
    "https://portofolio-nextjs-neon.vercel.app/api/github/contributions",
)
AVATAR_FALLBACK_URL = f"https://github.com/{USERNAME}.png?size=256"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
OUT_DIR = os.path.join(REPO_ROOT, "assets")

# Exact geometric emblem path from jlsrngo/Next/public/icon.svg
LOGO_PATH = (
    "M301.49 0c166.53,0.14 301.49,135.18 301.49,301.74 "
    "0,166.65 -135.1,301.74 -301.74,301.74 -160.78,0 -292.18,-125.76 -301.23,-284.28 "
    "11.64,72.55 74.52,127.99 150.36,127.99 84.11,0 152.3,-68.19 152.3,-152.3 "
    "0,-98.13 -1.17,-196.62 -1.17,-294.89z"
    "m-225.62 230.15c41.9,0 75.86,33.97 75.86,75.86 "
    "0,41.9 -33.97,75.86 -75.86,75.86 -41.9,0 -75.86,-33.97 -75.86,-75.86 "
    "0,-41.9 33.97,-75.86 75.86,-75.86z"
)

THEMES = {
    "light": {
        "bg": "#f2f1ee",
        "bg_raised": "#faf9f7",
        "bg_sunken": "#e9e8e4",
        "ink": "#101014",
        "ink_strong": "#000000",
        "muted": "#5a5a60",
        "faint": "#87878d",
        "line": "#7d7d82",
        "line_soft": "#c8c7c2",
        "line_strong": "#101014",
        "grid": "#e2e1dc",
        "invert_bg": "#101014",
        "invert_fg": "#f2f1ee",
        "bar": ["#101014", "#36373e", "#5b5c63", "#808188", "#a4a5ab", "#c8c7c2"],
        "heat": {
            "NONE": "#e6e5e0",
            "FIRST_QUARTILE": "#c1c0bc",
            "SECOND_QUARTILE": "#8d8d91",
            "THIRD_QUARTILE": "#4e4f55",
            "FOURTH_QUARTILE": "#101014",
        },
    },
    "dark": {
        "bg": "#121316",
        "bg_raised": "#101014",
        "bg_sunken": "#09090b",
        "ink": "#f2f1ee",
        "ink_strong": "#ffffff",
        "muted": "#a1a1a8",
        "faint": "#6d6d74",
        "line": "#52535a",
        "line_soft": "#2b2c32",
        "line_strong": "#e5e5e7",
        "grid": "#1c1d22",
        "invert_bg": "#f2f1ee",
        "invert_fg": "#0b0b0c",
        "bar": ["#f2f1ee", "#c8c8cc", "#9d9ea4", "#73747b", "#505158", "#35363d"],
        "heat": {
            "NONE": "#1b1c21",
            "FIRST_QUARTILE": "#383942",
            "SECOND_QUARTILE": "#686973",
            "THIRD_QUARTILE": "#b0b0b8",
            "FOURTH_QUARTILE": "#f2f1ee",
        },
    },
}

FONT_MONO = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
FONT_SANS = "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
FONT_SERIF = "'Instrument Serif', Georgia, 'Times New Roman', serif"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    avatarUrl(size: 256)
    repositories(privacy: PUBLIC, ownerAffiliations: OWNER, isFork: false, first: 100) {
      totalCount
      nodes {
        name
        primaryLanguage { name }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

MONTH_ABBR = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def fetch_live_data(username: str) -> dict:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN or GH_TOKEN environment variable is required for live fetch.")

    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "jlsrngo-profile-svg-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")
    return data


LEVEL_INT_TO_NAME = {
    0: "NONE",
    1: "FIRST_QUARTILE",
    2: "SECOND_QUARTILE",
    3: "THIRD_QUARTILE",
    4: "FOURTH_QUARTILE",
}


def fetch_from_next_api(url: str) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "jlsrngo-profile-svg-generator",
            "Accept": "application/json",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def compute_streaks(days: list[dict]) -> tuple[int, int]:
    longest_streak = 0
    run = 0
    for d in days:
        if d.get("contributionCount", 0) > 0:
            run += 1
            if run > longest_streak:
                longest_streak = run
        else:
            run = 0

    current_streak = 0
    for d in reversed(days):
        if d.get("contributionCount", 0) > 0:
            current_streak += 1
        elif current_streak == 0 and days and d is days[-1]:
            continue
        else:
            break
    return current_streak, longest_streak


def normalize_next_stats(data: dict) -> dict:
    raw_weeks = data.get("weeks", [])
    weeks = []
    for week in raw_weeks:
        if isinstance(week, dict):
            days_in = week.get("contributionDays", [])
        else:
            days_in = week
        norm_days = []
        for d in days_in:
            if "contributionLevel" in d:
                lvl = d["contributionLevel"]
            else:
                lvl = LEVEL_INT_TO_NAME.get(int(d.get("level", 0)), "NONE")
            norm_days.append(
                {
                    "date": d.get("date", ""),
                    "contributionCount": int(d.get("contributionCount", d.get("count", 0))),
                    "contributionLevel": lvl,
                }
            )
        weeks.append({"contributionDays": norm_days})

    all_days = [d for w in weeks for d in w["contributionDays"]]
    current_streak, longest_streak = compute_streaks(all_days)

    langs_raw = [(item["name"], int(item["count"])) for item in data.get("top_languages", []) if item.get("name")]
    langs_raw.sort(key=lambda kv: (-kv[1], kv[0]))
    if len(langs_raw) > 5:
        display_langs = langs_raw[:5] + [("Other", sum(v for _, v in langs_raw[5:]))]
    else:
        display_langs = langs_raw

    return {
        "username": data.get("username", USERNAME),
        "avatar_url": AVATAR_FALLBACK_URL,
        "avatar_data_uri": "",
        "public_repos": int(data.get("total_repos", 0)),
        "total_contributions": int(data.get("total_contributions", 0)),
        "total_commits": int(data.get("total_commits", 0)),
        "prs": int(data.get("total_prs", 0)),
        "issues": int(data.get("total_issues", 0)),
        "longest_streak": longest_streak,
        "current_streak": current_streak,
        "langs": display_langs,
        "total_tagged_repos": sum(v for _, v in langs_raw),
        "weeks": weeks,
        "source_label": "SOURCE: PORTFOLIO API · AUTO-SYNC",
        "updated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
    }


def normalize_stats(raw: dict) -> dict:
    if "data" not in raw and "total_contributions" in raw:
        return normalize_next_stats(raw)
    user = raw["data"]["user"]
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    repos = user["repositories"]

    lang_counts: dict[str, int] = {}
    for node in repos.get("nodes", []):
        lang = (node.get("primaryLanguage") or {}).get("name")
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1

    sorted_langs = sorted(lang_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    if len(sorted_langs) > 5:
        top5 = sorted_langs[:5]
        other_sum = sum(v for _, v in sorted_langs[5:])
        display_langs = top5 + [("Other", other_sum)]
    else:
        display_langs = sorted_langs

    weeks = cal.get("weeks", [])
    total_commits = int(cc.get("totalCommitContributions", 0)) + int(
        cc.get("restrictedContributionsCount", 0)
    )
    total_contribs = int(cal.get("totalContributions", 0))

    # Compute current & longest active streaks from daily calendar
    days = [d for w in weeks for d in w.get("contributionDays", [])]
    longest_streak = 0
    run = 0
    for d in days:
        if d.get("contributionCount", 0) > 0:
            run += 1
            if run > longest_streak:
                longest_streak = run
        else:
            run = 0

    current_streak = 0
    for d in reversed(days):
        if d.get("contributionCount", 0) > 0:
            current_streak += 1
        elif current_streak == 0 and d == days[-1]:
            # Allow today to still be 0 without breaking yesterday's streak
            continue
        else:
            break

    return {
        "username": user.get("login", USERNAME),
        "avatar_url": user.get("avatarUrl", ""),
        "avatar_data_uri": "",
        "public_repos": int(repos.get("totalCount", 0)),
        "total_contributions": total_contribs,
        "total_commits": total_commits,
        "prs": int(cc.get("totalPullRequestContributions", 0)),
        "issues": int(cc.get("totalIssueContributions", 0)),
        "longest_streak": longest_streak,
        "current_streak": current_streak,
        "langs": display_langs,
        "total_tagged_repos": sum(lang_counts.values()),
        "weeks": weeks,
        "updated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
    }


def crosshair(x: float, y: float, color: str, size: int = 4) -> str:
    return (
        f'<line x1="{x - size}" y1="{y}" x2="{x + size}" y2="{y}" stroke="{color}" stroke-width="1"/>'
        f'<line x1="{x}" y1="{y - size}" x2="{x}" y2="{y + size}" stroke="{color}" stroke-width="1"/>'
    )


def ruler_vertical(x_right: int, y_start: int, y_end: int, t: dict, active_pct: int | None = None) -> str:
    parts = []
    ruler_w = 52
    x_left = x_right - ruler_w
    parts.append(
        f'<line x1="{x_left}" y1="{y_start}" x2="{x_left}" y2="{y_end}" stroke="{t["line"]}" stroke-width="1"/>'
    )
    steps = 20
    pad = 14
    span = (y_end - y_start) - pad * 2
    for i in range(steps + 1):
        val = i * 5
        y = y_start + pad + (span * i / steps)
        is_major = val % 10 == 0
        tick_w = 13 if is_major else 6
        stroke = t["ink_strong"] if is_major else t["faint"]
        parts.append(
            f'<line x1="{x_right - 6 - tick_w}" y1="{y:.1f}" x2="{x_right - 6}" y2="{y:.1f}" stroke="{stroke}" stroke-width="1"/>'
        )
        if is_major and val % 20 == 0:
            parts.append(
                f'<text x="{x_right - 23}" y="{y + 2.5:.1f}" text-anchor="end" '
                f'font-family="{FONT_MONO}" font-size="8" font-weight="600" fill="{t["muted"]}">{val:02d}</text>'
            )
    if active_pct is not None:
        ay = y_start + pad + (span * active_pct / 100.0)
        # Keep active percentage badge cleanly inside the ruler column so it never hits crosshairs
        parts.append(
            f'<rect x="{x_left + 4}" y="{ay - 8:.1f}" width="38" height="16" '
            f'fill="{t["bg"]}" stroke="{t["line_strong"]}" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{x_left + 23}" y="{ay + 3:.1f}" text-anchor="middle" '
            f'font-family="{FONT_MONO}" font-size="8" font-weight="700" fill="{t["ink_strong"]}">{active_pct:03d}%</text>'
        )
        parts.append(
            f'<line x1="{x_right - 9}" y1="{ay:.1f}" x2="{x_right - 3}" y2="{ay:.1f}" stroke="{t["ink_strong"]}" stroke-width="2"/>'
        )
    return "\n  ".join(parts)


def grid_defs(t: dict, prefix: str) -> str:
    return f"""<defs>
    <pattern id="{prefix}-micro" width="24" height="24" patternUnits="userSpaceOnUse">
      <path d="M 24 0 L 0 0 0 24" fill="none" stroke="{t['grid']}" stroke-width="1"/>
    </pattern>
    <pattern id="{prefix}-major" width="96" height="96" patternUnits="userSpaceOnUse">
      <rect width="96" height="96" fill="url(#{prefix}-micro)"/>
      <path d="M 96 0 L 0 0 0 96" fill="none" stroke="{t['grid']}" stroke-width="1.2"/>
    </pattern>
  </defs>"""


def make_hero(mode: str, t: dict, stats: dict) -> str:
    w, h = 920, 290
    ruler_x_left = w - 52
    rev = stats["updated_utc"][:7].replace("-", ".")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Julio Siringoringo — Full Stack &amp; Systems Developer">
  {grid_defs(t, f"hero-{mode}")}
  <rect x="0" y="0" width="{w}" height="{h}" fill="{t['bg']}"/>
  <rect x="0" y="0" width="{ruler_x_left}" height="{h}" fill="url(#hero-{mode}-major)"/>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="none" stroke="{t['line_strong']}" stroke-width="1"/>

  <!-- Top Telemetry Bar -->
  <rect x="1" y="1" width="{ruler_x_left - 1}" height="32" fill="{t['bg_raised']}"/>
  <line x1="0" y1="33" x2="{ruler_x_left}" y2="33" stroke="{t['line']}" stroke-width="1"/>

  <rect x="18" y="12" width="8" height="8" fill="{t['invert_bg']}"/>
  <text x="34" y="20" font-family="{FONT_MONO}" font-size="10" font-weight="700" letter-spacing="1.2" fill="{t['ink_strong']}">DOC // PROFILE.README</text>

  <line x1="210" y1="1" x2="210" y2="33" stroke="{t['line_soft']}" stroke-width="1"/>
  <text x="226" y="20" font-family="{FONT_MONO}" font-size="10" letter-spacing="0.8" fill="{t['muted']}">HANDLE // @{xml_escape(stats['username'])}</text>

  <line x1="396" y1="1" x2="396" y2="33" stroke="{t['line_soft']}" stroke-width="1"/>
  <text x="412" y="20" font-family="{FONT_MONO}" font-size="10" letter-spacing="0.8" fill="{t['muted']}">LOC // INDONESIA</text>

  <line x1="566" y1="1" x2="566" y2="33" stroke="{t['line_soft']}" stroke-width="1"/>
  <rect x="582" y="13" width="6" height="6" fill="{t['ink_strong']}"/>
  <text x="596" y="20" font-family="{FONT_MONO}" font-size="10" font-weight="600" letter-spacing="0.8" fill="{t['ink']}">STATUS // OPEN TO OPPORTUNITIES</text>

  <!-- Right Technical Ruler -->
  <rect x="{ruler_x_left}" y="1" width="51" height="{h - 2}" fill="{t['bg_raised']}"/>
  {ruler_vertical(w - 1, 1, h - 1, t, active_pct=15)}

  <!-- Subtle Geometric Watermark -->
  <g transform="translate(650, 56) scale(0.28)" opacity="0.06">
    <path d="{LOGO_PATH}" fill="{t['ink_strong']}" fill-rule="evenodd"/>
  </g>

  <!-- Left Profile Photo Cell -->
  {f'''<rect x="34" y="64" width="76" height="76" fill="{t['bg_raised']}" stroke="{t['line_strong']}" stroke-width="1"/>
  <image href="{stats['avatar_data_uri']}" x="35" y="65" width="74" height="74" preserveAspectRatio="xMidYMid slice"/>
  <text x="72" y="156" text-anchor="middle" font-family="{FONT_MONO}" font-size="8" letter-spacing="0.8" fill="{t['faint']}">FIG.01 / AVATAR</text>''' if stats.get('avatar_data_uri') else f'''<rect x="34" y="66" width="68" height="68" fill="{t['bg_raised']}" stroke="{t['line']}" stroke-width="1"/>
  <g transform="translate(46, 78) scale(0.073)">
    <path d="{LOGO_PATH}" fill="{t['ink_strong']}" fill-rule="evenodd"/>
  </g>
  <text x="68" y="150" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.2" letter-spacing="0.8" fill="{t['faint']}">FIG.01 / MARK</text>'''}

  <!-- Editorial Title Block -->
  <text x="134" y="84" font-family="{FONT_MONO}" font-size="10" font-weight="600" letter-spacing="2" fill="{t['muted']}">FULL STACK &amp; SYSTEMS DEVELOPER</text>
  <text x="132" y="142" font-family="{FONT_SERIF}" font-size="60" font-weight="400" letter-spacing="-0.5" fill="{t['ink_strong']}">Julio Siringoringo</text>
  <text x="134" y="176" font-family="{FONT_SANS}" font-size="13.5" fill="{t['muted']}">Likes building things that run fast and stay local — from AI desktop</text>
  <text x="134" y="196" font-family="{FONT_SANS}" font-size="13.5" fill="{t['muted']}">apps and Rust tools to clean, no-nonsense web apps.</text>

  <!-- Spec Tags Strip -->
  <g transform="translate(34, 224)">
    <rect x="0" y="0" width="68" height="24" fill="{t['invert_bg']}"/>
    <text x="34" y="15.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="1" fill="{t['invert_fg']}">RUST</text>

    <rect x="78" y="0" width="110" height="24" fill="{t['bg_raised']}" stroke="{t['line']}" stroke-width="1"/>
    <text x="133" y="15.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1" fill="{t['ink']}">TYPESCRIPT</text>

    <rect x="198" y="0" width="84" height="24" fill="{t['bg_raised']}" stroke="{t['line']}" stroke-width="1"/>
    <text x="240" y="15.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1" fill="{t['ink']}">PYTHON</text>

    <rect x="292" y="0" width="136" height="24" fill="{t['bg_raised']}" stroke="{t['line']}" stroke-width="1"/>
    <text x="360" y="15.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1" fill="{t['ink']}">LOCAL-FIRST AI</text>

    <rect x="438" y="0" width="126" height="24" fill="{t['bg_raised']}" stroke="{t['line']}" stroke-width="1"/>
    <text x="501" y="15.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1" fill="{t['ink']}">REACT / AXUM</text>

    <text x="802" y="15.5" text-anchor="end" font-family="{FONT_MONO}" font-size="9" letter-spacing="0.8" fill="{t['faint']}">REV // {rev}</text>
  </g>

  <!-- Registration Crosshairs -->
  {crosshair(12, 46, t['line_strong'], 4)}
  {crosshair(ruler_x_left - 12, 46, t['line_strong'], 4)}
  {crosshair(12, h - 12, t['line_strong'], 4)}
  {crosshair(ruler_x_left - 12, h - 12, t['line_strong'], 4)}

  <!-- Bottom Margin Line -->
  <line x1="0" y1="266" x2="{ruler_x_left}" y2="266" stroke="{t['line_soft']}" stroke-width="1"/>
  <text x="34" y="281" font-family="{FONT_MONO}" font-size="8.5" letter-spacing="1.2" fill="{t['faint']}">SCALE 1:1  ·  GRID 24PX  ·  RADIUS 0PX</text>
  <text x="{ruler_x_left - 24}" y="281" text-anchor="end" font-family="{FONT_MONO}" font-size="8.5" letter-spacing="1.2" fill="{t['faint']}">JLSRNGO.COM  ·  GITHUB.COM/JLSRNGO</text>
</svg>"""


def make_heatmap(t: dict, stats: dict, inner_w: int, top_y: int) -> str:
    weeks = stats.get("weeks", [])
    if not weeks:
        return ""

    # Show up to the latest 53 weeks cleanly aligned
    weeks = weeks[-53:]
    n_weeks = len(weeks)
    label_left = 44
    pad_right = 20
    avail_w = inner_w - label_left - pad_right
    gap = 2.5
    cell = (avail_w - gap * (n_weeks - 1)) / n_weeks
    step = cell + gap
    grid_y = top_y + 38

    parts = [
        f'<text x="20" y="{top_y + 18}" font-family="{FONT_MONO}" font-size="9" font-weight="600" letter-spacing="1" fill="{t["muted"]}">CONTRIBUTION ACTIVITY MAP (52-WEEK LOG)</text>',
        f'<text x="{inner_w - 20}" y="{top_y + 18}" text-anchor="end" font-family="{FONT_MONO}" font-size="8.5" letter-spacing="0.8" fill="{t["faint"]}">STREAK: {stats["current_streak"]}D CUR  ·  {stats["longest_streak"]}D MAX</text>',
    ]

    # Day labels
    for row_idx, label in [(1, "MON"), (3, "WED"), (5, "FRI")]:
        ly = grid_y + row_idx * step + cell * 0.78
        parts.append(
            f'<text x="20" y="{ly:.1f}" font-family="{FONT_MONO}" font-size="8" fill="{t["faint"]}">{label}</text>'
        )

    # Month labels (placed on first week containing a new month, with min spacing)
    last_month = None
    last_x = -999.0
    for wi, week in enumerate(weeks):
        days = week.get("contributionDays", [])
        if not days:
            continue
        date_str = days[0].get("date", "")
        if len(date_str) >= 7:
            m = int(date_str[5:7])
            if m != last_month:
                mx = label_left + wi * step
                if mx - last_x >= 32:
                    parts.append(
                        f'<text x="{mx:.1f}" y="{grid_y - 7}" font-family="{FONT_MONO}" font-size="8" fill="{t["muted"]}">{MONTH_ABBR[m - 1]}</text>'
                    )
                    last_x = mx
                last_month = m

    # Cells (strict 0px radius Swiss Brutalist squares)
    for wi, week in enumerate(weeks):
        x = label_left + wi * step
        for di, day in enumerate(week.get("contributionDays", [])):
            y = grid_y + di * step
            lvl = day.get("contributionLevel", "NONE")
            fill = t["heat"].get(lvl, t["heat"]["NONE"])
            cnt = day.get("contributionCount", 0)
            dt = day.get("date", "")
            parts.append(
                f'<rect x="{x:.2f}" y="{y:.2f}" width="{cell:.2f}" height="{cell:.2f}" fill="{fill}">'
                f'<title>{dt}: {cnt} contributions</title></rect>'
            )

    # Footer row: LESS [5 boxes] MORE
    legend_y = grid_y + 7 * step + 11
    parts.append(
        f'<text x="20" y="{legend_y + 8:.1f}" font-family="{FONT_MONO}" font-size="8" letter-spacing="0.8" fill="{t["faint"]}">LIVE SYNC: {stats["updated_utc"]} UTC</text>'
    )
    lx_start = inner_w - 20 - 5 * 11 - 36 - 30
    parts.append(
        f'<text x="{lx_start}" y="{legend_y + 8:.1f}" font-family="{FONT_MONO}" font-size="8" fill="{t["faint"]}">LESS</text>'
    )
    box_x = lx_start + 26
    for lvl in ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]:
        parts.append(
            f'<rect x="{box_x}" y="{legend_y}" width="9" height="9" fill="{t["heat"][lvl]}" stroke="{t["line_soft"]}" stroke-width="0.5"/>'
        )
        box_x += 12
    parts.append(
        f'<text x="{box_x + 4}" y="{legend_y + 8:.1f}" font-family="{FONT_MONO}" font-size="8" fill="{t["faint"]}">MORE</text>'
    )

    return "\n  ".join(parts)


def make_metrics(mode: str, t: dict, stats: dict) -> str:
    w, h = 920, 378
    ruler_x_left = w - 52
    inner_w = ruler_x_left
    col_w = inner_w / 4

    stat_cards = [
        ("01 // CONTRIBUTIONS", f"{stats['total_contributions']:,}", "LAST 12 MONTHS · LIVE"),
        ("02 // COMMITS", f"{stats['total_commits']:,}", "SOURCE CONTROL LOGS"),
        ("03 // PULL REQUESTS", f"{stats['prs']:,}", f"{stats['public_repos']} REPOSITORIES"),
        ("04 // PRIMARY STACK", "RS / TS", "SYSTEMS &amp; WEB CORE"),
    ]

    cells = []
    for i, (label, val, sub) in enumerate(stat_cards):
        x = i * col_w
        if i > 0:
            cells.append(f'<line x1="{x:.1f}" y1="30" x2="{x:.1f}" y2="118" stroke="{t["line"]}" stroke-width="1"/>')
        cells.append(
            f'<text x="{x + 20:.1f}" y="52" font-family="{FONT_MONO}" font-size="9" font-weight="600" letter-spacing="1" fill="{t["muted"]}">{label}</text>'
        )
        cells.append(
            f'<text x="{x + 20:.1f}" y="90" font-family="{FONT_SERIF}" font-size="38" fill="{t["ink_strong"]}">{val}</text>'
        )
        cells.append(
            f'<text x="{x + 20:.1f}" y="108" font-family="{FONT_MONO}" font-size="8.5" letter-spacing="0.8" fill="{t["faint"]}">{sub}</text>'
        )

    # Language bar from live repo primary languages
    langs = stats["langs"]
    total = max(stats["total_tagged_repos"], 1)
    bar_x = 20
    bar_w = inner_w - 40
    bar_y = 148
    bar_h = 14
    bar_parts = []
    cur_x = bar_x
    legend_step = bar_w / max(len(langs), 1)
    colors = t["bar"]

    for idx, (name, count) in enumerate(langs):
        color = colors[idx % len(colors)]
        seg_w = (count / total) * bar_w
        bar_parts.append(
            f'<rect x="{cur_x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="{bar_h}" fill="{color}"/>'
        )
        if idx > 0:
            bar_parts.append(
                f'<line x1="{cur_x:.1f}" y1="{bar_y}" x2="{cur_x:.1f}" y2="{bar_y + bar_h}" stroke="{t["bg"]}" stroke-width="1.5"/>'
            )
        pct = round((count / total) * 100)
        lx = bar_x + idx * legend_step
        bar_parts.append(
            f'<rect x="{lx:.1f}" y="172" width="8" height="8" fill="{color}" stroke="{t["line_soft"]}" stroke-width="0.5"/>'
        )
        bar_parts.append(
            f'<text x="{lx + 13:.1f}" y="180" font-family="{FONT_MONO}" font-size="9" fill="{t["ink"]}">{xml_escape(name.upper())} <tspan fill="{t["faint"]}">{pct}%</tspan></text>'
        )
        cur_x += seg_w

    heatmap = make_heatmap(t, stats, inner_w, top_y=198)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Live GitHub Telemetry and Contribution Map">
  <rect x="0" y="0" width="{w}" height="{h}" fill="{t['bg']}"/>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="none" stroke="{t['line_strong']}" stroke-width="1"/>

  <!-- Section Header -->
  <rect x="1" y="1" width="{inner_w - 1}" height="29" fill="{t['bg_raised']}"/>
  <line x1="0" y1="30" x2="{inner_w}" y2="30" stroke="{t['line']}" stroke-width="1"/>
  <text x="20" y="19" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="1.4" fill="{t['ink_strong']}">SEC.01 // LIVE SYSTEM TELEMETRY</text>
  <text x="{inner_w - 20}" y="19" text-anchor="end" font-family="{FONT_MONO}" font-size="9" letter-spacing="0.8" fill="{t['faint']}">{stats.get('source_label', 'SOURCE: GITHUB GRAPHQL API · AUTO-SYNC')}</text>

  <!-- Stat Grid -->
  {"".join(cells)}

  <!-- Divider -->
  <line x1="0" y1="118" x2="{inner_w}" y2="118" stroke="{t['line']}" stroke-width="1"/>

  <!-- Language Distribution -->
  <text x="20" y="138" font-family="{FONT_MONO}" font-size="9" font-weight="600" letter-spacing="1" fill="{t['muted']}">REPOSITORY LANGUAGE DISTRIBUTION</text>
  <text x="{inner_w - 20}" y="138" text-anchor="end" font-family="{FONT_MONO}" font-size="8.5" letter-spacing="0.8" fill="{t['faint']}">N={total} TAGGED REPOSITORIES</text>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" fill="{t['bg_sunken']}" stroke="{t['line_soft']}" stroke-width="1"/>
  {"".join(bar_parts)}

  <!-- Divider before Heatmap -->
  <line x1="0" y1="194" x2="{inner_w}" y2="194" stroke="{t['line']}" stroke-width="1"/>

  <!-- Contribution Activity Map -->
  {heatmap}

  <!-- Right Technical Ruler -->
  <rect x="{ruler_x_left}" y="1" width="51" height="{h - 2}" fill="{t['bg_raised']}"/>
  {ruler_vertical(w - 1, 1, h - 1, t, active_pct=45)}
</svg>"""


def make_stack(mode: str, t: dict, _stats: dict) -> str:
    w, h = 920, 260
    ruler_x_left = w - 52
    inner_w = ruler_x_left
    cols, rows = 3, 2
    cell_w = inner_w / cols
    header_h = 30
    cell_h = (h - header_h) / rows

    categories = [
        ("01 / LANGUAGES", ["TypeScript", "JavaScript", "Rust", "Python", "PHP", "Dart", "HTML5", "CSS3"]),
        ("02 / FRONTEND &amp; UI", ["React", "Next.js", "Vue.js", "Tailwind CSS", "Bootstrap", "GPUI / Tauri"]),
        ("03 / BACKEND &amp; CORE", ["Axum / Tokio", "Node.js", "FastAPI", "Flask", "Laravel", "Ruby on Rails"]),
        ("04 / AI &amp; AGENTS", ["Google Gemini", "Claude", "Hugging Face", "OpenRouter", "Pandas", "Scikit-learn"]),
        ("05 / DATA &amp; CLOUD", ["PostgreSQL", "Prisma", "Supabase", "MongoDB", "SQLite / MySQL", "AWS / GCP / CF"]),
        ("06 / DEVOPS &amp; TOOLS", ["Docker", "Git", "GitHub", "Vercel", "Netlify", "Postman / Figma"]),
    ]

    cells = []
    for idx, (cat, items) in enumerate(categories):
        r, c = divmod(idx, cols)
        x = c * cell_w
        y = header_h + r * cell_h
        if c > 0:
            cells.append(f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x:.1f}" y2="{y + cell_h:.1f}" stroke="{t["line"]}" stroke-width="1"/>')
        if r > 0:
            cells.append(f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x + cell_w:.1f}" y2="{y:.1f}" stroke="{t["line"]}" stroke-width="1"/>')

        cells.append(
            f'<text x="{x + 18:.1f}" y="{y + 24:.1f}" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="1.1" fill="{t["ink_strong"]}">{cat}</text>'
        )
        cells.append(
            f'<line x1="{x + 18:.1f}" y1="{y + 32:.1f}" x2="{x + cell_w - 18:.1f}" y2="{y + 32:.1f}" stroke="{t["line_soft"]}" stroke-width="1"/>'
        )
        for j, item in enumerate(items):
            ic, ir = j % 2, j // 2
            ix = x + 18 + ic * ((cell_w - 36) / 2)
            iy = y + 51 + ir * 16
            cells.append(
                f'<text x="{ix:.1f}" y="{iy:.1f}" font-family="{FONT_MONO}" font-size="10" fill="{t["muted"]}"><tspan fill="{t["faint"]}">› </tspan>{item}</text>'
            )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Technical Stack Matrix">
  <rect x="0" y="0" width="{w}" height="{h}" fill="{t['bg']}"/>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="none" stroke="{t['line_strong']}" stroke-width="1"/>

  <rect x="1" y="1" width="{inner_w - 1}" height="{header_h - 1}" fill="{t['bg_raised']}"/>
  <line x1="0" y1="{header_h}" x2="{inner_w}" y2="{header_h}" stroke="{t['line']}" stroke-width="1"/>
  <text x="20" y="19" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="1.4" fill="{t['ink_strong']}">SEC.03 // TECHNICAL STACK MATRIX</text>
  <text x="{inner_w - 20}" y="19" text-anchor="end" font-family="{FONT_MONO}" font-size="9" letter-spacing="0.8" fill="{t['faint']}">06 DOMAINS  ·  INDEXED</text>

  {"".join(cells)}

  <rect x="{ruler_x_left}" y="1" width="51" height="{h - 2}" fill="{t['bg_raised']}"/>
  {ruler_vertical(w - 1, 1, h - 1, t, active_pct=78)}
</svg>"""


FEATURED_PROJECTS = [
    (
        "proj-arunika",
        "01",
        "arunika",
        "Local-first Document OS &amp; Desktop AI Workstation — Excel, Word, slides, PDF &amp; ledgers.",
        "RUST · GPUI · TOKIO · AXUM",
    ),
    (
        "proj-aetheria",
        "02",
        "Aetheria",
        "Local-first Windows desktop AI 3D animation studio built on a unified 11-unit core engine architecture.",
        "RUST · TAURI V2 · REACT 19",
    ),
    (
        "proj-mantarust",
        "03",
        "mantarust",
        "Headless Rust library for fluid simulation — 2D/3D/4D grid solvers, particles, meshes &amp; level sets.",
        "RUST · PHYSICS · PYTHON BRIDGE",
    ),
    (
        "proj-skills",
        "04",
        "Aetheria-skills",
        "Procedural 100% local animation video studio with 8 built-in skills, cutaway engine &amp; renderer pipeline.",
        "PYTHON · NUMPY · PILLOW · FFMPEG",
    ),
    (
        "proj-next",
        "05",
        "Next",
        "Personal portfolio &amp; technical showcase built with strict Swiss Brutalist wireframe rules and Rust Axum API.",
        "TS · REACT · AXUM · POSTGRES",
    ),
]


def make_overview(mode: str, t: dict, _stats: dict) -> str:
    w, h = 920, 152
    ruler_x_left = w - 52
    inner_w = ruler_x_left
    rows = [
        ("SUBJECT", "Julio Siringoringo (@jlsrngo)", "LOCATION", "Indonesia (UTC+7)"),
        ("DISCIPLINE", "Full Stack &amp; Systems Engineering", "STYLE", "Swiss Brutalist · 0px Radius"),
        ("FOCUS", "Local-First AI · Pure-Rust Desktop Engines · Modern Web Systems", "", ""),
    ]
    row_parts = []
    for idx, (k1, v1, k2, v2) in enumerate(rows):
        y = 48 + idx * 24
        if idx > 0:
            row_parts.append(f'<line x1="20" y1="{y - 16}" x2="{inner_w - 20}" y2="{y - 16}" stroke="{t["line_soft"]}" stroke-width="1"/>')
        row_parts.append(
            f'<text x="20" y="{y}" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="1" fill="{t["faint"]}">{k1}</text>'
        )
        row_parts.append(
            f'<text x="128" y="{y}" font-family="{FONT_MONO}" font-size="10.5" fill="{t["ink"]}">{v1}</text>'
        )
        if k2:
            row_parts.append(f'<line x1="470" y1="{y - 12}" x2="470" y2="{y + 4}" stroke="{t["line_soft"]}" stroke-width="1"/>')
            row_parts.append(
                f'<text x="488" y="{y}" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="1" fill="{t["faint"]}">{k2}</text>'
            )
            row_parts.append(
                f'<text x="582" y="{y}" font-family="{FONT_MONO}" font-size="10.5" fill="{t["ink"]}">{v2}</text>'
            )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Overview">
  <rect x="0" y="0" width="{w}" height="{h}" fill="{t['bg']}"/>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="none" stroke="{t['line_strong']}" stroke-width="1"/>

  <rect x="1" y="1" width="{inner_w - 1}" height="29" fill="{t['bg_raised']}"/>
  <line x1="0" y1="30" x2="{inner_w}" y2="30" stroke="{t['line']}" stroke-width="1"/>
  <text x="20" y="19" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="1.4" fill="{t['ink_strong']}">SEC.00 // OVERVIEW</text>
  <text x="{inner_w - 20}" y="19" text-anchor="end" font-family="{FONT_MONO}" font-size="9" letter-spacing="0.8" fill="{t['faint']}">PROFILE SPECIFICATION</text>

  {"".join(row_parts)}

  <line x1="20" y1="108" x2="{inner_w - 20}" y2="108" stroke="{t['line']}" stroke-width="1"/>
  <text x="20" y="131" font-family="{FONT_SANS}" font-size="12" fill="{t['muted']}">I build fast, local-first software — from Rust desktop engines (GPUI, Tauri v2, Axum) to clean Swiss Brutalist web apps (React, Next.js, TypeScript).</text>

  <rect x="{ruler_x_left}" y="1" width="51" height="{h - 2}" fill="{t['bg_raised']}"/>
  {ruler_vertical(w - 1, 1, h - 1, t, active_pct=28)}
</svg>"""


def make_projects_header(mode: str, t: dict, _stats: dict) -> str:
    w, h = 920, 32
    ruler_x_left = w - 52
    inner_w = ruler_x_left
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Featured Systems Header">
  <rect x="0" y="0" width="{w}" height="{h}" fill="{t['bg_raised']}"/>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="none" stroke="{t['line_strong']}" stroke-width="1"/>
  <line x1="{ruler_x_left}" y1="0" x2="{ruler_x_left}" y2="{h}" stroke="{t['line']}" stroke-width="1"/>

  <text x="20" y="20" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="1.4" fill="{t['ink_strong']}">SEC.02 // FEATURED SYSTEMS</text>
  <text x="{inner_w - 20}" y="20" text-anchor="end" font-family="{FONT_MONO}" font-size="9" letter-spacing="0.8" fill="{t['faint']}">05 REPOSITORIES  ·  CLICK ROW TO OPEN ↗</text>

  <rect x="{ruler_x_left + 4}" y="8" width="38" height="16" fill="{t['bg']}" stroke="{t['line_strong']}" stroke-width="1"/>
  <text x="{ruler_x_left + 23}" y="19" text-anchor="middle" font-family="{FONT_MONO}" font-size="8" font-weight="700" fill="{t['ink_strong']}">060%</text>
</svg>"""


def make_project_card(mode: str, t: dict, idx: str, name: str, desc: str, stack: str) -> str:
    w, h = 920, 68
    ruler_x_left = w - 52
    inner_w = ruler_x_left
    # Split description cleanly around ~78 chars if needed
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{name} — {stack}">
  <rect x="0" y="0" width="{w}" height="{h}" fill="{t['bg']}"/>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="none" stroke="{t['line_strong']}" stroke-width="1"/>
  <line x1="{ruler_x_left}" y1="0" x2="{ruler_x_left}" y2="{h}" stroke="{t['line']}" stroke-width="1"/>

  <!-- Index box -->
  <rect x="16" y="20" width="28" height="28" fill="{t['bg_raised']}" stroke="{t['line']}" stroke-width="1"/>
  <text x="30" y="38" text-anchor="middle" font-family="{FONT_MONO}" font-size="10" font-weight="700" fill="{t['ink_strong']}">{idx}</text>

  <!-- Name + Desc -->
  <text x="58" y="30" font-family="{FONT_SERIF}" font-size="24" fill="{t['ink_strong']}">{name}</text>
  <text x="58" y="50" font-family="{FONT_SANS}" font-size="11.2" fill="{t['muted']}">{desc}</text>

  <!-- Right Stack Tag -->
  <rect x="646" y="22" width="184" height="24" fill="{t['bg_raised']}" stroke="{t['line_soft']}" stroke-width="1"/>
  <text x="738" y="37.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.2" font-weight="600" letter-spacing="0.6" fill="{t['ink']}">{stack}</text>
  <text x="{inner_w - 16}" y="38" text-anchor="end" font-family="{FONT_MONO}" font-size="12" fill="{t['muted']}">↗</text>

  <!-- Subtle ruler tick -->
  <rect x="{ruler_x_left}" y="1" width="51" height="{h - 2}" fill="{t['bg_raised']}"/>
  <line x1="{w - 22}" y1="20" x2="{w - 7}" y2="20" stroke="{t['faint']}" stroke-width="1"/>
  <line x1="{w - 16}" y1="34" x2="{w - 7}" y2="34" stroke="{t['ink_strong']}" stroke-width="1.5"/>
  <line x1="{w - 22}" y1="48" x2="{w - 7}" y2="48" stroke="{t['faint']}" stroke-width="1"/>
</svg>"""


def make_principles(mode: str, t: dict, _stats: dict) -> str:
    w, h = 920, 146
    ruler_x_left = w - 52
    inner_w = ruler_x_left
    col_w = inner_w / 2
    items = [
        ("01 // LOCAL-FIRST", "Own the runtime, cut cloud dependency, keep latency near zero."),
        ("02 // SHARP EDGES", "Explicit contracts, typed APIs, zero unnecessary abstraction."),
        ("03 // SWISS GRID", "Structure over decoration. Hairline rules, monospace, 0px radius."),
        ("04 // END-TO-END", "From low-level Rust core engines up to editorial frontend craft."),
    ]
    cells = []
    for idx, (title, desc) in enumerate(items):
        r, c = divmod(idx, 2)
        x = c * col_w
        y = 30 + r * 58
        if c > 0:
            cells.append(f'<line x1="{x:.1f}" y1="{y}" x2="{x:.1f}" y2="{y + 58}" stroke="{t["line"]}" stroke-width="1"/>')
        if r > 0:
            cells.append(f'<line x1="{x:.1f}" y1="{y}" x2="{x + col_w:.1f}" y2="{y}" stroke="{t["line"]}" stroke-width="1"/>')
        cells.append(
            f'<text x="{x + 20:.1f}" y="{y + 24}" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="1.1" fill="{t["ink_strong"]}">{title}</text>'
        )
        cells.append(
            f'<text x="{x + 20:.1f}" y="{y + 42}" font-family="{FONT_SANS}" font-size="11.5" fill="{t["muted"]}">{desc}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Architecture Principles">
  <rect x="0" y="0" width="{w}" height="{h}" fill="{t['bg']}"/>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="none" stroke="{t['line_strong']}" stroke-width="1"/>

  <rect x="1" y="1" width="{inner_w - 1}" height="29" fill="{t['bg_raised']}"/>
  <line x1="0" y1="30" x2="{inner_w}" y2="30" stroke="{t['line']}" stroke-width="1"/>
  <text x="20" y="19" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="1.4" fill="{t['ink_strong']}">SEC.04 // ARCHITECTURE PRINCIPLES</text>
  <text x="{inner_w - 20}" y="19" text-anchor="end" font-family="{FONT_MONO}" font-size="9" letter-spacing="0.8" fill="{t['faint']}">ENGINEERING ETHOS</text>

  {"".join(cells)}

  <rect x="{ruler_x_left}" y="1" width="51" height="{h - 2}" fill="{t['bg_raised']}"/>
  {ruler_vertical(w - 1, 1, h - 1, t, active_pct=80)}
</svg>"""


def make_footer(mode: str, t: dict, stats: dict) -> str:
    w, h = 920, 62
    ruler_x_left = w - 52
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="End of Profile Sheet">
  <rect x="0" y="0" width="{w}" height="{h}" fill="{t['bg_raised']}"/>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="none" stroke="{t['line_strong']}" stroke-width="1"/>
  <line x1="{ruler_x_left}" y1="0" x2="{ruler_x_left}" y2="{h}" stroke="{t['line']}" stroke-width="1"/>

  <rect x="18" y="25" width="10" height="10" fill="{t['invert_bg']}"/>
  <text x="36" y="34" font-family="{FONT_MONO}" font-size="10" font-weight="700" letter-spacing="1.2" fill="{t['ink_strong']}">EOF // PROFILE.README</text>
  <text x="230" y="34" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="0.8" fill="{t['muted']}">SWISS BRUTALIST WIREFRAME  ·  SYNCED {stats['updated_utc']}</text>
  <text x="{ruler_x_left - 20}" y="34" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="0.8" fill="{t['faint']}">INDONESIA · UTC+7</text>

  <rect x="{ruler_x_left + 7}" y="22" width="38" height="18" fill="{t['bg']}" stroke="{t['line_strong']}" stroke-width="1"/>
  <text x="{ruler_x_left + 26}" y="34" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.5" font-weight="700" fill="{t['ink_strong']}">100%</text>
</svg>"""


def load_avatar_data_uri(avatar_path: str | None, avatar_url: str) -> str:
    raw_bytes = None
    mime = "image/jpeg"
    if avatar_path and os.path.exists(avatar_path):
        with open(avatar_path, "rb") as f:
            raw_bytes = f.read()
        if raw_bytes.startswith(b"\x89PNG"):
            mime = "image/png"
    elif avatar_url:
        try:
            req = urllib.request.Request(avatar_url, headers={"User-Agent": "jlsrngo-profile-svg-generator"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw_bytes = resp.read()
                ct = resp.headers.get("Content-Type", "")
                if "png" in ct or raw_bytes.startswith(b"\x89PNG"):
                    mime = "image/png"
                elif "webp" in ct:
                    mime = "image/webp"
        except Exception as exc:
            print(f"Warning: could not fetch avatar ({exc}); falling back to logo mark.", file=sys.stderr)
    if not raw_bytes:
        return ""
    b64 = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:{mime};base64,{b64}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", help="Optional path to pre-fetched GraphQL JSON")
    parser.add_argument("--avatar", help="Optional local path to avatar image")
    args = parser.parse_args()

    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            raw = json.load(f)
    else:
        raw = None
        if NEXT_API_URL:
            try:
                raw = fetch_from_next_api(NEXT_API_URL)
                print(f"Fetched live stats from {NEXT_API_URL}")
            except Exception as exc:
                print(f"Warning: Next API fetch failed ({exc}); falling back to GitHub GraphQL.", file=sys.stderr)
        if raw is None:
            raw = fetch_live_data(USERNAME)

    stats = normalize_stats(raw)
    stats["avatar_data_uri"] = load_avatar_data_uri(args.avatar, stats.get("avatar_url", ""))
    os.makedirs(OUT_DIR, exist_ok=True)

    for mode, theme in THEMES.items():
        for name, fn in [
            ("hero", make_hero),
            ("overview", make_overview),
            ("metrics", make_metrics),
            ("projects-header", make_projects_header),
            ("stack", make_stack),
            ("principles", make_principles),
            ("footer", make_footer),
        ]:
            path = os.path.join(OUT_DIR, f"{name}-{mode}.svg")
            with open(path, "w", encoding="utf-8") as f:
                f.write(fn(mode, theme, stats))
            print(f"Wrote {path} ({os.path.getsize(path)} bytes)")
        for slug, idx, pname, pdesc, pstack in FEATURED_PROJECTS:
            path = os.path.join(OUT_DIR, f"{slug}-{mode}.svg")
            with open(path, "w", encoding="utf-8") as f:
                f.write(make_project_card(mode, theme, idx, pname, pdesc, pstack))
            print(f"Wrote {path} ({os.path.getsize(path)} bytes)")

    print(
        f"Stats: contributions={stats['total_contributions']}, commits={stats['total_commits']}, "
        f"prs={stats['prs']}, repos={stats['public_repos']}, "
        f"streak={stats['current_streak']}d/{stats['longest_streak']}d"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
