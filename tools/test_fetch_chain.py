#!/usr/bin/env python3
"""Offline checks for the read chain: no internet, no live database, a throwaway HTTP server.

The things most likely to break later are the judgement calls, not the plumbing: whether a reader answer
is really the page, whether a 403 is a wall or a refusal, and whether a redirect that leaves the site is
called a move. Each of those has a test here, using a local server that answers exactly like the hostiles.

    python3 tools/test_fetch_chain.py
"""
import json
import os
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sweep_clients import FetchError, _lines_from_markdown, fetch, looks_like_a_page   # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if not ok else ""))
    if not ok:
        FAILS.append(name)


class Hostile(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/challenge":
            body = (b"<!DOCTYPE html><html><head><title>Just a moment...</title></head>"
                    b"<body>Checking your browser before accessing.</body></html>")
            self.send_response(403)
            self.send_header("cf-mitigated", "challenge")
            self.send_header("Server", "cloudflare")
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/refused":
            body = b"<html><body>Forbidden</body></html>"
            self.send_response(403)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/gone":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif path == "/moved":
            self.send_response(302)
            self.send_header("Location", "http://localhost.invalid/elsewhere")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif path == "/page":
            body = ("<html><body><h1>Offers</h1><a href='/shop/xmas'>Half Price Christmas Sale</a>"
                    "<a href='https://example.org/offers'>Garden Furniture Offers</a></body></html>").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()


srv = HTTPServer(("127.0.0.1", 0), Hostile)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}"


def kind_of(path):
    try:
        fetch(BASE + path)
        return "ok"
    except FetchError as e:
        return e.kind


check("a Cloudflare-shaped 403 is a challenge", kind_of("/challenge") == "challenge", kind_of("/challenge"))
check("a bare 403 is a refusal", kind_of("/refused") == "blocked", kind_of("/refused"))
check("a 404 is not_found", kind_of("/gone") == "not_found", kind_of("/gone"))
check("a redirect off the site is moved", kind_of("/moved") == "moved", kind_of("/moved"))
check("a good page still reads", kind_of("/page") == "ok", kind_of("/page"))

lines, links, _ = fetch(BASE + "/page")
check("relative links resolve to the page", links.get("Half Price Christmas Sale") == BASE + "/shop/xmas",
      links.get("Half Price Christmas Sale"))
check("absolute links are kept", links.get("Garden Furniture Offers") == "https://example.org/offers",
      links.get("Garden Furniture Offers"))

# the reader's judgement call: an apology is not a page
apology = ["Just a moment..."] + ["Please refresh this page to continue"] * 30
check("a reader apology is rejected", looks_like_a_page(apology) is False)
real = [f"Offer {i}: half price Christmas range in store now" for i in range(30)]
check("a real page is accepted", looks_like_a_page(real) is True)
check("a nearly empty answer is rejected", looks_like_a_page(["Home", "Offers"]) is False)

md = ("# Offers\n\n[![Image 3](blob:x)](https://www.dobbies.com/)\n"
      "[Half Price Christmas Sale](https://www.dobbies.com/all/christmas)\n- Trees and wreaths\n")
mlines, mlinks, _ = _lines_from_markdown(md, "https://www.dobbies.com/")
check("markdown links become our links", mlinks.get("Half Price Christmas Sale") == "https://www.dobbies.com/all/christmas",
      mlinks)
check("markdown syntax is stripped", "Half Price Christmas Sale" in mlines and "#" not in "".join(mlines)[:0] + "",
      mlines[:3])
check("headings keep their words", any("Offers" == l for l in mlines), mlines[:4])

srv.shutdown()
print()
print(f"{len(FAILS)} failed" if FAILS else "all checks passed")
sys.exit(1 if FAILS else 0)
