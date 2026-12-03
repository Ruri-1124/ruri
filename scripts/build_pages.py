# 產生給 Google 看的「分類排行」靜態頁面＋sitemap.xml
# 做法：用無頭瀏覽器打開網站本身（index.html），把每個分類畫出來的商品卡片讀下來，
# 再寫成一般的 HTML 頁面（例如 /japan-makeup/），這樣 Google 不用跑 JavaScript 也看得到商品。
# 商品名稱、價格、連結都跟網站上一模一樣，不另外改寫。
import html, json, os, re, sys, threading, datetime, functools
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://ruribeauty.tw"
MAX_ITEMS = 30

# slug（網址）、網站裡的分頁、標題、說明
PAGES = [
    ("japan-makeup", "makeup", "日本彩妝排行", "日本樂天「底妝・彩妝」每日熱賣排行：粉底、蜜粉、唇膏、眼影、睫毛膏，附中文商品名、日幣與台幣價格。"),
    ("japan-skincare", "skincare", "日本保養排行", "日本樂天「保養」每日熱賣排行：卸妝、洗面乳、化妝水、精華、乳霜、面膜、防曬，附中文商品名與價格。"),
    ("japan-hair", "hair", "日本髮品排行", "日本樂天「護髮・造型」每日熱賣排行：洗髮精、護髮、髮油、造型品，附中文商品名與價格。"),
    ("japan-body", "bodycare", "日本身體・沐浴排行", "日本樂天身體保養與沐浴每日熱賣：身體乳、護手霜、沐浴乳、體香、泡澡用品。"),
    ("japan-daily", "daily", "日本日用品排行", "日本樂天日用品每日熱賣：洗衣精、柔軟精、牙刷牙膏、雨傘、水壺、環保袋。"),
    ("japan-beauty-devices", "device", "日本美容家電排行", "日本樂天美容家電每日熱賣：吹風機、離子夾、美顏器，附電壓提醒與價格。"),
    ("korea-beauty", "oy", "韓國美妝熱賣", "Olive Young 暢銷與熱門韓國彩妝保養，加上在日本也很紅的韓系商品。"),
    ("beauty-awards", "awards", "日本美妝大賞得獎商品", "@cosme、LIPS、MAQUIA、VOCE 等日本美妝大賞的得獎商品整理。"),
    ("creators", "creators", "化妝師與美妝創作者推薦", "整理化妝師、YouTuber、IG 與小紅書美妝創作者推薦的日韓商品。"),
]

EXTRACT = r"""
() => [...document.querySelectorAll('main article.card:not(.mini)')].map(c => {
  const t = s => (c.querySelector(s)?.textContent || '').replace(/\s+/g, ' ').trim();
  const price = c.querySelector('.price');
  return {
    rank: t('.rank'), brand: t('.brand > span:first-child'), kind: t('.brand .flag'),
    name: t('.nm'), desc: t('.desc'), rate: t('.rate'), meta: t('.meta'), why: t('.why'),
    awards: [...c.querySelectorAll('.aw')].map(a => a.textContent.trim()),
    tags: [...c.querySelectorAll('.tag')].map(a => a.textContent.trim()),
    volt: t('.volt'),
    priceMain: price ? (price.childNodes[0]?.textContent || '').trim() : '',
    priceSub: price ? (price.querySelector('small')?.textContent || '').trim() : '',
    img: c.querySelector('.pic img')?.getAttribute('src') || '',
    buy: [...c.querySelectorAll('.bottom a[href]')].map(a => ({ href: a.href, text: a.textContent.replace(/\s+/g, ' ').trim() })),
  };
})
"""

E = html.escape

