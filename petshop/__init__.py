"""
Arranque del proyecto PetShop.

Aquí se elige el controlador con el que Django habla con MariaDB.

Lo normal es usar `mysqlclient`, que es el que recomienda Django y el que
está en requirements.txt. En algunas instalaciones de Windows el Control
inteligente de aplicaciones bloquea su archivo compilado (_mysql.pyd) y
Django ya no puede arrancar. Para esos casos se usa `PyMySQL`, que está
escrito solo en Python, no lleva archivos compilados y por lo tanto no se
bloquea.

El proyecto intenta primero el controlador recomendado y solo cae al
alterno si el sistema no lo deja cargar.
"""

try:  # pragma: no cover - depende de la instalación de cada equipo
    import MySQLdb  # noqa: F401
except Exception:  # noqa: BLE001 - puede fallar por bloqueo del sistema
    import pymysql

    pymysql.install_as_MySQLdb()
