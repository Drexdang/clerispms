import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
import hashlib
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
import io
import base64
import re

import streamlit.components.v1 as components

# ────────────────────────────────────────────────
# This MUST be the VERY FIRST Streamlit command
st.set_page_config(
    page_title="Cleris Bar & Lodge",
    page_icon="🍻",
    layout="wide"
)
# ────────────────────────────────────────────────

# Now it's safe to use components.html for PWA
components.html("""
<link rel="manifest" href="/static/manifest.json">
<meta name="theme-color" content="#e74c3c">
<script>
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/static/sw.js')
        .then(reg => console.log('Service Worker registered'))
        .catch(err => console.log('Service Worker registration failed:', err));
    });
  }
</script>
""", height=0)
# Database Initialization
def close_db_connections():
    """Close any existing SQLite connections to prevent locking."""
    try:
        conn = sqlite3.connect('Business.db', timeout=10)
        conn.close()
    except sqlite3.OperationalError:
        pass

def init_db():
    close_db_connections()
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            c = conn.cursor()
            
            # Users table
            c.execute('''CREATE TABLE IF NOT EXISTS users (
                        username TEXT PRIMARY KEY,
                        password TEXT,
                        role TEXT)''')
            
            # Drinks table
            c.execute('''CREATE TABLE IF NOT EXISTS drinks (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT UNIQUE,
                        price REAL)''')
            
            # Rooms table
            c.execute('''CREATE TABLE IF NOT EXISTS rooms (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT UNIQUE,
                        price REAL)''')
            
            # Sales table
            c.execute('''CREATE TABLE IF NOT EXISTS sales (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        item_type TEXT,
                        item_name TEXT,
                        price REAL,
                        quantity INTEGER,
                        total REAL,
                        sale_date TEXT,
                        employee TEXT,
                        invoice_id INTEGER)''')
            
            # Invoices table
            c.execute('''CREATE TABLE IF NOT EXISTS invoices (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        customer_name TEXT,
                        customer_email TEXT,
                        total_amount REAL,
                        invoice_date TEXT,
                        status TEXT)''')
            
            # Accounts Payable table
            c.execute('''CREATE TABLE IF NOT EXISTS accounts_payable (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        vendor_name TEXT,
                        bill_amount REAL,
                        amount_due REAL,
                        bill_date TEXT,
                        due_date TEXT,
                        status TEXT,
                        payment_date TEXT,
                        payment_amount REAL,
                        recorded_by TEXT)''')
            
            # Accounts Receivable table
            c.execute('''CREATE TABLE IF NOT EXISTS accounts_receivable (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        invoice_id INTEGER UNIQUE,
                        customer_name TEXT,
                        amount_due REAL,
                        due_date TEXT,
                        status TEXT,
                        payment_date TEXT,
                        payment_amount REAL,
                        recorded_by TEXT)''')
            
            # Inventory table
            c.execute('''CREATE TABLE IF NOT EXISTS inventory (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        item_name TEXT UNIQUE,
                        item_type TEXT,
                        quantity INTEGER,
                        unit_price REAL,
                        last_updated TEXT,
                        updated_by TEXT)''')
            
            # General Journal table
            c.execute('''CREATE TABLE IF NOT EXISTS general_journal (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        transaction_date TEXT,
                        account TEXT,
                        debit REAL,
                        credit REAL,
                        description TEXT,
                        reference_id INTEGER,
                        reference_type TEXT,
                        recorded_by TEXT)''')
            
            # Check and add 'amount_due' column to accounts_payable
            c.execute("PRAGMA table_info(accounts_payable)")
            columns = [col[1] for col in c.fetchall()]
            if 'amount_due' not in columns:
                st.warning("Adding missing 'amount_due' column to accounts_payable table.")
                c.execute('ALTER TABLE accounts_payable ADD COLUMN amount_due REAL')
                c.execute('UPDATE accounts_payable SET amount_due = bill_amount WHERE amount_due IS NULL')
            
            # Insert default data
            default_users = [
                ('admin', hashlib.sha256('password123'.encode()).hexdigest(), 'manager'),
                ('employee1', hashlib.sha256('emp123'.encode()).hexdigest(), 'employee')
            ]
            sample_drinks = [
                ('Whiskey', 10.0), ('Vodka', 8.0), ('Beer', 5.0), ('Wine', 7.0),
                ('Cocktail', 12.0), ('Juice', 3.0), ('Soda', 2.0)
            ]
            sample_rooms = [
                ('Single Room', 50.0), ('Double Room', 80.0), ('Suite', 120.0),
                ('Deluxe Suite', 150.0), ('Family Room', 100.0),
                ('Standard Room', 60.0), ('Executive Suite', 200.0),
                ('Twin Room', 70.0), ('Presidential Suite', 300.0), ('Budget Room', 40.0)
            ]
            sample_inventory = [
                ('Whiskey', 'Drink', 100, 10.0, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'admin'),
                ('Vodka', 'Drink', 150, 8.0, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'admin'),
                ('Beer', 'Drink', 200, 5.0, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'admin'),
                ('Single Room', 'Room', 10, 50.0, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'admin'),
                ('Double Room', 'Room', 8, 80.0, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'admin')
            ]
            
            c.executemany('INSERT OR IGNORE INTO users (username, password, role) VALUES (?, ?, ?)', default_users)
            c.executemany('INSERT OR IGNORE INTO drinks (name, price) VALUES (?, ?)', sample_drinks)
            c.executemany('INSERT OR IGNORE INTO rooms (name, price) VALUES (?, ?)', sample_rooms)
            c.executemany('INSERT OR IGNORE INTO inventory (item_name, item_type, quantity, unit_price, last_updated, updated_by) VALUES (?, ?, ?, ?, ?, ?)', sample_inventory)
            
            conn.commit()
    except sqlite3.OperationalError as e:
        st.error(f"Database error during initialization: {e}")
        raise

# Helper Functions
def verify_login(username, password, required_role=None):
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            c = conn.cursor()
            hashed_pass = hashlib.sha256(password.encode()).hexdigest()
            c.execute('SELECT role, username FROM users WHERE username = ? AND password = ?', 
                     (username, hashed_pass))
            user = c.fetchone()
            return user[1] if user and (not required_role or user[0] == required_role) else None
    except sqlite3.OperationalError as e:
        st.error(f"Database error during login: {e}")
        return None

def is_valid_email(email):
    return bool(re.match(r"[^@]+@[^@]+\.[^@]+", email))

def get_items(item_type):
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            c = conn.cursor()
            table = 'drinks' if item_type == 'Drink' else 'rooms'
            c.execute(f'SELECT name, price FROM {table}')
            return c.fetchall()
    except sqlite3.OperationalError as e:
        st.error(f"Database error while fetching items: {e}")
        return []

def record_journal_entry(transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by):
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            c = conn.cursor()
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by))
            conn.commit()
            return True, None
    except sqlite3.OperationalError as e:
        st.error(f"Database error during journal entry: {e}")
        return False, "Database operation failed."

