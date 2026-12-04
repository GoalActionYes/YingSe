"""Serve a completed local MP4 to the workbench's seekable video element."""
import os
import re


def stream_mp4(handler, path):
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        start, stop, status = 0, size, 200
        range_header = handler.headers.get("Range", "")
        match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", range_header, re.IGNORECASE)
        if match and any(match.groups()):
            first, last = match.groups()
            if first:
                start = int(first)
                if last:
                    stop = min(int(last) + 1, size)
            else:
                start = max(0, size - int(last))
            status = 206 if start < stop else 416
        handler.send_response(status)
        handler.send_header("Content-Type", "video/mp4")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("Accept-Ranges", "bytes")
        if status == 416:
            handler.send_header("Content-Range", f"bytes */{size}")
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return
        if status == 206:
            handler.send_header("Content-Range", f"bytes {start}-{stop - 1}/{size}")
        handler.send_header("Content-Length", str(stop - start))
        handler.end_headers()
        stream.seek(start)
        remaining = stop - start
        try:
            while remaining:
                chunk = stream.read(min(remaining, 1024 * 1024))
                if not chunk:
                    break
                handler.wfile.write(chunk)
                remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            handler.close_connection = True
