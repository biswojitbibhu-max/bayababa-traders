
from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
from pathlib import Path
from datetime import datetime
import os

app = Flask(__name__)
if os.environ.get("VERCEL") == "1":
    app.secret_key = os.environ["SECRET_KEY"]
else:
    app.secret_key = os.environ.get(
        "SECRET_KEY", "local-development-only-change-me"
    )

# Use ONE database for the entire application.
DATABASE = (
    Path("/tmp/shop.db")
    if os.environ.get("VERCEL") == "1"
    else Path(__file__).with_name("shop.db")
)


# =====================================================
# DATABASE CONNECTION
# =====================================================

def get_db():
    db = sqlite3.connect(str(DATABASE), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def table_columns(db, table_name):
    return {
        row["name"]
        for row in db.execute(
            f"PRAGMA table_info({table_name})"
        ).fetchall()
    }


def add_column_if_missing(db, table, column, definition):
    if column not in table_columns(db, table):
        db.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
        )


# =====================================================
# DATABASE INITIALIZATION AND MIGRATION
# =====================================================

def init_db():
    db = get_db()

    try:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                address TEXT NOT NULL DEFAULT '',
                customer_type TEXT NOT NULL DEFAULT 'Regular',
                created_at TEXT NOT NULL DEFAULT '',
                email TEXT DEFAULT '',
                gst_number TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT '',
                brand TEXT DEFAULT '',
                unit TEXT NOT NULL DEFAULT 'Piece',
                purchase_price REAL NOT NULL DEFAULT 0,
                selling_price REAL NOT NULL DEFAULT 0,
                price REAL NOT NULL DEFAULT 0,
                stock REAL NOT NULL DEFAULT 0,
                gst_rate REAL NOT NULL DEFAULT 0,
                description TEXT DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS bills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bill_number TEXT NOT NULL UNIQUE,
                customer_id INTEGER NOT NULL,
                bill_date TEXT NOT NULL,
                subtotal REAL NOT NULL DEFAULT 0,
                discount REAL NOT NULL DEFAULT 0,
                tax_amount REAL NOT NULL DEFAULT 0,
                total REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'UNPAID',
                FOREIGN KEY (customer_id) REFERENCES customers(id)
            );

            CREATE TABLE IF NOT EXISTS bill_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bill_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                quantity REAL NOT NULL,
                unit TEXT NOT NULL DEFAULT 'Piece',
                unit_price REAL NOT NULL DEFAULT 0,
                gst_rate REAL NOT NULL DEFAULT 0,
                line_subtotal REAL NOT NULL DEFAULT 0,
                line_tax REAL NOT NULL DEFAULT 0,
                line_total REAL NOT NULL DEFAULT 0,
                FOREIGN KEY (bill_id) REFERENCES bills(id),
                FOREIGN KEY (product_id) REFERENCES products(id)
            );

            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bill_id INTEGER NOT NULL,
                payment_date TEXT NOT NULL,
                amount REAL NOT NULL,
                method TEXT NOT NULL,
                reference TEXT DEFAULT '',
                FOREIGN KEY (bill_id) REFERENCES bills(id)
            );

            CREATE TABLE IF NOT EXISTS contact_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                email TEXT NOT NULL,
                subject TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # Add missing columns to databases created by older versions.
        migrations = {
            "customers": [
                ("address", "TEXT NOT NULL DEFAULT ''"),
                ("customer_type", "TEXT NOT NULL DEFAULT 'Regular'"),
                ("created_at", "TEXT NOT NULL DEFAULT ''"),
                ("email", "TEXT DEFAULT ''"),
                ("gst_number", "TEXT DEFAULT ''"),
            ],
            "products": [
                ("category", "TEXT NOT NULL DEFAULT ''"),
                ("brand", "TEXT DEFAULT ''"),
                ("unit", "TEXT NOT NULL DEFAULT 'Piece'"),
                ("purchase_price", "REAL NOT NULL DEFAULT 0"),
                ("selling_price", "REAL NOT NULL DEFAULT 0"),
                ("price", "REAL NOT NULL DEFAULT 0"),
                ("stock", "REAL NOT NULL DEFAULT 0"),
                ("gst_rate", "REAL NOT NULL DEFAULT 0"),
                ("description", "TEXT DEFAULT ''"),
                ("active", "INTEGER NOT NULL DEFAULT 1"),
            ],
            "bills": [
                ("bill_number", "TEXT"),
                ("customer_id", "INTEGER"),
                ("bill_date", "TEXT"),
                ("subtotal", "REAL NOT NULL DEFAULT 0"),
                ("discount", "REAL NOT NULL DEFAULT 0"),
                ("tax_amount", "REAL NOT NULL DEFAULT 0"),
                ("total", "REAL NOT NULL DEFAULT 0"),
                ("status", "TEXT NOT NULL DEFAULT 'UNPAID'"),
            ],
            "bill_items": [
                ("product_id", "INTEGER"),
                ("product_name", "TEXT NOT NULL DEFAULT ''"),
                ("quantity", "REAL NOT NULL DEFAULT 1"),
                ("unit", "TEXT NOT NULL DEFAULT 'Piece'"),
                ("unit_price", "REAL NOT NULL DEFAULT 0"),
                ("gst_rate", "REAL NOT NULL DEFAULT 0"),
                ("line_subtotal", "REAL NOT NULL DEFAULT 0"),
                ("line_tax", "REAL NOT NULL DEFAULT 0"),
                ("line_total", "REAL NOT NULL DEFAULT 0"),
            ],
            "payments": [
                ("payment_date", "TEXT"),
                ("amount", "REAL NOT NULL DEFAULT 0"),
                ("method", "TEXT NOT NULL DEFAULT 'Cash'"),
                ("reference", "TEXT DEFAULT ''"),
            ],
        }

        for table, columns in migrations.items():
            for column, definition in columns:
                add_column_if_missing(
                    db, table, column, definition
                )

        # Bring old product price columns into sync.
        product_columns = table_columns(db, "products")

        if "price" in product_columns and "selling_price" in product_columns:
            db.execute("""
                UPDATE products
                SET price = selling_price
                WHERE (price IS NULL OR price <= 0)
                  AND selling_price > 0
            """)

            db.execute("""
                UPDATE products
                SET selling_price = price
                WHERE (selling_price IS NULL OR selling_price <= 0)
                  AND price > 0
            """)

        # ==========================================
        # CREATE ACCOUNTING TABLES
        # ==========================================
        db.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_name TEXT NOT NULL UNIQUE,
                account_type TEXT NOT NULL,
                opening_balance REAL NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS account_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL,
                bill_id INTEGER,
                payment_id INTEGER,
                transaction_date TEXT NOT NULL,
                transaction_type TEXT NOT NULL
                    CHECK (transaction_type IN ('CREDIT', 'DEBIT')),
                category TEXT NOT NULL,
                amount REAL NOT NULL CHECK (amount > 0),
                payment_method TEXT,
                reference TEXT,
                description TEXT,
                source_type TEXT,
                source_id TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (account_id) REFERENCES accounts(id),
                FOREIGN KEY (bill_id) REFERENCES bills(id),
                FOREIGN KEY (payment_id) REFERENCES payments(id),

                UNIQUE (source_type, source_id)
            );

            CREATE TABLE IF NOT EXISTS gateway_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bill_id INTEGER NOT NULL,
                provider TEXT NOT NULL DEFAULT 'razorpay',
                provider_order_id TEXT NOT NULL UNIQUE,
                provider_payment_id TEXT UNIQUE,
                amount REAL NOT NULL CHECK (amount > 0),
                status TEXT NOT NULL DEFAULT 'CREATED',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (bill_id) REFERENCES bills(id)
            );

            CREATE TABLE IF NOT EXISTS webhook_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider_event_id TEXT NOT NULL UNIQUE,
                event_type TEXT NOT NULL,
                processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        # Add missing account setup fields to existing databases
        add_column_if_missing(
            db, "accounts", "account_number", "TEXT"
        )
        add_column_if_missing(
            db, "accounts", "bank_name", "TEXT"
        )
        add_column_if_missing(
            db, "accounts", "account_holder", "TEXT"
        )
        add_column_if_missing(
            db, "accounts", "description", "TEXT"
        )


        db.commit()

    finally:
        db.close()


