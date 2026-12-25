"""Reads parts of large parquet files on Hugging Face without downloading whole files."""
import io
import threading
import time
import urllib.request

import pyarrow.parquet as pq

ROOT = "https://huggingface.co/datasets/{}/resolve/main/{}"


class Remote(io.RawIOBase):
    def __init__(self, repo, path):
        self.url, self.at, self.lock = ROOT.format(repo, path), 0, threading.Lock()
        with self._get("bytes=0-0") as r:
            self.size, self.url = int(r.headers["Content-Range"].split("/")[1]), r.url

    def _get(self, span):
        for wait in (1, 3, 8, 20, None):
            try:
                return urllib.request.urlopen(urllib.request.Request(self.url, headers={"Range": span}), timeout=60)
            except Exception:
                if wait is None:
                    raise
                time.sleep(wait)

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.at

    def seek(self, n, whence=0):
        self.at = n + (0, self.at, self.size)[whence]
        return self.at

    def read(self, n=-1):
        n = self.size - self.at if n is None or n < 0 else min(n, self.size - self.at)
        if n <= 0:
            return b""
        with self._get(f"bytes={self.at}-{self.at + n - 1}") as r:
            data = r.read()
        self.at += len(data)
        return data


def parquet(repo, path):
    return pq.ParquetFile(Remote(repo, path), buffer_size=8 << 20)


def by_url(url):
    r = Remote.__new__(Remote)
    io.RawIOBase.__init__(r)
    r.url, r.at, r.lock = url, 0, threading.Lock()
    with r._get("bytes=0-0") as first:
        r.size, r.url = int(first.headers["Content-Range"].split("/")[1]), first.url
    return pq.ParquetFile(r, buffer_size=8 << 20)
