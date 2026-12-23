import tkinter as tk
from tkinter import ttk, messagebox
import psycopg2
from psycopg2 import Error

DB_CONFIG = {
    "dbname": "apteka_db",
    "user": "postgres",
    "password": "",
    "host": "localhost",
    "port": "5432"
}

def get_connection():
    return psycopg2.connect(**DB_CONFIG)

def init_auth_schema():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS app_users (
        user_id SERIAL PRIMARY KEY,
        login TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('admin', 'pharmacist', 'client')),
        employee_id INT REFERENCES employees(employee_id),
        customer_id INT REFERENCES customers(customer_id)
    );
    """)
    cur.execute("SELECT COUNT(*) FROM app_users;")
    if cur.fetchone()[0] == 0:
        cur.execute("""
        INSERT INTO app_users (login, password, role, employee_id, customer_id) VALUES
        ('admin', 'admin123', 'admin', 1, NULL),
        ('ivanov_emp', '12345', 'pharmacist', 1, NULL),
        ('ivanov', '12345', 'client', NULL, 1),
        ('petrova', '12345', 'client', NULL, 2);
        """)
    conn.commit()
    cur.close()
    conn.close()

def authenticate(login, password, conn=None):
    if not login.strip() or not password.strip():
        raise ValueError("Заполните логин и пароль.")
    own = conn is None
    if own: conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT u.user_id, u.login, u.role, u.employee_id, u.customer_id,
               COALESCE(e.full_name, c.full_name, u.login)
        FROM app_users u
        LEFT JOIN employees e ON u.employee_id = e.employee_id
        LEFT JOIN customers c ON u.customer_id = c.customer_id
        WHERE u.login = %s AND u.password = %s;
    """, (login.strip(), password.strip()))
    row = cur.fetchone()
    cur.close()
    if own: conn.close()
    if not row:
        raise PermissionError("Неверный логин или пароль.")
    return {"user_id": row[0], "login": row[1], "role": row[2],
            "employee_id": row[3], "customer_id": row[4], "display_name": row[5]}

def add_medicine(article, name, price, category_id, manufacturer_id, dosage_form_id, conn=None):
    if not article.strip() or not name.strip() or price <= 0:
        raise ValueError("Артикул и название обязательны, цена должна быть больше 0.")
    own = conn is None
    if own: conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO medicines (article, name, price, category_id, manufacturer_id, dosage_form_id)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING medicine_id;
    """, (article.strip(), name.strip(), price, category_id, manufacturer_id, dosage_form_id))
    new_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    if own: conn.close()
    return new_id

def update_medicine(medicine_id, name, price, category_id, manufacturer_id, dosage_form_id, conn=None):
    if not name.strip() or price <= 0:
        raise ValueError("Название не должно быть пустым, а цена должна быть больше 0.")
    own = conn is None
    if own: conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE medicines
        SET name = %s, price = %s, category_id = %s, manufacturer_id = %s, dosage_form_id = %s
        WHERE medicine_id = %s;
    """, (name.strip(), price, category_id, manufacturer_id, dosage_form_id, medicine_id))
    updated = cur.rowcount
    conn.commit()
    cur.close()
    if own: conn.close()
    if updated == 0:
        raise LookupError("Лекарство не найдено.")

