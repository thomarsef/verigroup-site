#!/usr/bin/env python3
"""
VeriGroup blog builder.
=======================

Reads every Markdown post in  posts/  and generates:

  blog/<slug>.html            one page per article
  blog.html                   the blog index (featured post + filterable cards)
  assets/blog-heroes/*.svg    a branded "focus ring" hero image per post
  assets/blog-heroes/*.png    social-share version of each hero (needs cairosvg;
                              skipped silently if cairosvg is not installed)
  sitemap.xml                 whole-site sitemap (core pages + all posts)
  feed.xml                    RSS feed of the blog
  robots.txt                  points crawlers at the sitemap

Run it from the site folder:   python3 build_blog.py
Requires: Python 3.9+ and the "markdown" package (pip install markdown).
The GitHub Action runs this automatically on every push — you normally
never need to run it yourself.

HOW A POST FILE WORKS  (see posts/_TEMPLATE.md)
-----------------------------------------------
Each post is a .md file starting with a header block between two '---' lines:

  ---
  title:    Five Signals Your GTM Strategy Needs a Reset
  slug:     five-signals-your-gtm-strategy-needs-a-reset
  date:     2026-07-15
  author:   andrew
  category: GTM Strategy
  tags:     go-to-market, strategy, leadership
  summary:  One or two sentences. Used as the excerpt, the meta description
            and the social-share text.
  takeaways: Point one; Point two; Point three
  featured: yes            (optional — pins this post as the lead article)
  hero:     path.jpg       (optional — replaces the generated hero image)
  ---
  The article body, in Markdown.

Everything below the second '---' is ordinary Markdown.
"""

import datetime
import hashlib
import html
import json
import math
import re
import sys
from pathlib import Path

try:
    import markdown as md_lib
except ImportError:
    sys.exit("The 'markdown' package is missing. Run:  pip install markdown")

# ---------------------------------------------------------------- configuration
ROOT = Path(__file__).parent
SITE_URL = "https://veri-group.com"          # no trailing slash
SITE_NAME = "VeriGroup"
BLOG_TITLE = "Blogs & News"
BLOG_DESCRIPTION = ("Perspectives from VeriGroup on commercial performance — "
                    "honest diagnostics, realistic role play, and the "
                    "conversations that win, keep and grow business.")

AUTHORS = {
    "tom":    {"name": "Tom Fitzgerald",        "role": "Co-founder"},
    "andrew": {"name": "Andrew Jackson-Proes",  "role": "Co-founder"},
}

# Category -> site theme scope (colours come from base.css / site.js triads)
CATEGORIES = {
    "Insight & Diagnostics": {"brand": "lens",  "triad": ["#C8F455", "#28C76F", "#1F9B58"]},
    "Role Play & Capability": {"brand": "play", "triad": ["#FF8B70", "#EF4F91", "#C53F78"]},
    "GTM Strategy":          {"brand": "group", "triad": ["#20D0BF", "#4444FC", "#3434D1"]},
}
DEFAULT_CATEGORY = "GTM Strategy"

CORE_PAGES = ["index.html", "veriplay.html", "verilens.html",
              "veriplayers.html", "professional-services.html",
              "product-commercial.html", "enablement-ld.html",
              "about.html", "contact.html", "blog.html",
              "privacy.html", "terms.html", "cookies.html"]

WORDS_PER_MINUTE = 220

# ---------------------------------------------------------------- small helpers
def esc(text):
    return html.escape(str(text), quote=True)

def parse_front_matter(raw, path):
    """Split a post file into (dict of header fields, markdown body)."""
    m = re.match(r"\s*---\s*\n(.*?)\n---\s*\n(.*)", raw, re.S)
    if not m:
        sys.exit(f"{path}: missing the '---' header block — see posts/_TEMPLATE.md")
    fields, body = {}, m.group(2)
    key = None
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        if re.match(r"^\s+", line) and key:            # indented continuation line
            fields[key] += " " + line.strip()
            continue
        if ":" not in line:
            sys.exit(f"{path}: can't read header line: {line!r}")
        key, _, val = line.partition(":")
        key = key.strip().lower()
        fields[key] = val.strip()
    return fields, body

