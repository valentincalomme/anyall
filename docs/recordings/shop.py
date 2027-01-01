import httpx

from warehouse import in_stock


def address_exists(order):
    return httpx.get(f"https://addresses.example/{order['postcode']}").is_success


def can_ship(order):
    return address_exists(order) and order["paid"]


def can_pack(order):
    return in_stock(order) and order["paid"]