# Initialize tables when the application starts.
init_db()


# =====================================================
# GENERAL HELPERS
# =====================================================

def money(value):
    return round(float(value or 0) + 0.0000001, 2)


def get_product_price(product):
    keys = product.keys()

    if "price" in keys and product["price"] is not None:
        if float(product["price"] or 0) > 0:
            return float(product["price"])

    if "selling_price" in keys:
        return float(product["selling_price"] or 0)

    return 0.0


def get_bill_summary(db, bill_id):
    bill = db.execute("""
        SELECT
            b.*,
            c.name AS customer_name,
            c.phone AS customer_phone,
            c.address AS customer_address
        FROM bills b
        JOIN customers c ON c.id = b.customer_id
        WHERE b.id = ?
    """, (bill_id,)).fetchone()

    if not bill:
        return None

    paid = db.execute("""
        SELECT COALESCE(SUM(amount), 0)
        FROM payments
        WHERE bill_id = ?
    """, (bill_id,)).fetchone()[0]

    total = money(bill["total"])
    paid = money(paid)
    due = money(max(0, total - paid))

    result = dict(bill)
    result["total_amount"] = total
    result["paid_amount"] = paid
    result["due_amount"] = due

    return result


def refresh_bill_status(db, bill_id):
    bill = db.execute("""
        SELECT total
        FROM bills
        WHERE id = ?
    """, (bill_id,)).fetchone()

    if not bill:
        return

    paid = db.execute("""
        SELECT COALESCE(SUM(amount), 0)
        FROM payments
        WHERE bill_id = ?
    """, (bill_id,)).fetchone()[0]

    total = money(bill["total"])
    paid = money(paid)

    if total <= 0:
        status = "PAID"
    elif paid >= total:
        status = "PAID"
    elif paid > 0:
        status = "PARTIAL"
    else:
        status = "UNPAID"

    db.execute(
        "UPDATE bills SET status = ? WHERE id = ?",
        (status, bill_id)
    )


