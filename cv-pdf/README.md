# CV PDF

Builds a PDF of [`CV.md`](../CV.md), styled like the original Figma CV. You only need Python 3 and Google Chrome.

```bash
python3 cv-pdf/build.py            # full CV  -> cv-pdf/out/cv.pdf
python3 cv-pdf/build.py --short    # 2 pages  -> cv-pdf/out/cv-short.pdf
```

Options:

- `--short` keeps recent roles only, with at most 3 bullets each. Use it for recruiters and job applications.
- `--title "Senior Platform Engineer"` overrides the headline under your name, so you can tailor it per role.
- `--html-only` writes the HTML without making a PDF, which is handy for tweaking `style.css` in a browser.

Output goes to `cv-pdf/out/`, which git ignores.
