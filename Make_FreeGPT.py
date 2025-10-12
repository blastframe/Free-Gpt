import os
import sys
import subprocess
from shutil import copy2
import pathlib
import shutil
from packaging import version as pkg_version

# Change the working directory to the directory of this script
script_directory = pathlib.Path(__file__).parent.absolute()
os.chdir(script_directory)

# Files and folders to ignore during packaging
IGNORED_ITEMS = {
    "dist",
    "free_gpt_dist",
    "_ex",
    "Make_FreeGPT.py",
    "README.md",
    ".git",
    ".gitignore",
    ".DS_Store",
    "SETUP_SUMMARY.md",
    "free_gpt_threading_fix.diff",
    "__pycache__",
}


def get_blender_data_path() -> pathlib.Path:
    home = pathlib.Path.home()
    if sys.platform == "win32":
        return os.path.join(home, "AppData", "Roaming", "Blender Foundation", "Blender")
    elif sys.platform == "linux":
        return home / ".local/share"
    elif sys.platform == "darwin":
        return os.path.join(home, "Library", "Application Support", "Blender")


def check_path(path):
    if os.path.exists(path):
        print(f"Folder: {path}")
        return True
    else:
        print(f"Sorry, but the path {path} does not exist. Please try again.")
        return False


def get_installations(directory):
    subds = []
    add_ons_paths = []
    subds = [
        name
        for name in os.listdir(directory)
        if os.path.isdir(os.path.join(directory, name))
    ]
    for subd in subds:
        try:
            is_version = isinstance(pkg_version.parse(subd), pkg_version.Version)
        except:
            continue
        if is_version:
            if pkg_version.parse(subd) >= pkg_version.parse("4.2"):
                add_ons_path = os.path.join(
                    directory, subd, "extensions", "user_default"
                )
            else:
                add_ons_path = os.path.join(directory, subd, "scripts", "addons")
            if os.path.isdir(add_ons_path):
                add_ons_paths.append(add_ons_path)
    return add_ons_paths


def update_manifest_version(manifest_path, new_version_tuple):
    """Update the version string in the blender_manifest.toml file with zero-padded build."""
    with open(manifest_path, "r") as f:
        lines = f.readlines()

    # Format the new version with zero-padding for the build number
    new_version = (
        f"{new_version_tuple[0]}.{new_version_tuple[1]}.{new_version_tuple[2]}"
    )
    with open(manifest_path, "w") as f:
        for line in lines:
            if line.startswith("version = "):
                line = f'version = "{new_version}"\n'
            f.write(line)

    print(f"Updated blender_manifest.toml to version {new_version}")


def increment_version(current_version):
    major, minor, patch = current_version
    patch += 1
    if patch > 99:
        patch = 0
        minor += 1
        if minor > 9:
            minor = 0
            major += 1
    return major, minor, patch


def should_ignore_item(item_name):
    """Check if an item should be ignored during packaging"""
    return item_name in IGNORED_ITEMS or item_name.startswith(".")


def copy_addon_files(src_dir, dest_dir):
    """Copy addon files while ignoring specified items"""
    if not dest_dir.exists():
        dest_dir.mkdir(parents=True)

    for item in src_dir.iterdir():
        if should_ignore_item(item.name):
            continue

        dest_item = dest_dir / item.name

        if item.is_dir():
            shutil.copytree(item, dest_item, dirs_exist_ok=True)
        else:
            shutil.copy2(item, dest_item)


dist_folders = [
    "free_gpt",
]

add_on_directories = []

if check_path(get_blender_data_path()):
    add_on_directories = get_installations(get_blender_data_path())
    for i, d in enumerate(add_on_directories):
        print(i, d)

for dist in dist_folders:
    path = pathlib.Path(__file__).parent.resolve()
    dist_folder = path / "dist"

    # Clean dist folder
    if dist_folder.exists():
        shutil.rmtree(dist_folder)
    dist_folder.mkdir(parents=True, exist_ok=True)

    # Source is now the current directory (root level)
    addon_source_dir = path
    addon_dest_dir = dist_folder / dist

    # Copy addon files to destination
    copy_addon_files(addon_source_dir, addon_dest_dir)

    init_path = addon_dest_dir / "__init__.py"
    manifest_path = addon_dest_dir / "blender_manifest.toml"

    # Read and increment version
    version = None
    version_tuple = None
    new_version_tuple = None
    with open(init_path, "r") as f:
        lines = f.readlines()

    # Find and increment version in __init__.py
    with open(init_path, "w") as f:
        for line in lines:
            if line.startswith('    "version": '):
                version = line.partition('": ')[-1].strip().strip(",").strip("()")
                if version:
                    version_tuple = tuple(map(int, version.split(",")))
                    new_version_tuple = increment_version(version_tuple)
                    # Format the new version with zero-padding for the build
                    new_version = f"{new_version_tuple[0]},{new_version_tuple[1]},{new_version_tuple[2]}"
                    line = f'    "version": ({new_version}),\n'
            f.write(line)

    # Fallback to 1.0.0 if version was not found or incremented
    if new_version_tuple is None:
        print("No existing version found, falling back to version 1.0.0")
        new_version_tuple = (1, 0, 0)
        with open(init_path, "w") as f:
            for line in lines:
                if line.startswith('    "version": '):
                    line = f'    "version": ({new_version_tuple[0]},{new_version_tuple[1]},{new_version_tuple[2]}),\n'
                f.write(line)

    # Check if blender_manifest.toml exists and update its version
    if manifest_path.exists():
        update_manifest_version(manifest_path, new_version_tuple)
    else:
        print(f"blender_manifest.toml not found at {manifest_path}")

    # Create new version string with zero-padded build
    version = f"_v{new_version_tuple[0]}.{new_version_tuple[1]}.{new_version_tuple[2]}"
    print(f"New version: {version}")

    # Create zip filename based on the new version
    filename = f"{dist}{version}"
    destination = dist_folder / filename

    # Create zip archive
    shutil.make_archive(
        str(destination), "zip", str(addon_dest_dir.parent), addon_dest_dir.name
    )

    # Copy the addon to Blender directories
    for blender_addons_path in add_on_directories:
        if "extensions/user_default" in blender_addons_path:
            modified_dist = dist.lower().replace(" ", "_")
        else:
            modified_dist = dist

        dist_addon_path = pathlib.Path(blender_addons_path) / modified_dist

        print(f"addon_path: {dist_addon_path}")

        # Remove existing addon if present
        if dist_addon_path.exists() and dist_addon_path.is_dir():
            shutil.rmtree(dist_addon_path)

        # Copy new addon to destination
        shutil.copytree(
            addon_dest_dir,
            dist_addon_path,
            symlinks=False,
            ignore=None,
            copy_function=copy2,
            ignore_dangling_symlinks=False,
            dirs_exist_ok=False,
        )

        print(f"filename: {filename}.zip")
        print(f"destination: {destination}")
        print(f"addon_source: {addon_dest_dir}")

print(
    "\nFree GPT extension has been packaged and installed to all Blender installations!"
)
print(f"Distribution zip file created: {filename}.zip")
