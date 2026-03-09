
import timm

try:
    print("Testing standard timm model...")
    model = timm.create_model('resnet18', pretrained=True)
    print("ResNet18 loaded successfully.")
except Exception as e:
    print(f"ResNet18 failed: {e}")

try:
    print("\nListing wildlife-tools models on HF...")
    from huggingface_hub import list_models
    models = list_models(author="wildlife-tools")
    for m in models:
        print(m.modelId)
except Exception as e:
    print(f"HF list failed: {e}")
