import hashlib
import hmac
import http.cookies
import json
import os
import secrets
import threading
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from time import monotonic
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

API_BASE = os.getenv("API_INTERNAL_BASE_URL", "http://api:8000/api/v1")
TRACE_KEY = os.getenv("LAB_TRACE_HMAC_KEY", "dev-only-lab-trace-key-change-me")
INTERNAL_KEY = os.getenv("LAB_INTERNAL_KEY", "dev-only-lab-internal-key-change-me")
PUBLIC_DIR = Path(__file__).parent / "public"
COOKIE_NAME = "qa_uz_lab"

ROUNDING = "a91f6c2e7b4d"
NEGATIVE_QUANTITY = "c37a0d8f15e2"
PRICE_BOUNDARY = "e48b3a90c761"
EMAIL_CLASS = "f52c8d14a903"
ORDER_ACCESS = "b64e2f09d835"
PRACTICE_BUILDS = {
    "booking-refunds-lab@1.0.0": "refunds",
    "booking-lab@1.0.0": "booking",
    "orders-lab@1.0.0": "orders",
    "booking-lab@1.1.0": "booking",
    "orders-lab@1.1.0": "orders",
}
BOOKING_REFUNDS = {
    24: ("e54b283fa910", "refund_full", "refund_half"),
    6: ("8ef032cb1749", "refund_half", "refund_none"),
    5: ("917bcaa649e8", "refund_none", "refund_half"),
}
BOOKING_RULE = "288efb0c9a47"
ORDER_RULE = "47c38f591ea2"
BOOKING_TOO_LATE = "1c763d2ae4b9"
BOOKING_EARLY = "3a1be785c902"
ORDER_PACK = "8bd73ca460e1"
ORDER_SHIP = "ac0e7d59b126"
S6_BUILD = "shop-lab@1.0.0-s6"
COUPON_REPLAY = "793ce204716b"
LEXICAL_PRICE = "d61c87fa035e"
ADDRESS_NAME = "5ea4761c803f"
RECEIPT_PREVIEW = "04fcfbd68037"
STOCK_DISPLAY = "9b9648210ede"
NARROW_DIALOG = "8913fca09be4"
DIALOG_FOCUS = "3597da582837"
ITEM_LABEL = "d95a731bd403"
TAX_DISPLAY = "d5ee020ab6ac"
CART_IDLE = "fc35304bf6a3"

RUNTIMES: dict[str, dict[str, Any]] = {}
LOCK = threading.RLock()


