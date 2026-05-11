import threading
import time
from scapy.all import sniff, IP, TCP, UDP, ICMP
from models.packet import Packet
import random

class PacketSniffer:
    """Real-time network packet sniffer."""
    
    def __init__(self):
        self.is_running = False
        self.thread = None
        self.packet_queue = []
        self.packets_captured = 0
        self.on_packet_callback = None
    
    def _map_scapy_to_packet(self, scapy_pkt) -> Packet:
        """Convert a scapy packet to our Packet model."""
        layer = "network"  # Default to network layer
        
        # Determine layer and extract relevant data
        # ensure IP layer is present before accessing its fields
        if TCP in scapy_pkt and IP in scapy_pkt:
            layer = "transport"
            session_id = f"sess_{scapy_pkt[IP].src}_{scapy_pkt[TCP].sport}"
            # Simulate TTL - newer sessions get higher TTL
            session_ttl = random.randint(30, 600) if random.random() < 0.7 else random.randint(-10, 0)
            return Packet(
                layer=layer,
                session_id=session_id,
                session_ttl=session_ttl,
                src_ip=scapy_pkt[IP].src,
                dst_ip=scapy_pkt[IP].dst,
                src_port=scapy_pkt[TCP].sport,
                dst_port=scapy_pkt[TCP].dport
            )
        
        elif UDP in scapy_pkt and IP in scapy_pkt:
            layer = "transport"
            session_id = f"sess_{scapy_pkt[IP].src}_{scapy_pkt[UDP].sport}"
            session_ttl = random.randint(30, 600) if random.random() < 0.7 else random.randint(-10, 0)
            return Packet(
                layer=layer,
                session_id=session_id,
                session_ttl=session_ttl,
                src_ip=scapy_pkt[IP].src,
                dst_ip=scapy_pkt[IP].dst,
                src_port=scapy_pkt[UDP].sport,
                dst_port=scapy_pkt[UDP].dport
            )
        
        elif ICMP in scapy_pkt and IP in scapy_pkt:
            layer = "network"
            route_ttl = scapy_pkt[IP].ttl
            route_metric = random.randint(0, 150)
            return Packet(
                layer=layer,
                route_ttl=route_ttl,
                route_metric=route_metric,
                src_ip=scapy_pkt[IP].src,
                dst_ip=scapy_pkt[IP].dst
            )
        
        elif IP in scapy_pkt:
            layer = "network"
            route_ttl = scapy_pkt[IP].ttl
            route_metric = random.randint(0, 150)
            return Packet(
                layer=layer,
                route_ttl=route_ttl,
                route_metric=route_metric,
                src_ip=scapy_pkt[IP].src,
                dst_ip=scapy_pkt[IP].dst
            )
        
        # Fallback to application layer with more variety
        protocols = ['HTTP', 'HTTPS', 'DNS', 'FTP', 'SMTP', 'POP3', 'IMAP', 'SSH', 'Telnet']
        protocol = random.choice(protocols)
        
        if protocol in ['HTTP', 'HTTPS', 'FTP', 'SMTP', 'POP3', 'IMAP']:
            return Packet(
                layer="application",
                log_level=random.choice(['INFO', 'DEBUG', 'WARN']),
                log_message=f"{protocol} request processed",
                cache_key=f"pkt_{time.time()}",
                cache_age_seconds=random.randint(0, 300)
            )
        else:
            return Packet(
                layer="application",
                log_level='INFO',
                log_message=f"{protocol} connection established",
                cache_key=f"pkt_{time.time()}",
                cache_age_seconds=0
            )
    
    def _packet_callback(self, scapy_pkt):
        """Callback function for each captured packet."""
        try:
            packet = self._map_scapy_to_packet(scapy_pkt)
            self.packets_captured += 1
            
            # Call user callback if set
            if self.on_packet_callback:
                self.on_packet_callback(packet)
        
        except Exception as e:
            print(f"Error processing packet: {e}")
    
    def start_sniffing(self, interface=None, packet_count=0):
        """Start packet capture in a background thread."""
        if self.is_running:
            print("Packet sniffer is already running")
            return False
        
        self.is_running = True
        self.packets_captured = 0
        
        def sniff_worker():
            try:
                # Use interface if provided, otherwise sniff on all interfaces
                kwargs = {
                    'prn': self._packet_callback,
                    'store': False,
                }
                
                if interface:
                    kwargs['iface'] = interface
                
                if packet_count > 0:
                    kwargs['count'] = packet_count
                else:
                    # Continuous sniffing until stopped
                    kwargs['stop_filter'] = lambda x: not self.is_running
                
                sniff(**kwargs)
            
            except PermissionError:
                print("Error: Administrator/root privileges required for packet capture")
                self.is_running = False
            except Exception as e:
                print(f"Sniffer error: {e}")
                self.is_running = False
        
        self.thread = threading.Thread(target=sniff_worker, daemon=True)
        self.thread.start()
        return True
    
    def stop_sniffing(self):
        """Stop packet capture."""
        if self.is_running:
            self.is_running = False
            if self.thread:
                self.thread.join(timeout=2)
            return True
        return False
    
    def get_status(self):
        """Get sniffer status."""
        return {
            "is_running": self.is_running,
            "packets_captured": self.packets_captured
        }

# Global sniffer instance
sniffer = PacketSniffer()
