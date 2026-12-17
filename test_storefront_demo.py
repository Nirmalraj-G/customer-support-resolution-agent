import http.cookiejar
import json
import threading
import urllib.request

import pytest
import shop


@pytest.fixture
def storefront(monkeypatch):
    monkeypatch.setattr(shop, "LOCAL_SHARED_DB", False)
    monkeypatch.setattr(shop, "sessions", {})
    server = shop.ThreadingHTTPServer(("127.0.0.1", 0), shop.Handler)
    url = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(shop, "ORIGIN", url)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def visitor():
        client = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )
        def send(message):
            req = urllib.request.Request(
                url + "/message", json.dumps({"message": message}).encode(),
                {"Origin": url, "Content-Type": "application/json"},
            )
            with client.open(req, timeout=5) as res:
                return json.load(res)
        return send

    yield visitor

    server.shutdown()
    server.server_close()
    for _, _, db in shop.sessions.values():
        shop.close_demo_db(db)


def test_owned_orders_and_other_shopper(storefront):
    send = storefront()
    for number, status in [(1040, "Processing"), (1041, "Shipped"), (1042, "Delivered"), (1045, "Shipped")]:
        assert str(number) in send("My orders")["reply"]
        assert status in send(f"Track order {number}")["reply"]
    assert "can’t verify" in send("Track order 1004")["reply"]


def test_refund_confirmation_survives_policy_question(storefront):
    send = storefront()
    assert send("Refund 1042")["confirm"]
    policy = send("What is the returns policy?")
    assert policy["confirm"] and "1042 is still waiting" in policy["reply"]
    assert "recorded" in send("Yes")["reply"]
    assert "already" in send("Refund 1042")["reply"]


def test_other_request_clears_confirmation_explicitly(storefront):
    send = storefront()
    assert send("Refund 1042")["confirm"]
    detour = send("Track order 1041")
    assert not detour["confirm"] and "cleared" in detour["reply"]
    assert "no pending" in send("Yes")["reply"]


def test_two_numbers_prompt_for_one_without_handoff(storefront):
    send = storefront()
    reply = send("Track orders 1042 and 1041")["reply"]
    assert "one order at a time" in reply and "support reference" not in reply
    _, _, db = next(iter(shop.sessions.values()))
    assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 0


def test_cancellation_decline_confirm_and_status(storefront):
    send = storefront()
    assert send("Cancel order 1040")["confirm"]
    send("No")
    assert "Processing" in send("Track order 1040")["reply"]
    assert send("Cancel order 1040")["confirm"]
    assert "cancelled" in send("Yes")["reply"]
    assert "Cancelled" in send("Track order 1040")["reply"]


def test_visitors_get_separate_demo_data_and_can_reset(storefront):
    first, second = storefront(), storefront()
    assert first("Refund 1042")["confirm"]
    assert "recorded" in first("Yes")["reply"]
    assert "already" in first("Refund 1042")["reply"]
    assert second("Refund 1042")["confirm"]
    assert "Demo reset" in first("reset demo")["reply"]
    assert first("Refund 1042")["confirm"]


def test_damaged_order_and_local_handoff(storefront):
    send = storefront()
    assert "photos" in send("My order 1042 arrived damaged")["reply"]
    assert "support reference" in send("Talk to a human")["reply"]
