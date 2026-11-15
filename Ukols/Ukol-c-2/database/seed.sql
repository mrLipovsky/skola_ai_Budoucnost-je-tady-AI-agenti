-- Ukol 2: referencni data pro demonstracni katalog.
-- Spoustejte pouze pri inicializaci nove, prazdne databaze "skola".
BEGIN;

CREATE SCHEMA IF NOT EXISTS ukol2_demo;

CREATE TABLE IF NOT EXISTS ukol2_demo.products (
    sku VARCHAR(20) PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price_eur NUMERIC(10, 2) NOT NULL CHECK (price_eur >= 0),
    stock_quantity INTEGER NOT NULL CHECK (stock_quantity >= 0)
);

INSERT INTO ukol2_demo.products
    (sku, name, category, price_eur, stock_quantity)
VALUES
    ('NB001', 'Notebook Study 14', 'notebook', 599.00, 8),
    ('NB002', 'Notebook Pro 15', 'notebook', 999.00, 3),
    ('NB003', 'Notebook Travel 13', 'notebook', 799.00, 0),
    ('MN001', 'Monitor Office 24', 'monitor', 149.00, 12),
    ('MN002', 'Monitor Design 27', 'monitor', 329.00, 4),
    ('AC001', 'Mys Wireless', 'prislusenstvo', 25.00, 30),
    ('AC002', 'Klavesnica Compact', 'prislusenstvo', 49.00, 15),
    ('AC003', 'USB-C Hub', 'prislusenstvo', 39.00, 0),
    ('AU001', 'Sluchadla Basic', 'audio', 59.00, 20),
    ('AU002', 'Sluchadla Pro', 'audio', 129.00, 5)
ON CONFLICT (sku) DO NOTHING;

COMMIT;

-- Kontrolni dotaz:
-- SELECT * FROM ukol2_demo.products ORDER BY sku;
