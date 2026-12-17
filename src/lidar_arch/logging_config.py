import json
import logging
import logging.handlers
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
# LOG_FILE : chemin du fichier log (ex: "logs/lidar_arch.log")
# Si absent → logs console uniquement (comportement Docker/K8s)
LOG_FILE: str | None = os.getenv("LOG_FILE")


class _JsonFormatter(logging.Formatter):
    """Formatte les logs en JSON structuré — compatible Grafana Loki."""

    def format(self, record: logging.LogRecord) -> str:
        """Écrit un message de journal en une ligne JSON : date UTC, niveau, journal, message.

        Parameters
        ----------
        record : logging.LogRecord
            Message de journal.

        Returns
        -------
        str
            Objet JSON sur une ligne (``timestamp``, ``level``, ``logger``, ``message``, et
            ``exception`` le cas échéant).
        """
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # Exception en cours : sa trace complète est ajoutée
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging() -> None:
    """Configure le journal racine : JSON sur la sortie d'erreur, et dans un fichier si demandé.

    - Sortie d'erreur (stderr, JSON) : toujours active → capturée par Docker/K8s ; la sortie
      standard reste libre (protocole MCP en stdio, ``agent.serveur``)
    - Fichier rotatif (minuit, 30 jours) : activé si LOG_FILE est défini
    """
    root = logging.getLogger()
    root.setLevel(LOG_LEVEL)

    # Déjà configuré (second appel, ou pytest qui capture les journaux) : rien n'est ajouté
    if root.handlers:
        return

    formatter = _JsonFormatter()

    console = logging.StreamHandler()  # sortie d'erreur par défaut
    console.setFormatter(formatter)
    root.addHandler(console)

    if LOG_FILE:
        log_path = Path(LOG_FILE)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.TimedRotatingFileHandler(
            log_path,
            when="midnight",
            backupCount=30,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """Renvoie le journal nommé ``name`` ; appeler ``configure_logging`` une fois au démarrage.

    Parameters
    ----------
    name : str
        Nom du journal, en général ``__name__``.

    Returns
    -------
    logging.Logger
        Journal nommé.
    """
    return logging.getLogger(name)