# 子頁面（分類排行、文章、關於）共用的頁首：logo、搜尋、回首頁按鈕＋跟首頁一樣的分類選單（2026-12-02）
TOPNAV = [("首頁", "/"), ("彩妝", "/#makeup"), ("保養", "/#skincare"), ("髮品", "/#hair"), ("身體・沐浴", "/#bodycare"),
          ("日用品", "/#daily"), ("美容家電", "/#device"), ("🏆 年度熱門", "/#awards"), ("本月熱門", "/#month"),
          ("韓國美妝", "/#oy"), ("達人推薦", "/#creators"), ("Hands・無印", "/#shops"), ("📝 美妝文章", "/articles/"), ("🐥 關於 ruri", "/about/")]
NAV_CSS = """header.sh{background:#fff;border-bottom:1px solid #EADCD6;position:sticky;top:0;z-index:20}
.sh .w1{display:flex;align-items:center;gap:12px;height:60px}.sh a.lg{display:flex;align-items:center;gap:8px;color:#3E3133;text-decoration:none;font-weight:700;letter-spacing:.06em;flex:none}.sh a.lg img{width:34px;height:34px}
.sh form{flex:1;max-width:440px;margin-left:auto}.sh input{width:100%;border:1px solid #EADCD6;border-radius:999px;padding:9px 16px;font-size:15px;background:#FBF6F2;font-family:inherit}
.sh .home{flex:none;background:#B05C6B;color:#fff;text-decoration:none;border-radius:999px;padding:8px 16px;font-weight:700;font-size:14px}
.sh nav .w2{height:auto!important;align-items:center}.sh nav a,.sh .home{font-weight:500}.sh .home{font-weight:700}
.sh nav{border-top:1px solid #F3E8E3;background:#FBF6F2}.sh nav .w2{display:flex;gap:4px;overflow-x:auto;scrollbar-width:none;padding-top:6px;padding-bottom:6px}.sh nav .w2::-webkit-scrollbar{display:none}
.sh nav a{flex:none;color:#3E3133;text-decoration:none;padding:7px 12px;border-radius:999px;font-size:15px;white-space:nowrap}.sh nav a:hover{background:#F3E4DE}.sh nav a[aria-current]{background:#B05C6B;color:#fff}
@media(min-width:641px){.sh nav .w2{flex-wrap:wrap;justify-content:center;max-width:1240px}.sh nav a{padding:7px 10px}}
@media(max-width:640px){.sh .home{margin-left:auto}.sh nav .w2{-webkit-mask-image:linear-gradient(90deg,#000 88%,transparent)}.sh .w1{height:auto;flex-wrap:wrap;padding-top:8px;padding-bottom:8px}.sh a.lg span{display:none}.sh form{order:3;flex-basis:100%;max-width:none}}
"""


def site_header(cur=""):
    links = "".join(f'<a href="{h}"{" aria-current=page" if h == cur else ""}>{t}</a>' for t, h in TOPNAV)
    return (f'<header class="sh"><div class="w w1"><a class="lg" href="/"><img src="/logo-bird.png" alt=""><span>RURI 日韓熱賣情報站</span></a>'
            f'<form action="/" onsubmit="var q=this.q.value.trim();if(q)location.href=\'/#search/\'+encodeURIComponent(q);return false;"><input name="q" type="search" placeholder="搜尋品牌或商品，例如 ReFa、卸妝油" aria-label="搜尋"></form>'
            f'<a class="home" href="/">← 回首頁</a></div><nav aria-label="網站選單"><div class="w w2">{links}</div></nav></header>')


def patch_static(path, cur):
    """把手動做的頁面（文章、關於）的頁首換成共用頁首，CSS 也補上"""
    if not os.path.isfile(path): return
    t = open(path, encoding="utf-8").read()
    t2 = re.sub(r'<header[^>]*>.*?</header>', lambda m: site_header(cur), t, count=1, flags=re.S)
    nav = "/*nav*/" + NAV_CSS + "/*/nav*/"
    if "/*nav*/" in t2:  # 有標記：只換標記中間
        t2 = re.sub(r'/\*nav\*/.*?/\*/nav\*/', lambda m: nav, t2, count=1, flags=re.S)
    elif NAV_CSS in t2:  # 跟現在一樣的頁首樣式：加上標記就好
        t2 = t2.replace(NAV_CSS, nav, 1)
    elif "header.sh{" not in t2:
        t2 = t2.replace("</style>", nav + "</style>", 1)
    else:  # 舊頁面：頁首樣式放在最後面
        t2 = re.sub(r'header\.sh\{.*?(?=</style>)', lambda m: nav, t2, count=1, flags=re.S)
    if t2 != t: open(path, "w", encoding="utf-8").write(t2)