def record_sale(item_type, item_name, price, quantity, employee, customer_name, customer_email, payment_status='Credit'):
    if not customer_name.strip() or not customer_email.strip():
        return None, "Customer name and email are required."
    if not is_valid_email(customer_email):
        return None, "Invalid email format."
    if quantity <= 0:
        return None, "Quantity must be positive."
    
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            conn.execute('PRAGMA foreign_keys = ON')
            c = conn.cursor()
            
            # Check inventory
            c.execute('SELECT quantity FROM inventory WHERE item_name = ? AND item_type = ?', (item_name, item_type))
            inventory = c.fetchone()
            if not inventory or inventory[0] < quantity:
                return None, "Insufficient inventory."
            
            total = price * quantity
            sale_date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            
            # Create invoice
            invoice_status = 'Paid' if payment_status == 'Cash' else 'Pending'
            c.execute('''INSERT INTO invoices (customer_name, customer_email, total_amount, invoice_date, status)
                        VALUES (?, ?, ?, ?, ?)''', 
                     (customer_name, customer_email, total, sale_date, invoice_status))
            invoice_id = c.lastrowid
            
            # Record sale
            c.execute('''INSERT INTO sales (item_type, item_name, price, quantity, total, sale_date, employee, invoice_id)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (item_type, item_name, price, quantity, total, sale_date, employee, invoice_id))
            
            # Update inventory
            c.execute('UPDATE inventory SET quantity = quantity - ?, last_updated = ?, updated_by = ? WHERE item_name = ? AND item_type = ?',
                     (quantity, sale_date, employee, item_name, item_type))
            
            # Create AR record for credit sales
            if payment_status == 'Credit':
                due_date = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
                c.execute('''INSERT INTO accounts_receivable (invoice_id, customer_name, amount_due, due_date, status, recorded_by)
                            VALUES (?, ?, ?, ?, ?, ?)''',
                         (invoice_id, customer_name, total, due_date, 'Pending', employee))
            
            # Record journal entries
            # 1. Debit Accounts Receivable (or Cash for cash sales), Credit Revenue
            account1 = 'Cash' if payment_status == 'Cash' else 'Accounts Receivable'
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (sale_date, account1, total, 0.0, f"Sale of {quantity} x {item_name} to {customer_name}", invoice_id, 'Sale', employee))
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (sale_date, 'Revenue', 0.0, total, f"Sale of {quantity} x {item_name} to {customer_name}", invoice_id, 'Sale', employee))
            
            # 2. Debit Cost of Goods Sold, Credit Inventory (for drinks only)
            if item_type == 'Drink':
                c.execute('SELECT unit_price FROM inventory WHERE item_name = ? AND item_type = ?', (item_name, item_type))
                unit_cost = c.fetchone()[0]
                cost = unit_cost * quantity
                c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                         (sale_date, 'Cost of Goods Sold', cost, 0.0, f"Cost of {quantity} x {item_name} sold", invoice_id, 'Sale', employee))
                c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                         (sale_date, 'Inventory', 0.0, cost, f"Cost of {quantity} x {item_name} sold", invoice_id, 'Sale', employee))
            
            conn.commit()
            return invoice_id, None
    except sqlite3.IntegrityError as e:
        st.error(f"Database integrity error during sale recording: {e}")
        return None, "Duplicate invoice ID or other integrity issue."
    except sqlite3.OperationalError as e:
        st.error(f"Database error during sale recording: {e}")
        return None, "Database operation failed."

def update_sale(sale_id, item_type, item_name, price, quantity):
    if quantity <= 0:
        return False, "Quantity must be positive."
    
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            conn.execute('PRAGMA foreign_keys = ON')
            c = conn.cursor()
            
            # Get original sale details
            c.execute('SELECT item_type, item_name, quantity, invoice_id, total FROM sales WHERE id = ?', (sale_id,))
            original_sale = c.fetchone()
            if not original_sale:
                return False, "Sale not found."
            
            original_quantity = original_sale[2]
            original_item_name = original_sale[1]
            original_item_type = original_sale[0]
            original_total = original_sale[4]
            invoice_id = original_sale[3]
            
            # Check inventory
            c.execute('SELECT quantity, unit_price FROM inventory WHERE item_name = ? AND item_type = ?', (item_name, item_type))
            inventory = c.fetchone()
            if not inventory or inventory[0] < quantity:
                return False, "Insufficient inventory."
            
            # Revert original inventory
            c.execute('UPDATE inventory SET quantity = quantity + ?, last_updated = ?, updated_by = ? WHERE item_name = ? AND item_type = ?',
                     (original_quantity, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), st.session_state.pos_user, original_item_name, original_item_type))
            
            # Update sale
            total = price * quantity
            c.execute('''UPDATE sales SET item_type = ?, item_name = ?, price = ?, quantity = ?, total = ?
                        WHERE id = ?''', (item_type, item_name, price, quantity, total, sale_id))
            
            # Update inventory
            c.execute('UPDATE inventory SET quantity = quantity - ?, last_updated = ?, updated_by = ? WHERE item_name = ? AND item_type = ?',
                     (quantity, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), st.session_state.pos_user, item_name, item_type))
            
            # Update invoice and AR
            c.execute('UPDATE invoices SET total_amount = ? WHERE id = ?', (total, invoice_id))
            c.execute('UPDATE accounts_receivable SET amount_due = ? WHERE invoice_id = ?', (total, invoice_id))
            
            # Reverse original journal entries
            sale_date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (sale_date, 'Accounts Receivable', 0.0, original_total, f"Reversal of sale {sale_id}", sale_id, 'Sale Reversal', st.session_state.pos_user))
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (sale_date, 'Revenue', original_total, 0.0, f"Reversal of sale {sale_id}", sale_id, 'Sale Reversal', st.session_state.pos_user))
            if original_item_type == 'Drink':
                c.execute('SELECT unit_price FROM inventory WHERE item_name = ? AND item_type = ?', (original_item_name, original_item_type))
                unit_cost = c.fetchone()[0]
                cost = unit_cost * original_quantity
                c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                         (sale_date, 'Cost of Goods Sold', 0.0, cost, f"Reversal of COGS for sale {sale_id}", sale_id, 'Sale Reversal', st.session_state.pos_user))
                c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                         (sale_date, 'Inventory', cost, 0.0, f"Reversal of COGS for sale {sale_id}", sale_id, 'Sale Reversal', st.session_state.pos_user))
            
            # Record new journal entries
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (sale_date, 'Accounts Receivable', total, 0.0, f"Updated sale of {quantity} x {item_name}", sale_id, 'Sale', st.session_state.pos_user))
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (sale_date, 'Revenue', 0.0, total, f"Updated sale of {quantity} x {item_name}", sale_id, 'Sale', st.session_state.pos_user))
            if item_type == 'Drink':
                unit_cost = inventory[1]
                cost = unit_cost * quantity
                c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                         (sale_date, 'Cost of Goods Sold', cost, 0.0, f"Cost of {quantity} x {item_name} sold", sale_id, 'Sale', st.session_state.pos_user))
                c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                         (sale_date, 'Inventory', 0.0, cost, f"Cost of {quantity} x {item_name} sold", sale_id, 'Sale', st.session_state.pos_user))
            
            conn.commit()
            return True, None
    except sqlite3.OperationalError as e:
        st.error(f"Database error during sale update: {e}")
        return False, "Database operation failed."

def update_item_price(item_type, item_name, new_price):
    if new_price < 0:
        return False, "Price must be non-negative."
    
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            c = conn.cursor()
            table = 'drinks' if item_type == 'Drink' else 'rooms'
            c.execute(f'UPDATE {table} SET price = ? WHERE name = ?', (new_price, item_name))
            c.execute('UPDATE inventory SET unit_price = ?, last_updated = ?, updated_by = ? WHERE item_name = ? AND item_type = ?',
                     (new_price, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), st.session_state.settings_user, item_name, item_type))
            conn.commit()
            return True, None
    except sqlite3.OperationalError as e:
        st.error(f"Database error during price update: {e}")
        return False, "Database operation failed."

def add_new_item(item_type, item_name, price):
    if not item_name.strip() or price < 0:
        return False, "Valid item name and non-negative price are required."
    
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            c = conn.cursor()
            table = 'drinks' if item_type == 'Drink' else 'rooms'
            try:
                c.execute(f'INSERT INTO {table} (name, price) VALUES (?, ?)', (item_name, price))
                c.execute('INSERT INTO inventory (item_name, item_type, quantity, unit_price, last_updated, updated_by) VALUES (?, ?, ?, ?, ?, ?)',
                         (item_name, item_type, 0, price, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), st.session_state.settings_user))
                conn.commit()
                return True, None
            except sqlite3.IntegrityError:
                return False, "Item name already exists."
    except sqlite3.OperationalError as e:
        st.error(f"Database error during item addition: {e}")
        return False, "Database operation failed."

def generate_pdf_invoice(invoice_id, customer_name, customer_email, items, total_amount, invoice_date, amount_due):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    elements = []
    styles = getSampleStyleSheet()
    
    elements.append(Paragraph("Cleris Bar & Lodge", styles['Title']))
    elements.append(Paragraph("123 City of Jos, Anguldi, Nigeria", styles['Normal']))
    elements.append(Paragraph("Invoice", styles['Heading2']))
    elements.append(Paragraph(f"Invoice #{invoice_id} | Date: {invoice_date}", styles['Normal']))
    elements.append(Paragraph(f"Customer: {customer_name} | Email: {customer_email}", styles['Normal']))
    elements.append(Spacer(1, 12))
    
    data = [['Item', 'Quantity', 'Price', 'Total']]
    for item in items:
        data.append([item['item_name'], item['quantity'], f"₦{item['price']:.2f}", f"₦{item['total']:.2f}"])
    data.append(['', '', 'Total Amount', f"₦{total_amount:.2f}"])
    data.append(['', '', 'Amount Due', f"₦{amount_due:.2f}"])
    
    table = Table(data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
    ]))
    elements.append(table)
    
    elements.append(Spacer(1, 24))
    elements.append(Paragraph("Thank you for your business!", styles['Normal']))
    elements.append(Paragraph("Contact: +234 8023456789 | Email: info@clerisbarlodge.com", styles['Normal']))
    
    doc.build(elements)
    buffer.seek(0)
    return buffer

def record_ap_bill(vendor_name, bill_amount, bill_date, due_date, recorded_by):
    if not vendor_name.strip() or bill_amount <= 0:
        return False, "Vendor name and valid bill amount are required."
    
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            c = conn.cursor()
            c.execute('''INSERT INTO accounts_payable (vendor_name, bill_amount, amount_due, bill_date, due_date, status, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?)''',
                     (vendor_name, bill_amount, bill_amount, bill_date, due_date, 'Pending', recorded_by))
            bill_id = c.lastrowid
            
            # Journal entries: Debit Expense, Credit Accounts Payable
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (bill_date, 'Expense', bill_amount, 0.0, f"Bill from {vendor_name}", bill_id, 'AP Bill', recorded_by))
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (bill_date, 'Accounts Payable', 0.0, bill_amount, f"Bill from {vendor_name}", bill_id, 'AP Bill', recorded_by))
            
            conn.commit()
            return True, None
    except sqlite3.OperationalError as e:
        st.error(f"Database error during bill recording: {e}")
        return False, "Database operation failed."

def record_ap_payment(bill_id, payment_amount, payment_date, recorded_by):
    if payment_amount <= 0:
        return False, "Payment amount must be positive."
    
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            c = conn.cursor()
            c.execute('SELECT bill_amount, amount_due, status FROM accounts_payable WHERE id = ?', (bill_id,))
            bill = c.fetchone()
            if not bill:
                return False, "Invalid bill ID."
            if bill[2] == 'Paid':
                return False, "Bill already paid."
            if payment_amount > bill[1]:
                return False, "Payment amount exceeds bill amount."
            
            new_amount_due = bill[1] - payment_amount
            status = 'Paid' if new_amount_due == 0 else 'Partial'
            c.execute('UPDATE accounts_payable SET amount_due = ?, payment_amount = ?, payment_date = ?, status = ?, recorded_by = ? WHERE id = ?',
                     (new_amount_due, payment_amount, payment_date, status, recorded_by, bill_id))
            
            # Journal entries: Debit Accounts Payable, Credit Cash
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (payment_date, 'Accounts Payable', payment_amount, 0.0, f"Payment for bill {bill_id}", bill_id, 'AP Payment', recorded_by))
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (payment_date, 'Cash', 0.0, payment_amount, f"Payment for bill {bill_id}", bill_id, 'AP Payment', recorded_by))
            
            conn.commit()
            return True, None
    except sqlite3.OperationalError as e:
        st.error(f"Database error during payment recording: {e}")
        return False, "Database operation failed."

def record_ar_payment(invoice_id, payment_amount, payment_date, recorded_by):
    if payment_amount <= 0:
        return False, "Payment amount must be positive."
    
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            conn.execute('PRAGMA foreign_keys = ON')
            c = conn.cursor()
            c.execute('SELECT amount_due, status FROM accounts_receivable WHERE invoice_id = ?', (invoice_id,))
            ar = c.fetchone()
            if not ar:
                return False, "Invalid invoice ID."
            if ar[1] == 'Paid':
                return False, "Invoice already paid."
            if payment_amount > ar[0]:
                return False, "Payment amount exceeds amount due."
            
            new_amount_due = ar[0] - payment_amount
            status = 'Paid' if new_amount_due == 0 else 'Partial'
            c.execute('UPDATE accounts_receivable SET amount_due = ?, payment_amount = ?, payment_date = ?, status = ?, recorded_by = ? WHERE invoice_id = ?',
                     (new_amount_due, payment_amount, payment_date, status, recorded_by, invoice_id))
            c.execute('UPDATE invoices SET status = ? WHERE id = ?', (status, invoice_id))
            
            # Journal entries: Debit Cash, Credit Accounts Receivable
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (payment_date, 'Cash', payment_amount, 0.0, f"Payment for invoice {invoice_id}", invoice_id, 'AR Payment', recorded_by))
            c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (payment_date, 'Accounts Receivable', 0.0, payment_amount, f"Payment for invoice {invoice_id}", invoice_id, 'AR Payment', recorded_by))
            
            conn.commit()
            return True, None
    except sqlite3.OperationalError as e:
        st.error(f"Database error during AR payment recording: {e}")
        return False, "Database operation failed."

def update_inventory(item_name, item_type, quantity, unit_price, updated_by):
    if not item_name.strip() or quantity < 0 or unit_price < 0:
        return False, "Valid item name, quantity, and price are required."
    
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            c = conn.cursor()
            last_updated = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            c.execute('SELECT quantity, unit_price FROM inventory WHERE item_name = ? AND item_type = ?', (item_name, item_type))
            existing = c.fetchone()
            
            if existing:
                old_quantity, old_unit_price = existing
                quantity_change = quantity - old_quantity
                if quantity_change != 0:
                    cost = quantity_change * old_unit_price
                    account = 'Inventory' if quantity_change > 0 else 'Cost of Goods Sold'
                    debit = cost if quantity_change > 0 else 0.0
                    credit = 0.0 if quantity_change > 0 else -cost
                    c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                             (last_updated, account, debit, credit, f"Inventory adjustment for {item_name}", None, 'Inventory Adjustment', updated_by))
                    c.execute('''INSERT INTO general_journal (transaction_date, account, debit, credit, description, reference_id, reference_type, recorded_by)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                             (last_updated, 'Cash' if quantity_change > 0 else 'Inventory', credit, debit, f"Inventory adjustment for {item_name}", None, 'Inventory Adjustment', updated_by))
            
            c.execute('''INSERT OR REPLACE INTO inventory (item_name, item_type, quantity, unit_price, last_updated, updated_by)
                        VALUES (?, ?, ?, ?, ?, ?)''',
                     (item_name, item_type, quantity, unit_price, last_updated, updated_by))
            conn.commit()
            return True, None
    except sqlite3.OperationalError as e:
        st.error(f"Database error during inventory update: {e}")
        return False, "Database operation failed."