def slugify(text):
    text = re.sub(r"[^a-z0-9]+", "-", text.lower())
    return text.strip("-")

def read_time(text):
    words = len(re.findall(r"\w+", text))
    return max(1, math.ceil(words / WORDS_PER_MINUTE))

def nice_date(d):
    return d.strftime("%-d %B %Y") if sys.platform != "win32" else d.strftime("%#d %B %Y")

def rfc822(d):
    dt = datetime.datetime(d.year, d.month, d.day, 9, 0, tzinfo=datetime.timezone.utc)
    return dt.strftime("%a, %d %b %Y %H:%M:%S +0000")

# ---------------------------------------------------------------- load the posts
def load_posts():
    posts = []
    for path in sorted((ROOT / "posts").glob("*.md")):
        if path.name.startswith("_"):
            continue                                    # _TEMPLATE.md etc.
        fields, body = parse_front_matter(path.read_text(encoding="utf-8"), path)
        for required in ("title", "date", "summary"):
            if required not in fields:
                sys.exit(f"{path}: header is missing '{required}:'")
        try:
            date = datetime.date.fromisoformat(fields["date"])
        except ValueError:
            sys.exit(f"{path}: date must look like 2026-07-23 (got {fields['date']!r})")
        author_key = fields.get("author", "tom").strip().lower()
        if author_key not in AUTHORS:
            sys.exit(f"{path}: unknown author '{author_key}' — add them to AUTHORS in build_blog.py")
        category = fields.get("category", DEFAULT_CATEGORY).strip()
        if category not in CATEGORIES:
            sys.exit(f"{path}: unknown category '{category}' — add it to CATEGORIES in build_blog.py")
        slug = fields.get("slug", slugify(fields["title"]))
        posts.append({
            "path": path,
            "title": fields["title"],
            "slug": slug,
            "date": date,
            "author": AUTHORS[author_key],
            "category": category,
            "brand": CATEGORIES[category]["brand"],
            "triad": CATEGORIES[category]["triad"],
            "tags": [t.strip() for t in fields.get("tags", "").split(",") if t.strip()],
            "summary": fields["summary"],
            "takeaways": [t.strip() for t in fields.get("takeaways", "").split(";") if t.strip()],
            "featured": fields.get("featured", "").lower() in ("yes", "true", "1"),
            "hero_override": fields.get("hero", "").strip(),
            "body_md": body,
            "read_time": read_time(body),
        })
    if not posts:
        sys.exit("No posts found in posts/ — nothing to build.")
    posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    slugs = [p["slug"] for p in posts]
    if len(slugs) != len(set(slugs)):
        sys.exit("Two posts share the same slug — make each 'slug:' unique.")
    return posts

