from flask import Flask, render_template
import mysql.connector 

app = Flask(__name__)

# MySQL Connection
def get_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Your_password",
        database="agricyle_db"
    )

@app.route("/")
def buyer_dashboard():

    db = get_db()
    cursor = db.cursor(dictionary=True)

    buyer_id = 1

    # Buyer Name
    cursor.execute(
        "SELECT buyer_name FROM buyers WHERE buyer_id=%s",
        (buyer_id,)
    )
    buyer = cursor.fetchone()

    # Available Waste
    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM waste WHERE status='Available'
    """)
    available = cursor.fetchone()["total"]

    # Nearby Waste
    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM waste
        WHERE distance <= 25 AND status='Available'
    """)
    nearby = cursor.fetchone()["total"]

    # My Requests
    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM requests WHERE buyer_id=%s
    """, (buyer_id,))
    requests = cursor.fetchone()["total"]

    # My Orders
    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM orders WHERE buyer_id=%s
    """, (buyer_id,))
    orders = cursor.fetchone()["total"]

    # Recommended Products
    cursor.execute("""
        SELECT * FROM waste
        WHERE status='Available'
        ORDER BY distance ASC
    """)
    products = cursor.fetchall()

    cursor.close()
    db.close()

    return render_template(
        "buyer_dashboard.html",
        buyer=buyer,
        available=available,
        nearby=nearby,
        requests=requests,
        orders=orders,
        products=products
    )

if __name__ == "__main__":
    app.run(debug=True)