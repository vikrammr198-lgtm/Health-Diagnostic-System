from pymongo import MongoClient


def get_mongo_db():
    """
    Connect to local MongoDB and return the database object.
    Change connection string or DB name if needed.
    """
    try:
        client = MongoClient("mongodb://localhost:27017")
        db = client["health_system"]  # you can rename if you want
        return db
    except Exception as e:
        print("MongoDB connection error:", e)
        return None