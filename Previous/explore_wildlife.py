
import wildlife_tools
import pkgutil

print("Wildlife Tools Structure:")
for loader, module_name, is_pkg in pkgutil.walk_packages(wildlife_tools.__path__, wildlife_tools.__name__ + "."):
    print(module_name)

import wildlife_tools.features
print("\nAttributes in wildlife_tools.features:")
print(dir(wildlife_tools.features))
