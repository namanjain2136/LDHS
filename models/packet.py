from pydantic import BaseModel
from typing import Optional, Any, Dict

class Packet(BaseModel):
    layer: str
    session_id: Optional[str] = None
    session_ttl: Optional[int] = None
    log_level: Optional[str] = None
    log_message: Optional[str] = None
    cache_key: Optional[str] = None
    cache_age_seconds: Optional[int] = None
    route_metric: Optional[int] = None
    route_ttl: Optional[int] = None
    src_ip: Optional[str] = None
    dst_ip: Optional[str] = None
    src_port: Optional[int] = None
    dst_port: Optional[int] = None
    data: Optional[Dict[str, Any]] = None

class CleaningResult(BaseModel):
    action: str
    reason: str
    policy: str
    layer: str
