
import wildlife_tools
from wildlife_tools.features import FeatureExtractor
import timm

print("Wildlife Tools Version:", wildlife_tools.__version__)
# Try to list models
# FeatureExtractor(model_name=..., weights=...)
# Possible weights are megadescriptor_small, megadescriptor_medium, megadescriptor_large

try:
    extractor = FeatureExtractor(model_name='resnet50', weights='megadescriptor_medium')
    print("MegaDescriptor loaded successfully")
except Exception as e:
    print("Error loading MegaDescriptor:", e)

# How about species identification?
# Usually done via KNN on a dataset loaded from wildlife-datasets.
