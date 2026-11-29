#!/usr/bin/env python3
"""Render CV.md into a Figma-style PDF using headless Chrome.

Usage:
    python3 cv-pdf/build.py                 # full CV  -> cv-pdf/out/cv.pdf
    python3 cv-pdf/build.py --short         # 2-page   -> cv-pdf/out/cv-short.pdf

Standard library only, so it runs the same locally and in CI.
"""

import argparse
import html
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent

# Roles dropped from the short version, matched against "Company | Title".
SHORT_SKIP = ("Web Developer", "Support Engineer", "| Security Site Reliability Engineer")
SHORT_MAX_BULLETS = 3

MONTHS = {
    "January": "Jan", "February": "Feb", "March": "Mar", "April": "Apr",
    "June": "Jun", "July": "Jul", "August": "Aug", "September": "Sep",
    "October": "Oct", "November": "Nov", "December": "Dec",
}

EMOJI = re.compile(r"[\U0001F300-\U0001FAFF☀-➿️]\s*")


def inline(text):
    """Minimal inline markdown: escape, then **bold** and [text](url)."""
    text = EMOJI.sub("", text).strip()
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
    text = re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', text)
    return text


def plain(text):
    return re.sub(r"\*\*|\*", "", EMOJI.sub("", text)).strip()


def short_months(text):
    for full, abbr in MONTHS.items():
        text = text.replace(full, abbr)
    return text


def split_sections(md):
    """Return {heading: [lines]} for each '## ' section, plus the preamble."""
    sections, current = {"_preamble": []}, "_preamble"
    for line in md.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
        else:
            sections[current].append(line)
    return sections


def bullets(lines):
    return [l[2:].strip() for l in lines if l.startswith("- ")]


def paragraphs(lines):
    out, buf = [], []
    for l in lines:
        if l.strip() and not l.startswith(("#", "-", "|", "---", "*Last")):
            buf.append(l.strip())
        elif buf:
            out.append(" ".join(buf))
            buf = []
    if buf:
        out.append(" ".join(buf))
    return out


def parse(md):
    s = split_sections(md)
    pre = s["_preamble"]
    cv = {"name": "", "title": "", "location": "", "email": "", "links": []}
    for l in pre:
        if l.startswith("# "):
            cv["name"] = l[2:].strip()
        elif l.startswith("**") and not cv["title"] and "Location" not in l:
            cv["title"] = re.sub(r"\s*\(.*?\)\s*$", "", plain(l))
        elif "Location:" in l:
            cv["location"] = re.sub(r"\s*\(.*?\)", "", plain(l).split(":", 1)[1]).strip()
        elif "Email:" in l:
            m = re.search(r"\[(.+?)\]", l)
            cv["email"] = m.group(1) if m else plain(l).split(":", 1)[1].strip()
        elif "Links:" in l:
            cv["links"] = re.findall(r"\[(.+?)\]\((.+?)\)", l)

    cv["summary"] = paragraphs(s.get("Professional Summary", []))

    rows = [l for l in s.get("Key Skills & Technologies", []) if l.startswith("|")]
    cv["skills"] = [
        [c.strip() for c in r.strip("|").split("|")]
        for r in rows[2:]  # skip header and separator
    ]

    cv["certs"] = bullets(s.get("Certifications", []))
    cv["awards"] = bullets(s.get("Awards", []))
    cv["education"] = bullets(s.get("Education", []))
    cv["interests"] = paragraphs(s.get("Interests", []))

    roles, role = [], None
    for l in s.get("Career History", []):
        if l.startswith("### "):
            company, _, title = l[4:].partition("|")
            role = {"heading": l[4:].strip(), "company": company.strip(),
                    "title": title.strip(), "dates": "", "type": "", "bullets": []}
            roles.append(role)
        elif role and l.startswith("**Dates:**"):
            dates = plain(l).split(":", 1)[1].strip()
            dates, _, kind = dates.partition("·")
            role["dates"] = short_months(dates.strip())
            role["type"] = re.sub(r"\s*\(.*?\)", "", kind).strip()
        elif role and l.startswith("- "):
            role["bullets"].append(l[2:].strip())
    cv["roles"] = roles
    return cv


ICONS = {
    "pin": '<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    "linkedin": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M8 10v7M8 7v.01M12 17v-4a2 2 0 0 1 4 0v4M12 10v7"/>',
    "github": '<path d="M9 19c-4 1.5-4-2-6-2.5m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12 12 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>',
    "briefcase": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 13h18"/>',
    "cap": '<path d="m2 9 10-5 10 5-10 5z"/><path d="M6 11v5c3 2 9 2 12 0v-5"/>',
    "tools": '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z"/>',
    "trophy": '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0zM7 6H4a3 3 0 0 0 3 4M17 6h3a3 3 0 0 1-3 4"/>',
    "badge": '<circle cx="12" cy="9" r="6"/><path d="m8.5 14-1.5 7 5-3 5 3-1.5-7"/>',
    "heart": '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>',
}