# ---------------------------------------------------------------- hero images
def hero_svg(post):
    """A deterministic 'focus ring' motif in the post's category colours.
    Same slug always produces the same image."""
    seed = int(hashlib.md5(post["slug"].encode()).hexdigest(), 16)
    def pick(n, lo, hi):                      # deterministic pseudo-random helper
        return lo + (seed >> (n * 7)) % (hi - lo + 1)
    W, H = 1200, 630
    c1, c2, c3 = post["triad"]
    cx = pick(1, 640, 900)
    cy = pick(2, 240, 400)
    rings = []
    r = pick(3, 80, 120)
    for i in range(5):
        opacity = [0.9, 0.55, 0.35, 0.2, 0.12][i]
        width = [5, 3, 2, 2, 1.5][i]
        colour = [c2, c1, c2, c3, c1][i]
        rings.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
                     f'stroke="{colour}" stroke-width="{width}" opacity="{opacity}"/>')
        r += pick(4 + i, 46, 78)
    # focus-reticle tick marks on the second ring
    tick_r = pick(3, 80, 120) + pick(4, 46, 78)
    ticks = []
    for angle in (45, 135, 225, 315):
        a = math.radians(angle + pick(5, -10, 10))
        x1, y1 = cx + tick_r * math.cos(a), cy + tick_r * math.sin(a)
        x2, y2 = cx + (tick_r + 26) * math.cos(a), cy + (tick_r + 26) * math.sin(a)
        ticks.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" '
                     f'stroke="{c1}" stroke-width="4" stroke-linecap="round" opacity=".85"/>')
    # sweeping aperture arc
    arc_r = tick_r + pick(6, 60, 110)
    a0 = math.radians(pick(7, 120, 200)); a1 = a0 + math.radians(pick(8, 70, 120))
    large = 1 if (a1 - a0) > math.pi else 0
    ax0, ay0 = cx + arc_r * math.cos(a0), cy + arc_r * math.sin(a0)
    ax1, ay1 = cx + arc_r * math.cos(a1), cy + arc_r * math.sin(a1)
    arc = (f'<path d="M {ax0:.0f} {ay0:.0f} A {arc_r} {arc_r} 0 {large} 1 {ax1:.0f} {ay1:.0f}" '
           f'fill="none" stroke="{c2}" stroke-width="10" stroke-linecap="round" opacity=".5"/>')
    # the Veri tick mark, small and quiet, bottom-left (same paths as site.js)
    P = ['M70.27,1.32l-33.09,25.29,3.78.87c7.79,1.79,9.77,11.96,3.23,16.54l-17.28,12.12c-4.17,2.93-9.89,1.88-12.8-2.24l16.52,24.55c2.59,3.84,8.32,3.6,10.57-.45L79.46,9.27c3.27-5.88-3.84-12.04-9.19-7.95Z',
         'M14.46,43.97l22.72-17.36-25.85-5.94c-8.09-1.86-14.33,7.08-9.79,14.03l12.36,18.93c.06.1.15.17.22.27l-1.03-1.53c-1.83-2.72-1.23-6.4,1.38-8.4Z',
         'M26.91,56.14l17.28-12.12c6.54-4.59,4.56-14.75-3.23-16.54l-3.78-.87-22.72,17.36c-2.61,1.99-3.21,5.67-1.38,8.4l1.03,1.53c2.92,4.13,8.63,5.17,12.8,2.24Z']
    mark = (f'<g transform="translate(64,{H - 130}) scale(0.8)" opacity=".9">'
            f'<path fill="{c1}" d="{P[0]}"/><path fill="{c2}" d="{P[1]}"/>'
            f'<path fill="{c3}" d="{P[2]}"/></g>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="Abstract focus-ring artwork in VeriGroup brand colours">
<defs>
  <radialGradient id="glow" cx="{cx / W:.2f}" cy="{cy / H:.2f}" r="0.9">
    <stop offset="0" stop-color="{c2}" stop-opacity="0.34"/>
    <stop offset="0.55" stop-color="{c3}" stop-opacity="0.12"/>
    <stop offset="1" stop-color="#14141A" stop-opacity="0"/>
  </radialGradient>
</defs>
<rect width="{W}" height="{H}" fill="#14141A"/>
<rect width="{W}" height="{H}" fill="url(#glow)"/>
{''.join(rings)}
{''.join(ticks)}
{arc}
<circle cx="{cx}" cy="{cy}" r="7" fill="{c1}"/>
{mark}
</svg>'''

def build_heroes(posts):
    hero_dir = ROOT / "assets" / "blog-heroes"
    hero_dir.mkdir(parents=True, exist_ok=True)
    png_ok = True
    try:
        import cairosvg
    except ImportError:
        cairosvg = None
        png_ok = False
    for post in posts:
        if post["hero_override"]:
            post["hero"] = post["hero_override"]
            post["hero_png"] = post["hero_override"]
            continue
        svg = hero_svg(post)
        svg_path = hero_dir / f"{post['slug']}.svg"
        svg_path.write_text(svg, encoding="utf-8")
        post["hero"] = f"assets/blog-heroes/{post['slug']}.svg"
        if cairosvg:
            png_path = hero_dir / f"{post['slug']}.png"
            cairosvg.svg2png(bytestring=svg.encode(), write_to=str(png_path),
                             output_width=1200, output_height=630)
            post["hero_png"] = f"assets/blog-heroes/{post['slug']}.png"
        else:
            post["hero_png"] = post["hero"]     # SVG fallback if cairosvg missing
    if not png_ok:
        print("note: cairosvg not installed — social-share PNGs not generated "
              "(pages still work; link previews use the SVG).")

# ---------------------------------------------------------------- markdown -> HTML
def render_body(post):
    body = md_lib.markdown(post["body_md"], extensions=["extra"])
    # images become <figure> with the title text as a caption
    def figure(m):
        alt, src, title = m.group(1), m.group(2), m.group(3)
        caption = f"<figcaption>{title}</figcaption>" if title else ""
        return (f'<figure class="post-figure"><img src="{src}" alt="{alt}" loading="lazy">'
                f'{caption}</figure>')
    body = re.sub(r'<p><img alt="([^"]*)" src="([^"]*)"(?: title="([^"]*)")?\s*/?></p>',
                  figure, body)
    return body

# ---------------------------------------------------------------- shared fragments
def nav_html(prefix):
    return f'''<nav class="nav" data-screen-label="Blog">
  <a class="nav__logo" href="{prefix}index.html" aria-label="VeriGroup home"><img src="{prefix}assets/logos/VeriGroup-lockup.svg?v=3" alt="VeriGroup"></a>
  <button class="nav__toggle" aria-label="Menu" aria-expanded="false"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 7h16"/><path d="M4 12h16"/><path d="M4 17h16"/></svg></button>
  <div class="nav__links">
    <div class="nav__group">
      <button class="nav__link nav__link--trigger" aria-haspopup="true" aria-expanded="false">Solutions <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg></button>
      <div class="nav__menu" role="menu">
        <a role="menuitem" href="{prefix}veriplay.html"><b>VeriPlay</b><span>Role play. Made real.</span></a>
        <a role="menuitem" href="{prefix}verilens.html"><b>VeriLens</b><span>Seeing what&#39;s real.</span></a>
      </div>
    </div>
    <div class="nav__group">
      <button class="nav__link nav__link--trigger" aria-haspopup="true" aria-expanded="false">Who it&#39;s for <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg></button>
      <div class="nav__menu" role="menu">
        <a role="menuitem" href="{prefix}professional-services.html"><b>Professional Services</b><span>Advisory &amp; consulting firms</span></a>
        <a role="menuitem" href="{prefix}product-commercial.html"><b>Product &amp; Commercial Teams</b><span>Sales &amp; customer success</span></a>
        <a role="menuitem" href="{prefix}enablement-ld.html"><b>Enablement &amp; L&amp;D</b><span>Capability that sticks</span></a>
      </div>
    </div>
    <a class="nav__link" href="{prefix}index.html#clients">Clients</a>
    <a class="nav__link" href="{prefix}about.html">About</a>
    <a class="nav__link nav__link--active" href="{prefix}blog.html">Blog</a>
    <a class="nav__link" href="{prefix}contact.html">Contact</a>
    <div class="nav__cta"><a class="veri-btn veri-btn--primary veri-btn--sm" href="{prefix}contact.html">Book an intro call</a></div>
  </div>
</nav>'''

def footer_html(prefix):
    year = max(datetime.date.today().year, 2026)
    return f'''<footer class="footer">
  <div class="footer__top">
    <div class="footer__brand">
      <img src="{prefix}assets/logos/VeriGroup-lockup-light.svg" alt="VeriGroup">
      <div class="footer__tag">Making performance real — through realistic role play and evidence-led diagnostics.</div>
    </div>
    <div class="footer__col">
      <div class="footer__h">Solutions</div>
      <a href="{prefix}veriplay.html">VeriPlay</a>
      <a href="{prefix}verilens.html">VeriLens</a>
    </div>
    <div class="footer__col">
      <div class="footer__h">Company</div>
      <a href="{prefix}about.html">About us</a>
      <a href="{prefix}veriplayers.html">VeriPlayers</a>
      <a href="{prefix}blog.html">Blogs &amp; News</a>
      <a href="{prefix}contact.html">Contact</a>
    </div>
    <div class="footer__col">
      <div class="footer__h">Legal</div>
      <a href="{prefix}privacy.html">Privacy Policy</a>
      <a href="{prefix}terms.html">Terms &amp; Conditions</a>
      <a href="{prefix}cookies.html">Cookie Policy</a>
    </div>
  </div>
  <div class="footer__rule">
    <span class="veri-id"><span class="verimark" data-product="light" data-size="18"></span> © VeriGroup {year}</span>
    <span><a href="mailto:info@veri-group.com">info@veri-group.com</a> · <a href="tel:+443334440418">+44 333 444 0418</a> · Based in the UK, working globally.</span>
  </div>
  <p class="footer__legal">VeriGroup Limited — registered in England &amp; Wales, company no. 16591531. Registered office: 167–169 Great Portland Street, London, W1W 5PF.</p>
</footer>'''

def social_meta(title, description, url, image_url):
    return f'''<link rel="canonical" href="{esc(url)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{esc(SITE_NAME)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{esc(image_url)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{esc(image_url)}">'''

# ---------------------------------------------------------------- article pages
def article_jsonld(post):
    data = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": post["title"],
        "description": post["summary"],
        "datePublished": post["date"].isoformat(),
        "dateModified": post["date"].isoformat(),
        "author": {"@type": "Person", "name": post["author"]["name"],
                   "jobTitle": f"{post['author']['role']}, {SITE_NAME}"},
        "publisher": {"@type": "Organization", "name": SITE_NAME,
                      "url": SITE_URL,
                      "logo": {"@type": "ImageObject",
                               "url": f"{SITE_URL}/assets/logos/VeriGroup-lockup.svg"}},
        "image": f"{SITE_URL}/{post['hero_png']}",
        "keywords": ", ".join(post["tags"]),
        "articleSection": post["category"],
        "wordCount": len(re.findall(r"\w+", post["body_md"])),
        "url": f"{SITE_URL}/blog/{post['slug']}.html",
        "mainEntityOfPage": {"@type": "WebPage",
                             "@id": f"{SITE_URL}/blog/{post['slug']}.html"},
        "isPartOf": {"@type": "Blog", "name": f"{SITE_NAME} — {BLOG_TITLE}",
                     "url": f"{SITE_URL}/blog.html"},
    }
    return json.dumps(data, indent=1)

def build_article(post, all_posts):
    prefix = "../"
    url = f"{SITE_URL}/blog/{post['slug']}.html"
    others = [p for p in all_posts if p["slug"] != post["slug"]][:2]
    takeaways = ""
    if post["takeaways"]:
        items = "".join(f"<li>{esc(t)}</li>" for t in post["takeaways"])
        takeaways = f'''<aside class="post-brief" aria-label="Article summary">
      <div class="post-brief__label">In brief</div>
      <ul>{items}</ul>
    </aside>'''
    more_cards = "".join(f'''
      <a class="veri-card veri-card--outlined veri-card--interactive bcard" href="{p['slug']}.html" data-brand="{p['brand']}">
        <div class="bcard__media"><img src="{prefix}{p['hero']}" alt="" loading="lazy"></div>
        <div class="veri-card__body">
          <span class="veri-badge veri-badge--brand">{esc(p['category'])}</span>
          <h3 class="bcard__title">{esc(p['title'])}</h3>
          <div class="bcard__meta">{esc(p['author']['name'])} · {nice_date(p['date'])} · {p['read_time']} min read</div>
        </div>
      </a>''' for p in others)
    page = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(post['title'])} | {esc(SITE_NAME)}</title>
<meta name="description" content="{esc(post['summary'])}">
<meta name="author" content="{esc(post['author']['name'])}">
{social_meta(post['title'], post['summary'], url, f"{SITE_URL}/{post['hero_png']}")}
<link rel="icon" href="{prefix}assets/logos/VeriGroup-icon.svg" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="{esc(SITE_NAME)} blog" href="{prefix}feed.xml">
<link rel="stylesheet" href="{prefix}assets/base.css">
<link rel="stylesheet" href="{prefix}assets/blog.css">
<script type="application/ld+json">
{article_jsonld(post)}
</script>
</head>
<body data-brand="{post['brand']}">

{nav_html(prefix)}

<article class="post">
  <header class="post-hero">
    <div class="post-hero__media"><img src="{prefix}{post['hero']}" alt=""></div>
    <div class="wrap post-hero__panel">
      <nav class="post-crumb" aria-label="Breadcrumb"><a href="{prefix}blog.html">← Blogs &amp; News</a></nav>
      <span class="veri-badge veri-badge--brand">{esc(post['category'])}</span>
      <h1>{esc(post['title'])}</h1>
      <p class="post-standfirst">{esc(post['summary'])}</p>
      <div class="post-meta">
        <span class="post-meta__avatar" aria-hidden="true">{esc(post['author']['name'][0])}</span>
        <span><strong>{esc(post['author']['name'])}</strong> · {esc(post['author']['role'])}, {esc(SITE_NAME)}</span>
        <span class="post-meta__dot" aria-hidden="true">·</span>
        <time datetime="{post['date'].isoformat()}">{nice_date(post['date'])}</time>
        <span class="post-meta__dot" aria-hidden="true">·</span>
        <span>{post['read_time']} min read</span>
      </div>
    </div>
  </header>

  <div class="wrap post-layout">
    {takeaways}
    <div class="post-body">
{render_body(post)}
    </div>
    <footer class="post-tags" aria-label="Tags">
      {''.join(f'<span class="veri-badge veri-badge--neutral">{esc(t)}</span>' for t in post['tags'])}
    </footer>
  </div>
</article>

<section class="cta post-cta">
  <div class="cta__inner">
    <h2>Make performance real.</h2>
    <p class="post-cta__sub">Diagnose what's really happening with VeriLens. Improve it, measurably, with VeriPlay.</p>
    <div class="cta__btns">
      <a class="veri-btn veri-btn--on-dark veri-btn--lg" href="{prefix}contact.html">Book an intro call</a>
      <a class="veri-btn veri-btn--ghost-light veri-btn--lg" href="{prefix}veriplay.html">Explore VeriPlay</a>
    </div>
  </div>
</section>

<section class="section post-more">
  <div class="wrap">
    <span class="eyebrow">Keep reading</span>
    <h2 class="h2">More from the blog</h2>
    <div class="post-more__grid">{more_cards}
    </div>
  </div>
</section>

{footer_html(prefix)}

<script src="{prefix}assets/site.js"></script>
</body>
</html>'''
    out = ROOT / "blog" / f"{post['slug']}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")