def serve():
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    handler = functools.partial(Quiet, directory=ROOT)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def full_name(p):
    b, n = p["brand"].strip(), p["name"].strip()
    first = b.split(" ")[0].lower() if b else ""
    return n if (not b or (first and first in n.lower())) else f"{b} {n}"


def card_html(p, i):
    img = f'<img src="{E(p["img"])}" alt="{E(full_name(p))}" loading="{"eager" if i < 4 else "lazy"}" width="240" height="240">' if p["img"] else ""
    rank = f'<span class="rk">{E(p["rank"])}</span>' if p["rank"] else ""
    bits = []
    if p["desc"]: bits.append(f'<p class="ds">{E(p["desc"])}</p>')
    for a in p["awards"]: bits.append(f'<span class="aw">{E(a)}</span>')
    if p["rate"]: bits.append(f'<p class="rt">{E(p["rate"])}</p>')
    if p["meta"]: bits.append(f'<p class="mt">{E(p["meta"])}</p>')
    if p["why"]: bits.append(f'<p class="wy">{E(p["why"])}</p>')
    if p["tags"]: bits.append('<p class="tg">' + " ".join(E(t) for t in p["tags"]) + "</p>")
    if p["volt"]: bits.append(f'<p class="vt">{E(p["volt"])}</p>')
    price = f'<p class="pr"><b>{E(p["priceMain"])}</b> <small>{E(p["priceSub"])}</small></p>' if (p["priceMain"] or p["priceSub"]) else ""
    buy = "".join(f'<a class="by" href="{E(b["href"])}" target="_blank" rel="sponsored noopener">{E(b["text"])}</a>' for b in p["buy"][:2])
    return f'''<li class="it"><div class="pc">{img}{rank}</div><div class="bd">
<p class="br">{E(p["brand"])}<span>{E(p["kind"])}</span></p><h3>{E(full_name(p))}</h3>{"".join(bits)}{price}<div class="bys">{buy}</div></div></li>'''


