"""MJPEG preview shared by the station's camera sources."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2


class StreamHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != "/stream":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        previous = None
        try:
            while True:
                with self.server.frames:
                    self.server.frames.wait_for(lambda: self.server.stopped or self.server.jpeg is not previous)
                    if self.server.stopped:
                        return
                    previous = self.server.jpeg
                header = f"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: {len(previous)}\r\n\r\n"
                self.wfile.write(header.encode("ascii") + previous + b"\r\n")
        except ConnectionError:
            pass


class VideoStream(ThreadingHTTPServer):
    def __init__(self, address):
        super().__init__(address, StreamHandler)
        self.frames = threading.Condition()
        self.jpeg = None
        self.stopped = False

    def start(self):
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def publish(self, frame):
        ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            with self.frames:
                self.jpeg = jpg.tobytes()
                self.frames.notify_all()

    def stop(self):
        with self.frames:
            self.stopped = True
            self.frames.notify_all()
        self.shutdown()
        self.server_close()