# ---------------------------------------------------------------- blog index
def build_index(posts):
    featured = next((p for p in posts if p["featured"]), posts[0])
    rest = posts   # the grid lists every post (featured included) so filters always work
    all_tags = sorted({t for p in posts for t in p["tags"]})
    categories_present = sorted({p["category"] for p in posts})

    def card(p):
        tags = esc(json.dumps(p["tags"] + [p["category"]]))
        return f'''
      <a class="veri-card veri-card--outlined veri-card--interactive bcard" href="blog/{p['slug']}.html" data-brand="{p['brand']}" data-tags="{tags}">
        <div class="bcard__media"><img src="{p['hero']}" alt="" loading="lazy"></div>
        <div class="veri-card__body">
          <span class="veri-badge veri-badge--brand">{esc(p['category'])}</span>
          <h2 class="bcard__title">{esc(p['title'])}</h2>
          <p class="bcard__excerpt">{esc(p['summary'])}</p>
          <div class="bcard__meta">{esc(p['author']['name'])} · <time datetime="{p['date'].isoformat()}">{nice_date(p['date'])}</time> · {p['read_time']} min read</div>
        </div>
      </a>'''

    filter_buttons = '<button class="bfilter__btn bfilter__btn--active" data-filter="all">All posts</button>'
    for c in categories_present:
        filter_buttons += f'\n      <button class="bfilter__btn" data-filter="{esc(c)}">{esc(c)}</button>'
    for t in all_tags:
        if t not in categories_present:
            filter_buttons += f'\n      <button class="bfilter__btn bfilter__btn--tag" data-filter="{esc(t)}">{esc(t)}</button>'

    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "Blog",
        "name": f"{SITE_NAME} — {BLOG_TITLE}",
        "url": f"{SITE_URL}/blog.html",
        "description": BLOG_DESCRIPTION,
        "publisher": {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL},
        "blogPost": [{
            "@type": "BlogPosting",
            "headline": p["title"],
            "url": f"{SITE_URL}/blog/{p['slug']}.html",
            "datePublished": p["date"].isoformat(),
            "author": {"@type": "Person", "name": p["author"]["name"]},
            "description": p["summary"],
        } for p in posts],
    }, indent=1)

    page = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(BLOG_TITLE)} | {esc(SITE_NAME)}</title>