CSS = NAV_CSS + """*{box-sizing:border-box}body{margin:0;background:#FBF6F2;color:#3E3133;font-family:"Noto Sans TC","PingFang TC","Microsoft JhengHei",sans-serif;line-height:1.6}
a{color:#B05C6B}header{background:#fff;border-bottom:1px solid #EADCD6}.w{max-width:1100px;margin:0 auto;padding:0 16px}
header .w{display:flex;align-items:center;gap:10px;height:60px}header a.lg{display:flex;align-items:center;gap:8px;color:inherit;text-decoration:none;font-weight:700;letter-spacing:.06em}header img{width:34px;height:34px}
nav.cats{display:flex;gap:8px;overflow-x:auto;padding:12px 0}nav.cats a{flex:none;padding:6px 14px;border:1px solid #EADCD6;border-radius:999px;background:#fff;text-decoration:none;color:#3E3133;font-size:14px}nav.cats a[aria-current]{background:#B05C6B;color:#fff;border-color:#B05C6B}
.bc{font-size:13px;color:#8A7472;margin:6px 0}.bc a{color:#8A7472}h1{font-size:28px;margin:4px 0}.lead{color:#5d4a4c;margin:6px 0 4px}.up{font-size:13px;color:#8A7472}
.cta{display:inline-block;margin:12px 0 4px;background:#B05C6B;color:#fff;text-decoration:none;padding:10px 20px;border-radius:999px;font-weight:700}
ol.ls{list-style:none;padding:0;margin:18px 0;display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px}\n@media(max-width:600px){ol.ls{grid-template-columns:1fr 1fr;gap:10px}.bd{padding:10px}h3{font-size:14px}.by{font-size:13px;padding:7px 6px}.pr b{font-size:16px}h1{font-size:24px}}
.it{background:#fff;border:1px solid #EFE2DA;border-radius:18px;overflow:hidden;display:flex;flex-direction:column;min-width:0}
.pc{position:relative;background:#F6EDE9;aspect-ratio:1}.pc img{width:100%;height:100%;object-fit:contain;display:block}
.rk{position:absolute;left:10px;top:10px;min-width:32px;height:32px;padding:0 8px;border-radius:999px;background:#3E3133;color:#fff;display:grid;place-items:center;font-weight:700}
.bd{padding:12px 14px 14px;display:flex;flex-direction:column;gap:4px;min-width:0;flex:1}.bd p{margin:0}.br{font-size:13px;color:#8A7472;display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap}
h3{font-size:16px;margin:0;overflow-wrap:anywhere}.ds,.mt,.wy,.tg,.vt{font-size:13px;color:#6b5658;overflow-wrap:anywhere}.rt{font-size:13px;color:#B07A2A}
.aw{display:inline-block;font-size:12px;background:#FBF1DC;border-radius:8px;padding:1px 8px;margin-right:4px}
.pr{margin-top:auto!important;padding-top:6px}.pr b{font-size:18px}.pr small{color:#8A7472}.bys{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
.by{flex:1;text-align:center;background:#EE4D2D;color:#fff;text-decoration:none;padding:8px 10px;border-radius:999px;font-weight:700;font-size:14px;white-space:nowrap}.by+.by{background:#fff;color:#B05C6B;border:1px solid #EADCD6}
section.ab{background:#fff;border:1px solid #EFE2DA;border-radius:18px;padding:14px 18px;margin:18px 0;font-size:14px}section.ab h2{font-size:17px;margin:0 0 6px;color:#B05C6B}
footer{font-size:12px;color:#8A7472;padding:20px 0 40px}"""


def nav(cur):
    return '<nav class="cats" aria-label="排行分類">' + "".join(
        f'<a href="/{s}/"{" aria-current=page" if s == cur else ""}>{E(t)}</a>' for s, _, t, _ in PAGES) + "</nav>"


def page_html(slug, key, title, desc, items, updated):
    url = f"{SITE}/{slug}/"
    full = f"{title}｜ruri 日韓熱賣情報站"
    ld = [
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "ruri 日韓熱賣情報站", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "排行一覽", "item": SITE + "/rankings/"},
            {"@type": "ListItem", "position": 3, "name": title, "item": url}]},
        {"@context": "https://schema.org", "@type": "ItemList", "name": title, "numberOfItems": len(items),
         "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": full_name(p)} for i, p in enumerate(items)]},
    ]
    og_img = next((p["img"] for p in items if p["img"]), SITE + "/icon-512.png")
    top = "、".join(full_name(p) for p in items[:3])
    return f'''<!doctype html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(full)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website"><meta property="og:url" content="{url}"><meta property="og:title" content="{E(full)}">
<meta property="og:description" content="{E(desc)}"><meta property="og:image" content="{E(og_img)}">
<link rel="icon" href="/favicon.png">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-PX05E4CEZC"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag("js",new Date());gtag("config","G-PX05E4CEZC",{{anonymize_ip:true}});</script>
<style>{CSS}</style>
</head>
<body>
{site_header("/#" + key)}
<main class="w">
{nav(slug)}
<p class="bc"><a href="/">首頁</a> › <a href="/rankings/">排行一覽</a> › {E(title)}</p>
<h1>{E(title)}</h1>
<p class="lead">{E(desc)}</p>
<p class="up">資料更新：{E(updated)}（每天台灣時間早上 6 點左右自動更新）{f"・今天前幾名：{E(top)}" if top else ""}</p>
<a class="cta" href="/#{key}">到網站看完整排行（可依品項、膚質、價格篩選）›</a>
<ol class="ls">
{"".join(card_html(p, i) for i, p in enumerate(items))}
</ol>
<section class="ab"><h2>這份排行怎麼來的</h2>
<p>排行與價格來自公開的購物網站與美妝大賞資料，ruri 每天自動整理，並加上台灣慣用的中文商品名。評價與心得是整理自網路上的公開資訊，不代表本站的使用經驗，也不代表商品效果。價格為日本或韓國當地售價，台幣為估算；台灣通路的組合與價格可能不同，請以各平台頁面為準。</p>
<p>商品若有法規或安全疑慮（例如睫毛美容液、生髮、染髮類），本站不會放上排行，所以名次是依本站實際列出的順序。</p></section>
</main>
<footer class="w">本站含蝦皮、樂天、Olive Young 聯盟連結，透過連結購買本站可能獲得分潤，價格不會因此改變。本站不販售任何商品，也不是任何品牌或平台的官方網站。<a href="/privacy.html">隱私權說明</a></footer>
</body>
</html>
'''