def get_available_stock(medicine_id, conn=None):
    own = conn is None
    if own: conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT COALESCE(SUM(quantity), 0)
        FROM batches
        WHERE medicine_id = %s AND expiry_date > CURRENT_DATE;
    """, (medicine_id,))
    stock = int(cur.fetchone()[0])
    cur.close()
    if own: conn.close()
    return stock

def add_to_cart_logic(cart, medicine_id, qty=1, conn=None):
    if qty <= 0:
        raise ValueError("Количество упаковок должно быть больше 0.")
    available = get_available_stock(medicine_id, conn=conn)
    current = cart.get(medicine_id, 0)
    if current + qty > available:
        raise ValueError(f"Недостаточно лекарства в партиях (доступно: {available} шт.).")
    cart[medicine_id] = current + qty
    return cart

def search_and_sort_medicines(search_text="", category_name="Все", sort_mode="По умолчанию", conn=None):
    own = conn is None
    if own: conn = get_connection()
    cur = conn.cursor()
    sql = """
        SELECT m.medicine_id, m.article, m.name, c.category_name,
               mf.manufacturer_name, df.form_name, m.price,
               COALESCE((SELECT SUM(b.quantity) FROM batches b
                         WHERE b.medicine_id = m.medicine_id AND b.expiry_date > CURRENT_DATE), 0) AS stock
        FROM medicines m
        JOIN categories c ON m.category_id = c.category_id
        JOIN manufacturers mf ON m.manufacturer_id = mf.manufacturer_id
        JOIN dosage_forms df ON m.dosage_form_id = df.dosage_form_id
        WHERE 1=1
    """
    params = []
    if search_text.strip():
        sql += " AND (LOWER(m.name) LIKE %s OR LOWER(m.article) LIKE %s)"
        q = f"%{search_text.strip().lower()}%"
        params.extend([q, q])
    if category_name != "Все":
        sql += " AND c.category_name = %s"
        params.append(category_name)
    if sort_mode == "Цена: по возрастанию": sql += " ORDER BY m.price ASC"
    elif sort_mode == "Цена: по убыванию": sql += " ORDER BY m.price DESC"
    elif sort_mode == "Название (А-Я)": sql += " ORDER BY m.name ASC"
    else: sql += " ORDER BY m.medicine_id ASC"
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    if own: conn.close()
    return rows

def create_order(customer_id, cart, conn=None):
    if not cart:
        raise ValueError("Корзина пуста.")
    own = conn is None
    if own: conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT status_id FROM order_statuses WHERE status_name = 'Ожидание';")
    row = cur.fetchone()
    status_id = row[0] if row else 3
    cur.execute("SELECT payment_method_id FROM payment_methods LIMIT 1;")
    pm_row = cur.fetchone()
    pm_id = pm_row[0] if pm_row else 1
    cur.execute("SELECT address_id FROM addresses WHERE customer_id = %s LIMIT 1;", (customer_id,))
    adr = cur.fetchone()
    addr_id = adr[0] if adr else None
    cur.execute("""
        INSERT INTO orders (order_date, customer_id, address_id, payment_method_id, status_id)
        VALUES (CURRENT_DATE, %s, %s, %s, %s) RETURNING order_id;
    """, (customer_id, addr_id, pm_id, status_id))
    order_id = cur.fetchone()[0]
    for med_id, qty in cart.items():
        cur.execute("""
            INSERT INTO order_items (order_id, medicine_id, quantity)
            VALUES (%s, %s, %s);
        """, (order_id, med_id, qty))
    conn.commit()
    cur.close()
    if own: conn.close()
    return order_id

def get_orders(conn=None):
    own = conn is None
    if own: conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT o.order_id, o.order_date, c.full_name, s.status_name,
               COALESCE(SUM(oi.quantity * m.price), 0) AS total
        FROM orders o
        LEFT JOIN customers c ON o.customer_id = c.customer_id
        LEFT JOIN order_statuses s ON o.status_id = s.status_id
        LEFT JOIN order_items oi ON o.order_id = oi.order_id
        LEFT JOIN medicines m ON oi.medicine_id = m.medicine_id
        GROUP BY o.order_id, o.order_date, c.full_name, s.status_name
        ORDER BY o.order_date DESC;
    """)
    rows = cur.fetchall()
    cur.close()
    if own: conn.close()
    return rows

def update_order_status(order_id, status_id, conn=None):
    own = conn is None
    if own: conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE orders SET status_id = %s WHERE order_id = %s;", (status_id, order_id))
    conn.commit()
    cur.close()
    if own: conn.close()

class AptekaApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Аптека Здоровье+ — Вход в систему (PostgreSQL 16)")
        self.geometry("960x560")
        self.current_user = None
        self.cart = {}
        self.show_login()

    def clear_window(self):
        for w in self.winfo_children():
            w.destroy()

    def show_login(self):
        self.clear_window()
        frame = ttk.Frame(self, padding=30)
        frame.place(relx=0.5, rely=0.5, anchor="center")
        ttk.Label(frame, text="Аптека Здоровье+ — Вход в систему", font=("Arial", 14, "bold")).grid(row=0, column=0, columnspan=2, pady=12)
        ttk.Label(frame, text="Логин:").grid(row=1, column=0, sticky="e", padx=5, pady=5)
        e_login = ttk.Entry(frame, width=26); e_login.insert(0, "ivanov"); e_login.grid(row=1, column=1, pady=5)
        ttk.Label(frame, text="Пароль:").grid(row=2, column=0, sticky="e", padx=5, pady=5)
        e_pass = ttk.Entry(frame, width=26, show="*"); e_pass.insert(0, "12345"); e_pass.grid(row=2, column=1, pady=5)
        def do_login():
            try:
                self.current_user = authenticate(e_login.get(), e_pass.get())
                self.cart = {}
                self.show_catalog()
            except Exception as exc:
                messagebox.showerror("Ошибка авторизации", str(exc))
        ttk.Button(frame, text="Войти", command=do_login).grid(row=3, column=0, columnspan=2, pady=15)
        ttk.Label(frame, text="Тестовые учетные записи: admin / admin123 | ivanov / 12345", foreground="gray").grid(row=4, column=0, columnspan=2)

    def show_catalog(self):
        self.clear_window()
        top = ttk.Frame(self, padding=10); top.pack(fill="x")
        ttk.Label(top, text=f"Пользователь: {self.current_user['display_name']} | Роль: {self.current_user['role']}", font=("Arial", 10, "bold")).pack(side="left")
        ttk.Label(top, text="Статус БД: PostgreSQL подключен", foreground="green", font=("Arial", 9, "bold")).pack(side="left", padx=20)
        ttk.Button(top, text="Выйти", command=self.show_login).pack(side="right")
        if self.current_user["role"] in ("admin", "pharmacist"):
            ttk.Button(top, text="Заказы", command=self.show_orders).pack(side="right", padx=5)
        filters = ttk.Frame(self, padding=10); filters.pack(fill="x")
        ttk.Label(filters, text="Поиск (название / арт.):").pack(side="left", padx=5)
        v_search = tk.StringVar(); ttk.Entry(filters, textvariable=v_search, width=22).pack(side="left", padx=5)
        ttk.Label(filters, text="Категория:").pack(side="left", padx=5)
        v_cat = tk.StringVar(value="Все")
        ttk.Combobox(filters, textvariable=v_cat, values=["Все", "Обезболивающие", "Витамины", "Перевязочные", "Сорбенты"], state="readonly", width=16).pack(side="left", padx=5)
        ttk.Label(filters, text="Сортировка:").pack(side="left", padx=5)
        v_sort = tk.StringVar(value="По умолчанию")
        ttk.Combobox(filters, textvariable=v_sort, values=["По умолчанию", "Цена: по возрастанию", "Цена: по убыванию", "Название (А-Я)"], state="readonly", width=20).pack(side="left", padx=5)
        cols = ("ID", "Артикул", "Название", "Категория", "Производитель", "Форма", "Цена (руб.)", "В партиях")
        tree = ttk.Treeview(self, columns=cols, show="headings", height=15)
        widths = [45, 75, 170, 125, 125, 95, 95, 85]
        for col, w in zip(cols, widths):
            tree.heading(col, text=col); tree.column(col, width=w, anchor="center")
        tree.pack(fill="both", expand=True, padx=10, pady=5)
        def reload_data():
            for row in tree.get_children(): tree.delete(row)
            try:
                for r in search_and_sort_medicines(v_search.get(), v_cat.get(), v_sort.get()):
                    tree.insert("", "end", values=r)
            except Exception as exc:
                messagebox.showerror("Ошибка запроса к БД", str(exc))
        ttk.Button(filters, text="Найти / Сортировать", command=reload_data).pack(side="left", padx=8)
        bottom = ttk.Frame(self, padding=10); bottom.pack(fill="x")
        cart_label = ttk.Label(bottom, text="В корзине позиций: 0", font=("Arial", 10, "bold")); cart_label.pack(side="right", padx=10)
        def on_add_cart():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("Выбор товара", "Выберите лекарство в таблице."); return
            item = tree.item(sel[0])["values"]
            try:
                add_to_cart_logic(self.cart, int(item[0]), 1)
                cart_label.config(text=f"В корзине упаковок: {sum(self.cart.values())}")
                messagebox.showinfo("Корзина", f"Лекарство {item[2]} добавлено в корзину!")
            except Exception as exc:
                messagebox.showerror("Ошибка добавления", str(exc))
        def on_add_medicine():
            win = tk.Toplevel(self); win.title("Добавление лекарства"); win.geometry("360x280")
            ttk.Label(win, text="Артикул:").grid(row=0, column=0, padx=10, pady=6, sticky="e")
            e_art = ttk.Entry(win, width=25); e_art.grid(row=0, column=1)
            ttk.Label(win, text="Название:").grid(row=1, column=0, padx=10, pady=6, sticky="e")
            e_name = ttk.Entry(win, width=25); e_name.grid(row=1, column=1)
            ttk.Label(win, text="Цена (руб.):").grid(row=2, column=0, padx=10, pady=6, sticky="e")
            e_price = ttk.Entry(win, width=25); e_price.grid(row=2, column=1)
            ttk.Label(win, text="ID категории (1-4):").grid(row=3, column=0, padx=10, pady=6, sticky="e")
            e_cat = ttk.Entry(win, width=25); e_cat.insert(0, "1"); e_cat.grid(row=3, column=1)
            ttk.Label(win, text="ID производителя (1-3):").grid(row=4, column=0, padx=10, pady=6, sticky="e")
            e_mf = ttk.Entry(win, width=25); e_mf.insert(0, "1"); e_mf.grid(row=4, column=1)
            ttk.Label(win, text="ID формы (1-4):").grid(row=5, column=0, padx=10, pady=6, sticky="e")
            e_df = ttk.Entry(win, width=25); e_df.insert(0, "1"); e_df.grid(row=5, column=1)
            def save():
                try:
                    new_id = add_medicine(e_art.get(), e_name.get(), float(e_price.get()),
                                          int(e_cat.get()), int(e_mf.get()), int(e_df.get()))
                    reload_data(); win.destroy()
                    messagebox.showinfo("Успех", f"Лекарство добавлено (ID {new_id})")
                except Exception as exc:
                    messagebox.showerror("Ошибка добавления", str(exc))
            ttk.Button(win, text="Добавить", command=save).grid(row=6, column=0, columnspan=2, pady=12)
        def on_edit_medicine():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("Выбор товара", "Выберите лекарство для редактирования."); return
            item = tree.item(sel[0])["values"]
            win = tk.Toplevel(self); win.title(f"Редактирование: {item[2]} ({item[1]})"); win.geometry("360x240")
            ttk.Label(win, text="Название:").grid(row=0, column=0, padx=10, pady=8, sticky="e")
            e_name = ttk.Entry(win, width=25); e_name.insert(0, item[2]); e_name.grid(row=0, column=1)
            ttk.Label(win, text="Цена (руб.):").grid(row=1, column=0, padx=10, pady=8, sticky="e")
            e_price = ttk.Entry(win, width=25); e_price.insert(0, str(item[6])); e_price.grid(row=1, column=1)
            ttk.Label(win, text="ID категории (1-4):").grid(row=2, column=0, padx=10, pady=8, sticky="e")
            e_cat = ttk.Entry(win, width=25); e_cat.insert(0, "1"); e_cat.grid(row=2, column=1)
            ttk.Label(win, text="ID производителя (1-3):").grid(row=3, column=0, padx=10, pady=8, sticky="e")
            e_mf = ttk.Entry(win, width=25); e_mf.insert(0, "1"); e_mf.grid(row=3, column=1)
            ttk.Label(win, text="ID формы (1-4):").grid(row=4, column=0, padx=10, pady=8, sticky="e")
            e_df = ttk.Entry(win, width=25); e_df.insert(0, "1"); e_df.grid(row=4, column=1)
            def save():
                try:
                    update_medicine(int(item[0]), e_name.get(), float(e_price.get()), int(e_cat.get()), int(e_mf.get()), int(e_df.get()))
                    reload_data(); win.destroy()
                    messagebox.showinfo("Успех", "Карточка лекарства успешно обновлена в PostgreSQL!")
                except Exception as exc:
                    messagebox.showerror("Ошибка обновления", str(exc))
            ttk.Button(win, text="Сохранить изменения", command=save).grid(row=5, column=0, columnspan=2, pady=12)
        ttk.Button(bottom, text="Добавить в корзину", command=on_add_cart).pack(side="left", padx=5)
        if self.current_user["role"] in ("admin", "pharmacist"):
            ttk.Button(bottom, text="Добавить лекарство", command=on_add_medicine).pack(side="left", padx=5)
            ttk.Button(bottom, text="Редактировать лекарство", command=on_edit_medicine).pack(side="left", padx=5)
        if self.current_user["role"] == "client":
            ttk.Button(bottom, text="Оформить заказ", command=self.on_checkout).pack(side="left", padx=5)
        reload_data()

    def on_checkout(self):
        if self.current_user["customer_id"] is None:
            messagebox.showerror("Ошибка", "У этого пользователя нет связанного customer_id.")
            return
        try:
            order_id = create_order(self.current_user["customer_id"], self.cart)
            self.cart = {}
            messagebox.showinfo("Заказ оформлен", f"Заказ №{order_id} успешно оформлен!")
            self.show_catalog()
        except Exception as exc:
            messagebox.showerror("Ошибка оформления", str(exc))

    def show_orders(self):
        self.clear_window()
        top = ttk.Frame(self, padding=10); top.pack(fill="x")
        ttk.Label(top, text="Заказы (роль: администратор/фармацевт)", font=("Arial", 12, "bold")).pack(side="left")
        ttk.Button(top, text="Назад", command=self.show_catalog).pack(side="right")
        cols = ("ID", "Дата", "Клиент", "Статус", "Сумма")
        tree = ttk.Treeview(self, columns=cols, show="headings", height=15)
        for col, w in zip(cols, [50, 100, 200, 150, 100]):
            tree.heading(col, text=col); tree.column(col, width=w, anchor="center")
        tree.pack(fill="both", expand=True, padx=10, pady=5)
        for r in get_orders():
            tree.insert("", "end", values=r)
        bottom = ttk.Frame(self, padding=10); bottom.pack(fill="x")
        ttk.Label(bottom, text="Новый статус (ID 1-3):").pack(side="left", padx=5)
        e_status = ttk.Entry(bottom, width=5); e_status.insert(0, "1"); e_status.pack(side="left", padx=5)
        def apply_status():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("Выбор", "Выберите заказ."); return
            try:
                order_id = int(tree.item(sel[0])["values"][0])
                update_order_status(order_id, int(e_status.get()))
                messagebox.showinfo("Успех", f"Статус заказа №{order_id} обновлён.")
                self.show_orders()
            except Exception as exc:
                messagebox.showerror("Ошибка", str(exc))
        ttk.Button(bottom, text="Обновить статус", command=apply_status).pack(side="left", padx=5)

if __name__ == "__main__":
    try:
        init_auth_schema()
        app = AptekaApp()
        app.mainloop()
    except Error as db_err:
        print(f"Ошибка подключения к PostgreSQL: {db_err}")