def get_bill_list(db):
    rows = db.execute("""
        SELECT
            b.*,
            c.name AS customer_name,
            COALESCE(
                (SELECT SUM(p.amount)
                 FROM payments p
                 WHERE p.bill_id = b.id), 0
            ) AS paid_amount
        FROM bills b
        JOIN customers c ON c.id = b.customer_id
        ORDER BY b.id DESC
    """).fetchall()

    bills = []

    for row in rows:
        item = dict(row)
        item["total_amount"] = money(row["total"])
        item["paid_amount"] = money(row["paid_amount"])
        item["due_amount"] = money(
            max(0, item["total_amount"] - item["paid_amount"])
        )
        bills.append(item)

    return bills


def get_active_products(db):
    rows = db.execute("""
        SELECT *
        FROM products
        WHERE COALESCE(active, 1) = 1
        ORDER BY name
    """).fetchall()

    products = []

    for row in rows:
        item = dict(row)
        item["price"] = get_product_price(row)
        products.append(item)

    return products


# =====================================================
# HOME AND INFORMATION PAGES
# =====================================================

@app.route("/")
def home():
    return render_template("home.html")


@app.route("/about-us")
def about_us():
    return render_template("about_us.html")





@app.route("/products")
def products():
    return render_template("products.html")


@app.route("/contact-us", methods=["GET", "POST"])
def contact_us():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()

        if not all([name, phone, email, subject, message]):
            flash("Please complete all fields.", "error")
            return redirect(url_for("contact_us"))

        db = get_db()

        try:
            db.execute("""
                INSERT INTO contact_messages
                (name, phone, email, subject, message)
                VALUES (?, ?, ?, ?, ?)
            """, (name, phone, email, subject, message))

            db.commit()
            flash(
                "Thank you! Your message has been received.",
                "success"
            )
        finally:
            db.close()

        return redirect(url_for("contact_us"))

    return render_template("contact_us.html")


# =====================================================
# BILLING DASHBOARD
# =====================================================

@app.route("/billing")
def billing_dashboard():
    db = get_db()

    try:
        customer_count = db.execute(
            "SELECT COUNT(*) FROM customers"
        ).fetchone()[0]

        product_count = db.execute(
            "SELECT COUNT(*) FROM products"
        ).fetchone()[0]

        bill_count = db.execute(
            "SELECT COUNT(*) FROM bills"
        ).fetchone()[0]

        sales_total = db.execute(
            "SELECT COALESCE(SUM(total), 0) FROM bills"
        ).fetchone()[0]

        paid_total = db.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM payments"
        ).fetchone()[0]

        bills = get_bill_list(db)

        return render_template(
            "billing_dashboard.html",
            customer_count=customer_count,
            product_count=product_count,
            bill_count=bill_count,
            sales_total=money(sales_total),
            paid_total=money(paid_total),
            bills=bills,
        )
    finally:
        db.close()


# =====================================================
# ADD CUSTOMER
# =====================================================