<meta name="description" content="{esc(BLOG_DESCRIPTION)}">
{social_meta(f"{BLOG_TITLE} | {SITE_NAME}", BLOG_DESCRIPTION, f"{SITE_URL}/blog.html", f"{SITE_URL}/{featured['hero_png']}")}
<link rel="icon" href="assets/logos/VeriGroup-icon.svg" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="{esc(SITE_NAME)} blog" href="feed.xml">
<link rel="stylesheet" href="assets/base.css">
<link rel="stylesheet" href="assets/blog.css">
<script type="application/ld+json">
{jsonld}
</script>
</head>
<body data-brand="group">

{nav_html("")}

<header class="bhead">
  <div class="wrap">
    <span class="eyebrow">{esc(BLOG_TITLE)}</span>
    <h1 class="bhead__title">Straight talk on commercial performance.</h1>
    <p class="lead">{esc(BLOG_DESCRIPTION)}</p>
  </div>
</header>

<section class="section bfeat-section">
  <div class="wrap">
    <a class="veri-card veri-card--elevated veri-card--interactive bfeat" href="blog/{featured['slug']}.html" data-brand="{featured['brand']}">
      <div class="bfeat__media"><img src="{featured['hero']}" alt=""></div>
      <div class="bfeat__body">
        <div class="bfeat__badges"><span class="veri-badge veri-badge--brand">{esc(featured['category'])}</span><span class="veri-badge veri-badge--neutral">Latest</span></div>
        <h2 class="bfeat__title">{esc(featured['title'])}</h2>
        <p class="bfeat__excerpt">{esc(featured['summary'])}</p>
        <div class="bcard__meta">{esc(featured['author']['name'])} · <time datetime="{featured['date'].isoformat()}">{nice_date(featured['date'])}</time> · {featured['read_time']} min read</div>
        <span class="veri-btn veri-btn--primary veri-btn--md bfeat__btn">Read the article</span>
      </div>
    </a>
  </div>
