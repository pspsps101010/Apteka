import unittest
import sqlite3
from unittest.mock import patch
import app

class FakePgCursor:
    """Адаптер курсора для прогона unit и black-box тестов поверх схемы 002_normalize.sql."""
    def __init__(self, sqlite_cur):
        self.cur = sqlite_cur

    def execute(self, query, params=None):
        q = query.replace("%s", "?").replace("CURRENT_DATE", "date('now')")
        if params:
            self.cur.execute(q, params)
        else:
            self.cur.execute(q)

    def fetchone(self):
        return self.cur.fetchone()

    def fetchall(self):
        return self.cur.fetchall()

    @property
    def rowcount(self):
        return self.cur.rowcount

    def close(self):
        self.cur.close()

class FakePgConnection:
    def __init__(self, sqlite_conn):
        self.conn = sqlite_conn

    def cursor(self):
        return FakePgCursor(self.conn.cursor())

    def commit(self):
        self.conn.commit()

    def close(self):
        pass

class TestAptekaStage2(unittest.TestCase):
    def setUp(self):
        self.raw_conn = sqlite3.connect(":memory:")
        cur = self.raw_conn.cursor()
        # Воссоздаем структуру таблиц из ваших файлов 002_normalize.sql и 003_seed_and_migrate.sql
        cur.executescript("""
        CREATE TABLE categories (category_id INTEGER PRIMARY KEY, category_name TEXT);
        CREATE TABLE manufacturers (manufacturer_id INTEGER PRIMARY KEY, manufacturer_name TEXT);
        CREATE TABLE dosage_forms (dosage_form_id INTEGER PRIMARY KEY, form_name TEXT);
        CREATE TABLE medicines (
            medicine_id INTEGER PRIMARY KEY, article TEXT UNIQUE, name TEXT, price REAL,
            category_id INT, manufacturer_id INT, dosage_form_id INT
        );
        CREATE TABLE batches (
            batch_id INTEGER PRIMARY KEY, medicine_id INT, supplier_id INT,
            quantity INT, expiry_date TEXT, receipt_date TEXT
        );
        CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, full_name TEXT);
        CREATE TABLE employees (employee_id INTEGER PRIMARY KEY, full_name TEXT, position TEXT, phone TEXT);
        CREATE TABLE app_users (
            user_id INTEGER PRIMARY KEY, login TEXT UNIQUE, password TEXT,
            role TEXT, employee_id INT, customer_id INT
        );

        INSERT INTO categories VALUES (1, 'Обезболивающие'), (2, 'Витамины'), (3, 'Перевязочные'), (4, 'Сорбенты');
        INSERT INTO manufacturers VALUES (1, 'Фармстандарт'), (2, 'Нижфарм'), (3, 'Ренессанс');
        INSERT INTO dosage_forms VALUES (1, 'Таблетки'), (2, 'Капсулы'), (3, 'Бинт');

        INSERT INTO medicines VALUES
        (1, 'M101', 'Парацетамол', 120.00, 1, 1, 1),
        (2, 'M102', 'Аспирин', 90.00, 1, 2, 1),
        (3, 'M103', 'Активированный уголь', 45.00, 4, 3, 1),
        (4, 'V201', 'Витамин C', 150.00, 2, 1, 2),
        (5, 'B301', 'Бинт', 60.00, 3, 2, 3);

        INSERT INTO batches VALUES
        (1, 1, 1, 100, '2027-12-31', '2026-03-01'),
        (2, 2, 1, 80, '2027-06-30', '2026-03-01'),
        (3, 4, 2, 50, '2027-09-30', '2026-03-02');

        INSERT INTO customers VALUES (1, 'Иванов Иван'), (2, 'Петрова Анна');
        INSERT INTO employees VALUES (1, 'Иванов Иван', 'Фармацевт', '+7-495-111-2233');
        INSERT INTO app_users VALUES
        (1, 'admin', 'admin123', 'admin', 1, NULL),
        (2, 'ivanov', '12345', 'client', NULL, 1);
        """)
        self.raw_conn.commit()
        self.conn = FakePgConnection(self.raw_conn)

    def tearDown(self):
        self.raw_conn.close()

    # Unit-тест 1: Авторизация
    def test_unit_authentication(self):
        user = app.authenticate("ivanov", "12345", conn=self.conn)
        self.assertEqual(user["display_name"], "Иванов Иван")
        self.assertEqual(user["role"], "client")
        with self.assertRaises(PermissionError):
            app.authenticate("ivanov", "wrong_pass", conn=self.conn)

    # Unit-тест 2: Обновление карточки лекарства
    def test_unit_update_medicine(self):
        app.update_medicine(1, "Парацетамол Форте", 145.00, 1, 1, 1, conn=self.conn)
        rows = app.search_and_sort_medicines(search_text="M101", conn=self.conn)
        self.assertEqual(rows[0][2], "Парацетамол Форте")
        self.assertEqual(rows[0][6], 145.00)
        with self.assertRaises(ValueError):
            app.update_medicine(1, "Парацетамол", -50.0, 1, 1, 1, conn=self.conn)

    # Black-box тест 1: Добавление в корзину с контролем остатка в batches
    def test_blackbox_cart_batch_limit(self):
        cart = {}
        # Витамин C (medicine_id=4) имеет партию 50 шт.
        app.add_to_cart_logic(cart, medicine_id=4, qty=30, conn=self.conn)
        self.assertEqual(cart[4], 30)
        # Попытка добавить еще 25 шт. (30 + 25 > 50) должна вызвать исключение
        with self.assertRaises(ValueError):
            app.add_to_cart_logic(cart, medicine_id=4, qty=25, conn=self.conn)

    # Black-box тест 2: Фильтрация по категории и сортировка по возрастанию цены
    def test_blackbox_filter_and_sort(self):
        rows = app.search_and_sort_medicines(category_name="Обезболивающие", sort_mode="Цена: по возрастанию", conn=self.conn)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][2], "Аспирин")       # 90.00
        self.assertEqual(rows[1][2], "Парацетамол")   # 120.00

if __name__ == "__main__":
    unittest.main()