@app.route("/add-customer", methods=["GET", "POST"])
def add_customer():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        gst_number = request.form.get("gst_number", "").strip()
        address = request.form.get("address", "").strip()

        if not name or not phone:
            flash(
                "Customer name and phone number are required.",
                "error"
            )
            return redirect(url_for("add_customer"))

        db = get_db()

        try:
            customer_columns = table_columns(db, "customers")

            fields = ["name", "phone"]
            values = [name, phone]

            optional_values = {
                "email": email,
                "gst_number": gst_number,
                "address": address,
                "customer_type": "Regular",
                "created_at": datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
            }

            for field, value in optional_values.items():
                if field in customer_columns:
                    fields.append(field)
                    values.append(value)

            placeholders = ", ".join(["?"] * len(fields))
            field_names = ", ".join(fields)

            db.execute(
                f"INSERT INTO customers ({field_names}) "
                f"VALUES ({placeholders})",
                values
            )
            db.commit()

            flash("Customer added successfully!", "success")
            return redirect(url_for("add_customer"))

        except sqlite3.Error as error:
            db.rollback()
            flash(f"Could not save customer: {error}", "error")
        finally:
            db.close()

    return render_template("add_customer.html")


# =====================================================
# PRODUCT LIST
# =====================================================

@app.route("/product-list")
def product_list():
    db = get_db()

    try:
        products = get_active_products(db)
        return render_template(
            "product_list.html",
            products=products
        )
    finally:
        db.close()


# =====================================================
# ADD PRODUCT
# =====================================================

@app.route("/add-product", methods=["GET", "POST"])
def add_product():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "").strip()
        price = request.form.get("price", "").strip()
        stock = request.form.get("stock", "").strip()
        unit = request.form.get("unit", "Piece").strip()
        description = request.form.get("description", "").strip()

        if not name or not category or not price or not stock or not unit:
            flash("Please fill in all required fields.", "error")
            return redirect(url_for("add_product"))

        try:
            price_value = float(price)
            stock_value = float(stock)

            if (
                price_value <= 0
                or stock_value < 0
                or not price_value < float("inf")
                or not stock_value < float("inf")
            ):
                raise ValueError

        except (ValueError, OverflowError):
            flash("Enter a valid price and stock quantity.", "error")
            return redirect(url_for("add_product"))

        db = get_db()

        try:
            product_columns = table_columns(db, "products")

            fields = ["name", "category", "stock"]
            values = [name, category, stock_value]

            available_values = {
                "price": price_value,
                "selling_price": price_value,
                "unit": unit,
                "description": description,
                "active": 1,
            }

            for field, value in available_values.items():
                if field in product_columns:
                    fields.append(field)
                    values.append(value)

            placeholders = ", ".join(["?"] * len(fields))
            field_names = ", ".join(fields)

            db.execute(
                f"INSERT INTO products ({field_names}) "
                f"VALUES ({placeholders})",
                values
            )
            db.commit()

            flash("Product added successfully!", "success")
            return redirect(url_for("product_list"))

        except sqlite3.Error as error:
            db.rollback()
            flash(f"Could not save product: {error}", "error")
        finally:
            db.close()

    return render_template("add_product.html")


# =====================================================
# CREATE BILL
# Compatible with create_bill.html
# =====================================================

