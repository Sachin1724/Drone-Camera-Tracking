
try:
    import wildlife_tools.models
    print("wildlife_tools.models found!")
    print(dir(wildlife_tools.models))
except ImportError:
    print("wildlife_tools.models not found.")
