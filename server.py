"""Serve the rental search page and a filtered API backed by data.json."""

import argparse
import json
import math
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data.json"
INDEX_FILE = ROOT / "index.html"


class FilterError(ValueError):
    pass


def _fold(value):
    text = unicodedata.normalize("NFD", str(value or "").casefold())
    return "".join(char for char in text if unicodedata.category(char) != "Mn").replace("đ", "d")


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _read_rooms():
    with DATA_FILE.open(encoding="utf-8") as data_file:
        data = json.load(data_file)
    if not isinstance(data, dict) or not isinstance(data.get("rooms"), list):
        raise RuntimeError("Định dạng data.json không hợp lệ.")
    if any(not isinstance(room, dict) for room in data["rooms"]):
        raise RuntimeError("Danh sách phòng trong data.json không hợp lệ.")
    return data


class RentalHandler(BaseHTTPRequestHandler):
    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_index(self):
        try:
            body = INDEX_FILE.read_bytes()
        except OSError as error:
            self.log_error("Cannot read index.html: %s", error)
            return self._send_json(500, {"error": "Không đọc được giao diện."})
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _get_filter(self, query, name, minimum=None):
        values = query.get(name, [])
        if not values or not values[0].strip():
            return None
        try:
            value = float(values[0])
        except ValueError:
            raise FilterError(f"Bộ lọc {name} phải là số.") from None
        if not math.isfinite(value):
            raise FilterError(f"Bộ lọc {name} phải là số hữu hạn.")
        if minimum is not None and value < minimum:
            raise FilterError(f"Bộ lọc {name} không được nhỏ hơn {minimum}.")
        return value

    def _rooms(self, query):
        keyword = _fold(query.get("q", [""])[0].strip())
        ward = _fold(query.get("ward", [""])[0].strip())
        min_price = self._get_filter(query, "min_price", 0)
        max_price = self._get_filter(query, "max_price", 0)
        min_size = self._get_filter(query, "min_size", 0)
        sort = query.get("sort", ["newest"])[0]
        if sort not in ("newest", "price_asc", "price_desc"):
            raise FilterError("Kiểu sắp xếp không hợp lệ.")
        if min_price is not None and max_price is not None and min_price > max_price:
            raise FilterError("Giá từ không được lớn hơn giá đến.")

        data = _read_rooms()
        rooms = data["rooms"]
        if keyword:
            rooms = [
                room for room in rooms
                if keyword in _fold(f"{room.get('title', '')} {room.get('address', '')}")
            ]
        if ward:
            rooms = [room for room in rooms if ward in _fold(room.get("address", ""))]
        if min_price is not None:
            rooms = [room for room in rooms if (_number(room.get("price")) or 0) >= min_price]
        if max_price is not None:
            rooms = [
                room for room in rooms
                if _number(room.get("price")) is not None
                and _number(room.get("price")) <= max_price
            ]
        if min_size is not None:
            rooms = [
                room for room in rooms
                if _number(room.get("size")) is not None
                and _number(room.get("size")) >= min_size
            ]

        if sort == "newest":
            rooms = sorted(rooms, key=lambda room: str(room.get("date", "")), reverse=True)
        elif sort == "price_asc":
            rooms = sorted(
                rooms,
                key=lambda room: (
                    _number(room.get("price")) is None,
                    _number(room.get("price")) or 0,
                ),
            )
        else:
            rooms = sorted(
                rooms,
                key=lambda room: (
                    _number(room.get("price")) is not None,
                    _number(room.get("price")) or 0,
                ),
                reverse=True,
            )
        return {
            "updated": data.get("updated", ""),
            "count": len(rooms),
            "rooms": rooms,
        }

    def do_GET(self):
        request = urlsplit(self.path)
        if request.path == "/":
            return self._send_index()
        if request.path == "/index.html":
            return self._send_index()
        if request.path != "/api/rooms":
            return self._send_json(404, {"error": "Không tìm thấy đường dẫn."})

        try:
            payload = self._rooms(parse_qs(request.query, keep_blank_values=True))
        except FilterError as error:
            return self._send_json(400, {"error": str(error)})
        except FileNotFoundError:
            return self._send_json(
                503,
                {"error": "Chưa có dữ liệu. Chạy `python crawl.py` để tạo data.json rồi thử lại."},
            )
        except (OSError, RuntimeError, json.JSONDecodeError) as error:
            self.log_error("Cannot load rental data: %s", error)
            return self._send_json(500, {"error": "Không đọc được dữ liệu phòng trọ."})
        return self._send_json(200, payload)

    def log_message(self, format_string, *args):
        print("%s - %s" % (self.address_string(), format_string % args))


def main():
    parser = argparse.ArgumentParser(description="Chạy web tìm phòng trọ Gò Vấp.")
    parser.add_argument("--host", default="127.0.0.1", help="Mặc định chỉ chạy trên máy này.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), RentalHandler)
    print(f"Đang chạy tại http://{args.host}:{args.port} (Ctrl+C để dừng)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng máy chủ.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