@app.route("/create-bill", methods=["GET", "POST"])
def create_bill():
    db = get_db()

    if request.method == "GET":
        try:
            customers = db.execute("""
                SELECT *
                FROM customers
                ORDER BY name
            """).fetchall()

            products = get_active_products(db)

            return render_template(
                "create_bill.html",
                customers=customers,
                products=products
            )
        finally:
            db.close()

    try:
        customer_id = request.form.get("customer_id", type=int)
        product_ids = request.form.getlist("product_id[]")
        quantities = request.form.getlist("quantity[]")

        discount_raw = request.form.get("discount", "0")
        paid_raw = request.form.get("paid_amount", "0")
        payment_method = request.form.get(
            "payment_method", "Cash"
        ).strip()

        try:
            discount = money(float(discount_raw or 0))
            paid_amount = money(float(paid_raw or 0))
        except (ValueError, TypeError, OverflowError):
            flash("Enter a valid discount and payment amount.", "error")
            return redirect(url_for("create_bill"))

        if discount < 0 or paid_amount < 0:
            flash("Discount and payment cannot be negative.", "error")
            return redirect(url_for("create_bill"))

        allowed_methods = {
            "Cash", "UPI", "Card", "Bank Transfer", "Credit"
        }

        if payment_method not in allowed_methods:
            flash("Select a valid payment method.", "error")
            return redirect(url_for("create_bill"))

        if not customer_id:
            flash("Please select a customer.", "error")
            return redirect(url_for("create_bill"))

        if not product_ids or len(product_ids) != len(quantities):
            flash("Please add at least one product.", "error")
            return redirect(url_for("create_bill"))

        # Validate rows and combine duplicate product IDs.
        requested = {}

        for product_id_raw, quantity_raw in zip(product_ids, quantities):
            try:
                product_id = int(product_id_raw)
                quantity = float(quantity_raw)
            except (ValueError, TypeError):
                flash("Select valid products and quantities.", "error")
                return redirect(url_for("create_bill"))

            if (
                product_id <= 0
                or quantity <= 0
                or quantity != int(quantity)
                or quantity >= float("inf")
            ):
                flash("Product quantities must be positive whole numbers.", "error")
                return redirect(url_for("create_bill"))

            requested[product_id] = (
                requested.get(product_id, 0) + int(quantity)
            )

        # Start a write transaction before checking stock.
        db.execute("BEGIN IMMEDIATE")

        customer = db.execute(
            "SELECT id FROM customers WHERE id = ?",
            (customer_id,)
        ).fetchone()

        if not customer:
            db.rollback()
            flash("The selected customer does not exist.", "error")
            return redirect(url_for("create_bill"))

        bill_lines = []
        subtotal = 0.0

        for product_id, quantity in requested.items():
            product = db.execute("""
                SELECT *
                FROM products
                WHERE id = ?
                  AND COALESCE(active, 1) = 1
            """, (product_id,)).fetchone()

            if not product:
                db.rollback()
                flash("A selected product was not found.", "error")
                return redirect(url_for("create_bill"))

            stock = float(product["stock"] or 0)
            unit_price = get_product_price(product)

            if quantity > stock:
                db.rollback()
                flash(
                    f"Not enough stock for {product['name']}. "
                    f"Available stock: {stock:g}.",
                    "error"
                )
                return redirect(url_for("create_bill"))

            if unit_price < 0:
                db.rollback()
                flash("A product has an invalid price.", "error")
                return redirect(url_for("create_bill"))

            line_subtotal = money(unit_price * quantity)
            subtotal = money(subtotal + line_subtotal)

            bill_lines.append({
                "product": product,
                "product_id": product_id,
                "product_name": product["name"],
                "quantity": quantity,
                "unit": product["unit"] or "Piece",
                "unit_price": unit_price,
                "line_subtotal": line_subtotal,
                "line_total": line_subtotal,
                "gst_rate": 0,
            })

        if subtotal <= 0:
            db.rollback()
            flash("The bill total must be greater than zero.", "error")
            return redirect(url_for("create_bill"))

        if discount > subtotal:
            db.rollback()
            flash("Discount cannot exceed the subtotal.", "error")
            return redirect(url_for("create_bill"))

        total = money(subtotal - discount)

        if paid_amount > total:
            db.rollback()
            flash("Amount paid cannot exceed the bill total.", "error")
            return redirect(url_for("create_bill"))

        now = datetime.now()
        bill_date = now.strftime("%Y-%m-%d %H:%M:%S")
        bill_number = (
            "BT-" + now.strftime("%Y%m%d-%H%M%S-%f")
        )

        cursor = db.execute("""
            INSERT INTO bills
            (bill_number, customer_id, bill_date, subtotal,
             discount, tax_amount, total, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            bill_number,
            customer_id,
            bill_date,
            subtotal,
            discount,
            0,
            total,
            "UNPAID",
        ))

        bill_id = cursor.lastrowid

        for line in bill_lines:
            db.execute("""
                INSERT INTO bill_items
                (bill_id, product_id, product_name, quantity, unit,
                 unit_price, gst_rate, line_subtotal, line_tax, line_total)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                bill_id,
                line["product_id"],
                line["product_name"],
                line["quantity"],
                line["unit"],
                line["unit_price"],
                line["gst_rate"],
                line["line_subtotal"],
                0,
                line["line_total"],
            ))

            # Update both price fields remain consistent for old templates.
            db.execute("""
                UPDATE products
                SET stock = stock - ?
                WHERE id = ?
            """, (line["quantity"], line["product_id"]))

        if paid_amount > 0:
            db.execute("""
                INSERT INTO payments
                (bill_id, payment_date, amount, method, reference)
                VALUES (?, ?, ?, ?, ?)
            """, (
                bill_id,
                bill_date,
                paid_amount,
                payment_method,
                "",
            ))

        refresh_bill_status(db, bill_id)
        db.commit()

        flash(
            f"Bill {bill_number} created successfully!",
            "success"
        )
        return redirect(url_for("view_bill", bill_id=bill_id))

    except sqlite3.Error as error:
        db.rollback()
        flash(f"Could not create bill: {error}", "error")
        return redirect(url_for("create_bill"))

    finally:
        db.close()


