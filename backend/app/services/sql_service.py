from sqlalchemy import text
import pandas as pd
from app.db import engine

def execute_query(sql: str):
    with engine.connect() as connection:
        df = pd.read_sql(text(sql), connection)
    return df
