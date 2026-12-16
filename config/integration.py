"""Check the handoff files before loading the four Django apps."""
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
MANIFEST = BASE_DIR / 'config' / 'backend_files.txt'


def missing_files():
    paths = MANIFEST.read_text(encoding='utf-8').splitlines()
    return [path for path in paths if not (BASE_DIR / path).is_file()]


def missing_modules():
    return [
        path for path in missing_files()
        if '/tests/' not in path and path != 'apps/common/testing.py'
    ]


if __name__ == '__main__':
    missing = missing_files()
    if missing:
        print(f'Missing {len(missing)} backend files')
        print(*missing, sep='\n')
    else:
        print('All backend files are present.')