# =====================================================
# BILL HISTORY
# =====================================================

@app.route("/bill-history")
def bill_history():
    db = get_db()

    try:
        bills = get_bill_list(db)

        total_sales = money(sum(
            bill["total_amount"] for bill in bills
        ))
        total_paid = money(sum(
            bill["paid_amount"] for bill in bills
        ))
        total_due = money(sum(
            bill["due_amount"] for bill in bills
        ))

        return render_template(
            "bill_history.html",
            bills=bills,
            total_sales=total_sales,
            total_paid=total_paid,
            total_due=total_due,
        )
    finally:
        db.close()


# =====================================================
# BILL DETAILS
# =====================================================


# =========================
# BILL DETAILS ROUTE
# =========================

@app.route("/bill-details/<int:bill_id>")
def bill_details(bill_id):
    db = get_db()

    bill = db.execute("""
        SELECT *
        FROM bills
        WHERE id = ?
    """, (bill_id,)).fetchone()

    if bill is None:
        db.close()
        flash("Bill not found.", "error")
        return redirect(url_for("bill_history"))

    # Change bill_items and column names if your database
    # uses different names.
    bill_items = db.execute("""
        SELECT *
        FROM bill_items
        WHERE bill_id = ?
    """, (bill_id,)).fetchall()

    db.close()

    return render_template(
        "bill_details.html",
        bill=bill,
        bill_items=bill_items
    )


# =====================================================
# ADD PAYMENT
# =====================================================


# =========================
# FIND BILL PAYMENT
# =========================

@app.route("/find-bill-payment", methods=["GET", "POST"])
def find_bill_payment():
    if request.method == "POST":
        bill_id = request.form.get("bill_id", "").strip()

        if not bill_id.isdigit():
            flash("Please enter a valid bill ID.", "error")
            return redirect(url_for("find_bill_payment"))

        db = get_db()

        bill = db.execute(
            "SELECT * FROM bills WHERE id = ?",
            (int(bill_id),)
        ).fetchone()

        db.close()

        if bill is None:
            flash("Bill not found.", "error")
            return redirect(url_for("find_bill_payment"))

        return redirect(url_for("add_payment", bill_id=int(bill_id)))

    return render_template("find_bill_payment.html")

# =====================================================
# COMPATIBILITY ROUTE FOR OLD find_bill LINKS
# =====================================================


@app.route("/find-bill", methods=["GET", "POST"], endpoint="find_bill")
def find_bill():
    return find_bill_payment()

# =====================================================
# EDIT PRODUCT
# =====================================================


@app.route("/edit-product/<int:product_id>", methods=["GET", "POST"])
def edit_product(product_id):
    db = get_db()

    try:
        product = db.execute(
            "SELECT * FROM products WHERE id = ?",
            (product_id,)
        ).fetchone()

        if product is None:
            flash("Product not found.", "error")
            return redirect(url_for("product_list"))

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            category = request.form.get("category", "").strip()
            brand = request.form.get("brand", "").strip()
            unit = request.form.get("unit", "Piece").strip()
            description = request.form.get("description", "").strip()

            price_raw = request.form.get(
                "price",
                request.form.get("selling_price", "")
            ).strip()

            stock_raw = request.form.get("stock", "").strip()
            purchase_raw = request.form.get("purchase_price", "0").strip()
            gst_raw = request.form.get("gst_rate", "0").strip()

            if not name or not category or not unit:
                flash("Please fill in all required fields.", "error")
                return redirect(
                    url_for("edit_product", product_id=product_id)
                )

            try:
                price = float(price_raw)
                stock = float(stock_raw)
                purchase_price = float(purchase_raw or 0)
                gst_rate = float(gst_raw or 0)

                if not all(
                    value == value and abs(value) != float("inf")
                    for value in (
                        price, stock, purchase_price, gst_rate
                    )
                ):
                    raise ValueError

                if (
                    price <= 0
                    or stock < 0
                    or purchase_price < 0
                    or not 0 <= gst_rate <= 100
                ):
                    raise ValueError

            except (ValueError, TypeError, OverflowError):
                flash(
                    "Enter valid prices, stock, and GST values.",
                    "error"
                )
                return redirect(
                    url_for("edit_product", product_id=product_id)
                )

            columns = table_columns(db, "products")

            values = {
                "name": name,
                "category": category,
                "brand": brand,
                "unit": unit,
                "description": description,
                "price": price,
                "selling_price": price,
                "purchase_price": purchase_price,
                "stock": stock,
                "gst_rate": gst_rate,
            }

            updates = [
                f"{column} = ?"
                for column in values
                if column in columns
            ]

            parameters = [
                value
                for column, value in values.items()
                if column in columns
            ]

            db.execute(
                f"UPDATE products SET {', '.join(updates)} WHERE id = ?",
                (*parameters, product_id)
            )

            db.commit()
            flash("Product updated successfully!", "success")
            return redirect(url_for("product_list"))

        return render_template("edit_product.html", product=product)

    except sqlite3.Error:
        db.rollback()
        flash("A database error occurred while editing the product.", "error")
        return redirect(url_for("product_list"))

    finally:
        db.close()

        # =========================
