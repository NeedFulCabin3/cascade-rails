import sqlite3

DB_NAME = "railway.db"

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    
    # Trains Table with custom capacities, class fares, and chart status
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS trains (
            train_no TEXT PRIMARY KEY,
            train_name TEXT NOT NULL,
            source TEXT NOT NULL,
            destination TEXT NOT NULL,
            sl_conf INT, sl_rac INT, sl_wl INT, sl_fare REAL,
            ac1_conf INT, ac1_rac INT, ac1_wl INT, ac1_fare REAL,
            ac2_conf INT, ac2_rac INT, ac2_wl INT, ac2_fare REAL,
            ac3_conf INT, ac3_rac INT, ac3_wl INT, ac3_fare REAL,
            cc_conf INT, cc_rac INT, cc_wl INT, cc_fare REAL,
            chart_prepared INT DEFAULT 0
        )
    ''')

    # Bookings Table supporting shared PNR for group bookings
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pnr TEXT NOT NULL,
            train_no TEXT,
            passenger_name TEXT,
            age INT,
            seat_type TEXT,
            status TEXT,
            seat_number TEXT,
            berth_type TEXT,
            fare REAL,
            booking_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (train_no) REFERENCES trains (train_no)
        )
    ''')
    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Database initialized with advanced features successfully.")