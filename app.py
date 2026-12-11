from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
import random
from database import get_db, init_db

app = Flask(__name__)
app.secret_key = "railway_secret_key"
init_db()

def allocate_berth(seat_type, seat_number):
    if seat_type == 'CC':
        return "Window (W)" if seat_number % 2 != 0 else "Aisle (A)"
    
    berths = ['LB', 'MB', 'UB', 'LB', 'MB', 'UB', 'SL', 'SU']
    return berths[(seat_number - 1) % len(berths)]

def promote_passengers(train_no, seat_type):
    conn = get_db()
    cursor = conn.cursor()

    col_conf = f"{seat_type.lower()}_conf"
    col_rac = f"{seat_type.lower()}_rac"
    cursor.execute(f"SELECT {col_conf}, {col_rac}, chart_prepared FROM trains WHERE train_no = ?", (train_no,))
    train = cursor.fetchone()
    if not train or train['chart_prepared'] == 1:
        conn.close()
        return

    max_conf, max_rac = train[col_conf], train[col_rac]

    cursor.execute("SELECT COUNT(*) FROM bookings WHERE train_no = ? AND seat_type = ? AND status = 'CONFIRMED'", (train_no, seat_type))
    curr_conf = cursor.fetchone()[0]

    if curr_conf < max_conf:
        cursor.execute("""
            SELECT id FROM bookings 
            WHERE train_no = ? AND seat_type = ? AND status = 'RAC' 
            ORDER BY id ASC LIMIT 1
        """, (train_no, seat_type))
        rac_passenger = cursor.fetchone()

        if rac_passenger:
            new_seat_no = curr_conf + 1
            new_berth = allocate_berth(seat_type, new_seat_no)
            cursor.execute("UPDATE bookings SET status = 'CONFIRMED', seat_number = ?, berth_type = ? WHERE id = ?", (new_seat_no, new_berth, rac_passenger['id']))
            conn.commit()

            cursor.execute("SELECT COUNT(*) FROM bookings WHERE train_no = ? AND seat_type = ? AND status = 'RAC'", (train_no, seat_type))
            curr_rac = cursor.fetchone()[0]

            if curr_rac < max_rac:
                cursor.execute("""
                    SELECT id FROM bookings 
                    WHERE train_no = ? AND seat_type = ? AND status = 'WL' 
                    ORDER BY id ASC LIMIT 1
                """, (train_no, seat_type))
                wl_passenger = cursor.fetchone()
                if wl_passenger:
                    cursor.execute("UPDATE bookings SET status = 'RAC', seat_number = ?, berth_type = 'RAC' WHERE id = ?", (curr_rac + 1, wl_passenger['id']))
                    conn.commit()

    conn.close()

@app.route('/')
def user_portal():
    name = request.args.get('name', '').strip()
    age = request.args.get('age', '').strip()
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM trains WHERE chart_prepared = 0")
    trains = cursor.fetchall()
    
    user_bookings = []
    if name and age:
        cursor.execute("""
            SELECT b.*, t.train_name FROM bookings b 
            JOIN trains t ON b.train_no = t.train_no 
            WHERE LOWER(b.passenger_name) = LOWER(?) AND b.age = ? 
            ORDER BY b.id DESC
        """, (name, age))
        user_bookings = cursor.fetchall()

    conn.close()
    return render_template('index.html', trains=trains, user_bookings=user_bookings, name=name, age=age)