def icon(name):
    return (f'<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')


def section(title, icon_name, body, extra_class=""):
    return (f'<section class="{extra_class}"><h2>{icon(icon_name)}<span>{html.escape(title)}</span></h2>'
            f"{body}</section>")


def pipes(text):
    """Turn top-level commas into ' | ', leaving commas inside brackets alone."""
    out, depth = [], 0
    for i, ch in enumerate(text):
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0 and text[i + 1:i + 2] == " ":
            out.append(" |")
        else:
            out.append(ch)
    return "".join(out)


def render(cv, short, title_override):
    title = title_override or cv["title"]
    contacts = []
    if cv["location"]:
        contacts.append(("pin", html.escape(cv["location"]), None))
    if cv["email"]:
        contacts.append(("mail", html.escape(cv["email"]), f"mailto:{cv['email']}"))
    for label, url in cv["links"]:
        name = "linkedin" if "linkedin" in url else "github" if "github" in url else "pin"
        contacts.append((name, html.escape(re.sub(r"^https?://(www\.)?", "", url).rstrip("/")), url))
    contact_html = "".join(
        f'<li>{icon(i)}{f"<a href={chr(34)}{u}{chr(34)}>{t}</a>" if u else t}</li>'
        for i, t, u in contacts
    )

    summary = cv["summary"]
    summary_html = "".join(f"<p>{inline(p)}</p>" for p in summary)

    roles = [r for r in cv["roles"] if not (short and any(k in r["heading"] for k in SHORT_SKIP))]
    role_html = []
    for r in roles:
        items = r["bullets"][:SHORT_MAX_BULLETS] if short else r["bullets"]
        meta = r["company"] + (f" ({r['type']})" if r["type"] else "")
        meta += f", {r['dates']}" if r["dates"] else ""
        role_html.append(
            f'<article class="role"><h3>{html.escape(r["title"])}</h3>'
            f'<div class="meta">{html.escape(meta)}</div>'
            f'<ul>{"".join(f"<li>{inline(b)}</li>" for b in items)}</ul></article>'
        )

    edu_html = "".join(f"<li>{inline(e)}</li>" for e in cv["education"])
    skills_html = "".join(
        f"<tr><th>{inline(c)}</th><td>{inline(pipes(t))}</td></tr>"
        for c, t in cv["skills"]
    )
    awards_html = "".join(f"<li>{inline(a)}</li>" for a in cv["awards"])
    certs_html = "".join(f"<li>{inline(c)}</li>" for c in cv["certs"])
    interests_html = "".join(f"<p>{inline(p)}</p>" for p in cv["interests"])


    css = (ROOT / "style.css").read_text()
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>{html.escape(cv["name"])} – CV</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{css}</style></head>
<body class="{"short" if short else "full"}">
<header>
  <div class="who"><h1>{html.escape(cv["name"])}</h1><div class="title">{html.escape(title)}</div></div>
  <ul class="contact">{contact_html}</ul>
</header>
<div class="summary">{summary_html}</div>
{section("Experience", "briefcase", f'<div class="timeline">{"".join(role_html)}</div>')}
{section("Education", "cap", f'<ul class="timeline edu">{edu_html}</ul>')}
{section("Skills", "tools", f"<table>{skills_html}</table>")}
<div class="pair keep">
  {section("Awards", "trophy", f"<ul class='plain'>{awards_html}</ul>")}
  {section("Certification", "badge", f"<ul class='plain'>{certs_html}</ul>")}
</div>
{section("Hobbies & Interests", "heart", interests_html, "keep")}
</body></html>"""


def find_chrome():
    candidates = [
        os.environ.get("CHROME"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        shutil.which("google-chrome"),
        shutil.which("google-chrome-stable"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    sys.exit("Chrome not found. Set CHROME=/path/to/chrome.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--short", action="store_true", help="recent roles only, max 3 bullets each")
    ap.add_argument("--title", help="override the headline under your name")
    ap.add_argument("--src", default=str(REPO / "CV.md"))
    ap.add_argument("--out", help="output PDF path")
    ap.add_argument("--html-only", action="store_true", help="write the HTML and skip the PDF")
    args = ap.parse_args()

    cv = parse(Path(args.src).read_text(encoding="utf-8"))
    out_dir = ROOT / "out"
    out_dir.mkdir(exist_ok=True)
    stem = "cv-short" if args.short else "cv"
    html_path = out_dir / f"{stem}.html"
    pdf_path = Path(args.out).resolve() if args.out else out_dir / f"{stem}.pdf"
    html_path.write_text(render(cv, args.short, args.title), encoding="utf-8")
    if args.html_only:
        print(html_path)
        return

    subprocess.run(
        [find_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox",
         "--no-pdf-header-footer", "--virtual-time-budget=10000",
         f"--print-to-pdf={pdf_path}", html_path.as_uri()],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    print(pdf_path)


if __name__ == "__main__":
    main()