# DELETE PRODUCT
# =========================


@app.route("/delete-product/<int:product_id>", methods=["POST"])
def delete_product(product_id):
    db = get_db()

    try:
        product = db.execute(
            "SELECT * FROM products WHERE id = ?",
            (product_id,)
        ).fetchone()

        if product is None:
            flash("Product not found.", "error")
            return redirect(url_for("product_list"))

        # Check whether this product is already used in a bill
        bill_item = db.execute(
            "SELECT id FROM bill_items WHERE product_id = ? LIMIT 1",
            (product_id,)
        ).fetchone()

        if bill_item:
            flash(
                "This product is used in bill history and cannot be deleted.",
                "error"
            )
            return redirect(url_for("product_list"))

        db.execute(
            "DELETE FROM products WHERE id = ?",
            (product_id,)
        )
        db.commit()

        flash("Product deleted successfully!", "success")

    except sqlite3.Error:
        db.rollback()
        flash("Unable to delete the product. Please try again.", "error")

    finally:
        db.close()

    return redirect(url_for("product_list"))


# =========================
# VIEW BILL
# =========================

@app.route("/view-bill/<int:bill_id>")
def view_bill(bill_id):
    db = get_db()

    try:
        bill = db.execute("""
            SELECT
                b.*,
                c.name AS customer_name,
                c.phone AS customer_phone,
                c.address AS customer_address,
                c.email AS customer_email,
                c.gst_number AS customer_gst_number
            FROM bills b
            JOIN customers c ON c.id = b.customer_id
            WHERE b.id = ?
        """, (bill_id,)).fetchone()

        if bill is None:
            flash("Bill not found.", "error")
            return redirect(url_for("bill_history"))

        items = db.execute("""
            SELECT *
            FROM bill_items
            WHERE bill_id = ?
            ORDER BY id
        """, (bill_id,)).fetchall()

        payments = db.execute("""
            SELECT *
            FROM payments
            WHERE bill_id = ?
            ORDER BY payment_date, id
        """, (bill_id,)).fetchall()

        paid_amount = sum(float(p["amount"] or 0) for p in payments)
        total_amount = float(bill["total"] or 0)
        due_amount = max(0, total_amount - paid_amount)

        return render_template(
            "view_bill.html",
            bill=bill,
            items=items,
            payments=payments,
            paid_amount=paid_amount,
            due_amount=due_amount
        )

    except sqlite3.Error:
        flash("Unable to load this bill. Please try again.", "error")
        return redirect(url_for("bill_history"))

    finally:
        db.close()




# ==========================================
# ACCOUNTS MANAGEMENT ROUTES
# BAYABABA TRADERS
# ==========================================


