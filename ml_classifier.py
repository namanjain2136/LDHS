import os
import json
from typing import Dict, Any, Tuple

ML_DEPS_AVAILABLE = True
_ml_dep_error: str = ""

try:
    import pandas as pd
    import numpy as np
    from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import LabelEncoder, StandardScaler
    from sklearn.metrics import accuracy_score, classification_report
    import joblib
except Exception as e:
    ML_DEPS_AVAILABLE = False
    _ml_dep_error = str(e)
    pd = None  # type: ignore
    np = None  # type: ignore
    RandomForestClassifier = None  # type: ignore
    GradientBoostingClassifier = None  # type: ignore
    train_test_split = None  # type: ignore
    LabelEncoder = None  # type: ignore
    StandardScaler = None  # type: ignore
    accuracy_score = None  # type: ignore
    classification_report = None  # type: ignore
    joblib = None  # type: ignore
    print(
        f"[ML] ⚠️  WARNING: ML dependencies not available — ML mode DISABLED.\n"
        f"[ML]     Reason: {e}\n"
        f"[ML]     Install missing packages with: pip install pandas scikit-learn joblib\n"
        f"[ML]     The system will fall back to rule-based classification."
    )

try:
    from xgboost import XGBClassifier
    XGBOOST_AVAILABLE = True
except ImportError:
    XGBOOST_AVAILABLE = False
    print("[ML] XGBoost not available — Gradient Boosting will be used as alternative.")


def get_ml_info() -> Dict[str, Any]:
    """Return ML dependency status info for use by API endpoints."""
    return {
        "ml_deps_available": ML_DEPS_AVAILABLE,
        "xgboost_available": XGBOOST_AVAILABLE,
        "ml_dep_error": _ml_dep_error if not ML_DEPS_AVAILABLE else None,
    }


