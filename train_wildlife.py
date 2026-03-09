import os
import argparse
import sys

def main():
    print("=" * 60)
    print("  Wildlife Dataset Pipeline & YOLOv8 Trainer")
    print("=" * 60)
    
    try:
        from wildlife_datasets import datasets
    except ImportError:
        print("[ERROR] wildlife-datasets is not installed.")
        print("Please run: pip install wildlife-datasets")
        sys.exit(1)
        
    try:
        from ultralytics import YOLO
    except ImportError:
        print("[ERROR] ultralytics is not installed.")
        print("Please run: pip install ultralytics")
        sys.exit(1)

    print("\n[1] Preparing Wildlife Dataset...")
    # NOTE: The wildlife-datasets package has several distinct datasets.
    # We use a placeholder here as an example (e.g., MacaqueFaces).
    # You must pick the one you want to train!
    dataset_name = "MacaqueFaces" 
    data_dir = "wildlife_data"
    
    os.makedirs(data_dir, exist_ok=True)
    print(f"    Fetching dataset: {dataset_name} into ./{data_dir}...")
    
    try:
        # Get the dataset object (this triggers download/extraction if needed)
        # Often looks like: dataset = datasets.MacaqueFaces(root=data_dir)
        # Note: the actual API might vary slightly; check wildlife-datasets docs.
        print(f"    (Mocking fetch... Please implement specific dataset load for {dataset_name})")
    except Exception as e:
        print(f"[ERROR] Failed to fetch dataset: {e}")
        sys.exit(1)
        
    print("\n[2] Converting to YOLOv8 Format...")
    print("    In a real scenario, you would write code here to convert the dataset's annotations (COCO/PascalVOC)")
    print("    into the YOLO txt format: <class_id> <x_center> <y_center> <width> <height>")
    print("    and create a 'dataset.yaml' file.")
    
    # Generate a dummy dataset.yaml for instruction
    yaml_path = os.path.join(data_dir, "dataset.yaml")
    with open(yaml_path, "w") as f:
        f.write(f"""# Example dataset.yaml
path: {os.path.abspath(data_dir)}
train: images/train
val: images/val
test: images/test

nc: 1
names: ['Animal']
""")
    
    print(f"\n[3] Starting YOLOv8 Training...")
    print(f"    Using configuration file: {yaml_path}")
    print("    Press Ctrl+C to cancel if you are not running on a GPU.")
    
    # Initialize a YOLOv8 Nano model (pretrained on COCO)
    model = YOLO("yolov8n.pt")  
    
    # Actually train (uncomment when dataset is ready)
    # results = model.train(data=yaml_path, epochs=100, imgsz=640, device=0)
    print("    >>> model.train(data=yaml_path, epochs=100, imgsz=640) <<<")
    print("    (Training command is commented out for safety. Edit this script to run it.)")
    print("\nDone. When training finishes, you can load your custom animal model")
    print("into tracker_engine.py by changing config.YOLO_MODEL = 'runs/detect/train/weights/best.pt'")

if __name__ == "__main__":
    main()
