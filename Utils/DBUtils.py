import pyodbc as pdb
from Utils.ConstantsGIT import DB_PATH

def create_conn_db(path = DB_PATH):
    conn_str = (
        r'DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};'
        f'DBQ={path};'
    )
    return pdb.connect(conn_str)