def get_sales_data(start_date=None, end_date=None, item_type=None):
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            query = 'SELECT * FROM sales'
            params = []
            conditions = []
            
            if item_type:
                conditions.append('item_type = ?')
                params.append(item_type)
            if start_date and end_date:
                conditions.append('sale_date BETWEEN ? AND ?')
                params.extend([start_date, end_date])
            
            if conditions:
                query += ' WHERE ' + ' AND '.join(conditions)
            
            df = pd.read_sql_query(query, conn, params=params)
            return df
    except sqlite3.OperationalError as e:
        st.error(f"Database error while fetching sales data: {e}")
        return pd.DataFrame()

def generate_financial_statement(statement_type, start_date, end_date):
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            # Fetch from general journal instead of sales/ap directly
            journal_df = pd.read_sql_query('SELECT * FROM general_journal WHERE transaction_date BETWEEN ? AND ?', 
                                          conn, params=(start_date, end_date))
            inventory_df = pd.read_sql_query('SELECT * FROM inventory', conn)
            ar_df = pd.read_sql_query('SELECT * FROM accounts_receivable WHERE status != ?', conn, params=('Paid',))
            ap_pending_df = pd.read_sql_query('SELECT * FROM accounts_payable WHERE status != ?', conn, params=('Paid',))
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        elements = []
        styles = getSampleStyleSheet()
        
        if statement_type == "Income Statement":
            elements.append(Paragraph("Cleris Bar & Lodge - Income Statement", styles['Title']))
            elements.append(Paragraph(f"Period: {start_date} to {end_date}", styles['Normal']))
            elements.append(Spacer(1, 12))
            
            revenue = journal_df[journal_df['account'] == 'Revenue']['credit'].sum()
            cogs = journal_df[journal_df['account'] == 'Cost of Goods Sold']['debit'].sum()
            expenses = journal_df[journal_df['account'] == 'Expense']['debit'].sum()
            net_income = revenue - (cogs + expenses)
            
            data = [
                ['Description', 'Amount'],
                ['Revenue', f"₦{revenue:.2f}"],
                ['Cost of Goods Sold', f"₦{cogs:.2f}"],
                ['Expenses', f"₦{expenses:.2f}"],
                ['Net Income', f"₦{net_income:.2f}"]
            ]
            table = Table(data)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ]))
            elements.append(table)
        
        elif statement_type == "Balance Sheet":
            elements.append(Paragraph("Cleris Bar & Lodge - Balance Sheet", styles['Title']))
            elements.append(Paragraph(f"As of: {end_date}", styles['Normal']))
            elements.append(Spacer(1, 12))
            
            cash = journal_df[journal_df['account'] == 'Cash']['debit'].sum() - journal_df[journal_df['account'] == 'Cash']['credit'].sum()
            assets = (inventory_df['quantity'] * inventory_df['unit_price']).sum() + ar_df['amount_due'].sum() + cash
            liabilities = ap_pending_df['amount_due'].sum()
            equity = assets - liabilities
            
            data = [
                ['Description', 'Amount'],
                ['Cash', f"₦{cash:.2f}"],
                ['Inventory', f"₦{(inventory_df['quantity'] * inventory_df['unit_price']).sum():.2f}"],
                ['Accounts Receivable', f"₦{ar_df['amount_due'].sum():.2f}"],
                ['Total Assets', f"₦{assets:.2f}"],
                ['Liabilities', f"₦{liabilities:.2f}"],
                ['Equity', f"₦{equity:.2f}"]
            ]
            table = Table(data)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ]))
            elements.append(table)
        
        elif statement_type == "Sales Report":
            sales_df = pd.read_sql_query('SELECT * FROM sales WHERE sale_date BETWEEN ? AND ?', 
                                        conn, params=(start_date, end_date))
            elements.append(Paragraph("Cleris Bar & Lodge - Sales Report", styles['Title']))
            elements.append(Paragraph(f"Period: {start_date} to {end_date}", styles['Normal']))
            elements.append(Spacer(1, 12))
            
            data = [['ID', 'Item Type', 'Item Name', 'Price', 'Quantity', 'Total', 'Sale Date', 'Employee']]
            for _, row in sales_df.iterrows():
                data.append([row['id'], row['item_type'], row['item_name'], f"₦{row['price']:.2f}", 
                            row['quantity'], f"₦{row['total']:.2f}", row['sale_date'], row['employee']])
            table = Table(data)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ]))
            elements.append(table)
        
        elements.append(Spacer(1, 24))
        elements.append(Paragraph("Cleris Bar & Lodge | 123 City of Jos, Anguldi, Nigeria", styles['Normal']))
        doc.build(elements)
        buffer.seek(0)
        return buffer
    except sqlite3.OperationalError as e:
        st.error(f"Database error during financial statement generation: {e}")
        return None