class PacketClassifier:
    """Machine Learning-based packet classifier with multiple algorithms."""

    AVAILABLE_ALGORITHMS = {
        "random_forest": "Random Forest",
        "gradient_boosting": "Gradient Boosting",
        "xgboost": "XGBoost (if available)",
    }

    def __init__(self, model_path: str = "packet_classifier.joblib", algorithm: str = "random_forest"):
        self.model_path = model_path
        self.algorithm = algorithm
        self.model = None
        self.label_encoders = {}
        self.scaler = StandardScaler() if ML_DEPS_AVAILABLE else None
        self.is_trained = False
        self.current_algorithm = algorithm

    def prepare_training_data(self, packets_data: list) -> Tuple:  # type: ignore
        """Convert packet data to ML-ready format."""
        if not ML_DEPS_AVAILABLE:
            raise RuntimeError("ML dependencies not installed")
        features = []
        labels = []

        for entry in packets_data:
            packet = entry.get("packet", {})
            result = entry.get("result", {})

            feature_row = {
                "layer": packet.get("layer", "unknown"),
                "log_level": packet.get("log_level", "NONE"),
                "cache_age_seconds": packet.get("cache_age_seconds", 0),
                "session_ttl": packet.get("session_ttl", 0),
                "route_ttl": packet.get("route_ttl", 0),
                "route_metric": packet.get("route_metric", 0),
                "src_port": packet.get("src_port", 0),
                "dst_port": packet.get("dst_port", 0),
                "packet_size": len(json.dumps(packet)),
            }

            label = 1 if result.get("action") == "KEPT" else 0
            features.append(feature_row)
            labels.append(label)

        df = pd.DataFrame(features)
        y = pd.Series(labels)
        return df, y

    def encode_features(self, df):  # type: ignore
        """Encode categorical features."""
        if not ML_DEPS_AVAILABLE:
            raise RuntimeError("ML dependencies not installed")
        df_encoded = df.copy()

        categorical_cols = ["layer", "log_level"]
        for col in categorical_cols:
            if col not in self.label_encoders:
                self.label_encoders[col] = LabelEncoder()
                df_encoded[col] = self.label_encoders[col].fit_transform(df_encoded[col])
            else:
                try:
                    df_encoded[col] = self.label_encoders[col].transform(df_encoded[col])
                except ValueError:
                    df_encoded[col] = -1

        return df_encoded

    def train_model(self, packets_data: list, test_size: float = 0.2, algorithm: str = None):
        """Train the ML model on packet data with specified algorithm."""
        if not ML_DEPS_AVAILABLE:
            print("[ML] ML dependencies not installed — cannot train model.")
            return False
        if algorithm:
            self.algorithm = algorithm
            self.current_algorithm = algorithm

        if len(packets_data) < 10:
            print(f"[ML] Not enough data for training. Need at least 10 samples, got {len(packets_data)}.")
            return False

        X_df, y = self.prepare_training_data(packets_data)

        if len(X_df) == 0:
            print("[ML] No valid training data found.")
            return False

        X_encoded = self.encode_features(X_df)
        X_scaled = self.scaler.fit_transform(X_encoded)

        X_train, X_test, y_train, y_test = train_test_split(
            X_scaled, y, test_size=test_size, random_state=42
        )

        if self.algorithm == "xgboost" and XGBOOST_AVAILABLE:
            self.model = XGBClassifier(
                n_estimators=100, max_depth=6, learning_rate=0.1,
                random_state=42, eval_metric="logloss"
            )
            print("[ML] Training with XGBoost...")
        elif self.algorithm == "gradient_boosting":
            self.model = GradientBoostingClassifier(
                n_estimators=100, max_depth=6, learning_rate=0.1, random_state=42
            )
            print("[ML] Training with Gradient Boosting...")
        else:
            self.model = RandomForestClassifier(
                n_estimators=100, max_depth=10, random_state=42, class_weight="balanced"
            )
            print("[ML] Training with Random Forest...")

        self.model.fit(X_train, y_train)

        y_pred = self.model.predict(X_test)
        accuracy = accuracy_score(y_test, y_pred)

        print(f"[ML] Model trained ({self.AVAILABLE_ALGORITHMS.get(self.algorithm, 'Unknown')}) "
              f"— Accuracy: {accuracy:.2f}")
        print(classification_report(y_test, y_pred, target_names=["CLEANED", "KEPT"]))

        self.is_trained = True
        self.save_model()
        return True

    def predict_packet(self, packet: Dict[str, Any]) -> Tuple[str, float]:
        """Predict if a packet should be kept or cleaned."""
        if not ML_DEPS_AVAILABLE:
            print("[ML] ML deps unavailable — defaulting to KEPT with 0.5 confidence.")
            return "KEPT", 0.5
        if not self.is_trained or self.model is None:
            return "KEPT", 0.5

        feature_row = {
            "layer": packet.get("layer", "unknown"),
            "log_level": packet.get("log_level", "NONE"),
            "cache_age_seconds": packet.get("cache_age_seconds", 0),
            "session_ttl": packet.get("session_ttl", 0),
            "route_ttl": packet.get("route_ttl", 0),
            "route_metric": packet.get("route_metric", 0),
            "src_port": packet.get("src_port", 0),
            "dst_port": packet.get("dst_port", 0),
            "packet_size": len(json.dumps(packet)),
        }

        df = pd.DataFrame([feature_row])
        df_encoded = self.encode_features(df)
        X_scaled = self.scaler.transform(df_encoded)

        prediction = self.model.predict(X_scaled)[0]
        probability = self.model.predict_proba(X_scaled)[0]

        action = "KEPT" if prediction == 1 else "CLEANED"
        confidence = float(probability[prediction])

        return action, confidence

    def save_model(self):
        """Save the trained model."""
        if not ML_DEPS_AVAILABLE:
            return
        if self.is_trained and self.model:
            model_data = {
                "model": self.model,
                "label_encoders": self.label_encoders,
                "scaler": self.scaler,
                "is_trained": self.is_trained,
                "algorithm": self.algorithm,
                "current_algorithm": self.current_algorithm,
            }
            joblib.dump(model_data, self.model_path)
            print(f"[ML] Model saved to {self.model_path} (algorithm: {self.algorithm})")

    def load_model(self):
        """Load a trained model from disk."""
        if not ML_DEPS_AVAILABLE:
            return False
        if os.path.exists(self.model_path):
            try:
                model_data = joblib.load(self.model_path)
                self.model = model_data["model"]
                self.label_encoders = model_data["label_encoders"]
                self.scaler = model_data["scaler"]
                self.is_trained = model_data["is_trained"]
                self.algorithm = model_data.get("algorithm", "random_forest")
                self.current_algorithm = model_data.get("current_algorithm", self.algorithm)
                print(f"[ML] Model loaded from {self.model_path} (algorithm: {self.algorithm})")
                return True
            except Exception as e:
                print(f"[ML] Error loading model: {e}")
                return False
        return False

    def set_algorithm(self, algorithm: str) -> bool:
        """Set the algorithm to use for training."""
        if algorithm in self.AVAILABLE_ALGORITHMS:
            self.algorithm = algorithm
            print(f"[ML] Algorithm set to: {self.AVAILABLE_ALGORITHMS[algorithm]}")
            return True
        print(f"[ML] Unknown algorithm: {algorithm}. Available: {list(self.AVAILABLE_ALGORITHMS.keys())}")
        return False

    def get_available_algorithms(self) -> Dict[str, str]:
        """Return available algorithm map."""
        return self.AVAILABLE_ALGORITHMS

    def get_feature_importance(self) -> Dict[str, float]:
        """Return feature importance from the trained model."""
        if not ML_DEPS_AVAILABLE or not self.is_trained or self.model is None:
            return {}

        feature_names = [
            "layer", "log_level", "cache_age_seconds", "session_ttl",
            "route_ttl", "route_metric", "src_port", "dst_port", "packet_size",
        ]

        if hasattr(self.model, "feature_importances_"):
            importance = self.model.feature_importances_
        elif hasattr(self.model, "get_booster"):
            raw = self.model.get_booster().get_score(importance_type="gain")
            importance = [raw.get(name, 0) for name in feature_names]
        else:
            return {}

        return dict(zip(feature_names, importance))


# Global classifier instance
packet_classifier = PacketClassifier()