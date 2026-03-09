
import cv2
import numpy as np
import torch
from wildlife_tools.features import DeepFeatures

class WildlifeIdentifier:
    def __init__(self, model_name='hf-hub:BVRA/MegaDescriptor-T-224'):
        """
        Initialize the MegaDescriptor model for wildlife identification.
        """
        print(f"Loading Wildlife Identification Model ({model_name})...")
        try:
            import timm
            # Load backbone from timm
            backbone = timm.create_model(model_name, pretrained=True)
            backbone.eval()
            
            # Initialize DeepFeatures with the backbone
            self.model = DeepFeatures(model=backbone)
            self.is_ready = True
            print("Wildlife ID Model Loaded.")
        except Exception as e:
            import traceback
            print(f"Failed to load Wildlife ID Model: {e}")
            traceback.print_exc()
            self.is_ready = False

    def extract_features(self, frame, bbox):
        """
        Extract high-dimensional features from a cropped bounding box.
        bbox: (x1, y1, x2, y2)
        """
        if not self.is_ready:
            return None
            
        try:
            x1, y1, x2, y2 = bbox
            # Crop and ensure it's valid
            crop = frame[max(0, y1):y2, max(0, x1):x2]
            if crop.size == 0:
                return None
            
            # Convert BGR to RGB
            crop_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
            
            # Extract features (DeepFeatures handle internal resizing/transform)
            # Typically returns a tensor or numpy array depending on the call
            with torch.no_grad():
                features = self.model(crop_rgb)
                
            return features
        except Exception as e:
            print(f"Feature extraction error: {e}")
            return None

    def get_id_hash(self, features):
        """
        Generate a simple hash or short string from features for display (mock ID).
        In a real scenario, this would be matched against a database.
        """
        if features is None:
            return "UNKNOWN"
        
        # Simple hash of the feature vector to represent an 'Individual ID'
        feat_sum = np.sum(features.cpu().numpy() if hasattr(features, 'cpu') else features)
        return f"ID-{abs(hash(str(feat_sum)) % 10000):04d}"

if __name__ == "__main__":
    # Test loading
    id_model = WildlifeIdentifier()
    if id_model.is_ready:
        dummy_img = np.zeros((224, 224, 3), dtype=np.uint8)
        feats = id_model.extract_features(dummy_img, (0, 0, 224, 224))
        print("Feature Vector Shape:", feats.shape if feats is not None else "None")
        print("ID Hash:", id_model.get_id_hash(feats))