def hub_html(done, updated):
    lis = "".join(f'<li class="it"><div class="bd"><h3><a href="/{s}/">{E(t)}</a></h3><p class="ds">{E(d)}</p><p class="mt">目前 {n} 樣</p></div></li>' for s, t, d, n in done)
    return f'''<!doctype html>
<html lang="zh-Hant-TW"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>日韓美妝排行一覽｜ruri 日韓熱賣情報站</title>
<meta name="description" content="日本樂天彩妝、保養、髮品、身體、日用品、美容家電每日排行，韓國 Olive Young 熱賣，以及日本美妝大賞與達人推薦，一頁看完所有分類。">
<link rel="canonical" href="{SITE}/rankings/"><link rel="icon" href="/favicon.png"><style>{CSS}</style></head>
<body>{site_header()}
<main class="w"><p class="bc"><a href="/">首頁</a> › 排行一覽</p><h1>日韓美妝排行一覽</h1>
<p class="up">資料更新：{E(updated)}</p><ol class="ls">{lis}</ol></main>
<footer class="w"><a href="/privacy.html">隱私權說明</a></footer></body></html>
'''


def load_articles():
    try:
        arts = json.load(open(os.path.join(ROOT, "data", "articles.json"), encoding="utf-8")).get("articles", [])
    except Exception:
        return []
    return [a for a in arts if os.path.isfile(os.path.join(ROOT, "articles", a["slug"], "index.html"))]


def articles_html(arts):
    cards = "".join(f'''<li><a class="ac" href="/articles/{E(a["slug"])}/"><span class="acp"><img src="/{E(a["cover"])}" alt="" width="1200" height="630" loading="{"eager" if i < 2 else "lazy"}"></span>
<span class="acb">{f'<span class="act">{E(a.get("tag", ""))}</span>' if a.get("tag") else ""}<b>{E(a["title"])}</b><small>{E(a.get("desc", ""))}</small><time>{E(a.get("date", ""))}</time></span></a></li>''' for i, a in enumerate(arts))
    css = CSS + """.al{list-style:none;padding:0;margin:18px 0;display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:18px}
.ac{display:flex;flex-direction:column;height:100%;background:#fff;border:1px solid #EFE2DA;border-radius:18px;overflow:hidden;text-decoration:none;color:#3E3133;transition:transform .15s,box-shadow .15s}
.ac:hover{transform:translateY(-2px);box-shadow:0 10px 24px rgba(62,49,51,.12)}.acp{display:block;aspect-ratio:1200/630;background:#F6EDE9}.acp img{width:100%;height:100%;object-fit:cover;display:block}
.acb{display:flex;flex-direction:column;gap:6px;padding:14px 16px 16px}.act{align-self:flex-start;font-size:12px;background:#FBF1DC;border-radius:8px;padding:1px 8px}.acb b{font-size:17px;line-height:1.45}
.acb small{font-size:13px;color:#6b5658;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.acb time{font-size:12px;color:#8A7472}"""
    return f'''<!doctype html>
<html lang="zh-Hant-TW"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>日韓美妝文章｜ruri 日韓熱賣情報站</title>
<meta name="description" content="ruri 整理的日韓美妝主題文章：美妝大賞、人氣商品比較、選購重點，附日本價格和網路心得。">
<link rel="canonical" href="{SITE}/articles/"><link rel="icon" href="/favicon.png">
<meta property="og:title" content="日韓美妝文章｜ruri 日韓熱賣情報站"><meta property="og:image" content="{SITE}/{E(arts[0]["cover"])}">
<script async src="https://www.googletagmanager.com/gtag/js?id=G-PX05E4CEZC"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag("js",new Date());gtag("config","G-PX05E4CEZC",{{anonymize_ip:true}});</script>
<style>{css}</style></head><body>
{site_header("/articles/")}
<main class="w"><p class="bc"><a href="/">首頁</a> › 文章</p><h1>日韓美妝文章</h1>
<p class="lead">美妝大賞、人氣商品比較和選購重點，點圖片看整篇文章。</p>
<ol class="al">{cards}</ol>
<p><a class="cta" href="/rankings/">看每天更新的排行一覽 ›</a></p></main>
<footer class="w">本站含聯盟連結，透過連結購買本站可能獲得分潤，價格不會因此改變。<a href="/privacy.html">隱私權說明</a></footer></body></html>
'''


