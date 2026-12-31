"""Render a static blog chart (a docs/first-study/charts/*.html template with __DATA__) from results/first-study.json to a PNG.
Needs node with playwright and the Inter font.

    python docs/first-study/charts/render.py docs/first-study/charts/clocktower-final-ratings.png
    python docs/first-study/charts/render.py docs/first-study/charts/clocktower-detection-deception.png docs/first-study/charts/split-ratings.html
"""
import json,sys,subprocess,pathlib
import tempfile; S=pathlib.Path(tempfile.mkdtemp())
t=open(sys.argv[2] if len(sys.argv)>2 else 'docs/first-study/charts/final-ratings.html').read().replace('__DATA__',open('results/first-study.json').read())
(S/'chart.html').write_text(t)
js="""const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1200,height:900},deviceScaleFactor:2});
await p.goto('file://%s');await p.evaluate(()=>document.fonts.ready);await (await p.$('.wrap')).screenshot({path:'%s'});await b.close()})()"""%(S/'chart.html',sys.argv[1])
subprocess.run(['node','-e',js],check=True)