@app.route("/accounts-dashboard")
def accounts_dashboard():
    db = get_db()

    # Calculate each account's current recorded balance.
    accounts = db.execute("""
        SELECT
            a.id,
            a.account_name,
            a.account_type,
            a.opening_balance,
            a.is_active,
            a.opening_balance
                + COALESCE(SUM(
                    CASE
                        WHEN t.transaction_type = 'CREDIT'
                            THEN t.amount
                        WHEN t.transaction_type = 'DEBIT'
                            THEN -t.amount
                        ELSE 0
                    END
                ), 0) AS current_balance
        FROM accounts AS a
        LEFT JOIN account_transactions AS t
            ON t.account_id = a.id
        GROUP BY
            a.id,
            a.account_name,
            a.account_type,
            a.opening_balance,
            a.is_active
        ORDER BY a.account_name
    """).fetchall()

    # Calculate total credits and debits.
    totals = db.execute("""
        SELECT
            COALESCE(SUM(
                CASE
                    WHEN transaction_type = 'CREDIT'
                    THEN amount ELSE 0
                END
            ), 0) AS total_credit,

            COALESCE(SUM(
                CASE
                    WHEN transaction_type = 'DEBIT'
                    THEN amount ELSE 0
                END
            ), 0) AS total_debit
        FROM account_transactions
    """).fetchone()

    # Sum the current balances of all accounts.
    total_balance = sum(
        float(account["current_balance"] or 0)
        for account in accounts
    )

    active_accounts = db.execute("""
        SELECT COUNT(*) AS total
        FROM accounts
        WHERE is_active = 1
    """).fetchone()["total"]

    # Get the latest 10 transactions.
    transactions = db.execute("""
        SELECT
            t.id,
            t.transaction_date,
            a.account_name,
            t.category,
            t.payment_method,
            t.reference,
            t.transaction_type,
            t.amount
        FROM account_transactions AS t
        JOIN accounts AS a
            ON a.id = t.account_id
        ORDER BY t.transaction_date DESC, t.id DESC
        LIMIT 10
    """).fetchall()

    return render_template(
        "accounts_dashboard.html",
        total_balance=total_balance,
        total_credit=float(totals["total_credit"] or 0),
        total_debit=float(totals["total_debit"] or 0),
        active_accounts=active_accounts,
        accounts=accounts,
        transactions=transactions
    )





@app.route("/account-setup", methods=["GET", "POST"])
def account_setup():
    db = get_db()

    try:
        if request.method == "POST":
            account_name = request.form.get(
                "account_name", ""
            ).strip()

            account_number = request.form.get(
                "account_number", ""
            ).strip()

            account_type = request.form.get(
                "account_type", ""
            ).strip()

            bank_name = request.form.get(
                "bank_name", ""
            ).strip()

            account_holder = request.form.get(
                "account_holder", ""
            ).strip()

            description = request.form.get(
                "description", ""
            ).strip()

            allowed_types = {
                "Cash", "Bank", "UPI", "Credit", "Other"
            }

            opening_raw = request.form.get(
                "opening_balance", "0"
            ).strip()

            try:
                opening_balance = float(opening_raw or 0)

                if (
                    opening_balance < 0
                    or not opening_balance < float("inf")
                ):
                    raise ValueError

                opening_balance = money(opening_balance)

            except (ValueError, TypeError, OverflowError):
                opening_balance = None
                flash(
                    "Please enter a valid, non-negative opening balance.",
                    "error"
                )

            if not account_name:
                flash("Account name is required.", "error")

            elif account_type not in allowed_types:
                flash("Please select a valid account type.", "error")

            elif opening_balance is not None:
                try:
                    db.execute("""
                        INSERT INTO accounts (
                            account_name,
                            account_number,
                            account_type,
                            bank_name,
                            opening_balance,
                            account_holder,
                            description,
                            is_active
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                    """, (
                        account_name,
                        account_number or None,
                        account_type,
                        bank_name or None,
                        opening_balance,
                        account_holder or None,
                        description or None
                    ))

                    db.commit()
                    flash(
                        "Account created successfully!",
                        "success"
                    )
                    return redirect(url_for("account_setup"))

                except sqlite3.IntegrityError:
                    db.rollback()
                    flash(
                        "An account with this name already exists.",
                        "error"
                    )

        accounts = db.execute("""
            SELECT *
            FROM accounts
            ORDER BY id DESC
        """).fetchall()

        return render_template(
            "account_setup.html",
            accounts=accounts
        )

    finally:
        db.close()

        


@app.route("/account-transactions")
def account_transactions():
    return render_template("account_transactions.html")


@app.route("/add-expense")
def add_expense():
    return render_template("add_expense.html")


@app.route("/transfer-funds")
def transfer_funds():
    return render_template("transfer_funds.html")


@app.route("/account-reports")
def account_reports():
    return render_template("account_reports.html")


@app.route("/pay-online")
def pay_online():
    return render_template("pay_online.html")




# =====================================================
# RUN APPLICATION
# =====================================================
if __name__ == "__main__":
    app.run(debug=True)
