
import timm
from wildlife_tools.features import DeepFeatures

try:
    print("Loading model via timm...")
    # Trying the v2 small model from HF hub
    backbone = timm.create_model('hf_hub:wildlife-tools/megadescriptor-v2-sm', pretrained=True)
    backbone.eval()
    
    print("Initializing DeepFeatures...")
    model = DeepFeatures(model=backbone)
    print("SUCCESS!")
except Exception as e:
    print(f"Failed: {e}")

try:
    print("\nTrying v2 medium model...")
    backbone = timm.create_model('hf_hub:wildlife-tools/megadescriptor-v2-md', pretrained=True)
    backbone.eval()
    model = DeepFeatures(model=backbone)
    print("SUCCESS!")
except Exception as e:
    print(f"Failed: {e}")