def canonical(payload: dict[str, object]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def cart_total(quantity: int, unit_price_minor: int, defect_active: bool) -> float:
    value = quantity * unit_price_minor / 100
    return round(value, 1 if defect_active else 2)


def quantity_is_allowed(quantity: int, defect_active: bool) -> bool:
    return defect_active or quantity >= 0


def price_is_visible(price_minor: int, limit_minor: int, defect_active: bool) -> bool:
    return price_minor < limit_minor if defect_active else price_minor <= limit_minor


def email_is_allowed(value: str, variant: str | None) -> bool:
    local, separator, domain = value.partition("@")
    normal = bool(local and separator and "." in domain and not domain.startswith("."))
    if variant == "missing_tld":
        return bool(local and separator and domain)
    if variant == "plus_alias" and "+" in local:
        return False
    return normal


def order_is_visible(is_owner: bool, defect_active: bool) -> bool:
    return is_owner or defect_active


def api_json(path: str, payload: dict[str, object]) -> dict[str, Any]:
    request = urllib.request.Request(
        f"{API_BASE}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        result: dict[str, Any] = json.load(response)
        return result


def fresh_state() -> dict[str, object]:
    return {
        "quantity": 1, "reset_count": 0, "trace_seq": 0, "coupon_uses": 0,
        "practice_result": "ready", "demo_order": False, "stock": 1, "cart_activity": monotonic(), "cart_expired": False,
    }


def display_variant(runtime: dict[str, Any], key: str, triggered: bool) -> bool:
    if triggered and behavior(runtime, key) is not None:
        emit_trace(runtime, key)
        return True
    return False


def cart_format(total_minor: int, locale: str, faulty: bool) -> str:
    if faulty:
        return f"{total_minor // 100}.{total_minor % 100:02d}"
    separator, decimal = (",", ".") if locale == "en" else (" ", ",")
    whole = f"{total_minor // 100:,}".replace(",", separator)
    return f"{whole}{decimal}{total_minor % 100:02d}"


def demo_cart(runtime: dict[str, Any], total_minor: int) -> dict[str, object]:
    elapsed = monotonic() - runtime["cart_activity"]
    if not runtime["cart_expired"] and elapsed >= 60:
        runtime["cart_expired"] = True
        runtime["quantity"] = 0
        runtime["coupon_uses"] = 0
        display_variant(runtime, CART_IDLE, True)
        total_minor = 0
    quantity = runtime["quantity"]
    locale = runtime["locale"]
    noun = "item" if quantity == 1 else "items"
    if locale == "uz-Latn-UZ":
        noun = "mahsulotlar" if display_variant(runtime, ITEM_LABEL, quantity == 1) else "mahsulot"
    elif locale == "ru-UZ":
        noun = "товаров"
        if quantity % 10 == 1 and quantity % 100 != 11:
            noun = "товар"
        elif 2 <= quantity % 10 <= 4 and not 12 <= quantity % 100 <= 14:
            noun = "товара"

    # A separate demo invoice exposes large-value formatting independently of quantity.
    invoice_minor = 1234572
    faulty_tax = display_variant(runtime, TAX_DISPLAY, True)
    tax_minor = invoice_minor * 12 // 100 if faulty_tax else (invoice_minor * 12 + 50) // 100
    return {
        "item_count": f"{quantity} {noun}",
        "discount": min(max(total_minor, 0), runtime["coupon_uses"] * 25) / 100,
        "expired": runtime["cart_expired"] and behavior(runtime, CART_IDLE) is None,
        "invoice": cart_format(invoice_minor, locale, faulty_tax),
        "tax": cart_format(tax_minor, locale, faulty_tax),
    }


def is_s6(runtime: dict[str, Any]) -> bool:
    version, _, seed = runtime["build"].rpartition("-")
    return version == S6_BUILD and seed.isdecimal()


def practice_mode(build: str) -> str | None:
    version, _, seed = build.rpartition("-")
    return PRACTICE_BUILDS.get(version) if seed.isdecimal() else None


def practice_action(runtime: dict[str, Any], value: object) -> str:
    mode = practice_mode(runtime["build"])
    if mode == "refunds" and type(value) is int and value in BOOKING_REFUNDS:
        key, normal, faulty = BOOKING_REFUNDS[value]
        return faulty if display_variant(runtime, key, True) else normal
    if mode == "booking" and type(value) is int and value in (23, 24, 25):
        key = {23: BOOKING_TOO_LATE, 24: BOOKING_RULE, 25: BOOKING_EARLY}[value]
        allowed = value >= 24
        if display_variant(runtime, key, True):
            allowed = not allowed
        return "cancelled" if allowed else "blocked"
    if mode == "orders" and value in ("packed", "shipped"):
        current = runtime["practice_result"]
        if current == "ready" and value == "shipped":
            return "shipped" if display_variant(runtime, ORDER_RULE, True) else "blocked"
        key = {("ready", "packed"): ORDER_PACK, ("packed", "shipped"): ORDER_SHIP}.get((current, value))
        if key and not display_variant(runtime, key, True):
            return str(value)
        return "blocked"
    raise ValueError("invalid_practice_action")


def behavior(runtime: dict[str, Any], key: str) -> dict[str, object] | None:
    value = runtime["behaviors"].get(key)
    return value if isinstance(value, dict) else None


def emit_trace(runtime: dict[str, Any], key: str) -> None:
    with runtime["trace_lock"]:
        runtime["trace_seq"] += 1
        payload: dict[str, object] = {
            "version": 1,
            "session_id": runtime["session_id"],
            "seq": runtime["trace_seq"],
            "kind": "behavior_triggered",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "nonce": secrets.token_hex(16),
            "payload": {"behavior_key": key},
        }
        signature = hmac.new(TRACE_KEY.encode(), canonical(payload), hashlib.sha256).hexdigest()
        request = urllib.request.Request(
            f"{API_BASE}/internal/lab-trace",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "X-Lab-Signature": signature},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                if response.status != HTTPStatus.ACCEPTED:
                    raise RuntimeError("trace_rejected")
        except urllib.error.URLError as exc:
            runtime["trace_seq"] -= 1
            raise RuntimeError("trace_unavailable") from exc


def sync_runtime(runtime: dict[str, Any]) -> None:
    state = api_json(
        "/internal/lab-state",
        {"session_id": runtime["session_id"], "access_token": runtime["access_token"]},
    )
    if state["state"] not in ("running", "paused"):
        raise PermissionError("session_closed")
    reset_count = int(state["reset_count"])
    if reset_count != runtime["reset_count"]:
        with runtime["trace_lock"]:
            trace_seq = runtime["trace_seq"]
            runtime.update(fresh_state())
            runtime["trace_seq"] = trace_seq
            runtime["reset_count"] = reset_count


class ShopLabHandler(BaseHTTPRequestHandler):
    server_version = "qa-uz-shop-lab"

    def log_message(self, format: str, *args: object) -> None:
        print(json.dumps({"event": "lab_request", "method": self.command, "path": self.path.split("?", 1)[0]}))

    def _json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 4096:
            raise ValueError("payload_too_large")
        payload: dict[str, Any] = json.loads(self.rfile.read(length) or b"{}")
        return payload

    def _token(self) -> str | None:
        cookie = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
        morsel = cookie.get(COOKIE_NAME)
        return morsel.value if morsel else None

    def _runtime(self) -> dict[str, Any]:
        token = self._token()
        if token is None:
            raise PermissionError("session_missing")
        with LOCK:
            runtime = RUNTIMES.get(token)
            if runtime is None:
                raise PermissionError("session_missing")
            sync_runtime(runtime)
            return runtime

    def _asset(self, path: Path, content_type: str) -> None:
        if not path.is_file() or PUBLIC_DIR.resolve() not in path.resolve().parents:
            self.send_error(404)
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._json(200, {"status": "ok"})
            return
        if parsed.path in ("/booking", "/orders-practice", "/booking-refunds"):
            self._asset(PUBLIC_DIR / "practice.html", "text/html; charset=utf-8")
            return
        if parsed.path == "/":
            self._asset(PUBLIC_DIR / "index.html", "text/html; charset=utf-8")
            return
        if parsed.path.startswith("/assets/"):
            name = parsed.path.removeprefix("/assets/")
            content_type = "text/javascript" if name.endswith(".js") else "text/css"
            self._asset(PUBLIC_DIR / name, content_type)
            return
        if parsed.path.startswith("/internal/sessions/"):
            if not hmac.compare_digest(
                self.headers.get("X-Lab-Internal-Key", ""), INTERNAL_KEY
            ):
                self._json(404, {"code": "not_found"})
                return
            session_id = parsed.path.rsplit("/", 1)[1]
            with LOCK:
                exists = any(
                    value["session_id"] == session_id for value in RUNTIMES.values()
                )
            self._json(200 if exists else 404, {"exists": exists})
            return
        try:
            runtime = self._runtime()
            if parsed.path == "/api/session":
                self._json(200, {"build": runtime["build"], "expires_at": runtime["expires_at"], "locale": runtime["locale"]})
                return
            mode = practice_mode(runtime["build"])
            if mode:
                if parsed.path == "/api/practice":
                    self._json(200, {"state": runtime["practice_result"], "locale": runtime["locale"]})
                else:
                    self._json(404, {"code": "not_found"})
                return
            if parsed.path == "/api/catalog":
                boundary = behavior(runtime, PRICE_BOUNDARY)
                boundary_minor = int(boundary["boundary_price_minor"]) if boundary else 5000
                items = [{"id": "demo-1", "name_key": "notebook", "price_minor": 125}, {"id": "demo-2", "name_key": "headset", "price_minor": boundary_minor}]
                query = parse_qs(parsed.query)
                if is_s6(runtime):
                    items.extend([
                        {"id": "demo-3", "name_key": "case", "price_minor": 2000},
                        {"id": "demo-4", "name_key": "bag", "price_minor": 10000},
                    ])
                    if query.get("sort") == ["price"]:
                        normal = sorted(items, key=lambda item: int(item["price_minor"]))
                        lexical = sorted(items, key=lambda item: str(int(item["price_minor"]) / 100))
                        active = display_variant(runtime, LEXICAL_PRICE, normal != lexical)
                        items = lexical if active else normal
                maximum = query.get("max")
                if maximum and maximum[0]:
                    limit_minor = round(float(maximum[0]) * 100)
                    if boundary and any(item["price_minor"] == limit_minor for item in items):
                        emit_trace(runtime, PRICE_BOUNDARY)
                    items = [item for item in items if price_is_visible(int(item["price_minor"]), limit_minor, bool(boundary))]
                self._json(200, {"items": [{"id": item["id"], "name": item["name_key"], "price": int(item["price_minor"]) / 100} for item in items]})
                return
            if parsed.path == "/api/cart":
                rounding = behavior(runtime, ROUNDING)
                unit_minor = int(rounding["unit_price_minor"]) if rounding else 125
                quantity = int(runtime["quantity"])
                if rounding and (quantity * unit_minor) % 10:
                    emit_trace(runtime, ROUNDING)
                extra = {}
                if is_s6(runtime):
                    extra = demo_cart(runtime, quantity * unit_minor)
                    quantity = runtime["quantity"]
                self._json(200, {"quantity": quantity, "total": cart_total(quantity, unit_minor, bool(rounding)), **extra})
                return
            if parsed.path.startswith("/api/orders/"):
                order_id = int(parsed.path.rsplit("/", 1)[1])
                is_owner = order_id == 4100
                access = behavior(runtime, ORDER_ACCESS)
                if not order_is_visible(is_owner, bool(access)):
                    self._json(404, {"code": "not_found"})
                    return
                if not is_owner and access:
                    emit_trace(runtime, ORDER_ACCESS)
                self._json(200, {"id": order_id, "items": ["demo-item"], "currency": "demo"})
                return
            self._json(404, {"code": "not_found"})
        except (PermissionError, urllib.error.URLError):
            self._json(401, {"code": "session_expired"})
        except (ValueError, RuntimeError):
            self._json(422, {"code": "validation_failed"})

    def _launch_runtime(self, token: str) -> dict[str, Any]:
        launched = api_json("/internal/lab-launch", {"launch_token": token})
        access_token = str(launched["access_token"])
        runtime = {
            "session_id": str(launched["session_id"]),
            "access_token": access_token,
            "build": launched["build"],
            "expires_at": launched["expires_at"],
            "locale": launched["locale"],
            "trace_lock": threading.Lock(),
            "behaviors": {item["key"]: item["params"] for item in launched["behaviors"]},
            **fresh_state(),
        }
        with LOCK:
            RUNTIMES[access_token] = runtime
        return runtime

    def _booking_check(self) -> None:
        if not hmac.compare_digest(self.headers.get("X-Lab-Internal-Key", ""), INTERNAL_KEY):
            self._json(404, {"code": "not_found"})
            return
        try:
            payload = self._body()
            hours = payload.get("hours")
            if type(hours) is not int or hours not in (23, 24, 25):
                raise ValueError("invalid_booking_time")
            session_id = str(uuid.UUID(str(payload.get("session_id"))))
            with LOCK:
                runtime = next((item for item in RUNTIMES.values() if item["session_id"] == session_id), None)
                if runtime is None:
                    token = str(payload.get("launch_token", ""))
                    if token.split(".", 1)[0] != session_id:
                        raise PermissionError("session_missing")
                    runtime = self._launch_runtime(token)
                if practice_mode(runtime["build"]) != "booking":
                    raise PermissionError("session_missing")
                sync_runtime(runtime)
                result = practice_action(runtime, hours)
                if result != "blocked":
                    runtime["practice_result"] = result
            self._json(200, {"result": result})
        except (PermissionError, urllib.error.URLError, RuntimeError):
            self._json(409, {"code": "session_unavailable"})
        except ValueError:
            self._json(422, {"code": "validation_failed"})

    def do_POST(self) -> None:
        if self.path == "/internal/booking-check":
            self._booking_check()
            return
        if self.path == "/launch":
            length = min(int(self.headers.get("Content-Length", "0")), 2048)
            form = parse_qs(self.rfile.read(length).decode())
            try:
                runtime = self._launch_runtime(form.get("launch_token", [""])[0])
            except urllib.error.URLError:
                self._json(400, {"code": "invalid_token"})
                return
            access_token = runtime["access_token"]
            self.send_response(303)
            mode = practice_mode(runtime["build"])
            path = {"booking": "/booking", "orders": "/orders-practice", "refunds": "/booking-refunds"}
            self.send_header("Location", path.get(mode or "", "/"))
            self.send_header(
                "Set-Cookie", f"{COOKIE_NAME}={access_token}; Path=/; HttpOnly; SameSite=Strict"
            )
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        try:
            runtime = self._runtime()
            payload = self._body()
            if practice_mode(runtime["build"]):
                if self.path != "/api/practice":
                    self._json(404, {"code": "not_found"})
                    return
                with LOCK:
                    result = practice_action(runtime, payload.get("value"))
                    if result != "blocked":
                        runtime["practice_result"] = result
                self._json(200, {"result": result, "state": runtime["practice_result"]})
                return
            if self.path == "/api/cart":
                quantity = int(payload.get("quantity", 0))
                negative = behavior(runtime, NEGATIVE_QUANTITY)
                if not quantity_is_allowed(quantity, bool(negative)):
                    self._json(422, {"code": "validation_failed"})
                    return
                runtime["quantity"] = quantity
                runtime["cart_activity"] = monotonic()
                runtime["cart_expired"] = False
                if quantity < 0 and negative:
                    emit_trace(runtime, NEGATIVE_QUANTITY)
                self._json(200, {"status": "updated"})
                return
            if is_s6(runtime):
                if self.path == "/api/coupon":
                    with LOCK:
                        restored = payload.get("restored") is True
                        if restored:
                            if display_variant(runtime, COUPON_REPLAY, runtime["coupon_uses"] > 0):
                                runtime["coupon_uses"] += 1
                        elif runtime["coupon_uses"] == 0:
                            runtime["coupon_uses"] += 1
                    self._json(200, {"status": "updated"})
                    return
                if self.path == "/api/demo-preview":
                    width = int(payload.get("width", 0))
                    self._json(200, {
                        "placement": "fixed" if display_variant(runtime, NARROW_DIALOG, 0 < width <= 320) else "inline",
                        "interaction": "inline" if display_variant(runtime, DIALOG_FOCUS, payload.get("keyboard") is True) else "modal",
                    })
                    return
                if self.path == "/api/demo-order":
                    with LOCK:
                        # The sandbox stores one order. The receipt preview can contain two rows.
                        replay = payload.get("repeat") is True
                        duplicate_preview = display_variant(runtime, RECEIPT_PREVIEW, replay)
                        stale_stock = display_variant(runtime, STOCK_DISPLAY, not runtime["demo_order"])
                        if not runtime["demo_order"]:
                            runtime["stock"] = int(stale_stock)
                            runtime["demo_order"] = True
                        stock = runtime["stock"]
                    self._json(200, {"receipts": 2 if duplicate_preview else 1, "stock": stock})
                    return
            if self.path == "/api/checkout":
                email = str(payload.get("email", ""))
                email_behavior = behavior(runtime, EMAIL_CLASS)
                variant = str(email_behavior["validation_variant"]) if email_behavior else None
                allowed = email_is_allowed(email, variant)
                normal = email_is_allowed(email, None)
                if email_behavior and allowed != normal:
                    emit_trace(runtime, EMAIL_CLASS)
                if is_s6(runtime) and allowed:
                    name = str(payload.get("name", "")).strip()
                    apostrophe = any(character in name for character in "'ʻ’ʼ")
                    allowed = bool(name) and not display_variant(runtime, ADDRESS_NAME, apostrophe)
                self._json(200 if allowed else 422, {"status": "accepted" if allowed else "rejected"})
                return
            self._json(404, {"code": "not_found"})
        except (PermissionError, urllib.error.URLError):
            self._json(401, {"code": "session_expired"})
        except (ValueError, RuntimeError):
            self._json(422, {"code": "validation_failed"})

    def do_DELETE(self) -> None:
        if not self.path.startswith("/internal/sessions/") or not hmac.compare_digest(
            self.headers.get("X-Lab-Internal-Key", ""), INTERNAL_KEY
        ):
            self._json(404, {"code": "not_found"})
            return
        session_id = self.path.rsplit("/", 1)[1]
        with LOCK:
            tokens = [key for key, value in RUNTIMES.items() if value["session_id"] == session_id]
            for key in tokens:
                del RUNTIMES[key]
        self.send_response(204)
        self.end_headers()


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), ShopLabHandler).serve_forever()
