import mysql.connector
from mysql.connector import Error
from pymongo import MongoClient

# ---------- MySQL CONFIG ----------
MYSQL_HOST = "localhost"
MYSQL_USER = "root"              # change if needed
MYSQL_PASSWORD = "Vikram@220057"  # change
MYSQL_DATABASE = "health_system"       # must match your DB

def get_mysql_connection():
    try:
        conn = mysql.connector.connect(
            host=MYSQL_HOST,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            database=MYSQL_DATABASE
        )
        return conn
    except Error as e:
        print("MySQL connection error:", e)
        return None

# ---------- MongoDB CONFIG ----------
MONGO_URI = "mongodb://localhost:27017/"
MONGO_DB_NAME = "health_system_mongo"

def get_mongo_client():
    try:
        client = MongoClient(MONGO_URI)
        return client
    except Exception as e:
        print("MongoDB connection error:", e)
        return None

def get_mongo_db():
    client = get_mongo_client()
    if client:
        return client[MONGO_DB_NAME]
    return None