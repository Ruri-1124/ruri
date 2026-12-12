# 用酷澎 Partners API（deeplink）把 data/coupang.json 裡的品牌搜尋網址轉成分潤連結
# 金鑰放在 GitHub Secrets：COUPANG_ACCESS_KEY、COUPANG_SECRET_KEY（不寫在任何檔案裡）
# 只轉還沒有 link 的品牌；加參數 --all 會全部重轉
import hashlib, hmac, json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

DOMAIN = "https://api-gateway.tw.coupang.com"
PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/deeplink"
AK = os.environ.get("COUPANG_ACCESS_KEY", "").strip()
SK = os.environ.get("COUPANG_SECRET_KEY", "").strip()
FILE = "data/coupang.json"

def auth(method, path):
    dt = datetime.now(timezone.utc).strftime("%y%m%dT%H%M%SZ")
    sig = hmac.new(SK.encode(), (dt + method + path).encode(), hashlib.sha256).hexdigest()
    return f"CEA algorithm=HmacSHA256, access-key={AK}, signed-date={dt}, signature={sig}"

def deeplink(urls, sub_id):
    body = {"coupangUrls": urls}
    if sub_id: body["subId"] = sub_id
    req = urllib.request.Request(DOMAIN + PATH, data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": auth("POST", PATH), "Content-Type": "application/json;charset=UTF-8"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        return {"rCode": str(e.code), "rMessage": e.read().decode("utf-8", "replace")[:300]}

def main():
    if not AK or not SK:
        sys.exit("沒有找到 COUPANG_ACCESS_KEY / COUPANG_SECRET_KEY，請先在 GitHub Secrets 設定")
    d = json.load(open(FILE, encoding="utf-8"))
    todo = [b for b in d["brands"] if "--all" in sys.argv or not b.get("link")]
    print(f"要轉換 {len(todo)} 個品牌")
    sub = d.get("subId") or ""
    done = 0
    for i in range(0, len(todo), 20):
        chunk = todo[i:i + 20]
        res = deeplink([b["search"] for b in chunk], sub)
        if str(res.get("rCode")) != "0" and sub:
            print("帶 subId 失敗，改成不帶 subId 再試一次：", res.get("rMessage", "")[:200])
            sub = ""; res = deeplink([b["search"] for b in chunk], "")
        if str(res.get("rCode")) != "0":
            sys.exit("酷澎 API 回傳錯誤：" + json.dumps(res, ensure_ascii=False)[:400])
        got = {x.get("originalUrl"): x.get("shortenUrl") for x in res.get("data") or []}
        for b in chunk:
            if got.get(b["search"]): b["link"] = got[b["search"]]; done += 1
        time.sleep(2)
    d["updated"] = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    json.dump(d, open(FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"完成：{done} 個品牌有分潤連結")

if __name__ == "__main__":
    main()
