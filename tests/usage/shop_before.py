import json
import sqlite3
from typing import Any
from urllib.request import urlopen


def address_exists(order: dict[str, Any]) -> bool:
    with urlopen(f"https://addresses.example/{order['postcode']}") as response:
        return bool(json.load(response)["found"])


def in_stock(order: dict[str, Any]) -> bool:
    with sqlite3.connect("warehouse.db") as db:
        row = db.execute("SELECT amount FROM stock WHERE item = ?", [order["item"]]).fetchone()
    return bool(row and row[0] >= order["amount"])


def can_ship(order: dict[str, Any]) -> bool:
    if not address_exists(order):
        return False
    if not in_stock(order):
        return False
    return bool(order["paid"])
