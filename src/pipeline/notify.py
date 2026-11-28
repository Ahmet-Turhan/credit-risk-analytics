"""Uyarı bildirimi (Mail B). Faz 7'ye kadar sadece log'a yazar; mail hatası pipeline'ı durdurmaz."""
from __future__ import annotations

from src.common.log import get_logger

log = get_logger()


def alert(result) -> None:
    try:
        log.warning("UYARI     %s → %s (load_id=%s, karantina=%s) %s [Mail B: Faz 7'de bağlanacak]",
                    result.file_name, result.status, result.load_id, result.rows_quarantined, result.message)
    except Exception as e:   # bildirim hiçbir zaman yüklemeyi bozmaz
        log.error("Bildirim hatası: %s", e)