</section>

<section class="section bgrid-section" aria-label="All articles">
  <div class="wrap">
    <div class="bfilter" role="group" aria-label="Filter articles by topic">
      {filter_buttons}
    </div>
    <div class="bgrid">{''.join(card(p) for p in rest) if rest else ''}
    </div>
    <p class="bgrid__empty" hidden>No posts match that topic yet.</p>
  </div>
</section>

{footer_html("")}

<script src="assets/site.js"></script>
<script>
/* Tag / category filtering — progressive enhancement, page works without it. */
(function () {{
  var buttons = document.querySelectorAll('.bfilter__btn');
  var cards = document.querySelectorAll('.bgrid .bcard');
  var empty = document.querySelector('.bgrid__empty');
  buttons.forEach(function (btn) {{
    btn.addEventListener('click', function () {{
      buttons.forEach(function (b) {{ b.classList.remove('bfilter__btn--active'); }});
      btn.classList.add('bfilter__btn--active');
      var f = btn.getAttribute('data-filter');
      var shown = 0;
      cards.forEach(function (card) {{
        var tags = JSON.parse(card.getAttribute('data-tags') || '[]');
        var show = (f === 'all') || tags.indexOf(f) !== -1;
        card.style.display = show ? '' : 'none';
        if (show) shown++;
      }});
      if (empty) empty.hidden = shown !== 0;
    }});
  }});
}})();
</script>
</body>
</html>'''
    (ROOT / "blog.html").write_text(page, encoding="utf-8")

# ---------------------------------------------------------------- sitemap / feed
def build_sitemap(posts):
    today = datetime.date.today().isoformat()
    urls = []
    for page in CORE_PAGES:
        loc = SITE_URL + "/" if page == "index.html" else f"{SITE_URL}/{page}"
        urls.append(f"  <url><loc>{loc}</loc><lastmod>{today}</lastmod></url>")
    for p in posts:
        urls.append(f"  <url><loc>{SITE_URL}/blog/{p['slug']}.html</loc>"
                    f"<lastmod>{p['date'].isoformat()}</lastmod></url>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           + "\n".join(urls) + "\n</urlset>\n")
    (ROOT / "sitemap.xml").write_text(xml, encoding="utf-8")

def build_feed(posts):
    items = []
    for p in posts:
        items.append(f'''  <item>
    <title>{esc(p["title"])}</title>
    <link>{SITE_URL}/blog/{p["slug"]}.html</link>
    <guid isPermaLink="true">{SITE_URL}/blog/{p["slug"]}.html</guid>
    <pubDate>{rfc822(p["date"])}</pubDate>
    <author>info@veri-group.com ({esc(p["author"]["name"])})</author>
    <category>{esc(p["category"])}</category>
    <description>{esc(p["summary"])}</description>
  </item>''')
    feed = f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>{esc(SITE_NAME)} — {esc(BLOG_TITLE)}</title>
  <link>{SITE_URL}/blog.html</link>
  <atom:link href="{SITE_URL}/feed.xml" rel="self" type="application/rss+xml"/>
  <description>{esc(BLOG_DESCRIPTION)}</description>
  <language>en-gb</language>
  <lastBuildDate>{rfc822(posts[0]["date"])}</lastBuildDate>
{chr(10).join(items)}
</channel>
</rss>
'''
    (ROOT / "feed.xml").write_text(feed, encoding="utf-8")

def build_robots():
    (ROOT / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")

# ---------------------------------------------------------------- main
def main():
    posts = load_posts()
    build_heroes(posts)
    for post in posts:
        build_article(post, posts)
    build_index(posts)
    build_sitemap(posts)
    build_feed(posts)
    build_robots()
    print(f"Built {len(posts)} post(s):")
    for p in posts:
        star = " (featured)" if p is posts[0] or p["featured"] else ""
        print(f"  blog/{p['slug']}.html — {p['title']}{star}")
    print("Rebuilt blog.html, sitemap.xml, feed.xml, robots.txt")

if __name__ == "__main__":
    main()
