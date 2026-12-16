-- 001_init.sql
-- Model 1 (denormalized) - 9 tables

CREATE TABLE raw_orders (
    order_id INT,
    order_date DATE,
    customer_name TEXT,
    customer_phones TEXT,
    delivery_address TEXT,
    payment_method TEXT,
    medicines TEXT,
    quantities TEXT,
    status TEXT
);

CREATE TABLE raw_medicines (
    medicine_article TEXT,
    medicine_name TEXT,
    category_name TEXT,
    manufacturer_name TEXT,
    dosage_form TEXT,
    active_substances TEXT,
    price NUMERIC(10,2)
);

CREATE TABLE raw_customers (
    customer_name TEXT,
    phones TEXT,
    addresses TEXT
);

CREATE TABLE raw_suppliers (
    supplier_name TEXT,
    supplier_phone TEXT,
    supplier_address TEXT
);

CREATE TABLE raw_batches (
    batch_id INT,
    medicine_article TEXT,
    supplier_name TEXT,
    quantity INT,
    expiry_date DATE,
    receipt_date DATE
);

CREATE TABLE raw_payments (
    order_id INT,
    payment_method TEXT,
    amount NUMERIC(10,2),
    payment_date DATE
);

CREATE TABLE raw_statuses (
    order_id INT,
    status TEXT,
    changed_at TIMESTAMP
);

CREATE TABLE raw_employees (
    employee_id INT,
    full_name TEXT,
    position TEXT,
    phone TEXT
);

CREATE TABLE raw_order_employees (
    order_id INT,
    employee_id INT
);
