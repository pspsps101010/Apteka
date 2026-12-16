-- 002_normalize.sql
-- Model 2 (normalized to 3NF)

CREATE TABLE categories (
    category_id SERIAL PRIMARY KEY,
    category_name TEXT NOT NULL
);

CREATE TABLE manufacturers (
    manufacturer_id SERIAL PRIMARY KEY,
    manufacturer_name TEXT NOT NULL
);

CREATE TABLE dosage_forms (
    dosage_form_id SERIAL PRIMARY KEY,
    form_name TEXT NOT NULL
);

CREATE TABLE active_substances (
    substance_id SERIAL PRIMARY KEY,
    substance_name TEXT NOT NULL
);

CREATE TABLE medicines (
    medicine_id SERIAL PRIMARY KEY,
    article TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    price NUMERIC(10,2) NOT NULL,
    category_id INT REFERENCES categories(category_id),
    manufacturer_id INT REFERENCES manufacturers(manufacturer_id),
    dosage_form_id INT REFERENCES dosage_forms(dosage_form_id)
);

CREATE TABLE medicine_substances (
    medicine_id INT REFERENCES medicines(medicine_id),
    substance_id INT REFERENCES active_substances(substance_id),
    PRIMARY KEY (medicine_id, substance_id)
);

CREATE TABLE customers (
    customer_id SERIAL PRIMARY KEY,
    full_name TEXT NOT NULL
);

CREATE TABLE customer_phones (
    phone_id SERIAL PRIMARY KEY,
    customer_id INT REFERENCES customers(customer_id),
    phone TEXT NOT NULL
);

CREATE TABLE addresses (
    address_id SERIAL PRIMARY KEY,
    customer_id INT REFERENCES customers(customer_id),
    address TEXT NOT NULL
);

CREATE TABLE payment_methods (
    payment_method_id SERIAL PRIMARY KEY,
    method_name TEXT NOT NULL
);

CREATE TABLE order_statuses (
    status_id SERIAL PRIMARY KEY,
    status_name TEXT NOT NULL
);

CREATE TABLE orders (
    order_id SERIAL PRIMARY KEY,
    order_date DATE NOT NULL,
    customer_id INT REFERENCES customers(customer_id),
    address_id INT REFERENCES addresses(address_id),
    payment_method_id INT REFERENCES payment_methods(payment_method_id),
    status_id INT REFERENCES order_statuses(status_id)
);

CREATE TABLE order_items (
    order_item_id SERIAL PRIMARY KEY,
    order_id INT REFERENCES orders(order_id),
    medicine_id INT REFERENCES medicines(medicine_id),
    quantity INT NOT NULL
);

CREATE TABLE suppliers (
    supplier_id SERIAL PRIMARY KEY,
    supplier_name TEXT NOT NULL,
    phone TEXT,
    address TEXT
);

CREATE TABLE batches (
    batch_id SERIAL PRIMARY KEY,
    medicine_id INT REFERENCES medicines(medicine_id),
    supplier_id INT REFERENCES suppliers(supplier_id),
    quantity INT NOT NULL,
    expiry_date DATE NOT NULL,
    receipt_date DATE NOT NULL
);

CREATE TABLE employees (
    employee_id SERIAL PRIMARY KEY,
    full_name TEXT NOT NULL,
    position TEXT,
    phone TEXT
);

CREATE TABLE order_employees (
    order_id INT REFERENCES orders(order_id),
    employee_id INT REFERENCES employees(employee_id),
    PRIMARY KEY (order_id, employee_id)
);
