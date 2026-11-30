"""
Validate the local runtime manifest and source distribution inclusion rules.
"""
from __future__ import print_function

import sys
import importlib
from pathlib import Path
from setuptools._distutils.filelist import FileList


components_package = 'monaco_dash_editor'

components_lib = importlib.import_module(components_package)

missing_dist_msg = 'Warning {} was not found in `{}.__init__.{}`!!!'
missing_manifest_msg = '''
Warning {} was not found in `MANIFEST.in`!
It will not be included in the build!
'''

root = Path(__file__).parent
manifest = FileList()
manifest.set_allfiles([
    path.relative_to(root).as_posix()
    for directory in (root / components_package, root / 'docs')
    for path in directory.rglob('*')
    if path.is_file()
] + ['README.md', 'LICENSE', 'package.json'])
for line in (root / 'MANIFEST.in').read_text().splitlines():
    manifest.process_template_line(line)


def check_dist(dist, filename):
    # Support the dev bundle.
    if filename.endswith('dev.js'):
        return True

    return any(
        filename in x
        for d in dist
        for x in (
            [d.get('relative_package_path')]
            if not isinstance(d.get('relative_package_path'), list)
            else d.get('relative_package_path')
        )
    )


def check_manifest(filename):
    return filename in manifest.files


def check_file(dist, filename):
    valid = True
    if not check_dist(dist, filename):
        print(
            missing_dist_msg.format(filename, components_package, '_js_dist'),
            file=sys.stderr
        )
        valid = False
    if not check_manifest(components_package + '/' + filename):
        print(missing_manifest_msg.format(filename),
              file=sys.stderr)
        valid = False
    return valid


valid = True
for resource in components_lib._js_dist + components_lib._css_dist:
    filename = resource['relative_package_path']
    if not (root / components_package / filename).is_file():
        print(f'Missing runtime asset: {filename}', file=sys.stderr)
        valid = False
    valid = check_file(
        components_lib._js_dist + components_lib._css_dist, filename
    ) and valid
sys.exit(0 if valid else 1)
