"""
Z39.50 Connection Pool for managing persistent connections across tasks.
"""

import logging
from contextlib import contextmanager
from typing import Dict, Iterator
from PyZ3950 import zoom
from threading import Lock
from app.workflows.books.tasks.query_catalogues.z39_50_helpers import (
    configure_utf8_connection,
)

logger = logging.getLogger(__name__)


class Z3950ConnectionPool:
    def __init__(self):
        self._connections: Dict[str, zoom.Connection] = {}
        self._lock = Lock()

    @contextmanager
    def get_connection(
        self, host: str, port: int, database: str
    ) -> Iterator[zoom.Connection]:
        """
        Get a connection from the pool or create a new one.

        Args:
            host: Z39.50 server host
            port: Z39.50 server port
            database: Database name

        Yields:
            zoom.Connection
        """
        conn_key = f"{host}:{port}:{database}"
        conn = None

        try:
            with self._lock:
                if conn_key not in self._connections:
                    logger.info(f"Creating new Z39.50 connection: {conn_key}")
                    try:
                        conn = zoom.Connection(host, port)
                        conn.databaseName = database
                        configure_utf8_connection(conn)
                        self._connections[conn_key] = conn
                    except Exception as e:
                        logger.error(f"Failed to create connection {conn_key}: {e}")
                        raise
                else:
                    logger.debug(f"Reusing existing Z39.50 connection: {conn_key}")

                conn = self._connections[conn_key]

            # Test connection and recreate if stale
            try:
                _ = conn.databaseName
            except Exception as e:
                logger.warning(f"Connection {conn_key} appears stale, recreating: {e}")
                with self._lock:
                    self._close_connection(conn_key)
                    # Recreate
                    conn = zoom.Connection(host, port)
                    conn.databaseName = database
                    configure_utf8_connection(conn)
                    self._connections[conn_key] = conn

            yield conn

        except (zoom.ConnectionError, zoom.UnexpectedCloseError) as e:
            # Connection was terminated by server - remove from pool
            logger.warning(
                f"Connection {conn_key} closed by server: {e}. "
                f"Removing from pool for fresh reconnection."
            )
            with self._lock:
                self._close_connection(conn_key)
            raise
        except Exception:
            logger.error(f"Error while using connection {conn_key}", exc_info=True)
            raise

    def _close_connection(self, conn_key: str):
        if conn_key in self._connections:
            try:
                self._connections[conn_key].close()
                logger.debug(f"Closed connection: {conn_key}")
            except Exception as e:
                logger.warning(f"Error closing connection {conn_key}: {e}")
            finally:
                del self._connections[conn_key]

    def close_all(self):
        """Close all connections in the pool."""
        with self._lock:
            for conn_key in list(self._connections.keys()):
                self._close_connection(conn_key)
        try:
            logger.info("Closed all Z39.50 connections")
        except Exception:
            pass

    def __del__(self):
        """Cleanup connections when pool is destroyed."""
        try:
            with self._lock:
                for conn in self._connections.values():
                    try:
                        conn.close()
                    except Exception:
                        pass
                self._connections.clear()
        except Exception:
            pass
