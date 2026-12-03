from core.errors import DomainError

from .snapshots import current_id


def all_models(conn):
    return conn.execute("""
        SELECT code, display_name, serial_floor, serial_ceiling FROM appliance_models ORDER BY code
    """).fetchall()


def serial_bounds(conn, code):
    row = conn.execute("""
        SELECT serial_floor, serial_ceiling FROM appliance_models WHERE code = %s
    """, (code,)).fetchone()
    if row is None:
        raise DomainError(404, "型号不在受支持目录中")
    return row["serial_floor"], row["serial_ceiling"]


def assert_serial(conn, code, serial):
    lower, upper = serial_bounds(conn, code)
    if not lower <= serial <= upper:
        raise DomainError(422, f"序列号超出型号 {code} 的登记区间 {lower}–{upper}")

def register_model(conn, model):
    return conn.execute("""
        INSERT INTO appliance_models (code, display_name, serial_floor, serial_ceiling)
        VALUES (%s, %s, %s, %s) RETURNING *
    """, (model.code, model.display_name, model.serial_floor, model.serial_ceiling)).fetchone()


def bulletins_for(conn, model):
    serial_bounds(conn, model)
    return conn.execute("""
        SELECT code, model_code, required FROM service_bulletins WHERE model_code = %s ORDER BY code
    """, (model,)).fetchall()


def register_bulletin(conn, bulletin):
    # A newly required series must be observed by releases that validate coverage after this write.
    current_id(conn, lock=True)
    serial_bounds(conn, bulletin.model_code)
    return conn.execute("""
        INSERT INTO service_bulletins (code, model_code, required)
        VALUES (%s, %s, %s) RETURNING *
    """, (bulletin.code, bulletin.model_code, bulletin.required)).fetchone()
