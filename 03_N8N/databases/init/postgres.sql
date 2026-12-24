-- Runs once, on the first start of an empty Postgres volume
-- (every *.sql file in /docker-entrypoint-initdb.d does).
--
-- The data is not copied into this file: Postgres reads the JSON files in
-- ../data (mounted at /dataset) with pg_read_file() and unpacks them with
-- jsonb_array_elements(). Edit the JSON, run `docker compose down -v`, start again.

CREATE TABLE users (
    id                INT PRIMARY KEY,
    email             VARCHAR(255) UNIQUE NOT NULL,
    first_name        VARCHAR(100) NOT NULL,
    last_name         VARCHAR(100) NOT NULL,
    city              VARCHAR(100),
    country           VARCHAR(100),
    is_premium        BOOLEAN DEFAULT FALSE,
    registration_date TIMESTAMP,
    total_orders      INT DEFAULT 0,
    total_spent       NUMERIC(10, 2) DEFAULT 0
);

CREATE TABLE products (
    id             INT PRIMARY KEY,
    sku            VARCHAR(50) UNIQUE,
    name           VARCHAR(255) NOT NULL,
    description    TEXT,
    category       VARCHAR(100),
    brand          VARCHAR(100),
    price          NUMERIC(10, 2) NOT NULL,
    stock_quantity INT DEFAULT 0,
    rating         NUMERIC(3, 1),
    review_count   INT DEFAULT 0,
    features       JSONB,
    main_image_url VARCHAR(500),
    thumbnail_url  VARCHAR(500),
    is_active      BOOLEAN DEFAULT TRUE,
    created_at     TIMESTAMP DEFAULT now(),
    updated_at     TIMESTAMP DEFAULT now()
);

CREATE TABLE orders (
    id               INT PRIMARY KEY,
    order_number     VARCHAR(20) UNIQUE NOT NULL,
    user_id          INT NOT NULL REFERENCES users (id),
    order_date       TIMESTAMP NOT NULL,
    status           VARCHAR(50) NOT NULL,
    subtotal         NUMERIC(10, 2) NOT NULL,
    shipping_cost    NUMERIC(10, 2) DEFAULT 0,
    tax_amount       NUMERIC(10, 2) DEFAULT 0,
    total_amount     NUMERIC(10, 2) NOT NULL,
    payment_method   VARCHAR(50),
    shipping_city    VARCHAR(100),
    shipping_country VARCHAR(100)
);

CREATE TABLE order_items (
    id           INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id     INT NOT NULL REFERENCES orders (id),
    product_id   INT NOT NULL REFERENCES products (id),
    product_name VARCHAR(255) NOT NULL,
    quantity     INT NOT NULL,
    unit_price   NUMERIC(10, 2) NOT NULL,
    total_price  NUMERIC(10, 2) NOT NULL
);

INSERT INTO users
SELECT (u ->> 'id')::int,
       u ->> 'email',
       u ->> 'first_name',
       u ->> 'last_name',
       u -> 'shipping_address' ->> 'city',
       u -> 'shipping_address' ->> 'country',
       (u ->> 'is_premium')::boolean,
       (u ->> 'registration_date')::timestamp,
       (u -> 'stats' ->> 'orders_count')::int,
       (u -> 'stats' ->> 'total_spent')::numeric
FROM jsonb_array_elements(pg_read_file('/dataset/users.json')::jsonb) AS u;

-- Image paths in products.json are relative to the bucket; the images
-- themselves are uploaded to SeaweedFS by seed.py (anonymous read is on).
INSERT INTO products
SELECT (p ->> 'id')::int,
       p ->> 'sku',
       p ->> 'name',
       p ->> 'description',
       p ->> 'category',
       p ->> 'brand',
       (p ->> 'price')::numeric,
       (p ->> 'stock_quantity')::int,
       (p ->> 'rating')::numeric,
       (p ->> 'review_count')::int,
       p -> 'features',
       'http://localhost:8333/product-images/' || (p -> 'images' ->> 'main_image'),
       'http://localhost:8333/product-images/' || (p -> 'images' ->> 'thumbnail'),
       (p ->> 'is_active')::boolean,
       (p ->> 'created_at')::timestamp,
       (p ->> 'updated_at')::timestamp
FROM jsonb_array_elements(pg_read_file('/dataset/products.json')::jsonb) AS p;

INSERT INTO orders
SELECT (o ->> 'id')::int,
       o ->> 'order_number',
       (o ->> 'user_id')::int,
       (o ->> 'order_date')::timestamp,
       o ->> 'status',
       (o -> 'totals' ->> 'subtotal')::numeric,
       (o -> 'totals' ->> 'shipping_cost')::numeric,
       (o -> 'totals' ->> 'tax_amount')::numeric,
       (o -> 'totals' ->> 'total')::numeric,
       o -> 'payment_info' ->> 'method',
       o -> 'shipping_address' ->> 'city',
       o -> 'shipping_address' ->> 'country'
FROM jsonb_array_elements(pg_read_file('/dataset/orders.json')::jsonb) AS o;

-- Each order holds its line items as a nested array: unpack it into rows.
INSERT INTO order_items (order_id, product_id, product_name, quantity, unit_price, total_price)
SELECT (o ->> 'id')::int,
       (i ->> 'product_id')::int,
       i ->> 'product_name',
       (i ->> 'quantity')::int,
       (i ->> 'unit_price')::numeric,
       (i ->> 'total_price')::numeric
FROM jsonb_array_elements(pg_read_file('/dataset/orders.json')::jsonb) AS o,
     jsonb_array_elements(o -> 'items') AS i;
