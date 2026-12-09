import operations

def create_super_admin():
    # Insert the super admin manually
    email = "samsonobiero7@gmail.com"
    with operations.get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO administrators (owner_email, role, status)
                VALUES (%s, 'super_admin', 'active')
                ON CONFLICT (owner_email) DO UPDATE SET role = 'super_admin', status = 'active'
            """, (email,))
        conn.commit()
    print(f"User {email} is now a Super Admin.")

if __name__ == "__main__":
    create_super_admin()
