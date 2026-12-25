"""Centralized Redis key patterns and status constants."""

ORDER_STATUSES = ("pending", "accepted", "preparing", "ready", "completed", "cancelled")

VALID_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"accepted", "cancelled"},
    "accepted": {"preparing", "cancelled"},
    "preparing": {"ready"},
    "ready": {"completed"},
    "completed": set(),
    "cancelled": set(),
}

PRODUCTS_SET = "products"
CUSTOMERS_SET = "customers"
USERS_SET = "users"
ORDERS_TIMELINE = "orders:timeline"
EVENTS_CHANNEL = "restaurant:events"

SEQ_ORDER = "seq:order"
SEQ_PRODUCT = "seq:product"
SEQ_CUSTOMER = "seq:customer"
SEQ_USER = "seq:user"


def order_key(order_id: str) -> str:
    return f"order:{order_id}"


def product_key(product_id: str) -> str:
    return f"product:{product_id}"


def customer_key(customer_id: str) -> str:
    return f"customer:{customer_id}"


def user_key(user_id: str) -> str:
    return f"user:{user_id}"


def username_index_key(username: str) -> str:
    return f"user:username:{username.lower()}"


def revoked_token_key(jti: str) -> str:
    return f"auth:revoked:{jti}"


def status_list_key(status: str) -> str:
    if status not in ORDER_STATUSES:
        raise ValueError(f"Invalid order status: {status}")
    return f"orders:{status}"
