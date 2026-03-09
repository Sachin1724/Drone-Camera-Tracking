
import cv2
import numpy as np
from wildlife_id_utils import WildlifeIdentifier

def run_test():
    print("--- Wildlife Identification Verification ---")
    
    # 1. Initialize logic
    id_model = WildlifeIdentifier(model_name='megadescriptor_small')
    if not id_model.is_ready:
        print("Test Failed: ID model could not be initialized.")
        return

    # 2. Create a dummy image (e.g., representing a detected animal area)
    dummy_animal_crop = np.random.randint(0, 255, (300, 300, 3), dtype=np.uint8)
    cv2.putText(dummy_animal_crop, "TEST ANIMAL", (50, 150), 
                cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)

    # 3. Extract features
    print("Extracting features from dummy crop...")
    features = id_model.extract_features(dummy_animal_crop, (0, 0, 300, 300))
    
    if features is not None:
        print(f"Features successfully extracted. Shape: {features.shape}")
        
        # 4. Generate ID
        animal_id = id_model.get_id_hash(features)
        print(f"Identified Individual ID: {animal_id}")
        print("Test Passed: Model pipeline is functional.")
    else:
        print("Test Failed: Feature extraction returned None.")

if __name__ == "__main__":
    run_test()
