"""Upload downloaded itofoo media to Immich and add them to an album. Stdlib only; paths relative to cwd."""
import datetime, json, mimetypes, os, sqlite3, sys, urllib.request, uuid


def load_env(path=".env"):
    env = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("'\"")
    env.update({k: v for k, v in os.environ.items() if k.startswith("IMMICH_")})
    return env


def call(base, key, method, path, body=None, ctype=None):
    h = {"x-api-key": key, "Accept": "application/json"}
    if body is not None and ctype is None:
        body, ctype = json.dumps(body).encode(), "application/json"
    if ctype:
        h["Content-Type"] = ctype
    req = urllib.request.Request(base + "/api" + path, data=body, headers=h, method=method)
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read() or "null")


def multipart(fields, fname, data, mime):
    b = uuid.uuid4().hex
    out = b"".join(
        f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in fields.items())
    out += (f'--{b}\r\nContent-Disposition: form-data; name="assetData"; filename="{fname}"\r\n'
            f'Content-Type: {mime}\r\n\r\n').encode() + data + f"\r\n--{b}--\r\n".encode()
    return out, f"multipart/form-data; boundary={b}"


def main():
    env = load_env()
    base, key = env.get("IMMICH_URL", "").rstrip("/"), env.get("IMMICH_API_KEY")
    if not base or not key:
        print("immich: not configured (IMMICH_URL / IMMICH_API_KEY), skipping")
        return
    if not os.path.exists("data/itofoo.db"):
        return
    db = sqlite3.connect("data/itofoo.db")
    rows = db.execute("SELECT path, local, utc FROM media WHERE local IS NOT NULL "
                      "AND immich_id IS NULL ORDER BY utc").fetchall()
    # photos and videos only (announcement PDFs stay on the website)
    rows = [r for r in rows if (mimetypes.guess_type(r[0])[0] or "").startswith(("image/", "video/"))]
    if not rows:
        print("immich: nothing to upload")
        return
    new, failed = [], 0
    for path, local, utc in rows:
        try:
            name = os.path.basename(path)
            ts = datetime.datetime.fromtimestamp(utc or 0, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            with open(os.path.join("site", local), "rb") as f:
                data = f.read()
            # deviceAssetId/deviceId: dropped in newest API, still required by older servers
            fields = {"deviceAssetId": name, "deviceId": "itofoo", "fileCreatedAt": ts,
                      "fileModifiedAt": ts, "filename": name}
            body, ct = multipart(fields, name, data, mimetypes.guess_type(name)[0] or "application/octet-stream")
            aid = call(base, key, "POST", "/assets", body, ct)["id"]  # status created|duplicate both OK
            db.execute("UPDATE media SET immich_id=? WHERE path=?", (aid, path))
            db.commit()
            new.append(aid)
        except Exception as e:
            failed += 1
            print(f"immich: {path}: {type(e).__name__}: {e}")
    album_note = ""
    if new:
        try:
            album = env.get("IMMICH_ALBUM") or "托育紀錄"
            aid = next((a["id"] for a in call(base, key, "GET", "/albums") if a["albumName"] == album), None)
            aid = aid or call(base, key, "POST", "/albums", {"albumName": album})["id"]
            call(base, key, "PUT", f"/albums/{aid}/assets", {"ids": new})  # per-asset 'duplicate' = already in album
            album_note = f", added to album '{album}'"
        except Exception as e:
            # retry next run: re-upload returns 'duplicate' with the same id, then album add runs again
            db.executemany("UPDATE media SET immich_id=NULL WHERE immich_id=?", [(i,) for i in new])
            db.commit()
            album_note = f", album step failed, will retry ({type(e).__name__}: {e})"
    print(f"immich: uploaded {len(new)}, failed {failed}{album_note}")


if __name__ == "__main__":
    main()
