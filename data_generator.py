import random
from models.packet import Packet

def generate_id():
    """Generate a random alphanumeric ID."""
    return ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', k=8))

def generate_application_packet() -> Packet:
    """Generate an application layer packet (logs or cache)."""
    if random.random() < 0.3:
        # Cache packet
        cache_types = ["user", "product", "session", "api"]
        return Packet(
            layer="application",
            cache_key=f"cache:{random.choice(cache_types)}:{random.randint(0, 999)}",
            cache_age_seconds=random.randint(0, 700)
        )
    else:
        # Log packet
        log_levels = ["DEBUG", "DEBUG", "INFO", "INFO", "WARNING", "ERROR", "CRITICAL"]
        messages = {
            "DEBUG": ["Entering function processQueue()", "Variable x=42 at line 88", "Cache lookup initiated"],
            "INFO": ["User login successful", "Database query executed in 12ms", "API request received"],
            "WARNING": ["Memory usage at 78%", "API rate limit approaching", "Slow query detected"],
            "ERROR": ["Database connection timeout", "Payment service unreachable", "Null pointer exception"],
            "CRITICAL": ["Memory threshold EXCEEDED", "Payment service DOWN", "Data corruption detected"]
        }
        level = random.choice(log_levels)
        return Packet(
            layer="application",
            log_level=level,
            log_message=random.choice(messages[level])
        )

def generate_transport_packet() -> Packet:
    """Generate a transport layer packet (sessions)."""
    ttls = [-10, 0, 0, 30, 60, 120, 300, 600]
    return Packet(
        layer="transport",
        session_id=f"sess_{generate_id()}",
        session_ttl=random.choice(ttls)
    )

def generate_network_packet() -> Packet:
    """Generate a network layer packet (routes)."""
    return Packet(
        layer="network",
        route_ttl=random.choice([0, 0, 30, 60, 120, 300]),
        route_metric=random.randint(0, 150)
    )

def generate_batch(count: int) -> list:
    """Generate a batch of mixed layer packets."""
    packets = []
    layers = ["application", "transport", "network"]
    generators = [generate_application_packet, generate_transport_packet, generate_network_packet]
    
    for _ in range(count):
        gen = random.choice(generators)
        packets.append(gen())
    
    return packets
