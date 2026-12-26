from flask import Flask, render_template, request, redirect, flash
import mysql.connector
import re

app = Flask(__name__)
app.secret_key = "agricycle123"


# MySQL Database Connection
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Your_Password
        ",
        database="agricyle_db"
    )


@app.route('/')
@app.route('/profile', methods=['GET', 'POST'])
def profile():

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:

        # Fetch Buyer Details
        cursor.execute("SELECT * FROM buyers LIMIT 1")
        buyer = cursor.fetchone()

        if request.method == 'POST':

            full_name = request.form['full_name'].strip()
            email = request.form['email'].strip()
            phone = request.form['phone'].strip()
            location = request.form['location'].strip()

            # Full Name Validation
            if not re.fullmatch(r'[A-Za-z ]{2,100}', full_name):
                flash("Please enter a valid name.", "error")

            # Email Validation
            elif not re.fullmatch(
                r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',
                email
            ):
                flash("Please enter a valid email address.", "error")

            # Phone Validation
            elif not re.fullmatch(r'[0-9]{10}', phone):
                flash("Phone number must contain exactly 10 digits.", "error")

            # Address Validation
            elif len(location) < 5 or len(location) > 150:
                flash("Please enter a valid address.", "error")

            elif buyer:

                # Check Duplicate Email
                cursor.execute(
                    """
                    SELECT buyer_id FROM buyers
                    WHERE email=%s AND buyer_id!=%s
                    """,
                    (email, buyer['buyer_id'])
                )

                existing_email = cursor.fetchone()

                if existing_email:
                    flash("This email is already registered.", "error")

                else:

                    # Update Buyer Details
                    cursor.execute("""
                        UPDATE buyers
                        SET full_name=%s,
                            email=%s,
                            phone=%s,
                            location=%s
                        WHERE buyer_id=%s
                    """, (
                        full_name,
                        email,
                        phone,
                        location,
                        buyer['buyer_id']
                    ))

                    conn.commit()

                    flash("Profile saved successfully!", "success")

            else:
                flash("No buyer account found. Please register first.", "error")

            return redirect('/profile')

        return render_template('profile.html', buyer=buyer)

    finally:
        cursor.close()
        conn.close()


if __name__ == '__main__':
    app.run(debug=True)