def generate_ap_report(report_type, start_date, end_date):
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            ap_df = pd.read_sql_query('SELECT * FROM accounts_payable WHERE bill_date BETWEEN ? AND ?', 
                                     conn, params=(start_date, end_date))
        
        if 'amount_due' not in ap_df.columns:
            st.warning("The 'amount_due' column is missing in the accounts_payable table. Using 'bill_amount' as a fallback.")
            ap_df['amount_due'] = ap_df['bill_amount']
        
        ap_df['amount_due'] = ap_df['amount_due'].fillna(ap_df['bill_amount'])

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        elements = []
        styles = getSampleStyleSheet()
        
        elements.append(Paragraph(f"Accounts Payable {report_type}", styles['Title']))
        elements.append(Paragraph(f"Period: {start_date} to {end_date}", styles['Normal']))
        elements.append(Spacer(1, 12))
        
        if report_type == "AP Aging":
            ap_df['days_overdue'] = (pd.to_datetime('now') - pd.to_datetime(ap_df['due_date'])).dt.days
            data = [['ID', 'Vendor Name', 'Bill Amount', 'Amount Due', 'Bill Date', 'Due Date', 'Days Overdue', 'Status']]
            for _, row in ap_df.iterrows():
                data.append([
                    row['id'], row['vendor_name'], f"₦{row['bill_amount']:.2f}", f"₦{row['amount_due']:.2f}", 
                    row['bill_date'], row['due_date'], row['days_overdue'], row['status']
                ])
        else:  # Vendor Ledger
            vendor_summary = ap_df.groupby('vendor_name').agg({'bill_amount': 'sum', 'amount_due': 'sum'}).reset_index()
            data = [['Vendor Name', 'Total Bill Amount', 'Total Amount Due']]
            for _, row in vendor_summary.iterrows():
                data.append([row['vendor_name'], f"₦{row['bill_amount']:.2f}", f"₦{row['amount_due']:.2f}"])
        
        table = Table(data)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ]))
        elements.append(table)
        
        elements.append(Spacer(1, 24))
        elements.append(Paragraph("Cleris Bar & Lodge | 123 City of Jos, Anguldi, Nigeria", styles['Normal']))
        doc.build(elements)
        buffer.seek(0)
        return buffer, ap_df if report_type == "AP Aging" else vendor_summary
    except sqlite3.OperationalError as e:
        st.error(f"Database error during AP report generation: {e}")
        return None, pd.DataFrame()

def generate_ar_report(report_type, start_date, end_date):
    try:
        with sqlite3.connect('Business.db', timeout=10) as conn:
            ar_df = pd.read_sql_query('SELECT * FROM accounts_receivable WHERE due_date BETWEEN ? AND ?', 
                                     conn, params=(start_date, end_date))
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        elements = []
        styles = getSampleStyleSheet()
        
        elements.append(Paragraph(f"Accounts Receivable {report_type}", styles['Title']))
        elements.append(Paragraph(f"Period: {start_date} to {end_date}", styles['Normal']))
        elements.append(Spacer(1, 12))
        
        if report_type == "AR Aging":
            ar_df['days_overdue'] = (pd.to_datetime('now') - pd.to_datetime(ar_df['due_date'])).dt.days
            data = [['Invoice ID', 'Customer Name', 'Amount Due', 'Due Date', 'Days Overdue', 'Status']]
            for _, row in ar_df.iterrows():
                data.append([row['invoice_id'], row['customer_name'], f"₦{row['amount_due']:.2f}", 
                            row['due_date'], row['days_overdue'], row['status']])
        else:  # Customer Ledger
            customer_summary = ar_df.groupby('customer_name')['amount_due'].sum().reset_index()
            data = [['Customer Name', 'Total Amount Due']]
            for _, row in customer_summary.iterrows():
                data.append([row['customer_name'], f"₦{row['amount_due']:.2f}"])
        
        table = Table(data)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ]))
        elements.append(table)
        
        elements.append(Spacer(1, 24))
        elements.append(Paragraph("Cleris Bar & Lodge | 123 City of Jos, Anguldi, Nigeria", styles['Normal']))
        doc.build(elements)
        buffer.seek(0)
        return buffer, ar_df if report_type == "AR Aging" else customer_summary
    except sqlite3.OperationalError as e:
        st.error(f"Database error during AR report generation: {e}")
        return None, pd.DataFrame()

def display_pdf(buffer):
    base64_pdf = base64.b64encode(buffer.getvalue()).decode('utf-8')
    return f'<embed src="data:application/pdf;base64,{base64_pdf}" width="100%" height="600px" type="application/pdf">'

# Initialize database
init_db()

# Custom CSS
st.markdown("""
<style>
body {
    background-color: #f0f2f6;
}
.stApp {
    max-width: 1200px;
    margin: 0 auto;
}
.sidebar .sidebar-content {
    background-color: #2c3e50;
    color: #ffffff;
}
.stButton>button {
    background-color: #e74c3c;
    color: #ffffff;
    border-radius: 8px;
    padding: 10px 20px;
    font-weight: bold;
}
.stButton>button:hover {
    background-color: #c0392b;
}
.card {
    background-color: #ffffff;
    padding: 20px;
    border-radius: 10px;
    box-shadow: 0 4px 8px rgba(0,0,0,0.1);
    margin-bottom: 20px;
    color: #333333;
}
.header {
    text-align: center;
    background: linear-gradient(to right, #e74c3c, #c0392b);
    color: #ffffff !important;
    padding: 30px;
    border-radius: 10px;
    margin-bottom: 20px;
}
.header h1 {
    color: #ffffff !important;
}
.footer {
    background-color: #2c3e50;
    color: #ffffff;
    text-align: center;
    padding: 20px;
    border-radius: 10px;
    margin-top: 20px;
}
.footer p {
    color: #ffffff !important;
    margin: 5px 0;
}
h1, h2, h3 {
    color: #333333;
}
p, li {
    color: #555555;
}
.sidebar .sidebar-content h2, .sidebar .sidebar-content label {
    color: #ffffff;
}
.icon {
    margin-right: 10px;
}
</style>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.6.0/css/all.min.css" integrity="sha512-Kc323vGBEqzTmouAECnVceyQqyqdsSiqLQISBL29aUW4U/M7pSPA/gEUZQqv1cwx4OnYxTxve5UMg5GT6L4JJg==" crossorigin="anonymous" referrerpolicy="no-referrer" />
""", unsafe_allow_html=True)

# Sidebar Navigation
st.sidebar.markdown("<div style='text-align: center; padding: 20px;'><h2>Cleris Bar & Lodge</h2></div>", unsafe_allow_html=True)
menu = st.sidebar.radio("Navigation", 
                       ["Home 🏠", "Services 🛎️", "Point of Sale 💰", "Accounts Payable 📒", 
                        "Accounts Receivable 📑", "Inventory 📦", "Financial Reports 📊", "Settings ⚙️", "History 📜"],
                       index=0)

# Session State Initialization
if 'pos_logged_in' not in st.session_state:
    st.session_state.pos_logged_in = False
    st.session_state.pos_user = None
if 'report_logged_in' not in st.session_state:
    st.session_state.report_logged_in = False
    st.session_state.report_user = None
if 'settings_logged_in' not in st.session_state:
    st.session_state.settings_logged_in = False
    st.session_state.settings_user = None
if 'ap_logged_in' not in st.session_state:
    st.session_state.ap_logged_in = False
    st.session_state.ap_user = None
if 'ar_logged_in' not in st.session_state:
    st.session_state.ar_logged_in = False
    st.session_state.ar_user = None
if 'inventory_logged_in' not in st.session_state:
    st.session_state.inventory_logged_in = False
    st.session_state.inventory_user = None
if 'history_logged_in' not in st.session_state:
    st.session_state.history_logged_in = False
    st.session_state.history_user = None

