
from wildlife_tools.features import DeepFeatures

try:
    print("Trying DeepFeatures.from_pretrained('megadescriptor_small')...")
    model = DeepFeatures.from_pretrained('megadescriptor_small')
    print("SUCCESS!")
except Exception as e:
    print(f"Failed: {e}")
    
try:
    print("\nTrying DeepFeatures.from_pretrained('megadescriptor_v2_small')...")
    model = DeepFeatures.from_pretrained('megadescriptor_v2_small')
    print("SUCCESS!")
except Exception as e:
    print(f"Failed: {e}")
