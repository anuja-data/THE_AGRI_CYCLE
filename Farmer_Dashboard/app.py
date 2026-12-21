from flask import Flask, render_template
import mysql.connector

app = Flask(__name__)

# Database Connection
def get_db_connection():
    connection = mysql.connector.connect(
        host="localhost",
        user="root",
        password="Your Password",
        database="agricyle_db"
    )
    return connection


@app.route('/')
def dashboard():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get Farmer Details
    cursor.execute("SELECT * FROM farmers LIMIT 1")
    farmer = cursor.fetchone()

    stats = {
        'total_waste': 0,
        'available_waste': 0,
        'pending_requests': 0,
        'completed_orders': 0
    }

    activities = []

    if farmer:

        farmer_id = farmer['farmer_id']

        # Total Waste Quantity
        cursor.execute("""
            SELECT COALESCE(SUM(quantity), 0) AS total
            FROM waste_listings
            WHERE farmer_id = %s
        """, (farmer_id,))

        stats['total_waste'] = cursor.fetchone()['total']

        # Available Waste Quantity
        cursor.execute("""
            SELECT COALESCE(SUM(quantity), 0) AS total
            FROM waste_listings
            WHERE farmer_id = %s AND status = 'Active'
        """, (farmer_id,))

        stats['available_waste'] = cursor.fetchone()['total']

        # Pending Requests
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM waste_requests wr
            JOIN waste_listings wl
            ON wr.listing_id = wl.listing_id
            WHERE wl.farmer_id = %s AND wr.status = 'Pending'
        """, (farmer_id,))

        stats['pending_requests'] = cursor.fetchone()['total']

        # Completed Orders
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM waste_requests wr
            JOIN waste_listings wl
            ON wr.listing_id = wl.listing_id
            WHERE wl.farmer_id = %s AND wr.status = 'Completed'
        """, (farmer_id,))

        stats['completed_orders'] = cursor.fetchone()['total']

        # Recent Activities
        cursor.execute("""
            SELECT waste_type, quantity, status, created_at
            FROM waste_listings
            WHERE farmer_id = %s
            ORDER BY created_at DESC
            LIMIT 5
        """, (farmer_id,))

        listings = cursor.fetchall()

        for item in listings:
            activities.append({
                'title': item['waste_type'],
                'description': str(item['quantity']) + ' kg - ' + item['status'],
                'action': 'View listing'
            })

    cursor.close()
    connection.close()

    return render_template(
        'dashboard.html',
        farmer=farmer,
        stats=stats,
        activities=activities
    )


if __name__ == '__main__':
    app.run(debug=True)