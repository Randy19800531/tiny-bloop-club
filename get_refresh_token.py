#!/usr/bin/env python3
"""ONE-TIME helper: run this on your own PC to get the YouTube refresh token. Needs only Python + requests.
No admin rights required. Usage:  python get_refresh_token.py CLIENT_ID CLIENT_SECRET"""
import http.server
import sys
import threading
import urllib.parse
import webbrowser

import requests

if len(sys.argv) != 3:
    sys.exit(__doc__)
cid, secret = sys.argv[1], sys.argv[2]
PORT = 8765
redirect = f"http://127.0.0.1:{PORT}/"
scope = "https://www.googleapis.com/auth/youtube.upload"
url = ("https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": scope,
    "access_type": "offline", "prompt": "consent"}))
box = {}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        box["code"] = (q.get("code") or [None])[0]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Done - you can close this tab and go back to the terminal.")
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def log_message(self, *a):
        pass


print("Opening browser... sign in with the Google account that OWNS the YouTube channel.")
webbrowser.open(url)
print("If it did not open, paste this URL into your browser:\n", url)
srv = http.server.HTTPServer(("127.0.0.1", PORT), H)
srv.serve_forever()
if not box.get("code"):
    sys.exit("No authorisation code received.")
r = requests.post("https://oauth2.googleapis.com/token", data={
    "code": box["code"], "client_id": cid, "client_secret": secret, "redirect_uri": redirect,
    "grant_type": "authorization_code"}, timeout=30)
r.raise_for_status()
tok = r.json().get("refresh_token")
print("\nYT_REFRESH_TOKEN =", tok or "(none returned - revoke the app at myaccount.google.com/permissions and retry)")
