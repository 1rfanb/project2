"""
MySQL Database Connection Manager with Connection Pooling.
Provides pooled connections and context managers for clean transaction & resource lifecycle handling.
"""
import logging
from contextlib import contextmanager
import mysql.connector
from mysql.connector import errors
from mysql.connector.pooling import MySQLConnectionPool
from config import Config

logger = logging.getLogger(__name__)

# Module-level connection pool
_pool = None


def _init_pool():
    """Initialize the MySQL connection pool lazily."""
    global _pool
    Config.validate()
    if _pool is None:
        try:
            db_host = "127.0.0.1" if Config.DB_HOST == "localhost" else Config.DB_HOST
            _pool = MySQLConnectionPool(
                pool_name=Config.DB_POOL_NAME,
                pool_size=Config.DB_POOL_SIZE,
                pool_reset_session=True,
                host=db_host,
                port=Config.DB_PORT,
                user=Config.DB_USER,
                password=Config.DB_PASSWORD,
                database=Config.DB_NAME,
                charset="utf8mb4",
                use_unicode=True,
                connection_timeout=10,
                autocommit=False,
            )
            logger.info("MySQL connection pool '%s' initialized (size: %s)", Config.DB_POOL_NAME, Config.DB_POOL_SIZE)
        except Exception as e:
            logger.error("Failed to initialize connection pool: %s. Falling back to direct connections.", e)
            _pool = None
    return _pool


def get_db_connection():
    """
    Acquire a database connection.
    Attempts to pull from the connection pool; falls back to direct connection if pool is full or unavailable.
    Performs auto-reconnection ping to guarantee connection vitality.
    """
    conn = None
    pool = _init_pool()
    if pool is not None:
        try:
            conn = pool.get_connection()
        except errors.PoolError as pe:
            logger.warning("Connection pool exhausted: %s. Falling back to direct connection.", pe)
        except Exception as e:
            logger.warning("Error getting pooled connection: %s. Falling back to direct connection.", e)

    if conn is None:
        # Fallback direct connection
        Config.validate()
        db_host = "127.0.0.1" if Config.DB_HOST == "localhost" else Config.DB_HOST
        conn = mysql.connector.connect(
            host=db_host,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.DB_NAME,
            charset="utf8mb4",
            use_unicode=True,
            connection_timeout=10,
            autocommit=False,
        )

    # Health check & auto-reconnect
    try:
        conn.ping(reconnect=True, attempts=3, delay=1)
    except Exception as ping_err:
        logger.warning("Database ping failed, forcing direct reconnect: %s", ping_err)
        Config.validate()
        db_host = "127.0.0.1" if Config.DB_HOST == "localhost" else Config.DB_HOST
        conn = mysql.connector.connect(
            host=db_host,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.DB_NAME,
            charset="utf8mb4",
            use_unicode=True,
            connection_timeout=10,
            autocommit=False,
        )

    return conn


def get_pool_status():
    """Return status and diagnostic metrics for the MySQL connection pool."""
    pool = _init_pool()
    if pool is None:
        return {"initialized": False, "status": "no_pool"}
    return {
        "initialized": True,
        "pool_name": Config.DB_POOL_NAME,
        "pool_size": Config.DB_POOL_SIZE,
        "status": "healthy"
    }



def reset_pool():
    """Reset the pool instance (useful during testing or reconfiguration)."""
    global _pool
    _pool = None



@contextmanager
def get_db():
    """
    Context manager that yields an active database connection and guarantees
    it is closed (or returned to pool) upon exiting the context.
    """
    connection = None
    try:
        connection = get_db_connection()
        yield connection
    finally:
        if connection is not None and connection.is_connected():
            try:
                connection.close()
            except Exception as e:
                logger.error("Error closing database connection: %s", e)


@contextmanager
def get_cursor(conn=None, dictionary=True, commit=False):
    """
    Context manager that yields an active database cursor.
    If `conn` is not provided, a connection is managed automatically.
    If `commit` is True, changes are committed on successful completion.
    On exception, transaction is automatically rolled back.
    """
    owns_conn = conn is None
    connection = conn if conn is not None else get_db_connection()
    cursor = None
    try:
        cursor = connection.cursor(dictionary=dictionary)
        yield cursor, connection
        if commit:
            connection.commit()
    except Exception:
        if connection is not None and connection.is_connected():
            try:
                connection.rollback()
            except Exception as rb_err:
                logger.error("Error executing rollback: %s", rb_err)
        raise
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception as cur_err:
                logger.error("Error closing cursor: %s", cur_err)
        if owns_conn and connection is not None and connection.is_connected():
            try:
                connection.close()
            except Exception as conn_err:
                logger.error("Error closing connection: %s", conn_err)
