
from wildlife_tools.features import DeepFeatures

try:
    print("DeepFeatures Catalog:")
    # Some versions have a catalog or similar listing
    if hasattr(DeepFeatures, 'catalog'):
         print(DeepFeatures.catalog)
    else:
        print("No catalog attribute found.")
        
    # Let's try to initialize with a very common one and see if it gives a list on error
    # id_model = DeepFeatures(model_name='hf-hub:vtab/resnet50')
except Exception as e:
    print(f"Error: {e}")
