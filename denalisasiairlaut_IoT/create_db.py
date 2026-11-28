from app import app, db

print("📌 Creating database...")

with app.app_context():
    db.create_all()
    print("✅ Database created!")
    print("📁 File data.db sudah dibuat!")