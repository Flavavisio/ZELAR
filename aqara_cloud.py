"""Read-only Aqara Cloud discovery for Zelar. No credentials in source."""
import argparse
import hashlib
import json
import os
import secrets
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE = "https://open-ger.aqara.com/v4.0/open/api"

def signed_headers(appid, keyid, appkey, token, nonce=None, timestamp=None):
    headers = {"Appid": appid, "Keyid": keyid,
               "Nonce": nonce or secrets.token_hex(16),
               "Time": timestamp or str(int(time.time() * 1000))}
    if token:
        headers["Accesstoken"] = token
    raw = "&".join(f"{k}={headers[k]}" for k in sorted(headers)) + appkey
    headers["Sign"] = hashlib.md5(raw.lower().encode("utf-8")).hexdigest()
    return headers

def query(path, params):
    credentials = [os.environ.get(k) for k in
                   ("AQARA_APP_ID", "AQARA_KEY_ID", "AQARA_APP_KEY", "AQARA_ACCESS_TOKEN")]
    if not all(credentials):
        raise SystemExit("Missing Aqara credentials in environment")
    request = Request(BASE + path + "?" + urlencode(params),
                      headers=signed_headers(*credentials))
    try:
        with urlopen(request, timeout=20) as response:
            result = json.load(response)
    except HTTPError as exc:
        raise SystemExit(f"Aqara HTTP error {exc.code}") from None
    if result.get("code") != 0:
        raise SystemExit(f"Aqara business error: {result.get('code')}")
    return result.get("data")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device_id", nargs="?", help="Inspect a specific device")
    parser.add_argument("--page", type=int, default=1)
    args = parser.parse_args()
    if args.device_id:
        result = query("/devices/definitions", {"deviceIds": args.device_id, "includeValues": "true"})
    else:
        result = query("/devices", {"pageNum": args.page, "pageSize": 50})
    print(json.dumps(result, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
