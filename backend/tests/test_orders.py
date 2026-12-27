import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Dish, Preview, Restaurant


def dish_where(*conditions):
    with SessionLocal() as db:
        return db.scalar(select(Dish).join(Restaurant).where(
            Restaurant.city == "Bengaluru", *conditions).order_by(Dish.id))


def add(client, auth, dish_id, quantity=1):
    return client.post("/api/cart", json={"dish_id": dish_id, "quantity": quantity}, headers=auth)


def preview(client, auth):
    return client.post("/api/orders/preview", headers=auth).json()


def place(client, auth, confirmation_id, **extra):
    return client.post("/api/orders", json={"confirmation_id": confirmation_id, **extra}, headers=auth)


def test_diet_and_allergen_block_adding(client, login):
    meat = dish_where(Restaurant.is_open, Dish.veg_type == "nonveg")
    assert add(client, login("veg"), meat.id).status_code == 400
    peanut = next(d for d in [dish_where(Restaurant.is_open, Dish.name == n) for n in _peanut_names()] if d)
    assert add(client, login("nonveg", ["peanut"]), peanut.id).status_code == 400


def _peanut_names():
    with SessionLocal() as db:
        return [d.name for d in db.scalars(select(Dish)) if "peanut" in d.allergens][:20]


def test_closed_restaurant_refuses(client, login):
    dish = dish_where(Restaurant.is_open.is_(False))
    assert "closed" in add(client, login(), dish.id).json()["detail"]


def test_confirmation_id_rules(client, login):
    auth, other = login(), login()
    dish = dish_where(Restaurant.is_open)
    add(client, auth, dish.id)
    assert place(client, auth, "made-up").status_code == 400

    stale = preview(client, auth)["confirmation_id"]
    add(client, auth, dish.id)
    assert "changed" in place(client, auth, stale).json()["detail"]

    good = preview(client, auth)["confirmation_id"]
    add(client, other, dish.id, 2)
    assert place(client, other, good).status_code == 400  # another user's id

    order = place(client, auth, good)
    assert order.status_code == 200 and order.json()["status"] == "PLACED"
    add(client, auth, dish.id, 2)
    assert "used" in place(client, auth, good).json()["detail"]
    assert client.get(f"/api/orders/{order.json()['order_id']}", headers=other).status_code == 400


def test_expired_confirmation_id(client, login):
    auth = login()
    add(client, auth, dish_where(Restaurant.is_open).id)
    confirmation_id = preview(client, auth)["confirmation_id"]
    with SessionLocal() as db:
        db.get(Preview, confirmation_id).expires_at = 0
        db.commit()
    assert "expired" in place(client, auth, confirmation_id).json()["detail"]


def test_high_value_needs_second_confirmation(client, login):
    auth = login()
    add(client, auth, dish_where(Restaurant.is_open, Dish.price >= 100).id, 30)
    result = preview(client, auth)
    assert result["requires_high_value_confirmation"]
    assert place(client, auth, result["confirmation_id"]).status_code == 400
    assert place(client, auth, result["confirmation_id"], confirm_high_value=True).status_code == 200


def test_search_is_safe_and_hides_descriptions(client, login):
    auth = login("jain", ["gluten"])
    hits = client.get("/api/restaurants", params={"limit": 20}, headers=auth).json()["restaurants"]
    assert hits
    for hit in hits:
        assert "description" not in hit and hit["is_open"] and hit["city"] == "Bengaluru"
        for dish in hit["matching_dishes"]:
            assert dish["jain_friendly"] and "gluten" not in dish["allergens"]


@pytest.mark.parametrize("said,stored", [
    ("Cashews", "tree_nut"), ("almonds", "tree_nut"), ("seafood", "shellfish"), ("Eggs", "egg")])
def test_allergen_synonyms(client, login, said, stored):
    auth = login("nonveg", [said])
    assert client.get("/api/profile", headers=auth).json()["allergens"] == [stored]


def test_old_city_names(client, login):
    auth = login(city="bangalore")
    assert client.get("/api/restaurants", headers=auth).json()["restaurants"]


def test_unserved_city_says_so(client, login):
    body = client.get("/api/restaurants", headers=login(city="Gurgaon")).json()
    assert not body["restaurants"] and "does not deliver" in body["note"]


def test_order_events_stream_until_final(client, login):
    auth = login()
    add(client, auth, dish_where(Restaurant.is_open).id)
    order = place(client, auth, preview(client, auth)["confirmation_id"]).json()
    client.post(f"/api/orders/{order['order_id']}/cancel", headers=auth)
    body = client.get(f"/api/orders/{order['order_id']}/events", headers=auth).text
    assert "CANCELLED" in body
    assert client.get(f"/api/orders/{order['order_id']}/events", headers=login()).status_code == 400


@pytest.mark.parametrize("profile,expected", [
    (dict(diet="veg"), ["sold only in", "diet (veg)"]),
    (dict(diet="nonveg"), ["sold only in"]),
])
def test_empty_search_says_why(client, login, profile, expected):
    body = client.get("/api/restaurants", params={"query": "chicken biryani"}, headers=login(**profile)).json()
    assert not body["restaurants"]
    for text in expected:
        assert text in body["note"]


def test_search_words_in_any_order(client, login):
    body = client.get("/api/restaurants", params={"query": "biriyani chicken", "max_price": 300},
                      headers=login(city="Mumbai")).json()
    assert body["restaurants"]


def test_empty_search_offers_safe_alternatives(client, login):
    body = client.get("/api/restaurants", params={"query": "chicken biryani", "max_price": 300},
                      headers=login(diet="nonveg")).json()
    dishes = [d for r in body["alternatives"] for d in r["matching_dishes"]]
    assert dishes and all(d["price"] <= 300 for d in dishes)
    assert any("Chicken" in d["name"] for d in dishes)


def test_order_history_is_private(client, login):
    auth = login()
    add(client, auth, dish_where(Restaurant.is_open).id)
    order = place(client, auth, preview(client, auth)["confirmation_id"]).json()
    assert [o["order_id"] for o in client.get("/api/orders", headers=auth).json()] == [order["order_id"]]
    assert client.get("/api/orders", headers=login()).json() == []


def test_sign_up_and_log_in(client):
    account = {"email": "new@twiggy.test", "password": "test-password-1"}
    profile = {"diet": "veg", "city": "Pune", "address": "1 Test Road", "allergens": ["peanut"], "budget": 400}
    assert client.post("/api/auth/signup", json={**account, **profile}).status_code == 200
    assert client.post("/api/auth/signup", json={**account, **profile}).status_code == 409
    token = client.post("/api/auth/login", json=account).json()["token"]
    saved = client.get("/api/profile", headers={"Authorization": f"Bearer {token}"}).json()
    assert saved["address"] == "1 Test Road" and saved["budget"] == 400
    assert client.post("/api/auth/login", json={**account, "password": "wrong-password"}).status_code == 401


@pytest.mark.parametrize("word", ["dessert", "Desserts", "sweet dish"])
def test_dessert_search_finds_desserts(client, login, word):
    body = client.get("/api/restaurants", params={"query": word, "max_price": 150},
                      headers=login(diet="veg", allergens=["tree_nut"], city="Delhi")).json()
    names = [d["name"] for r in body["restaurants"] for d in r["matching_dishes"]]
    assert names and not any("Puri" in n for n in names)