# Home Section
if menu == "Home 🏠":
    st.markdown("<div class='header'><h1><i class='fa-solid fa-house icon'></i>Welcome to Cleris Bar & Lodge</h1></div>", unsafe_allow_html=True)
    st.markdown("""
    <div class='card'>
        <h3 style='text-align: center; color: #e74c3c;'>Experience Luxury and Comfort</h3>
        <p style='text-align: justify;'>
            Welcome to <b>Cleris Bar & Lodge</b>, your premier destination for relaxation and entertainment! Nestled in the heart of the city, we offer a unique blend of world-class hospitality, exquisite drinks, and luxurious accommodations. Whether you're here for a refreshing cocktail, a gourmet meal, or a restful stay in one of our 10 elegantly designed rooms, Cleris Bar & Lodge promises an unforgettable experience.
        </p>
        <p style='text-align: justify;'>
            Our bar boasts an extensive selection of beverages, from classic cocktails to premium whiskeys, served by our skilled mixologists. Our lodge features a variety of rooms, from cozy singles to opulent suites, each equipped with modern amenities to ensure your comfort. At Cleris, we pride ourselves on exceptional service, a vibrant atmosphere, and a commitment to making every visit memorable.
        </p>
        <div style='text-align: center;'>
            <img src='https://via.placeholder.com/600x300.png?text=Cleris+Bar+and+Lodge' style='border-radius: 10px; width: 100%;'>
        </div>
        <h3 style='text-align: center; color: #e74c3c;'>Book Your Reservation</h3>
        <p style='text-align: center; font-size: 1.2em;'>
            Ready to experience Cleris Bar & Lodge? Call us at <a href='tel:+2348023456789' style='color: #e74c3c; text-decoration: none; font-weight: bold;'>+234 8023456789</a> to book your stay or reserve a table!
        </p>
    </div>
    """, unsafe_allow_html=True)

# Services Section
elif menu == "Services 🛎️":
    st.markdown("<div class='header'><h1><i class='fa-solid fa-bell-concierge icon'></i>Our Services</h1></div>", unsafe_allow_html=True)
    st.markdown("""
    <div class='card'>
        <h3 style='color: #e74c3c;'>Bar Services</h3>
        <ul>
            <li><b>Extensive Drink Menu:</b> Enjoy a wide range of beverages including cocktails, wines, beers, spirits, and non-alcoholic drinks.</li>
            <li><b>Live Mixology:</b> Watch our expert bartenders craft personalized cocktails tailored to your taste.</li>
            <li><b>Happy Hour:</b> Daily specials from 5 PM to 7 PM with discounted drinks and appetizers.</li>
            <li><b>Private Events:</b> Host your events in our stylish bar area with customized drink packages.</li>
        </ul>
    </div>
    <div class='card'>
        <h3 style='color: #e74c3c;'>Lodge Services</h3>
        <ul>
            <li><b>10 Luxurious Rooms:</b> Choose from Single Rooms, Double Rooms, Suites, Deluxe Suites, and more, all equipped with Wi-Fi, air conditioning, and premium bedding.</li>
            <li><b>24/7 Room Service:</b> Enjoy meals and drinks delivered to your room at any time.</li>
            <li><b>Housekeeping:</b> Daily cleaning and laundry services to ensure a comfortable stay.</li>
            <li><b>Concierge Services:</b> Assistance with bookings, tours, and local recommendations.</li>
        </ul>
    </div>
    """, unsafe_allow_html=True)

# Point of Sale Section
elif menu == "Point of Sale 💰":
    st.markdown("<div class='header'><h1><i class='fa-solid fa-cash-register icon'></i>Point of Sale</h1></div>", unsafe_allow_html=True)
    
    if not st.session_state.pos_logged_in:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader("Employee Login")
        pos_username = st.text_input("Username", key="pos_username_input")
        pos_password = st.text_input("Password", type="password", key="pos_password_input")
        if st.button("Login", key="pos_login"):
            logged_in_user = verify_login(pos_username, pos_password)
            if logged_in_user:
                st.session_state.pos_logged_in = True
                st.session_state.pos_user = logged_in_user
                st.success("Logged in successfully!")
                st.rerun()
            else:
                st.error("Invalid username or password.")
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader(f"Welcome, {st.session_state.pos_user}")
        
        customer_name = st.text_input("Customer Name", key="pos_customer_name")
        customer_email = st.text_input("Customer Email", key="pos_customer_email")
        payment_status = st.selectbox("Payment Type", ["Credit", "Cash"], key="pos_payment_type")
        item_type = st.selectbox("Item Type", ["Drink", "Room"], key="pos_item_type")
        items = get_items(item_type)
        item_names = [item[0] for item in items]
        item_dict = {item[0]: item[1] for item in items}
        
        selected_item = st.selectbox(f"Select {item_type}", item_names, key="pos_item")
        price = item_dict.get(selected_item, 0.0)
        st.write(f"Price: ₦{price:.2f}")
        quantity = st.number_input("Quantity", min_value=1, value=1, key="pos_quantity")
        total = price * quantity
        st.write(f"Total: ₦{total:.2f}")
        
        if st.button("Record Sale", key="pos_record"):
            invoice_id, error = record_sale(item_type, selected_item, price, quantity, st.session_state.pos_user, customer_name, customer_email, payment_status)
            if invoice_id:
                st.success(f"Sale recorded: {quantity} x {selected_item} for ₦{total:.2f} (Invoice #{invoice_id})")
                
                try:
                    with sqlite3.connect('Business.db', timeout=10) as conn:
                        sales_df = pd.read_sql_query('SELECT * FROM sales WHERE invoice_id = ?', conn, params=(invoice_id,))
                        invoice_df = pd.read_sql_query('SELECT * FROM invoices WHERE id = ?', conn, params=(invoice_id,))
                        ar_df = pd.read_sql_query('SELECT amount_due FROM accounts_receivable WHERE invoice_id = ?', conn, params=(invoice_id,))
                    
                    amount_due = ar_df.iloc[0]['amount_due'] if not ar_df.empty else (0.0 if payment_status == 'Cash' else total)
                    pdf_buffer = generate_pdf_invoice(
                        invoice_id, customer_name, customer_email, 
                        sales_df.to_dict('records'), total, invoice_df.iloc[0]['invoice_date'], amount_due
                    )
                    st.markdown("### Invoice Preview")
                    st.markdown(display_pdf(pdf_buffer), unsafe_allow_html=True)
                    st.download_button("Download Invoice", pdf_buffer, f"invoice_{invoice_id}.pdf", "application/pdf")
                except sqlite3.OperationalError as e:
                    st.error(f"Database error while generating invoice: {e}")
            else:
                st.error(error)
        
        if st.button("Logout", key="pos_logout"):
            st.session_state.pos_logged_in = False
            st.session_state.pos_user = None
            st.success("Logged out successfully!")
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

