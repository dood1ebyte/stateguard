"""Tiny helper: write slide-N.html files for a post from Python strings.
Usage in a post's build.py:  from slides import write_post; write_post(dir, period, slides)
Each slide is (body_html, has_number). Footer and page count are added here."""
import os, re

HEAD = '<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="../../kit/style.css"></head><body>'
NUM_NOTE = 'Controlled tests with injected faults · not production data'
REPO = 'github.com/dood1ebyte/stateguard'

def write_post(d, period, slides):
    n = len(slides)
    for f in os.listdir(d):
        if re.match(r'slide-\d+\.(html|jpg)$', f):
            os.remove(os.path.join(d, f))
    for i, (body, has_number) in enumerate(slides, 1):
        note = NUM_NOTE if has_number else REPO
        html = (HEAD + '<div class="slide"><div class="top"><span class="brand">StateGuard</span>'
                f'<span>Build log · {period}</span></div><div class="main">{body}</div>'
                f'<div class="foot"><span class="note">{note}</span><span class="page">{i}/{n}</span></div>'
                '</div></body></html>\n')
        with open(os.path.join(d, f'slide-{i}.html'), 'w') as fh:
            fh.write(html)
