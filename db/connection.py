import oracledb
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

_SCHEMA_PATH = Path(__file__).parent / 'schema.sql'


def get_oracle_connection():
    return oracledb.connect(
        user=os.getenv('ORACLE_USER', 'SYSTEM'),
        password=os.getenv('ORACLE_PASS', 'farmtech123'),
        dsn=os.getenv('ORACLE_DSN', 'localhost:1521/XEPDB1'),
    )

def init_schema():
    """Executa o schema.sql se as tabelas não existirem."""
    sql = _SCHEMA_PATH.read_text(encoding='utf-8')

    with get_oracle_connection() as conn:
        cursor = conn.cursor()
        for statement in sql.split(';'):
            stmt = statement.strip()
            if stmt:
                try:
                    cursor.execute(stmt)
                except oracledb.DatabaseError:
                    pass  # Tabela já existe
        conn.commit()