@app.route('/book', methods=['POST'])
def book_ticket():
    train_no = request.form['train_no']
    seat_type = request.form['seat_type']
    
    names = request.form.getlist('passenger_name[]')
    ages = request.form.getlist('passenger_age[]')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM trains WHERE train_no = ?", (train_no,))
    train = cursor.fetchone()

    if not train or train['chart_prepared'] == 1:
        conn.close()
        flash("Chart is already prepared or train does not exist. Bookings closed.", "danger")
        return redirect(url_for('user_portal'))

    col_conf = f"{seat_type.lower()}_conf"
    col_rac = f"{seat_type.lower()}_rac"
    col_wl = f"{seat_type.lower()}_wl"
    col_fare = f"{seat_type.lower()}_fare"

    max_conf, max_rac, max_wl = train[col_conf], train[col_rac], train[col_wl]
    ticket_fare = train[col_fare]

    pnr = f"PNR{random.randint(100000, 999999)}"
    booked_count = 0

    for i in range(len(names)):
        p_name = names[i].strip()
        p_age = int(ages[i])

        cursor.execute("SELECT COUNT(*) FROM bookings WHERE train_no = ? AND seat_type = ? AND status = 'CONFIRMED'", (train_no, seat_type))
        curr_conf = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM bookings WHERE train_no = ? AND seat_type = ? AND status = 'RAC'", (train_no, seat_type))
        curr_rac = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM bookings WHERE train_no = ? AND seat_type = ? AND status = 'WL'", (train_no, seat_type))
        curr_wl = cursor.fetchone()[0]

        if curr_conf < max_conf:
            status = 'CONFIRMED'
            seat_no = curr_conf + 1
            berth = allocate_berth(seat_type, seat_no)
        elif curr_rac < max_rac:
            status = 'RAC'
            seat_no = curr_rac + 1
            berth = 'RAC'
        elif curr_wl < max_wl:
            status = 'WL'
            seat_no = curr_wl + 1
            berth = 'WL'
        else:
            break

        cursor.execute("""
            INSERT INTO bookings (pnr, train_no, passenger_name, age, seat_type, status, seat_number, berth_type, fare)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (pnr, train_no, p_name, p_age, seat_type, status, str(seat_no), berth, ticket_fare))
        conn.commit()
        booked_count += 1

    conn.close()
    flash(f"Group PNR {pnr} generated successfully! Booked {booked_count} passenger(s).", "success")
    return redirect(url_for('user_portal', name=names[0], age=ages[0]))

@app.route('/cancel/<int:booking_id>')
def cancel_ticket(booking_id):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT train_no, seat_type, passenger_name, age, status FROM bookings WHERE id = ?", (booking_id,))
    booking = cursor.fetchone()

    if booking and booking['status'] != 'CANCELLED':
        train_no = booking['train_no']
        seat_type = booking['seat_type']
        name = booking['passenger_name']
        age = booking['age']

        cursor.execute("UPDATE bookings SET status = 'CANCELLED', seat_number = '0', berth_type = '-' WHERE id = ?", (booking_id,))
        conn.commit()
        conn.close()

        promote_passengers(train_no, seat_type)
        flash(f"Ticket cancelled successfully. Queue promoted.", "info")
        return redirect(url_for('user_portal', name=name, age=age))

    conn.close()
    return redirect(url_for('user_portal'))

@app.route('/admin')
def admin_dashboard():
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM trains")
    trains = cursor.fetchall()

    cursor.execute("SELECT b.*, t.train_name FROM bookings b JOIN trains t ON b.train_no = t.train_no ORDER BY b.id DESC")
    bookings = cursor.fetchall()

    cursor.execute("SELECT SUM(fare) as total_revenue FROM bookings WHERE status != 'CANCELLED'")
    rev = cursor.fetchone()
    total_revenue = rev['total_revenue'] if rev['total_revenue'] else 0.0

    conn.close()
    return render_template('admin.html', trains=trains, bookings=bookings, total_revenue=total_revenue)

@app.route('/admin/add_train', methods=['POST'])
def add_train():
    f = request.form
    conn = get_db()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            INSERT INTO trains (train_no, train_name, source, destination, 
                                sl_conf, sl_rac, sl_wl, sl_fare,
                                ac1_conf, ac1_rac, ac1_wl, ac1_fare,
                                ac2_conf, ac2_rac, ac2_wl, ac2_fare,
                                ac3_conf, ac3_rac, ac3_wl, ac3_fare,
                                cc_conf, cc_rac, cc_wl, cc_fare, chart_prepared) 
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """, (
            f['train_no'], f['train_name'], f['source'], f['destination'],
            f['sl_conf'], f['sl_rac'], f['sl_wl'], f['sl_fare'],
            f['ac1_conf'], f['ac1_rac'], f['ac1_wl'], f['ac1_fare'],
            f['ac2_conf'], f['ac2_rac'], f['ac2_wl'], f['ac2_fare'],
            f['ac3_conf'], f['ac3_rac'], f['ac3_wl'], f['ac3_fare'],
            f['cc_conf'], f['cc_rac'], f['cc_wl'], f['cc_fare']
        ))
        conn.commit()
        flash(f"Train {f['train_name']} added successfully!", "success")
    except sqlite3.IntegrityError:
        flash(f"Train number {f['train_no']} already exists!", "danger")
    finally:
        conn.close()

    return redirect(url_for('admin_dashboard'))

@app.route('/admin/prepare_chart/<train_no>')
def prepare_chart(train_no):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE trains SET chart_prepared = 1 WHERE train_no = ?", (train_no,))
    conn.commit()
    conn.close()
    flash(f"Chart prepared successfully for Train {train_no}. Bookings are now closed.", "warning")
    return redirect(url_for('admin_dashboard'))

@app.route('/pnr-status', methods=['GET', 'POST'])
def pnr_status_page():
    pnr = request.args.get('pnr', '').strip()
    ticket_group = []
    if pnr:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT b.*, t.train_name, t.source, t.destination 
            FROM bookings b JOIN trains t ON b.train_no = t.train_no 
            WHERE b.pnr = ?
        """, (pnr,))
        ticket_group = cursor.fetchall()
        conn.close()
    return render_template('pnr_status.html', ticket_group=ticket_group, pnr=pnr)

@app.route('/coach-layout/<train_no>/<seat_type>')
def coach_layout(train_no, seat_type):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM trains WHERE train_no = ?", (train_no,))
    train = cursor.fetchone()
    
    col_conf = f"{seat_type.lower()}_conf"
    max_seats = train[col_conf] if train else 0

    cursor.execute("""
        SELECT seat_number, status, passenger_name, berth_type 
        FROM bookings WHERE train_no = ? AND seat_type = ? AND status != 'CANCELLED'
    """, (train_no, seat_type))
    booked_seats = {str(row['seat_number']): row for row in cursor.fetchall()}
    conn.close()

    return render_template('coach_layout.html', train=train, seat_type=seat_type, max_seats=max_seats, booked_seats=booked_seats)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)