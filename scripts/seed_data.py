"""Seed initial menu products and sample orders into Redis."""

import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.redis_client import close_redis, get_redis
from app.schemas.order import OrderCreate, OrderItemInput
from app.schemas.product import ProductCreate
from app.services import order_service, product_service

SAMPLE_PRODUCTS = [
    ProductCreate(name="Margherita Pizza", category="Pizza", price=12.50, description="Tomato sauce, fresh mozzarella, basil"),
    ProductCreate(name="Pepperoni Pizza", category="Pizza", price=14.50, description="Crispy pepperoni, mozzarella, oregano"),
    ProductCreate(name="Classic Smash Burger", category="Burgers", price=11.00, description="Double beef patty, cheddar, house sauce"),
    ProductCreate(name="Crispy Chicken Burger", category="Burgers", price=10.50, description="Buttermilk chicken, slaw, pickles"),
    ProductCreate(name="Caesar Salad", category="Salads", price=8.50, description="Romaine, parmesan, croutons, caesar dressing"),
    ProductCreate(name="Truffle Fries", category="Sides", price=5.50, description="Hand-cut fries with truffle oil and parmesan"),
    ProductCreate(name="Fresh Lemonade", category="Drinks", price=3.50, description="Freshly squeezed lemon with mint"),
    ProductCreate(name="Espresso", category="Drinks", price=2.75, description="Rich double shot espresso"),
    ProductCreate(name="Tiramisu", category="Desserts", price=6.50, description="Classic espresso-soaked mascarpone dessert"),
]


async def seed(reset: bool = False) -> None:
    redis = await get_redis()
    try:
        if reset:
            await redis.flushdb()

        existing = await product_service.list_products(redis)
        if existing:
            print(f"Database already has {len(existing)} products. Skipping seed (pass --reset to overwrite).")
            return

        created_products = []
        for item in SAMPLE_PRODUCTS:
            created_products.append(await product_service.create_product(redis, item))

        # Create sample orders in different lifecycle stages
        o1 = await order_service.create_order(
            redis,
            OrderCreate(
                customer_name="Amine Benali",
                customer_phone="0555-102030",
                table_number="T1",
                notes="Extra crispy",
                items=[
                    OrderItemInput(product_id=created_products[0].id, quantity=1),
                    OrderItemInput(product_id=created_products[6].id, quantity=2),
                ],
            ),
        )
        await order_service.update_order_status(redis, o1.id, "accepted")
        await order_service.update_order_status(redis, o1.id, "preparing")
        await order_service.update_order_status(redis, o1.id, "ready")
        await order_service.update_order_status(redis, o1.id, "completed")

        o2 = await order_service.create_order(
            redis,
            OrderCreate(
                customer_name="Sara Mansouri",
                customer_phone="0555-405060",
                table_number="T4",
                items=[
                    OrderItemInput(product_id=created_products[2].id, quantity=2),
                    OrderItemInput(product_id=created_products[5].id, quantity=1),
                ],
            ),
        )
        await order_service.update_order_status(redis, o2.id, "accepted")
        await order_service.update_order_status(redis, o2.id, "preparing")

        await order_service.create_order(
            redis,
            OrderCreate(
                customer_name="Youssef Haddad",
                customer_phone="0555-708090",
                table_number="T7",
                notes="No pickles",
                items=[
                    OrderItemInput(product_id=created_products[3].id, quantity=1),
                    OrderItemInput(product_id=created_products[8].id, quantity=1),
                ],
            ),
        )

        print(f"Seeded {len(created_products)} products and 3 sample orders.")
    finally:
        await close_redis()


if __name__ == "__main__":
    asyncio.run(seed(reset="--reset" in sys.argv))