# Accounts Payable Section
elif menu == "Accounts Payable 📒":
    st.markdown("<div class='header'><h1><i class='fa-solid fa-book icon'></i>Accounts Payable</h1></div>", unsafe_allow_html=True)
    
    if not st.session_state.ap_logged_in:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader("Manager Login")
        ap_username = st.text_input("Username", key="ap_username_input")
        ap_password = st.text_input("Password", type="password", key="ap_password_input")
        if st.button("Login", key="ap_login"):
            logged_in_user = verify_login(ap_username, ap_password, required_role='manager')
            if logged_in_user:
                st.session_state.ap_logged_in = True
                st.session_state.ap_user = logged_in_user
                st.success("Logged in successfully!")
                st.rerun()
            else:
                st.error("Invalid username or password, or insufficient permissions.")
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader(f"Welcome, {st.session_state.ap_user}")
        
        tab1, tab2, tab3 = st.tabs(["Record Bill", "Record Payment", "AP Reports"])
        
        with tab1:
            st.subheader("Record Vendor Bill")
            vendor_name = st.text_input("Vendor Name", key="ap_vendor_name")
            bill_amount = st.number_input("Bill Amount (₦)", min_value=0.0, step=0.5, key="ap_bill_amount")
            bill_date = st.date_input("Bill Date", key="ap_bill_date")
            due_date = st.date_input("Due Date", key="ap_due_date")
            if st.button("Record Bill", key="ap_record_bill"):
                success, error = record_ap_bill(vendor_name, bill_amount, bill_date.strftime('%Y-%m-%d'), 
                                               due_date.strftime('%Y-%m-%d'), st.session_state.ap_user)
                if success:
                    st.success("Bill recorded successfully!")
                else:
                    st.error(error)
        
        with tab2:
            st.subheader("Record Payment")
            try:
                with sqlite3.connect('Business.db', timeout=10) as conn:
                    ap_df = pd.read_sql_query('SELECT * FROM accounts_payable WHERE status != ?', conn, params=('Paid',))
                if not ap_df.empty:
                    bill_id = st.selectbox("Select Bill ID", ap_df['id'].tolist(), key="ap_bill_id")
                    selected_bill = ap_df[ap_df['id'] == bill_id].iloc[0]
                    st.write(f"Vendor: {selected_bill['vendor_name']} | Bill Amount: ₦{selected_bill['bill_amount']:.2f} | Amount Due: ₦{selected_bill['amount_due']:.2f}")
                    payment_amount = st.number_input("Payment Amount (₦)", min_value=0.0, step=0.5, value=float(selected_bill['amount_due']), key="ap_payment_amount")
                    payment_date = st.date_input("Payment Date", key="ap_payment_date")
                    if st.button("Record Payment", key="ap_record_payment"):
                        success, error = record_ap_payment(bill_id, payment_amount, payment_date.strftime('%Y-%m-%d'), st.session_state.ap_user)
                        if success:
                            st.success("Payment recorded successfully!")
                        else:
                            st.error(error)
                else:
                    st.warning("No pending or partially paid bills.")
            except sqlite3.OperationalError as e:
                st.error(f"Database error while fetching pending bills: {e}")
        
        with tab3:
            st.subheader("AP Reports")
            report_type = st.selectbox("Report Type", ["AP Aging", "Vendor Ledger"], key="ap_report_type")
            start_date = st.date_input("Start Date", key="ap_start_date")
            end_date = st.date_input("End Date", key="ap_end_date")
            if st.button("Generate Report", key="ap_generate_report"):
                pdf_buffer, df = generate_ap_report(report_type, start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d'))
                if pdf_buffer and not df.empty:
                    if report_type == "AP Aging":
                        st.dataframe(df[['id', 'vendor_name', 'bill_amount', 'amount_due', 'bill_date', 'due_date', 'days_overdue', 'status']])
                    else:
                        st.dataframe(df)
                    st.markdown("### Report Preview")
                    st.markdown(display_pdf(pdf_buffer), unsafe_allow_html=True)
                    st.download_button(f"Download {report_type}", pdf_buffer, f"ap_{report_type.lower().replace(' ', '_')}.pdf", "application/pdf")
                else:
                    st.warning("No data found for the selected period.")
        
        if st.button("Logout", key="ap_logout"):
            st.session_state.ap_logged_in = False
            st.session_state.ap_user = None
            st.success("Logged out successfully!")
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

# Accounts Receivable Section
elif menu == "Accounts Receivable 📑":
    st.markdown("<div class='header'><h1><i class='fa-solid fa-file-invoice icon'></i>Accounts Receivable</h1></div>", unsafe_allow_html=True)
    
    if not st.session_state.ar_logged_in:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader("Manager Login")
        ar_username = st.text_input("Username", key="ar_username_input")
        ar_password = st.text_input("Password", type="password", key="ar_password_input")
        if st.button("Login", key="ar_login"):
            logged_in_user = verify_login(ar_username, ar_password, required_role='manager')
            if logged_in_user:
                st.session_state.ar_logged_in = True
                st.session_state.ar_user = logged_in_user
                st.success("Logged in successfully!")
                st.rerun()
            else:
                st.error("Invalid username or password, or insufficient permissions.")
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader(f"Welcome, {st.session_state.ar_user}")
        
        tab1, tab2 = st.tabs(["Record Payment", "AR Reports"])
        
        with tab1:
            st.subheader("Record Payment")
            try:
                with sqlite3.connect('Business.db', timeout=10) as conn:
                    ar_df = pd.read_sql_query('SELECT * FROM accounts_receivable WHERE status != ?', conn, params=('Paid',))
                if not ar_df.empty:
                    invoice_id = st.selectbox("Select Invoice ID", ar_df['invoice_id'].tolist(), key="ar_invoice_id")
                    selected_ar = ar_df[ar_df['invoice_id'] == invoice_id].iloc[0]
                    st.write(f"Customer: {selected_ar['customer_name']} | Amount Due: ₦{selected_ar['amount_due']:.2f}")
                    payment_amount = st.number_input("Payment Amount (₦)", min_value=0.0, step=0.5, value=float(selected_ar['amount_due']), key="ar_payment_amount")
                    payment_date = st.date_input("Payment Date", key="ar_payment_date")
                    if st.button("Record Payment", key="ar_record_payment"):
                        success, error = record_ar_payment(invoice_id, payment_amount, payment_date.strftime('%Y-%m-%d'), st.session_state.ar_user)
                        if success:
                            st.success("Payment recorded successfully!")
                        else:
                            st.error(error)
                else:
                    st.warning("No pending or partially paid receivables.")
            except sqlite3.OperationalError as e:
                st.error(f"Database error while fetching receivables: {e}")
        
        with tab2:
            st.subheader("AR Reports")
            report_type = st.selectbox("Report Type", ["AR Aging", "Customer Ledger"], key="ar_report_type")
            start_date = st.date_input("Start Date", key="ar_start_date")
            end_date = st.date_input("End Date", key="ar_end_date")
            if st.button("Generate Report", key="ar_generate_report"):
                pdf_buffer, df = generate_ar_report(report_type, start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d'))
                if pdf_buffer and not df.empty:
                    if report_type == "AR Aging":
                        st.dataframe(df[['invoice_id', 'customer_name', 'amount_due', 'due_date', 'days_overdue', 'status']])
                    else:
                        st.dataframe(df)
                    st.markdown("### Report Preview")
                    st.markdown(display_pdf(pdf_buffer), unsafe_allow_html=True)
                    st.download_button(f"Download {report_type}", pdf_buffer, f"ar_{report_type.lower().replace(' ', '_')}.pdf", "application/pdf")
                else:
                    st.warning("No data found for the selected period.")
        
        if st.button("Logout", key="ar_logout"):
            st.session_state.ar_logged_in = False
            st.session_state.ar_user = None
            st.success("Logged out successfully!")
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

# Inventory Section
elif menu == "Inventory 📦":
    st.markdown("<div class='header'><h1><i class='fa-solid fa-boxes icon'></i>Inventory Management</h1></div>", unsafe_allow_html=True)
    
    if not st.session_state.inventory_logged_in:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader("Manager Login")
        inventory_username = st.text_input("Username", key="inventory_username_input")
        inventory_password = st.text_input("Password", type="password", key="inventory_password_input")
        if st.button("Login", key="inventory_login"):
            logged_in_user = verify_login(inventory_username, inventory_password, required_role='manager')
            if logged_in_user:
                st.session_state.inventory_logged_in = True
                st.session_state.inventory_user = logged_in_user
                st.success("Logged in successfully!")
                st.rerun()
            else:
                st.error("Invalid username or password, or insufficient permissions.")
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader(f"Welcome, {st.session_state.inventory_user}")
        
        tab1, tab2, tab3 = st.tabs(["Update Inventory", "Stock Reconciliation", "Inventory Reports"])
        
        with tab1:
            st.subheader("Update Inventory")
            item_type = st.selectbox("Item Type", ["Drink", "Room"], key="inventory_item_type")
            item_name = st.text_input("Item Name", key="inventory_item_name")
            quantity = st.number_input("Quantity", min_value=0, step=1, key="inventory_quantity")
            unit_price = st.number_input("Unit Price (₦)", min_value=0.0, step=0.5, key="inventory_unit_price")
            if st.button("Update Inventory", key="inventory_update"):
                success, error = update_inventory(item_name, item_type, quantity, unit_price, st.session_state.inventory_user)
                if success:
                    st.success("Inventory updated successfully!")
                else:
                    st.error(error)
        
        with tab2:
            st.subheader("Stock Reconciliation")
            try:
                with sqlite3.connect('Business.db', timeout=10) as conn:
                    inventory_df = pd.read_sql_query('SELECT * FROM inventory', conn)
                    sales_df = pd.read_sql_query('SELECT item_name, item_type, SUM(quantity) as sold FROM sales GROUP BY item_name, item_type', conn)
                
                merged_df = inventory_df.merge(sales_df, on=['item_name', 'item_type'], how='left')
                merged_df['sold'] = merged_df['sold'].fillna(0)
                merged_df['discrepancy'] = merged_df['quantity'] - merged_df['sold']
                st.dataframe(merged_df[['item_name', 'item_type', 'quantity', 'sold', 'discrepancy']])
                
                buffer = io.BytesIO()
                doc = SimpleDocTemplate(buffer, pagesize=letter)
                elements = [Paragraph("Inventory Reconciliation Report", getSampleStyleSheet()['Title'])]
                elements.append(Paragraph(f"As of: {datetime.now().strftime('%Y-%m-%d')}", getSampleStyleSheet()['Normal']))
                data = [['Item Name', 'Item Type', 'Quantity', 'Sold', 'Discrepancy']] + merged_df[['item_name', 'item_type', 'quantity', 'sold', 'discrepancy']].values.tolist()
                table = Table(data)
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ]))
                elements.append(table)
                doc.build(elements)
                buffer.seek(0)
                st.markdown("### Report Preview")
                st.markdown(display_pdf(buffer), unsafe_allow_html=True)
                st.download_button("Download Reconciliation Report", buffer, "inventory_reconciliation.pdf", "application/pdf")
            except sqlite3.OperationalError as e:
                st.error(f"Database error during stock reconciliation: {e}")
        
        with tab3:
            st.subheader("Inventory Reports")
            try:
                with sqlite3.connect('Business.db', timeout=10) as conn:
                    inventory_df = pd.read_sql_query('SELECT * FROM inventory', conn)
                st.dataframe(inventory_df[['item_name', 'item_type', 'quantity', 'unit_price', 'last_updated']])
                
                buffer = io.BytesIO()
                doc = SimpleDocTemplate(buffer, pagesize=letter)
                elements = [Paragraph("Inventory Status Report", getSampleStyleSheet()['Title'])]
                elements.append(Paragraph(f"As of: {datetime.now().strftime('%Y-%m-%d')}", getSampleStyleSheet()['Normal']))
                data = [['Item Name', 'Item Type', 'Quantity', 'Unit Price', 'Last Updated']] + inventory_df[['item_name', 'item_type', 'quantity', 'unit_price', 'last_updated']].values.tolist()
                table = Table(data)
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ]))
                elements.append(table)
                doc.build(elements)
                buffer.seek(0)
                st.markdown("### Report Preview")
                st.markdown(display_pdf(buffer), unsafe_allow_html=True)
                st.download_button("Download Inventory Report", buffer, "inventory_status.pdf", "application/pdf")
            except sqlite3.OperationalError as e:
                st.error(f"Database error during inventory report generation: {e}")
        
        if st.button("Logout", key="inventory_logout"):
            st.session_state.inventory_logged_in = False
            st.session_state.inventory_user = None
            st.success("Logged out successfully!")
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

