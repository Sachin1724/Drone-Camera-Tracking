from PIL import Image
import os

ico_path = r"d:\Projects\Drone\public\icon.png"
res_path = r"d:\Projects\Drone\drone_apk_wrapper\app\src\main\res"

sizes = {
    "mdpi": 48,
    "hdpi": 72,
    "xhdpi": 96,
    "xxhdpi": 144,
    "xxxhdpi": 192,
}

try:
    img = Image.open(ico_path)
    img = img.convert("RGBA")
    
    for dpi, size in sizes.items():
        dpi_folder = os.path.join(res_path, f"mipmap-{dpi}")
        os.makedirs(dpi_folder, exist_ok=True)
        
        resized = img.resize((size, size), Image.Resampling.LANCZOS)
        
        # Save square icon
        resized.save(os.path.join(dpi_folder, "ic_launcher.png"))
        
        # Save round icon (just a duplicate for now if it's square, or we can make it round)
        # Let's just create a circular mask
        import numpy as np
        mask = Image.new('L', (size, size), 0)
        from PIL import ImageDraw
        draw = ImageDraw.Draw(mask)
        draw.ellipse((0, 0, size, size), fill=255)
        
        round_img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        round_img.paste(resized, (0,0), mask=mask)
        
        round_img.save(os.path.join(dpi_folder, "ic_launcher_round.png"))
        
    print("Icons successfully generated!")
except Exception as e:
    print(f"Error: {e}")
