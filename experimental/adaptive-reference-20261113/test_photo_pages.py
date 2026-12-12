"""Exercise offline pages with a disposable local browser. Never submit ballots."""
from pathlib import Path
import sys
from urllib.parse import unquote
from collections import Counter



def main(root, executable):
    from playwright.sync_api import sync_playwright
    from score_photo_panel import read, sha, ensure, load
    from decode_review import decode
    keys = read(root/'评审解码.json')
    boards = (root/'boards.sha256').read_text(encoding='utf-8').splitlines()
    ensure(len(boards)==16,'count')
    for line in boards:
        digest,name=line.split('  ',1)
        file=root/'高清六图'/name
        ensure(sha(file)==digest and load(file).size==(3648,1990),name)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=executable,headless=True)
        p=browser.new_page(viewport={'width':1536,'height':960},accept_downloads=True)
        errors=[]
        p.on('pageerror',lambda err:errors.append(str(err)))
        p.on('requestfailed',lambda req:errors.append(req.url))
        for page in ('结论.html','打开对照.html','匿名评审/开始评审.html'):
            p.goto((root/page).as_uri())
            for href in p.locator('a').evaluate_all('(a)=>a.map(v=>v.getAttribute("href"))'):
                if not href.startswith('https://'):
                    link = (root/page).parent/unquote(href.split('#')[0])
                    ensure(link.is_file(),link)
            p.wait_for_function('document.images.length>0 && Array.from(document.querySelectorAll("img[src]")).every(i=>i.complete&&i.naturalWidth)')
        p.goto((root/'打开对照.html').as_uri())
        ensure(p.locator('#sel option').count()==48,'gallery')
        for i in range(48):
            p.select_option('#sel',str(i))
            p.wait_for_function("Array.from(document.querySelectorAll('.tile img')).filter(i=>i.complete&&i.naturalWidth).length===6")
            for href in p.locator('#notes a').evaluate_all('(a)=>a.map(v=>v.getAttribute("href"))'):
                ensure((root/unquote(href)).is_file(),href)
        p.locator('[data-go=W06]').first.click()
        p.locator('.tile').nth(4).click()
        p.locator('#scale').evaluate("s=>{s.value=3;s.dispatchEvent(new Event('input'))}")
        p.keyboard.press('6')
        ensure('剪映' in p.inner_text('#which') and p.input_value('#scale')=='3','zoom')
        p.keyboard.press('Escape')
        p.locator('[data-go=W07]').click()
        p.wait_for_function("Array.from(document.querySelectorAll('.tile img')).every(i=>i.complete&&i.naturalWidth)")
        ensure(p.evaluate('document.documentElement.scrollWidth<=innerWidth'),'overflow')
        p.goto((root/'匿名评审/开始评审.html').as_uri())
        ensure(p.locator('#jump option').count()==27,'review')
        pairs=Counter()
        for i in range(27):
            p.select_option('#jump',str(i))
            p.wait_for_function('Array.from(document.images).every(i=>i.complete&&i.naturalWidth===621&&i.naturalHeight===414)')
            k=p.locator('#jump option:checked').inner_text().split()[1]
            a,b=[keys[k][p.get_attribute('#'+m,'src')] for m in ['a','b']]
            ensure('tuned' in (a,b),k)
            pairs[k,b if a=='tuned' else a]+=1
        ensure(len(pairs)==27 and max(pairs.values())==1,'balanced')
        p.select_option('#jump','0')
        p.locator('input[value="平局"]').first.check()
        p.click('#next')
        p.click('#prev')
        ensure(p.locator('input:checked').count()==1,'retain')
        with p.expect_download() as download:
            p.click('#save')
        ballot=read(download.value.path())
        ensure(ballot['items'][0]['answers']==['平局']+[None]*9,'test export')
        ensure(len(decode(keys,ballot))==27,'decode')
        download.value.delete()
        ensure(not errors,errors)
        browser.close()
        print('16 boards, 48 cases, zoom, switch, 27 randomized pairs, partial export: OK')


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(),sys.argv[2])