# Financial Reports Section
elif menu == "Financial Reports 📊":
    st.markdown("<div class='header'><h1><i class='fa-solid fa-chart-bar icon'></i>Financial Reports</h1></div>", unsafe_allow_html=True)
    
    if not st.session_state.report_logged_in:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader("Manager Login")
        report_username = st.text_input("Username", key="report_username_input")
        report_password = st.text_input("Password", type="password", key="report_password_input")
        if st.button("Login", key="report_login"):
            logged_in_user = verify_login(report_username, report_password, required_role='manager')
            if logged_in_user:
                st.session_state.report_logged_in = True
                st.session_state.report_user = logged_in_user
                st.success("Logged in successfully!")
                st.rerun()
            else:
                st.error("Invalid username or password, or insufficient permissions.")
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader(f"Welcome, {st.session_state.report_user}")
        
        report_type = st.selectbox("Report Type", ["Income Statement", "Balance Sheet", "Sales Report"], key="report_type")
        start_date = st.date_input("Start Date", key="report_start_date")
        end_date = st.date_input("End Date", key="report_end_date")
        
        if st.button("Generate Report", key="report_generate"):
            pdf_buffer = generate_financial_statement(report_type, start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d'))
            if pdf_buffer:
                st.markdown("### Report Preview")
                st.markdown(display_pdf(pdf_buffer), unsafe_allow_html=True)
                st.download_button(f"Download {report_type}", pdf_buffer, f"{report_type.lower().replace(' ', '_')}.pdf", "application/pdf")
            else:
                st.warning("No data found for the selected period or error generating report.")
        
        if st.button("Logout", key="report_logout"):
            st.session_state.report_logged_in = False
            st.session_state.report_user = None
            st.success("Logged out successfully!")
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

# Settings Section
elif menu == "Settings ⚙️":
    st.markdown("<div class='header'><h1><i class='fa-solid fa-cog icon'></i>Settings</h1></div>", unsafe_allow_html=True)
    
    if not st.session_state.settings_logged_in:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader("Manager Login")
        settings_username = st.text_input("Username", key="settings_username_input")
        settings_password = st.text_input("Password", type="password", key="settings_password_input")
        if st.button("Login", key="settings_login"):
            logged_in_user = verify_login(settings_username, settings_password, required_role='manager')
            if logged_in_user:
                st.session_state.settings_logged_in = True
                st.session_state.settings_user = logged_in_user
                st.success("Logged in successfully!")
                st.rerun()
            else:
                st.error("Invalid username or password, or insufficient permissions.")
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader(f"Welcome, {st.session_state.settings_user}")
        
        tab1, tab2, tab3 = st.tabs(["Update Prices", "Add New Item", "Manage Users"])
        
        with tab1:
            st.subheader("Update Item Prices")
            item_type = st.selectbox("Item Type", ["Drink", "Room"], key="settings_item_type")
            items = get_items(item_type)
            item_names = [item[0] for item in items]
            selected_item = st.selectbox(f"Select {item_type}", item_names, key="settings_item")
            new_price = st.number_input("New Price (₦)", min_value=0.0, step=0.5, key="settings_new_price")
            if st.button("Update Price", key="settings_update_price"):
                success, error = update_item_price(item_type, selected_item, new_price)
                if success:
                    st.success(f"Price for {selected_item} updated to ₦{new_price:.2f}")
                else:
                    st.error(error)
        
        with tab2:
            st.subheader("Add New Item")
            new_item_type = st.selectbox("Item Type", ["Drink", "Room"], key="settings_new_item_type")
            new_item_name = st.text_input("Item Name", key="settings_new_item_name")
            new_item_price = st.number_input("Price (₦)", min_value=0.0, step=0.5, key="settings_new_item_price")
            if st.button("Add Item", key="settings_add_item"):
                success, error = add_new_item(new_item_type, new_item_name, new_item_price)
                if success:
                    st.success(f"New {new_item_type.lower()} '{new_item_name}' added with price ₦{new_item_price:.2f}")
                else:
                    st.error(error)
        
        with tab3:
            st.subheader("Manage Users")
            try:
                with sqlite3.connect('Business.db', timeout=10) as conn:
                    users_df = pd.read_sql_query('SELECT username, role FROM users', conn)
                st.dataframe(users_df)
                
                st.subheader("Add New User")
                new_username = st.text_input("New Username", key="settings_new_username")
                new_password = st.text_input("New Password", type="password", key="settings_new_password")
                new_role = st.selectbox("Role", ["manager", "employee"], key="settings_new_role")
                if st.button("Add User", key="settings_add_user"):
                    if new_username and new_password:
                        try:
                            with sqlite3.connect('Business.db', timeout=10) as conn:
                                c = conn.cursor()
                                hashed_pass = hashlib.sha256(new_password.encode()).hexdigest()
                                c.execute('INSERT INTO users (username, password, role) VALUES (?, ?, ?)', 
                                         (new_username, hashed_pass, new_role))
                                conn.commit()
                                st.success(f"User '{new_username}' added as {new_role}")
                        except sqlite3.IntegrityError:
                            st.error("Username already exists.")
                        except sqlite3.OperationalError as e:
                            st.error(f"Database error during user addition: {e}")
                    else:
                        st.error("Username and password are required.")
                
                st.subheader("Remove User")
                remove_username = st.selectbox("Select User to Remove", users_df['username'].tolist(), key="settings_remove_username")
                if st.button("Remove User", key="settings_remove_user"):
                    if remove_username == st.session_state.settings_user:
                        st.error("You cannot remove your own account.")
                    else:
                        try:
                            with sqlite3.connect('Business.db', timeout=10) as conn:
                                c = conn.cursor()
                                c.execute('DELETE FROM users WHERE username = ?', (remove_username,))
                                conn.commit()
                                st.success(f"User '{remove_username}' removed successfully.")
                        except sqlite3.OperationalError as e:
                            st.error(f"Database error during user removal: {e}")
            except sqlite3.OperationalError as e:
                st.error(f"Database error while fetching users: {e}")
        
        if st.button("Logout", key="settings_logout"):
            st.session_state.settings_logged_in = False
            st.session_state.settings_user = None
            st.success("Logged out successfully!")
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

# History Section
elif menu == "History 📜":
    st.markdown("<div class='header'><h1><i class='fa-solid fa-history icon'></i>Transaction History</h1></div>", unsafe_allow_html=True)
    
    if not st.session_state.history_logged_in:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader("Manager Login")
        history_username = st.text_input("Username", key="history_username_input")
        history_password = st.text_input("Password", type="password", key="history_password_input")
        if st.button("Login", key="history_login"):
            logged_in_user = verify_login(history_username, history_password, required_role='manager')
            if logged_in_user:
                st.session_state.history_logged_in = True
                st.session_state.history_user = logged_in_user
                st.success("Logged in successfully!")
                st.rerun()
            else:
                st.error("Invalid username or password, or insufficient permissions.")
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader(f"Welcome, {st.session_state.history_user}")
        
        tab1, tab2, tab3, tab4 = st.tabs(["Sales History", "AP History", "AR History", "Journal Entries"])
        
        with tab1:
            st.subheader("Sales History")
            start_date = st.date_input("Start Date", key="history_sales_start_date")
            end_date = st.date_input("End Date", key="history_sales_end_date")
            item_type = st.selectbox("Filter by Item Type", ["All", "Drink", "Room"], key="history_sales_item_type")
            if st.button("View Sales History", key="history_sales_view"):
                try:
                    sales_df = get_sales_data(start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d'), item_type if item_type != "All" else None)
                    if not sales_df.empty:
                        st.dataframe(sales_df[['id', 'item_type', 'item_name', 'price', 'quantity', 'total', 'sale_date', 'employee', 'invoice_id']])
                        buffer = io.BytesIO()
                        doc = SimpleDocTemplate(buffer, pagesize=letter)
                        elements = [Paragraph("Sales History Report", getSampleStyleSheet()['Title'])]
                        elements.append(Paragraph(f"Period: {start_date} to {end_date}", getSampleStyleSheet()['Normal']))
                        data = [['ID', 'Item Type', 'Item Name', 'Price', 'Quantity', 'Total', 'Sale Date', 'Employee', 'Invoice ID']]
                        for _, row in sales_df.iterrows():
                            data.append([row['id'], row['item_type'], row['item_name'], f"₦{row['price']:.2f}", 
                                        row['quantity'], f"₦{row['total']:.2f}", row['sale_date'], row['employee'], row['invoice_id']])
                        table = Table(data)
                        table.setStyle(TableStyle([
                            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                            ('GRID', (0, 0), (-1, -1), 1, colors.black),
                            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                        ]))
                        elements.append(table)
                        doc.build(elements)
                        buffer.seek(0)
                        st.markdown("### Report Preview")
                        st.markdown(display_pdf(buffer), unsafe_allow_html=True)
                        st.download_button("Download Sales History", buffer, "sales_history.pdf", "application/pdf")
                    else:
                        st.warning("No sales data found for the selected period.")
                except Exception as e:
                    st.error(f"Error generating sales history: {e}")
        
        with tab2:
            st.subheader("Accounts Payable History")
            start_date = st.date_input("Start Date", key="history_ap_start_date")
            end_date = st.date_input("End Date", key="history_ap_end_date")
            if st.button("View AP History", key="history_ap_view"):
                try:
                    with sqlite3.connect('Business.db', timeout=10) as conn:
                        ap_df = pd.read_sql_query('SELECT * FROM accounts_payable WHERE bill_date BETWEEN ? AND ?', 
                                                 conn, params=(start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d')))
                    if not ap_df.empty:
                        st.dataframe(ap_df[['id', 'vendor_name', 'bill_amount', 'amount_due', 'bill_date', 'due_date', 'status', 'payment_date', 'payment_amount']])
                        buffer = io.BytesIO()
                        doc = SimpleDocTemplate(buffer, pagesize=letter)
                        elements = [Paragraph("Accounts Payable History Report", getSampleStyleSheet()['Title'])]
                        elements.append(Paragraph(f"Period: {start_date} to {end_date}", getSampleStyleSheet()['Normal']))
                        data = [['ID', 'Vendor Name', 'Bill Amount', 'Amount Due', 'Bill Date', 'Due Date', 'Status', 'Payment Date', 'Payment Amount']]
                        for _, row in ap_df.iterrows():
                            data.append([row['id'], row['vendor_name'], f"₦{row['bill_amount']:.2f}", f"₦{row['amount_due']:.2f}", 
                                        row['bill_date'], row['due_date'], row['status'], row['payment_date'] or 'N/A', 
                                        f"₦{row['payment_amount']:.2f}" if row['payment_amount'] else 'N/A'])
                        table = Table(data)
                        table.setStyle(TableStyle([
                            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                            ('GRID', (0, 0), (-1, -1), 1, colors.black),
                            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                        ]))
                        elements.append(table)
                        doc.build(elements)
                        buffer.seek(0)
                        st.markdown("### Report Preview")
                        st.markdown(display_pdf(buffer), unsafe_allow_html=True)
                        st.download_button("Download AP History", buffer, "ap_history.pdf", "application/pdf")
                    else:
                        st.warning("No accounts payable data found for the selected period.")
                except sqlite3.OperationalError as e:
                    st.error(f"Database error during AP history retrieval: {e}")
        
        with tab3:
            st.subheader("Accounts Receivable History")
            start_date = st.date_input("Start Date", key="history_ar_start_date")
            end_date = st.date_input("End Date", key="history_ar_end_date")
            if st.button("View AR History", key="history_ar_view"):
                try:
                    with sqlite3.connect('Business.db', timeout=10) as conn:
                        ar_df = pd.read_sql_query('SELECT * FROM accounts_receivable WHERE due_date BETWEEN ? AND ?', 
                                                 conn, params=(start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d')))
                    if not ar_df.empty:
                        st.dataframe(ar_df[['invoice_id', 'customer_name', 'amount_due', 'due_date', 'status', 'payment_date', 'payment_amount']])
                        buffer = io.BytesIO()
                        doc = SimpleDocTemplate(buffer, pagesize=letter)
                        elements = [Paragraph("Accounts Receivable History Report", getSampleStyleSheet()['Title'])]
                        elements.append(Paragraph(f"Period: {start_date} to {end_date}", getSampleStyleSheet()['Normal']))
                        data = [['Invoice ID', 'Customer Name', 'Amount Due', 'Due Date', 'Status', 'Payment Date', 'Payment Amount']]
                        for _, row in ar_df.iterrows():
                            data.append([row['invoice_id'], row['customer_name'], f"₦{row['amount_due']:.2f}", 
                                        row['due_date'], row['status'], row['payment_date'] or 'N/A', 
                                        f"₦{row['payment_amount']:.2f}" if row['payment_amount'] else 'N/A'])
                        table = Table(data)
                        table.setStyle(TableStyle([
                            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                            ('GRID', (0, 0), (-1, -1), 1, colors.black),
                            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                        ]))
                        elements.append(table)
                        doc.build(elements)
                        buffer.seek(0)
                        st.markdown("### Report Preview")
                        st.markdown(display_pdf(buffer), unsafe_allow_html=True)
                        st.download_button("Download AR History", buffer, "ar_history.pdf", "application/pdf")
                    else:
                        st.warning("No accounts receivable data found for the selected period.")
                except sqlite3.OperationalError as e:
                    st.error(f"Database error during AR history retrieval: {e}")
        
        with tab4:
            st.subheader("General Journal Entries")
            start_date = st.date_input("Start Date", key="history_journal_start_date")
            end_date = st.date_input("End Date", key="history_journal_end_date")
            if st.button("View Journal Entries", key="history_journal_view"):
                try:
                    with sqlite3.connect('Business.db', timeout=10) as conn:
                        journal_df = pd.read_sql_query('SELECT * FROM general_journal WHERE transaction_date BETWEEN ? AND ?', 
                                                      conn, params=(start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d')))
                    if not journal_df.empty:
                        st.dataframe(journal_df[['id', 'transaction_date', 'account', 'debit', 'credit', 'description', 'reference_id', 'reference_type', 'recorded_by']])
                        buffer = io.BytesIO()
                        doc = SimpleDocTemplate(buffer, pagesize=letter)
                        elements = [Paragraph("General Journal Entries Report", getSampleStyleSheet()['Title'])]
                        elements.append(Paragraph(f"Period: {start_date} to {end_date}", getSampleStyleSheet()['Normal']))
                        data = [['ID', 'Date', 'Account', 'Debit', 'Credit', 'Description', 'Reference ID', 'Reference Type', 'Recorded By']]
                        for _, row in journal_df.iterrows():
                            data.append([row['id'], row['transaction_date'], row['account'], f"₦{row['debit']:.2f}", 
                                        f"₦{row['credit']:.2f}", row['description'], row['reference_id'] or 'N/A', 
                                        row['reference_type'], row['recorded_by']])
                        table = Table(data)
                        table.setStyle(TableStyle([
                            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                            ('GRID', (0, 0), (-1, -1), 1, colors.black),
                            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                        ]))
                        elements.append(table)
                        doc.build(elements)
                        buffer.seek(0)
                        st.markdown("### Report Preview")
                        st.markdown(display_pdf(buffer), unsafe_allow_html=True)
                        st.download_button("Download Journal Entries", buffer, "journal_entries.pdf", "application/pdf")
                    else:
                        st.warning("No journal entries found for the selected period.")
                except sqlite3.OperationalError as e:
                    st.error(f"Database error during journal entries retrieval: {e}")
        
        if st.button("Logout", key="history_logout"):
            st.session_state.history_logged_in = False
            st.session_state.history_user = None
            st.success("Logged out successfully!")
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

# Footer
st.markdown("""
<div class='footer'>
    <p>Cleris Bar & Lodge | 123 City of Jos, Anguldi, Nigeria</p>
    <p>Contact: +234 8023456789 | Email: info@clerisbarlodge.com</p>
    <p>&copy; 2025 Cleris Bar & Lodge. All rights reserved.</p>
</div>
""", unsafe_allow_html=True)