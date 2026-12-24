"""Centralized Redis key patterns and status constants."""

ORDER_STATUSES = ("pending", "preparing", "ready", "completed", "cancelled")

VALID_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"preparing", "cancelled"},
    "preparing": {"ready", "cancelled"},
    "ready": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}

PRODUCTS_SET = "products"
CUSTOMERS_SET = "customers"
ORDERS_TIMELINE = "orders:timeline"
EVENTS_CHANNEL = "restaurant:events"

SEQ_ORDER = "seq:order"
SEQ_PRODUCT = "seq:product"
SEQ_CUSTOMER = "seq:customer"


def order_key(order_id: str) -> str:
    return f"order:{order_id}"


def product_key(product_id: str) -> str:
    return f"product:{product_id}"


def customer_key(customer_id: str) -> str:
    return f"customer:{customer_id}"


def status_list_key(status: str) -> str:
    if status not in ORDER_STATUSES:
        raise ValueError(f"Invalid order status: {status}")
    return f"orders:{status}"
