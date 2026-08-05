from pymongo import MongoClient
from pymongo.database import Database


def get_client(uri: str) -> MongoClient:
    return MongoClient(uri)


def get_db(uri: str, db_name: str) -> Database:
    return get_client(uri)[db_name]