def main():
    srv = serve()
    base = f"http://127.0.0.1:{srv.server_address[1]}/"
    latest = json.load(open(os.path.join(ROOT, "data", "latest.json"), encoding="utf-8"))
    updated = str(latest.get("updated", ""))[:10] or datetime.date.today().isoformat()
    done = []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        for slug, key, title, desc in PAGES:
            pg.goto(base + "index.html#" + key)
            try:
                pg.wait_for_selector("main article.card:not(.mini)", timeout=20000)
            except Exception:
                print("沒有商品，略過", slug); continue
            pg.wait_for_timeout(500)
            items = [p for p in pg.evaluate(EXTRACT) if p["name"]][:MAX_ITEMS]
            if len(items) < 3:
                print("商品太少，略過", slug); continue
            os.makedirs(os.path.join(ROOT, slug), exist_ok=True)
            with open(os.path.join(ROOT, slug, "index.html"), "w", encoding="utf-8") as f:
                f.write(page_html(slug, key, title, desc, items, updated))
            done.append((slug, title, desc, len(items)))
            print(slug, len(items))
        b.close()
    srv.shutdown()
    if not done:
        sys.exit("一頁都沒產生，保留舊的頁面")
    os.makedirs(os.path.join(ROOT, "rankings"), exist_ok=True)
    with open(os.path.join(ROOT, "rankings", "index.html"), "w", encoding="utf-8") as f:
        f.write(hub_html(done, updated))
    today = datetime.date.today().isoformat()
    urls = [("", "daily", "1.0"), ("rankings/", "daily", "0.9")] + [(s + "/", "daily", "0.8") for s, *_ in done]
    arts = load_articles()
    for a in arts: patch_static(os.path.join(ROOT, "articles", a["slug"], "index.html"), "/articles/")
    patch_static(os.path.join(ROOT, "about", "index.html"), "/about/")
    if arts:
        with open(os.path.join(ROOT, "articles", "index.html"), "w", encoding="utf-8") as f:
            f.write(articles_html(arts))
        urls.append(("articles/", "weekly", "0.7"))
        urls += [(f"articles/{a['slug']}/", "monthly", "0.7") for a in arts]
    if os.path.isfile(os.path.join(ROOT, "about", "index.html")): urls.append(("about/", "monthly", "0.5"))
    urls += [("privacy.html", "yearly", "0.2")]
    with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for u, cf, pr in urls:
            f.write(f"  <url><loc>{SITE}/{u}</loc><lastmod>{today}</lastmod><changefreq>{cf}</changefreq><priority>{pr}</priority></url>\n")
        f.write("</urlset>\n")


if __name__ == "__main__":
    main()
