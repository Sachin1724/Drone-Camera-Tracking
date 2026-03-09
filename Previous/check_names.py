
from wildlife_tools.features import DeepFeatures

candidates = [
    "megadescriptor_v2_small",
    "megadescriptor_small",
    "megadescriptor_v1_small",
    "megadescriptor",
]

for name in candidates:
    try:
        print(f"Trying {name}...")
        model = DeepFeatures(model_name=name)
        print(f"SUCCESS with {name}!")
        break
    except Exception as e:
        print(f"Failed {name}: {e}")
