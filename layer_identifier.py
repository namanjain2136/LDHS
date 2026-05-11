from models.packet import Packet, CleaningResult
from ml_classifier import packet_classifier
import layer_identifier as _self_module  # used for toggling USE_ML_CLASSIFIER

# Configuration: Use ML model if available and trained
USE_ML_CLASSIFIER = True


def identify_and_clean(packet: Packet) -> CleaningResult:
    """Process a packet through OSI layer-aware cleaning.

    Tries ML-based classification first (if enabled and model is trained
    with sufficient confidence), then falls through to rule-based.
    """
    if USE_ML_CLASSIFIER:
        try:
            if packet_classifier.is_trained:
                action, confidence = packet_classifier.predict_packet(packet.model_dump())

                if confidence > 0.7:
                    reason = f"ML prediction: {action} (confidence: {confidence:.2f})"
                    policy = "ML-based classification (threshold: 0.7)"
                    return CleaningResult(
                        action=action,
                        reason=reason,
                        policy=policy,
                        layer=packet.layer,
                    )
                else:
                    print(
                        f"[ML] Low confidence ({confidence:.2f}) for packet layer={packet.layer} "
                        f"— falling back to rule-based classification."
                    )
        except Exception as e:
            print(f"[ML] Classification failed: {e} — falling back to rule-based.")

    return rule_based_classification(packet)


def rule_based_classification(packet: Packet) -> CleaningResult:
    """Deterministic rule-based packet classification."""
    layer = packet.layer
    action = "KEPT"
    reason = "Data meets integrity standards"
    policy = "No action required"

    if layer == "application":
        if hasattr(packet, "log_level") and packet.log_level:
            if packet.log_level in ["DEBUG", "INFO"]:
                action = "CLEANED"
                reason = f"DEBUG/INFO logs removed from application layer"
                policy = "Policy: Remove DEBUG/INFO Logs"
        elif hasattr(packet, "cache_age_seconds") and packet.cache_age_seconds:
            if packet.cache_age_seconds > 300:
                action = "CLEANED"
                reason = f"Cache entry expired (age: {packet.cache_age_seconds}s > 300s threshold)"
                policy = "Policy: Stale Cache Cleanup"

    elif layer == "transport":
        if hasattr(packet, "session_ttl") and packet.session_ttl is not None:
            if packet.session_ttl <= 0:
                action = "CLEANED"
                reason = f"Session expired: TTL={packet.session_ttl}s — timeout cleanup triggered"
                policy = "Policy: Session Timeout"

    elif layer == "network":
        if hasattr(packet, "route_ttl") and packet.route_ttl is not None:
            if packet.route_ttl <= 0:
                action = "CLEANED"
                reason = f"Route expired: TTL={packet.route_ttl}s"
                policy = "Policy: Route TTL Cleanup"
        elif hasattr(packet, "route_metric") and packet.route_metric:
            if packet.route_metric > 100:
                action = "CLEANED"
                reason = f"Route metric too high: {packet.route_metric} > 100"
                policy = "Policy: Route Metric Cleanup"

    return CleaningResult(action=action, reason=reason, policy=policy, layer=layer)


def train_ml_model() -> bool:
    """Train the ML model using stored packet data.

    Reads data from the Store object so it transparently handles both
    MongoDB (primary) and JSON (fallback) backends — not from a raw file.
    """
    try:
        from database import store
        results = store.get_results(limit=5000)  # fetch up to 5000 recent records

        if len(results) >= 20:
            success = packet_classifier.train_model(results)
            if success:
                print("[ML] ML model trained successfully!")
                return True
            else:
                print("[ML] ML model training failed.")
        else:
            print(
                f"[ML] Not enough data for training. "
                f"Need at least 20 samples, got {len(results)}."
            )
    except Exception as e:
        print(f"[ML] Error training ML model: {e}")

    return False


# Try to load existing model on startup
packet_classifier.load_model()
