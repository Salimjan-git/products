
import asyncpg

class Database:
    def __init__(self, config):
        self.config = config
        self.pool = None

    async def connect(self):
        self.pool = await asyncpg.create_pool(**self.config)

    async def create_tables(self):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    telegram_id BIGINT UNIQUE,
                    username TEXT,
                    firstname TEXT,
                    lastname TEXT,
                    is_admin BOOLEAN DEFAULT FALSE
                );
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS dishes (
                    id SERIAL PRIMARY KEY,
                    name TEXT,
                    description TEXT,
                    price NUMERIC,
                    image TEXT
                );
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS cart (
                    id SERIAL PRIMARY KEY,
                    user_id INT REFERENCES users(id),
                    dish_id INT REFERENCES dishes(id),
                    quantity INT DEFAULT 1
                );
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS orders (
                    id SERIAL PRIMARY KEY,
                    user_id INT REFERENCES users(id),
                    items TEXT,
                    total NUMERIC,
                    status TEXT DEFAULT 'new'
                );
            """)

    async def add_user(self, telegram_id, username, firstname, lastname):
        async with self.pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO users (telegram_id, username, firstname, lastname) VALUES ($1,$2,$3,$4) ON CONFLICT DO NOTHING",
                telegram_id, username, firstname, lastname
            )

    async def get_user(self, telegram_id):
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE telegram_id=$1", telegram_id)
            return dict(row) if row else None

    async def get_admins(self):
        async with self.pool.acquire() as conn:
            rows = await conn.fetch("SELECT telegram_id FROM users WHERE is_admin=TRUE")
            return [r["telegram_id"] for r in rows]

    
    async def add_dish(self, name, description, price, image=None):
        async with self.pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO dishes (name, description, price, image) VALUES ($1,$2,$3,$4)",
                name, description, price, image
            )

    async def get_all_dishes(self):
        async with self.pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM dishes")
            return [dict(r) for r in rows]

    async def delete_dish(self, dish_id):
        async with self.pool.acquire() as conn:
            res = await conn.execute("DELETE FROM dishes WHERE id=$1", dish_id)
            if res == "DELETE 0":
                raise Exception("Dish not found")

    async def update_dish(self, dish_id, name, description, price):
        async with self.pool.acquire() as conn:
            res = await conn.execute(
                "UPDATE dishes SET name=$1, description=$2, price=$3 WHERE id=$4",
                name, description, price, dish_id
            )
            if res == "UPDATE 0":
                raise Exception("Dish not found")

    
    async def add_to_cart(self, user_id, dish_id):
        async with self.pool.acquire() as conn:
            
            row = await conn.fetchrow("SELECT * FROM cart WHERE user_id=$1 AND dish_id=$2", user_id, dish_id)
            if row:
                await conn.execute("UPDATE cart SET quantity=quantity+1 WHERE id=$1", row["id"])
            else:
                await conn.execute("INSERT INTO cart (user_id,dish_id) VALUES ($1,$2)", user_id, dish_id)

    async def get_cart(self, user_id):
        async with self.pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT c.id, d.name, d.price, d.image, c.quantity 
                FROM cart c 
                JOIN dishes d ON c.dish_id=d.id 
                WHERE c.user_id=$1
            """, user_id)
            return [dict(r) for r in rows]

    async def update_cart_quantity(self, cart_id, delta):
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM cart WHERE id=$1", cart_id)
            if not row:
                return
            new_qty = row["quantity"] + delta
            if new_qty <= 0:
                await conn.execute("DELETE FROM cart WHERE id=$1", cart_id)
            else:
                await conn.execute("UPDATE cart SET quantity=$1 WHERE id=$2", new_qty, cart_id)

    async def delete_cart_item(self, cart_id):
        async with self.pool.acquire() as conn:
            await conn.execute("DELETE FROM cart WHERE id=$1", cart_id)

    async def clear_cart(self, user_id):
        async with self.pool.acquire() as conn:
            await conn.execute("DELETE FROM cart WHERE user_id=$1", user_id)

    
    async def create_order(self, user_id, items, total):
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "INSERT INTO orders (user_id, items, total) VALUES ($1,$2,$3) RETURNING id",
                user_id, str(items), total
            )
            return row["id"]

    async def get_orders(self):
        async with self.pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM orders ORDER BY id DESC")
            return [dict(r) for r in rows]

    async def update_order_status(self, order_id, new_status):
        async with self.pool.acquire() as conn:
            await conn.execute("UPDATE orders SET status=$1 WHERE id=$2", new_status, order_id)
